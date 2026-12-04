from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import Db, require_browser_write, require_staff, require_student
from app.assessment.attempts import attempt_view, database_now
from app.assessment.models import Topic
from app.assessment.schemas import AttemptView
from app.institution import analytics, students, training
from app.institution.access import audit, describe, require_cohort
from app.institution.exports import csv_report, csv_training
from app.institution.models import Initiative, Institution
from app.models import User

router = APIRouter(prefix="/institutional", tags=["institutional preparation"])
Staff = Annotated[User, Depends(require_staff)]
Student = Annotated[User, Depends(require_student)]
Write = [Depends(require_browser_write)]
Page = Annotated[int, Query(ge=1, le=500)]
Short = Annotated[str, Query(max_length=100)]


class CohortView(BaseModel):
    id: UUID
    institution_id: UUID
    institution: str
    department_id: UUID
    department: str
    year: int
    individual: bool
    training: bool


class Metric(BaseModel):
    section: str
    group: str
    metric: str
    value: float | None
    denominator: int | None
    unit: str
    definition: str
    category: str | None
    role: str | None
    version: int | None
    template: str | None
    sufficiency: str | None


class Priority(BaseModel):
    topic: str
    role: str | None
    version: int | None
    category: str | None
    priority: int
    difficulty: str
    format: str
    evidence: str
    objective: str
    limitation: str


class Report(BaseModel):
    cohort_id: UUID
    period: date
    through: str
    algorithm: str
    minimum: int
    state: Literal["published", "unpublished", "empty", "suppressed", "roster_changed", "capacity"]
    rows: list[Metric]
    priorities: list[Priority]


@router.get("/cohorts", response_model=list[CohortView])
def cohorts(db: Db, staff: Staff):
    return describe(db, staff)


@router.get("/institutions/{institution}/overview")
def institution_overview(institution: UUID, db: Db, staff: Staff, period: date | None = None):
    return analytics.institution_overview(db, staff, institution, period)


@router.get("/membership")
def membership(db: Db, student: Student):
    return students.membership(db, student)


@router.get("/topics")
def topics(db: Db, staff: Staff):
    return [dict(slug=row.slug, name=row.name) for row in db.scalars(select(Topic).order_by(Topic.name))]


@router.get("/cohorts/{cohort}/report", response_model=Report)
def report(cohort: UUID, db: Db, staff: Staff, period: date | None = None):
    return analytics.report(db, staff, cohort, period)


@router.post("/cohorts/{cohort}/report", response_model=Report, dependencies=Write)
def publish(cohort: UUID, db: Db, staff: Staff, period: date | None = None):
    result = analytics.publish(db, staff, cohort, period)
    db.commit()
    return result


@router.get("/cohorts/{cohort}/export")
def export(cohort: UUID, db: Db, staff: Staff, period: date | None = None, section: Short = "",
           role: Short = "", category: Short = "", template: Short = "", sufficiency: Short = ""):
    result = analytics.report(db, staff, cohort, period)
    now = database_now(db)
    body = csv_report(result, now, section, role, category, template, sufficiency)
    audit(db, "report_export", cohort, actor=staff.id, cohort=cohort, period=result["period"])
    db.commit()
    return Response(body, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=skillion-preparation.csv"})


@router.get("/cohorts/{cohort}/students")
def directory(cohort: UUID, db: Db, staff: Staff, page: Page = 1, search: Short = "", sort: Literal["name", "roll"] = "name"):
    return students.directory(db, staff, cohort, page, search, sort)


@router.get("/cohorts/{cohort}/students/{student}")
def individual(cohort: UUID, student: UUID, db: Db, staff: Staff):
    result = students.individual(db, staff, cohort, student)
    db.commit()
    return result


@router.get("/cohorts/{cohort}/training")
def initiatives(cohort: UUID, db: Db, staff: Staff, page: Page = 1):
    require_cohort(db, staff, cohort, "training")
    return [training.view(row) for row in db.scalars(select(Initiative).where(Initiative.cohort_id == cohort)
                                                   .order_by(Initiative.created_at.desc(), Initiative.id).offset((page - 1) * 20).limit(21))]


@router.post("/cohorts/{cohort}/training", status_code=201, dependencies=Write)
def create(cohort: UUID, config: training.Configuration, db: Db, staff: Staff):
    row = training.create(db, staff, cohort, config)
    result = training.view(row)
    db.commit()
    return result


@router.put("/cohorts/{cohort}/training/{identifier}/configuration", dependencies=Write)
def update(cohort: UUID, identifier: UUID, config: training.Configuration, db: Db, staff: Staff):
    row = training.owned(db, staff, cohort, identifier)
    training.update(db, row, config)
    result = training.view(row)
    db.commit()
    return result


@router.put("/cohorts/{cohort}/training/{identifier}", dependencies=Write)
def change(cohort: UUID, identifier: UUID, state: training.Transition, db: Db, staff: Staff):
    row = training.owned(db, staff, cohort, identifier)
    training.transition(db, staff, row, state.status)
    result = training.view(row)
    db.commit()
    return result


@router.post("/cohorts/{cohort}/training/{identifier}/assign", status_code=204, dependencies=Write)
def assign(cohort: UUID, identifier: UUID, db: Db, staff: Staff):
    row = training.owned(db, staff, cohort, identifier)
    if row.status != "published":
        raise HTTPException(409, "Publish a training initiative before assigning it.")
    training.assign(db, staff, row)
    db.commit()


@router.get("/cohorts/{cohort}/training/{identifier}/report")
def training_report(cohort: UUID, identifier: UUID, db: Db, staff: Staff):
    scope = require_cohort(db, staff, cohort, "training")
    row = db.scalar(select(Initiative).where(Initiative.id == identifier, Initiative.cohort_id == cohort))
    if row is None:
        raise HTTPException(404, "Training initiative was not found.")
    minimum = db.get(Institution, scope.institution_id).privacy_minimum
    return dict(**training.view(row), participation=training.participation(db, row, minimum),
                comparison=training.before_after(db, row, minimum))


@router.get("/cohorts/{cohort}/training/{identifier}/export")
def training_export(cohort: UUID, identifier: UUID, db: Db, staff: Staff):
    result = training_report(cohort, identifier, db, staff)
    body = csv_training(result, database_now(db))
    audit(db, "training_export", identifier, actor=staff.id, cohort=cohort)
    db.commit()
    return Response(body, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=skillion-training.csv"})


@router.get("/assigned-training")
def assignments(db: Db, student: Student):
    return [dict(**{key: value for key, value in training.view(row).items() if key != "creator_id"},
                 assignment=link.id, attempt=link.attempt_id,
                 participation=training.completion(row, link, attempt)[0],
                 score=training.completion(row, link, attempt)[1])
            for row, link, attempt in training.student_rows(db, student)]


@router.post("/assigned-training/{assignment}/complete", status_code=204, dependencies=Write)
def complete(assignment: UUID, db: Db, student: Student):
    training.student_action(db, student, assignment, "complete")
    db.commit()


@router.post("/assigned-training/{assignment}/start", response_model=AttemptView, dependencies=Write)
def start(assignment: UUID, db: Db, student: Student):
    _, _, attempt = training.student_action(db, student, assignment, "start")
    output = attempt_view(attempt, database_now(db))
    db.commit()
    return output
