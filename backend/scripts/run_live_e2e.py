r"""
Live End-to-End Verification & Sample Generator.

Runs two genuine end-to-end workflows against the real FastAPI app, Neon PostgreSQL
(SQLAlchemy + PostgresSaver + PostgresStore), Gemini (primary LLM), and Adzuna Jobs API:
1. Clear request -> Plan approval -> Real Adzuna -> Real Gemini Report + PDF -> samples/clear_request/
2. Ambiguous request -> Clarification interrupt -> Plan approval/edit interrupt -> Real Adzuna -> Real Gemini Report -> samples/ambiguous_request/

Conserves Adzuna quota: uses only 2 live Adzuna API calls total.
"""

import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

ROOT_DIR = Path(__file__).resolve().parents[2]
SAMPLES_DIR = ROOT_DIR / "samples"


def _poll_until(client: TestClient, headers: dict[str, str], run_id: str, targets: set[str], timeout_s: int = 90) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        res = client.get(f"/api/v1/research/{run_id}", headers=headers)
        res.raise_for_status()
        data = res.json()
        if data["status"] in targets or data["status"] in ("failed", "insufficient_data"):
            return data
        time.sleep(1.5)
    raise TimeoutError(f"Run {run_id} did not reach {targets} within {timeout_s}s.")


def main() -> int:
    email = f"e2e_{uuid4().hex[:8]}@example.com"
    with TestClient(app) as client:
        # 1. Health & Auth
        health = client.get("/health")
        health.raise_for_status()
        print("Health:", health.json())

        reg = client.post("/api/v1/auth/register", json={"email": email, "password": "LiveE2EPassword123!"})
        reg.raise_for_status()
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Live Clear Request
        clear_payload = {
            "original_request": "Research the market for mid-level Python backend developers in Bengaluru, India, for the latest available 90-day period. Include advertised salary ranges in INR, in-demand skills and leading employers.",
            "role": "Python Backend Developer",
            "location": "Bengaluru, India",
            "seniority": "mid",
            "currency": "INR",
            "date_range": "90d",
        }
        c_res = client.post("/api/v1/research", headers=headers, json=clear_payload)
        c_res.raise_for_status()
        clear_id = c_res.json()["id"]

        paused_plan = _poll_until(client, headers, clear_id, {"pending_plan_approval"})
        assert paused_plan["status"] == "pending_plan_approval", paused_plan

        res_approve = client.post(
            f"/api/v1/research/{clear_id}/resume",
            headers=headers,
            json={"resume_data": {"approved": True, "edits": {}}},
        )
        res_approve.raise_for_status()

        clear_done = _poll_until(client, headers, clear_id, {"completed", "completed_limited"})
        assert clear_done["status"] in ("completed", "completed_limited"), clear_done

        clear_report = client.get(f"/api/v1/research/{clear_id}/report", headers=headers).json()
        clear_pdf = client.get(f"/api/v1/research/{clear_id}/export/pdf", headers=headers)
        clear_pdf.raise_for_status()
        assert len(clear_pdf.content) > 1000
        print(f"Clear E2E OK: status={clear_done['status']}, postings={clear_done['postings_fetched']}, provider={clear_done['actual_provider_used']}, pdf_bytes={len(clear_pdf.content)}")

        clear_dir = SAMPLES_DIR / "clear_request"
        clear_dir.mkdir(parents=True, exist_ok=True)
        (clear_dir / "request.json").write_text(json.dumps(clear_payload, indent=2), encoding="utf-8")
        (clear_dir / "final_report.json").write_text(json.dumps(clear_report["report_json"], indent=2), encoding="utf-8")
        (clear_dir / "final_report.md").write_text(clear_report["report_markdown"] or "", encoding="utf-8")
        (clear_dir / "README.md").write_text(
            "# Clear Request Sample Run (Live E2E Output)\n\n"
            f"Generated live on {clear_done['updated_at']} via FastAPI + LangGraph + Gemini (`{clear_done['actual_provider_used']}`) + Adzuna.\n\n"
            "- `request.json`: Clear input request.\n"
            "- `final_report.json`: Validated `MarketBriefReport` JSON with real Adzuna evidence URLs.\n"
            "- `final_report.md`: Rendered Markdown brief.\n",
            encoding="utf-8",
        )

        # 3. Live Ambiguous Request
        ambig_payload = {"original_request": "Research developer hiring in India."}
        a_res = client.post("/api/v1/research", headers=headers, json=ambig_payload)
        a_res.raise_for_status()
        ambig_id = a_res.json()["id"]

        paused_clarify = _poll_until(client, headers, ambig_id, {"pending_clarification"})
        assert paused_clarify["status"] == "pending_clarification", paused_clarify

        clarify_answers = {
            "role": "Python Backend Developer",
            "location": "Bengaluru, India",
            "seniority": "mid",
            "currency": "INR",
        }
        client.post(
            f"/api/v1/research/{ambig_id}/resume",
            headers=headers,
            json={"resume_data": clarify_answers},
        ).raise_for_status()

        paused_ambig_plan = _poll_until(client, headers, ambig_id, {"pending_plan_approval"})
        assert paused_ambig_plan["status"] == "pending_plan_approval", paused_ambig_plan

        client.post(
            f"/api/v1/research/{ambig_id}/resume",
            headers=headers,
            json={"resume_data": {"approved": True, "edits": {"seniority": "mid"}}},
        ).raise_for_status()

        ambig_done = _poll_until(client, headers, ambig_id, {"completed", "completed_limited"})
        assert ambig_done["status"] in ("completed", "completed_limited"), ambig_done
        ambig_report = client.get(f"/api/v1/research/{ambig_id}/report", headers=headers).json()
        print(f"Ambiguous E2E OK: status={ambig_done['status']}, postings={ambig_done['postings_fetched']}, provider={ambig_done['actual_provider_used']}")

        ambig_dir = SAMPLES_DIR / "ambiguous_request"
        ambig_dir.mkdir(parents=True, exist_ok=True)
        (ambig_dir / "request.json").write_text(json.dumps(ambig_payload, indent=2), encoding="utf-8")
        (ambig_dir / "clarification_questions.json").write_text(
            json.dumps(paused_clarify["clarification_data"], indent=2), encoding="utf-8"
        )
        (ambig_dir / "clarification_answers.json").write_text(
            json.dumps(clarify_answers, indent=2), encoding="utf-8"
        )
        (ambig_dir / "search_plan.json").write_text(
            json.dumps(paused_ambig_plan["search_plan"], indent=2), encoding="utf-8"
        )
        (ambig_dir / "final_report.json").write_text(
            json.dumps(ambig_report["report_json"], indent=2), encoding="utf-8"
        )
        (ambig_dir / "final_report.md").write_text(
            ambig_report["report_markdown"] or "", encoding="utf-8"
        )
        (ambig_dir / "README.md").write_text(
            "# Ambiguous Request Sample Run (Live E2E Output)\n\n"
            f"Generated live on {ambig_done['updated_at']} via FastAPI + LangGraph (`PostgresSaver`) + Gemini + Adzuna.\n\n"
            "Demonstrates both HITL `interrupt()` pauses (`clarification_questions.json` -> `clarification_answers.json` -> `search_plan.json`) on the same `thread_id`.\n",
            encoding="utf-8",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
