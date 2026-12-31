from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Assumption, CorrectionNote, Decision, KnownRisk
from app.schemas import (
    CorrectionNoteCreate,
    CorrectionNoteResponse,
    DecisionCreate,
    DecisionResponse,
)


router = APIRouter(prefix="/decisions", tags=["decisions"])


def decision_with_details():
    return selectinload(Decision.assumptions), selectinload(
        Decision.known_risks
    ), selectinload(Decision.correction_notes)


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
