"""Phase 3 backend tests for cancel, retry, delete, CSV export, and comparison insufficiency."""

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

from app.agent.graph import build_research_graph
from app.services import research_runner
from app.services.analysis import analyze_demand, analyze_salaries, compare_location_analyses
from tests.test_phase2_langgraph import _make_fake_toolbox


def _register(client: TestClient, email: str) -> str:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPassword123!"})
    assert res.status_code == 201
    return res.json()["access_token"]


def test_cancel_retry_and_delete_research_run(client: TestClient, monkeypatch) -> None:
    """Paused run can be cancelled, retried as a new run, and deleted safely."""
    tb = _make_fake_toolbox([[]])
    shared_cp = MemorySaver()
    shared_store = InMemoryStore()
    monkeypatch.setattr(
        research_runner,
        "build_research_graph",
        lambda: build_research_graph(checkpointer=shared_cp, store=shared_store, toolbox=tb),
    )
    monkeypatch.setattr(research_runner, "load_user_preferences_from_store", lambda _uid: {})

    token = _register(client, "cancel_retry@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    create_res = client.post(
        "/api/v1/research",
        headers=headers,
        json={"original_request": "Find developers"},
    )
    assert create_res.status_code == 201
    run_id = create_res.json()["id"]

    # Cancel paused run
    cancel_res = client.post(f"/api/v1/research/{run_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    # Retry cancelled run -> creates a fresh run preserving original
    retry_res = client.post(f"/api/v1/research/{run_id}/retry", headers=headers)
    assert retry_res.status_code == 201
    retry_id = retry_res.json()["id"]
    assert retry_id != run_id

    # Delete original cancelled run
    del_res = client.delete(f"/api/v1/research/{run_id}", headers=headers)
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/research/{run_id}", headers=headers).status_code == 404


def test_csv_export_and_comparison_insufficiency(client: TestClient, monkeypatch) -> None:
    """CSV export returns real job rows and location comparison flags 0-posting second locations."""
    comp = compare_location_analyses(
        "Bengaluru, India",
        {"demand": analyze_demand([{"title": "Python Dev"}]), "salary": analyze_salaries([]), "skills": [], "employers": []},
        "NowhereCity",
        {"demand": analyze_demand([]), "salary": analyze_salaries([]), "skills": [], "employers": []},
    )
    assert comp["comparison_insufficient_data"] is True
    assert "Insufficient data" in comp["salary_comparison_note"]

    sample_jobs = [
        {
            "id": "csv-1",
            "title": "Python Engineer",
            "company": {"display_name": "Acme Corp"},
            "location": {"display_name": "Bengaluru, India"},
            "description": "Python FastAPI PostgreSQL",
            "salary_min": 1500000,
            "salary_max": 2000000,
            "redirect_url": "https://adzuna.in/job/csv-1",
        }
    ]
    tb = _make_fake_toolbox([sample_jobs])
    shared_cp = MemorySaver()
    shared_store = InMemoryStore()
    monkeypatch.setattr(
        research_runner,
        "build_research_graph",
        lambda: build_research_graph(checkpointer=shared_cp, store=shared_store, toolbox=tb),
    )
    monkeypatch.setattr(research_runner, "load_user_preferences_from_store", lambda _uid: {})

    token = _register(client, "csv@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    c_res = client.post(
        "/api/v1/research",
        headers=headers,
        json={"original_request": "Research Python Engineer in Bengaluru, India", "role": "Python Engineer", "location": "Bengaluru, India"},
    )
    run_id = c_res.json()["id"]
    client.post(f"/api/v1/research/{run_id}/resume", headers=headers, json={"resume_data": {"approved": True}})

    csv_res = client.get(f"/api/v1/research/{run_id}/export/csv", headers=headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Python Engineer" in csv_res.text
    assert "Acme Corp" in csv_res.text
