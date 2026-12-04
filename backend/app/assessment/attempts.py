from collections.abc import Sequence
from datetime import datetime, timedelta
from random import SystemRandom
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.assessment.models import Assessment, AssessmentAttempt, AttemptQuestion, Question, SubmittedAnswer, Topic
from app.assessment.schemas import (
    ActiveAttempt, AnswerUpdate, AssessmentResult, AttemptInfo, AttemptView,
    CreateAttempt, LockedQuestion, ResultView, ReviewedQuestion,
)
from app.assessment.scoring import finish_attempt, question_view

SECONDS_PER_QUESTION = 75


def database_now(db: Session) -> datetime:
    return db.execute(select(func.clock_timestamp())).scalar_one()


def active_view(attempt: AssessmentAttempt) -> ActiveAttempt:
    return ActiveAttempt(
        id=attempt.id, title=attempt.assessment.title, started_at=attempt.started_at,
        deadline=attempt.deadline, mode=attempt.assessment.mode,
    )


def info(attempt: AssessmentAttempt) -> AttemptInfo:
    assessment = attempt.assessment
    topic = assessment.topic
    return AttemptInfo(
        **active_view(attempt).model_dump(),
        configuration=CreateAttempt(
            category=assessment.category, topic=topic.slug if topic else None,
            difficulty=assessment.difficulty, question_count=assessment.question_count, mode=assessment.mode,
        ),
        topic_name=topic.name if topic else None, completed_at=attempt.completed_at,
    )


def attempt_view(attempt: AssessmentAttempt, now: datetime) -> AttemptView:
    return AttemptView(
        **info(attempt).model_dump(),
        questions=[question_view(item) for item in attempt.questions] if attempt.completed_at is None else [],
        server_now=now,
    )


def result_view(attempt: AssessmentAttempt) -> ResultView:
    if attempt.result is None:
        raise HTTPException(status_code=409, detail="Submit this assessment before viewing its results.")
    return ResultView(
        **info(attempt).model_dump(),
        result=AssessmentResult.model_validate(attempt.result),
        review=[
            ReviewedQuestion.model_validate(question_view(item, reviewed=True))
            for item in attempt.questions
        ],
    )


def snapshot_of(question: Question) -> LockedQuestion:
    if [option.position for option in question.options] != [0, 1, 2, 3]:
        raise RuntimeError("A question is missing an answer option. Check the question bank.")
    options = list(enumerate(question.options))
    SystemRandom().shuffle(options)
    return LockedQuestion(
        prompt=question.prompt, options=[option.text for _, option in options],
        correct_index=next(index for index, (original, _) in enumerate(options) if original == question.correct_index),
        explanation=question.explanation, topic=question.topic.slug, topic_name=question.topic.name,
        difficulty=question.difficulty,
    )


def start_attempt(db: Session, user_id: UUID, config: CreateAttempt) -> AttemptView:
    topic = None
    if config.topic is not None:
        topic = db.scalar(select(Topic).where(Topic.slug == config.topic, Topic.category == config.category))
        if topic is None:
            raise HTTPException(status_code=422, detail="Choose a topic in the selected category.")

    candidates = select(Question).join(Question.topic).where(Topic.category == config.category)
    if topic is not None:
        candidates = candidates.where(Question.topic_id == topic.id)
    if config.difficulty != "mixed":
        candidates = candidates.where(Question.difficulty == config.difficulty)
    questions = db.scalars(
        candidates.options(selectinload(Question.topic)).order_by(func.random()).limit(config.question_count)
    ).all()
    if len(questions) != config.question_count:
        raise HTTPException(status_code=422, detail=f"Only {len(questions)} questions match this selection.")

    key = "/".join([
        "skillion/assessment", config.category, config.topic or "any",
        config.difficulty, str(config.question_count), config.mode,
    ])
    assessment_id = uuid5(NAMESPACE_URL, key)
    label = topic.name if topic else f"{config.category.title()} mixed topics"
    attempt = create_assessment_attempt(
        db, user_id, config, questions, assessment_id, f"{label} · {config.difficulty.title()}",
        topic=topic, duration_seconds=SECONDS_PER_QUESTION * config.question_count if config.mode == "timed" else None,
    )
    db.commit()
    return attempt_view(attempt, database_now(db))


def create_assessment_attempt(
    db: Session, user_id: UUID, config: CreateAttempt, questions: Sequence[Question],
    assessment_id: UUID, title: str, *, duration_seconds: int | None, topic: Topic | None = None,
    purpose: str = "standalone", attempt_id: UUID | None = None, seen_ids: set[UUID] | None = None,
) -> AssessmentAttempt:
    db.execute(
        insert(Assessment).values(
            id=assessment_id, title=title,
            category=config.category, topic_id=topic.id if topic else None,
            difficulty=config.difficulty, question_count=config.question_count, mode=config.mode,
        ).on_conflict_do_nothing(index_elements=[Assessment.id])
    )
    items = [
        AttemptQuestion(
            position=index, question_id=question.id, topic_id=question.topic_id,
            snapshot=snapshot_of(question).model_copy(update={
                "seen_before": seen_ids is not None and question.id in seen_ids,
            }).model_dump(mode="json"),
        )
        for index, question in enumerate(questions, start=1)
    ]
    now = database_now(db)
    deadline = now + timedelta(seconds=duration_seconds) if duration_seconds is not None else None
    attempt = AssessmentAttempt(
        id=attempt_id, assessment_id=assessment_id, user_id=user_id, started_at=now, deadline=deadline, questions=items, purpose=purpose,
    )
    db.add(attempt)
    db.flush()
    return attempt


def lock_attempt(db: Session, user_id: UUID, attempt_id: UUID) -> AssessmentAttempt:
    attempt = db.scalar(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.user_id == user_id, AssessmentAttempt.purpose == "standalone")
        .with_for_update()
    )
    if attempt is None:
        raise HTTPException(status_code=404, detail="Assessment attempt was not found.")
    return attempt


def expire_if_due(db: Session, attempt: AssessmentAttempt, now: datetime) -> None:
    if attempt.completed_at is None and attempt.deadline is not None and now >= attempt.deadline:
        finish_attempt(attempt, now)
        db.commit()


def save_answer(db: Session, attempt: AssessmentAttempt, position: int, update: AnswerUpdate) -> None:
    expire_if_due(db, attempt, database_now(db))
    if attempt.completed_at is not None:
        raise HTTPException(status_code=409, detail="This attempt is closed. View its results instead.")
    write_answer(db, attempt, position, update)
    db.commit()


def write_answer(db: Session, attempt: AssessmentAttempt, position: int, update: AnswerUpdate) -> None:
    question = db.get(AttemptQuestion, (attempt.id, position))
    if question is None:
        raise HTTPException(status_code=404, detail="This question is not part of this attempt.")
    answer = question.answer
    if answer is None:
        question.answer = SubmittedAnswer(**update.model_dump())
    else:
        answer.selected_index = update.selected_index
        answer.marked_for_review = update.marked_for_review


def complete_attempt(db: Session, attempt: AssessmentAttempt) -> ResultView:
    if attempt.completed_at is None:
        finish_attempt(attempt, database_now(db))
        db.commit()
    return result_view(attempt)


def close_due_attempts(db: Session) -> int:
    now = database_now(db)
    attempts = db.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.purpose == "standalone", AssessmentAttempt.completed_at.is_(None), AssessmentAttempt.deadline <= now)
        .order_by(AssessmentAttempt.deadline)
        .limit(50)
        .with_for_update(skip_locked=True)
    ).all()
    for attempt in attempts:
        finish_attempt(attempt, now)
    return len(attempts)
