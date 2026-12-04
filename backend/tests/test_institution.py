from concurrent.futures import ThreadPoolExecutor
from csv import reader
from datetime import datetime, timedelta, timezone
from io import StringIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.assessment.seed import read_bank, seed_bank
from app.cli.institution import apply, parser
from app.institution.analytics import period_bounds, protected_partition, ratio, readiness_stats
from app.institution.exports import safe_cell
from app.institution.models import AuditEvent, Batch, Cohort, Department, Institution, Membership, StaffGrant, TrainingAssignment
from app.intelligence.seed import read_roles, seed_roles
from app.main import create_app
from app.models import User, UserRole
from app.services.security import hash_password, new_session_token
from tests.conftest import WRITE_HEADERS
from tests.intelligence_fixtures import complete_topic
from tests.test_accounts import login, register
from tests.test_assessments import path, start

ROOT = "/api/v1/institutional"
PASSWORD = new_session_token()
HASHED = hash_password(PASSWORD)


@pytest.fixture(scope="module")
def bank(engine):
    with Session(engine) as db, db.begin():
        seed_bank(db, read_bank())
        seed_roles(db, read_roles())


def account(db, role):
    user = User(full_name=f"Test {role} {uuid4().hex[:8]}", email=f"{uuid4().hex}@example.org", role=role, password_hash=HASHED)
    db.add(user)
    db.flush()
    return user


def cohort(db, site):
    dept = Department(institution_id=site.id, code=uuid4().hex[:8], name="Computing")
    batch = db.scalar(select(Batch).where(Batch.institution_id == site.id))
    if not batch:
        batch = Batch(institution_id=site.id, year=2027)
        db.add(batch)
    db.add(dept)
    db.flush()
    row = Cohort(institution_id=site.id, department_id=dept.id, batch_id=batch.id)
    db.add(row)
    db.flush()
    return row


@pytest.fixture
def setup(client, engine, bank):
    with Session(engine) as db, db.begin():
        main = Institution(code="first", name="First Test Institute")
        other = Institution(code="other", name="Other Test Institute")
        db.add_all([main, other])
        db.flush()
        c1, c2, c3 = cohort(db, main), cohort(db, main), cohort(db, other)
        learner, outside = account(db, UserRole.STUDENT), account(db, UserRole.STUDENT)
        faculty, officer, observer = (account(db, role) for role in (UserRole.FACULTY, UserRole.PLACEMENT_OFFICER, UserRole.FACULTY))
        db.add_all([
            Membership(user_id=learner.id, cohort_id=c1.id, roll="R001"),
            Membership(user_id=outside.id, cohort_id=c3.id, roll="R001"),
            StaffGrant(user_id=faculty.id, cohort_id=c1.id, individual=True, training=True),
            StaffGrant(user_id=officer.id, institution_id=main.id, individual=True, training=True),
            StaffGrant(user_id=observer.id, cohort_id=c1.id),
        ])
        return dict(learner=(learner.id, learner.email), outside=(outside.id, outside.email), faculty=(faculty.id, faculty.email),
                    officer=(officer.id, officer.email), observer=(observer.id, observer.email),
                    cohort=str(c1.id), sibling=str(c2.id), external=str(c3.id))


def signed(client, fixture, key):
    assert login(client, {"email": fixture[key][1]}, password=PASSWORD).status_code == 200


def url(c, endpoint="report"):
    return f"{ROOT}/cohorts/{c}/{endpoint}"


def expect(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def test_scope_and_revocation_with_active_session(client, setup, engine):
    c = setup["cohort"]
    assert client.get(f"{ROOT}/cohorts").status_code == 401
    signed(client, setup, "faculty")
    assert [row["id"] for row in expect(client.get(f"{ROOT}/cohorts"))] == [c]
    for alien in (setup["sibling"], setup["external"]):
        for endpoint in ("report", "students", "training", "export"):
            assert client.get(url(alien, endpoint)).status_code == 404
    signed(client, setup, "officer")
    assert {row["id"] for row in expect(client.get(f"{ROOT}/cohorts"))} == {c, setup["sibling"]}
    assert client.get(url(setup["external"], "export")).status_code == 404
    with Session(engine) as db, db.begin():
        grant = db.scalar(select(StaffGrant).where(StaffGrant.user_id == setup["officer"][0]))
        grant.revoked_at = database_now(db)
    assert expect(client.get(f"{ROOT}/cohorts")) == []
    assert client.get(url(c)).status_code == 404


def test_separate_permissions_student_membership_and_summary_audit(client, setup, engine):
    c, learner = setup["cohort"], setup["learner"][0]
    signed(client, setup, "observer")
    assert expect(client.get(url(c)))["state"] == "suppressed"
    assert client.get(url(c, "students")).status_code == 404
    assert client.get(url(c, "training")).status_code == 404
    signed(client, setup, "faculty")
    assert expect(client.get(url(c, "students"), params={"search": "R001"}))["total"] == 1
    result = expect(client.get(url(c, f"students/{learner}")))
    assert result["id"] == str(learner) and result["band"] is None
    assert "email" not in result and "password_hash" not in result
    assert client.get(url(c, f"students/{setup['outside'][0]}")).status_code == 404
    with Session(engine) as db:
        event_ = db.scalar(select(AuditEvent).where(AuditEvent.action == "student_summary"))
        assert event_.actor_id == setup["faculty"][0] and event_.subject_id == learner
    signed(client, setup, "learner")
    assert expect(client.get(f"{ROOT}/membership"))["roll"] == "R001"
    assert client.get(url(c)).status_code == 403
    assert client.get(url(c, "export")).status_code == 403
    with Session(engine) as db, db.begin():
        member = db.scalar(select(Membership).where(Membership.user_id == learner))
        member.revoked_at = database_now(db)
    assert expect(client.get(f"{ROOT}/membership")) is None
    signed(client, setup, "faculty")
    assert client.get(url(c, f"students/{learner}")).status_code == 404


@pytest.mark.parametrize("text", ["=1+2", " +2", "\t@SUM(1,2)", "\n-X", "＝1", "\ufeff=7", "   @test"])
def test_csv_neutralizes_formulas(text):
    assert safe_cell(text).startswith("'")
    assert "\r" not in safe_cell(text) and "\n" not in safe_cell(text)


def test_safe_aggregation_units():
    from types import SimpleNamespace
    values = [SimpleNamespace(index=value) for value in (None, 50, 80, 95)]
    assert readiness_stats(values) == {"mean": 75.0, "median": 80.0, "eligible": 3, "unavailable": 1}
    assert readiness_stats([])["mean"] is None and ratio(0, 0) is None
    assert protected_partition((5, 5, 0), 5)
    assert not protected_partition((10, 1, 0), 5)
    start, end = period_bounds(None, datetime(2026, 12, 3, 22, tzinfo=timezone.utc))
    assert start == datetime(2026, 12, 1, tzinfo=timezone.utc) and end.day == 3


def test_publication_suppression_export_and_roster_change(client, setup, engine, monkeypatch):
    from app.institution import analytics
    from uuid import UUID
    c = setup["cohort"]
    signed(client, setup, "faculty")
    assert not expect(client.post(url(c)))["rows"]
    hidden = client.get(url(c, "export"))
    assert hidden.status_code == 200 and "suppressed" in hidden.text
    assert "Verified enrollment" not in hidden.text
    with Session(engine) as db, db.begin():
        added = []
        for index in range(5):
            student = account(db, UserRole.STUDENT)
            db.add(Membership(user_id=student.id, cohort_id=UUID(c), roll=f"T{index}"))
            added.append(student.id)
        learner = setup["learner"][0]
        complete_topic(db, learner, "java", correct=7, wrong=1)
        cutoff = database_now(db) + timedelta(hours=2)
        # Fixed historical period for synthetic evidence independent of the wall clock's day.
        if cutoff.day == 1:
            cutoff += timedelta(days=1)
    monkeypatch.setattr(analytics, "database_now", lambda db: cutoff)
    assert expect(client.get(url(c)))["state"] == "unpublished"
    assert client.post(url(c), headers={"Origin": "https://example.org"}).status_code == 403
    with ThreadPoolExecutor(max_workers=2) as pool:
        outputs = list(pool.map(lambda _: expect(client.post(url(c))), range(2)))
    result = outputs[0]
    assert result == outputs[1] and result["state"] == "published"
    assert next(row for row in result["rows"] if row["metric"] == "Verified enrollment")["value"] == 6
    assert next(row for row in result["rows"] if row["metric"] == "Assessment participation")["value"] is None
    csv = client.get(url(c, "export"), params={"section": "overview"})
    assert csv.status_code == 200
    fields = list(reader(StringIO(csv.text.lstrip("\ufeff"))))
    assert any(row[2:4] == ["Assessment participation", ""] for row in fields)
    assert "student_summary" not in csv.text and "R001" not in csv.text
    with Session(engine) as db, db.begin():
        member = db.scalar(select(Membership).where(Membership.user_id == added[-1]))
        member.revoked_at = database_now(db)
    assert expect(client.get(url(c)))["state"] == "roster_changed"
    assert "Verified enrollment" not in client.get(url(c, "export")).text


def config(engine, kind="diagnostic"):
    with Session(engine) as db:
        today = database_now(db).date()
    return dict(title="SQL diagnostic", description="Identify which SQL concepts need more practice.",
                topic="sql", kind=kind, difficulty="easy", starts=today.isoformat(),
                due=(today + timedelta(days=2)).isoformat(), minutes=15)


def test_training_integrity_and_history(client, setup, engine, settings):
    c = setup["cohort"]
    signed(client, setup, "faculty")
    endpoint = url(c, "training")
    assert client.post(url(setup["external"], "training"), json=config(engine)).status_code == 404
    draft = expect(client.post(endpoint, json=config(engine)), 201)
    manual = expect(client.post(endpoint, json=config(engine, "workshop")), 201)
    assert draft["status"] == "draft"
    with TestClient(create_app(settings), headers=WRITE_HEADERS) as learner:
        signed(learner, setup, "learner")
        assert expect(learner.get(f"{ROOT}/assigned-training")) == []
        for row in (draft, manual):
            for _ in range(2):
                assert expect(client.put(f"{endpoint}/{row['id']}", json={"status": "published"}))["status"] == "published"
        entries = expect(learner.get(f"{ROOT}/assigned-training"))
        item = next(r for r in entries if r["id"] == draft["id"])
        workshop = next(r for r in entries if r["id"] == manual["id"])
        attempt = expect(learner.post(f"{ROOT}/assigned-training/{item['assignment']}/start"))
        assert attempt["id"] == expect(learner.post(f"{ROOT}/assigned-training/{item['assignment']}/start"))["id"]
        assert learner.post(f"{ROOT}/assigned-training/{item['assignment']}/complete").status_code == 409
        assert "correct_index" not in attempt["questions"][0]
        ordinary = start(learner, topic="sql")
        expect(learner.post(path(ordinary, "/submit")))
        assert next(r for r in expect(learner.get(f"{ROOT}/assigned-training")) if r["id"] == draft["id"])["participation"] == "started"
        expect(learner.post(path(attempt, "/submit")))
        for _ in range(2):
            assert learner.post(f"{ROOT}/assigned-training/{workshop['assignment']}/complete").status_code == 204
        checked = {r["kind"]: r["participation"] for r in expect(learner.get(f"{ROOT}/assigned-training"))}
        assert checked == {"diagnostic": "verified", "workshop": "self_reported"}
        signed(learner, setup, "outside")
        assert learner.post(f"{ROOT}/assigned-training/{item['assignment']}/start").status_code == 404
    expect(client.put(f"{endpoint}/{draft['id']}", json={"status": "completed"}))
    expect(client.put(f"{endpoint}/{draft['id']}", json={"status": "archived"}))
    report = expect(client.get(f"{endpoint}/{draft['id']}/report"))
    assert report["comparison"]["state"] == "insufficient"
    assert report["participation"]["state"] == "suppressed"
    exported = client.get(f"{endpoint}/{draft['id']}/export")
    assert exported.status_code == 200 and "suppressed" in exported.text
    assert '"verified","",' in exported.text and "R001" not in exported.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(TrainingAssignment)) == 2


def test_cli_idempotence_and_wrong_role(engine, setup):
    with Session(engine) as db, db.begin():
        one = apply(db, parser().parse_args(["institution", "fixture", "Fixture institute"]))
        two = apply(db, parser().parse_args(["institution", "fixture", "Fixture institute"]))
        assert one.id == two.id
        with pytest.raises(ValueError, match="Only student"):
            apply(db, parser().parse_args(["enroll", setup["officer"][1], "--cohort", setup["cohort"], "--roll", "R02"]))


def test_batch_queries_for_250_members(client, setup, engine, capsys):
    from time import perf_counter
    from uuid import UUID
    from app.institution.analytics import aggregate
    with Session(engine) as db, db.begin():
        ids = [setup["learner"][0]]
        for index in range(249):
            if index >= 50:
                break
            user = account(db, UserRole.STUDENT)
            db.add(Membership(user_id=user.id, cohort_id=UUID(setup["cohort"]), roll=f"Benchmark-{index}"))
            ids.append(user.id)
            complete_topic(db, user.id, "sql", correct=index % 11)
        remaining = [User(email=f"benchmark-{index}@example.org", full_name="Synthetic benchmark student",
                          password_hash=HASHED, role=UserRole.STUDENT) for index in range(199)]
        db.add_all(remaining)
        db.flush()
        for index, user in enumerate(remaining):
            db.add(Membership(user_id=user.id, cohort_id=UUID(setup["cohort"]), roll=f"Unassessed-{index}"))
            ids.append(user.id)
        assert len(ids) == 250
        now = database_now(db) + timedelta(seconds=1)
    calls = []
    def count(conn, cursor, statement, parameters, context, executemany):
        calls.append(statement)
    event.listen(engine, "before_cursor_execute", count)
    try:
        with Session(engine) as db:
            tick = perf_counter()
            result = aggregate(db, ids, now - timedelta(days=10), now, 5)
            elapsed = perf_counter() - tick
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(calls) <= 15
    assert next(row for row in result["rows"] if row["metric"] == "Assessment completions")["value"] == 50
    with capsys.disabled():
        print(f"Institution benchmark: 250 learners / 50 scored assessments, {len(calls)} SQL statements, {elapsed:.3f}s.")


def test_institution_overview_retains_live_acl(client, setup, engine):
    signed(client, setup, "officer")
    with Session(engine) as db:
        main = db.scalar(select(Institution.id).where(Institution.code == "first"))
        other = db.scalar(select(Institution.id).where(Institution.code == "other"))
    route = f"{ROOT}/institutions/{main}/overview"
    output = expect(client.get(route))
    assert {r["state"] for r in output["cohorts"]} == {"empty", "suppressed"}
    assert all(not r["metrics"] for r in output["cohorts"])
    assert client.get(f"{ROOT}/institutions/{other}/overview").status_code == 404
    signed(client, setup, "faculty")
    assert len(expect(client.get(route))["cohorts"]) == 1


def test_demo_seed_refuses_regular_database(engine):
    from app.cli.demo import seed
    with Session(engine) as db, pytest.raises(ValueError, match="dedicated demonstration"):
        seed(db, "example@example.org")


def test_real_role_and_recruitment_denominators(client, setup, engine):
    from datetime import timedelta
    from app.assessment.models import AssessmentAttempt
    from app.institution.analytics import aggregate
    from app.intelligence.models import CareerRole, TargetRole
    from app.recruitment import workflow
    from app.recruitment.schemas import StartSimulation
    from app.recruitment.seed import seed_bank as seed_recruitment
    from tests.intelligence_fixtures import demonstrate_role, grade_attempt

    with Session(engine) as db, db.begin():
        seed_recruitment(db)
        ids = []
        role = db.scalar(select(CareerRole).where(CareerRole.slug == "backend").order_by(CareerRole.version.desc()).limit(1))
        for index in range(10):
            student = account(db, UserRole.STUDENT)
            ids.append(student.id)
            db.add(TargetRole(user_id=student.id, role_id=role.id))
            if index < 5:
                demonstrate_role(db, student.id, "backend")
            for _ in range(2 if index == 9 else 1):
                run = workflow.create_simulation(db, student.id, StartSimulation(template="backend", request_id=uuid4()))
                round_ = workflow.open_round(db, run, 1)
                attempt = db.get(AssessmentAttempt, round_.assessment_id)
                if index < 5:
                    grade_attempt(attempt, correct=len(attempt.questions))
                workflow.finish_objective(db, run, round_, database_now(db))
        now = database_now(db) + timedelta(seconds=1)
    with Session(engine) as db:
        result = aggregate(db, ids, now - timedelta(days=2), now, 5)
    rows = {r["metric"]: r for r in result["rows"]}
    assert rows["Mean readiness"]["value"] == 100
    assert rows["Median readiness"]["denominator"] == 5
    assert rows["Insufficient evidence"]["value"] == 5
    assert rows["Mean readiness"]["role"] == "backend"
    assert rows["Latest round qualification"]["value"] == 50 and rows["Latest round qualification"]["denominator"] == 10
    assert rows["Attempt qualification"]["value"] == 45.45 and rows["Attempt qualification"]["denominator"] == 11
    assert rows["Eliminations"]["value"] == 6
    assert not any("technical" in row["group"] for row in result["rows"] if row["section"] == "recruitment")
    priorities = [row["priority"] for row in result["priorities"]]
    assert priorities == sorted(priorities) and priorities[0] == 1
