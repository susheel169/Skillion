from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.api.dependencies import Db, require_browser_write, require_student
from app.assessment import attempts, reports
from app.assessment.schemas import (
    AnswerUpdate, AttemptView, Catalog, Category, CreateAttempt, DashboardMetrics, DifficultyFilter,
    History, ResultView, TopicSlug,
)
from app.models import User

router = APIRouter(prefix="/assessments", tags=["assessments"])
Student = Annotated[User, Depends(require_student)]
write_guard = [Depends(require_browser_write)]


@router.get("/catalog", response_model=Catalog)
def get_catalog(db: Db, student: Student) -> Catalog:
    return reports.catalog(db, student.id)


@router.get("/dashboard", response_model=DashboardMetrics)
def get_dashboard(db: Db, student: Student) -> DashboardMetrics:
    return reports.dashboard(db, student.id)


@router.get("/history", response_model=History)
def get_history(
    db: Db, student: Student, page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
    category: Category | None = None, topic: TopicSlug | None = None,
    difficulty: DifficultyFilter | None = None, search: Annotated[str, Query(max_length=100)] = "",
) -> History:
    return reports.history(db, student.id, page, page_size, category, topic, difficulty, search)


@router.post("/attempts", response_model=AttemptView, status_code=201, dependencies=write_guard)
def create_attempt(data: CreateAttempt, db: Db, student: Student) -> AttemptView:
    return attempts.start_attempt(db, student.id, data)


@router.get("/attempts/{attempt_id}", response_model=AttemptView)
def read_attempt(attempt_id: UUID, db: Db, student: Student) -> AttemptView:
    attempt = attempts.lock_attempt(db, student.id, attempt_id)
    now = attempts.database_now(db)
    attempts.expire_if_due(db, attempt, now)
    return attempts.attempt_view(attempt, now)


@router.put("/attempts/{attempt_id}/answers/{position}", status_code=204, dependencies=write_guard)
def update_answer(
    attempt_id: UUID, position: Annotated[int, Path(ge=1, le=30)], data: AnswerUpdate,
    db: Db, student: Student,
) -> None:
    attempt = attempts.lock_attempt(db, student.id, attempt_id)
    attempts.save_answer(db, attempt, position, data)


@router.post("/attempts/{attempt_id}/submit", response_model=ResultView, dependencies=write_guard)
def submit_attempt(attempt_id: UUID, db: Db, student: Student) -> ResultView:
    return attempts.complete_attempt(db, attempts.lock_attempt(db, student.id, attempt_id))


@router.get("/attempts/{attempt_id}/result", response_model=ResultView)
def read_result(attempt_id: UUID, db: Db, student: Student) -> ResultView:
    attempt = attempts.lock_attempt(db, student.id, attempt_id)
    attempts.expire_if_due(db, attempt, attempts.database_now(db))
    return attempts.result_view(attempt)


@router.post("/attempts/{attempt_id}/retake", response_model=AttemptView, status_code=201, dependencies=write_guard)
def retake_attempt(attempt_id: UUID, db: Db, student: Student) -> AttemptView:
    attempt = attempts.lock_attempt(db, student.id, attempt_id)
    attempts.expire_if_due(db, attempt, attempts.database_now(db))
    if attempt.completed_at is None:
        raise HTTPException(status_code=409, detail="Finish this attempt before starting a retake.")
    return attempts.start_attempt(db, student.id, attempts.info(attempt).configuration)
