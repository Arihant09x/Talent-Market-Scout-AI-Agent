"""Integration tests for auth, research, preferences, and user isolation."""

from uuid import UUID

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import JobPosting, MarketReport


def _register_and_get_token(client: TestClient, email: str, password: str = "StrongPass123!") -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_auth_register_login_and_me(client: TestClient) -> None:
    """Users can register, log in, and fetch their own profile."""
    token = _register_and_get_token(client, "recruiter@example.com")

    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "recruiter@example.com"

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "recruiter@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()


def test_research_crud_and_user_isolation(client: TestClient, db_session: Session) -> None:
    """Research runs and reports are persisted in DB and strictly scoped to their owner."""
    token_a = _register_and_get_token(client, "usera@example.com")
    token_b = _register_and_get_token(client, "userb@example.com")

    create_res = client.post(
        "/api/v1/research",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "original_request": "Research Senior Python Developers in London, UK",
            "role": "Senior Python Developer",
            "location": "London, UK",
            "currency": "GBP",
        },
    )
    assert create_res.status_code == 201
    run = create_res.json()
    run_id = run["id"]
    assert run["status"] == "pending"
    assert run["primary_provider"] == "gemini"
    assert run["fallback_provider"] == "groq"

    # User A can list and view their research run
    list_res = client.get("/api/v1/research", headers={"Authorization": f"Bearer {token_a}"})
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    get_res = client.get(f"/api/v1/research/{run_id}", headers={"Authorization": f"Bearer {token_a}"})
    assert get_res.status_code == 200

    # Report does not exist yet -> 404
    report_missing = client.get(
        f"/api/v1/research/{run_id}/report",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert report_missing.status_code == 404

    # Insert a report directly in DB and verify User A can read it
    db_report = MarketReport(
        research_id=UUID(run_id),
        report_json={"summary": "Strong demand"},
        report_markdown="# Market Brief\nStrong demand.",
    )
    db_session.add(db_report)
    db_session.commit()

    report_res = client.get(
        f"/api/v1/research/{run_id}/report",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert report_res.status_code == 200
    assert report_res.json()["report_json"]["summary"] == "Strong demand"

    # User B cannot access User A's research run or report
    other_get = client.get(f"/api/v1/research/{run_id}", headers={"Authorization": f"Bearer {token_b}"})
    assert other_get.status_code == 404

    other_report = client.get(
        f"/api/v1/research/{run_id}/report",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert other_report.status_code == 404


def test_preferences_get_and_update(client: TestClient) -> None:
    """Authenticated users can read and update their recruiting preferences."""
    token = _register_and_get_token(client, "prefs@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    get_res = client.get("/api/v1/preferences", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["preferred_locations"] == []

    put_res = client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "preferred_locations": ["London, UK", "Berlin, Germany"],
            "preferred_currency": "EUR",
            "preferred_seniority": "senior",
            "preferred_work_mode": "hybrid",
            "preferred_job_titles": ["Backend Engineer"],
            "skill_alias_preferences": {"k8s": "Kubernetes"},
            "other_preferences": {"include_contract": False},
        },
    )
    assert put_res.status_code == 200
    data = put_res.json()
    assert data["preferred_currency"] == "EUR"
    assert data["preferred_locations"] == ["London, UK", "Berlin, Germany"]


def test_job_posting_uniqueness_constraint(client: TestClient, db_session: Session) -> None:
    """Duplicate (research_id, provider, external_job_id) rows must be rejected."""
    token = _register_and_get_token(client, "jobs@example.com")
    create_res = client.post(
        "/api/v1/research",
        headers={"Authorization": f"Bearer {token}"},
        json={"original_request": "Find DevOps Engineers in Toronto"},
    )
    run_id = UUID(create_res.json()["id"])

    first = JobPosting(
        research_id=run_id,
        provider="adzuna",
        external_job_id="12345",
        title="DevOps Engineer",
    )
    db_session.add(first)
    db_session.commit()

    duplicate = JobPosting(
        research_id=run_id,
        provider="adzuna",
        external_job_id="12345",
        title="DevOps Engineer Duplicate",
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
