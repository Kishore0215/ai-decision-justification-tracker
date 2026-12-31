import argparse
import json
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.database import Base, SessionLocal, engine
from app.models import Assumption, Decision, KnownRisk, Outcome


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = PROJECT_ROOT / "decision_tracker.db"


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _read_sqlite(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        decisions = connection.execute(
            "SELECT * FROM decisions ORDER BY id"
        ).fetchall()
        outcomes = connection.execute(
            "SELECT * FROM outcomes ORDER BY id"
        ).fetchall()
    outcomes_by_decision = {
        row["decision_id"]: dict(row) for row in outcomes
    }

    records: list[dict[str, Any]] = []
    for row in decisions:
        item = dict(row)
        item["assumptions"] = json.loads(item.pop("assumptions_json"))
        item["known_risks"] = json.loads(item.pop("known_risks_json"))
        item["outcome"] = outcomes_by_decision.get(item["id"])
        records.append(item)
    return records


def _create_models(records: list[dict[str, Any]]) -> list[Decision]:
    decisions: list[Decision] = []
    for item in records:
        decision = Decision(
            id=item["id"],
            title=item["title"],
            decision_date=date.fromisoformat(item["decision_date"]),
            reason=item["reason"],
            investment=_decimal(item["investment_inr"]),
            expected_metric_name=item["expected_metric_name"],
            expected_value=Decimal(str(item["expected_value"])),
            unit=item["unit"],
            duration_days=item["duration_days"],
            confidence=item["confidence"],
            assumptions=[
                Assumption(
                    text=assumption["text"],
                    success_check=assumption["success_check"],
                )
                for assumption in item["assumptions"]
            ],
            known_risks=[
                KnownRisk(text=risk) for risk in item["known_risks"]
            ],
        )
        outcome = item["outcome"]
        if outcome is not None:
            decision.outcome = Outcome(
                id=outcome["id"],
                outcome_date=date.fromisoformat(outcome["outcome_date"]),
                actual_value=Decimal(str(outcome["actual_value"])),
                notes=outcome["notes"],
                difference=Decimal(str(outcome["difference"])),
                percentage_difference=_decimal(
                    outcome["percentage_difference"]
                ),
                ai_analysis=outcome["ai_analysis"],
            )
        decisions.append(decision)
    return decisions


def _sync_postgres_sequences() -> None:
    if engine.dialect.name != "postgresql":
        return
    for table in ("decisions", "assumptions", "known_risks", "outcomes"):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "SELECT setval("
                    "pg_get_serial_sequence(:table_name, 'id'), "
                    "COALESCE(MAX(id), 1), MAX(id) IS NOT NULL"
                    f") FROM {table}"
                ),
                {"table_name": table},
            )


def migrate(path: Path, apply: bool) -> int:
    records = _read_sqlite(path)
    models = _create_models(records)
    if apply:
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        has_decisions_table = inspect(engine).has_table("decisions")
        existing_ids = (
            set(
                session.scalars(
                    select(Decision.id).where(
                        Decision.id.in_([item.id for item in models])
                    )
                ).all()
            )
            if models and has_decisions_table
            else set()
        )
        if existing_ids:
            raise ValueError(
                "The PostgreSQL database already has decision IDs from the "
                "SQLite file. Migration stopped without changing records."
            )
        if not apply:
            return len(models)
        try:
            session.add_all(models)
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise
    _sync_postgres_sequences()
    return len(models)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Copy decisions and outcomes from the local SQLite database to "
            "the PostgreSQL database configured by DATABASE_URL."
        )
    )
    parser.add_argument(
        "--sqlite",
        type=Path,
        default=DEFAULT_SQLITE_PATH,
        help="Path to the existing SQLite database.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write records. Without this flag, only validates and counts.",
    )
    arguments = parser.parse_args()
    count = migrate(arguments.sqlite, arguments.apply)
    if arguments.apply:
        print(f"Migrated {count} decision(s) and their related records.")
    else:
        print(
            f"Validated {count} decision(s). No data was written. "
            "Re-run with --apply to migrate."
        )


if __name__ == "__main__":
    main()
