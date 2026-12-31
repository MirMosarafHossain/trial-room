import base64
import io
import os
import tempfile
from gradio_client import Client, handle_file


def _enabled() -> bool:
    return os.getenv("ENABLE_IMAGE_REFINER", "true").strip().lower() in ("1", "true", "yes", "on")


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


def _pillow_enhance_bytes(raw_bytes: bytes) -> bytes:
    """Fallback local sharpening + sharp JPEG output (runs on Render CPU)."""
    from PIL import Image, ImageFilter

    img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    w, h = img.size
    if w < 1400:
        scale = min(2.0, 2048 / max(w, 1), 2560 / max(h, 1))
        if scale > 1.05:
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.1, percent=110, threshold=2))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=96, subsampling=0, optimize=True)
    return buf.getvalue()


def _to_jpeg_data_url(raw_bytes: bytes) -> str:
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=96, subsampling=0, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"


def _run_hf_realesrgan(input_path: str) -> str:
    """
    Calls a free Hugging Face Real-ESRGAN Space (if REFINER_HF_SPACE is set).
    Keeps face_enhance=False to preserve face, outfit design, logo, and colors.
    """
    space_id = os.getenv("REFINER_HF_SPACE", "").strip()
    if not space_id:
        return ""
    cl = _make_client(space_id)
    api_name = os.getenv("REFINER_API_NAME", "").strip()
    try:
        if api_name:
            res = cl.predict(handle_file(input_path), api_name=api_name)
        else:
            res = cl.predict(handle_file(input_path))
        out = _extract_out(res)
        if out and os.path.exists(out):
            return out
    except Exception:
        pass
    return ""


def refine_image_data_url(data_url: str) -> str:
    """
    Purely additive post-VTON refiner.
    On any error, timeout, or quota limit, returns the exact original data_url.
    """
    if not _enabled() or not data_url or "," not in data_url:
        return data_url

    tmp_in = None
    try:
        _, b64_part = data_url.split(",", 1)
        raw_bytes = base64.b64decode(b64_part)

        # 1) Try free Hugging Face Real-ESRGAN Space (if configured)
        if os.getenv("REFINER_HF_SPACE", "").strip():
            f = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            tmp_in = f.name
            f.write(raw_bytes)
            f.close()

            out_path = _run_hf_realesrgan(tmp_in)
            if out_path and os.path.exists(out_path):
                with open(out_path, "rb") as rf:
                    enhanced_bytes = rf.read()
                return _to_jpeg_data_url(enhanced_bytes)

        # 2) Safe local fallback: Pillow LANCZOS + UnsharpMask sharp JPEG
        return _to_jpeg_data_url(_pillow_enhance_bytes(raw_bytes))
    except Exception:
        # 3) Never break Try-On: return exact original image
        return data_url
    finally:
        if tmp_in and os.path.exists(tmp_in):
            try:
                os.remove(tmp_in)
            except Exception:
                pass