import base64
import io
import os
import tempfile
import asyncio
import httpx
from gradio_client import Client, handle_file

def _save_person_b64(b64_str: str, path: str):
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    with open(path, "wb") as f:
        f.write(base64.b64decode(b64_str))

def _file_to_data_url(path: str) -> str:
    try:
        from PIL import Image, ImageFilter
        img = Image.open(path).convert("RGB")
        w, h = img.size
        if w < 1400:
            scale = min(2.0, 2048 / max(w, 1), 2560 / max(h, 1))
            if scale > 1.05:
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=115, threshold=2))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=96, subsampling=0, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        ext = "png" if path.lower().endswith(".png") else "jpeg"
        return f"data:image/{ext};base64,{b64}"

def _make_client(space_id: str) -> Client:
    hf_tok = os.getenv("HF_TOKEN", "").strip()
    if hf_tok:
        try:
            return Client(space_id, hf_token=hf_tok)
        except TypeError:
            return Client(space_id, token=hf_tok)
    return Client(space_id)

def _extract_out(res) -> str:
    out = res[0] if isinstance(res, (list, tuple)) else res
    if isinstance(out, dict):
        out = out.get("path") or out.get("url") or out.get("image") or ""
    if isinstance(out, dict):
        out = out.get("path") or out.get("url") or ""
    return str(out or "")

def _run_hf_sync(person_path: str, garment_path: str) -> dict:
    errs = []
    try:
        cl = _make_client("WeShopAI/WeShopAI-Virtual-Try-On")
        res = cl.predict(handle_file(garment_path), handle_file(person_path), api_name="/generate_image")
        out = _extract_out(res)
        if out and os.path.exists(out):
            return {"status": "ok", "provider": "hf-weshop", "image_url": _file_to_data_url(out)}
    except Exception as e:
        errs.append(f"WeShopAI: {type(e).__name__} {str(e)[:80]}")
    try:
        cl = _make_client("yisol/IDM-VTON")
        res = cl.predict(
            dict={"background": handle_file(person_path), "layers": [], "composite": None},
            garm_img=handle_file(garment_path),
            garment_des="clothing garment",
            is_checked=True,
            is_checked_crop=False,
            denoise_steps=20,
            seed=42,
            api_name="/tryon",
        )
        out = _extract_out(res)
        if out and os.path.exists(out):
            return {"status": "ok", "provider": "hf-idm-vton", "image_url": _file_to_data_url(out)}
    except Exception as e:
        errs.append(f"IDM-VTON: {type(e).__name__} {str(e)[:80]}")
    try:
        cl = _make_client("levihsu/OOTDiffusion")
        res = cl.predict(
            vton_img=handle_file(person_path),
            garm_img=handle_file(garment_path),
            n_samples=1,
            n_steps=20,
            image_scale=2.0,
            seed=-1,
            api_name="/process_hd",
        )
        out = _extract_out(res)
        if out and os.path.exists(out):
            return {"status": "ok", "provider": "hf-ootd", "image_url": _file_to_data_url(out)}
    except Exception as e:
        errs.append(f"OOTD: {type(e).__name__} {str(e)[:80]}")
    msg = " | ".join(errs)[:200]
    return {"status": "error", "message": f"Free GPU busy or daily limit reached. Retry in a minute. ({msg})"}

async def run_virtual_tryon(person_image_b64: str, garment_image_url: str, category: str) -> dict:
    p_tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    g_tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    p_path, g_path = p_tmp.name, g_tmp.name
    p_tmp.close()
    g_tmp.close()
    try:
        if person_image_b64.startswith("http"):
            async with httpx.AsyncClient(timeout=20.0) as cl:
                pr = await cl.get(person_image_b64)
                with open(p_path, "wb") as f:
                    f.write(pr.content)
        else:
            _save_person_b64(person_image_b64, p_path)
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as cl:
            gr = await cl.get(garment_image_url, headers={"User-Agent": "Mozilla/5.0"})
            with open(g_path, "wb") as f:
                f.write(gr.content)
        result = await asyncio.to_thread(_run_hf_sync, p_path, g_path)
        if isinstance(result, dict) and result.get("status") == "ok" and result.get("image_url"):
            try:
                from image_refiner import refine_image_data_url
                result["image_url"] = await asyncio.to_thread(refine_image_data_url, result["image_url"])
            except Exception:
                pass
        return result
    except Exception as e:
        return {"status": "error", "message": f"Free Try-On error: {type(e).__name__} - {str(e)[:120]}"}
    finally:
        for fp in (p_path, g_path):
            try:
                if os.path.exists(fp):
                    os.remove(fp)
            except Exception:
                pass