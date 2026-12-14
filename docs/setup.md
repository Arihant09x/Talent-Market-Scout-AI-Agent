# Setup Guide

## 1. Environment Configuration

Create `.env` from `.env.example` at the repository root:

### Windows PowerShell
```powershell
Copy-Item .env.example .env
```

### Linux / macOS
```bash
cp .env.example .env
```

Edit `.env` and set:
- `JWT_SECRET_KEY`: any long random string for signing JWT tokens.
- `DATABASE_URL`: your **pooled** Neon PostgreSQL connection string (e.g. `postgresql://user:pass@ep-xxx-pooler.region.aws.neon.tech/neondb?sslmode=require`).
- `CHECKPOINT_DATABASE_URL`: your **direct** (non-pooled) Neon PostgreSQL connection string.
- `GEMINI_API_KEY`, `GROQ_API_KEY`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` (optional for `/health` and UI shell; required for Phase 2 AI/job calls).

---

## 2. Backend Setup & Database Migrations

### Windows PowerShell
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Linux / macOS
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Verify the backend is running by visiting `http://localhost:8000/health` or `http://localhost:8000/docs`.

---

## 3. Frontend Setup

Open a second terminal:

### Windows PowerShell
```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL="http://localhost:8000"
npm run dev
```

### Linux / macOS
```bash
cd frontend
npm install
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

Open `http://localhost:5173` in your browser.

---

## 4. Running Tests & Build Checks

### Backend Tests (Pytest)
```powershell
# From repository root (Windows PowerShell)
cd backend
.\.venv\Scripts\pytest.exe -v
```
```bash
# Linux / macOS
cd backend
pytest -v
```

### Frontend Typecheck & Production Build
```powershell
cd frontend
npm run typecheck
npm run build
```
