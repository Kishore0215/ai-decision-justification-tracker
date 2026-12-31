from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


NonEmptyText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1)
]


class AssumptionCreate(BaseModel):
    text: NonEmptyText
    success_check: NonEmptyText


class AssumptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    success_check: str


class KnownRiskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str


class CorrectionNoteCreate(BaseModel):
    note_date: date
    text: NonEmptyText


class CorrectionNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision_id: int
    note_date: date
    text: str


class OutcomeCreate(BaseModel):
    outcome_date: date
    actual_value: Decimal = Field(max_digits=24, decimal_places=6)
    notes: str = ""

    @field_validator("actual_value")
    @classmethod
    def actual_value_must_be_finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("Actual value must be finite.")
        return value


class OutcomeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision_id: int
    outcome_date: date
    actual_value: Decimal
    notes: str
    difference: Decimal
    percentage_difference: Decimal | None
    ai_analysis: str | None


class DecisionCreate(BaseModel):
    title: NonEmptyText
    decision_date: date
    reason: NonEmptyText
    investment: Decimal | None = Field(default=None, ge=0)
    expected_metric_name: NonEmptyText
    expected_value: Decimal = Field(max_digits=24, decimal_places=6)
    unit: NonEmptyText
    duration_days: int = Field(gt=0)
    confidence: int | None = Field(default=None, ge=0, le=100)
    assumptions: Annotated[list[AssumptionCreate], Field(min_length=1)]
    known_risks: list[NonEmptyText] = Field(default_factory=list)
    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "title": "Expand weekday delivery",
                    "decision_date": "2026-10-01",
                    "reason": "Nearby customers requested delivery.",
                    "investment": "12500.00",
                    "expected_metric_name": "weekly orders",
                    "expected_value": "80",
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
            ]
        },
    )

    @field_validator("expected_value")
    @classmethod
    def expected_value_must_be_finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("Expected value must be finite.")
        return value


class DecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    decision_date: date
    reason: str
    investment: Decimal | None
    expected_metric_name: str
    expected_value: Decimal
    unit: str
    duration_days: int
    confidence: int | None
    assumptions: list[AssumptionResponse]
    known_risks: list[KnownRiskResponse]
    correction_notes: list[CorrectionNoteResponse]
    outcome: OutcomeResponse | None
