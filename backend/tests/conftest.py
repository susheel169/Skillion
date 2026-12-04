import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import BACKEND_ROOT, Settings
from app.db import make_engine
from app.main import create_app

ORIGIN = "http://localhost:5173"
WRITE_HEADERS = {"Origin": ORIGIN, "X-Skillion-Request": "1"}


@pytest.fixture(scope="session")
def settings() -> Settings:
    base = Settings()
    test_db = os.environ.get("SKILLION_TEST_DB_NAME", "")
    if not test_db.endswith("_test") or test_db == base.db_name:
        pytest.fail("Set SKILLION_TEST_DB_NAME to a separate disposable PostgreSQL database ending in _test.")
    return Settings(
        db_host=base.db_host,
        db_port=base.db_port,
        db_name=test_db,
        db_user=base.db_user,
        db_password=base.db_password,
        allowed_origins=(ORIGIN,),
        cookie_secure=False,
    )


@pytest.fixture(scope="session")
def engine(settings):
    db_engine = make_engine(settings)
    try:
        with db_engine.begin() as connection:
            assert connection.scalar(text("SELECT current_database()")) == settings.db_name
            config = Config(str(BACKEND_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield db_engine
    finally:
        db_engine.dispose()


@pytest.fixture
def client(engine, settings):
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT current_database()")) == settings.db_name
        connection.execute(text("TRUNCATE institution_training_assignments, institution_initiatives, institution_audit_events, institution_report_publications, institution_staff_grants, institution_memberships, institution_cohorts, institution_batches, institution_departments, institutions, intelligence_task_completions, intelligence_learning_tasks, intelligence_learning_plans, readiness_snapshots, readiness_target_roles, readiness_refresh_queue, recruitment_final_reports, recruitment_round_evaluations, recruitment_interview_responses, recruitment_round_attempts, recruitment_simulations, assessment_submitted_answers, assessment_attempt_questions, assessment_attempts, auth_rate_limits, login_sessions, student_profiles, users"))
    with TestClient(create_app(settings), headers=WRITE_HEADERS) as test_client:
        yield test_client
