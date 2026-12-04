from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.assessment.models import AssessmentAttempt
from app.assessment.seed import read_bank, seed_bank
from app.db import make_session_factory
from app.intelligence import service, worker
from app.intelligence.evidence import extract
from app.intelligence.models import CareerRole, LearningPlan, ReadinessSnapshot, RefreshQueue, TaskCompletion
from app.intelligence.policy import POLICY, POLICY_KEY
from app.intelligence.seed import read_roles, seed_roles
from app.main import create_app
from app.models import StudentProfile, User, UserRole
from app.recruitment.seed import seed_bank as seed_recruitment
from app.schemas.user import RegistrationRequest
from app.services.accounts import create_account
from tests.conftest import WRITE_HEADERS
from tests.intelligence_fixtures import complete_topic, demonstrate_role
from tests.test_accounts import OTHER_STUDENT, STUDENT, login, register
from tests.test_assessments import answer, path, start
from tests.test_recruitment import answers, open_round, sim, submit

ROOT = "/api/v1/intelligence"


@pytest.fixture(scope="module")
def intelligence_bank(engine):
    with Session(engine) as db, db.begin():
        seed_bank(db, read_bank())
        seed_recruitment(db)
        seed_roles(db, read_roles())


@pytest.fixture
def student(client, intelligence_bank):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client


def uid(engine, student=STUDENT):
    with Session(engine) as db:
        return db.scalar(select(User.id).where(User.email == student["email"]))


def expect(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def overview(client, role=None):
    return expect(client.get(f"{ROOT}/summary", params={"role": role} if role else {}))


def create_plan(student, **kwargs):
    return expect(student.post(f"{ROOT}/learning-plans", json=plan_payload(**kwargs)), 201)


def plan_payload(**kwargs):
    return {"role": "backend", "minutes_per_day": 30, "duration_days": 7, "study_days": [1, 2, 3, 4, 5, 6, 7],
            "start_on": "2026-12-03", "request_id": str(uuid4()), **kwargs}


def test_seed_is_repeatable_with_distinct_valid_roles_and_versions(intelligence_bank, engine):
    rows = read_roles()
    assert len({row.slug for row in rows}) == 6
    assert len({tuple((item.topic, item.weight, item.target) for item in row.competencies) for row in rows}) == 6
    assert all(row.unmeasured and any(item.critical for item in row.competencies) for row in rows)
    with Session(engine) as db, db.begin():
        before = list(db.scalars(select(CareerRole.id).order_by(CareerRole.id)))
        assert seed_roles(db, rows) == (0, len(rows))
        after = list(db.scalars(select(CareerRole.id).order_by(CareerRole.id)))
        assert before == after
        with pytest.raises(ValueError, match="new role version"):
            seed_roles(db, [rows[0].model_copy(update={"rationale": "Revision without a version change"})])


def test_authentication_role_restrictions_and_write_protection(client, intelligence_bank, settings, engine):
    assert client.get(f"{ROOT}/summary").status_code == 401
    staff = {**OTHER_STUDENT, "email": "faculty-fixture@example.org"}
    with Session(engine) as db:
        create_account(db, RegistrationRequest.model_validate(staff), UserRole.FACULTY)
    assert login(client, staff).status_code == 200
    assert client.get(f"{ROOT}/comparison").status_code == 403
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    assert client.put(f"{ROOT}/target-role", json={"role": "backend"}, headers={"Origin": "https://other.example.org"}).status_code == 403
    assert client.put(f"{ROOT}/target-role", json={"role": "backend", "student_id": str(uuid4())}).status_code == 422
    assert client.get(f"{ROOT}/history?weeks=99").status_code == 422
    assert client.get(f"{ROOT}/summary?role=unknown").status_code == 404


def test_new_student_profile_target_affects_personalization_only(student, engine):
    student_id = uid(engine)
    with Session(engine) as db, db.begin():
        profile = db.get(StudentProfile, student_id)
        profile.target_job_roles = ["Backend Developer", "QA Engineer"]
        profile.cgpa = 10
        profile.college = "Different institution"
        profile.technical_skills = ["Python", "SQL", "Cloud deployment"]
    result = overview(student)
    assert (result["primary_role"], result["assessed_topics"], result["readiness"]["index"]) == ("backend", 0, None)
    assert result["readiness"]["coverage"] == 0
    assert result["suggestions"][0]["kind"] == "diagnostic"
    assert "Python" in result["suggestions"][0]["reason"] or result["suggestions"][0]["topic"] in result["readiness"]["missing_critical"]
    compare = expect(student.get(f"{ROOT}/comparison"))["roles"]
    assert len(compare) == 6 and all(row["readiness"]["index"] is None for row in compare)
    expect(student.put(f"{ROOT}/target-role", json={"role": "technical-support"}))
    assert overview(student)["primary_role"] == "technical-support"
    assert overview(student, "backend")["primary_role"] == "technical-support"


def test_finalization_updates_readiness_worker_and_excludes_invalid_open_and_expired(student, engine):
    student_id = uid(engine)
    expect(student.put(f"{ROOT}/target-role", json={"role": "backend"}))
    with Session(engine) as db, db.begin():
        complete_topic(db, student_id, "java", correct=10, age_days=91)
        damaged = complete_topic(db, student_id, "dbms", correct=10)
        damaged.result = {**damaged.result, "correct": 0}
    opened = start(student, topic="sql")
    assert "correct_index" not in opened["questions"][0] and "explanation" not in opened["questions"][0]
    before = overview(student)
    assert before["excluded_attempts"] == 1 and before["assessed_topics"] == 0
    assert answer(student, opened, 1, None, marked=True).status_code == 204
    expect(student.post(path(opened, "/submit")))
    worker.sweep_readiness(make_session_factory(engine))
    with Session(engine) as db:
        snapshots = list(db.scalars(select(ReadinessSnapshot).where(ReadinessSnapshot.user_id == student_id)))
        assert {row.result["eligible_questions"] for row in snapshots} >= {0, 10}
        queue = db.get(RefreshQueue, student_id)
        assert queue.policy_key == POLICY_KEY
        assert queue.due_at > database_now(db)
    after = overview(student)
    sample = expect(student.get(f"{ROOT}/topics/sql"))["estimate"]
    assert after["assessed_topics"] == 1 and after["readiness"]["index"] is None
    assert sample["proficiency"] == 0 and sample["counts"]["unanswered"] == 10
    assert after["readiness"]["coverage"] > 0 and after["excluded_attempts"] == 1
    assert expect(student.get(f"{ROOT}/topics/java"))["estimate"]["proficiency"] is None
    keys = ("correct_index", "explanation", "selected_index", "prompt")
    assert all(key not in sample for key in keys)
    assert len(expect(student.get(f"{ROOT}/history?weeks=4"))["points"]) >= 2
    assert len(expect(student.get(f"{ROOT}/history?weeks=8"))["points"]) == len(expect(student.get(f"{ROOT}/history?weeks=12"))["points"])


def test_objective_recruitment_rounds_are_deduplicated_with_normal_assessments(student, engine):
    student_id = uid(engine)
    simulation = sim(student, template="backend")
    open_round(student, simulation, 1)
    count = simulation["template"]["rounds"][0]["count"]
    answers(student, simulation, 1, engine, correct=count)
    assert submit(student, simulation, 1)["status"] == "qualified"
    open_round(student, simulation, 2)
    count = simulation["template"]["rounds"][1]["count"]
    answers(student, simulation, 2, engine, correct=count)
    assert submit(student, simulation, 2)["status"] == "qualified"
    open_round(student, simulation, 3)
    response = student.post(f"/api/v1/recruitment/simulations/{simulation['id']}/interview/submit")
    assert response.status_code == 200, response.text
    expect(student.put(f"{ROOT}/target-role", json={"role": "backend"}))
    with Session(engine) as db, db.begin():
        now = database_now(db)
        parsed = extract(db, student_id, now, POLICY)
        assert len(parsed.objective_rounds) == 2 and len({row.attempt_id for row in parsed.events}) == 2
        first = next(row for row in parsed.events if row.attempt_id == parsed.objective_rounds[-1].attempt_id)
        # A full standalone set at the same level overlaps the sampled recruitment questions.
        complete_topic(db, student_id, first.topic, correct=5, wrong=5, difficulty=first.difficulty)
        assert first.source == "recruitment"
    result = overview(student)
    objective = result["objective"]
    assert (objective["rounds"], objective["qualified"], objective["rate"], objective["latest_qualified"]) == (2, 2, 100, True)
    assert objective["interview_submitted"] == 1 and objective["interview_self_reviewed"] == 0
    evidence = expect(student.get(f"{ROOT}/topics/{first.topic}"))
    assert evidence["estimate"]["repeated_exposures"] > 0
    assert sum(row["counts"]["total"] for row in evidence["history"]) > evidence["estimate"]["counts"]["total"]
    dashboard = expect(student.get("/api/v1/assessments/dashboard"))
    assert dashboard["completed"] == 1


def test_unseen_first_revision_and_adaptive_idempotence(student, engine):
    def adaptive(topic="python"):
        return expect(student.get(f"{ROOT}/adaptive/{topic}"))
    initial = adaptive()
    assert initial["practice"]["difficulty"] == "easy" and initial["unseen"] == 10
    body = {"request_id": str(uuid4()), "spec": initial["practice"]}
    first = expect(student.post(f"{ROOT}/adaptive/attempts", json=body), 201)
    assert all(not row["seen_before"] for row in first["questions"])
    assert first["id"] == expect(student.post(f"{ROOT}/adaptive/attempts", json=body), 201)["id"]
    assert adaptive()["unseen"] == 0
    revision = expect(student.post(f"{ROOT}/adaptive/attempts", json={**body, "request_id": str(uuid4())}), 201)
    assert all(row["seen_before"] for row in revision["questions"])
    assert expect(student.get(path(revision)))["questions"][0]["seen_before"] is True
    changed = {**body, "spec": {**body["spec"], "mode": "timed"}}
    assert student.post(f"{ROOT}/adaptive/attempts", json=changed).status_code == 409
    unavailable = {**body, "request_id": str(uuid4()), "spec": {**body["spec"], "count": 20}}
    assert student.post(f"{ROOT}/adaptive/attempts", json=unavailable).status_code == 409
    mixed = {**body, "request_id": str(uuid4()), "spec": {**body["spec"], "difficulty": "mixed", "count": 30}}
    created = expect(student.post(f"{ROOT}/adaptive/attempts", json=mixed), 201)
    assert sum(row["seen_before"] for row in created["questions"]) == 10
    assert not any(row["seen_before"] for row in created["questions"][:20])


def test_plan_verifies_only_its_own_attempt_and_preserves_manual_history(student, engine, settings):
    payload = plan_payload()
    plan = expect(student.post(f"{ROOT}/learning-plans", json=payload), 201)
    same_plan = expect(student.post(f"{ROOT}/learning-plans", json=payload), 201)
    assert plan["id"] == same_plan["id"] and len(plan["tasks"]) == 7
    assert student.post(f"{ROOT}/learning-plans", json={**payload, "minutes_per_day": 20}).status_code == 409
    task = next(row for row in plan["tasks"] if row["task"]["kind"] == "diagnostic")
    manual = next(row for row in plan["tasks"] if row["task"]["kind"] == "concept_revision")
    assert overview(student)["progress"] == {"manual": 0, "verified": 0, "pending": 7, "total": 7}
    assert student.post(f"{ROOT}/learning-tasks/{task['id']}/complete").status_code == 409
    manual_path = f"{ROOT}/learning-tasks/{manual['id']}/complete"
    assert expect(student.post(manual_path)) == expect(student.post(manual_path))
    attempt = expect(student.post(f"{ROOT}/learning-tasks/{task['id']}/start"))
    assert expect(student.post(f"{ROOT}/learning-tasks/{task['id']}/start"))["id"] == attempt["id"]
    other = start(student)
    expect(student.post(path(other, "/submit")))
    assert overview(student)["progress"]["verified"] == 0
    expect(student.post(path(attempt, "/submit")))
    result = expect(student.get(f"{ROOT}/learning-plans"))
    assert result["selected"]["progress"] == {"manual": 1, "verified": 1, "pending": 5, "total": 7}
    assert student.put(f"{ROOT}/learning-tasks/{manual['id']}/schedule", json={"scheduled_on": "2026-12-04"}).status_code == 409
    updated = create_plan(student, minutes_per_day=60)
    assert updated["id"] != plan["id"]
    archived = expect(student.get(f"{ROOT}/learning-plans?plan_id={plan['id']}"))["selected"]
    assert archived["archived_at"] and archived["progress"]["verified"] == archived["progress"]["manual"] == 1
    with TestClient(create_app(settings), headers=WRITE_HEADERS) as other_client:
        assert register(other_client, OTHER_STUDENT).status_code == 201
        assert login(other_client, OTHER_STUDENT).status_code == 200
        assert other_client.get(f"{ROOT}/learning-plans?plan_id={plan['id']}").status_code == 404
        assert other_client.post(f"{ROOT}/learning-tasks/{task['id']}/start").status_code == 404
        assert other_client.post(f"{ROOT}/learning-tasks/{manual['id']}/complete").status_code == 404
        assert other_client.put(f"{ROOT}/learning-tasks/{task['id']}/schedule", json={"scheduled_on": "2026-12-04"}).status_code == 404
        assert overview(other_client)["progress"]["total"] == 0
        assert expect(other_client.get(f"{ROOT}/topics/{task['task']['topic']}"))["estimate"]["counts"]["total"] == 0


def test_rescheduling_validates_dates_and_daily_budget(student):
    low = create_plan(student, minutes_per_day=15, study_days=[4, 5])
    first, next_day = low["tasks"][:2]
    url = f"{ROOT}/learning-tasks/{first['id']}/schedule"
    assert student.put(url, json={"scheduled_on": "2026-12-12"}).status_code == 422
    assert student.put(url, json={"scheduled_on": "2026-12-05"}).status_code == 422
    assert student.put(url, json={"scheduled_on": next_day["scheduled_on"]}).status_code == 409
    high = create_plan(student, minutes_per_day=60)
    first, next_day = high["tasks"][:2]
    moved = expect(student.put(f"{ROOT}/learning-tasks/{first['id']}/schedule", json={"scheduled_on": next_day["scheduled_on"]}))
    assert moved["scheduled_on"] == next_day["scheduled_on"]


def test_concurrent_same_request_creates_one_plan_one_task_attempt_one_snapshot(student, engine):
    def together(method, url, **kwargs):
        gate = Barrier(2)
        def call():
            gate.wait(timeout=10)
            return getattr(student, method)(url, **kwargs)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(call) for _ in range(2)]
            return [job.result() for job in jobs]
    plans = together("post", f"{ROOT}/learning-plans", json=plan_payload())
    first, second = [expect(value, 201) for value in plans]
    assert first["id"] == second["id"]
    task = next(row for row in first["tasks"] if row["task"]["kind"] == "diagnostic")
    results = together("post", f"{ROOT}/learning-tasks/{task['id']}/start")
    assert expect(results[0])["id"] == expect(results[1])["id"]
    views = together("get", f"{ROOT}/summary")
    assert expect(views[0])["readiness"]["calculated_at"] == expect(views[1])["readiness"]["calculated_at"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LearningPlan)) == 1
        assert db.scalar(select(func.count()).select_from(AssessmentAttempt)) == 1
        assert db.scalar(select(func.count()).select_from(TaskCompletion)) == 0
        assert db.scalar(select(func.count()).select_from(ReadinessSnapshot)) == 1


def test_real_data_readiness_versions_trends_and_aging(student, engine):
    student_id = uid(engine)
    expect(student.put(f"{ROOT}/target-role", json={"role": "backend"}))
    with Session(engine) as db, db.begin():
        demonstrate_role(db, student_id, "backend")
    score = overview(student)
    data = score["readiness"]
    assert data["index"] == 100 and data["coverage"] == 100
    assert sum(row["contribution"] for row in data["competencies"]) == pytest.approx(100)
    assert overview(student)["readiness"] == data
    assert 100 in [row["index"] for row in expect(student.get(f"{ROOT}/history"))["points"]]
    assert expect(student.get(f"{ROOT}/explanation?role=backend"))["index"] == data["index"]
    expect(student.put(f"{ROOT}/target-role", json={"role": "technical-support"}))
    assert all(row["index"] != 100 for row in expect(student.get(f"{ROOT}/history"))["points"])
    # A policy hash from a previous engine remains stored and excluded from current charts.
    with Session(engine) as db, db.begin():
        saved = db.scalar(select(ReadinessSnapshot).where(ReadinessSnapshot.user_id == student_id,
                          ReadinessSnapshot.result["index"].as_float() == 100).limit(1))
        db.add(ReadinessSnapshot(user_id=student_id, role_id=saved.role_id, policy_key="f" * 64,
                                 evidence_key=saved.evidence_key, algorithm_version="0.9.0",
                                 result={**saved.result, "index": 27}, calculated_at=saved.calculated_at))
        original = next(row for row in read_roles() if row.slug == "backend")
        fresh = original.model_copy(update={"version": 2, "rationale": "Versioned synthetic test benchmark."})
        assert seed_roles(db, [fresh]) == (1, 0)
    chosen = expect(student.put(f"{ROOT}/target-role", json={"role": "backend"}))
    assert chosen["role"]["version"] == 2 and chosen["index"] == 100
    assert [row["index"] for row in expect(student.get(f"{ROOT}/history"))["points"]] == [100]
    with Session(engine) as db, db.begin():
        now = database_now(db)
        queue = service.lock_student(db, student_id)
        role = service.primary_role(db, student_id, service.roles(db))
        future = now + timedelta(days=91)
        context = service.load_context(db, student_id, future)
        service.update_schedule(queue, context, role)
        result = service.record_snapshot(db, student_id, role, context.assess(role), context)
        assert result.index is None and result.coverage == 0
        assert queue.due_at is None
        assert db.scalar(select(func.count()).select_from(ReadinessSnapshot)
                         .where(ReadinessSnapshot.policy_key == "f" * 64)) == 1
