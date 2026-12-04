from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.assessment.attempts import SECONDS_PER_QUESTION, create_assessment_attempt, info
from app.assessment.models import AssessmentAttempt, AttemptQuestion, Question, Topic
from app.assessment.schemas import CreateAttempt
from app.intelligence.schemas import PracticeSpec


def start(db: Session, user_id: UUID, spec: PracticeSpec, request_id: UUID) -> AssessmentAttempt:
    attempt_id = uuid5(NAMESPACE_URL, f"skillion/adaptive/{user_id}/{request_id}")
    existing = db.get(AssessmentAttempt, attempt_id)
    if existing is not None:
        config = info(existing).configuration
        if (config.topic, config.difficulty, config.question_count, config.mode) != (
            spec.topic, spec.difficulty, spec.count, spec.mode
        ):
            raise HTTPException(409, "This request already started a different practice set.")
        return existing
    topic = db.scalar(select(Topic).where(Topic.slug == spec.topic))
    if topic is None:
        raise HTTPException(404, "Practice topic was not found.")
    seen = (
        select(AttemptQuestion.question_id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AttemptQuestion.attempt_id)
        .where(AssessmentAttempt.user_id == user_id, AttemptQuestion.question_id == Question.id)
        .exists()
    )
    query = select(Question, seen.label("seen_before")).where(Question.topic_id == topic.id)
    if spec.difficulty != "mixed":
        query = query.where(Question.difficulty == spec.difficulty)
    selected = db.execute(query.options(selectinload(Question.topic)).order_by(seen, func.random()).limit(spec.count)).all()
    if len(selected) != spec.count:
        raise HTTPException(409, "This question set is unavailable. Refresh the recommendation for an available alternative.")
    return create_assessment_attempt(
        db, user_id, CreateAttempt(
            category=topic.category, topic=topic.slug, difficulty=spec.difficulty, question_count=spec.count, mode=spec.mode,
        ),
        [item for item, _ in selected],
        uuid5(NAMESPACE_URL, f"skillion/adaptive/config/{spec.topic}/{spec.difficulty}/{spec.count}/{spec.mode}"),
        f"{topic.name} · adaptive {spec.mode}", topic=topic,
        duration_seconds=SECONDS_PER_QUESTION * spec.count if spec.mode == "timed" else None,
        attempt_id=attempt_id, seen_ids={item.id for item, repeated in selected if repeated},
    )
