from datetime import timedelta
from uuid import UUID

from sqlalchemy import Date, Numeric, and_, cast, distinct, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.assessment.attempts import SECONDS_PER_QUESTION, active_view, database_now, info
from app.assessment.models import Assessment, AssessmentAttempt, AttemptQuestion, Question, SubmittedAnswer, Topic
from app.assessment.schemas import (
    Catalog, Category, DashboardMetrics, Difficulty, DifficultyFilter,
    History, HistoryEntry, ResultSummary, ScorePoint, TopicAvailability,
)

LOAD_CONFIGURATION = selectinload(AssessmentAttempt.assessment).selectinload(Assessment.topic)
RECENT_ORDER = (AssessmentAttempt.completed_at.desc(), AssessmentAttempt.id.desc())


def catalog(db: Session, user_id: UUID) -> Catalog:
    topics = db.scalars(select(Topic).order_by(Topic.category, Topic.name)).all()
    grouped = db.execute(
        select(Question.topic_id, Question.difficulty, func.count()).group_by(Question.topic_id, Question.difficulty)
    )
    counts = {(topic, Difficulty(difficulty)): total for topic, difficulty, total in grouped}
    active = db.scalars(
        select(AssessmentAttempt)
        .where(
            AssessmentAttempt.purpose == "standalone", AssessmentAttempt.user_id == user_id, AssessmentAttempt.completed_at.is_(None),
            or_(AssessmentAttempt.deadline.is_(None), AssessmentAttempt.deadline > func.clock_timestamp()),
        )
        .order_by(AssessmentAttempt.started_at.desc())
        .limit(10)
        .options(LOAD_CONFIGURATION)
    ).all()
    return Catalog(
        topics=[
            TopicAvailability(
                slug=topic.slug, name=topic.name, category=topic.category,
                counts={difficulty: counts.get((topic.id, difficulty), 0) for difficulty in Difficulty},
            )
            for topic in topics
        ],
        active=[active_view(attempt) for attempt in active], seconds_per_question=SECONDS_PER_QUESTION,
    )


def history_entry(attempt: AssessmentAttempt) -> HistoryEntry:
    return HistoryEntry(**info(attempt).model_dump(), result=ResultSummary.model_validate(attempt.result))


def history(
    db: Session, user_id: UUID, page: int, page_size: int,
    category: Category | None, topic: str | None, difficulty: DifficultyFilter | None, search: str,
) -> History:
    base = (
        select(AssessmentAttempt)
        .join(AssessmentAttempt.assessment)
        .outerjoin(Assessment.topic)
        .where(AssessmentAttempt.purpose == "standalone", AssessmentAttempt.user_id == user_id, AssessmentAttempt.completed_at.is_not(None))
    )
    if category is not None:
        base = base.where(Assessment.category == category)
    if topic is not None:
        # Include mixed-topic attempts when that topic was present.
        base = base.where(
            select(AttemptQuestion.attempt_id)
            .join(Topic, Topic.id == AttemptQuestion.topic_id)
            .where(AttemptQuestion.attempt_id == AssessmentAttempt.id, Topic.slug == topic)
            .correlate(AssessmentAttempt).exists()
        )
    if difficulty is not None:
        base = base.where(Assessment.difficulty == difficulty)
    if search.strip():
        term = search.strip()
        base = base.where(or_(Assessment.title.icontains(term, autoescape=True), Topic.name.icontains(term, autoescape=True)))

    count = db.scalar(select(func.count()).select_from(base.subquery()))
    entries = db.scalars(
        base.order_by(*RECENT_ORDER).offset((page - 1) * page_size).limit(page_size).options(LOAD_CONFIGURATION)
    ).all()
    return History(entries=[history_entry(attempt) for attempt in entries], count=count, page=page, page_size=page_size)


def dashboard(db: Session, user_id: UUID) -> DashboardMetrics:
    completed = (AssessmentAttempt.purpose == "standalone", AssessmentAttempt.user_id == user_id, AssessmentAttempt.completed_at.is_not(None))
    score_column = cast(AssessmentAttempt.result["score"].astext, Numeric)
    accuracy_column = cast(AssessmentAttempt.result["accuracy"].astext, Numeric)
    count, score, accuracy = db.execute(
        select(func.count(AssessmentAttempt.id), func.avg(score_column), func.avg(accuracy_column)).where(*completed)
    ).one()
    category_counts = dict(db.execute(
        select(Assessment.category, func.count()).select_from(AssessmentAttempt)
        .join(AssessmentAttempt.assessment).where(*completed).group_by(Assessment.category)
    ).all())
    evaluated = db.scalar(
        select(func.count(distinct(AttemptQuestion.topic_id))).select_from(AssessmentAttempt)
        .join(AssessmentAttempt.questions)
        .join(AttemptQuestion.answer)
        .where(*completed, SubmittedAnswer.selected_index.is_not(None))
    )

    recent = db.scalars(
        select(AssessmentAttempt).where(*completed).order_by(*RECENT_ORDER).limit(5).options(LOAD_CONFIGURATION)
    ).all()
    day = cast(func.timezone("UTC", AssessmentAttempt.completed_at), Date)
    since = database_now(db) - timedelta(weeks=12)
    scores = db.execute(
        select(day, func.avg(score_column))
        .where(and_(*completed), AssessmentAttempt.completed_at >= since)
        .group_by(day).order_by(day)
    )
    return DashboardMetrics(
        completed=count, evaluated_topics=evaluated,
        average_score=round(float(score), 2) if score is not None else None,
        average_accuracy=round(float(accuracy), 2) if accuracy is not None else None,
        categories={category: category_counts.get(category, 0) for category in Category},
        recent=[history_entry(attempt) for attempt in recent],
        daily_scores=[ScorePoint(day=entry_day.isoformat(), score=round(float(value), 2)) for entry_day, value in scores],
    )
