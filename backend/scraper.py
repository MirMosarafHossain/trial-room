import json
import re
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

def detect_store(url: str) -> str:
    host = urlparse(url).hostname or ""
    host = host.lower().replace("www.", "")
    for key, label in [
        ("flipkart", "Flipkart"),
        ("myntra", "Myntra"),
        ("ajio", "AJIO"),
        ("shopclues", "ShopClues"),
        ("shopee", "Shopee"),
        ("savana", "Savana"),
        ("amazon", "Amazon"),
        ("amzn", "Amazon"),
        ("zara", "ZARA"),
        ("meesho", "Meesho"),
    ]:
        if key in host:
            return label
    return host.split(".")[0].capitalize() if host else "Online Store"

def detect_category(text: str) -> str:
    t = text.lower()
    if re.search(r"pant|jean|trouser|cargo|chino|jogger|denim|bottom", t):
        return "lower_body"
    if re.search(r"kurti|kurta|dress|saree|gown|jumpsuit", t):
        return "dresses"
    return "upper_body"

def default_size_chart(category: str):
    if category == "lower_body":
        return [
            {"size": "30", "waistIn": 30, "lengthIn": 39.5},
            {"size": "32", "waistIn": 32, "lengthIn": 40.5},
            {"size": "34", "waistIn": 34, "lengthIn": 41.5},
            {"size": "36", "waistIn": 36, "lengthIn": 42.0},
        ]
    return [
        {"size": "S", "chestIn": 37.0, "lengthIn": 27.0},
        {"size": "M", "chestIn": 39.5, "lengthIn": 28.0},
        {"size": "L", "chestIn": 42.0, "lengthIn": 29.0},
        {"size": "XL", "chestIn": 44.5, "lengthIn": 30.0},
    ]

async def scrape_product(url: str) -> dict:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    store = detect_store(clean_url)
    title = ""
    image_url = ""
    price = ""

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15.0) as client:
        resp = await client.get(clean_url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

    # 1. Try JSON-LD Product Schema (most reliable on Flipkart/Myntra/Amazon)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and item.get("@type") == "Product":
                    title = title or str(item.get("name") or "")
                    img = item.get("image")
                    if isinstance(img, list) and img:
                        image_url = image_url or str(img[0])
                    elif isinstance(img, str):
                        image_url = image_url or img
                    offers = item.get("offers")
                    if isinstance(offers, dict) and offers.get("price"):
                        curr = offers.get("priceCurrency", "INR")
                        symbol = "₹" if curr == "INR" else f"{curr} "
                        price = f"{symbol}{offers['price']}"
        except Exception:
            continue

    # 2. Fallback to OpenGraph meta tags
    if not title:
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()
    if not image_url:
        og_img = soup.find("meta", property="og:image")
        if og_img and og_img.get("content"):
            image_url = og_img["content"].strip()

    # 3. Fallback title from URL slug
    if not title:
        parts = [p for p in urlparse(clean_url).path.split("/") if len(p) > 3]
        if parts:
            title = max(parts, key=len).replace("-", " ").title()

    category = detect_category(f"{clean_url} {title}")
    return {
        "store": store,
        "url": clean_url,
        "title": title or "Online Product",
        "price": price,
        "image_url": image_url,
        "category": category,
        "size_chart": default_size_chart(category),
    }
