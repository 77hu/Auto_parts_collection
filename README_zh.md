<p align="right"><a href="README.md">English</a> | <b>中文</b></p>

# 汽车配件采集
乌兹别克斯坦汽配电商数据采集器，基于httpx + Playwright实现exzap.uz商品数据批量抓取。  
本项目面向汽配行业数据收集场景，使用httpx异步HTTP客户端 + Playwright headless浏览器组合，批量抓取exzap.uz汽配商品数据（名称、价格、OE编号、图片、链接），并将图片下载到本地，最终输出结构化CSV数据。  
项目实现反反爬策略、断点续爬和图片批量下载功能。

# 时间表
#### 2025.05.28
初版项目搭建，确定httpx + Playwright技术路线  
#### 2025.05.29
完成scraper.py爬虫脚本（~19KB）  
#### 2025.05.30
实现反反爬策略（UA伪装/navigator注入/随机滚动）  
#### 2025.05.31
实现断点续爬机制（基于category+page增量采集）  
#### 2025.06.01
完成图片批量下载和CSV输出，首次运行成功  
#### 2025.06.02
优化数据格式，产出products.csv（~26KB）

# 目录
<a href="#1-项目介绍">1 项目介绍</a>  
- <a href="#关于汽配数据采集">1.1 关于汽配数据采集</a>  
- <a href="#目录结构">1.2 目录结构</a>  
- <a href="#依赖">1.3 依赖</a>  
- <a href="#系统架构">1.4 系统架构</a>  

<a href="#如何使用">2 如何使用</a>  
- <a href="#安装依赖">2.1 安装依赖</a>  
- <a href="#运行爬虫">2.2 运行爬虫</a>  
- <a href="#查看结果">2.3 查看结果</a>  

<a href="#开发说明">3 开发说明</a>  

<a href="#已知问题">4 已知问题</a>  


# 1 项目介绍
## 1.1 关于汽配数据采集
汽配行业需要大量的OE（Original Equipment）编号、价格、图片等数据用于产品目录建设和比价分析。exzap.uz是乌兹别克斯坦的汽配电商平台，涵盖丰富的汽配商品信息。

目前常见的方案对比：

| 方法名称 | 相关要点 |
| ------ | ------ |
| 手动采集 | 效率低，容易遗漏字段，无法批量处理 |
| 平台API | 大多数汽配平台不提供公开API |
| 传统爬虫 | exzap.uz使用JS渲染页面，简单HTTP请求无法获取完整数据 |
| 浏览器自动化+异步HTTP | 本项目采用的方案，Playwright渲染页面 + httpx并发请求 |

本项目使用**httpx异步HTTP + Playwright headless**方案，支持：
- 按分类遍历，逐页抓取商品数据
- 反反爬策略（UA伪装、navigator注入、随机滚动）
- 断点续爬（基于category+page增量采集）
- 图片批量下载到本地

## 1.2 目录结构
| 序号 | 文件名称 | 说明 |
| ------ | ------ | ------ |
| 1 | `scraper.py` | 主爬虫脚本（~19KB） |
| 2 | `products.csv` | 输出数据（~26KB） |
| 3 | `images/` | 商品图片目录（~1.3MB） |

## 1.3 依赖
```
pip install httpx playwright
playwright install chromium
```

## 1.4 系统架构
```
分类遍历 → FOR EACH category, page:
    │
    ├── 检查 (category, page) 是否已采集 → 是则SKIP
    │
    ├── Playwright渲染页面
    │     ├── 注入反反爬JS
    │     ├── 设置UA (Chrome 125)
    │     ├── 设置Accept-Language: ru-RU
    │     └── 随机滚动
    │
    ├── httpx.AsyncClient并发请求
    │     └── 提取商品卡片数据
    │
    └── 写入CSV（追加模式）
          ↓
        下载图片 → images/

CSV输出:
┌────────────────────────────────────────────────┐
│ category | page | price | product_name          │
│ oe_number | image_url | image_local | product_url│
└────────────────────────────────────────────────┘
```

# 2 如何使用
## 2.1 安装依赖
```
pip install httpx playwright
playwright install chromium
```

## 2.2 运行爬虫
```
python scraper.py
```
爬虫按分类遍历，自动跳过已采集页面，支持中断后继续。

## 2.3 查看结果
- CSV数据：`products.csv`（category/page/price/product_name/oe_number等8列）
- 商品图片：`images/`目录

# 3 开发说明
- 反反爬策略：
  - 自定义User-Agent（Chrome 125.0.0.0）
  - 隐藏`navigator.webdriver`属性
  - 伪造navigator plugins、languages、platform
  - 随机页面滚动行为
- 断点续爬：读取已有CSV记录，自动跳过(category, page)对
- 异步并发：httpx.AsyncClient实现高并发请求

# 4 已知问题
1. 目标网站exzap.uz可能更新页面结构，需要调整CSS选择器
2. 大量请求可能触发网站速率限制，需要控制并发频率
3. 图片下载没有重试机制，网络不稳定时可能丢失部分图片
