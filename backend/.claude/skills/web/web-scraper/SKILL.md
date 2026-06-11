---
id: web-web-scraper
name: "Web Scraper"
en_name: "Web Scraper"
emoji: 🕷️
description: "智能网页抓取：静态/动态页面、数据提取、反爬绕过、定时抓取"
category: web
tags: ["web", "scraper", "crawler", "html", "parsing"]
---

## 功能概述

抓取网页内容并提取结构化数据，支持静态页面解析和动态渲染页面抓取。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| HTML 解析 | 从 HTML 中提取元素和数据 | BeautifulSoup4 / parsel |
| 链接抓取 | 提取页面所有链接并去重 | BeautifulSoup4 |
| 动态页面 | 渲染 JavaScript 后抓取 | Playwright / Selenium |
| 表单提交 | 模拟表单填写和提交 | Playwright / requests |
| 分页抓取 | 自动翻页获取全部数据 | 自定义分页逻辑 |
| 反爬绕过 | User-Agent 轮换、代理、延迟 | fake-useragent / 代理池 |
| 图片下载 | 批量下载页面图片 | requests + BeautifulSoup4 |
| 定时抓取 | 周期性抓取任务调度 | schedule / APScheduler |
| RSS 解析 | 抓取和解析 RSS/Atom 订阅 | feedparser |
| 网站地图 | 从 sitemap.xml 获取 URL 列表 | xml.etree / requests |

## 推荐 Python 库

```python
# 1. BeautifulSoup4 + requests - 静态页面（最常用）
#    pip install beautifulsoup4 requests lxml
import requests
from bs4 import BeautifulSoup

# 2. Playwright - 动态页面（推荐）
#    pip install playwright && playwright install
from playwright.sync_api import sync_playwright

# 3. parsel + httpx - 轻量级选择器
#    pip install parsel httpx
from parsel import Selector

# 4. Scrapy - 大型爬虫框架
#    pip install scrapy
#    不适合单文件场景，适合大型爬虫项目
```

## 使用方式

### 静态页面抓取

```python
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from urllib.parse import urljoin

class StaticScraper:
    """静态页面抓取器"""
    
    def __init__(self, headers: Optional[Dict] = None):
        self.session = requests.Session()
        self.session.headers.update(headers or {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
    
    def fetch(self, url: str) -> BeautifulSoup:
        """获取页面并返回 BeautifulSoup 对象"""
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return BeautifulSoup(response.text, "lxml")
    
    def extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """提取页面所有链接（去重，转为绝对 URL）"""
        links = set()
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            absolute = urljoin(base_url, href)
            if absolute.startswith(("http://", "https://")):
                links.add(absolute)
        return sorted(links)
    
    def extract_text(self, soup: BeautifulSoup, selector: str = "body") -> str:
        """按选择器提取纯文本"""
        elements = soup.select(selector)
        return "\n".join(elem.get_text(strip=True) for elem in elements)
    
    def extract_table(self, soup: BeautifulSoup) -> List[Dict]:
        """提取 HTML 表格为字典列表"""
        tables = []
        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True) for th in table.find_all("th")]
            rows = []
            for tr in table.find_all("tr")[1:]:
                cells = tr.find_all(["td", "th"])
                if len(cells) == len(headers):
                    rows.append({
                        headers[i]: cells[i].get_text(strip=True)
                        for i in range(len(headers))
                    })
            if rows:
                tables.append({"headers": headers, "rows": rows})
        return tables

# 使用示例
scraper = StaticScraper()
soup = scraper.fetch("https://example.com")
links = scraper.extract_links(soup, "https://example.com")
```

### 动态页面抓取（Playwright）

```python
from playwright.sync_api import sync_playwright
from typing import Optional

class DynamicScraper:
    """动态页面抓取器（支持 JavaScript 渲染）"""
    
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
    
    def __enter__(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        return self
    
    def __exit__(self, *args):
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
    
    def fetch(self, url: str, wait_selector: Optional[str] = None) -> str:
        """获取页面渲染后的 HTML"""
        page = self.context.new_page()
        page.goto(url, wait_until="networkidle", timeout=30000)
        
        if wait_selector:
            page.wait_for_selector(wait_selector, timeout=10000)
        
        html = page.content()
        page.close()
        return html
    
    def screenshot(self, url: str, output_path: str = "screenshot.png"):
        """页面截图"""
        page = self.context.new_page()
        page.goto(url, wait_until="networkidle")
        page.screenshot(path=output_path, full_page=True)
        page.close()
    
    def click_and_wait(self, url: str, click_selector: str, wait_selector: str) -> str:
        """点击元素后等待内容加载"""
        page = self.context.new_page()
        page.goto(url, wait_until="networkidle")
        page.click(click_selector)
        page.wait_for_selector(wait_selector)
        html = page.content()
        page.close()
        return html

# 使用示例
with DynamicScraper() as scraper:
    html = scraper.fetch("https://example.com", wait_selector=".content")
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.text
```

### 数据提取（CSS 选择器）

```python
def extract_structured_data(url: str) -> Dict:
    """从页面提取结构化数据（适用 Scrapy/parsel）"""
    from parsel import Selector
    import httpx
    
    response = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"})
    sel = Selector(response.text)
    
    return {
        "title": sel.css("title::text").get(),
        "meta_description": sel.css("meta[name=description]::attr(content)").get(),
        "h1_tags": sel.css("h1::text").getall(),
        "all_links": sel.css("a::attr(href)").getall(),
        "images": sel.css("img::attr(src)").getall(),
        "paragraphs": sel.css("p::text").getall(),
    }
```

### 反爬策略

```python
import random
import time
from typing import List

class AntiDetectionMixin:
    """反爬检测工具"""
    
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0",
    ]
    
    @staticmethod
    def random_delay(min_sec: float = 1.0, max_sec: float = 3.0):
        """随机延迟"""
        time.sleep(random.uniform(min_sec, max_sec))
    
    @staticmethod
    def rotate_user_agent() -> str:
        """轮换 User-Agent"""
        return random.choice(AntiDetectionMixin.USER_AGENTS)
    
    @staticmethod
    def get_proxies() -> Dict:
        """代理配置
        返回格式: {"http": "http://proxy:port", "https": "https://proxy:port"}
        """
        return {}  # 需要填充实际的代理地址

# 使用反爬策略
def safe_request(url: str, retries: int = 3) -> Optional[str]:
    """带反爬策略的请求"""
    for i in range(retries):
        try:
            AntiDetectionMixin.random_delay(1, 3)
            headers = {"User-Agent": AntiDetectionMixin.rotate_user_agent()}
            response = requests.get(url, headers=headers, timeout=30)
            if response.status_code == 200:
                return response.text
            elif response.status_code == 429:
                time.sleep(10 * (i + 1))  # 被限速，等待更久
        except requests.RequestException:
            if i == retries - 1:
                return None
    return None
```

### 批量抓取与缓存

```python
import json
from pathlib import Path
import hashlib

class CachedScraper:
    """带磁盘缓存的抓取器"""
    
    def __init__(self, cache_dir: str = ".cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.session = requests.Session()
    
    def _cache_key(self, url: str) -> str:
        return hashlib.md5(url.encode()).hexdigest()
    
    def fetch(self, url: str, force_refresh: bool = False) -> str:
        """获取 URL 内容（优先使用缓存）"""
        cache_file = self.cache_dir / f"{self._cache_key(url)}.html"
        
        if not force_refresh and cache_file.exists():
            return cache_file.read_text(encoding="utf-8")
        
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        
        cache_file.write_text(response.text, encoding="utf-8")
        return response.text
    
    def fetch_batch(self, urls: List[str]) -> Dict[str, str]:
        """批量获取 URL"""
        results = {}
        for url in urls:
            try:
                results[url] = self.fetch(url)
            except Exception as e:
                results[url] = f"ERROR: {str(e)}"
        return results
```

## 示例场景

### 场景 1：商品信息抓取

```python
def scrape_product_info(url: str) -> Dict:
    """抓取电商商品信息"""
    scraper = StaticScraper()
    soup = scraper.fetch(url)
    
    return {
        "title": soup.select_one("h1.product-title")?.get_text(strip=True),
        "price": soup.select_one(".price")?.get_text(strip=True),
        "description": soup.select_one(".product-desc")?.get_text(strip=True),
        "images": [img["src"] for img in soup.select(".gallery img")],
        "specs": scraper.extract_table(soup),
    }
```

### 场景 2：新闻聚合

```python
def aggregate_news(sources: List[str]) -> List[Dict]:
    """聚合多个新闻源"""
    all_articles = []
    scraper = StaticScraper()
    
    for source_url in sources:
        soup = scraper.fetch(source_url)
        articles = soup.select("article, .post, .news-item")
        
        for article in articles[:10]:  # 每个源取前10篇
            title_tag = article.select_one("h2 a, h3 a, .title a")
            if title_tag:
                all_articles.append({
                    "title": title_tag.get_text(strip=True),
                    "url": urljoin(source_url, title_tag["href"]),
                    "source": source_url,
                })
    
    return sorted(all_articles, key=lambda x: x["source"])
```

### 场景 3：定期监控页面变化

```python
import schedule
import time

def monitor_page(url: str, check_interval: int = 3600):
    """监控页面内容变化"""
    previous_hash = None
    
    def check():
        nonlocal previous_hash
        response = requests.get(url)
        current_hash = hashlib.md5(response.text.encode()).hexdigest()
        
        if previous_hash and current_hash != previous_hash:
            print(f"⚠️ 页面已变更: {url}")
        previous_hash = current_hash
    
    schedule.every(check_interval).seconds.do(check)
    
    while True:
        schedule.run_pending()
        time.sleep(60)
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 被反爬拦截 | 轮换 User-Agent、添加随机延迟、使用代理 |
| JavaScript 内容抓不到 | 使用 Playwright/Selenium 渲染后抓取 |
| 中文乱码 | 设置 `response.encoding = response.apparent_encoding` |
| 无限滚动页面 | 使用 Playwright 模拟滚动或捕获 XHR 请求 |
| 验证码 | 使用打码平台或 OCR，或绕过（如使用 API 替代） |
| 登录态维持 | 使用 Session 保持 Cookie，或手动注入 Cookie |