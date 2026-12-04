from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from json import dumps
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.intelligence.evidence import Evidence, bank_availability, extract, latest_distinct, topic_names
from app.intelligence.models import CareerRole, ReadinessSnapshot, RefreshQueue, TargetRole
from app.intelligence.policy import DEFAULT_ROLE, POLICY, POLICY_KEY, RoleConfig
from app.intelligence.recommendations import Availability, role_recommendations
from app.intelligence.schemas import (
    CompetencyView, HistoryPoint, ObjectiveMetrics, Readiness, ReadinessHistory, RoleCard,
    Tally, TopicDetail, TopicHistoryPoint, TopicView,
)
from app.intelligence.scoring import Counts, Decision, Estimate, counts, estimates, evaluate
from app.models import StudentProfile
from app.recruitment.models import RoundAttempt, RoundEvaluation, Simulation


@dataclass(frozen=True)
class Role:
    id: UUID
    config: RoleConfig

    @property
    def card(self) -> RoleCard:
        return RoleCard(**self.config.model_dump(include={"slug", "title", "version", "rationale", "unmeasured"}))


@dataclass(frozen=True)
class Context:
    now: datetime
    evidence: Evidence
    names: dict[str, str]
    samples: dict[str, Estimate]
    bank: Availability

    def assess(self, role: Role) -> Decision:
        return evaluate(role.config, self.samples, POLICY)

    def recommend(self, role: Role, decision: Decision):
        return role_recommendations(role.config, decision, self.samples, self.names, self.bank, self.evidence, self.now, POLICY)


def load_context(db: Session, user_id: UUID, now: datetime | None = None, *, include_bank: bool = False) -> Context:
    now = now or database_now(db)
    names = topic_names(db)
    evidence = extract(db, user_id, now, POLICY)
    return Context(now, evidence, names, estimates(evidence.events, names, now, POLICY),
                   bank_availability(db, user_id) if include_bank else {})


def roles(db: Session) -> dict[str, Role]:
    rows = db.scalars(select(CareerRole).order_by(CareerRole.slug, CareerRole.version)).all()
    return {row.slug: Role(row.id, RoleConfig.model_validate(row.config)) for row in rows}


def role_by_slug(available: dict[str, Role], slug: str) -> Role:
    if slug not in available:
        raise HTTPException(404, "Career role was not found.")
    return available[slug]


def primary_role(db: Session, user_id: UUID, available: dict[str, Role]) -> Role:
    if DEFAULT_ROLE not in available:
        raise HTTPException(503, "Seed the career roles before opening readiness.")
    preference = db.get(TargetRole, user_id)
    if preference is not None:
        row = db.get(CareerRole, preference.role_id)
        if row and row.slug in available:
            return available[row.slug]
    profile = db.get(StudentProfile, user_id)
    aliases = {
        label.casefold(): item for item in available.values()
        for label in [item.config.title, *item.config.aliases]
    }
    for label in (profile.target_job_roles if profile else []):
        if chosen := aliases.get(label.strip().casefold()):
            return chosen
    return available[DEFAULT_ROLE]


def lock_student(db: Session, user_id: UUID) -> RefreshQueue:
    db.execute(insert(RefreshQueue).values(user_id=user_id).on_conflict_do_nothing())
    return db.scalars(select(RefreshQueue).where(RefreshQueue.user_id == user_id).with_for_update()).one()


def due_users(now: datetime):
    return or_(
        RefreshQueue.policy_key.is_distinct_from(POLICY_KEY),
        and_(RefreshQueue.due_at.is_not(None), RefreshQueue.due_at <= now),
    )


def update_schedule(queue: RefreshQueue, context: Context, role: Role) -> None:
    role_topics = {row.topic for row in role.config.competencies}
    epsilon = timedelta(microseconds=1)
    active_expirations = [
        event.completed_at + timedelta(days=POLICY.window_days) + epsilon
        for event in context.evidence.events if event.topic in role_topics
    ]
    freshness_changes = [
        sample.latest_at + timedelta(days=POLICY.recent_days) + epsilon
        for topic, sample in context.samples.items() if topic in role_topics and sample.recency == "recent"
    ]
    queue.due_at = min(active_expirations + freshness_changes, default=None)
    queue.policy_key = POLICY_KEY


def tally(data: Counts) -> Tally:
    return Tally(correct=data.correct, incorrect=data.incorrect, unanswered=data.unanswered, total=data.total)


def topic_view(sample: Estimate, names: dict[str, str]) -> TopicView:
    diversity = sum(item.total > 0 for item in sample.difficulties.values())
    notes = []
    if sample.counts.total:
        if diversity < len(POLICY.difficulty_weights):
            notes.append(f"This estimate covers {diversity} of {len(POLICY.difficulty_weights)} difficulty levels.")
        if sample.recency == "older":
            notes.append(f"The newest scored response is more than {POLICY.recent_days} days old.")
    return TopicView(
        topic=sample.topic, label=names.get(sample.topic, sample.topic), counts=tally(sample.counts),
        proficiency=sample.proficiency, weighted_accuracy=sample.weighted_accuracy, latest_at=sample.latest_at,
        sufficiency=sample.quality, recency=sample.recency,
        difficulties={level: tally(items) for level, items in sample.difficulties.items()},
        difficulty_accuracy=sample.by_level, difficulty_diversity=diversity, quality_notes=notes,
        practice=sample.modes["practice"], timed=sample.modes["timed"], standalone=sample.sources["standalone"],
        recruitment=sample.sources["recruitment"], repeated_exposures=sample.repeats,
        improved=sample.improved, declined=sample.declined,
    )


def readiness_view(role: Role, decision: Decision, context: Context) -> Readiness:
    return Readiness(
        role=role.card, index=decision.index, band=decision.band, coverage=decision.coverage,
        eligible_weight=decision.eligible_weight, eligible_questions=decision.eligible_questions,
        missing_critical=list(decision.missing_critical), gates=list(decision.gates), calculated_at=context.now,
        algorithm_version=POLICY.version, minimum_coverage=POLICY.minimum_coverage,
        minimum_role_questions=POLICY.minimum_role_questions,
        window_days=POLICY.window_days, half_life_days=POLICY.half_life_days, difficulty_weights=POLICY.difficulty_weights,
        competencies=[
            CompetencyView(
                topic=topic_view(row.estimate, context.names), weight=row.requirement.weight, target=row.requirement.target,
                core=row.requirement.core, critical=row.requirement.critical, minimum_questions=row.minimum_questions,
                remaining=row.remaining, eligible=row.eligible, gap=row.gap, priority=row.priority,
                attainment=row.attainment, weighted_attainment=row.contribution,
                contribution=(100 * row.contribution / decision.eligible_weight if row.contribution is not None else None),
                status=row.status,
            ) for row in decision.gaps
        ],
    )


def record_snapshot(
    db: Session, user_id: UUID, role: Role, decision: Decision, context: Context,
) -> Readiness:
    role_topics = {row.topic for row in role.config.competencies}
    fragment = [
        [str(event.attempt_id), str(event.question_id), event.topic, event.difficulty,
         event.outcome, event.completed_at.isoformat(), event.mode, event.source]
        for event in context.evidence.events if event.topic in role_topics
    ]
    recency = sorted((slug, context.samples[slug].recency) for slug in role_topics)
    signature = sha256(dumps([fragment, recency], separators=(",", ":")).encode()).hexdigest()
    existing = db.scalar(select(ReadinessSnapshot).where(
        ReadinessSnapshot.user_id == user_id, ReadinessSnapshot.role_id == role.id,
        ReadinessSnapshot.policy_key == POLICY_KEY, ReadinessSnapshot.evidence_key == signature,
    ))
    if existing is not None:
        return Readiness.model_validate(existing.result)
    result = readiness_view(role, decision, context)
    db.add(ReadinessSnapshot(
        user_id=user_id, role_id=role.id, policy_key=POLICY_KEY, evidence_key=signature,
        algorithm_version=POLICY.version, calculated_at=context.now, result=result.model_dump(mode="json"),
    ))
    return result


def history(db: Session, user_id: UUID, role: Role, weeks: int, now: datetime) -> ReadinessHistory:
    rows = db.scalars(select(ReadinessSnapshot).where(
        ReadinessSnapshot.user_id == user_id, ReadinessSnapshot.role_id == role.id,
        ReadinessSnapshot.policy_key == POLICY_KEY,
        ReadinessSnapshot.calculated_at >= now - timedelta(weeks=weeks),
        ReadinessSnapshot.calculated_at <= now,
    ).order_by(ReadinessSnapshot.calculated_at, ReadinessSnapshot.id)).all()
    return ReadinessHistory(
        role=role.card, algorithm_version=POLICY.version, policy_key=POLICY_KEY,
        points=[HistoryPoint(
            calculated_at=row.calculated_at, index=row.result["index"], coverage=row.result["coverage"],
        ) for row in rows],
    )


def topic_detail(context: Context, topic: str) -> TopicDetail:
    if topic not in context.samples:
        raise HTTPException(404, "Assessment topic was not found.")
    groups = defaultdict(list)
    for event in context.evidence.events:
        if event.topic == topic:
            groups[event.attempt_id].append(event)
    return TopicDetail(
        estimate=topic_view(context.samples[topic], context.names),
        history=[
            TopicHistoryPoint(
                attempt_id=attempt_id, completed_at=events[0].completed_at, source=events[0].source,
                mode=events[0].mode, counts=tally(counts(events)),
            ) for attempt_id, events in reversed(list(groups.items()))
        ][:30],
    )


def objective_metrics(db: Session, user_id: UUID, context: Context) -> ObjectiveMetrics:
    rounds = context.evidence.objective_rounds
    qualified = sum(row.qualified for row in rounds)
    most_recent = rounds[0] if rounds else None
    timed = counts(item for item in latest_distinct(context.evidence.events).values() if item.mode == "timed")
    interview, reviewed = db.execute(
        select(func.count(), func.count().filter(RoundEvaluation.evidence["reviewed"].as_boolean().is_(True)))
        .select_from(RoundEvaluation).join(RoundAttempt, RoundAttempt.id == RoundEvaluation.round_id)
        .join(Simulation, Simulation.id == RoundAttempt.simulation_id)
        .where(Simulation.user_id == user_id, RoundAttempt.position == 3,
               RoundAttempt.finished_at >= context.now - timedelta(days=POLICY.window_days),
               RoundAttempt.finished_at <= context.now, RoundEvaluation.evidence["submitted"].as_boolean().is_(True))
    ).one()
    return ObjectiveMetrics(
        rounds=len(rounds), qualified=qualified, rate=qualified * 100 / len(rounds) if rounds else None,
        timed_distinct=timed.total, timed_correct=timed.correct,
        timed_score=timed.correct * 100 / timed.total if timed.total else None,
        latest_score=most_recent.score if most_recent else None, latest_cutoff=most_recent.cutoff if most_recent else None,
        latest_qualified=most_recent.qualified if most_recent else None,
        latest_simulation=most_recent.simulation_id if most_recent else None,
        interview_submitted=interview, interview_self_reviewed=reviewed,
    )
