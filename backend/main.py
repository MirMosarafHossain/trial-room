import os
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from scraper import scrape_product
from fit_engine import calculate_fit
from vton_service import run_virtual_tryon

load_dotenv()

app = FastAPI(title="Trial Room Backend API", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScrapeRequest(BaseModel):
    url: str


class TryOnRequest(BaseModel):
    person_image_b64: str
    garment_image_url: str
    category: str = "upper_body"
    height_cm: float = 173
    weight_kg: float = 68
    fit_pref: str = "regular"
    size_chart: list = []


@app.get("/")
def root():
    return {"status": "ok", "service": "trial-room-api", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "service": "trial-room-api"}


@app.post("/api/scrape")
async def api_scrape(req: ScrapeRequest):
    try:
        product = await scrape_product(req.url)
        return product
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not fetch product page: {str(e)}")


@app.post("/api/tryon")
async def api_tryon(req: TryOnRequest):
    fit = calculate_fit(req.height_cm, req.weight_kg, req.fit_pref, req.category, req.size_chart)
    vton = await run_virtual_tryon(req.person_image_b64, req.garment_image_url, req.category)
    ttl_minutes = int(os.getenv("PHOTO_TTL_MINUTES", "30"))
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).isoformat()
    return {
        "vton": vton,
        "fit": fit,
        "ttl_expires_at": expires_at,
    }
