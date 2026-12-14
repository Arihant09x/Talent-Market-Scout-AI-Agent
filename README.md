# Talent Market Scout

Talent Market Scout is an AI-powered talent and labour market research platform. Recruiters and talent acquisition teams submit a target role and location, and the platform (starting with Phase 1 foundation here, and full LangGraph agent execution in Phase 2) researches real job postings, analyses demand, salaries, skills, and employers, and generates an evidence-backed market brief.

> **Current Status: Phase 2 (LangGraph Agent + FastAPI Backend Complete)**
> Phase 2 implements the complete `StateGraph` agent with Gemini (primary) + Groq (fallback), Human-in-the-Loop `interrupt()` / `Command(resume=...)` for Clarification and Search Plan Approval, real Adzuna job retrieval (with optional JSearch fallback), deterministic market analysis + Hiring Outlook, LangGraph `Send` parallel batching (>200 postings), `PostgresSaver` + `PostgresStore` persistence, ReportLab PDF export, and background FastAPI execution. Phase 3 will connect the interactive frontend UI.

---

## Architecture Overview

- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Psycopg 3, Alembic, LangChain + LangGraph (LLM service foundation ready for Phase 2).
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React, React Router, TanStack Query, Axios, React Hook Form + Zod, Recharts.
- **Database**: Neon PostgreSQL (pooled URL for `DATABASE_URL`, direct non-pooled URL for `CHECKPOINT_DATABASE_URL`).
- **LLM Providers**:
  - **Primary**: Google Gemini (`gemini-2.5-flash` via `langchain-google-genai`)
  - **Fallback**: Groq (`llama-3.3-70b-versatile` via `langchain-groq`)
- **Jobs Data Provider**: Adzuna Jobs API (primary, optimized with `results_per_page=50` and `max_pages=1` for free-tier 25-call conservation), with optional JSearch (RapidAPI) fallback via `JSEARCH_API_KEY`.

See [docs/architecture.md](docs/architecture.md) for the planned data flow and persistence separation.

---

## Prerequisites

- **Python 3.12**
- **Node.js 20+** and **npm**
- **PostgreSQL** (recommended: free [Neon](https://neon.tech) project, or local Docker via `docker-compose.yml`)
- API credentials (optional for `/health` and UI shell, required for AI/job operations):
  - Google Gemini API key
  - Groq API key
  - Adzuna App ID & App Key

---

## Getting Credentials & Neon Database

### 1. Neon PostgreSQL (Pooled + Direct URLs)
1. Create a free account and project at [https://neon.tech](https://neon.tech).
2. Open **Connection Details** in your Neon dashboard.
3. Copy the **Pooled** connection string (contains `-pooler` in the hostname) and set it as `DATABASE_URL` (for SQLAlchemy application tables).
4. Copy the **Direct** (non-pooled) connection string and set it as `CHECKPOINT_DATABASE_URL` (for Phase 2 LangGraph checkpoints).
> Both variables can point to the same Neon database; you do **not** need a second Neon project.

### 2. Gemini, Groq, and Adzuna Keys
- **Gemini**: Create an API key in [Google AI Studio](https://aistudio.google.com/) → `GEMINI_API_KEY`.
- **Groq**: Create an API key in [Groq Console](https://console.groq.com/) → `GROQ_API_KEY`.
- **Adzuna**: Register an application at [Adzuna Developer Portal](https://developer.adzuna.com/) → `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`.

---

## Quick Start (Windows PowerShell)

For full step-by-step instructions (including Linux/macOS), see [docs/setup.md](docs/setup.md).

### 1. Configure `.env`
```powershell
Copy-Item .env.example .env
```
Fill in `JWT_SECRET_KEY`, `DATABASE_URL`, `CHECKPOINT_DATABASE_URL`, and your API keys in `.env`.

### 2. Backend Setup & Migrations
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
Open a second terminal:
```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL="http://localhost:8000"
npm run dev
```

### 4. Run Tests & Checks
**Backend tests:**
```powershell
cd backend
.\.venv\Scripts\pytest.exe
```

**Frontend typecheck & build:**
```powershell
cd frontend
npm run typecheck
npm run build
```

---

## Deployment Overview

- **Database**: Neon PostgreSQL (pooled `DATABASE_URL` + direct `CHECKPOINT_DATABASE_URL`).
- **Backend**: Deploy `backend/` to **Render** as a Python Web Service (or Docker using `backend/Dockerfile`). Set environment variables from `.env.example`, run `alembic upgrade head`, and start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Frontend**: Deploy `frontend/` to **Vercel** with root directory `frontend`, build command `npm run build`, output directory `dist`, and `VITE_API_BASE_URL` pointing to your Render backend URL.

---

## LangSmith Observability (Optional)

LangSmith tracing is **disabled by default** (`LANGSMITH_TRACING=false`). The application works completely without a LangSmith account. All tracing is backend-only — `LANGSMITH_API_KEY` and related variables must **never** be exposed to the frontend.

### Setup

1. **Create a LangSmith account** at [https://smith.langchain.com/](https://smith.langchain.com/).
2. **Generate an API key** in your LangSmith organization settings (API Keys → Create API Key).
3. **Configure environment variables** in `backend/.env` (server-side only):

   ```env
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=your_langsmith_api_key
   LANGSMITH_ENDPOINT=https://api.smith.langchain.com
   LANGSMITH_PROJECT=talent-market-scout
   LANGSMITH_AGENT_ID=talent-market-scout
   LANGSMITH_AGENT_ENVIRONMENT=local
   ```

4. **Restart the backend** (`uvicorn app.main:app --reload`) and inspect traces under the `talent-market-scout` project in LangSmith.

### What is traced

Each research execution produces a parent trace tagged with `research_id` and `thread_id`, with child traces for:

- Research run creation and request normalization
- Clarity analysis and clarification pause/resume
- Search-plan generation and approval pause/resume
- Adzuna API tool calls (and JSearch fallback when configured)
- Job normalization, deduplication, and posting-count validation
- Retry attempts
- Skill, salary, and employer analysis
- Gemini (primary) and Groq (fallback) LLM calls
- Structured report generation and report persistence

Trace metadata includes `research_id`, `thread_id`, `job_role`, `location`, `llm_provider`, `job_api_provider`, `environment`, and `agent_id`. No secrets, API keys, or applicant data are ever sent to traces.

### Error handling

If LangSmith is temporarily unavailable or misconfigured, the research workflow continues unaffected. Observability failures are logged as diagnostics and never block research execution.

### Verification

Run the tracing verification script from the `backend/` directory:

```powershell
.\.venv\Scripts\python.exe scripts\verify_langsmith_tracing.py
```

This verifies environment loading, tracing enablement, LangChain/LangGraph trace creation, LLM call tracing, Adzuna tool tracing, Groq fallback tracing, and paused/resumed execution traceability.

### Disable tracing

Set `LANGSMITH_TRACING=false` (or omit it) in `backend/.env` and restart the backend. The application works fully without LangSmith.

---

## Generating Sample Runs & Documentation

- **Live End-to-End Sample Generator**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\run_live_e2e.py
  ```
- **Assessment Write-Up**: [docs/assessment-writeup.md](docs/assessment-writeup.md)
- **Playwright Browser Tests**:
  ```powershell
  cd frontend
  npm run test:e2e
  ```
