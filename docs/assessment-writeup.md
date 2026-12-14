# Talent Market Scout — Architecture & Assessment Write-Up

## 1. Architecture
Talent Market Scout is an evidence-backed talent and labour market research platform built on a decoupled React + FastAPI + LangGraph architecture:
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Hook Form + Zod, Axios, and Recharts.
- **API Layer**: FastAPI (`backend/app/main.py`) with JWT authentication, user-scoped database access, and `BackgroundTasks` for non-blocking agent execution.
- **Agent Orchestration**: LangGraph `StateGraph` (`backend/app/agent/graph.py`) with typed `AgentState`, conditional routing, and `Send` parallel batch workers for datasets exceeding 200 postings.
- **LLM Strategy**: Centralized `LLMService` (`backend/app/services/llm_service.py`) using **Google Gemini** (`langchain-google-genai`) as primary and **Groq** (`langchain-groq`) as fallback with bounded exponential backoff, structured Pydantic repair, and tool-calling support.
- **Job Retrieval & Analysis**: Adzuna Jobs API exposed as a LangChain `@tool` (with optional JSearch fallback), feeding deterministic Python analysis for demand, currency-separated salary statistics with IQR outlier flagging, skill synonym grouping, employer rankings, and traceable `EV-*` evidence records.
- **Persistence**: Neon PostgreSQL split into pooled `DATABASE_URL` (SQLAlchemy tables: `users`, `user_preferences`, `research_runs`, `job_postings`, `market_reports`, `research_events`) and direct `CHECKPOINT_DATABASE_URL` (`PostgresSaver` checkpoints + `PostgresStore` long-term user preferences).

## 2. Human-in-the-Loop (HITL)
Two real `interrupt()` checkpoints pause execution and persist state by `thread_id`:
1. **Clarification (`collect_clarification`)**: Triggered when role or location is missing/broad (e.g., *"Find developers"*). Generates 1–3 targeted questions and resumes via `Command(resume=...)` on the same `thread_id`.
2. **Search Plan Approval (`request_search_plan_approval`)**: Displays target role, alternative titles, location, keywords, date range, and breadth before calling Adzuna. Users can approve or edit parameters before resuming.

## 3. Failure Modes
- **LLM Provider Failure**: Recoverable Gemini errors (429, 5xx, timeouts) retry with jitter and fall back to Groq; if both fail, the run stops with `status="failed"` without fabricating reports.
- **Adzuna Failure**: 401/403 raises permanent error; 429/5xx retries with Tenacity (and optionally falls back to JSearch if configured).
- **Insufficient Postings**: Broadens search up to 2 retries; if still empty, terminates with `status="insufficient_data"`.
- **Invalid Structured Output**: Bounded JSON-schema repair prompt retries once, then falls back to Groq.
- **Database / Checkpoint Failure**: Health check reports status; errors are logged with secret redaction and surfaced cleanly without leaking stack traces.

## 4. What's Next
- Additional job-board connectors (e.g., Greenhouse/Lever public boards, JSearch primary toggle).
- Time-series market trend tracking across repeated weekly runs.
- Multi-currency FX normalization with dated exchange-rate attribution.
- Automated RAG/agent evaluation harness and LangSmith dataset benchmarks.
