"""Create isolated accounts and memberships for Chromium."""

import json
import os
import sys
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.institution.models import Batch, Cohort, Department, Institution, Membership, StaffGrant
from app.models import User, UserRole
from app.services.security import hash_password


def main():
    base = Settings()
    target = os.environ.get("SKILLION_E2E_DB_NAME", "")
    if not target.endswith("_test") or target == base.db_name:
        raise SystemExit("Use a separate disposable browser test database.")
    payload = json.load(sys.stdin)
    password = payload["password"]
    engine = make_engine(base.model_copy(update={"db_name": target}))
    try:
        with Session(engine) as db, db.begin():
            if db.scalar(text("SELECT current_database()")) != target:
                raise SystemExit("Unexpected database.")
            site = Institution(code=uuid4().hex, name="Browser Test Institute")
            db.add(site)
            db.flush()
            batch = Batch(institution_id=site.id, year=2027)
            dept = Department(institution_id=site.id, code="cse", name="Computing")
            empty = Department(institution_id=site.id, code="ece", name="Electronics")
            db.add_all([batch, dept, empty])
            db.flush()
            a = Cohort(institution_id=site.id, department_id=dept.id, batch_id=batch.id)
            b = Cohort(institution_id=site.id, department_id=empty.id, batch_id=batch.id)
            db.add_all([a, b])
            db.flush()
            accounts = {}
            hashed = hash_password(password)
            for role in UserRole:
                user = User(full_name=f"Browser {role.value}", role=role, password_hash=hashed, email=f"p6-{uuid4()}@example.org")
                db.add(user)
                db.flush()
                accounts[role.value] = user.email
                if role == UserRole.STUDENT:
                    db.add(Membership(user_id=user.id, cohort_id=a.id, roll="TEST-101"))
                elif role == UserRole.FACULTY:
                    db.add(StaffGrant(user_id=user.id, cohort_id=a.id, individual=True, training=True))
                else:
                    db.add(StaffGrant(user_id=user.id, institution_id=site.id, individual=True, training=True))
            if payload.get("large"):
                for index in range(5):
                    user = User(full_name=f"Synthetic browser student {index}", role=UserRole.STUDENT, password_hash=hashed,
                                email=f"p6-{uuid4()}@example.org")
                    db.add(user)
                    db.flush()
                    db.add(Membership(user_id=user.id, cohort_id=a.id, roll=f"DEMO-{index}"))
        print(json.dumps(accounts))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
