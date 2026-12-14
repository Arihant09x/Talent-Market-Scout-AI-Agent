# Architecture — Talent Market Scout

## 1. High-Level Components

```
[React + Vite Frontend]
        │  HTTPS / JSON (Axios + TanStack Query, JWT Bearer Auth)
        ▼
[FastAPI Backend]
  ├── Auth & User-Scoped REST API (/api/v1/auth, /research, /preferences)
  ├── Centralized LLMService (Primary: Gemini -> Fallback: Groq)
  ├── SQLAlchemy 2.x + Alembic ──► DATABASE_URL (Pooled Neon PostgreSQL)
  └── [Phase 2] LangGraph Agent ──► CHECKPOINT_DATABASE_URL (Direct Neon PostgreSQL)
```

---

## 2. Three Distinct Persistence Layers

Talent Market Scout separates persistence into three clear responsibilities:

1. **Application Persistence (`DATABASE_URL` — Pooled Neon URL)**
   - Managed by SQLAlchemy 2.x and Alembic migrations (`backend/alembic/`).
   - Stores durable business entities:
     - `users`: registered accounts and bcrypt password hashes.
     - `research_runs`: user requests, status, provider audit fields, retry counts, and search plans.
     - `job_postings`: normalized job records with a uniqueness constraint on `(research_id, provider, external_job_id)`.
     - `market_reports`: structured JSON briefs, Markdown reports, and PDF export paths.
     - `research_events`: step-by-step execution audit trail.
   - Uses a **pooled** connection string because FastAPI serves many short-lived HTTP requests.

2. **LangGraph Checkpoints (`CHECKPOINT_DATABASE_URL` — Direct Neon URL)**
   - Implemented via `langgraph-checkpoint-postgres` (`PostgresSaver`).
   - Stores graph execution state per `thread_id` so multi-step agent runs can pause on `interrupt()` (Clarification and Search Plan Approval) and resume reliably via `Command(resume=...)` even after a server restart.
   - Uses a **direct (non-pooled)** connection string because LangGraph's Postgres checkpointer uses prepared statements that are incompatible with transaction-mode PgBouncer pooling.
   - Initialized safely via `.setup()` (never via Alembic).

3. **Long-Term User Preferences (`PostgresStore` + `user_preferences` table)**
   - Persisted per user (`namespace=("preferences", user_id)`) in `PostgresStore` and mirrored in `user_preferences`.
   - Used as suggestions/defaults for new requests without overriding explicit user instructions.

---

## 3. Planned Phase 2 Agent Data Flow

1. User submits a research brief via `POST /api/v1/research`.
2. FastAPI creates a `research_runs` row with a `thread_id` and invokes the LangGraph workflow.
3. **Clarification Node**: Checks if `role`, `location`, or `currency` are ambiguous (using `user_preferences` as defaults). If ambiguous, pauses via LangGraph checkpointing and requests clarification.
4. **Search Planner Node**: Uses `LLMService` (Gemini primary, Groq fallback) to build structured Adzuna queries.
5. **Job Retrieval Node**: Fetches postings via `AdzunaClient` and stores deduplicated rows in `job_postings`.
6. **Analysis & Report Node**: Aggregates salary bands, top employers, and skills, then writes `market_reports` (JSON, Markdown, and ReportLab PDF).
