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
    try:
        vton = await run_virtual_tryon(req.person_image_b64, req.garment_image_url, req.category)
    except Exception as e:
        vton = {"status": "error", "message": f"{type(e).__name__}: {str(e)[:180]}"}
    ttl_minutes = int(os.getenv("PHOTO_TTL_MINUTES", "30"))
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).isoformat()
    return {
        "vton": vton,
        "fit": fit,
        "ttl_expires_at": expires_at,
    }

import hashlib
import hmac
import secrets
import httpx

class AuthRegisterReq(BaseModel):
    identifier: str
    name: str
    password: str

class AuthLoginReq(BaseModel):
    identifier: str
    password: str

class AuthLookupReq(BaseModel):
    identifier: str

def _sb_cfg():
    url = os.getenv('SUPABASE_URL', '').strip().rstrip('/')
    if url and not url.startswith('http'):
        url = 'https://' + url
    key = os.getenv('SUPABASE_SERVICE_KEY', '').strip()
    return url, key

def _hash_pw(pw: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 100000).hex()
    return f'{salt}${h}'

def _verify_pw(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split('$')
        cand = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 100000).hex()
        return hmac.compare_digest(cand, h)
    except Exception:
        return False

@app.post('/api/auth/register')
async def api_auth_register(req: AuthRegisterReq):
    url, key = _sb_cfg()
    if not url or not key:
        raise HTTPException(status_code=503, detail='Supabase not configured')
    ident = req.identifier.strip().lower()
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(f'{url}/rest/v1/trial_room_users', headers=hdrs, json={'identifier': ident, 'name': req.name.strip(), 'password_hash': _hash_pw(req.password)})
        if r.status_code in (200, 201):
            return {'status': 'ok', 'identifier': ident, 'name': req.name.strip()}
        if r.status_code == 409:
            return {'status': 'exists', 'identifier': ident, 'name': req.name.strip()}
        raise HTTPException(status_code=502, detail=r.text[:200])

@app.post('/api/auth/lookup')
async def api_auth_lookup(req: AuthLookupReq):
    url, key = _sb_cfg()
    if not url or not key:
        return {'exists': False}
    ident = req.identifier.strip().lower()
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}'}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f'{url}/rest/v1/trial_room_users', headers=hdrs, params={'identifier': f'eq.{ident}', 'select': 'identifier,name'})
        rows = r.json() if r.status_code == 200 else []
        if rows:
            return {'exists': True, 'identifier': rows[0]['identifier'], 'name': rows[0]['name']}
        return {'exists': False}

@app.post('/api/auth/login')
async def api_auth_login(req: AuthLoginReq):
    url, key = _sb_cfg()
    if not url or not key:
        raise HTTPException(status_code=503, detail='Supabase not configured')
    ident = req.identifier.strip().lower()
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}'}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f'{url}/rest/v1/trial_room_users', headers=hdrs, params={'identifier': f'eq.{ident}', 'select': 'identifier,name,password_hash'})
        rows = r.json() if r.status_code == 200 else []
        if not rows:
            raise HTTPException(status_code=404, detail='No account found')
        if not _verify_pw(req.password, rows[0]['password_hash']):
            raise HTTPException(status_code=401, detail='Incorrect password')
        return {'status': 'ok', 'identifier': rows[0]['identifier'], 'name': rows[0]['name']}


@app.post('/api/scrape-debug')
async def api_scrape_debug(req: ScrapeRequest):
    sk = os.getenv('SCRAPER_API_KEY', '').strip()
    info = {'has_scraper_key': bool(sk), 'direct': '', 'scraperapi': '', 'microlink': ''}
    async with httpx.AsyncClient(follow_redirects=True, timeout=25.0) as cl:
        try:
            r1 = await cl.get(req.url, headers={'User-Agent': 'Mozilla/5.0'})
            info['direct'] = f'{r1.status_code} len={len(r1.text)}'
        except Exception as e:
            info['direct'] = f'ERR {type(e).__name__}: {str(e)[:120]}'
        if sk:
            try:
                from urllib.parse import quote_plus
                r2 = await cl.get(f'https://api.scraperapi.com?api_key={sk}&url={quote_plus(req.url)}', timeout=35.0)
                info['scraperapi'] = f'{r2.status_code} len={len(r2.text)} has_img={("myntassets" in r2.text or "og:image" in r2.text)} has_maint={("site maintenance" in r2.text.lower())}'
            except Exception as e:
                info['scraperapi'] = f'ERR {type(e).__name__}: {str(e)[:120]}'
        try:
            from urllib.parse import quote_plus
            r3 = await cl.get(f'https://api.microlink.io?url={quote_plus(req.url)}', timeout=20.0)
            info['microlink'] = f'{r3.status_code} {r3.text[:180]}'
        except Exception as e:
            info['microlink'] = f'ERR {type(e).__name__}: {str(e)[:120]}'
    return info




import json as _json

class StylistReq(BaseModel):
    image_b64: str
    title: str = ""
    fabric: str = ""
    price: str = ""

@app.post("/api/stylist")
async def api_stylist(req: StylistReq):
    gkey = os.getenv("GEMINI_API_KEY", "").strip()
    if not gkey:
        return {"status": "not_configured", "message": "Set GEMINI_API_KEY in Render Environment Variables."}
    raw_b64 = req.image_b64
    mime = "image/jpeg"
    if raw_b64.startswith("data:") and "," in raw_b64:
        head, raw_b64 = raw_b64.split(",", 1)
        if "png" in head:
            mime = "image/png"
    prompt = f"You are a concise, honest fashion stylist. Look closely at this virtual try-on photo of the person wearing: {req.title} ({req.fabric}, {req.price}). Return ONLY valid JSON with these exact keys: vibe (2-3 words), quality (2-3 words), comfort (2-3 words), rating (number 3.5 to 4.9), quote (1 short upbeat honest sentence about how this exact outfit looks on them), verdict (short buy/skip recommendation), colors (3 better alternative color names separated by commas), style_tip (1 short actionable styling tip)."
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gkey}"
    body = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": raw_b64}}]}], "generationConfig": {"response_mime_type": "application/json"}}
    try:
        async with httpx.AsyncClient(timeout=25.0) as cl:
            r = await cl.post(url, json=body)
            if r.status_code != 200:
                return {"status": "error", "message": f"Gemini ({r.status_code})"}
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return {"status": "ok", "stylist": _json.loads(txt)}
    except Exception as e:
        return {"status": "error", "message": str(e)[:120]}
class HistorySaveReq(BaseModel):
    identifier: str
    product_title: str = ''
    product_url: str = ''
    store_name: str = ''
    image_url: str


class HistoryListReq(BaseModel):
    identifier: str


class HistoryDeleteReq(BaseModel):
    identifier: str
    id: int


@app.post('/api/history/save')
async def api_history_save(req: HistorySaveReq):
    url, key = _sb_cfg()
    if not url or not key:
        raise HTTPException(status_code=503, detail='Supabase not configured')
    ident = req.identifier.strip().lower()
    if not ident or not req.image_url:
        raise HTTPException(status_code=400, detail='Missing identifier or image_url')
    hdrs = {
        'apikey': key,
        'Authorization': f'Bearer {key}',
        'Content-Type': 'application/json',
        'Prefer': 'return=representation',
    }
    payload = {
        'identifier': ident,
        'product_title': (req.product_title or '')[:200],
        'product_url': (req.product_url or '')[:500],
        'store_name': (req.store_name or '')[:80],
        'image_url': req.image_url,
    }
    async with httpx.AsyncClient(timeout=25.0) as client:
        r = await client.post(f'{url}/rest/v1/trial_room_history', headers=hdrs, json=payload)
        if r.status_code in (200, 201):
            rows = r.json()
            return {'status': 'ok', 'item': rows[0] if rows else payload}
        raise HTTPException(status_code=502, detail=r.text[:200])


@app.post('/api/history/list')
async def api_history_list(req: HistoryListReq):
    url, key = _sb_cfg()
    if not url or not key:
        return {'status': 'ok', 'items': []}
    ident = req.identifier.strip().lower()
    if not ident:
        return {'status': 'ok', 'items': []}
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}'}
    params = {
        'identifier': f'eq.{ident}',
        'select': 'id,product_title,product_url,store_name,image_url,created_at',
        'order': 'created_at.desc',
        'limit': '30',
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(f'{url}/rest/v1/trial_room_history', headers=hdrs, params=params)
        if r.status_code == 200:
            return {'status': 'ok', 'items': r.json()}
        return {'status': 'ok', 'items': []}


@app.post('/api/history/delete')
async def api_history_delete(req: HistoryDeleteReq):
    url, key = _sb_cfg()
    if not url or not key:
        raise HTTPException(status_code=503, detail='Supabase not configured')
    ident = req.identifier.strip().lower()
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}'}
    params = {'id': f'eq.{req.id}', 'identifier': f'eq.{ident}'}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.delete(f'{url}/rest/v1/trial_room_history', headers=hdrs, params=params)
        if r.status_code in (200, 204):
            return {'status': 'ok'}
        raise HTTPException(status_code=502, detail=r.text[:200])
        class QuotaReq(BaseModel):
    identifier: str


def _daily_limit() -> int:
    try:
        return max(1, int(os.getenv("DAILY_TRYON_LIMIT", "30")))
    except Exception:
        return 30


@app.post('/api/quota/check')
async def api_quota_check(req: QuotaReq):
    limit = _daily_limit()
    url, key = _sb_cfg()
    ident = (req.identifier or '').strip().lower()
    if not url or not key or not ident:
        return {'status': 'ok', 'used': 0, 'limit': limit, 'remaining': limit}
    today = datetime.now(timezone.utc).date().isoformat()
    hdrs = {'apikey': key, 'Authorization': f'Bearer {key}'}
    params = {
        'identifier': f'eq.{ident}',
        'usage_date': f'eq.{today}',
        'select': 'count',
        'limit': '1',
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f'{url}/rest/v1/trial_room_usage', headers=hdrs, params=params)
        rows = r.json() if r.status_code == 200 else []
        used = int(rows[0]['count']) if rows else 0
    return {'status': 'ok', 'used': used, 'limit': limit, 'remaining': max(0, limit - used)}


@app.post('/api/quota/consume')
async def api_quota_consume(req: QuotaReq):
    limit = _daily_limit()
    url, key = _sb_cfg()
    ident = (req.identifier or '').strip().lower()
    if not url or not key or not ident:
        return {'status': 'ok', 'used': 0, 'limit': limit, 'remaining': limit}
    today = datetime.now(timezone.utc).date().isoformat()
    hdrs = {
        'apikey': key,
        'Authorization': f'Bearer {key}',
        'Content-Type': 'application/json',
        'Prefer': 'return=representation',
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(
            f'{url}/rest/v1/trial_room_usage',
            headers={'apikey': key, 'Authorization': f'Bearer {key}'},
            params={'identifier': f'eq.{ident}', 'usage_date': f'eq.{today}', 'select': 'id,count', 'limit': '1'},
        )
        rows = r.json() if r.status_code == 200 else []
        if rows:
            cur = int(rows[0]['count'])
            if cur >= limit:
                raise HTTPException(status_code=429, detail=f'Daily limit reached ({limit}/{limit}). Try again tomorrow!')
            new_cnt = cur + 1
            await client.patch(
                f'{url}/rest/v1/trial_room_usage',
                headers=hdrs,
                params={'id': f"eq.{rows[0]['id']}"},
                json={'count': new_cnt, 'updated_at': datetime.now(timezone.utc).isoformat()},
            )
            return {'status': 'ok', 'used': new_cnt, 'limit': limit, 'remaining': max(0, limit - new_cnt)}
        await client.post(
            f'{url}/rest/v1/trial_room_usage',
            headers=hdrs,
            json={'identifier': ident, 'usage_date': today, 'count': 1},
        )
        return {'status': 'ok', 'used': 1, 'limit': limit, 'remaining': max(0, limit - 1)}
