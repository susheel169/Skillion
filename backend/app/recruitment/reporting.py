from collections import Counter, defaultdict
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.assessment import attempts
from app.assessment.models import AssessmentAttempt
from app.assessment.reports import history_entry
from app.assessment.schemas import AssessmentResult
from app.assessment.scoring import percent
from app.recruitment.models import FinalReport, RoundAttempt, RoundEvaluation, Simulation
from app.recruitment.schemas import (
    Dashboard, Failure, History, InterviewReport, ObjectiveReport, Report,
    RevisionQuestion, RoundView, SimulationView, Status, Summary, Template, TopicEvidence,
)


def template_of(simulation: Simulation) -> Template:
    return Template.model_validate(simulation.template_snapshot)


def summary(simulation: Simulation) -> Summary:
    return Summary(
        id=simulation.id, title=simulation.template_snapshot["title"], role=simulation.template_snapshot["role"],
        status=simulation.status, started_at=simulation.started_at, finished_at=simulation.finished_at,
        attempted=len(simulation.rounds),
        qualified=sum(round_.evaluation is not None and round_.evaluation.qualified is True for round_ in simulation.rounds),
    )


def simulation_view(simulation: Simulation) -> SimulationView:
    return SimulationView(
        **summary(simulation).model_dump(), template=template_of(simulation),
        rounds=[
            RoundView(
                position=row.position, assessment_id=row.assessment_id, started_at=row.started_at,
                deadline=row.deadline, finished_at=row.finished_at,
                qualified=row.evaluation.qualified if row.evaluation else None,
                score=row.evaluation.evidence.get("score") if row.evaluation else None,
                cancelled=row.finished_at is not None and row.evaluation is None,
            )
            for row in simulation.rounds
        ],
    )


def evidence_for(key: str, label: str, counts: Counter[str]) -> TopicEvidence:
    correct, incorrect, unanswered = (counts[name] for name in ("correct", "incorrect", "unanswered"))
    answered = correct + incorrect
    total = answered + unanswered
    accuracy = percent(correct, answered) if answered else None
    evidence = "insufficient"
    if answered >= 3:
        if correct * 100 >= answered * 80:
            evidence = "strong"
        elif correct * 100 <= answered * 50:
            evidence = "revision"
        else:
            evidence = "mixed"
    return TopicEvidence(
        key=key, label=label, correct=correct, incorrect=incorrect, unanswered=unanswered,
        total=total, accuracy=accuracy, score=percent(correct, total), evidence=evidence,
    )


def make_report(db: Session, simulation: Simulation) -> Report:
    template = template_of(simulation)
    reports: list[ObjectiveReport] = []
    failure = None
    interview = InterviewReport(expected=template.rounds[2].count)
    totals: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for row in simulation.rounds:
        if row.evaluation is None:
            continue
        if row.assessment_id is None:
            interview = InterviewReport.model_validate(row.evaluation.evidence)
            continue
        assessment = db.get(AssessmentAttempt, row.assessment_id)
        report = AssessmentResult.model_validate(assessment.result)
        config = template.rounds[row.position - 1]
        cutoff = config.cutoff
        qualified = row.evaluation.qualified is True
        reports.append(ObjectiveReport(
            position=row.position, title=config.title, cutoff=cutoff, qualified=qualified, assessment=history_entry(assessment),
        ))
        for topic in report.topics:
            totals[topic.key, topic.label].update(
                correct=topic.correct, incorrect=topic.incorrect, unanswered=topic.unanswered,
            )
        if not qualified:
            reviewed = attempts.result_view(assessment).review
            failure = Failure(
                position=row.position, score=report.score, cutoff=cutoff, shortfall=round(cutoff - report.score, 2),
                time_seconds=report.duration_seconds, available_seconds=config.minutes * 60, timed_out=report.timed_out,
                correct=report.correct, incorrect=report.incorrect, unanswered=report.unanswered,
                difficulties=report.difficulties,
                topics=[
                    evidence_for(topic.key, topic.label, Counter(
                        correct=topic.correct, incorrect=topic.incorrect, unanswered=topic.unanswered,
                    )) for topic in report.topics
                ],
                revisions=[
                    RevisionQuestion(
                        position=question.position, topic=question.topic_name, prompt=question.prompt,
                        outcome="unanswered" if question.selected_index is None else "incorrect",
                    ) for question in reviewed if question.selected_index != question.correct_index
                ],
            )

    topics = [evidence_for(key, label, count) for (key, label), count in totals.items()]
    practice = failure.topics if failure else topics
    priorities = sorted(
        (row for row in practice if row.incorrect or row.unanswered),
        key=lambda row: (row.evidence != "revision", -row.incorrect, -row.unanswered, row.label),
    )[:3]
    end = simulation.finished_at or attempts.database_now(db)
    return Report(
        summary=summary(simulation), template=template, objective_rounds=reports, failure=failure,
        interview=interview, topics=sorted(topics, key=lambda row: row.label), priority_topics=priorities,
        elapsed_seconds=max(0, int((end - simulation.started_at).total_seconds())),
    )


def store_report(db: Session, simulation: Simulation) -> None:
    simulation.report = FinalReport(payload=make_report(db, simulation).model_dump(mode="json"))


def history(db: Session, user_id: UUID, page: int, status: Status | None, search: str) -> History:
    query = select(Simulation).where(Simulation.user_id == user_id)
    if status:
        query = query.where(Simulation.status == status)
    if term := search.strip():
        query = query.where(or_(
            Simulation.template_snapshot["title"].astext.icontains(term, autoescape=True),
            Simulation.template_snapshot["role"].astext.icontains(term, autoescape=True),
        ))
    page_size = 10
    count = db.scalar(select(func.count()).select_from(query.subquery()))
    entries = db.scalars(
        query.order_by(Simulation.started_at.desc(), Simulation.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return History(entries=list(map(summary, entries)), count=count, page=page, page_size=page_size)


def dashboard(db: Session, user_id: UUID) -> Dashboard:
    started = Simulation.user_id == user_id
    has_round = select(RoundAttempt.id).where(RoundAttempt.simulation_id == Simulation.id).exists()
    attempted, completed = db.execute(select(
        func.count().filter(has_round), func.count().filter(Simulation.status == "completed"),
    ).select_from(Simulation).where(started)).one()
    qualified = db.scalar(
        select(func.count()).select_from(RoundEvaluation)
        .join(RoundAttempt, RoundAttempt.id == RoundEvaluation.round_id)
        .join(Simulation, Simulation.id == RoundAttempt.simulation_id)
        .where(started, RoundEvaluation.qualified.is_(True))
    )
    recent = db.scalars(
        select(Simulation).where(started).order_by(Simulation.started_at.desc(), Simulation.id.desc()).limit(5)
    ).all()
    return Dashboard(attempted=attempted, completed=completed, objective_qualified=qualified, recent=list(map(summary, recent)))
