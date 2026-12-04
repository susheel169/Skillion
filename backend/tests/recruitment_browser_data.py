"""Read a test round's keys or shorten its deadline in the dedicated browser database."""

import json
import os
import sys
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.assessment.models import AssessmentAttempt, AttemptQuestion
from app.config import Settings
from app.db import make_engine
from app.recruitment.models import RoundAttempt, Simulation


def main(simulation_id: UUID, position: int, action: str) -> None:
    settings = Settings()
    test_name = os.environ.get("SKILLION_E2E_DB_NAME", "")
    if not test_name.endswith("_test") or settings.db_name != test_name:
        raise SystemExit("Use a separate browser test database.")
    engine = make_engine(settings)
    try:
        with Session(engine) as db, db.begin():
            if db.scalar(select(func.current_database())) != test_name:
                raise RuntimeError("The connected database is not the browser test database.")
            row = db.execute(select(RoundAttempt).join(Simulation)
                .where(Simulation.id == simulation_id, RoundAttempt.position == position,
                       RoundAttempt.assessment_id.is_not(None), RoundAttempt.finished_at.is_(None))
            ).scalar_one()
            if action == "keys":
                entries = db.scalars(select(AttemptQuestion)
                    .where(AttemptQuestion.attempt_id == row.assessment_id)
                    .order_by(AttemptQuestion.position)
                ).all()
                print(json.dumps([item.snapshot["correct_index"] for item in entries]))
            elif action == "shorten":
                expires = func.clock_timestamp() + timedelta(seconds=6)
                db.execute(update(RoundAttempt).where(RoundAttempt.id == row.id).values(deadline=expires))
                db.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == row.assessment_id).values(
                    deadline=select(RoundAttempt.deadline).where(RoundAttempt.id == row.id).scalar_subquery(),
                ))
            else:
                raise ValueError("Choose keys or shorten.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main(UUID(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
