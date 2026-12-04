import json
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.schema import CreateSchema, DropSchema

from app.config import BACKEND_ROOT


def test_upgrade_preserves_phase3_data_in_isolated_schema(engine, settings):
    # This schema lives inside the configured disposable test database.
    schema = f"phase4_migration_{uuid4().hex}"
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT current_database()")) == settings.db_name
        connection.execute(CreateSchema(schema))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        config.attributes["connection"] = connection
        command.upgrade(config, "20261202_0002")
        user_id, assessment_id, attempt_id = uuid4(), uuid4(), uuid4()
        connection.execute(text("""
            INSERT INTO users (id, email, full_name, password_hash, role)
            VALUES (:id, 'test-migration@example.org', 'Existing Learner', 'test-fixture', 'student')
        """), {"id": user_id})
        connection.execute(text("""
            INSERT INTO student_profiles (user_id, college, cgpa) VALUES (:id, 'Sample Institute', 7.50)
        """), {"id": user_id})
        connection.execute(text("""
            INSERT INTO assessments (id, title, category, difficulty, question_count, mode)
            VALUES (:id, 'Python practice', 'technical', 'easy', 10, 'practice')
        """), {"id": assessment_id})
        payload = {"total": 10, "correct": 7, "incorrect": 2, "unanswered": 1, "score": 70.0, "accuracy": 77.78}
        connection.execute(text("""
            INSERT INTO assessment_attempts (id, assessment_id, user_id, completed_at, result)
            VALUES (:id, :assessment, :student, now(), CAST(:result AS jsonb))
        """), {"id": attempt_id, "assessment": assessment_id, "student": user_id, "result": json.dumps(payload)})
        command.upgrade(config, "head")

        assert connection.execute(text("""
            SELECT full_name, college, cgpa FROM users
            JOIN student_profiles ON user_id = users.id WHERE users.id = :id
        """), {"id": user_id}).one() == ("Existing Learner", "Sample Institute", 7.50)
        assert connection.execute(text("""
            SELECT purpose, result FROM assessment_attempts WHERE id = :id AND user_id = :student
        """), {"id": attempt_id, "student": user_id}).one() == ("standalone", payload)
        assert connection.scalar(text("SELECT count(*) FROM recruitment_templates")) == 0

        command.downgrade(config, "20261202_0002")
        assert connection.scalar(text("SELECT result FROM assessment_attempts WHERE id = :id"), {"id": attempt_id}) == payload
        connection.execute(DropSchema(schema, cascade=True))
