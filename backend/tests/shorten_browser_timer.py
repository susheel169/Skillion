"""Test helper. Moves one generated browser test's timed deadline closer."""

import os
import sys
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update

from app.assessment.models import AssessmentAttempt
from app.config import Settings
from app.db import make_engine


def main(attempt_id: UUID) -> None:
    name = os.environ.get("SKILLION_E2E_DB_NAME", "")
    settings = Settings()
    if not name.endswith("_test") or name != settings.db_name:
        raise SystemExit("The configured database must be the dedicated Chromium test database.")
    engine = make_engine(settings)
    try:
        with engine.begin() as conn:
            if conn.scalar(select(func.current_database())) != name:
                raise RuntimeError("The active connection is not the Chromium test database.")
            changed = conn.execute(
                update(AssessmentAttempt).where(
                    AssessmentAttempt.id == attempt_id,
                    AssessmentAttempt.completed_at.is_(None),
                    AssessmentAttempt.deadline.is_not(None),
                ).values(deadline=func.clock_timestamp() + timedelta(seconds=6))
            ).rowcount
            assert changed == 1, "Use an active timed attempt created by this browser test."
    finally:
        engine.dispose()


if __name__ == "__main__":
    main(UUID(sys.argv[1]))
