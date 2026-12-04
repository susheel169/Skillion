from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt, ValidationError
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.assessment.models import Assessment, AssessmentAttempt, AttemptQuestion, Question, SubmittedAnswer, Topic
from app.assessment.schemas import Difficulty, LockedQuestion
from app.assessment.scoring import percent
from app.recruitment.models import RoundAttempt, RoundEvaluation, Simulation
from app.intelligence.policy import Policy

Outcome = Literal["correct", "incorrect", "unanswered"]
Context = Literal["practice", "timed"]
Source = Literal["standalone", "recruitment"]


@dataclass(frozen=True)
class Event:
    attempt_id: UUID
    question_id: UUID
    topic: str
    difficulty: Difficulty
    outcome: Outcome
    completed_at: datetime
    mode: Context
    source: Source


@dataclass(frozen=True)
class RoundOutcome:
    attempt_id: UUID
    simulation_id: UUID
    position: int
    completed_at: datetime
    qualified: bool
    score: float
    cutoff: int
    duration_seconds: float | None = None


@dataclass(frozen=True)
class Evidence:
    events: tuple[Event, ...]
    objective_rounds: tuple[RoundOutcome, ...]
    excluded_attempts: int


class StoredGrade(BaseModel):
    total: StrictInt
    correct: StrictInt
    incorrect: StrictInt
    unanswered: StrictInt
    score: float = Field(ge=0, le=100)


def valid_grade(data: dict | None) -> StoredGrade | None:
    try:
        grade = StoredGrade.model_validate(data)
    except ValidationError:
        return None
    if (
        grade.total <= 0 or min(grade.correct, grade.incorrect, grade.unanswered) < 0
        or grade.total != grade.correct + grade.incorrect + grade.unanswered
        or grade.score != percent(grade.correct, grade.total)
    ):
        return None
    return grade


def matches_stored_grade(attempt: AssessmentAttempt, grade: StoredGrade) -> bool:
    if len(attempt.questions) != grade.total or len({row.question_id for row in attempt.questions}) != grade.total:
        return False
    totals: Counter[str] = Counter()
    for item in attempt.questions:
        choice = item.answer.selected_index if item.answer else None
        try:
            key = LockedQuestion.model_validate(item.snapshot).correct_index
        except ValidationError:
            return False
        totals[outcome_for(choice, key)] += 1
    return all(totals[key] == getattr(grade, key) for key in ("correct", "incorrect", "unanswered"))


def outcome_for(choice: int | None, key: int) -> Outcome:
    return "unanswered" if choice is None else "correct" if choice == key else "incorrect"


def event_order(event: Event) -> tuple[datetime, int]:
    return event.completed_at, event.attempt_id.int


def normalize(
    events: Iterable[Event], as_of: datetime, policy: Policy,
) -> tuple[Event, ...]:
    lower = as_of - timedelta(days=policy.window_days)
    distinct: dict[tuple[UUID, UUID], Event] = {}
    inconsistent: set[tuple[UUID, UUID]] = set()
    for event in events:
        if not lower <= event.completed_at <= as_of:
            continue
        key = event.attempt_id, event.question_id
        if key in distinct and distinct[key] != event:
            inconsistent.add(key)
        distinct[key] = event
    return tuple(sorted(
        (event for key, event in distinct.items() if key not in inconsistent),
        key=lambda event: (event_order(event), event.question_id.int),
    ))


def latest_distinct(events: Iterable[Event]) -> dict[UUID, Event]:
    latest: dict[UUID, Event] = {}
    for event in events:
        saved = latest.get(event.question_id)
        if saved is None or event_order(event) > event_order(saved):
            latest[event.question_id] = event
    return latest


def extract(db: Session, student_id: UUID, as_of: datetime, policy: Policy) -> Evidence:
    return extract_many(db, [student_id], as_of, policy)[student_id]


def extract_many(db: Session, student_ids: list[UUID], as_of: datetime, policy: Policy) -> dict[UUID, Evidence]:
    if not student_ids:
        return {}
    lower = as_of - timedelta(days=policy.window_days)
    attempt_scope = (
        select(AssessmentAttempt.id)
        .where(
            AssessmentAttempt.user_id.in_(student_ids),
            AssessmentAttempt.completed_at >= lower,
            AssessmentAttempt.completed_at <= as_of,
        ).subquery()
    )
    runs = db.execute(
        select(
            AssessmentAttempt.id, AssessmentAttempt.user_id, AssessmentAttempt.started_at, AssessmentAttempt.deadline,
            AssessmentAttempt.completed_at, AssessmentAttempt.purpose, AssessmentAttempt.result,
            Assessment.mode, Assessment.question_count, Assessment.category,
            RoundAttempt.finished_at.label("round_finished"), RoundAttempt.position,
            Simulation.id.label("simulation_id"), Simulation.user_id.label("simulation_owner"),
            RoundEvaluation.qualified, RoundEvaluation.evidence.label("evaluation"),
        )
        .join(attempt_scope, attempt_scope.c.id == AssessmentAttempt.id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .outerjoin(RoundAttempt, RoundAttempt.assessment_id == AssessmentAttempt.id)
        .outerjoin(Simulation, Simulation.id == RoundAttempt.simulation_id)
        .outerjoin(RoundEvaluation, RoundEvaluation.round_id == RoundAttempt.id)
    ).all()
    slots = db.execute(
        select(
            AttemptQuestion.attempt_id, AttemptQuestion.position, AttemptQuestion.question_id,
            Topic.slug, Topic.category, AttemptQuestion.snapshot["topic"].label("saved_topic"),
            AttemptQuestion.snapshot["difficulty"].label("difficulty"),
            AttemptQuestion.snapshot["correct_index"].label("correct_index"),
            SubmittedAnswer.selected_index,
        )
        .join(attempt_scope, attempt_scope.c.id == AttemptQuestion.attempt_id)
        .join(Topic, Topic.id == AttemptQuestion.topic_id)
        .outerjoin(SubmittedAnswer, and_(
            SubmittedAnswer.attempt_id == AttemptQuestion.attempt_id,
            SubmittedAnswer.position == AttemptQuestion.position,
        ))
    ).all()
    by_attempt = defaultdict(list)
    for slot in slots:
        by_attempt[slot.attempt_id].append(slot)
    accepted: dict[UUID, list[Event]] = defaultdict(list)
    objective: dict[UUID, list[RoundOutcome]] = defaultdict(list)
    excluded: Counter[UUID] = Counter()
    for run in runs:
        grade = valid_grade(run.result)
        grouped = by_attempt[run.id]
        if not grade or not valid_context(run, run.user_id, grade, grouped):
            excluded[run.user_id] += 1
            continue
        result = []
        for slot in grouped:
            if (
                slot.slug != slot.saved_topic or slot.category != run.category
                or not isinstance(slot.difficulty, str) or slot.difficulty not in tuple(Difficulty)
                or type(slot.correct_index) is not int or not 0 <= slot.correct_index <= 3
                or (slot.selected_index is not None and not 0 <= slot.selected_index <= 3)
            ):
                break
            result.append(Event(
                run.id, slot.question_id, slot.slug, Difficulty(slot.difficulty),
                outcome_for(slot.selected_index, slot.correct_index),
                run.completed_at, run.mode, run.purpose,
            ))
        totals = Counter(item.outcome for item in result)
        if len(result) != grade.total or any(
            totals[key] != getattr(grade, key) for key in ("correct", "incorrect", "unanswered")
        ):
            excluded[run.user_id] += 1
            continue
        accepted[run.user_id].extend(result)
        if run.purpose == "recruitment":
            objective[run.user_id].append(RoundOutcome(
                run.id, run.simulation_id, run.position, run.completed_at,
                run.qualified, grade.score, run.evaluation["cutoff"],
                (run.completed_at - run.started_at).total_seconds(),
            ))
    return {student_id: Evidence(
        normalize(accepted[student_id], as_of, policy),
        tuple(sorted(objective[student_id], key=lambda row: (row.completed_at, row.attempt_id.int), reverse=True)),
        excluded[student_id],
    ) for student_id in student_ids}


def valid_context(run, student_id: UUID, grade: StoredGrade, slots: list) -> bool:
    if (
        not run.started_at <= run.completed_at
        or grade.total != run.question_count
        or {slot.position for slot in slots} != set(range(1, grade.total + 1))
        or len({slot.question_id for slot in slots}) != grade.total
        or run.mode not in ("practice", "timed")
        or (run.mode == "practice" and run.deadline is not None)
        or (run.mode == "timed" and (run.deadline is None or run.completed_at > run.deadline))
    ):
        return False
    if run.purpose == "standalone":
        return run.position is None
    if (
        run.purpose != "recruitment" or run.simulation_owner != student_id or run.mode != "timed"
        or run.position not in (1, 2) or run.category != {1: "aptitude", 2: "technical"}[run.position]
        or run.round_finished != run.completed_at or type(run.qualified) is not bool
        or not isinstance(run.evaluation, dict)
    ):
        return False
    cutoff = run.evaluation.get("cutoff")
    return (
        type(cutoff) is int and 1 <= cutoff <= 100 and run.evaluation.get("score") == grade.score
        and run.qualified == (grade.correct * 100 >= cutoff * grade.total)
    )


def topic_names(db: Session) -> dict[str, str]:
    return dict(db.execute(select(Topic.slug, Topic.name)).all())


def bank_availability(db: Session, student_id: UUID) -> dict:
    seen = (
        select(AttemptQuestion.question_id.label("question_id"))
        .join(AssessmentAttempt, AssessmentAttempt.id == AttemptQuestion.attempt_id)
        .where(AssessmentAttempt.user_id == student_id).distinct().subquery()
    )
    return {
        (topic, Difficulty(level)): (total, unseen)
        for topic, level, total, unseen in db.execute(
            select(Topic.slug, Question.difficulty, func.count(), func.count().filter(seen.c.question_id.is_(None)))
            .select_from(Question).join(Topic, Topic.id == Question.topic_id)
            .outerjoin(seen, seen.c.question_id == Question.id)
            .group_by(Topic.slug, Question.difficulty)
        )
    }
