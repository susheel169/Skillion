"""Clearly labeled synthetic evidence for browser QA only."""

import json
import os
import sys
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.assessment.models import AssessmentAttempt
from app.config import Settings
from app.db import make_engine
from app.institution.models import Batch, Cohort, Department, Initiative, Institution, Membership, StaffGrant, TrainingAssignment
from app.intelligence import plans, service
from app.intelligence.models import TargetRole
from app.intelligence.schemas import CreatePlan
from app.models import StudentProfile, User, UserRole
from app.recruitment import workflow
from app.recruitment.schemas import StartSimulation
from app.services.security import hash_password
from tests.intelligence_fixtures import complete_topic, grade_attempt


def populate(db, password, rich):
    hashed = hash_password(password)
    org = Institution(code=uuid4().hex[:12], name="Synthetic Meridian Institute")
    db.add(org)
    db.flush()
    department = Department(institution_id=org.id, code="CSE", name="Computer Science")
    batch = Batch(institution_id=org.id, year=2027)
    db.add_all([department, batch])
    db.flush()
    cohort = Cohort(institution_id=org.id, department_id=department.id, batch_id=batch.id)
    db.add(cohort)
    db.flush()

    def account(role, label):
        row = User(email=f"visual-{uuid4()}@example.org", full_name=label, role=role, password_hash=hashed)
        db.add(row)
        db.flush()
        return row

    student = account(UserRole.STUDENT, "Avery Demo Student")
    student.profile = StudentProfile(target_job_roles=["Backend Developer"])
    faculty = account(UserRole.FACULTY, "Synthetic Faculty")
    officer = account(UserRole.PLACEMENT_OFFICER, "Synthetic Placement Officer")
    membership = Membership(user_id=student.id, cohort_id=cohort.id, roll="DEMO-001")
    db.add_all([
        membership,
        StaffGrant(user_id=faculty.id, cohort_id=cohort.id, individual=True, training=True),
        StaffGrant(user_id=officer.id, institution_id=org.id, individual=True, training=True),
    ])
    db.flush()
    info = dict(student=student.email, faculty=faculty.email, officer=officer.email)
    if not rich:
        return info

    available = service.roles(db)
    role = available["backend"]
    reqs = [item.topic for item in role.config.competencies]
    db.add(TargetRole(user_id=student.id, role_id=role.id))
    now = database_now(db)
    queue = service.lock_student(db, student.id)
    for age, difficulty, accuracy in ((19, "easy", (5, 4, 6, 5, 6, 5, 5)),
                                      (10, "medium", (8, 6, 8, 7, 7, 7, 6)),
                                      (2, "hard", (10, 9, 8, 10, 8, 9, 9))):
        for slug, count in zip(reqs, accuracy):
            scored = complete_topic(db, student.id, slug, correct=count, wrong=10 - count, age_days=age, difficulty=difficulty)
            if slug == "sql" and difficulty == "medium":
                info["assessment"] = str(scored.id)
        captured = now - timedelta(days=age) + timedelta(seconds=60)
        evidence = service.load_context(db, student.id, captured)
        service.record_snapshot(db, student.id, role, evidence.assess(role), evidence)
    context = service.load_context(db, student.id, include_bank=True)
    service.update_schedule(queue, context, role)
    plan = plans.create(db, student.id, CreatePlan(
        request_id=uuid4(), role=role.config.slug, minutes_per_day=30,
        duration_days=14, study_days=[1, 2, 3, 4, 5, 6, 7],
    ), role, context)
    manual = next((row for row in plan.tasks if row.details["kind"] == "concept_revision"), None)
    if manual:
        plans.complete_manual(db, manual, plan)

    run = workflow.create_simulation(db, student.id, StartSimulation(template="backend", request_id=uuid4()))
    round_ = workflow.open_round(db, run, 1)
    attempt = db.get(AssessmentAttempt, round_.assessment_id)
    grade_attempt(attempt, correct=3, wrong=4)
    workflow.finish_objective(db, run, round_, database_now(db))
    info["simulation"] = str(run.id)

    initiative = Initiative(cohort_id=cohort.id, creator_id=faculty.id, title="Synthetic SQL review workshop",
                            description="Read a join plan, explain which rows are retained, and practise one query.",
                            topic="sql", kind="workshop", difficulty="medium", starts=now.date(),
                            due=now.date() + timedelta(days=8), minutes=25, status="published", published_at=now)
    db.add(initiative)
    db.flush()
    db.add(TrainingAssignment(initiative_id=initiative.id, membership_id=membership.id))

    for index in range(1, 11):
        member = account(UserRole.STUDENT, f"Synthetic cohort learner {index:02d}")
        db.add_all([
            Membership(user_id=member.id, cohort_id=cohort.id, roll=f"DEMO-{index+1:03d}"),
            TargetRole(user_id=member.id, role_id=role.id),
        ])
        if index <= 4:
            for slug in reqs:
                count = min(10, 6 + index)
                complete_topic(db, member.id, slug, correct=count, wrong=10 - count, age_days=1)
        elif index == 5:
            complete_topic(db, member.id, "sql", correct=3, wrong=5, age_days=1)
    return info


def main():
    base = Settings()
    target = os.environ.get("SKILLION_E2E_DB_NAME", "")
    if not target.endswith("_test") or target == base.db_name:
        raise SystemExit("Visual fixtures require a separate disposable browser database.")
    payload = json.load(sys.stdin)
    engine = make_engine(base.model_copy(update={"db_name": target}))
    try:
        with Session(engine) as db, db.begin():
            if db.scalar(text("SELECT current_database()")) != target:
                raise SystemExit("Unexpected database.")
            accounts = populate(db, payload["password"], bool(payload.get("rich")))
        print(json.dumps(accounts))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
