from dataclasses import dataclass
from datetime import date, timedelta

from app.intelligence.evidence import Evidence
from app.intelligence.policy import RoleConfig
from app.intelligence.recommendations import review_link
from app.intelligence.schemas import CreatePlan, Recommendation

OBJECTIVE_TASKS = {"diagnostic", "targeted_practice", "timed_practice"}


@dataclass(frozen=True)
class Scheduled:
    day: date
    minutes: int
    work: Recommendation


def outline(
    suggestions: list[Recommendation], role: RoleConfig, evidence: Evidence, names: dict[str, str],
) -> list[Recommendation]:
    work = suggestions[:]
    primary = max(role.competencies, key=lambda item: item.weight)
    review = review_link(evidence)
    if review:
        topic, link = review
        work.insert(min(2, len(work)), Recommendation(
            topic=topic, label=names[topic], kind="review_errors", priority=2,
            minutes=10, objective="Use feedback to identify a rule or process to revise.",
            reason="A finalized attempt contains incorrect or unanswered questions.",
            criteria="Review the explanations for two questions and record one correction.", review=link,
        ))
    revision = next((row for row in work if row.resource), None)
    if revision and not any(row.kind == "concept_revision" for row in work):
        work.insert(min(2, len(work)), revision.model_copy(update={
            "kind": "concept_revision", "minutes": 10, "criteria": revision.resource.exercise,
            "objective": f"Explain a {revision.label} concept with a worked example.",
        }))
    candidate = next((row for row in work if row.practice), None)
    if candidate and candidate.practice:
        work.append(candidate.model_copy(update={
            "kind": "targeted_practice", "priority": 6, "minutes": 15,
            "practice": candidate.practice.model_copy(update={"mode": "practice"}),
            "reason": f"Apply a foundation reviewed in {candidate.label} to another set of questions.",
            "objective": f"Practise {candidate.label} after concept review.",
            "criteria": "Submit a 10-question practice set.",
        }))
        work.append(candidate.model_copy(update={
            "kind": "timed_practice", "priority": 6, "minutes": 15,
            "practice": candidate.practice.model_copy(update={"mode": "timed"}),
            "reason": f"Recheck {candidate.label} while budgeting time across questions.",
            "objective": "Practise pacing in a timed assessment.", "criteria": "Submit a timed 10-question set.",
        }))
    for kind, label, objective, reason, criteria in [
        ("recruitment_prep", "Recruitment preparation", "Plan an approach to the simulated objective rounds.",
         f"Preview the structure and cutoffs of the simulation aligned with {role.title}.",
         "Preview the rounds, then write one pacing goal and two revision priorities."),
        ("interview_practice", "Written interview practice", "Draft a grounded example using situation, action and result.",
         f"Give a concrete written example relevant to {role.title}. Use the matched simulation when its interview is unlocked.",
         "Write a short response and check whether it explains your action, evidence and result."),
    ]:
        position = min(4 if kind == "recruitment_prep" else 6, len(work))
        work.insert(position, Recommendation(
            topic=primary.topic, label=label, kind=kind, priority=6, minutes=10, objective=objective,
            reason=reason, criteria=criteria, simulation_template=role.simulation_template,
        ))
    return work


def schedule(config: CreatePlan, start: date, work: list[Recommendation]) -> list[Scheduled]:
    result = []
    planned_days = [
        start + timedelta(days=offset) for offset in range(config.duration_days)
        if (start + timedelta(days=offset)).isoweekday() in config.study_days
    ]
    for index, day in enumerate(planned_days):
        item = work[index % len(work)]
        # Avoid scheduling part of a verified assessment when its expected duration does not fit.
        if item.kind in OBJECTIVE_TASKS and item.minutes > config.minutes_per_day:
            item = item.model_copy(update={
                "kind": "concept_revision",
                "objective": f"Review one idea related to {item.label}.",
                "criteria": "Write one rule in your own words or solve one worked example.",
                "reason": "This study slot is shorter than a full assessment. " + item.reason,
            })
        length = min(item.minutes, config.minutes_per_day)
        result.append(Scheduled(day, length, item))
    return result
