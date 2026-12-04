"""Create clearly labeled synthetic records in a dedicated demonstration database."""

import argparse
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.assessment.models import AssessmentAttempt
from app.config import Settings
from app.db import make_engine
from app.institution.models import Batch, Cohort, Department, Initiative, Institution, Membership, StaffGrant, TrainingAssignment
from app.intelligence.models import CareerRole, TargetRole
from app.models import User, UserRole
from app.recruitment import workflow
from app.recruitment.schemas import StartSimulation
from app.services.security import hash_password, new_session_token

DEMO_DATABASE = "skillion_disposable_demo"


def seed(db, officer_email):
    # Defense in depth: check the live database and never seed an institution twice.
    if db.scalar(text("SELECT current_database()")) != DEMO_DATABASE:
        raise ValueError("The connection is outside the dedicated demonstration database.")
    from tests.intelligence_fixtures import complete_topic
    db.execute(text("SELECT pg_advisory_xact_lock(2026120307)"))
    if db.scalar(select(Institution.id).where(Institution.code == "synthetic")):
        raise ValueError("Synthetic demonstration records already exist.")
    staff = db.scalar(select(User).where(User.email == officer_email.casefold(), User.role == UserRole.PLACEMENT_OFFICER))
    if not staff:
        raise ValueError("Provision a placement officer in the dedicated demonstration database first.")
    role = db.scalar(select(CareerRole).where(CareerRole.slug == "backend").order_by(CareerRole.version.desc()).limit(1))
    if not role:
        raise ValueError("Seed the existing catalogues before using this command.")
    org = Institution(code="synthetic", name="Synthetic Demonstration Institute")
    db.add(org)
    db.flush()
    batch = Batch(institution_id=org.id, year=2027)
    db.add(batch)
    db.flush()
    db.add(StaffGrant(user_id=staff.id, institution_id=org.id, individual=True, training=True))
    cohorts = []
    for code, label in (("varied", "Synthetic computing cohort"), ("small", "Synthetic small group"), ("empty", "Synthetic empty group")):
        dept = Department(institution_id=org.id, code=code, name=label)
        db.add(dept)
        db.flush()
        cohort = Cohort(institution_id=org.id, department_id=dept.id, batch_id=batch.id)
        db.add(cohort)
        db.flush()
        cohorts.append(cohort)
    now = database_now(db)
    today = now.date()
    initiative = Initiative(cohort_id=cohorts[0].id, creator_id=staff.id, title="Synthetic SQL concepts workshop",
                            description="Demonstration data for tracking participation in a SQL revision session.",
                            topic="sql", kind="workshop", difficulty="easy", starts=today - timedelta(days=1),
                            due=today + timedelta(days=10), minutes=30, status="published", published_at=now - timedelta(days=1))
    db.add(initiative)
    db.flush()
    hashed = hash_password(new_session_token())
    for index in range(21):
        learner = User(email=f"synthetic-{index}@example.invalid", full_name=f"Synthetic learner {index + 1:02d}",
                       password_hash=hashed, role=UserRole.STUDENT)
        db.add(learner)
        db.flush()
        member = Membership(user_id=learner.id, cohort_id=cohorts[1 if index >= 20 else 0].id, roll=f"D{index + 1:02d}")
        db.add_all([member, TargetRole(user_id=learner.id, role_id=role.id)])
        db.flush()
        if index >= 20:
            continue
        db.add(TrainingAssignment(initiative_id=initiative.id, membership_id=member.id, manual_at=now if index < 10 else None))
        if index < 5:
            continue
        topics = ["sql"] if index < 10 else [item["topic"] for item in role.config["competencies"]]
        for slug in topics:
            correct = 3 if index < 15 else 10
            attempt = complete_topic(db, learner.id, slug, correct=correct, wrong=10 - correct)
            attempt.started_at -= timedelta(hours=1)
            attempt.completed_at -= timedelta(hours=1)
        simulation = workflow.create_simulation(db, learner.id, StartSimulation(template="backend", request_id=uuid4()))
        objective = workflow.open_round(db, simulation, 1)
        # Leave every question unanswered for the first five scored simulation outcomes.
        if index < 10:
            attempt = db.get(AssessmentAttempt, objective.assessment_id)
            old = now - timedelta(hours=1)
            objective.started_at = attempt.started_at = old
            objective.deadline = attempt.deadline = old + timedelta(minutes=20)
            workflow.finish_objective(db, simulation, objective, old + timedelta(minutes=5))
    return org.id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, choices=[DEMO_DATABASE])
    parser.add_argument("--officer", required=True, help="Email of a staff account in the demonstration database")
    args = parser.parse_args()
    base = Settings()
    if base.db_name == args.database:
        parser.exit(1, "Use the normal application configuration and pass the separate demo database explicitly.\n")
    engine = make_engine(base.model_copy(update={"db_name": args.database}))
    try:
        with Session(engine) as db, db.begin():
            org = seed(db, args.officer)
        print(f"Synthetic demo prepared in {DEMO_DATABASE}. Institution ID {org}.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
