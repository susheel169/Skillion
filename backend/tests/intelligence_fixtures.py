"""Deterministic synthetic performance for disposable verification databases."""

from datetime import timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assessment.attempts import create_assessment_attempt, database_now
from app.assessment.models import AssessmentAttempt, Question, SubmittedAnswer, Topic
from app.assessment.schemas import CreateAttempt
from app.assessment.scoring import finish_attempt
from app.intelligence.seed import read_roles


def grade_attempt(
    attempt: AssessmentAttempt, *, correct: int, wrong: int = 0,
) -> None:
    for index, item in enumerate(attempt.questions[:correct + wrong]):
        key = item.snapshot["correct_index"]
        item.answer = SubmittedAnswer(selected_index=key if index < correct else (key + 1) % 4, marked_for_review=False)


def complete_topic(
    db: Session, user: UUID, slug: str, *, correct: int, wrong: int = 0, age_days: int = 0, mode: str = "practice", difficulty: str = "easy",
) -> AssessmentAttempt:
    topic = db.scalar(select(Topic).where(Topic.slug == slug))
    config = CreateAttempt(category=topic.category, topic=slug, difficulty=difficulty, mode=mode, question_count=10)
    questions = db.scalars(select(Question).where(Question.topic_id == topic.id, Question.difficulty == difficulty)
                           .order_by(Question.id).limit(10)).all()
    identifier = uuid5(NAMESPACE_URL, f"skillion/test/assessment/{slug}/{mode}/{difficulty}")
    attempt = create_assessment_attempt(db, user, config, questions, identifier, f"Synthetic {topic.name}",
                                        duration_seconds=750 if mode == "timed" else None, topic=topic)
    grade_attempt(attempt, correct=correct, wrong=wrong)
    end = database_now(db) - timedelta(days=age_days)
    attempt.started_at = end - timedelta(minutes=5)
    if mode == "timed":
        attempt.deadline = attempt.started_at + timedelta(seconds=750)
    finish_attempt(attempt, end)
    return attempt


def demonstrate_role(db: Session, user: UUID, role: str) -> None:
    config = next(row for row in read_roles() if row.slug == role)
    for requirement in config.competencies:
        # This deterministic fixture earns 100 on all benchmarks, with 100% coverage.
        complete_topic(db, user, requirement.topic, correct=10)


def demonstrate_limited(db: Session, user: UUID) -> None:
    questions = []
    for slug in ("sql", "python"):
        rows = db.scalars(select(Question).join(Topic, Topic.id == Question.topic_id)
                          .where(Topic.slug == slug, Question.difficulty == "easy").order_by(Question.id).limit(5))
        questions.extend(rows)
    attempt = create_assessment_attempt(
        db, user, CreateAttempt(category="technical", difficulty="easy", mode="practice", question_count=10),
        questions, uuid5(NAMESPACE_URL, "skillion/test/mixed-topic"), "Synthetic technical diagnostic", duration_seconds=None,
    )
    grade_attempt(attempt, correct=3, wrong=4)
    finish_attempt(attempt, database_now(db))
