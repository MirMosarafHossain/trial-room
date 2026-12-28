import os
import httpx


async def run_virtual_tryon(person_image_b64: str, garment_image_url: str, category: str) -> dict:
    """
    Smart VTON router:
    - upper_body / lower_body / dresses -> IDM-VTON (fal-ai/idm-vton or Replicate)
    - footwear / handwear / headwear / belt_bag -> General multi-image edit model (FAL_EDIT_MODEL)
    """
    provider = os.getenv("VTON_PROVIDER", "fal").lower()
    fal_key = os.getenv("FAL_KEY", "").strip()
    rep_key = os.getenv("REPLICATE_API_TOKEN", "").strip()
    fal_edit_model = os.getenv("FAL_EDIT_MODEL", "fal-ai/flux-pro/kontext/max").strip()

    is_accessory = category in ("footwear", "handwear", "headwear", "belt_bag")

    if provider == "fal" and fal_key:
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
            if not is_accessory:
                resp = await client.post(
                    "https://fal.run/fal-ai/idm-vton",
                    headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                    json={
                        "human_image_url": person_image_b64,
                        "garment_image_url": garment_image_url,
                        "category": category,
                    },
                )
                if resp.status_code != 200:
                    return {"status": "error", "message": f"fal.ai ({resp.status_code}): {resp.text[:160]}"}
                data = resp.json()
                return {"status": "ok", "provider": "fal", "image_url": data["image"]["url"]}
            else:
                target_map = {
                    "footwear": "feet naturally as worn footwear",
                    "handwear": "hands/wrists naturally",
                    "headwear": "head naturally",
                    "belt_bag": "waist/shoulder/hand naturally as styled",
                }
                prompt = (
                    f"Place the exact product from the second reference image onto the person's "
                    f"{target_map.get(category, 'body naturally')}, keeping the person's face, pose, "
                    f"and background unchanged with realistic lighting and shadows."
                )
                resp = await client.post(
                    f"https://fal.run/{fal_edit_model}",
                    headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                    json={
                        "image_url": person_image_b64,
                        "reference_image_url": garment_image_url,
                        "prompt": prompt,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                img = (data.get("images") or [data.get("image")])[0]
                return {"status": "ok", "provider": "fal-edit", "image_url": img["url"]}

        except Exception as e:
            return {"status": "error", "message": f"fal.ai error: {type(e).__name__} - {str(e)[:120]}"}

    if provider == "replicate" and rep_key and not is_accessory:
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
        "category": category,
        "message": "Set FAL_KEY (recommended for clothes + accessories) or REPLICATE_API_TOKEN in Render Environment Variables.",
    }

