<h1 align="center">🚗 Auto_parts_collection — Auto-Parts E-Commerce Scraper (exzap.uz)</h1>

<p align="center">
  <b>An async web scraper that batch-collects auto-parts product data (name, price, OE number, images) from the exzap.uz marketplace, with anti-bot handling, resumable crawling, and CSV output</b><br>
  <em>httpx async client · Playwright headless rendering · breakpoint resume · batch image download</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/httpx-async-4BA0AA?logoColor=white" alt="httpx">
  <img src="https://img.shields.io/badge/Playwright-headless-2EAD33?logo=playwright&logoColor=white" alt="Playwright">
</p>

<p align="center">
  <b>English</b> | <a href="README_zh.md">中文文档</a>
</p>

---

## What is Auto_parts_collection?

**Auto_parts_collection** is a **web scraper for auto-parts product data** targeting the Uzbekistan e-commerce site **exzap.uz**. Because the site renders product listings with JavaScript, the project combines a **Playwright headless browser** (to render pages and pass anti-bot checks) with an **httpx async client** (for concurrent requests). It walks every category page-by-page, extracts product name, price, **OE (Original Equipment) number**, image URL, and product link, downloads product images locally, and writes a structured **CSV** — with **breakpoint resume** so an interrupted crawl skips already-collected `(category, page)` pairs. It is built for auto-parts catalog building and cross-platform price comparison.

## ✨ Key Features

- 🧩 **Hybrid rendering + async requests** — Playwright renders the JS-driven pages while `httpx.AsyncClient` issues concurrent data requests, handling a site that plain HTTP requests can't scrape.
- 🛡️ **Anti-bot measures** — custom Chrome User-Agent, `navigator.webdriver` hiding, spoofed plugins/languages/platform, and randomized scrolling to mimic a real browser.
- ⏯️ **Breakpoint resume** — reads the existing CSV and skips already-collected `(category, page)` pairs, so crawling is interrupt-safe and incremental.
- 🖼️ **Batch image download** — saves product images locally alongside the structured data.
- 📊 **Structured CSV output** — 8 columns: category, page, price, product name, OE number, image URL, local image path, product URL.

## 🚀 Quick Start

```bash
git clone https://github.com/77hu/Auto_parts_collection.git
cd Auto_parts_collection

pip install httpx playwright
playwright install chromium

python scraper.py        # traverses categories, resumes automatically, writes products.csv + images/
```

## 🏗️ Architecture

```
FOR EACH category, page:
   ├── already collected (category, page)?  → SKIP (resume)
   ├── Playwright render page
   │     ├── inject anti-bot JS
   │     ├── set UA (Chrome 125) + Accept-Language: ru-RU
   │     └── random scroll
   ├── httpx.AsyncClient concurrent requests → extract product cards
   └── append to CSV
         ▼
   download images → images/
```

## 📁 Project Structure

```
Auto_parts_collection/
├── scraper.py        # main scraper (~19 KB)
├── products.csv      # output data (8 columns)
└── images/           # downloaded product images
```

## 🛠️ Tech Stack

`Python 3.10+` · `httpx` (async HTTP) · `Playwright` (headless Chromium) — web scraping, e-commerce data collection, auto parts, OE number extraction, async crawling, anti-bot, breakpoint resume.

## ❓ FAQ

### Why both Playwright and httpx?

exzap.uz renders product data with JavaScript, so a plain HTTP client sees an empty shell. Playwright renders the page (and satisfies browser-fingerprint checks), while httpx handles the high-concurrency data fetching efficiently — combining reliability with speed.

### What is an OE number and why collect it?

An OE (Original Equipment) number uniquely identifies an auto part across marketplaces. Collecting OE numbers alongside price and images enables cross-platform part matching and price comparison — the core value for catalog building.

### How does resume work?

Before crawling a `(category, page)`, the scraper checks the existing `products.csv`; already-present pairs are skipped, so you can stop and restart without duplicating work.

## ⚠️ Known Limitations

- The site's page structure may change, requiring CSS-selector updates.
- Heavy request volume can trigger rate limiting; tune concurrency.
- Image download has no retry, so unstable networks may drop some images.

## 📄 License

For learning and research purposes. Respect the target site's terms of service and robots.txt. © [77hu](https://github.com/77hu)

---

<p align="center">
  If this scraper saved you time, a ⭐ star helps others find it.<br>
  <sub><a href="README_zh.md">中文文档：完整时间表、反反爬策略与系统架构</a></sub>
</p>
