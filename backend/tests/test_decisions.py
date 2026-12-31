from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app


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
    create_response = client.post("/decisions", json=valid_decision_payload())

    assert create_response.status_code == 201
    created = create_response.json()
    decision_id = created["id"]
    assert created["title"] == "Expand the weekday delivery area"
    assert created["investment"] == "12500.00"
    assert created["assumptions"][0]["success_check"].startswith("At least 60")
    assert created["known_risks"][0]["text"].startswith("Delivery costs")
    assert created["correction_notes"] == []

    list_response = client.get("/decisions")
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [decision_id]

    detail_response = client.get(f"/decisions/{decision_id}")
    assert detail_response.status_code == 200
    assert detail_response.json()["expected_metric_name"] == "weekly orders"

    note_response = client.post(
        f"/decisions/{decision_id}/correction-notes",
        json={"note_date": "2026-10-15", "text": "The launch date moved by one week."},
    )
    assert note_response.status_code == 201
    assert note_response.json()["note_date"] == "2026-10-15"
    assert note_response.json()["decision_id"] == decision_id

    updated_detail = client.get(f"/decisions/{decision_id}").json()
    assert updated_detail["correction_notes"][0]["text"] == (
        "The launch date moved by one week."
    )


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

    response = client.post("/decisions", json=payload)

    assert response.status_code == 422
    assert "detail" in response.json()


def test_missing_decision_returns_404(client) -> None:
    response = client.get("/decisions/999999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Decision not found."


def test_correction_note_for_missing_decision_returns_404(client) -> None:
    response = client.post(
        "/decisions/999999/correction-notes",
        json={"note_date": "2026-10-15", "text": "Correction note."},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Decision not found."


def test_database_failure_returns_safe_503(client, monkeypatch) -> None:
    def failing_database():
        raise OperationalError("query", {}, Exception("simulated failure"))
        yield

    monkeypatch.setitem(app.dependency_overrides, get_db, failing_database)

    response = client.get("/decisions")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The database operation failed. Check that PostgreSQL is running "
        "and configured."
    )
    assert "simulated failure" not in response.text
