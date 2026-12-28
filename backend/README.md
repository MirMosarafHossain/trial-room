# Trial Room — FastAPI Backend (Scraper + Fit Engine + AI VTON)

This server powers:
1. **Live product scraping** (`POST /api/scrape`) for Flipkart, Myntra, AJIO, Amazon, Shopee, Savana, ShopClues, Meesho, ZARA (pulls real title, price, `og:image` / JSON-LD image, and category).
2. **AI Virtual Try-On** (`POST /api/tryon`) connecting your live camera / uploaded photo and the scraped garment image to **IDM-VTON / CatVTON** via Fal.ai or Replicate.
3. **Rule-based Fit Engine** supporting both upper-body (`chestIn`) and lower-body (`waistIn`, e.g., cargo pants/jeans).

## Quick Start (3 steps)
```bash
pip install -r requirements.txt
cp .env.example .env   # Add your FAL_KEY or REPLICATE_API_TOKEN
uvicorn main:app --reload --port 8000
```

API docs open automatically at: `http://localhost:8000/docs`
