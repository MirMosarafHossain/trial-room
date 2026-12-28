import os
import httpx

async def run_virtual_tryon(person_image_b64: str, garment_image_url: str, category: str) -> dict:
    fal_key = os.getenv("FAL_KEY", "").strip()
    rep_key = os.getenv("REPLICATE_API_TOKEN", "").strip()
    if fal_key:
        model = os.getenv("FAL_VTON_MODEL", "fal-ai/image-apps-v2/virtual-try-on").strip()
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    f"https://fal.run/{model}",
                    headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                    json={"person_image_url": person_image_b64, "clothing_image_url": garment_image_url},
                )
                if resp.status_code != 200:
                    return {"status": "error", "message": f"fal.ai ({resp.status_code}): {resp.text[:160]}"}
                data = resp.json()
                imgs = data.get("images") or []
                url = imgs[0]["url"] if imgs else (data.get("image") or {}).get("url", "")
                if url:
                    return {"status": "ok", "provider": "fal", "image_url": url}
                return {"status": "error", "message": "fal.ai returned no image URL."}
        except Exception as e:
            return {"status": "error", "message": f"fal.ai error: {type(e).__name__} - {str(e)[:120]}"}
    if rep_key:
        return {"status": "error", "message": "Replicate mode is not enabled yet. Set FAL_KEY."}
    return {"status": "not_configured", "category": category, "message": "Set FAL_KEY in Render Environment Variables."}
