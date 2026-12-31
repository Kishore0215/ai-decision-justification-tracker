from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    decision_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    investment: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), nullable=True
    )
    expected_metric_name: Mapped[str] = mapped_column(String(200), nullable=False)
    expected_value: Mapped[Decimal] = mapped_column(
        Numeric(24, 6), nullable=False
    )
    unit: Mapped[str] = mapped_column(String(100), nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)

    assumptions: Mapped[list["Assumption"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan"
    )
    known_risks: Mapped[list["KnownRisk"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan"
    )
    correction_notes: Mapped[list["CorrectionNote"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan"
    )
    outcome: Mapped["Outcome | None"] = relationship(
        back_populates="decision",
        cascade="all, delete-orphan",
        uselist=False,
    )


class Assumption(Base):
    __tablename__ = "assumptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    success_check: Mapped[str] = mapped_column(Text, nullable=False)

    decision: Mapped[Decision] = relationship(back_populates="assumptions")


class KnownRisk(Base):
    __tablename__ = "known_risks"

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)

    decision: Mapped[Decision] = relationship(back_populates="known_risks")


class CorrectionNote(Base):
    __tablename__ = "correction_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False
    )
    note_date: Mapped[date] = mapped_column(Date, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    decision: Mapped[Decision] = relationship(back_populates="correction_notes")


class Outcome(Base):
    __tablename__ = "outcomes"
    __table_args__ = (UniqueConstraint("decision_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[int] = mapped_column(
        ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False
    )
    outcome_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_value: Mapped[Decimal] = mapped_column(
        Numeric(24, 6), nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difference: Mapped[Decimal] = mapped_column(Numeric(24, 6), nullable=False)
    percentage_difference: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 6), nullable=True
    )
    ai_analysis: Mapped[str | None] = mapped_column(Text, nullable=True)

    decision: Mapped[Decision] = relationship(back_populates="outcome")
