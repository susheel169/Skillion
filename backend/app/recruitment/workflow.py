from collections import Counter
from datetime import datetime, timedelta
from random import SystemRandom
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.assessment import attempts
from app.assessment.models import AssessmentAttempt, Question, Topic
from app.assessment.schemas import AnswerUpdate, CreateAttempt
from app.assessment.scoring import finish_attempt
from app.recruitment import reporting
from app.recruitment.models import (
    InterviewQuestion, InterviewResponse, RecruitmentTemplate, RoundAttempt, RoundEvaluation, Simulation,
)
from app.recruitment.schemas import (
    TERMINAL, DraftAnswer, InterviewPrompt, InterviewReport, InterviewView, RoundConfig, SelfReview, StartSimulation, Template,
)


def conflict(detail: str) -> HTTPException:
    return HTTPException(409, detail)


def template_view(template: RecruitmentTemplate) -> Template:
    configs = [RoundConfig.model_validate(row.config) for row in template.rounds]
    return Template(
        slug=template.slug, title=template.title, role=template.role, description=template.description,
        difficulty=template.difficulty, rounds=configs,
        technical_topics=list(dict.fromkeys(allocation.topic for allocation in configs[1].allocations)),
    )


def lock_simulation(db: Session, user_id: UUID, simulation_id: UUID) -> Simulation:
    simulation = db.scalar(
        select(Simulation).where(Simulation.id == simulation_id, Simulation.user_id == user_id).with_for_update()
    )
    if simulation is None:
        raise HTTPException(404, "Simulation was not found.")
    return simulation


def create_simulation(db: Session, user_id: UUID, data: StartSimulation) -> Simulation:
    template = db.scalar(select(RecruitmentTemplate).where(RecruitmentTemplate.slug == data.template))
    if template is None:
        raise HTTPException(404, "Recruitment template was not found.")
    snapshot = template_view(template)
    db.execute(
        insert(Simulation).values(
            id=data.request_id, user_id=user_id, template_id=template.id,
            template_snapshot=snapshot.model_dump(mode="json"), status="not_started",
        ).on_conflict_do_nothing(index_elements=[Simulation.id])
    )
    simulation = lock_simulation(db, user_id, data.request_id)
    if simulation.template_id != template.id:
        raise conflict("This start request already belongs to another template.")
    return simulation


def choose_mcqs(db: Session, config: RoundConfig) -> list[Question]:
    questions = []
    for cell in config.allocations:
        group = db.scalars(
            select(Question).join(Question.topic)
            .where(Topic.slug == cell.topic, Topic.category == config.kind, Question.difficulty == cell.difficulty)
            .options(selectinload(Question.topic)).order_by(func.random()).limit(cell.count)
        ).all()
        if len(group) != cell.count:
            raise conflict("The assessment bank does not have enough questions for this round. Ask the administrator to seed it.")
        questions.extend(group)
    SystemRandom().shuffle(questions)
    return questions


def choose_interview(db: Session, template: Template, config: RoundConfig) -> list[InterviewResponse]:
    rows = []
    for position, category in enumerate(config.interview_categories, start=1):
        question = db.scalar(
            select(InterviewQuestion)
            .where(InterviewQuestion.role == template.slug, InterviewQuestion.category == category)
            .order_by(func.random()).limit(1)
        )
        if question is None:
            raise conflict("This interview bank is incomplete. Ask the administrator to seed it.")
        rows.append(InterviewResponse(
            position=position, question_id=question.id,
            snapshot={
                "prompt": question.prompt, "category": question.category,
                "difficulty": question.difficulty, "guidance": question.guidance,
            },
            answer="",
        ))
    return rows


def open_round(db: Session, simulation: Simulation, position: int) -> RoundAttempt:
    existing = find_round(simulation, position)
    if existing is not None:
        return existing
    if simulation.status not in {"not_started", "qualified"} or position != len(simulation.rounds) + 1:
        raise conflict("This round is locked. Complete the previous qualifying round first.")
    template = reporting.template_of(simulation)
    config = template.rounds[position - 1]
    if config.kind == "interview":
        responses = choose_interview(db, template, config)
        now = attempts.database_now(db)
        row = RoundAttempt(
            position=position, responses=responses, started_at=now, deadline=now + timedelta(minutes=config.minutes),
        )
    else:
        questions = choose_mcqs(db, config)
        assessment = attempts.create_assessment_attempt(
            db, simulation.user_id,
            CreateAttempt(category=config.kind, difficulty="mixed", question_count=config.count, mode="timed"),
            questions, uuid4(), config.title, duration_seconds=config.minutes * 60, purpose="recruitment",
        )
        row = RoundAttempt(
            position=position, assessment_id=assessment.id, started_at=assessment.started_at, deadline=assessment.deadline,
        )
    simulation.rounds.append(row)
    simulation.status = "in_progress"
    db.flush()
    return row


def find_round(simulation: Simulation, position: int) -> RoundAttempt | None:
    return next((row for row in simulation.rounds if row.position == position), None)


def require_round(simulation: Simulation, position: int) -> RoundAttempt:
    if (row := find_round(simulation, position)) is None:
        raise conflict("This round has not been opened.")
    return row


def finish_objective(db: Session, simulation: Simulation, row: RoundAttempt, now: datetime) -> None:
    if row.finished_at is not None:
        if row.evaluation is None:
            raise conflict("This round was abandoned.")
        return
    assessment = db.get(AssessmentAttempt, row.assessment_id)
    config = reporting.template_of(simulation).rounds[row.position - 1]
    finish_attempt(assessment, now)
    result = assessment.result
    qualified = result["correct"] * 100 >= config.cutoff * result["total"]
    row.finished_at = assessment.completed_at
    row.evaluation = RoundEvaluation(qualified=qualified, evidence={"score": result["score"], "cutoff": config.cutoff})
    simulation.status = "qualified" if qualified else "eliminated"
    if not qualified:
        simulation.finished_at = row.finished_at
        reporting.store_report(db, simulation)


def finish_interview(simulation: Simulation, row: RoundAttempt, now: datetime) -> None:
    if row.finished_at is not None:
        if row.evaluation is None:
            raise conflict("This interview was abandoned.")
        return
    row.finished_at = min(now, row.deadline)
    row.evaluation = RoundEvaluation(qualified=None, evidence=InterviewReport(
        submitted=True, expected=len(row.responses), answered=sum(bool(item.answer) for item in row.responses),
        timed_out=now >= row.deadline,
    ).model_dump(mode="json"))
    simulation.status = "awaiting_self_review"


def sync_expiry(db: Session, simulation: Simulation, now: datetime) -> bool:
    if simulation.status != "in_progress" or not simulation.rounds:
        return False
    row = simulation.rounds[-1]
    if now < row.deadline:
        return False
    if row.position == 3:
        finish_interview(simulation, row, now)
    else:
        finish_objective(db, simulation, row, now)
    return True


def objective_answer(db: Session, row: RoundAttempt, position: int, data: AnswerUpdate) -> None:
    if row.finished_at is not None:
        raise conflict("This round is closed.")
    assessment = db.get(AssessmentAttempt, row.assessment_id)
    attempts.write_answer(db, assessment, position, data)


def interview_view(simulation: Simulation, row: RoundAttempt, now: datetime) -> InterviewView:
    submitted = row.evaluation is not None
    if row.finished_at is not None and not submitted:
        raise conflict("This interview was abandoned.")
    return InterviewView(
        deadline=row.deadline, server_now=now, submitted=submitted,
        reviewed=submitted and bool(row.evaluation.evidence["reviewed"]),
        review_available=simulation.status in {"awaiting_self_review", "completed"},
        prompts=[
            InterviewPrompt(
                position=item.position, prompt=item.snapshot["prompt"], category=item.snapshot["category"],
                difficulty=item.snapshot["difficulty"], answer=item.answer, words=len(item.answer.split()),
                guidance=item.snapshot["guidance"] if submitted else None,
                ratings=item.ratings,
            ) for item in row.responses
        ],
    )


def save_interview(row: RoundAttempt, position: int, data: DraftAnswer) -> None:
    if row.finished_at is not None:
        raise conflict("The interview is closed. Open self-review if available.")
    response = next((item for item in row.responses if item.position == position), None)
    if response is None:
        raise HTTPException(404, "Interview question was not found.")
    response.answer = data.answer


def review_interview(db: Session, simulation: Simulation, row: RoundAttempt, review: SelfReview) -> None:
    if simulation.status == "completed":
        return
    if simulation.status != "awaiting_self_review":
        raise conflict("Submit the interview before reviewing your answers.")
    ratings = {item.position: item.ratings for item in review.items}
    answered = {item.position: item for item in row.responses if item.answer}
    if len(ratings) != len(review.items) or ratings.keys() != answered.keys():
        raise HTTPException(422, "Provide rubric ratings for each answered prompt once.")
    if any(len(values) != len(answered[position].snapshot["guidance"]["rubric"]) for position, values in ratings.items()):
        raise HTTPException(422, "Provide a rating for each rubric criterion.")
    finished_at = attempts.database_now(db)
    counter = Counter(value for values in ratings.values() for value in values)
    for position, values in ratings.items():
        answered[position].ratings = values
    result = InterviewReport.model_validate(row.evaluation.evidence)
    row.evaluation.evidence = result.model_copy(update={
        "reviewed": True, "self_ratings": {key: counter[key] for key in ("covered", "partial", "missing")},
    }).model_dump(mode="json")
    simulation.status = "completed"
    simulation.finished_at = finished_at
    reporting.store_report(db, simulation)


def abandon(db: Session, simulation: Simulation) -> None:
    now = attempts.database_now(db)
    sync_expiry(db, simulation, now)
    if simulation.status in TERMINAL:
        return
    if simulation.status == "in_progress":
        simulation.rounds[-1].finished_at = now
    simulation.status = "abandoned"
    simulation.finished_at = now
    reporting.store_report(db, simulation)


def restart(db: Session, simulation: Simulation) -> Simulation:
    existing = db.scalar(select(Simulation).where(Simulation.restarted_from == simulation.id))
    if existing is not None:
        return existing
    abandon(db, simulation)
    fresh = Simulation(
        id=uuid4(), user_id=simulation.user_id, template_id=simulation.template_id,
        template_snapshot=simulation.template_snapshot, status="not_started", restarted_from=simulation.id,
    )
    db.add(fresh)
    db.flush()
    return fresh


def close_due_simulations(db: Session) -> int:
    now = attempts.database_now(db)
    due = select(RoundAttempt.simulation_id).where(RoundAttempt.finished_at.is_(None), RoundAttempt.deadline <= now)
    simulations = db.scalars(
        select(Simulation).where(Simulation.status == "in_progress", Simulation.id.in_(due))
        .order_by(Simulation.id).limit(50).with_for_update(skip_locked=True)
    ).all()
    return sum(sync_expiry(db, simulation, now) for simulation in simulations)
