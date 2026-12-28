import os
import httpx

async def run_virtual_tryon(person_image_b64: str, garment_image_url: str, category: str) -> dict:
    """
    Connects to Fal.ai or Replicate IDM-VTON / CatVTON GPU endpoint.
    Supports category: 'upper_body', 'lower_body', or 'dresses'.
    """
    provider = os.getenv("VTON_PROVIDER", "fal").lower()
    fal_key = os.getenv("FAL_KEY", "").strip()
    rep_key = os.getenv("REPLICATE_API_TOKEN", "").strip()

    if provider == "fal" and fal_key:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                "https://fal.run/fal-ai/idm-vton",
                headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                json={
                    "human_image_url": person_image_b64,
                    "garment_image_url": garment_image_url,
                    "category": category,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return {"status": "ok", "provider": "fal", "image_url": data["image"]["url"]}

    if provider == "replicate" and rep_key:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                "https://api.replicate.com/v1/predictions",
                headers={"Authorization": f"Token {rep_key}", "Content-Type": "application/json"},
                json={
                    "input": {
                        "human_img": person_image_b64,
                        "garm_img": garment_image_url,
                        "category": category,
                    }
                },
            )
            resp.raise_for_status()
            return {"status": "queued", "provider": "replicate", "prediction": resp.json()}

    return {
        "status": "not_configured",
        "message": "Set FAL_KEY or REPLICATE_API_TOKEN in .env to enable live AI garment dressing.",
    }
