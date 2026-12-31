import math
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.analysis import (
    AnalysisUnavailableError,
    calculate_difference,
    generate_ai_analysis,
)
from app.database import get_db
from app.models import Assumption, CorrectionNote, Decision, KnownRisk, Outcome
from app.security import require_app_password
from app.schemas import (
    CorrectionNoteCreate,
    CorrectionNoteResponse,
    DecisionCreate,
    DecisionResponse,
    OutcomeCreate,
)


router = APIRouter(
    prefix="/decisions",
    tags=["decisions"],
    dependencies=[Depends(require_app_password)],
)


def decision_with_details():
    return selectinload(Decision.assumptions), selectinload(
        Decision.known_risks
    ), selectinload(Decision.correction_notes), selectinload(
        Decision.outcome
    )


def _get_decision(db: Session, decision_id: int) -> Decision:
    statement = (
        select(Decision)
        .options(*decision_with_details())
        .where(Decision.id == decision_id)
    )
    decision = db.scalar(statement)
    if decision is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Decision not found.",
        )
    return decision


@router.post(
    "", response_model=DecisionResponse, status_code=status.HTTP_201_CREATED
)
def create_decision(
    payload: DecisionCreate, db: Session = Depends(get_db)
) -> Decision:
    decision_data = payload.model_dump(
        exclude={"assumptions", "known_risks"}
    )
    decision = Decision(**decision_data)
    decision.assumptions = [
        Assumption(**assumption.model_dump())
        for assumption in payload.assumptions
    ]
    decision.known_risks = [
        KnownRisk(text=risk) for risk in payload.known_risks
    ]

    db.add(decision)
    db.commit()
    db.refresh(decision)
    return decision


@router.get("", response_model=list[DecisionResponse])
def list_decisions(db: Session = Depends(get_db)) -> list[Decision]:
    statement = (
        select(Decision)
        .options(*decision_with_details())
        .order_by(Decision.decision_date.desc(), Decision.id.desc())
    )
    return list(db.scalars(statement).all())


@router.get("/{decision_id}", response_model=DecisionResponse)
def get_decision(
    decision_id: int = Path(ge=1), db: Session = Depends(get_db)
) -> Decision:
    return _get_decision(db, decision_id)


@router.post(
    "/{decision_id}/outcomes",
    response_model=DecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_outcome(
    payload: OutcomeCreate,
    decision_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> Decision:
    decision = _get_decision(db, decision_id)
    if decision.outcome is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An outcome has already been recorded for this decision.",
        )
    if payload.outcome_date < decision.decision_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Outcome date cannot be before the decision date.",
        )
    actual_value = float(payload.actual_value)
    if not math.isfinite(actual_value):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Actual value must be a finite number.",
        )
    difference, percentage = calculate_difference(
        float(decision.expected_value), actual_value
    )
    outcome = Outcome(
        decision_id=decision_id,
        outcome_date=payload.outcome_date,
        actual_value=payload.actual_value,
        notes=payload.notes.strip(),
        difference=Decimal(str(difference)),
        percentage_difference=(
            Decimal(str(percentage)) if percentage is not None else None
        ),
    )
    decision.outcome = outcome
    db.commit()
    return _get_decision(db, decision_id)


@router.post("/{decision_id}/analysis", response_model=DecisionResponse)
def analyze_outcome(
    decision_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> Decision:
    decision = _get_decision(db, decision_id)
    if decision.outcome is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Record an outcome before requesting analysis.",
        )
    evidence = {
        "title": decision.title,
        "decision_date": decision.decision_date.isoformat(),
        "reason": decision.reason,
        "expected_metric_name": decision.expected_metric_name,
        "expected_value": float(decision.expected_value),
        "unit": decision.unit,
        "duration_days": decision.duration_days,
        "assumptions": [
            {"text": item.text, "success_check": item.success_check}
            for item in decision.assumptions
        ],
        "known_risks": [risk.text for risk in decision.known_risks],
        "outcome_date": decision.outcome.outcome_date.isoformat(),
        "actual_value": float(decision.outcome.actual_value),
        "difference": float(decision.outcome.difference),
        "percentage_difference": (
            float(decision.outcome.percentage_difference)
            if decision.outcome.percentage_difference is not None
            else None
        ),
        "outcome_notes": decision.outcome.notes,
    }
    try:
        decision.outcome.ai_analysis = generate_ai_analysis(evidence)
        db.commit()
    except AnalysisUnavailableError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    return _get_decision(db, decision_id)


@router.post(
    "/{decision_id}/correction-notes",
    response_model=CorrectionNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_correction_note(
    payload: CorrectionNoteCreate,
    decision_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> CorrectionNote:
    decision_exists = db.scalar(
        select(Decision.id).where(Decision.id == decision_id)
    )
    if decision_exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Decision not found.",
        )

    note = CorrectionNote(decision_id=decision_id, **payload.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note
