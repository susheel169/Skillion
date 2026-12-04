"""Administrative operations for a trusted terminal with database access."""

import argparse
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.config import Settings
from app.db import make_engine
from app.institution.access import active_member, audit
from app.institution.models import Batch, Cohort, Department, Institution, Membership, StaffGrant
from app.models import User, UserRole


def ensure(db, model, keys, **values):
    row = db.scalar(select(model).filter_by(**keys))
    if row is not None:
        if any(getattr(row, key) != value for key, value in values.items()):
            raise ValueError("Existing record has different settings.")
        return row
    row = model(**keys, **values)
    db.add(row)
    db.flush()
    return row


def apply(db, args):
    db.execute(text("SELECT pg_advisory_xact_lock(2026120306)"))
    command = args.command
    if command == "institution":
        return ensure(db, Institution, {"code": args.code}, name=args.name, privacy_minimum=args.minimum)
    if command in {"department", "batch", "cohort"}:
        org = db.scalar(select(Institution).where(Institution.code == args.institution))
        if not org:
            raise ValueError("Institution code was not found.")
        if command == "department":
            return ensure(db, Department, {"institution_id": org.id, "code": args.code}, name=args.name)
        if command == "batch":
            return ensure(db, Batch, {"institution_id": org.id, "year": args.year})
        dept = db.scalar(select(Department).filter_by(institution_id=org.id, code=args.department))
        batch = db.scalar(select(Batch).filter_by(institution_id=org.id, year=args.year))
        if not dept or not batch:
            raise ValueError("Create the department and batch first.")
        return ensure(db, Cohort, {"department_id": dept.id, "batch_id": batch.id}, institution_id=org.id)
    if command in {"revoke-membership", "revoke-staff"}:
        model = Membership if command == "revoke-membership" else StaffGrant
        row = db.get(model, args.id, with_for_update=True)
        if row is None:
            raise ValueError("Assignment ID was not found.")
        if row.revoked_at is None:
            if row.cohort_id:
                db.get(Cohort, row.cohort_id, with_for_update=True)
            row.revoked_at = database_now(db)
            audit(db, command, row.id, cohort=row.cohort_id)
        return row

    user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
    if user is None:
        raise ValueError("Account was not found. Create it using the appropriate registration or staff CLI.")
    if command == "enroll":
        if user.role != UserRole.STUDENT:
            raise ValueError("Only student accounts can receive memberships.")
        if db.get(Cohort, args.cohort, with_for_update=True) is None:
            raise ValueError("Cohort ID was not found.")
        row = active_member(db, user.id)
        if row is not None:
            if (row.cohort_id, row.roll) != (args.cohort, args.roll):
                raise ValueError("Revoke the existing membership before moving the student.")
            return row
        row = Membership(user_id=user.id, cohort_id=args.cohort, roll=args.roll)
    else:
        faculty = user.role == UserRole.FACULTY and args.cohort is not None
        officer = user.role == UserRole.PLACEMENT_OFFICER and args.institution is not None
        if not (faculty or officer):
            raise ValueError("Faculty grants require a cohort ID. Placement officer grants require an institution code.")
        org = db.scalar(select(Institution).where(Institution.code == args.institution)) if officer else None
        if (officer and org is None) or (faculty and db.get(Cohort, args.cohort) is None):
            raise ValueError("The requested scope was not found.")
        keys = dict(user_id=user.id, institution_id=org.id if org else None, cohort_id=args.cohort, revoked_at=None)
        row = db.scalar(select(StaffGrant).filter_by(**keys))
        if row is not None:
            if (row.individual, row.training) != (args.individual, args.training):
                raise ValueError("Revoke the existing grant before changing permissions.")
            return row
        row = StaffGrant(**keys, individual=args.individual, training=args.training)

    db.add(row)
    db.flush()
    audit(db, command, row.id, cohort=row.cohort_id)
    return row


def bounded(limit):
    def validate(value):
        result = value.strip()
        if not 1 <= len(result) <= limit or any(ord(ch) < 32 for ch in result):
            raise argparse.ArgumentTypeError(f"Enter 1–{limit} printable characters.")
        return result
    return validate


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="command", required=True)
    for command in ("institution", "department", "batch", "cohort", "enroll", "grant", "revoke-membership", "revoke-staff"):
        item = sub.add_parser(command)
        if command in {"institution", "department"}:
            item.add_argument("code", type=bounded(40))
            item.add_argument("name", type=bounded(120))
        if command == "institution":
            item.add_argument("--minimum", type=int, choices=range(5, 101), default=5, metavar="5–100")
        if command in {"department", "batch", "cohort"}:
            item.add_argument("--institution", required=True)
        if command in {"batch", "cohort"}:
            item.add_argument("year", type=int, choices=range(2000, 2101), metavar="YEAR")
        if command == "cohort":
            item.add_argument("--department", required=True)
        if command in {"enroll", "grant"}:
            item.add_argument("email", type=bounded(254))
        if command == "enroll":
            item.add_argument("--cohort", required=True, type=UUID)
            item.add_argument("--roll", required=True, type=bounded(40))
        if command == "grant":
            scope = item.add_mutually_exclusive_group(required=True)
            scope.add_argument("--cohort", type=UUID)
            scope.add_argument("--institution")
            item.add_argument("--individual", action="store_true")
            item.add_argument("--training", action="store_true")
        if command.startswith("revoke-"):
            item.add_argument("id", type=UUID)
    return root


def main():
    args = parser().parse_args()
    engine = make_engine(Settings())
    try:
        with Session(engine) as db, db.begin():
            row = apply(db, args)
            identifier = row.id
        print(identifier)
    except ValueError as error:
        parser().exit(1, f"{error}\n")
    except IntegrityError:
        parser().exit(1, "The record conflicts with an existing enrollment, roll number or scope.\n")
    except SQLAlchemyError:
        parser().exit(1, "Database operation failed. Check PostgreSQL and the migration.\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
