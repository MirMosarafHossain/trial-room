import json
import os
import re
from urllib.parse import quote_plus, urlparse
import httpx
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/129.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


def detect_store(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().replace("www.", "")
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
        ("tatacliq", "Tata CLiQ"),
        ("zepto", "Zepto"),
        ("zepeto", "Zepeto"),
        ("blinkit", "Blinkit"),
        ("bigbasket", "BigBasket"),
        ("jiomart", "JioMart"),
        ("nykaa", "Nykaa"),
        ("urbanic", "Urbanic"),
        ("hm.com", "H&M"),
        ("uniqlo", "Uniqlo"),
        ("reliance", "Reliance Trends"),
    ]:
        if key in host:
            return label
    return host.split(".")[0].capitalize() if host else "Online Store"


def detect_category(text: str) -> str:
    t = text.lower()
    if re.search(r"handbag|baguette|backpack|tote|sling|purse|wallet|clutch|duffel|luggage|\bbag\b|\bbelt\b", t):
        return "belt_bag"
    if re.search(r"glove|mitten|hand-warmer|watch|bracelet|bangle|\bring\b|wristband|arm|sleeve", t):
        return "handwear"
    if re.search(r"\bcap\b|\bhat\b|beanie|helmet|sunglass|eyewear|goggle|headband|turban|spectacle|glass|earring|necklace|chain|pendant|choker|jewel|scarf|stole|muffler|dupatta|tie|bowtie", t):
        return "headwear"
    if re.search(r"shoe|sneaker|boot|sandal|slipper|loafer|heel|flat|flip-flop|sock|stocking|footwear", t):
        return "footwear"
    if re.search(r"pant|jean|trouser|cargo|chino|jogger|denim|bottom|short|skirt|legging|trackpant", t):
        return "lower_body"
    if re.search(r"kurti|kurta|dress|saree|gown|jumpsuit|lehenga|anarkali|ethnic", t):
        return "dresses"
    return "upper_body"


def default_size_chart(category: str):
    if category == "lower_body":
        return [
            {"size": "30", "waistIn": 30, "lengthIn": 39.5},
            {"size": "32", "waistIn": 32, "lengthIn": 40.5},
            {"size": "34", "waistIn": 34, "lengthIn": 41.5},
            {"size": "36", "waistIn": 36, "lengthIn": 42.0},
            {"size": "38", "waistIn": 38, "lengthIn": 42.5},
        ]
    if category in ("footwear", "handwear", "headwear", "belt_bag"):
        return [
            {"size": "Free / Standard", "chestIn": 0, "lengthIn": 0},
        ]
    return [
        {"size": "S", "chestIn": 37.0, "lengthIn": 27.0},
        {"size": "M", "chestIn": 39.5, "lengthIn": 28.0},
        {"size": "L", "chestIn": 42.0, "lengthIn": 29.0},
        {"size": "XL", "chestIn": 44.5, "lengthIn": 30.0},
        {"size": "2XL", "chestIn": 47.0, "lengthIn": 31.0},
    ]


def _normalize_url(u: str) -> str:
    if not u:
        return ""
    u = u.strip().replace("\\u002F", "/").replace("\\/", "/")
    if u.startswith("//"):
        return "https:" + u
    return u


def _extract_store_image(raw_html: str, store: str) -> str:
    # Store-specific CDN patterns inside embedded scripts / __myx / JSON state
    patterns = [
        # Myntra high-res product images
        r'https?://assets\.myntassets\.com/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
        # Flipkart product images
        r'https?://rukminim\d*\.flixcart\.com/image/[^"\'\s<>\\]+',
        # Amazon product images
        r'https?://m\.media-amazon\.com/images/I/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
        # AJIO images
        r'https?://assets\.ajio\.com/medias/sys_master/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
        # Meesho images
        r'https?://images\.meesho\.com/images/products/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
        # Zara images
        r'https?://static\.zara\.net/assets/public/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
        # Tata CLiQ images
        r'https?://img\.tatacliq\.com/images/[^"\'\s<>\\]+?\.(?:jpg|jpeg|webp|png)',
    ]
    for pat in patterns:
        matches = re.findall(pat, raw_html, flags=re.IGNORECASE)
        for m in matches:
            url = _normalize_url(m)
            # Skip tiny icons, logos, sprites, placeholders
            if any(skip in url.lower() for skip in ("logo", "icon", "sprite", "placeholder", "banner", "swatch")):
                continue
            # Clean Myntra resize placeholders like ($height)/($width)
            url = url.replace("($height)", "1080").replace("($width)", "810").replace("($qualityPercentage)", "85")
            url = url.replace("{@height}", "832").replace("{@width}", "832").replace("{@quality}", "85")
            if url.startswith("http"):
                return url
    return ""


def _extract_fabric(raw_text: str) -> str:
    patterns = [
        r"(100%\s*(?:pure\s*)?(?:cotton|linen|silk|wool|polyester|viscose|rayon|denim|nylon|leather|fleece))",
        r"(pure\s+(?:cotton|silk|linen|wool|leather|khadi|chiffon|georgette|crepe))",
        r"((?:cotton|linen|silk|wool|polyester|denim|fleece|velvet|satin|leather|canvas|nylon|spandex|lycra)\s+blend)",
    ]
    for pat in patterns:
        m = re.search(pat, raw_text, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip().title()
    return ""


async def _fetch_html(url: str) -> str:
    # Optional ScraperAPI fallback for heavily bot-protected stores
    scraper_key = os.getenv("SCRAPER_API_KEY", "").strip()
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=20.0) as client:
        try:
            resp = await client.get(url)
            if resp.status_code == 200 and len(resp.text) > 1500 and any(k in resp.text for k in ("og:image", "twitter:image", "assets.myntassets.com", "rukminim", "m.media-amazon.com", "assets.ajio.com", "images.meesho.com", "static.zara.net", "img.tatacliq.com")):
                return resp.text
        except Exception:
            pass
        if scraper_key:
            proxy_url = f"https://api.scraperapi.com?api_key={scraper_key}&url={quote_plus(url)}"
            resp = await client.get(proxy_url, timeout=45.0)
            resp.raise_for_status()
            return resp.text
    # Final plain attempt so caller gets a clean error if blocked
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def scrape_product(url: str) -> dict:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    store = detect_store(clean_url)
    title = ""
    image_url = ""
    price = ""
    raw_html = ""
    fabric = ""

    try:
        raw_html = await _fetch_html(clean_url)
        soup = BeautifulSoup(raw_html, "html.parser")

        # 1. JSON-LD Product Schema
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "{}")
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if isinstance(item, dict) and item.get("@type") == "Product":
                        title = title or str(item.get("name") or "").strip()
                        img = item.get("image")
                        if isinstance(img, list) and img:
                            image_url = image_url or _normalize_url(str(img[0]))
                        elif isinstance(img, str):
                            image_url = image_url or _normalize_url(img)
                        offers = item.get("offers")
                        if isinstance(offers, dict) and offers.get("price"):
                            curr = offers.get("priceCurrency", "INR")
                            symbol = "₹" if curr == "INR" else f"{curr} "
                            price = f"{symbol}{offers['price']}"
                        desc = str(item.get("description") or "")
                        if desc and not fabric:
                            fabric = _extract_fabric(desc)
            except Exception:
                continue

        # 2. OpenGraph / Twitter meta tags
        if not title:
            for attr, val in [("property", "og:title"), ("name", "twitter:title")]:
                tag = soup.find("meta", attrs={attr: val})
                if tag and tag.get("content"):
                    title = tag["content"].strip()
                    break
        if not image_url:
            for attr, val in [("property", "og:image"), ("property", "og:image:secure_url"), ("name", "twitter:image")]:
                tag = soup.find("meta", attrs={attr: val})
                if tag and tag.get("content"):
                    image_url = _normalize_url(tag["content"].strip())
                    break

        # 3. Store-specific CDN image regex extraction
        if not image_url:
            image_url = _extract_store_image(raw_html, store)

        # 3b. Universal fallback for ANY website (Zepto, Blinkit, BigBasket, JioMart, custom stores)
        if not image_url:
            for img in soup.find_all("img"):
                cand = img.get("src") or img.get("data-src") or img.get("data-original") or ""
                cand = _normalize_url(cand)
                if not cand.startswith("http"):
                    continue
                low = cand.lower()
                if any(skip in low for skip in ("logo", "icon", "sprite", "svg", "avatar", "banner", "placeholder", "pixel", "1x1", "badge")):
                    continue
                if any(ext in low for ext in (".jpg", ".jpeg", ".webp", ".png")):
                    image_url = cand
                    break

        # 4. Fabric extraction from title / page text
        if not fabric:
            fabric = _extract_fabric(title + " " + soup.get_text(" ", strip=True)[:8000])
    except Exception:
        pass

    # 4b. Secondary backup via Microlink if ScraperAPI is degraded
    if not image_url:
        try:
            async with httpx.AsyncClient(timeout=20.0) as mc:
                mr = await mc.get(f"https://api.microlink.io?url={quote_plus(clean_url)}")
                if mr.status_code == 200:
                    md = mr.json().get("data") or {}
                    mimg = (md.get("image") or {}).get("url") or ""
                    if mimg and mimg.startswith("http"):
                        image_url = _normalize_url(mimg)
                    if not title and md.get("title"):
                        title = str(md["title"]).strip()
        except Exception:
            pass

    # Reject bot-block pages like 'Site Maintenance' and retry once with Indian IP
    if title and any(b in title.lower() for b in ("site maintenance", "access denied", "attention required", "robot check")):
        title = ""
        image_url = ""
        price = ""
        sk = os.getenv("SCRAPER_API_KEY", "").strip()
        if sk:
            try:
                async with httpx.AsyncClient(timeout=45.0) as rc:
                    rr = await rc.get(f"https://api.scraperapi.com?api_key={sk}&url={quote_plus(clean_url)}&country_code=in&render=true")
                    if rr.status_code == 200 and "site maintenance" not in rr.text.lower()[:2000]:
                        rs = BeautifulSoup(rr.text, "html.parser")
                        og_t = rs.find("meta", attrs={"property": "og:title"})
                        og_i = rs.find("meta", attrs={"property": "og:image"})
                        if og_t and og_t.get("content"): title = og_t["content"].strip()
                        if og_i and og_i.get("content"): image_url = _normalize_url(og_i["content"].strip())
                        if not image_url: image_url = _extract_store_image(rr.text, store)
            except Exception:
                pass

    # 5. Fallback title from URL slug
    if not title:
        parts = [p for p in urlparse(clean_url).path.split("/") if len(p) > 3 and p.lower() != "buy"]
        if parts:
            title = max(parts, key=len).replace("-", " ").title()

    category = detect_category(f"{clean_url} {title}")
    return {
        "store": store,
        "url": clean_url,
        "title": title or "Online Product",
        "price": price,
        "image_url": image_url,
        "fabric": fabric,
        "category": category,
        "size_chart": default_size_chart(category),
    }





