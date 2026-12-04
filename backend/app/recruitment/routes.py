from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import select

from app.api.dependencies import Db, require_browser_write, require_student
from app.assessment import attempts
from app.assessment.models import AssessmentAttempt
from app.assessment.schemas import AnswerUpdate, AttemptView, ResultView
from app.models import User
from app.recruitment import reporting, workflow
from app.recruitment.models import RecruitmentTemplate, Simulation
from app.recruitment.schemas import (
    Dashboard, DraftAnswer, History, InterviewView, Report, SelfReview, SimulationView, StartSimulation, Status, Template,
)

router = APIRouter(prefix="/recruitment", tags=["recruitment"])
Student = Annotated[User, Depends(require_student)]
Position = Annotated[int, Path(ge=1, le=30)]
ObjectiveRound = Annotated[int, Path(ge=1, le=2)]
Write = [Depends(require_browser_write)]


def owned_simulation(simulation_id: UUID, db: Db, student: Student) -> Simulation:
    row = workflow.lock_simulation(db, student.id, simulation_id)
    if workflow.sync_expiry(db, row, attempts.database_now(db)):
        db.commit()
        db.expire_all()
        row = workflow.lock_simulation(db, student.id, simulation_id)
    return row


Owned = Annotated[Simulation, Depends(owned_simulation)]


@router.get("/templates", response_model=list[Template])
def templates(db: Db, _: Student):
    return [workflow.template_view(item) for item in db.scalars(select(RecruitmentTemplate).order_by(RecruitmentTemplate.title))]


@router.get("/history", response_model=History)
def history(db: Db, student: Student, page: Annotated[int, Query(ge=1, le=10_000)] = 1,
            status: Status | None = None, search: Annotated[str, Query(max_length=100)] = ""):
    return reporting.history(db, student.id, page, status, search)


@router.get("/dashboard", response_model=Dashboard)
def dashboard(db: Db, student: Student):
    return reporting.dashboard(db, student.id)


@router.post("/simulations", response_model=SimulationView, status_code=201, dependencies=Write)
def create(data: StartSimulation, db: Db, student: Student):
    simulation = workflow.create_simulation(db, student.id, data)
    result = reporting.simulation_view(simulation)
    db.commit()
    return result


@router.get("/simulations/{simulation_id}", response_model=SimulationView)
def detail(simulation: Owned):
    return reporting.simulation_view(simulation)


@router.post("/simulations/{simulation_id}/rounds/{position}/start", response_model=SimulationView, dependencies=Write)
def start_round(position: Annotated[int, Path(ge=1, le=3)], simulation: Owned, db: Db):
    workflow.open_round(db, simulation, position)
    result = reporting.simulation_view(simulation)
    db.commit()
    return result


@router.get("/simulations/{simulation_id}/objective/{round_number}", response_model=AttemptView)
def objective(round_number: ObjectiveRound, simulation: Owned, db: Db):
    row = workflow.require_round(simulation, round_number)
    if row.finished_at is not None and row.evaluation is None:
        raise workflow.conflict("This round was abandoned.")
    return attempts.attempt_view(db.get(AssessmentAttempt, row.assessment_id), attempts.database_now(db))


@router.put("/simulations/{simulation_id}/objective/{round_number}/answers/{position}", status_code=204, dependencies=Write)
def answer(round_number: ObjectiveRound, position: Position, data: AnswerUpdate, simulation: Owned, db: Db):
    workflow.objective_answer(db, workflow.require_round(simulation, round_number), position, data)
    db.commit()


@router.post("/simulations/{simulation_id}/objective/{round_number}/submit", response_model=SimulationView, dependencies=Write)
def submit_objective(round_number: ObjectiveRound, simulation: Owned, db: Db):
    row = workflow.require_round(simulation, round_number)
    workflow.finish_objective(db, simulation, row, attempts.database_now(db))
    result = reporting.simulation_view(simulation)
    db.commit()
    return result


@router.get("/simulations/{simulation_id}/objective/{round_number}/result", response_model=ResultView)
def objective_result(round_number: ObjectiveRound, simulation: Owned, db: Db):
    row = workflow.require_round(simulation, round_number)
    if row.evaluation is None:
        raise workflow.conflict("A submitted round is required to view the answer review.")
    return attempts.result_view(db.get(AssessmentAttempt, row.assessment_id))


@router.get("/simulations/{simulation_id}/interview", response_model=InterviewView, response_model_exclude_none=True)
def interview(simulation: Owned, db: Db):
    return workflow.interview_view(simulation, workflow.require_round(simulation, 3), attempts.database_now(db))


@router.put("/simulations/{simulation_id}/interview/answers/{position}", status_code=204, dependencies=Write)
def interview_answer(position: Position, data: DraftAnswer, simulation: Owned, db: Db):
    workflow.save_interview(workflow.require_round(simulation, 3), position, data)
    db.commit()


@router.post("/simulations/{simulation_id}/interview/submit", response_model=InterviewView, response_model_exclude_none=True, dependencies=Write)
def submit_interview(simulation: Owned, db: Db):
    row = workflow.require_round(simulation, 3)
    now = attempts.database_now(db)
    workflow.finish_interview(simulation, row, now)
    result = workflow.interview_view(simulation, row, now)
    db.commit()
    return result


@router.post("/simulations/{simulation_id}/interview/review", response_model=SimulationView, dependencies=Write)
def self_review(data: SelfReview, simulation: Owned, db: Db):
    workflow.review_interview(db, simulation, workflow.require_round(simulation, 3), data)
    result = reporting.simulation_view(simulation)
    db.commit()
    return result


@router.post("/simulations/{simulation_id}/abandon", response_model=SimulationView, dependencies=Write)
def abandon(simulation: Owned, db: Db):
    workflow.abandon(db, simulation)
    result = reporting.simulation_view(simulation)
    db.commit()
    return result


@router.post("/simulations/{simulation_id}/restart", response_model=SimulationView, dependencies=Write)
def restart(simulation: Owned, db: Db):
    result = reporting.simulation_view(workflow.restart(db, simulation))
    db.commit()
    return result


@router.get("/simulations/{simulation_id}/report", response_model=Report)
def report(simulation: Owned):
    if simulation.report is None:
        raise HTTPException(409, "Complete or close the simulation to see its final report.")
    return Report.model_validate(simulation.report.payload)
