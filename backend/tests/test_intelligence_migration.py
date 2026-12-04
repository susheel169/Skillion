from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.assessment.attempts import database_now
from app.assessment.models import AssessmentAttempt
from app.assessment.seed import read_bank, seed_bank
from app.config import BACKEND_ROOT
from app.intelligence import plans, service
from app.intelligence.evidence import extract
from app.intelligence.schemas import CreatePlan
from app.intelligence.models import RefreshQueue
from app.intelligence.policy import POLICY
from app.intelligence.seed import read_roles, seed_roles
from app.models import LoginSession, StudentProfile, User
from app.recruitment import workflow
from app.recruitment.schemas import SelfReview, StartSimulation
from app.recruitment.seed import seed_bank as seed_recruitment
from app.services.security import hash_password, new_session_token, session_digest
from tests.intelligence_fixtures import complete_topic, grade_attempt


@pytest.mark.parametrize("upgrade_phase6", [False, True])
def test_additive_upgrade_preserves_populated_schema(engine, settings, upgrade_phase6):
    schema = f"phase5_upgrade_{uuid4().hex}"
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT current_database()")) == settings.db_name
        connection.execute(CreateSchema(schema))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        config.attributes["connection"] = connection
        command.upgrade(config, "20261202_0003")
        with Session(connection) as db, db.begin():
            seed_bank(db, read_bank())
            seed_recruitment(db)
            student = User(email="phase4-record@example.org", full_name="Existing student",
                           password_hash=hash_password(new_session_token()), role="student",
                           profile=StudentProfile(college="Existing College", cgpa=7.5, technical_skills=["C"]))
            db.add(student)
            db.flush()
            user_id = student.id
            db.add(LoginSession(token_digest=session_digest(new_session_token()), user_id=user_id,
                                expires_at=database_now(db) + timedelta(hours=5)))
            standalone = complete_topic(db, user_id, "python", correct=8, wrong=1)
            standalone_id = standalone.id
            standalone.questions[0].answer.marked_for_review = True
            simulation = workflow.create_simulation(db, user_id, StartSimulation(template="backend", request_id=uuid4()))
            for position in (1, 2):
                round_ = workflow.open_round(db, simulation, position)
                attempt = db.get(AssessmentAttempt, round_.assessment_id)
                grade_attempt(attempt, correct=len(attempt.questions))
                workflow.finish_objective(db, simulation, round_, database_now(db))
            interview = workflow.open_round(db, simulation, 3)
            interview.responses[0].answer = "A synthetic response persisted by the Phase 4 schema."
            workflow.finish_interview(simulation, interview, database_now(db))
            criteria = interview.responses[0].snapshot["guidance"]["rubric"]
            workflow.review_interview(db, simulation, interview, SelfReview.model_validate({
                "items": [{"position": 1, "ratings": ["partial"] * len(criteria)}],
            }))
        # Explicitly reproduce a legacy question snapshot before adaptive exposure metadata existed.
        connection.execute(text("UPDATE assessment_attempt_questions SET snapshot = snapshot - 'seen_before'"))
        tables = [name for name in inspect(connection).get_table_names(schema=schema) if name != "alembic_version"]

        def stored():
            return {table: connection.scalar(text(
                f'SELECT jsonb_agg(to_jsonb(row) ORDER BY to_jsonb(row)) FROM "{table}" AS row'
            )) for table in tables}

        before = stored()
        assert len(before["assessment_bank_questions"]) == 390
        assert len(before["recruitment_interview_questions"]) == 90
        assert len(before["recruitment_final_reports"]) == 1
        assert before["assessment_submitted_answers"] and before["login_sessions"]
        command.upgrade(config, "20261203_0004")
        assert before == stored()
        with Session(connection) as db, db.begin():
            assert list(db.scalars(select(RefreshQueue.user_id))) == [user_id]
            seed_roles(db, read_roles())
            evidence = extract(db, user_id, database_now(db), POLICY)
            assert evidence.excluded_attempts == 0 and len(evidence.objective_rounds) == 2
            assert any(row.attempt_id == standalone_id for row in evidence.events)
        if upgrade_phase6:
            with Session(connection) as db, db.begin():
                service.lock_student(db, user_id)
                role = service.primary_role(db, user_id, service.roles(db))
                context = service.load_context(db, user_id, include_bank=True)
                service.record_snapshot(db, user_id, role, context.assess(role), context)
                plan = plans.create(db, user_id, CreatePlan(
                    request_id=uuid4(), role=role.config.slug, minutes_per_day=15,
                    duration_days=7, study_days=[1, 2, 3, 4, 5, 6, 7],
                ), role, context)
                manual = next(item for item in plan.tasks if item.details["kind"] == "concept_revision")
                plans.complete_manual(db, manual, plan)
            tables = [name for name in inspect(connection).get_table_names(schema=schema) if name != "alembic_version"]
            phase5 = stored()
            assert phase5["readiness_snapshots"] and phase5["intelligence_task_completions"]
            command.upgrade(config, "20261203_0005")
            assert phase5 == stored()
            assert connection.scalar(text("SELECT count(*) FROM institution_memberships")) == 0
        connection.execute(DropSchema(schema, cascade=True))
