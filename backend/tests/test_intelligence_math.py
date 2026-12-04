from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.assessment.schemas import Difficulty
from app.intelligence.evidence import Evidence, Event, RoundOutcome, normalize
from app.intelligence.planner import OBJECTIVE_TASKS, outline, schedule
from app.intelligence.policy import POLICY, RoleConfig
from app.intelligence.recommendations import adaptive, progression, role_recommendations
from app.intelligence.schemas import CreatePlan
from app.intelligence.scoring import band_for, estimates, evaluate

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
D = Decimal
TOPICS = ["sql", "python", "java"]


def event(
    question, *, attempt=1, topic="sql", difficulty=Difficulty.EASY,
    outcome="correct", age=0, mode="practice", source="standalone",
):
    return Event(UUID(int=attempt), UUID(int=question), topic, difficulty, outcome,
                 NOW - timedelta(days=age), mode, source)


def sample(topic, count, correct, *, offset=0, **kwargs):
    return tuple(event(offset + n + 1, topic=topic, outcome="correct" if n < correct else "incorrect", **kwargs)
                 for n in range(count))


def model(a="0.6", b="0.4", c=None, *, critical_b=True, target="80"):
    competencies = [
        {"topic": "sql", "target": target, "weight": a, "core": True, "critical": True},
        {"topic": "python", "target": "90", "weight": b, "core": critical_b, "critical": critical_b},
    ]
    if c is not None:
        competencies.append({"topic": "java", "target": "65", "weight": c, "core": False})
    return RoleConfig.model_validate({
        "slug": "test-role", "title": "Test fixture role", "version": 1, "rationale": "Synthetic unit test.",
        "simulation_template": "backend", "unmeasured": ["Code review"], "competencies": competencies,
    })


def estimate(events):
    return estimates(normalize(events, NOW, POLICY), TOPICS, NOW, POLICY)


def test_example_a_weighted_attainment_exactly_85():
    samples = estimate(sample("sql", 20, 12) + sample("python", 20, 18, offset=30))
    result = evaluate(model(), samples, POLICY)
    assert result.index == D(85)
    assert [row.attainment for row in result.gaps] == [D("0.75"), D(1)]
    assert result.coverage == 100
    assert result.gaps[0].gap == 20
    assert result.gaps[0].priority == D("0.15")


def test_example_b_60_percent_coverage_blocks_index():
    result = evaluate(model(critical_b=False), estimate(sample("sql", 30, 30)), POLICY)
    assert result.index is None
    assert result.coverage == D(60)
    assert result.gates == ("coverage",)


def test_example_c_difficulty_weight_yields_40_percent_with_limited_evidence():
    sql = estimate([event(1), event(2, difficulty=Difficulty.HARD, outcome="incorrect")])["sql"]
    assert sql.proficiency == 40
    assert sql.weighted_accuracy == D("0.4")
    assert sql.quality == "limited"
    assert sql.difficulties[Difficulty.HARD].incorrect == 1


@pytest.mark.parametrize("outcome,expected", [("correct", 100), ("incorrect", 0), ("unanswered", 0)])
def test_example_d_twenty_identical_questions_are_one_distinct(outcome, expected):
    evidence = [event(21, attempt=i + 1, age=20 - i, outcome=outcome) for i in range(20)]
    items = estimate(evidence)
    sql = items["sql"]
    assert (sql.counts.total, sql.repeats, sql.quality, sql.proficiency) == (1, 19, "limited", expected)
    assert evaluate(model(), items, POLICY).index is None


def test_missing_is_unavailable_compared_to_real_zero_results():
    items = estimate([])
    assert items["sql"].weighted_accuracy is None
    assert evaluate(model(), items, POLICY).gaps[0].status == "not_assessed"
    zero = estimate(sample("sql", 20, 0) + sample("python", 20, 0, offset=40))
    assert evaluate(model(), zero, POLICY).index == 0
    assert zero["sql"].counts.incorrect == 20


@pytest.mark.parametrize("total,label", [(1, "limited"), (9, "limited"), (10, "moderate"), (19, "moderate"), (20, "stronger")])
def test_evidence_band_boundaries_and_topic_minimum(total, label):
    items = estimate(sample("sql", total, total))
    assert items["sql"].quality == label
    row = evaluate(model(), items, POLICY).gaps[0]
    assert row.eligible is (total >= 10)


def test_exactly_70_percent_coverage_and_30_questions_critical_gate():
    evidence = sample("sql", 20, 20) + sample("python", 10, 10, offset=40)
    role = model("0.35", "0.35", "0.30")
    result = evaluate(role, estimate(evidence), POLICY)
    assert (result.index, result.coverage, result.eligible_questions) == (100, 70, 30)
    smaller = evaluate(role, estimate(evidence[1:]), POLICY)
    assert smaller.index is None and smaller.gates == ("distinct_questions",)
    # Sufficient coverage and sample size do not replace an explicitly critical topic.
    missing = evaluate(model("0.70", "0.30"), estimate(sample("sql", 31, 31)), POLICY)
    assert missing.gates == ("critical_topics",)
    assert missing.missing_critical == ("python",)
    below = evaluate(model("0.699999999", "0.300000001", critical_b=False), estimate(sample("sql", 31, 31)), POLICY)
    assert below.coverage == D("69.999999900") and below.index is None


def test_distinct_deduplication_latest_changes_across_sources_and_keeps_history():
    earlier = event(1, age=15, outcome="incorrect")
    latest = event(1, attempt=2, mode="timed", source="recruitment")
    other = event(2, outcome="unanswered")
    sql = estimate([other, earlier, latest, latest, earlier])["sql"]
    assert sql.counts.correct == sql.counts.unanswered == 1
    assert (sql.counts.incorrect, sql.repeats, sql.improved, sql.declined) == (0, 1, 1, 0)
    assert sql.modes == {"practice": 1, "timed": 1}
    assert sql.sources == {"standalone": 1, "recruitment": 1}
    declined = estimate([event(1, age=15), event(1, attempt=3, outcome="incorrect")])["sql"]
    assert declined.declined == 1
    conflict = normalize([latest, event(1, attempt=2, outcome="incorrect")], NOW, POLICY)
    assert conflict == ()


def test_window_boundaries_recency_half_life_and_stable_recalculation():
    evidence = [event(1, age=60), event(2, outcome="incorrect"), event(3, age=91), event(4, age=-1)]
    accepted = normalize(evidence, NOW, POLICY)
    assert len(accepted) == 2
    first = estimates(accepted, TOPICS, NOW, POLICY)
    second = estimates(normalize(reversed(evidence), NOW + timedelta(hours=1), POLICY), TOPICS, NOW + timedelta(hours=1), POLICY)
    # A future test fixture remains outside both evaluations.
    assert first == second
    assert abs(first["sql"].weighted_accuracy - D(1) / D(3)) < D("1e-27")
    assert len(normalize([event(5, age=90)], NOW, POLICY)) == 1
    assert normalize([event(5, age=90)], NOW + timedelta(microseconds=1), POLICY) == ()
    assert estimate([event(7, age=30)])["sql"].recency == "recent"
    assert estimate([event(7, age=31)])["sql"].recency == "older"


@pytest.mark.parametrize("a,b,target", [
    ("0.5", "0.4", "80"), ("-0.1", "1.1", "80"), ("NaN", "0.4", "80"), ("0.6", "0.4", "0"),
])
def test_invalid_role_weights_and_targets(a, b, target):
    with pytest.raises(ValidationError):
        model(a, b, target=target)


@pytest.mark.parametrize("value,minimum", [
    ("0", 0), ("49.999999999", 0), ("50", 50), ("69.99", 50), ("70", 70), ("84.99", 70), ("85", 85), ("100", 85),
])
def test_score_bands_use_unrounded_values(value, minimum):
    assert band_for(D(value), POLICY) == next(row.label for row in POLICY.bands if row.minimum == minimum)


@pytest.mark.parametrize("total,correct,current,expected,kind", [
    (4, 4, "medium", "easy", "diagnostic"),
    (5, 1, "medium", "easy", "concept_revision"),
    (10, 5, "medium", "medium", "targeted_practice"),
    (5, 4, "medium", "hard", "targeted_practice"),
    (5, 5, "hard", "hard", "targeted_practice"),
])
def test_adaptive_progression_and_available_fallback(total, correct, current, expected, kind):
    measured = estimate(sample("sql", total, correct, difficulty=Difficulty(current)))["sql"]
    choice = progression(measured, POLICY)
    assert (choice.level, choice.kind) == (expected, kind)
    fallback = adaptive(measured, {"sql": "SQL"}, {("sql", Difficulty.EASY): (10, 0)}, POLICY)
    assert fallback.practice.difficulty == "easy"
    assert "revision practice" in fallback.reason
    assert adaptive(measured, {"sql": "SQL"}, {}, POLICY).practice is None
    mixed = adaptive(measured, {"sql": "SQL"}, {("sql", Difficulty.EASY): (8, 3), ("sql", Difficulty.HARD): (8, 4)}, POLICY)
    assert mixed.practice.difficulty == "mixed" and mixed.unseen == 7


def test_order_priorities_prerequisites_and_budget():
    role = model("0.50", "0.30", "0.20")
    failed = event(201, attempt=8, topic="java", outcome="unanswered", source="recruitment", mode="timed")
    evidence = Evidence(normalize((*sample("sql", 20, 4), failed), NOW, POLICY),
                        (RoundOutcome(UUID(int=8), UUID(int=7), 2, NOW, False, 40, 60),), 0)
    names = {"sql": "SQL", "python": "Python", "java": "Java", "dbms": "Database Systems"}
    bank = {(topic, level): (10, 7) for topic in names for level in Difficulty}
    samples = estimates(evidence.events, names, NOW, POLICY)
    result = evaluate(role, samples, POLICY)
    recs = role_recommendations(role, result, samples, names, bank, evidence, NOW, POLICY)
    assert [(row.topic, row.priority) for row in recs] == [("python", 1), ("sql", 2), ("dbms", 3), ("java", 4)]
    assert "40%" in recs[-1].reason and "60%" in recs[-1].reason
    work = outline(recs, role, evidence, names)
    assert {row.kind for row in work} >= {"diagnostic", "recruitment_prep", "interview_practice", "review_errors", "timed_practice"}
    assert next(row for row in work if row.kind == "review_errors").topic == "java"
    assert all(row.minutes >= 13 and row.practice.mode == "timed" for row in work if row.kind == "timed_practice")
    config = CreatePlan(request_id=UUID(int=1), role="test-role", duration_days=14, minutes_per_day=5, study_days=[1, 3])
    tasks = schedule(config, date(2026, 11, 30), work)
    assert len(tasks) == 4
    assert all(task.day.isoweekday() in (1, 3) and task.minutes <= 5 and task.work.kind not in OBJECTIVE_TASKS for task in tasks)


def test_zero_weight_supported_competency_cannot_change_readiness_or_crash_recommendations():
    role = model("0.70", "0.30", "0", critical_b=False)
    events = sample("sql", 30, 30) + sample("java", 10, 0, offset=40)
    names = {"sql": "SQL", "python": "Python", "java": "Java"}
    samples = estimate(events)
    decision = evaluate(role, samples, POLICY)
    assert (decision.index, decision.coverage, decision.eligible_questions) == (100, 70, 30)
    assert decision.gaps[-1].priority is None
    assert role_recommendations(role, decision, samples, names, {}, Evidence(events, (), 0), NOW, POLICY)
