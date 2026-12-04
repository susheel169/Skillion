"""Seed a login fixture and its evidence only in the dedicated browser database."""

import json
import os
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.models import UserRole
from app.schemas.user import RegistrationRequest
from app.services.accounts import create_account
from tests.intelligence_fixtures import demonstrate_limited, demonstrate_role


def main() -> None:
    base = Settings()
    target = os.environ.get("SKILLION_E2E_DB_NAME", "")
    if not target.endswith("_test") or target == base.db_name:
        raise SystemExit("This helper needs a separate disposable browser test database.")
    payload = json.load(sys.stdin)
    evidence = payload.pop("evidence")
    if evidence not in {"none", "limited", "sufficient"}:
        raise SystemExit("Unknown browser evidence fixture.")
    engine = make_engine(base.model_copy(update={"db_name": target}))
    try:
        with Session(engine, expire_on_commit=False) as db:
            if db.scalar(text("SELECT current_database()")) != target:
                raise SystemExit("Connection is outside the configured browser test database.")
            record = create_account(db, RegistrationRequest.model_validate(payload), UserRole.STUDENT)
            with db.begin():
                if evidence != "none":
                    record.profile.target_job_roles = ["Backend Developer"]
                if evidence == "limited":
                    demonstrate_limited(db, record.id)
                if evidence == "sufficient":
                    demonstrate_role(db, record.id, "backend")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
