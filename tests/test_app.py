from pathlib import Path
import sqlite3

import pytest
from streamlit.testing.v1 import AppTest

import app as tracker
from app import (
    calculate_difference,
    create_decision,
    generate_ai_analysis,
    GeminiAnalysisError,
    initialize_database,
    list_decisions,
    save_ai_analysis,
    save_outcome,
)


FAKE_AI_REPLY = (
    "Observed facts: Actual orders were 20 above expected.\n"
    "Invalid assumptions: Unknown — not enough evidence.\n"
    "Possible explanations: Unknown — not enough evidence.\n"
    "Lessons: The recorded actual value was above expected.\n"
    "Suggestions: Measure repeat orders in future decisions.\n"
    "Unknowns: The record does not show why orders differed."
)


def fake_gemini_client(monkeypatch) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []

    class FakeResponse:
        text = FAKE_AI_REPLY

    class FakeModels:
        def generate_content(self, *, model: str, contents: str) -> FakeResponse:
            calls.append((model, contents))
            return FakeResponse()

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            assert api_key == "fake-test-key"
            self.models = FakeModels()

    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(tracker.genai, "Client", FakeClient)
    return calls


def decision_data() -> dict[str, object]:
    return {
        "title": "Expand weekday delivery",
        "decision_date": "2026-10-01",
        "reason": "Nearby customers requested delivery.",
        "investment_inr": None,
        "expected_metric_name": "weekly orders",
        "expected_value": 80,
        "unit": "orders",
        "duration_days": 30,
        "confidence": 70,
        "assumptions": [
            {
                "text": "Nearby customers will place orders.",
                "success_check": "At least 80 orders in a week.",
            }
        ],
        "known_risks": ["Delivery costs may be higher."],
    }


def enter_ui_decision(app_test) -> None:
    for widget in app_test.text_input:
        if widget.label == "Decision title":
            widget.set_value("Test delivery change")
        elif widget.label == "Expected metric name":
            widget.set_value("weekly orders")
        elif widget.label == "Unit (for example, orders or percent)":
            widget.set_value("orders")
    for widget in app_test.text_area:
        if widget.label == "Why was this decision made?":
            widget.set_value("Customer requests increased.")
        elif widget.label == "Assumptions (one per line)":
            widget.set_value("Customers will order")
        elif widget.label == "Success checks (one per line, same order as assumptions)":
            widget.set_value("At least 80 orders")
    for widget in app_test.number_input:
        if widget.label == "Expected value":
            widget.set_value(80.0)
        elif widget.label == "How many days until this is reviewed?":
            widget.set_value(30)

    app_test.form_submit_button[0].click().run()


def enter_ui_outcome(app_test) -> None:
    for widget in app_test.number_input:
        if widget.label == "Actual value":
            widget.set_value(100.0)
    app_test.form_submit_button[1].click().run()


def test_difference_and_percentage() -> None:
    assert calculate_difference(80, 100) == (20, 25)
    assert calculate_difference(0, 5) == (5, None)


def test_full_decision_outcome_and_fake_ai_flow(tmp_path, monkeypatch) -> None:
    database_file = tmp_path / "test_decisions.db"
    initialize_database(database_file)
    decision_id = create_decision(decision_data(), database_file)
    difference, percentage = save_outcome(
        decision_id=decision_id,
        outcome_date="2026-11-01",
        actual_value=100,
        notes="Observed 100 orders.",
        path=database_file,
    )
    calls = fake_gemini_client(monkeypatch)
    stored = list_decisions(database_file)[0]
    analysis = generate_ai_analysis(stored)
    save_ai_analysis(decision_id, analysis, database_file)

    history = list_decisions(database_file)[0]
    assert history["id"] == decision_id
    assert history["difference"] == difference == 20
    assert history["percentage_difference"] == percentage == 25
    assert history["assumptions"][0]["success_check"] == (
        "At least 80 orders in a week."
    )
    assert history["ai_analysis"] == FAKE_AI_REPLY
    assert len(calls) == 1
    assert "actual_minus_expected" in calls[0][1]
    assert "Unknown" in calls[0][1]

    with pytest.raises(sqlite3.IntegrityError, match="cannot be edited"):
        with sqlite3.connect(database_file) as connection:
            connection.execute(
                "UPDATE decisions SET title = ? WHERE id = ?",
                ("Changed title", decision_id),
            )


@pytest.mark.parametrize(
    ("field", "invalid_value", "message"),
    [
        ("confidence", 101, "Confidence"),
        ("duration_days", 0, "Duration"),
        ("investment_inr", -1, "Investment"),
        ("assumptions", [], "assumption"),
        ("reason", "  ", "Reason"),
    ],
)
def test_invalid_decision_input_is_rejected(
    tmp_path, field: str, invalid_value: object, message: str
) -> None:
    invalid = decision_data()
    invalid[field] = invalid_value

    with pytest.raises(ValueError, match=message):
        create_decision(invalid, tmp_path / "invalid.db")


def test_missing_gemini_key_reports_a_clear_error(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with pytest.raises(GeminiAnalysisError, match="GEMINI_API_KEY is missing"):
        generate_ai_analysis({})


def test_streamlit_ui_full_flow_uses_fake_ai_and_temporary_database(
    tmp_path, monkeypatch
) -> None:
    database_file = tmp_path / "streamlit-flow.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    fake_gemini_client(monkeypatch)

    app_test = AppTest.from_file(str(Path(tracker.__file__))).run()
    assert not app_test.exception
    assert [tab.label for tab in app_test.tabs] == [
        "New decision",
        "Add outcome",
        "History",
    ]

    enter_ui_decision(app_test)
    assert any("Decision saved" in item.value for item in app_test.success)

    enter_ui_outcome(app_test)

    assert any("Outcome saved" in item.value for item in app_test.success)
    assert any("AI analysis saved" in item.value for item in app_test.success)
    assert not app_test.exception
    history = list_decisions(database_file)[0]
    assert history["difference"] == 20
    assert history["ai_analysis"] == FAKE_AI_REPLY


def test_ai_network_failure_keeps_outcome_and_shows_safe_error(
    tmp_path, monkeypatch
) -> None:
    database_file = tmp_path / "ai-failure.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    class FailingModels:
        def generate_content(self, *, model: str, contents: str):
            raise OSError("fake network failure")

    class FailingClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = FailingModels()

    monkeypatch.setattr(tracker.genai, "Client", FailingClient)
    app_test = AppTest.from_file(str(Path(tracker.__file__))).run()
    enter_ui_decision(app_test)
    enter_ui_outcome(app_test)

    assert any("Outcome saved" in item.value for item in app_test.success)
    assert any("Gemini could not complete" in item.value for item in app_test.error)
    assert all("fake network failure" not in item.value for item in app_test.error)
    history = list_decisions(database_file)[0]
    assert history["actual_value"] == 100
    assert history["ai_analysis"] is None
