from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from time import monotonic, sleep
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.assessment.models import AssessmentAttempt, AttemptQuestion, SubmittedAnswer
from app.assessment.seed import read_bank, seed_bank
from app.main import create_app
from tests.test_accounts import LOGIN, OTHER_STUDENT, REGISTER, STUDENT, login, register

BASE = "/api/v1/assessments"
CONFIG = {"category": "technical", "topic": "python", "difficulty": "easy", "question_count": 10, "mode": "practice"}


@pytest.fixture(scope="module")
def seeded(engine):
    with Session(engine) as db, db.begin():
        seed_bank(db, read_bank())


@pytest.fixture
def student(client, seeded):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client


def start(client, **overrides):
    response = client.post(f"{BASE}/attempts", json={**CONFIG, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def path(attempt, suffix=""):
    return f"{BASE}/attempts/{attempt['id']}{suffix}"


def keys(engine, attempt):
    with Session(engine) as db:
        rows = db.scalars(select(AttemptQuestion).where(
            AttemptQuestion.attempt_id == UUID(attempt["id"])
        ).order_by(AttemptQuestion.position)).all()
        return [row.snapshot["correct_index"] for row in rows]


def answer(client, attempt, position, index, marked=False):
    return client.put(path(attempt, f"/answers/{position}"), json={"selected_index": index, "marked_for_review": marked})


def make_overdue(engine, attempt):
    with engine.begin() as db:
        db.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == UUID(attempt["id"])).values(
            started_at=func.clock_timestamp() - timedelta(minutes=15),
            deadline=func.clock_timestamp() - timedelta(minutes=2),
        ))


def test_catalog_support_and_random_distinct_attempts(student):
    result = student.get(f"{BASE}/catalog").json()
    assert len(result["topics"]) == 13
    assert result["seconds_per_question"] == 75
    assert all({level: 10 for level in ("easy", "medium", "hard")} == row["counts"] for row in result["topics"])
    assert student.post(f"{BASE}/attempts", json={**CONFIG, "question_count": 20}).status_code == 422
    assert student.post(f"{BASE}/attempts", json={**CONFIG, "topic": "verbal-ability"}).status_code == 422
    attempts = [start(student, topic=None, difficulty="mixed", question_count=30) for _ in range(3)]
    question_sets = [frozenset(item["prompt"] for item in attempt["questions"]) for attempt in attempts]
    assert len(set(question_sets)) == 3
    assert all(len(item) == 30 for item in question_sets)
    assert len(student.get(f"{BASE}/catalog").json()["active"]) == 3


def test_answers_server_scoring_and_dashboard(student, engine):
    attempt = start(student)
    assert student.get(path(attempt, "/result")).status_code == 409
    for loaded in (attempt, student.get(path(attempt)).json()):
        assert all("correct_index" not in question and "explanation" not in question for question in loaded["questions"])
        assert all(len(question["options"]) == 4 for question in loaded["questions"])
    correct = keys(engine, attempt)
    assert answer(student, attempt, 1, (correct[0] + 1) % 4, True).status_code == 204
    assert answer(student, attempt, 1, correct[0], True).status_code == 204
    assert answer(student, attempt, 2, (correct[1] + 1) % 4).status_code == 204
    assert answer(student, attempt, 3, correct[2]).status_code == 204
    assert answer(student, attempt, 4, 0).status_code == 204
    assert answer(student, attempt, 4, None).status_code == 204
    assert answer(student, attempt, 11, 1).status_code == 404
    assert answer(student, attempt, 1, True).status_code == 422
    assert answer(student, attempt, 1, 4).status_code == 422
    assert student.put(path(attempt, "/answers/1"), json={
        "selected_index": 0, "marked_for_review": False, "score": 100,
    }).status_code == 422

    resumed = student.get(path(attempt)).json()["questions"]
    assert resumed[0]["selected_index"] == correct[0]
    assert resumed[0]["marked_for_review"] is True
    assert resumed[3]["selected_index"] is None
    assert student.get(f"{BASE}/dashboard").json()["completed"] == 0

    completed = student.post(path(attempt, "/submit"))
    assert completed.status_code == 200, completed.text
    payload = completed.json()
    expected = {"total": 10, "correct": 2, "incorrect": 1, "unanswered": 7, "score": 20.0, "accuracy": 66.67}
    assert {key: payload["result"][key] for key in expected} == expected
    assert payload["result"]["topics"][0]["label"] == "Python"
    assert payload["result"]["difficulties"][0]["label"] == "Easy"
    assert payload["result"]["weaknesses"] == ["Python"]
    assert payload["review"][0]["correct_index"] == correct[0]
    assert payload["review"][0]["explanation"]
    assert student.post(path(attempt, "/submit")).json() == payload
    assert student.get(path(attempt, "/result")).json() == payload
    assert answer(student, attempt, 1, 0).status_code == 409

    report = student.get(f"{BASE}/dashboard")
    assert report.status_code == 200, report.text
    metrics = report.json()
    assert metrics["completed"] == metrics["evaluated_topics"] == metrics["categories"]["technical"] == 1
    assert metrics["average_score"] == 20
    assert metrics["average_accuracy"] == 66.67
    assert metrics["recent"][0]["id"] == attempt["id"]
    assert metrics["daily_scores"][0]["score"] == 20
    retake = student.post(path(attempt, "/retake"))
    assert retake.status_code == 201, retake.text
    assert retake.json()["id"] != attempt["id"]
    assert all(question["selected_index"] is None for question in retake.json()["questions"])


def test_empty_submission_and_history_filters(student):
    python_attempt = start(student)
    zero = student.post(path(python_attempt, "/submit")).json()["result"]
    assert (zero["correct"], zero["incorrect"], zero["unanswered"], zero["accuracy"], zero["score"]) == (0, 0, 10, 0, 0)
    assert zero["strengths"] == zero["weaknesses"] == []
    aptitude = start(student, category="aptitude", topic="verbal-ability", difficulty="hard")
    assert student.post(path(aptitude, "/submit")).status_code == 200
    assert student.get(f"{BASE}/dashboard").json()["evaluated_topics"] == 0
    listing = student.get(f"{BASE}/history?page_size=1").json()
    assert listing["count"] == 2
    assert listing["entries"][0]["id"] == aptitude["id"]
    assert student.get(f"{BASE}/history?page_size=1&page=2").json()["entries"][0]["id"] == python_attempt["id"]
    assert student.get(f"{BASE}/history?topic=python&difficulty=easy").json()["count"] == 1
    assert student.get(f"{BASE}/history?search=verbal&category=aptitude").json()["count"] == 1
    assert student.get(f"{BASE}/history?search=%25").json()["count"] == 0


def test_timer_rejects_late_changes_and_recovers_result(student, engine):
    attempt = start(student, mode="timed")
    assert attempt["deadline"] and not attempt["completed_at"]
    assert answer(student, attempt, 1, keys(engine, attempt)[0]).status_code == 204
    make_overdue(engine, attempt)
    assert answer(student, attempt, 2, 1).status_code == 409
    updated = student.get(path(attempt)).json()
    assert updated["completed_at"] == updated["deadline"]
    assert updated["questions"] == []
    result = student.get(path(attempt, "/result")).json()["result"]
    assert result["correct"] == 1 and result["unanswered"] == 9 and result["timed_out"]


def test_worker_automatically_submits_without_browser_request(student, engine):
    attempt = start(student, mode="timed")
    make_overdue(engine, attempt)
    end = monotonic() + 8
    while monotonic() < end:
        with Session(engine) as db:
            row = db.get(AssessmentAttempt, UUID(attempt["id"]))
            if row.completed_at is not None:
                assert row.result["timed_out"] is True
                assert row.result["unanswered"] == 10
                return
        sleep(0.1)
    pytest.fail("The worker did not close the expired attempt within eight seconds.")


def test_duplicate_submissions_are_concurrent_and_identical(student, settings, engine):
    attempt = start(student)
    barrier = Barrier(2, timeout=5)
    cookie = {settings.cookie_name: student.cookies.get(settings.cookie_name)}
    headers = dict(student.headers)

    def submit():
        with TestClient(create_app(settings), headers=headers, cookies=cookie) as api:
            barrier.wait()
            response = api.post(path(attempt, "/submit"))
            assert response.status_code == 200, response.text
            return response.json()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.submit(submit), executor.submit(submit)
        assert first.result() == second.result()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AssessmentAttempt)) == 1
        assert db.scalar(select(func.count()).select_from(SubmittedAnswer)) == 0


def test_attempts_protected_and_account_owned(student, settings):
    attempt = start(student)
    assert student.post(path(attempt, "/submit")).status_code == 200
    with TestClient(create_app(settings), headers=dict(student.headers)) as stranger:
        assert stranger.get(f"{BASE}/catalog").status_code == 401
        assert stranger.get(f"{BASE}/history").status_code == 401
        assert stranger.post(f"{BASE}/attempts", json=CONFIG).status_code == 401
        assert stranger.post(REGISTER, json=OTHER_STUDENT).status_code == 201
        assert stranger.post(LOGIN, json={"email": OTHER_STUDENT["email"], "password": STUDENT["password"]}).status_code == 200
        assert stranger.get(path(attempt)).status_code == 404
        assert stranger.get(path(attempt, "/result")).status_code == 404
        assert stranger.post(path(attempt, "/submit")).status_code == 404
        assert stranger.post(path(attempt, "/retake")).status_code == 404
        assert answer(stranger, attempt, 1, 0).status_code == 404
        assert stranger.get(f"{BASE}/history").json()["count"] == 0
        assert stranger.get(f"{BASE}/dashboard").json()["completed"] == 0
