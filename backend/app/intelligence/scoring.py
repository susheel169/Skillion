from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from typing import Iterable

from app.assessment.schemas import Difficulty
from app.intelligence.evidence import Event, latest_distinct
from app.intelligence.policy import LEVELS, Competency, Policy, RoleConfig

D100 = Decimal(100)


@dataclass(frozen=True)
class Counts:
    correct: int = 0
    incorrect: int = 0
    unanswered: int = 0

    @property
    def total(self) -> int:
        return self.correct + self.incorrect + self.unanswered


def counts(events: Iterable[Event]) -> Counts:
    totals = Counter(item.outcome for item in events)
    return Counts(totals["correct"], totals["incorrect"], totals["unanswered"])


@dataclass(frozen=True)
class Estimate:
    topic: str
    counts: Counts
    weighted_accuracy: Decimal | None
    latest_at: datetime | None
    quality: str
    recency: str
    difficulties: dict[Difficulty, Counts]
    by_level: dict[Difficulty, Decimal | None]
    modes: dict[str, int]
    sources: dict[str, int]
    repeats: int
    improved: int
    declined: int

    @property
    def proficiency(self) -> Decimal | None:
        return D100 * self.weighted_accuracy if self.weighted_accuracy is not None else None


def fractional_days(delta: timedelta) -> Decimal:
    return Decimal(delta.days) + Decimal(delta.seconds * 1_000_000 + delta.microseconds) / Decimal(86_400_000_000)


def weighted_accuracy(events: list[Event], policy: Policy) -> Decimal | None:
    if not events:
        return None
    # The decay from the newest response to the query time cancels between numerator and denominator.
    anchor = max(item.completed_at for item in events)
    with localcontext() as context:
        context.prec = 40
        weights = [
            policy.difficulty_weights[item.difficulty] * Decimal(2) ** (
                -fractional_days(anchor - item.completed_at) / policy.half_life_days
            ) for item in events
        ]
        denominator = sum(weights)
        return sum(weight for item, weight in zip(events, weights) if item.outcome == "correct") / denominator


def estimates(
    events: tuple[Event, ...], topics: Iterable[str], as_of: datetime, policy: Policy,
) -> dict[str, Estimate]:
    occurrences: dict[str, list[Event]] = defaultdict(list)
    latest: dict[str, list[Event]] = defaultdict(list)
    for item in events:
        occurrences[item.topic].append(item)
    for item in latest_distinct(events).values():
        latest[item.topic].append(item)

    result = {}
    for topic in topics:
        recent = latest[topic]
        seen = occurrences[topic]
        total = len(recent)
        levels = {level: [item for item in recent if item.difficulty == level] for level in LEVELS}
        newest = max((item.completed_at for item in recent), default=None)
        quality = (
            "none" if not total else "limited" if total < policy.moderate_questions else
            "moderate" if total < policy.stronger_questions else "stronger"
        )
        earliest = {}
        for item in seen:
            earliest.setdefault(item.question_id, item.outcome)
        result[topic] = Estimate(
            topic, counts(recent), weighted_accuracy(recent, policy), newest, quality,
            "none" if newest is None else "recent" if newest + timedelta(days=policy.recent_days) >= as_of else "older",
            {level: counts(items) for level, items in levels.items()},
            {level: weighted_accuracy(items, policy) for level, items in levels.items()},
            {mode: sum(item.mode == mode for item in recent) for mode in ("practice", "timed")},
            {source: sum(item.source == source for item in recent) for source in ("standalone", "recruitment")},
            len(seen) - total,
            sum(earliest[item.question_id] != "correct" and item.outcome == "correct" for item in recent),
            sum(earliest[item.question_id] == "correct" and item.outcome != "correct" for item in recent),
        )
    return result


@dataclass(frozen=True)
class Gap:
    requirement: Competency
    estimate: Estimate
    minimum_questions: int
    eligible: bool
    remaining: int
    gap: Decimal | None
    priority: Decimal | None
    attainment: Decimal | None
    contribution: Decimal | None
    status: str


@dataclass(frozen=True)
class Decision:
    index: Decimal | None
    coverage: Decimal
    eligible_questions: int
    eligible_weight: Decimal
    gaps: tuple[Gap, ...]
    missing_critical: tuple[str, ...]
    band: str | None
    gates: tuple[str, ...]


def band_for(value: Decimal, policy: Policy) -> str:
    return next(band.label for band in reversed(policy.bands) if value >= band.minimum)


def evaluate(role: RoleConfig, samples: dict[str, Estimate], policy: Policy) -> Decision:
    gaps = []
    with localcontext() as context:
        context.prec = 40
        for requirement in role.competencies:
            estimate = samples[requirement.topic]
            target = requirement.target
            proficiency = estimate.proficiency
            minimum = max(policy.minimum_topic_questions, requirement.minimum_questions)
            remaining = max(0, minimum - estimate.counts.total)
            eligible = remaining == 0 and requirement.weight > 0 and proficiency is not None
            gap = max(target - proficiency, Decimal(0)) if proficiency is not None else None
            attainment = min(proficiency / target, Decimal(1)) if eligible else None
            priority = requirement.weight * gap / target if eligible else None
            status = (
                "not_assessed" if proficiency is None else "insufficient" if remaining else
                "benchmark_met" if gap == 0 else
                "significant_improvement" if gap / target >= policy.significant_gap_ratio else "improvement"
            )
            gaps.append(Gap(
                requirement, estimate, minimum, eligible, remaining, gap, priority, attainment,
                requirement.weight * attainment if attainment is not None else None, status,
            ))
        eligible_weight = sum((row.requirement.weight for row in gaps if row.eligible), Decimal(0))
        coverage = D100 * eligible_weight / sum(row.weight for row in role.competencies)
        sample_size = sum(row.estimate.counts.total for row in gaps if row.eligible)
        missing = tuple(row.requirement.topic for row in gaps if row.requirement.critical and not row.eligible)
        gates = tuple(
            reason for absent, reason in (
                (coverage < policy.minimum_coverage, "coverage"),
                (bool(missing), "critical_topics"),
                (sample_size < policy.minimum_role_questions, "distinct_questions"),
            ) if absent
        )
        index = D100 * sum(row.contribution for row in gaps if row.contribution is not None) / eligible_weight if not gates else None
        return Decision(index, coverage, sample_size, eligible_weight, tuple(gaps), missing,
                        band_for(index, policy) if index is not None else None, gates)
