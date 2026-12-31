from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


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


class DecisionCreate(BaseModel):
    title: NonEmptyText
    decision_date: date
    reason: NonEmptyText
    investment: Decimal | None = Field(default=None, ge=0)
    expected_metric_name: NonEmptyText
    expected_value: Decimal
    unit: NonEmptyText
    duration_days: int = Field(gt=0)
    confidence: int | None = Field(default=None, ge=0, le=100)
    assumptions: Annotated[list[AssumptionCreate], Field(min_length=1)]
    known_risks: list[NonEmptyText] = Field(default_factory=list)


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
