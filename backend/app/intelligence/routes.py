from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert

from app.api.dependencies import Db, require_browser_write, require_student
from app.assessment.attempts import attempt_view, database_now
from app.assessment.schemas import AttemptView, TopicSlug
from app.intelligence import plans, practice, service
from app.intelligence.models import TargetRole
from app.intelligence.policy import POLICY
from app.intelligence.recommendations import adaptive
from app.intelligence.schemas import (
    AdaptiveStart, Alignment, Comparison, CreatePlan, Overview, Plans, PlanView, Readiness,
    ReadinessHistory, Recommendation, Reschedule, RoleChoice, RoleList, TaskView, TopicDetail,
)
from app.models import User

router = APIRouter(prefix="/intelligence", tags=["intelligence"])
Student = Annotated[User, Depends(require_student)]
write_guard = [Depends(require_browser_write)]


@router.get("/roles")
def roles(db: Db, student: Student) -> RoleList:
    available = service.roles(db)
    return RoleList(primary_role=service.primary_role(db, student.id, available).config.slug,
                    roles=[item.card for item in available.values()])


@router.put("/target-role", dependencies=write_guard)
def set_target(data: RoleChoice, db: Db, student: Student) -> Readiness:
    queue = service.lock_student(db, student.id)
    role = service.role_by_slug(service.roles(db), data.role)
    context = service.load_context(db, student.id)
    db.execute(
        insert(TargetRole).values(user_id=student.id, role_id=role.id, updated_at=context.now)
        .on_conflict_do_update(index_elements=[TargetRole.user_id], set_={"role_id": role.id, "updated_at": context.now},
                               where=TargetRole.role_id != role.id)
    )
    output = service.record_snapshot(db, student.id, role, context.assess(role), context)
    service.update_schedule(queue, context, role)
    db.commit()
    return output


@router.get("/summary")
def summary(db: Db, student: Student, role: TopicSlug | None = None) -> Overview:
    queue = service.lock_student(db, student.id)
    available = service.roles(db)
    primary = service.primary_role(db, student.id, available)
    chosen = service.role_by_slug(available, role) if role is not None else primary
    context = service.load_context(db, student.id, include_bank=True)
    decision = context.assess(chosen)
    if chosen.id == primary.id:
        result = service.record_snapshot(db, student.id, chosen, decision, context)
        service.update_schedule(queue, context, chosen)
    else:
        result = service.readiness_view(chosen, decision, context)
    plans.reconcile(db, student.id)
    output = Overview(
        primary_role=primary.config.slug, readiness=result, suggestions=context.recommend(chosen, decision),
        assessed_topics=sum(row.estimate.counts.total > 0 for row in decision.gaps),
        excluded_attempts=context.evidence.excluded_attempts,
        objective=service.objective_metrics(db, student.id, context),
        progress=plans.progress(plans.active_plan(db, student.id)),
    )
    db.commit()
    return output


@router.get("/explanation")
@router.get("/skill-gaps")
def explanation(db: Db, student: Student, role: TopicSlug | None = None) -> Readiness:
    service.lock_student(db, student.id)
    available = service.roles(db)
    chosen = service.role_by_slug(available, role) if role is not None else service.primary_role(db, student.id, available)
    context = service.load_context(db, student.id)
    return service.readiness_view(chosen, context.assess(chosen), context)


@router.get("/topics/{topic}")
def topic_evidence(topic: TopicSlug, db: Db, student: Student) -> TopicDetail:
    service.lock_student(db, student.id)
    return service.topic_detail(service.load_context(db, student.id), topic)


@router.get("/comparison")
def comparison(db: Db, student: Student) -> Comparison:
    service.lock_student(db, student.id)
    available = service.roles(db)
    primary = service.primary_role(db, student.id, available)
    context = service.load_context(db, student.id, include_bank=True)
    output = []
    for role in available.values():
        decision = context.assess(role)
        output.append(Alignment(readiness=service.readiness_view(role, decision, context),
                                suggestions=context.recommend(role, decision)))
    return Comparison(primary_role=primary.config.slug, roles=output)


@router.get("/recommendations")
def recommendations(db: Db, student: Student, role: TopicSlug | None = None) -> list[Recommendation]:
    service.lock_student(db, student.id)
    available = service.roles(db)
    chosen = service.role_by_slug(available, role) if role is not None else service.primary_role(db, student.id, available)
    context = service.load_context(db, student.id, include_bank=True)
    return context.recommend(chosen, context.assess(chosen))


@router.get("/adaptive/{topic}")
def adaptive_practice(topic: TopicSlug, db: Db, student: Student) -> Recommendation:
    service.lock_student(db, student.id)
    context = service.load_context(db, student.id, include_bank=True)
    if topic not in context.samples:
        raise HTTPException(404, "Assessment topic was not found.")
    return adaptive(context.samples[topic], context.names, context.bank, POLICY)


@router.post("/adaptive/attempts", status_code=201, dependencies=write_guard)
def start_adaptive(data: AdaptiveStart, db: Db, student: Student) -> AttemptView:
    service.lock_student(db, student.id)
    attempt = practice.start(db, student.id, data.spec, data.request_id)
    output = attempt_view(attempt, database_now(db))
    db.commit()
    return output


@router.get("/history")
def readiness_history(
    db: Db, student: Student, weeks: int = 8,
    role: TopicSlug | None = None,
) -> ReadinessHistory:
    if weeks not in (4, 8, 12):
        raise HTTPException(422, "Choose a 4-, 8- or 12-week history window.")
    queue = service.lock_student(db, student.id)
    available = service.roles(db)
    primary = service.primary_role(db, student.id, available)
    chosen = service.role_by_slug(available, role) if role is not None else primary
    now = database_now(db)
    if chosen.id == primary.id:
        context = service.load_context(db, student.id, now)
        service.record_snapshot(db, student.id, chosen, context.assess(chosen), context)
        service.update_schedule(queue, context, chosen)
    output = service.history(db, student.id, chosen, weeks, now)
    db.commit()
    return output


@router.get("/learning-plans")
def learning_plans(db: Db, student: Student, plan_id: UUID | None = None) -> Plans:
    service.lock_student(db, student.id)
    plans.reconcile(db, student.id)
    output = plans.get_plans(db, student.id, plan_id)
    db.commit()
    return output


@router.post("/learning-plans", status_code=201, dependencies=write_guard)
def create_plan(data: CreatePlan, db: Db, student: Student) -> PlanView:
    service.lock_student(db, student.id)
    role = service.role_by_slug(service.roles(db), data.role)
    plans.reconcile(db, student.id)
    context = service.load_context(db, student.id, include_bank=True)
    output = plans.view(db, plans.create(db, student.id, data, role, context))
    db.commit()
    return output


@router.put("/learning-tasks/{task_id}/schedule", dependencies=write_guard)
def move_task(task_id: UUID, data: Reschedule, db: Db, student: Student) -> TaskView:
    service.lock_student(db, student.id)
    plans.reconcile(db, student.id)
    task, plan = plans.owned_task(db, student.id, task_id)
    plans.reschedule(db, task, plan, data.scheduled_on)
    output = plans.task_view(task)
    db.commit()
    return output


@router.post("/learning-tasks/{task_id}/complete", dependencies=write_guard)
def complete_task(task_id: UUID, db: Db, student: Student) -> TaskView:
    service.lock_student(db, student.id)
    task, plan = plans.owned_task(db, student.id, task_id)
    plans.complete_manual(db, task, plan)
    output = plans.task_view(task)
    db.commit()
    return output


@router.post("/learning-tasks/{task_id}/start", dependencies=write_guard)
def start_task(task_id: UUID, db: Db, student: Student) -> AttemptView:
    service.lock_student(db, student.id)
    task, plan = plans.owned_task(db, student.id, task_id)
    attempt = plans.start_task(db, task, plan)
    output = attempt_view(attempt, database_now(db))
    db.commit()
    return output
