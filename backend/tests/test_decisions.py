import json
import sqlite3
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app
from app.routers import decisions as decisions_router
from scripts.migrate_sqlite_to_postgres import migrate


def valid_decision_payload() -> dict[str, object]:
    return {
        "title": "Expand the weekday delivery area",
        "decision_date": "2026-10-01",
        "reason": "Customer requests have increased in nearby neighborhoods.",
        "investment": "12500.00",
        "expected_metric_name": "weekly orders",
        "expected_value": "80",
        "unit": "orders",
        "duration_days": 60,
        "confidence": 75,
        "assumptions": [
            {
                "text": "Nearby customers will place recurring orders.",
                "success_check": "At least 60 weekly orders after 60 days.",
            }
        ],
        "known_risks": ["Delivery costs may be higher than expected."],
    }


def test_create_list_view_and_add_correction_note(client) -> None:
    create_response = client.post(
        "/api/decisions", json=valid_decision_payload()
    )

    assert create_response.status_code == 201
    created = create_response.json()
    decision_id = created["id"]
    assert created["title"] == "Expand the weekday delivery area"
    assert created["investment"] == "12500.00"
    assert created["assumptions"][0]["success_check"].startswith("At least 60")
    assert created["known_risks"][0]["text"].startswith("Delivery costs")
    assert created["correction_notes"] == []

    list_response = client.get("/api/decisions")
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [decision_id]

    detail_response = client.get(f"/api/decisions/{decision_id}")
    assert detail_response.status_code == 200
    assert detail_response.json()["expected_metric_name"] == "weekly orders"

    note_response = client.post(
        f"/api/decisions/{decision_id}/correction-notes",
        json={"note_date": "2026-10-15", "text": "The launch date moved by one week."},
    )
    assert note_response.status_code == 201
    assert note_response.json()["note_date"] == "2026-10-15"
    assert note_response.json()["decision_id"] == decision_id

    updated_detail = client.get(f"/api/decisions/{decision_id}").json()
    assert updated_detail["correction_notes"][0]["text"] == (
        "The launch date moved by one week."
    )


def test_unauthenticated_api_request_is_rejected(client) -> None:
    client.headers.pop("Authorization")

    response = client.get("/api/decisions")

    assert response.status_code == 401
    assert response.json()["detail"] == "Enter the app password to continue."


def test_record_outcome_calculates_variance_and_rejects_duplicate(client) -> None:
    decision_id = client.post(
        "/api/decisions", json=valid_decision_payload()
    ).json()["id"]

    response = client.post(
        f"/api/decisions/{decision_id}/outcomes",
        json={
            "outcome_date": "2026-11-01",
            "actual_value": "100",
            "notes": "Observed 100 weekly orders.",
        },
    )

    assert response.status_code == 201
    outcome = response.json()["outcome"]
    assert Decimal(outcome["actual_value"]) == Decimal("100")
    assert Decimal(outcome["difference"]) == Decimal("20")
    assert Decimal(outcome["percentage_difference"]) == Decimal("25")

    duplicate = client.post(
        f"/api/decisions/{decision_id}/outcomes",
        json={"outcome_date": "2026-11-02", "actual_value": "100"},
    )
    assert duplicate.status_code == 409


def test_analysis_saves_ai_result_without_changing_decision(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    decision_id = client.post(
        "/api/decisions", json=valid_decision_payload()
    ).json()["id"]
    client.post(
        f"/api/decisions/{decision_id}/outcomes",
        json={"outcome_date": "2026-11-01", "actual_value": "100"},
    )
    monkeypatch.setattr(
        decisions_router,
        "generate_ai_analysis",
        lambda decision: (
            "Observed facts: Actual was 20 above expected.\n"
            "Possible explanations: Unknown — not enough evidence."
        ),
    )

    response = client.post(f"/api/decisions/{decision_id}/analysis")

    assert response.status_code == 200
    assert response.json()["outcome"]["ai_analysis"].startswith(
        "Observed facts:"
    )
    assert response.json()["title"] == valid_decision_payload()["title"]


def test_analysis_failure_keeps_saved_outcome(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    decision_id = client.post(
        "/api/decisions", json=valid_decision_payload()
    ).json()["id"]
    client.post(
        f"/api/decisions/{decision_id}/outcomes",
        json={"outcome_date": "2026-11-01", "actual_value": "100"},
    )

    response = client.post(f"/api/decisions/{decision_id}/analysis")
    saved = client.get(f"/api/decisions/{decision_id}").json()

    assert response.status_code == 503
    assert "outcome is saved" in response.json()["detail"]
    assert saved["outcome"]["actual_value"] == "100.000000"
    assert saved["outcome"]["ai_analysis"] is None


def test_sqlite_migration_preserves_decision_and_outcome(client, tmp_path) -> None:
    sqlite_path = tmp_path / "legacy.db"
    with sqlite3.connect(sqlite_path) as connection:
        connection.executescript(
            """
            CREATE TABLE decisions (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                decision_date TEXT NOT NULL,
                reason TEXT NOT NULL,
                investment_inr REAL,
                expected_metric_name TEXT NOT NULL,
                expected_value REAL NOT NULL,
                unit TEXT NOT NULL,
                duration_days INTEGER NOT NULL,
                confidence INTEGER,
                assumptions_json TEXT NOT NULL,
                known_risks_json TEXT NOT NULL
            );
            CREATE TABLE outcomes (
                id INTEGER PRIMARY KEY,
                decision_id INTEGER NOT NULL,
                outcome_date TEXT NOT NULL,
                actual_value REAL NOT NULL,
                notes TEXT NOT NULL,
                difference REAL NOT NULL,
                percentage_difference REAL,
                ai_analysis TEXT
            );
            """
        )
        decision = valid_decision_payload()
        connection.execute(
            """
            INSERT INTO decisions (
                id, title, decision_date, reason, investment_inr,
                expected_metric_name, expected_value, unit, duration_days,
                confidence, assumptions_json, known_risks_json
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision["title"],
                decision["decision_date"],
                decision["reason"],
                decision["investment"],
                decision["expected_metric_name"],
                decision["expected_value"],
                decision["unit"],
                decision["duration_days"],
                decision["confidence"],
                json.dumps(decision["assumptions"]),
                json.dumps(decision["known_risks"]),
            ),
        )
        connection.execute(
            """
            INSERT INTO outcomes (
                id, decision_id, outcome_date, actual_value, notes,
                difference, percentage_difference, ai_analysis
            ) VALUES (1, 1, '2026-11-01', 100, 'Measured result', 20, 25, NULL)
            """
        )

    assert migrate(sqlite_path, apply=False) == 1
    assert migrate(sqlite_path, apply=True) == 1

    migrated = client.get("/api/decisions/1").json()
    assert migrated["title"] == decision["title"]
    assert migrated["outcome"]["actual_value"] == "100.000000"
    assert migrated["outcome"]["difference"] == "20.000000"


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("confidence", 101),
        ("confidence", -1),
        ("duration_days", 0),
        ("investment", -1),
        ("assumptions", []),
        ("title", "   "),
    ],
)
def test_invalid_decision_returns_validation_error(
    client, field: str, invalid_value: object
) -> None:
    payload = valid_decision_payload()
    payload[field] = invalid_value

    response = client.post("/api/decisions", json=payload)

    assert response.status_code == 422
    assert "detail" in response.json()


def test_missing_decision_returns_404(client) -> None:
    response = client.get("/api/decisions/999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Decision not found."


def test_correction_note_for_missing_decision_returns_404(client) -> None:
    response = client.post(
        "/api/decisions/999999/correction-notes",
        json={"note_date": "2026-10-15", "text": "Correction note."},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Decision not found."


def test_database_failure_returns_safe_503(client, monkeypatch) -> None:
    def failing_database():
        raise OperationalError("query", {}, Exception("simulated failure"))
        yield

    monkeypatch.setitem(app.dependency_overrides, get_db, failing_database)

    response = client.get("/api/decisions")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The database operation failed. Check the configured PostgreSQL "
        "connection."
    )
    assert "simulated failure" not in response.text
