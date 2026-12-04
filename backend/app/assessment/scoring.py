from collections import Counter
from datetime import datetime

from app.assessment.models import AssessmentAttempt, AttemptQuestion
from app.assessment.schemas import AssessmentResult, Breakdown, LockedQuestion, PublicQuestion, ReviewedQuestion


def percent(numerator: int, denominator: int) -> float:
    return round(numerator * 100 / denominator, 2) if denominator else 0.0


def question_view(item: AttemptQuestion, *, reviewed: bool = False) -> PublicQuestion | ReviewedQuestion:
    data = LockedQuestion.model_validate(item.snapshot)
    public = PublicQuestion(
        position=item.position,
        prompt=data.prompt,
        options=data.options,
        topic_name=data.topic_name,
        difficulty=data.difficulty,
        seen_before=data.seen_before,
        selected_index=item.answer.selected_index if item.answer else None,
        marked_for_review=item.answer.marked_for_review if item.answer else False,
    )
    if reviewed:
        return ReviewedQuestion(**public.model_dump(), correct_index=data.correct_index, explanation=data.explanation)
    return public


def breakdown(groups: dict[tuple[str, str], Counter[str]]) -> list[Breakdown]:
    return [
        Breakdown(
            key=key, label=label, total=total, correct=counts["correct"],
            incorrect=counts["incorrect"], unanswered=counts["unanswered"],
            score=percent(counts["correct"], total),
        )
        for (key, label), counts in groups.items()
        if (total := counts.total())
    ]


def finish_attempt(attempt: AssessmentAttempt, now: datetime) -> None:
    if attempt.completed_at is not None:
        return

    timed_out = attempt.deadline is not None and now >= attempt.deadline
    completed_at = min(now, attempt.deadline) if attempt.deadline is not None else now
    totals: Counter[str] = Counter()
    topics: dict[tuple[str, str], Counter[str]] = {}
    difficulties: dict[tuple[str, str], Counter[str]] = {}

    for item in attempt.questions:
        question = LockedQuestion.model_validate(item.snapshot)
        selected = item.answer.selected_index if item.answer else None
        outcome = "unanswered" if selected is None else "correct" if selected == question.correct_index else "incorrect"
        totals[outcome] += 1
        topics.setdefault((question.topic, question.topic_name), Counter())[outcome] += 1
        difficulties.setdefault((question.difficulty, question.difficulty.title()), Counter())[outcome] += 1

    topic_stats = sorted(breakdown(topics), key=lambda row: (row.score, row.label))
    difficulty_stats = sorted(breakdown(difficulties), key=lambda row: ("easy", "medium", "hard").index(row.key))
    observed = [row for row in topic_stats if row.correct + row.incorrect >= 3]
    total = totals.total()
    report = AssessmentResult(
        total=total, correct=totals["correct"], incorrect=totals["incorrect"], unanswered=totals["unanswered"],
        score=percent(totals["correct"], total),
        accuracy=percent(totals["correct"], totals["correct"] + totals["incorrect"]),
        duration_seconds=max(0, int((completed_at - attempt.started_at).total_seconds())),
        timed_out=timed_out, topics=topic_stats, difficulties=difficulty_stats,
        strengths=[row.label for row in observed if row.score >= 80],
        weaknesses=[row.label for row in observed if row.score <= 50],
        practice_topics=[row.label for row in topic_stats if row.score < 100][:3],
    )
    attempt.result = report.model_dump(mode="json")
    attempt.completed_at = completed_at
