# Trial Room — Full VS Code Project

This package includes the complete **Trial Room** frontend web app (with all sample images embedded) and the **FastAPI** backend starter.

## Folder Structure
- `frontend/index.html` — Complete interactive Trial Room web app (Auth, XS–7XL Fit Engine, Orbit Tilt, Download, Pop-Art Theme, AI Stylist Panel).
- `backend/` — FastAPI starter (`main.py`, `scraper.py`, `fit_engine.py`, `vton_service.py`, `requirements.txt`, `.env.example`).
- `.vscode/` — Pre-configured VS Code settings for Live Server (`http://127.0.0.1:5500`).

## How to Run in VS Code

### 1. Run Frontend (Easy Way)
1. Unzip this folder and open `trial-room-project` in **VS Code**.
2. Install the **Live Server** extension (recommended automatically).
3. Right-click `frontend/index.html` -> **Open with Live Server**.
4. Or run in terminal without extensions:
   ```bash
   python -m http.server 5500 --directory frontend
   ```
   Then open `http://localhost:5500`.

### 2. Run Backend (Optional — for live scraping & VTON GPU API)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Mac/Linux:
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # On Mac/Linux: cp .env.example .env
uvicorn main:app --reload --port 8000
```
API runs at `http://localhost:8000` (docs at `http://localhost:8000/docs`).
