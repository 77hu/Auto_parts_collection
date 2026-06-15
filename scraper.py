"""
汽车配件采集爬虫 — exzap.uz
使用 Playwright 采集产品数据（价格、图片、产品名称、OE号码）
"""

import asyncio
import csv
import os
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

# ===================== 配置 =====================

BASE_URL = "https://exzap.uz"

CATEGORIES = [
    {"name": "china",            "path": "/ru/china",             "pages":40},
    {"name": "legkovie",         "path": "/ru/legkovie",          "pages": 160},
    {"name": "traks",            "path": "/ru/traks",             "pages": 40},
    {"name": "rangetos",         "path": "/ru/rangetos",          "pages": 40},
    {"name": "motornaia-cast",   "path": "/ru/motornaia-cast",    "pages": 50},
    {"name": "akkumuliatory",    "path": "/ru/akkumuliatory",     "pages": 6},
    {"name": "avtosiny-i-diski", "path": "/ru/avtosiny-i-diski",  "pages": 11},
    {"name": "kuzov-i-eksterer", "path": "/ru/kuzov-i-eksterer",  "pages": 32},
]



DEFAULT_MAX_PAGES = 3

OUTPUT_DIR = Path(r"C:\Users\Administrator\Desktop\part_time\汽车配件采集")
IMAGES_DIR = OUTPUT_DIR / "images"
CSV_FILE = OUTPUT_DIR / "products.csv"

# 外网+VPN：更宽松的超时配置
PAGE_NAVIGATE_TIMEOUT = 120000     # 导航超时 120s
WAIT_SELECTOR_TIMEOUT = 30000      # 等待选择器超时 30s
MAX_RETRIES = 3
REQUEST_DELAY_MIN = 3.0
REQUEST_DELAY_MAX = 6.0


# ===================== 工具函数 =====================

def safe_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n]+', '_', name)
    return name.strip()[:200]


# 黑名单: 明确不是 OE 的纯 ASCII 词
_OE_BLACKLIST = frozenset({
    # 单位
    'kg', 'кг', 'l', 'л', 'pcs', 'pc', 'set', 'ml', 'mm', 'cm',
    '5l', '1l', '4l', '10l', '20l', '200l', '208l', '3l', '50l',
    '5л', '1л', '4л', '10л', '20л', '200л', '208л', '3л', '50л',
    # 常见非 OE 词
    'new', 'oem', 'volga', 'spark', 'конус',
})


def _is_valid_oe(word: str) -> bool:
    """
    判断一个词是否是有效的 OE 号码。

    OE 号码必须全部由 ASCII 字符组成（26 英文字母 + 阿拉伯数字 + 可选连字符'-'或点号'.'或斜杠'/'），
    且满足以下模式之一:
      A. 含连字符: 首段以字母或数字开头, 至少有一段含 ≥3 个连续数字
         如 HC-5205110, 3A-2915515, IB5-2810100-D3
      B. 纯字母数字: 字母开头, 至少含 4 个阿拉伯数字
         如 P24064, X0155120017AWB
      C. 纯数字: 至少 5 位
         如 34175, 172771
      D. 点号分隔: 字母开头, 含点号, 至少有一段含 ≥2 个数字
         如 01.911, RK.01.533.04
      E. 斜杠分隔: 纯数字/数字 或 数字/数字+字母
         如 9023/1
    """
    if not word:
        return False

    # 必须全部 ASCII
    if not all(ord(c) < 128 for c in word):
        return False

    # 黑名单
    if word.lower() in _OE_BLACKLIST:
        return False

    # 排除以连字符或点号结尾的词
    if word.endswith(('-', '.')):
        return False

    # 模式D: 点号分隔 (放在连字符之前, 避免误匹配)
    # 字母开头, 含点号
    if '.' in word and word[0].isalpha():
        parts = word.split('.')
        # 至少有一个分段包含 ≥2 个数字
        if any(sum(c.isdigit() for c in p) >= 2 for p in parts):
            return True
        return False

    # 模式E: 斜杠分隔 — 纯数字/数字+字母, 且整体不是路径
    if '/' in word and not word[0].isalpha() and '-' not in word:
        if re.match(r'^\d+/\d+[A-Za-z]*$', word):
            return True
        return False

    # 模式A: 含连字符
    if '-' in word:
        # 首段以字母或数字开头
        if re.match(r'^[A-Za-z0-9][A-Za-z0-9]*-[A-Za-z0-9/]*$', word):
            # 多段连字符: 检查除首段外是否有段含 ≥3 数字
            parts = word.split('-', 1)
            after_first = parts[1]
            if sum(c.isdigit() for c in after_first) >= 3:
                return True
            # 也检查各子段
            sub_parts = after_first.split('-')
            if any(sum(c.isdigit() for c in p) >= 3 for p in sub_parts):
                return True
        return False

    # 模式B: 纯字母数字, 字母开头, ≥4 个数字
    if word[0].isalpha() and re.match(r'^[A-Za-z][A-Za-z0-9]*$', word):
        if sum(c.isdigit() for c in word) >= 4:
            return True

    # 模式C: 纯数字, ≥5 位
    if re.match(r'^\d{5,}$', word):
        return True

    return False


def parse_product_info(text: str) -> tuple[str, str]:
    """
    用正则分离产品名称和 OE 号码。

    OE 号码定义: 纯 ASCII 词（26 英文字母大小写 + 阿拉伯数字 + 可选连字符'-'
    或点号'.'或斜杠'/'）, 满足特定数字密度规则。

    处理逻辑:
    1. 清理尾部括号词 (OEM), (пластмас), (метал) 等材料标识
    2. 从后往前扫描分词, 用 _is_valid_oe() 匹配第一个有效 OE
    3. 匹配到则前面是产品名称, 后面是 OE 号码
    4. 回退: 按最后一个空格拆分, 排除明显不是 OE 的短词
    """
    text = text.strip()
    if not text:
        return "", ""

    # 清理尾部括号词 (OEM), (пластмас), (метал), (IMM) 等
    cleaned = re.sub(r'\s*\([^)]+\)\s*$', '', text).strip()

    # 从后往前扫描, 找第一个有效的 OE 号码
    words = cleaned.split()
    for i in range(len(words) - 1, -1, -1):
        word = words[i]
        if _is_valid_oe(word):
            product_name = ' '.join(words[:i])
            return product_name.strip(), word

    # 回退: 按最后一个空格拆分
    parts = cleaned.rsplit(" ", 1)
    if len(parts) == 2:
        last_word = parts[1]
        # 排除: 1-3 字符的短词且数字不足 4 个 (如 R15, R14)
        if re.match(r'^[A-Za-z0-9]{1,3}$', last_word) and sum(c.isdigit() for c in last_word) < 4:
            return cleaned, ""
        # 排除: 俄语颜色词
        if last_word.lower() in ('серый', 'черный', 'белый', 'красный', 'синий', 'зеленый'):
            return cleaned, ""
        # 排除: 容量/规格标识 如 208L, 5W40
        if re.match(r'^\d{2,4}[A-Za-z]$', last_word):
            return cleaned, ""
        # 排除: 纯ASCII但明显是单位/品牌
        if all(ord(c) < 128 for c in last_word) and last_word.lower() in _OE_BLACKLIST:
            return cleaned, ""
        return parts[0], parts[1]
    return cleaned, ""


async def download_image(client: httpx.AsyncClient, url: str, save_dir: Path) -> str:
    """下载图片到本地"""
    try:
        resp = await client.get(url, timeout=15.0)
        resp.raise_for_status()

        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path)
        if not filename:
            filename = f"img_{int(time.time())}.webp"

        save_path = save_dir / filename
        counter = 1
        while save_path.exists():
            name_part = Path(filename).stem
            ext = Path(filename).suffix or ".webp"
            filename = f"{name_part}_{counter}{ext}"
            save_path = save_dir / filename
            counter += 1

        save_path.write_bytes(resp.content)
        return filename
    except Exception as e:
        print(f"  [WARN] 图片下载失败: {url} -- {e}")
        return ""


# ===================== 增量保存 & 断点续采 =====================

FIELDNAMES = [
    "category", "page", "price", "raw_text",
    "product_name", "oe_number", "image_url", "image_local", "product_url"
]


def load_visited_pages(csv_file: Path) -> set[tuple[str, int]]:
    """加载已有 CSV 中已采集的 (category, page) 集合，用于断点续采。"""
    visited = set()
    if csv_file.exists():
        with open(csv_file, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    visited.add((row['category'], int(row['page'])))
                except (KeyError, ValueError):
                    pass
    if visited:
        skipped = ', '.join(f'{c}p{p}' for c, p in sorted(visited))
        print(f"  检测到已有 {len(visited)} 个已采集页面: {skipped}")
        print(f"  将跳过这些页面，从断点继续")
    return visited


def append_to_csv(csv_file: Path, products: list[dict]) -> None:
    """追加写入产品数据到 CSV。首次创建时自动写入表头。"""
    if not products:
        return
    need_header = not csv_file.exists()
    with open(csv_file, 'a', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if need_header:
            writer.writeheader()
        writer.writerows(products)


# ===================== 爬虫逻辑 =====================

async def wait_for_content(page, selector: str, timeout_ms: int) -> bool:
    """等待页面内容加载，使用多次短超时轮询策略"""
    # 先用 wait_for_selector
    try:
        await page.wait_for_selector(selector, timeout=timeout_ms)
        return True
    except Exception:
        pass

    # 回退：JS 轮询检测
    interval = 1000  # 每1秒检查一次
    max_wait = timeout_ms
    waited = 0
    while waited < max_wait:
        count = await page.evaluate(f"document.querySelectorAll('{selector}').length")
        if count > 0:
            return True
        await asyncio.sleep(interval / 1000)
        waited += interval
    return False


async def scrape_page(page, category_path: str, category_name: str,
                      page_num: int, client: httpx.AsyncClient) -> list[dict]:
    """采集单个页面"""
    url = f"{BASE_URL}{category_path}?&min_price=0&max_price=20%20000%20000&page={page_num}"
    print(f"  采集: {category_name} 第 {page_num} 页")

    products = []

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            await page.goto(url, wait_until="load", timeout=PAGE_NAVIGATE_TIMEOUT)

            # 等待产品卡片出现
            got_content = await wait_for_content(
                page, ".top-item.catalog-item-my", WAIT_SELECTOR_TIMEOUT
            )
            if not got_content:
                raise Exception("页面加载超时，未找到产品数据")

            # 模拟滚动触发懒加载
            for _ in range(random.randint(3, 5)):
                await page.mouse.wheel(0, random.randint(200, 500))
                await asyncio.sleep(random.uniform(0.3, 0.6))
            await page.mouse.wheel(0, -10000)

            # 额外等待渲染
            await page.wait_for_timeout(random.randint(2000, 4000))

            # 验证
            item_count = await page.evaluate(
                "document.querySelectorAll('.top-item.catalog-item-my').length"
            )
            if item_count == 0:
                raise Exception("页面未返回任何产品数据")

            print(f"  找到 {item_count} 个产品")
            break

        except Exception as e:
            if attempt == MAX_RETRIES:
                print(f"  加载失败（重试{MAX_RETRIES}次后）: {e}")
                return products
            wait = attempt * 3 + random.uniform(1, 3)
            print(f"  失败，{wait:.1f}s 后重试 ({attempt}/{MAX_RETRIES})")
            await asyncio.sleep(wait)

    # 提取数据
    items = await page.query_selector_all(".top-item.catalog-item-my")

    for idx, item in enumerate(items):
        try:
            price_el = await item.query_selector(".top-price.margin-0 p")
            price = (await price_el.inner_text()).strip() if price_el else ""

            link_el = await item.query_selector(".top-text__link")
            full_text = (await link_el.inner_text()).strip() if link_el else ""
            product_url = (await link_el.get_attribute("href")).strip() if link_el else ""

            product_name, oe_number = parse_product_info(full_text)

            img_el = await item.query_selector(".position-relative .top-img img")
            image_url = ""
            image_local = ""
            if img_el:
                image_url = (await img_el.get_attribute("src")).strip()
                if image_url:
                    if image_url.startswith("//"):
                        image_url = "https:" + image_url
                    elif image_url.startswith("/"):
                        image_url = BASE_URL + image_url
                    image_local = await download_image(client, image_url, IMAGES_DIR)

            status = "OK" if image_local else "图片失败"
            name_display = product_name[:40] if product_name else "(无名称)"
            print(f"    [{idx+1}/{len(items)}] {status}: {name_display} | {price}")

            products.append({
                "category": category_name,
                "page": page_num,
                "price": price,
                "raw_text": full_text,
                "product_name": product_name,
                "oe_number": oe_number,
                "image_url": image_url,
                "image_local": image_local,
                "product_url": product_url,
            })
        except Exception as e:
            print(f"    [{idx+1}/{len(items)}] 提取失败: {e}")
            continue

    return products


async def run_scraper():
    """主入口 — 增量写入 + 断点续采"""
    print("=" * 60)
    print("汽车配件采集爬虫启动")
    print(f"输出目录: {OUTPUT_DIR}")
    print(f"CSV: {CSV_FILE}")
    print(f"图片: {IMAGES_DIR}")
    print("=" * 60)

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    # 断点续采: 加载已采集的 (category, page) 集合
    visited_pages = load_visited_pages(CSV_FILE)

    total_collected = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-infobars",
            ]
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            locale="ru-RU",
            timezone_id="Asia/Tashkent",
            extra_http_headers={
                "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            },
        )

        # 反检测
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['ru-RU','ru','en-US','en'] });
            Object.defineProperty(navigator, 'platform', { get: () => 'Win32' });
            window.chrome = { runtime: {}, loadTimes: function(){}, csi: function(){}, app: {} };
        """)

        page = await context.new_page()
        page.set_default_timeout(PAGE_NAVIGATE_TIMEOUT)

        async with httpx.AsyncClient(
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Referer": BASE_URL,
                "Accept-Language": "ru-RU,ru;q=0.9",
            },
            follow_redirects=True,
            timeout=15.0,
        ) as client:

            total_start = time.time()

            for i, cat in enumerate(CATEGORIES):
                cat_name = cat["name"]
                cat_path = cat["path"]
                cat_pages = cat.get("pages", DEFAULT_MAX_PAGES)
                print(f"\n{'=' * 40}")
                print(f"分类: {cat_name} ({i+1}/{len(CATEGORIES)}) — 计划 {cat_pages} 页")
                print(f"{'=' * 40}")

                for page_num in range(1, cat_pages + 1):
                    page_key = (cat_name, page_num)

                    # 断点续采: 跳过已采集的页面
                    if page_key in visited_pages:
                        print(f"  跳过: {cat_name} 第 {page_num} 页 (已采集)")
                        # 仍然计入已采集的数量
                        if CSV_FILE.exists():
                            with open(CSV_FILE, 'r', encoding='utf-8-sig') as f:
                                reader = csv.DictReader(f)
                                total_collected = sum(1 for _ in reader)
                        continue

                    products = await scrape_page(page, cat_path, cat_name, page_num, client)

                    # ★ 增量写入: 每页抓完立即追加到 CSV
                    if products:
                        append_to_csv(CSV_FILE, products)
                        visited_pages.add(page_key)
                        total_collected += len(products)
                        print(f"  [✓] 已保存 {len(products)} 条到 CSV (累计: {total_collected})")

                    if page_num < cat_pages:
                        delay = random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX)
                        await asyncio.sleep(delay)

                # 分类间额外等待
                if i < len(CATEGORIES) - 1:
                    extra = random.uniform(2.0, 4.0)
                    await asyncio.sleep(extra)

            await browser.close()

    total_time = time.time() - total_start
    print("\n" + "=" * 60)
    print("采集完成！")
    print(f"本次新增: {total_collected} 条")
    if CSV_FILE.exists():
        print(f"CSV 总计: {CSV_FILE} (含历史数据)")
    print(f"下载图片: {sum(1 for p in Path(IMAGES_DIR).glob('*.webp'))}")
    print(f"总耗时: {total_time:.1f}s")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(run_scraper())
