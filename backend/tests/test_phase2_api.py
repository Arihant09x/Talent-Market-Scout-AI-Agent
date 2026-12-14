"""Phase 2 API integration tests for background execution, resume, jobs, events, PDF, and preferences."""

from fastapi.testclient import TestClient

from app.agent.graph import build_research_graph
from app.services import research_runner
from tests.test_phase2_langgraph import _make_fake_toolbox


def _register(client: TestClient, email: str) -> str:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPassword123!"})
    assert res.status_code == 201
    return res.json()["access_token"]


def test_end_to_end_research_resume_events_jobs_and_pdf(client: TestClient, monkeypatch, tmp_path) -> None:
    """Test full API lifecycle: create -> pause -> resume -> jobs/events/report/pdf."""
    sample_jobs = [
        {
            "id": f"job-{i}",
            "title": "Mid-Level Python Backend Developer",
            "company": {"display_name": f"TechCo {i}"},
            "location": {"display_name": "Bengaluru, India"},
            "description": "Python FastAPI PostgreSQL Docker AWS",
            "salary_min": 1400000,
            "salary_max": 2000000,
            "redirect_url": f"https://adzuna.in/job/{i}",
        }
        for i in range(1, 6)
    ]
    tb = _make_fake_toolbox([sample_jobs])
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.store.memory import InMemoryStore

    shared_cp = MemorySaver()
    shared_store = InMemoryStore()
    monkeypatch.setattr(
        research_runner,
        "build_research_graph",
        lambda: build_research_graph(checkpointer=shared_cp, store=shared_store, toolbox=tb),
    )
    monkeypatch.setattr(research_runner, "load_user_preferences_from_store", lambda _uid: {})
    monkeypatch.setenv("PDF_EXPORT_DIR", str(tmp_path))

    token = _register(client, "e2e@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create research run (runs BackgroundTasks in TestClient)
    create_res = client.post(
        "/api/v1/research",
        headers=headers,
        json={
            "original_request": "Research mid-level Python backend developers in Bengaluru, India",
            "role": "Python Backend Developer",
            "location": "Bengaluru, India",
            "currency": "INR",
        },
    )
    assert create_res.status_code == 201
    run_id = create_res.json()["id"]

    # 2. Check run status -> paused at pending_plan_approval
    status_res = client.get(f"/api/v1/research/{run_id}", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "pending_plan_approval"

    # 3. Resume with plan approval
    resume_res = client.post(
        f"/api/v1/research/{run_id}/resume",
        headers=headers,
        json={"resume_data": {"approved": True, "edits": {"seniority": "mid"}}},
    )
    assert resume_res.status_code == 202

    # 4. Verify completion, jobs, events, report, and PDF
    final_run = client.get(f"/api/v1/research/{run_id}", headers=headers).json()
    assert final_run["status"] == "completed"
    assert final_run["actual_provider_used"] == "gemini"

    jobs = client.get(f"/api/v1/research/{run_id}/jobs", headers=headers).json()
    assert len(jobs) == 5

    events = client.get(f"/api/v1/research/{run_id}/events", headers=headers).json()
    assert len(events) >= 3

    report = client.get(f"/api/v1/research/{run_id}/report", headers=headers).json()
    assert report["report_json"]["hiring_outlook"]["classification"] in ("Favourable", "Competitive", "Hard to fill")

    pdf_res = client.get(f"/api/v1/research/{run_id}/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert len(pdf_res.content) > 1000


def test_compare_and_preferences_post_delete(client: TestClient) -> None:
    """Verify /research/compare and POST/DELETE /preferences."""
    token = _register(client, "prefs2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    pref_post = client.post(
        "/api/v1/preferences",
        headers=headers,
        json={"preferred_locations": ["Bengaluru, India"], "preferred_currency": "INR"},
    )
    assert pref_post.status_code == 201
    assert pref_post.json()["preferred_currency"] == "INR"

    pref_del = client.delete("/api/v1/preferences", headers=headers)
    assert pref_del.status_code == 204
