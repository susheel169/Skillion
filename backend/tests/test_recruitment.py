from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.assessment.models import AssessmentAttempt, AttemptQuestion
from app.assessment.seed import read_bank, seed_bank as seed_assessment
from app.main import create_app
from app.recruitment.models import FinalReport, InterviewQuestion, RecruitmentTemplate, RoundAttempt, RoundEvaluation, Simulation
from app.recruitment.seed import read_bank as read_recruitment, seed_bank
from tests.test_accounts import OTHER_STUDENT, login, register

ROOT = "/api/v1/recruitment"
ASSESSMENTS = "/api/v1/assessments"


@pytest.fixture(scope="module")
def bank(engine):
    with Session(engine) as db, db.begin():
        seed_assessment(db, read_bank())
        seed_bank(db)


@pytest.fixture
def student(client, bank):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client


def sim(client, template="backend", request_id=None):
    response = client.post(f"{ROOT}/simulations", json={"template": template, "request_id": str(request_id or uuid4())})
    assert response.status_code == 201, response.text
    return response.json()


def base(simulation):
    return f"{ROOT}/simulations/{simulation['id']}"


def open_round(client, simulation, position):
    response = client.post(f"{base(simulation)}/rounds/{position}/start")
    assert response.status_code == 200, response.text
    return response.json()


def objective_path(simulation, position):
    return f"{base(simulation)}/objective/{position}"


def answer_keys(engine, assessment_id):
    with Session(engine) as db:
        items = db.scalars(
            select(AttemptQuestion).where(AttemptQuestion.attempt_id == UUID(assessment_id)).order_by(AttemptQuestion.position)
        ).all()
        return [item.snapshot for item in items]


def answers(client, simulation, position, engine, *, correct, wrong=0):
    url = objective_path(simulation, position)
    attempt = client.get(url).json()
    for index, question in enumerate(answer_keys(engine, attempt["id"])[:correct + wrong], 1):
        choice = question["correct_index"] if index <= correct else (question["correct_index"] + 1) % 4
        write = client.put(f"{url}/answers/{index}", json={"selected_index": choice, "marked_for_review": False})
        assert write.status_code == 204, write.text


def submit(client, simulation, position):
    response = client.post(f"{objective_path(simulation,position)}/submit")
    assert response.status_code == 200, response.text
    return response.json()


def reach_interview(client, simulation, engine):
    for position in (1, 2):
        open_round(client, simulation, position)
        config = simulation["template"]["rounds"][position - 1]
        answers(client, simulation, position, engine, correct=config["count"])
        assert submit(client, simulation, position)["status"] == "qualified"
    open_round(client, simulation, 3)
    return f"{base(simulation)}/interview"


def report(client, simulation):
    response = client.get(f"{base(simulation)}/report")
    assert response.status_code == 200, response.text
    return response.json()


def test_bank_shape_and_repeat_seed(bank, engine):
    templates, questions = read_recruitment()
    assert len(templates) == 6
    assert len(questions) == 90
    assert len({item["prompt"].casefold() for item in questions}) == 90
    assert all(len(item["guidance"]["rubric"]) >= 2 for item in questions)
    for item in templates:
        assert {q["category"] for q in questions if q["role"] == item.slug} == {
            "technical", "programming", "behavioral", "project", "communication", "hr", "situational",
        }
    with Session(engine) as db, db.begin():
        assert seed_bank(db) == (0, 0)
        assert db.scalar(select(func.count()).select_from(RecruitmentTemplate)) == 6
        assert db.scalar(select(func.count()).select_from(InterviewQuestion)) == 90


def test_idempotent_creation_aptitude_and_technical_distributions(student, engine):
    templates = student.get(f"{ROOT}/templates")
    assert templates.status_code == 200
    assert len(templates.json()) == 6
    assert "reference" not in templates.text.lower()
    request_id = uuid4()
    item = sim(student, "product-engineering", request_id)
    assert item["status"] == "not_started"
    assert sim(student, "product-engineering", request_id) == item
    assert student.post(f"{base(item)}/rounds/2/start").status_code == 409
    assert student.get(f"{base(item)}/interview").status_code == 409

    for position in (1, 2):
        opened = open_round(student, item, position)
        assert open_round(student, item, position) == opened
        assert opened["status"] == "in_progress"
        url = objective_path(item, position)
        public = student.get(url).json()
        config = item["template"]["rounds"][position - 1]
        assert len(public["questions"]) == config["count"]
        assert len({row["prompt"] for row in public["questions"]}) == config["count"]
        assert all("correct_index" not in question and "explanation" not in question for question in public["questions"])
        assert student.get(f"{url}/result").status_code == 409
        assert Counter((row["topic"], row["difficulty"]) for row in answer_keys(engine, public["id"])) == {
            (row["topic"], row["difficulty"]): row["count"] for row in config["allocations"]
        }
        assert student.get(f"{ASSESSMENTS}/attempts/{public['id']}").status_code == 404
        assert student.post(f"{ASSESSMENTS}/attempts/{public['id']}/submit").status_code == 404
        answers(student, item, position, engine, correct=(config["cutoff"] * config["count"] + 99) // 100)
        done = submit(student, item, position)
        assert done["status"] == "qualified"
        assert done["rounds"][position - 1]["qualified"] is True
        assert student.put(f"{url}/answers/1", json={"selected_index": 0, "marked_for_review": False}).status_code == 409
        assert "explanation" in student.get(f"{url}/result").json()["review"][0]
    assert student.get(f"{ASSESSMENTS}/history").json()["count"] == 0
    assert student.get(f"{ASSESSMENTS}/dashboard").json()["completed"] == 0
    assert student.get(f"{ASSESSMENTS}/catalog").json()["active"] == []


@pytest.mark.parametrize("failed", [1, 2])
def test_elimination_analysis_shortfall_and_revision(student, engine, failed):
    item = sim(student)
    if failed == 2:
        open_round(student, item, 1)
        answers(student, item, 1, engine, correct=6)
        assert submit(student, item, 1)["status"] == "qualified"
    open_round(student, item, failed)
    answers(student, item, failed, engine, correct=2, wrong=3)
    done = submit(student, item, failed)
    assert done["status"] == "eliminated"
    assert submit(student, item, failed) == done
    assert student.post(f"{base(item)}/rounds/{failed + 1}/start").status_code == 409
    outcome = report(student, item)
    failure = outcome["failure"]
    config = item["template"]["rounds"][failed - 1]
    cutoff, count = config["cutoff"], config["count"]
    expected_score = 200 / count
    assert (failure["position"], failure["score"], failure["cutoff"], failure["shortfall"]) == (
        failed, expected_score, cutoff, cutoff - expected_score,
    )
    assert (failure["correct"], failure["incorrect"], failure["unanswered"]) == (2, 3, count - 5)
    assert 0 <= failure["time_seconds"] < failure["available_seconds"]
    assert len(failure["revisions"]) == count - 2
    assert Counter(item["outcome"] for item in failure["revisions"]) == {"incorrect": 3, "unanswered": count - 5}
    assert sum(item["total"] for item in failure["difficulties"]) == count
    assert any(topic["evidence"] == "insufficient" for topic in failure["topics"])
    assert all(topic["accuracy"] is None for topic in failure["topics"] if topic["unanswered"] == topic["total"])
    assert outcome["priority_topics"]


def test_interview_response_review_and_final_report(student, engine):
    item = sim(student, "quality-assurance")
    url = reach_interview(student, item, engine)
    initial = student.get(url).json()
    assert not initial["submitted"]
    assert len(initial["prompts"]) == 4
    assert all("guidance" not in prompt and "ratings" not in prompt for prompt in initial["prompts"])
    assert student.post(f"{url}/review", json={"items": []}).status_code == 409
    assert student.put(f"{url}/answers/1", json={"answer": "x" * 4001}).status_code == 422
    assert student.put(f"{url}/answers/1", json={"answer": "I verified the boundary in an isolated test."}).status_code == 204
    assert student.put(f"{url}/answers/9", json={"answer": "Invalid position"}).status_code == 404
    assert student.get(url).json()["prompts"][0]["answer"].startswith("I verified")

    submitted = student.post(f"{url}/submit").json()
    assert submitted["prompts"] == student.get(url).json()["prompts"]
    assert submitted["submitted"]
    assert submitted["prompts"][0]["words"] == 8
    assert submitted["prompts"][0]["guidance"]["rubric"]
    assert student.put(f"{url}/answers/1", json={"answer": "rewriting"}).status_code == 409
    assert student.get(base(item)).json()["status"] == "awaiting_self_review"
    assert student.post(f"{url}/review", json={"items": []}).status_code == 422
    assert student.post(f"{url}/review", json={"items": [{"position": 1, "ratings": ["covered", "excellent"]}]}).status_code == 422
    ratings = {"items": [{"position": 1, "ratings": ["partial", "missing"]}]}
    reviewed = student.post(f"{url}/review", json=ratings)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "completed"
    assert student.post(f"{url}/review", json=ratings).json() == reviewed.json()

    outcome = report(student, item)
    assert outcome["summary"]["qualified"] == 2
    assert outcome["interview"]["reviewed"] and outcome["interview"]["answered"] == 1
    assert outcome["interview"]["self_ratings"] == {"covered": 0, "partial": 1, "missing": 1}
    assert "score" not in outcome["interview"]
    assert outcome["failure"] is None
    assert len(outcome["objective_rounds"]) == 2
    assert student.get(f"{ROOT}/history?status=completed&search=QA").json()["count"] == 1
    assert student.get(f"{ROOT}/history?status=eliminated").json()["count"] == 0
    metrics = student.get(f"{ROOT}/dashboard").json()
    assert (metrics["attempted"], metrics["completed"], metrics["objective_qualified"]) == (1, 1, 2)
    assert metrics["recent"][0]["status"] == "completed"


def test_server_timer_autofinalizes_and_rejects_late_answers(student, engine):
    item = sim(student)
    opened = open_round(student, item, 1)
    assessment_id = UUID(opened["rounds"][0]["assessment_id"])
    with engine.begin() as connection:
        earlier, due = func.clock_timestamp() - timedelta(minutes=2), func.clock_timestamp() - timedelta(minutes=1)
        connection.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == assessment_id).values(started_at=earlier, deadline=due))
        connection.execute(update(RoundAttempt).where(RoundAttempt.assessment_id == assessment_id).values(started_at=earlier, deadline=due))
    end = monotonic() + 9
    while monotonic() < end:
        with Session(engine) as db:
            if db.get(Simulation, UUID(item["id"])).status == "eliminated":
                break
        sleep(0.15)
    else:
        pytest.fail("The worker did not finalize the expired recruitment round.")
    bad = student.put(f"{objective_path(item, 1)}/answers/1", json={"selected_index": 1, "marked_for_review": False})
    assert bad.status_code == 409
    failure = report(student, item)["failure"]
    assert failure["timed_out"] and failure["unanswered"] == 10 and failure["score"] == 0


def test_interview_deadline_and_abandonment(student, engine):
    item = sim(student)
    url = reach_interview(student, item, engine)
    assert student.put(f"{url}/answers/1", json={"answer": "Saved on time."}).status_code == 204
    with engine.begin() as db:
        db.execute(update(RoundAttempt).where(RoundAttempt.simulation_id == UUID(item["id"]), RoundAttempt.position == 3).values(
            started_at=func.clock_timestamp() - timedelta(minutes=2),
            deadline=func.clock_timestamp() - timedelta(minutes=1),
        ))
    assert student.put(f"{url}/answers/2", json={"answer": "Arrived late"}).status_code == 409
    result = student.get(url).json()
    assert result["submitted"] and result["prompts"][0]["answer"] == "Saved on time."
    closed = student.post(f"{base(item)}/abandon").json()
    assert closed["status"] == "abandoned"
    assert not student.get(url).json()["review_available"]
    assert report(student, item)["interview"]["timed_out"]


def test_concurrent_start_and_submission(student, settings, engine):
    item = sim(student)
    cookie = {settings.cookie_name: student.cookies.get(settings.cookie_name)}
    headers = dict(student.headers)

    def concurrent_post(url):
        barrier = Barrier(2, timeout=5)

        def go():
            with TestClient(create_app(settings), headers=headers, cookies=cookie) as other:
                barrier.wait()
                result = other.post(url)
                assert result.status_code == 200, result.text
                return result.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = [pool.submit(go) for _ in range(2)]
            assert first.result() == second.result()

    concurrent_post(f"{base(item)}/rounds/1/start")
    concurrent_post(f"{objective_path(item,1)}/submit")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(RoundAttempt)) == 1
        assert db.scalar(select(func.count()).select_from(RoundEvaluation)) == 1
        assert db.scalar(select(func.count()).select_from(FinalReport)) == 1


def test_cross_account_history_and_restart(student, settings):
    item = sim(student)
    open_round(student, item, 1)
    old = base(item)
    restarted = student.post(f"{old}/restart")
    assert restarted.status_code == 200
    assert restarted.json()["id"] != item["id"]
    assert student.post(f"{old}/restart").json() == restarted.json()
    assert report(student, item)["summary"]["status"] == "abandoned"
    assert student.get(f"{old}/objective/1").status_code == 409
    assert student.get(f"{ROOT}/history").json()["count"] == 2

    with TestClient(create_app(settings), headers=dict(student.headers)) as other:
        assert other.get(f"{ROOT}/templates").status_code == 401
        assert register(other, OTHER_STUDENT).status_code == 201
        assert login(other, OTHER_STUDENT).status_code == 200
        for path in (old, f"{old}/report", f"{old}/objective/1", f"{old}/interview"):
            assert other.get(path).status_code == 404
        for path in (f"{old}/rounds/1/start", f"{old}/objective/1/submit", f"{old}/restart"):
            assert other.post(path).status_code == 404
        assert other.get(f"{ROOT}/history").json()["count"] == 0
        assert other.get(f"{ROOT}/dashboard").json()["attempted"] == 0


def test_history_pagination_and_status_filters(student):
    assert student.post(f"{ROOT}/simulations", json={
        "template": "backend", "request_id": str(uuid4()), "status": "completed",
    }).status_code == 422
    entries = [sim(student, "technical-support") for _ in range(11)]
    assert student.post(f"{base(entries[0])}/abandon").json()["status"] == "abandoned"
    first = student.get(f"{ROOT}/history?search=Technical%20Support").json()
    second = student.get(f"{ROOT}/history?page=2").json()
    assert first["count"] == 11 and len(first["entries"]) == 10
    assert second["count"] == 11 and len(second["entries"]) == 1
    assert second["entries"][0]["id"] == entries[0]["id"]
    assert student.get(f"{ROOT}/history?status=abandoned").json()["count"] == 1
    assert student.get(f"{ROOT}/history?status=not_started").json()["count"] == 10
    assert student.get(f"{ROOT}/dashboard").json()["attempted"] == 0
    open_round(student, entries[1], 1)
    assert student.get(f"{ROOT}/dashboard").json()["attempted"] == 1
