from datetime import date, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assessment.attempts import database_now
from app.assessment.models import Assessment, AssessmentAttempt, Topic
from app.intelligence import practice, service
from app.intelligence.evidence import matches_stored_grade, valid_grade
from app.intelligence.models import CareerRole, LearningPlan, LearningTask, TaskCompletion
from app.intelligence.planner import OBJECTIVE_TASKS, outline, schedule
from app.intelligence.policy import RoleConfig
from app.intelligence.schemas import CreatePlan, PlanSummary, PlanView, Plans, Progress, Recommendation, TaskView


def active_plan(db: Session, user_id: UUID) -> LearningPlan | None:
    return db.scalar(select(LearningPlan).where(LearningPlan.user_id == user_id, LearningPlan.archived_at.is_(None)))


def progress(plan: LearningPlan | None) -> Progress:
    if not plan:
        return Progress()
    manual = sum(task.completion is not None and task.completion.source == "manual" for task in plan.tasks)
    verified = sum(task.completion is not None and task.completion.source == "verified" for task in plan.tasks)
    return Progress(manual=manual, verified=verified, pending=len(plan.tasks) - manual - verified, total=len(plan.tasks))


def reconcile(db: Session, user_id: UUID) -> None:
    candidates = db.execute(
        select(LearningTask, AssessmentAttempt, LearningPlan.created_at, Assessment, Topic.slug)
        .join(LearningPlan, LearningPlan.id == LearningTask.plan_id)
        .join(AssessmentAttempt, AssessmentAttempt.id == LearningTask.attempt_id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .join(Topic, Topic.id == Assessment.topic_id)
        .outerjoin(TaskCompletion, TaskCompletion.task_id == LearningTask.id)
        .where(LearningPlan.user_id == user_id, AssessmentAttempt.user_id == user_id,
               AssessmentAttempt.purpose == "standalone", AssessmentAttempt.completed_at.is_not(None),
               TaskCompletion.task_id.is_(None))
    )
    for task, attempt, created, config, topic in candidates:
        spec = Recommendation.model_validate(task.details).practice
        grade = valid_grade(attempt.result)
        if (
            spec and task.details["kind"] in OBJECTIVE_TASKS and grade
            and grade.total == spec.count == config.question_count
            and (topic, config.difficulty, config.mode) == (spec.topic, spec.difficulty, spec.mode)
            and attempt.completed_at >= attempt.started_at >= created
            and matches_stored_grade(attempt, grade)
        ):
            task.completion = TaskCompletion(source="verified", completed_at=attempt.completed_at)
    db.flush()


def task_view(task: LearningTask) -> TaskView:
    return TaskView(
        id=task.id, scheduled_on=task.scheduled_on, minutes=task.minutes, task=Recommendation.model_validate(task.details),
        completed_at=task.completion.completed_at if task.completion else None,
        completion=task.completion.source if task.completion else None, attempt_id=task.attempt_id,
    )


def end_on(plan: LearningPlan) -> date:
    return plan.start_on + timedelta(days=plan.duration_days - 1)


def summarize(db: Session, plan: LearningPlan) -> PlanSummary:
    config = db.get(CareerRole, plan.role_id)
    return PlanSummary(
        id=plan.id, role=service.Role(config.id, RoleConfig.model_validate(config.config)).card,
        start_on=plan.start_on, end_on=end_on(plan), duration_days=plan.duration_days, minutes_per_day=plan.minutes_per_day,
        study_days=plan.study_days, archived_at=plan.archived_at, progress=progress(plan),
    )


def view(db: Session, plan: LearningPlan) -> PlanView:
    return PlanView(**summarize(db, plan).model_dump(), tasks=[
        task_view(task) for task in sorted(plan.tasks, key=lambda row: (row.scheduled_on, row.position))
    ])


def get_plans(db: Session, user_id: UUID, selected: UUID | None) -> Plans:
    if selected is None:
        plan = active_plan(db, user_id)
    else:
        plan = db.scalar(select(LearningPlan).where(LearningPlan.user_id == user_id, LearningPlan.id == selected))
        if plan is None:
            raise HTTPException(404, "Learning plan was not found.")
    history = db.scalars(select(LearningPlan).where(
        LearningPlan.user_id == user_id, LearningPlan.archived_at.is_not(None)
    ).order_by(LearningPlan.created_at.desc(), LearningPlan.id.desc()).limit(30)).all()
    return Plans(selected=view(db, plan) if plan else None, history=[summarize(db, old) for old in history])


def create(
    db: Session, user_id: UUID, data: CreatePlan, role: service.Role, context: service.Context,
) -> LearningPlan:
    plan_id = uuid5(NAMESPACE_URL, f"skillion/learning-plan/{user_id}/{data.request_id}")
    existing = db.get(LearningPlan, plan_id)
    if existing:
        config = db.get(CareerRole, existing.role_id)
        if (config.slug, existing.minutes_per_day, existing.duration_days, sorted(existing.study_days)) != (
            data.role, data.minutes_per_day, data.duration_days, sorted(data.study_days)
        ) or (data.start_on is not None and data.start_on != existing.start_on):
            raise HTTPException(409, "This request already created a different learning plan.")
        return existing
    start = data.start_on or context.now.date()
    if start > date.max - timedelta(days=data.duration_days - 1):
        raise HTTPException(422, "The plan exceeds the supported date range.")
    decision = context.assess(role)
    work = outline(context.recommend(role, decision), role.config, context.evidence, context.names)
    scheduled = schedule(data, start, work)
    old = active_plan(db, user_id)
    if old:
        old.archived_at = context.now
        db.flush()
    plan = LearningPlan(
        id=plan_id, user_id=user_id, role_id=role.id, minutes_per_day=data.minutes_per_day,
        duration_days=data.duration_days, study_days=sorted(data.study_days), created_at=context.now, start_on=start,
        tasks=[LearningTask(
            position=index, scheduled_on=row.day, minutes=row.minutes, details=row.work.model_dump(mode="json"),
        ) for index, row in enumerate(scheduled, start=1)],
    )
    db.add(plan)
    db.flush()
    return plan


def owned_task(db: Session, user_id: UUID, task_id: UUID) -> tuple[LearningTask, LearningPlan]:
    item = db.execute(
        select(LearningTask, LearningPlan).join(LearningPlan, LearningPlan.id == LearningTask.plan_id)
        .where(LearningTask.id == task_id, LearningPlan.user_id == user_id)
    ).one_or_none()
    if item is None:
        raise HTTPException(404, "Learning task was not found.")
    task, plan = item
    return task, plan


def reschedule(db: Session, task: LearningTask, plan: LearningPlan, day: date) -> None:
    if day == task.scheduled_on:
        return
    if task.completion or plan.archived_at:
        raise HTTPException(409, "Only pending tasks in the active plan can be moved.")
    if not plan.start_on <= day <= end_on(plan) or day.isoweekday() not in plan.study_days:
        raise HTTPException(422, "Choose a preferred study day inside this plan.")
    booked = db.scalar(select(func.coalesce(func.sum(LearningTask.minutes), 0)).where(
        LearningTask.plan_id == plan.id, LearningTask.scheduled_on == day, LearningTask.id != task.id,
    ))
    if booked + task.minutes > plan.minutes_per_day:
        raise HTTPException(409, "That day would exceed your study time budget.")
    task.scheduled_on = day


def complete_manual(db: Session, task: LearningTask, plan: LearningPlan) -> None:
    if task.details["kind"] in OBJECTIVE_TASKS:
        raise HTTPException(409, "Finish this task's assessment to verify completion.")
    if task.completion:
        return
    if plan.archived_at:
        raise HTTPException(409, "This learning plan is archived.")
    task.completion = TaskCompletion(source="manual", completed_at=database_now(db))


def start_task(db: Session, task: LearningTask, plan: LearningPlan) -> AssessmentAttempt:
    if task.attempt_id is not None:
        return db.get(AssessmentAttempt, task.attempt_id)
    if plan.archived_at or task.details["kind"] not in OBJECTIVE_TASKS:
        raise HTTPException(409, "This task cannot start a verified assessment.")
    spec = Recommendation.model_validate(task.details).practice
    if spec is None:
        raise HTTPException(409, "This assessment configuration is no longer available.")
    attempt = practice.start(db, plan.user_id, spec, task.id)
    task.attempt_id = attempt.id
    return attempt
