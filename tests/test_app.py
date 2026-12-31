from pathlib import Path
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
import streamlit_js_eval
from google.genai.errors import APIError
from streamlit.testing.v1 import AppTest

import app as tracker
from app import (
    DRAFT_TTL,
    MAX_DRAFT_BYTES,
    calculate_difference,
    configured_value,
    create_decision,
    decode_browser_draft,
    encode_browser_draft,
    generate_ai_analysis,
    gemini_api_error_message,
    get_history_decisions,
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


def fake_gemini_client(
    monkeypatch, failures: tuple[int, ...] = ()
) -> list[tuple[str, str, str]]:
    calls: list[tuple[str, str, str]] = []
    attempt = 0

    class FakeResponse:
        text = FAKE_AI_REPLY

    class FakeModels:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key

        def generate_content(self, *, model: str, contents: str) -> FakeResponse:
            nonlocal attempt
            calls.append((model, contents, self.api_key))
            if attempt < len(failures):
                status_code = failures[attempt]
                attempt += 1
                raise APIError(
                    status_code,
                    {"status": "FAILED", "message": "test"},
                )
            return FakeResponse()

    class FakeClient:
        def __init__(self, *, api_key: str, http_options) -> None:
            assert api_key in {"fake-test-key", "fake-test-key-2"}
            assert http_options.timeout == tracker.GEMINI_REQUEST_TIMEOUT_MS
            self.models = FakeModels(api_key)

    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_API_KEY_2", "fake-test-key-2")
    monkeypatch.setenv("GEMINI_MODEL", tracker.DEFAULT_GEMINI_MODEL)
    monkeypatch.setattr(tracker.genai, "Client", FakeClient)
    return calls


def disable_browser_storage_component(monkeypatch) -> None:
    monkeypatch.setattr(
        streamlit_js_eval, "streamlit_js_eval", lambda **kwargs: None
    )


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

    app_test.button[0].click().run()


def enter_ui_outcome(app_test) -> None:
    for widget in app_test.number_input:
        if widget.label == "Actual value":
            widget.set_value(100.0)
    app_test.form_submit_button[0].click().run()


def test_difference_and_percentage() -> None:
    assert calculate_difference(80, 100) == (20, 25)
    assert calculate_difference(0, 5) == (5, None)


def test_browser_draft_expires_and_rejects_oversized_data() -> None:
    now = datetime(2026, 11, 1, tzinfo=timezone.utc)
    encoded = encode_browser_draft({"title": "Sample"}, now)

    assert decode_browser_draft(encoded, now + DRAFT_TTL) == {"title": "Sample"}
    assert decode_browser_draft(
        encoded, now + DRAFT_TTL + timedelta(seconds=1)
    ) is None
    with pytest.raises(ValueError, match="too large"):
        encode_browser_draft({"text": "x" * MAX_DRAFT_BYTES}, now)
    assert decode_browser_draft("x" * (MAX_DRAFT_BYTES + 1), now) is None


def test_cached_history_is_invalidated_after_decision_writes(tmp_path) -> None:
    database_file = tmp_path / "cached-history.db"
    initialize_database(database_file)

    assert get_history_decisions(database_file) == []
    decision_id = create_decision(decision_data(), database_file)
    assert get_history_decisions(database_file)[0]["id"] == decision_id

    save_outcome(
        decision_id,
        "2026-11-01",
        100,
        "Observed 100 orders.",
        database_file,
    )
    assert get_history_decisions(database_file)[0]["actual_value"] == 100

    save_ai_analysis(decision_id, FAKE_AI_REPLY, database_file)
    assert get_history_decisions(database_file)[0]["ai_analysis"] == FAKE_AI_REPLY


def test_history_uses_configured_database_path(tmp_path, monkeypatch) -> None:
    database_file = tmp_path / "configured-history.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    initialize_database()

    decision_id = create_decision(decision_data())

    assert get_history_decisions()[0]["id"] == decision_id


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
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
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
    assert calls[0][0] == "gemini-3.5-flash-lite"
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
    monkeypatch.setenv("GEMINI_API_KEY_2", "")

    with pytest.raises(GeminiAnalysisError, match="GEMINI_API_KEY or GEMINI_API_KEY_2"):
        generate_ai_analysis({})


def test_streamlit_secret_overrides_environment_value(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "environment-key")
    monkeypatch.setattr(
        tracker.st,
        "secrets",
        {"GEMINI_API_KEY": "streamlit-cloud-key"},
    )

    assert configured_value("GEMINI_API_KEY") == "streamlit-cloud-key"


def test_gemini_uses_only_lite_fallback_after_temporary_error(
    monkeypatch,
) -> None:
    calls = fake_gemini_client(monkeypatch, failures=(503,))
    monkeypatch.setattr(tracker, "build_analysis_prompt", lambda decision: "test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    assert generate_ai_analysis({}) == FAKE_AI_REPLY
    assert [model for model, _, _ in calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]


def test_gemini_uses_backup_key_if_primary_is_rejected(monkeypatch) -> None:
    calls = fake_gemini_client(monkeypatch, failures=(403,))
    monkeypatch.setattr(tracker, "build_analysis_prompt", lambda decision: "test")

    assert generate_ai_analysis({}) == FAKE_AI_REPLY
    assert [api_key for _, _, api_key in calls] == [
        "fake-test-key",
        "fake-test-key-2",
    ]


def test_gemini_does_not_retry_bad_request(monkeypatch) -> None:
    calls = fake_gemini_client(monkeypatch, failures=(400,))
    monkeypatch.setattr(tracker, "build_analysis_prompt", lambda decision: "test")

    with pytest.raises(APIError):
        generate_ai_analysis({})

    assert len(calls) == 1


def test_gemini_rejects_non_lite_model_configuration(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    with pytest.raises(GeminiAnalysisError, match="Flash-Lite models only"):
        generate_ai_analysis({})


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, "API key"),
        (403, "API key"),
        (404, "model was not found"),
        (429, "quota"),
        (500, "HTTP 500"),
        (502, "temporary server error"),
        (503, "temporary server error"),
        (504, "server or gateway timed out"),
    ],
)
def test_gemini_api_errors_explain_how_to_recover(
    status_code: int, message: str
) -> None:
    error = APIError(status_code, {"status": "FAILED", "message": "test"})

    assert message in gemini_api_error_message(error)


def test_streamlit_ui_full_flow_uses_fake_ai_and_temporary_database(
    tmp_path, monkeypatch
) -> None:
    database_file = tmp_path / "streamlit-flow.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    fake_gemini_client(monkeypatch)
    disable_browser_storage_component(monkeypatch)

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


def test_retry_button_generates_and_saves_analysis(
    tmp_path, monkeypatch
) -> None:
    database_file = tmp_path / "analysis-retry.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    fake_gemini_client(monkeypatch)
    disable_browser_storage_component(monkeypatch)
    initialize_database(database_file)
    decision_id = create_decision(decision_data(), database_file)
    save_outcome(
        decision_id,
        "2026-11-01",
        100,
        "Observed 100 orders.",
        database_file,
    )

    app_test = AppTest.from_file(str(Path(tracker.__file__))).run()
    retry_button = next(
        button
        for button in app_test.button
        if button.label == "Generate AI analysis"
    )
    retry_button.click().run()

    assert any("AI analysis saved" in item.value for item in app_test.success)
    assert list_decisions(database_file)[0]["ai_analysis"] == FAKE_AI_REPLY


def test_ai_network_failure_keeps_outcome_and_shows_safe_error(
    tmp_path, monkeypatch
) -> None:
    database_file = tmp_path / "ai-failure.db"
    monkeypatch.setenv("DECISION_DB_PATH", str(database_file))
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_API_KEY_2", "")
    monkeypatch.setenv("GEMINI_MODEL", tracker.DEFAULT_GEMINI_MODEL)
    disable_browser_storage_component(monkeypatch)

    class FailingModels:
        def generate_content(self, *, model: str, contents: str):
            raise OSError("fake network failure")

    class FailingClient:
        def __init__(self, *, api_key: str, http_options) -> None:
            self.models = FailingModels()

    monkeypatch.setattr(tracker.genai, "Client", FailingClient)
    app_test = AppTest.from_file(str(Path(tracker.__file__))).run()
    enter_ui_decision(app_test)
    enter_ui_outcome(app_test)

    assert any("Outcome saved" in item.value for item in app_test.success)
    assert any("Gemini could not be reached" in item.value for item in app_test.error)
    assert all("fake network failure" not in item.value for item in app_test.error)
    history = list_decisions(database_file)[0]
    assert history["actual_value"] == 100
    assert history["ai_analysis"] is None
