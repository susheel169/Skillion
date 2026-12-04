from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import TypeAdapter

from app.assessment.schemas import Difficulty
from app.intelligence.evidence import Evidence
from app.intelligence.policy import BANK, LEVELS, Policy, RoleConfig
from app.intelligence.schemas import PracticeSpec, Recommendation, Resource, ReviewLink, TaskKind
from app.intelligence.scoring import Decision, Estimate, Gap

RESOURCES = TypeAdapter(dict[str, Resource]).validate_json((BANK / "resources.json").read_text(encoding="utf-8"))
Availability = dict[tuple[str, Difficulty], tuple[int, int]]


@dataclass(frozen=True)
class Progression:
    level: Difficulty
    kind: TaskKind
    reason: str


def progression(estimate: Estimate, policy: Policy) -> Progression:
    sufficient = [level for level in LEVELS if estimate.difficulties[level].total >= policy.adaptive_minimum]
    if not sufficient:
        return Progression(Difficulty.EASY, "diagnostic",
            f"Start with a diagnostic. Advancing requires {policy.adaptive_minimum} distinct responses at one level."
        )
    current = sufficient[-1]
    score = estimate.by_level[current]
    count = estimate.difficulties[current].total
    if score is None:
        return Progression(current, "diagnostic", "Collect a diagnostic sample at this level.")
    index = LEVELS.index(current)
    if score < policy.adaptive_lower:
        reason = "Revise the foundations. " + ("Practise one level lower where possible." if index else "Use Easy questions after revision.")
        chosen = LEVELS[max(0, index - 1)]
        kind = "concept_revision"
    elif score >= policy.adaptive_higher and index < len(LEVELS) - 1:
        chosen = LEVELS[index + 1]
        reason = "Move up one level."
        kind = "targeted_practice"
    else:
        chosen = current
        reason = "Continue at this level."
        kind = "targeted_practice"
    return Progression(
        chosen, kind, f"{current.title()} weighted accuracy is {score:.1%} across {count} distinct questions. {reason}"
    )


def practice_option(
    topic: str, requested: Difficulty, availability: Availability, mode: str = "practice",
) -> tuple[PracticeSpec | None, int | None, int | None]:
    for level in dict.fromkeys((requested, *sorted(LEVELS, key=lambda level: abs(LEVELS.index(level) - LEVELS.index(requested))))):
        total, unseen = availability.get((topic, level), (0, 0))
        if total >= 10:
            return PracticeSpec(topic=topic, difficulty=level, mode=mode), total, unseen
    counts = [availability.get((topic, level), (0, 0)) for level in LEVELS]
    total, unseen = (sum(pair[i] for pair in counts) for i in range(2))
    if total >= 10:
        return PracticeSpec(topic=topic, difficulty="mixed", mode=mode), total, unseen
    return None, None, None


def adaptive(estimate: Estimate, names: dict[str, str], availability: Availability, policy: Policy) -> Recommendation:
    choice = progression(estimate, policy)
    spec, total, unseen = practice_option(estimate.topic, choice.level, availability)
    return build(estimate.topic, names[estimate.topic], choice.kind, 1, spec, total, unseen, choice.reason, choice.level)


def build(topic, label, kind, priority, spec, total, unseen, reason, requested) -> Recommendation:
    resource = RESOURCES.get(topic)
    if not spec:
        reason += " The current bank has fewer than 10 questions for this topic. Use the concept exercise first."
        kind = "concept_revision"
    elif requested != spec.difficulty:
        reason += f" A {requested.title()} set is too small; {spec.difficulty.title()} practice is available."
    if spec and unseen == 0:
        reason += " This will be revision practice because every eligible question has already been seen."
    elif spec and unseen < spec.count:
        reason += f" {unseen} eligible questions are unseen; the rest of the set will be marked as repeated."
    criteria = "Submit the linked 10-question set." if kind != "concept_revision" else (
        resource.exercise if resource else "Write a short summary and one worked example."
    )
    return Recommendation(
        topic=topic, label=label, kind=kind, priority=priority, reason=reason,
        objective=f"Collect evidence in {label}." if kind == "diagnostic" else (
            f"Explain a foundational {label} concept with an example." if kind == "concept_revision" else f"Practise {label} at the recommended level."
        ),
        criteria=criteria, minutes=15 if kind != "concept_revision" else 10, practice=spec,
        available=total, unseen=unseen, resource=resource,
    )


def role_recommendations(
    role: RoleConfig, decision: Decision, samples: dict[str, Estimate], names: dict[str, str],
    bank: Availability, evidence: Evidence, now: datetime, policy: Policy,
) -> list[Recommendation]:
    ordered = []
    used: set[str] = set()

    def add(topic, kind, priority, reason):
        if topic in used or topic not in samples:
            return
        item = samples[topic]
        choice = progression(item, policy)
        level = Difficulty.EASY if kind == "diagnostic" else choice.level
        spec, available, unseen = practice_option(topic, level, bank, mode="timed" if kind == "timed_practice" else "practice")
        if item.counts.unanswered and kind != "diagnostic":
            reason += f" {item.counts.unanswered} of {item.counts.total} latest distinct responses were unanswered."
        if kind not in ("diagnostic", "concept_revision"):
            reason += f" {choice.reason}"
        ordered.append(build(topic, names[topic], kind, priority, spec, available, unseen, reason, level))
        used.add(topic)

    ranked = sorted(decision.gaps, key=lambda row: (-row.requirement.weight, row.requirement.topic))
    for row in ranked:
        if row.requirement.critical and row.remaining:
            add(row.requirement.topic, "diagnostic", 1, evidence_reason(row, role.title))

    gaps = sorted((row for row in ranked if row.eligible and row.status == "significant_improvement"),
                  key=lambda row: (-row.priority, row.requirement.topic))
    for row in gaps:
        add(row.requirement.topic, "targeted_practice", 2, gap_reason(row, role.title))

    for row in gaps:
        for prerequisite in RESOURCES[row.requirement.topic].prerequisites:
            underlying = samples.get(prerequisite)
            if underlying and (underlying.proficiency is None or underlying.proficiency < Decimal(70)):
                add(prerequisite, "concept_revision", 3,
                    f"{names[prerequisite]} supports {names[row.requirement.topic]}, which is below the {role.title} benchmark.")

    failures = [round_ for round_ in evidence.objective_rounds if
                not round_.qualified and round_.completed_at >= now - timedelta(days=policy.recent_days)]
    relevant = {row.requirement.topic for row in ranked}
    for round_ in failures[:3]:
        missed = Counter(item.topic for item in evidence.events if item.attempt_id == round_.attempt_id
                         and item.outcome != "correct" and item.topic in relevant)
        for topic, count in sorted(missed.items(), key=lambda pair: (-pair[1], pair[0])):
            add(topic, "timed_practice", 4, (
                f"A recent simulated round had {count} incorrect or unanswered {names[topic]} questions. "
                f"The round score was {round_.score:g}% against a {round_.cutoff}% cutoff."
            ))

    for row in ranked:
        if row.remaining:
            add(row.requirement.topic, "diagnostic", 5, evidence_reason(row, role.title))
        elif row.status == "improvement":
            add(row.requirement.topic, "targeted_practice", 5, gap_reason(row, role.title))
        elif row.status == "benchmark_met":
            add(row.requirement.topic, "timed_practice", 6, (
                f"Your {row.estimate.proficiency:.1f}% estimate meets the {role.title} benchmark "
                f"of {row.requirement.target:g}%. Use timed practice to maintain it."
            ))
    return ordered


def evidence_reason(row: Gap, role: str) -> str:
    return (
        f"{role} needs {row.minimum_questions} distinct scored questions in this topic. "
        f"You have {row.estimate.counts.total}; collect at least {row.remaining} more."
    )


def gap_reason(row: Gap, role: str) -> str:
    return (
        f"Your estimate is {row.estimate.proficiency:.1f}% and the {role} benchmark is "
        f"{row.requirement.target:g}%. This competency carries {row.requirement.weight:.0%} of the role weight."
    )


def review_link(evidence: Evidence) -> tuple[str, ReviewLink] | None:
    misses = [item for item in evidence.events if item.outcome != "correct"]
    if not misses:
        return None
    latest = misses[-1]
    round_ = next((row for row in evidence.objective_rounds if row.attempt_id == latest.attempt_id), None)
    return latest.topic, ReviewLink(
        attempt_id=latest.attempt_id, simulation_id=round_.simulation_id if round_ else None,
        round_position=round_.position if round_ else None,
    )
