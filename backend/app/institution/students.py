from collections import defaultdict
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select

from app.assessment.attempts import database_now
from app.institution import analytics, training
from app.institution.access import active_member, audit, require_cohort
from app.institution.models import Batch, Cohort, Department, Initiative, Institution, Membership, StaffGrant, TrainingAssignment
from app.intelligence import service
from app.intelligence.evidence import extract_many
from app.intelligence.policy import DEFAULT_ROLE, POLICY
from app.intelligence.scoring import estimates, evaluate
from app.intelligence.models import LearningPlan, LearningTask, TaskCompletion
from app.models import User


def membership(db, user):
    member = active_member(db, user.id)
    if member is None:
        return None
    row = db.execute(select(Institution.name, Department.name, Batch.year).select_from(Cohort)
                     .join(Institution, Institution.id == Cohort.institution_id)
                     .join(Department, Department.id == Cohort.department_id)
                     .join(Batch, Batch.id == Cohort.batch_id).where(Cohort.id == member.cohort_id)).one()
    cohort = db.get(Cohort, member.cohort_id)
    staff = db.scalars(select(User.full_name).select_from(StaffGrant).join(User, User.id == StaffGrant.user_id)
                       .where(StaffGrant.revoked_at.is_(None), StaffGrant.individual.is_(True),
                              ((StaffGrant.cohort_id == cohort.id) & (User.role == "faculty"))
                              | ((StaffGrant.institution_id == cohort.institution_id) & (User.role == "placement_officer")))
                       .distinct().order_by(User.full_name)).all()
    return dict(institution=row[0], department=row[1], year=row[2], roll=member.roll, summary_access=staff)


def summaries(db, records):
    identifiers = [user_id for user_id, _, _ in records]
    if not identifiers:
        return []
    now = database_now(db)
    available = service.roles(db)
    if DEFAULT_ROLE not in available:
        raise HTTPException(503, "Seed the career profiles first.")
    roles = analytics.role_assignments(db, identifiers, available)
    evidence = extract_many(db, identifiers, now, POLICY)
    names = service.topic_names(db)
    learning = defaultdict(dict)
    rows = db.execute(select(LearningPlan.user_id, TaskCompletion.source, func.count())
                      .select_from(TaskCompletion).join(LearningTask, LearningTask.id == TaskCompletion.task_id)
                      .join(LearningPlan, LearningPlan.id == LearningTask.plan_id)
                      .where(LearningPlan.user_id.in_(identifiers)).group_by(LearningPlan.user_id, TaskCompletion.source))
    for identifier, source, total in rows:
        learning[identifier][source] = total
    reports = []
    for identifier, name, roll in records:
        role = roles[identifier]
        data = evidence[identifier]
        samples = estimates(data.events, names, now, POLICY)
        decision = evaluate(role.config, samples, POLICY)
        objective = data.objective_rounds
        attempts = defaultdict(list)
        for event in data.events:
            if event.source == "standalone":
                attempts[event.attempt_id].append(event)
        reports.append(dict(
            id=identifier, name=name, roll=roll, role=role.config.title, coverage=float(decision.coverage),
            sufficiency=decision.index is not None, band=decision.band, assessed=len(attempts),
            rounds=len(objective), qualified=sum(row.qualified for row in objective),
            verified=learning[identifier].get("verified", 0), manual=learning[identifier].get("manual", 0),
            last=max((item.completed_at for item in data.events), default=None),
            preparation=service.readiness_view(role, decision, service.Context(now, data, names, samples, {})),
            recent=[dict(completed_at=rows[0].completed_at, score=analytics.ratio(sum(row.outcome == "correct" for row in rows), len(rows)))
                    for rows in sorted(attempts.values(), key=lambda group: group[0].completed_at, reverse=True)[:10]],
            objective=[dict(stage="aptitude" if row.position == 1 else "technical", completed_at=row.completed_at,
                            score=row.score, cutoff=row.cutoff, qualified=row.qualified) for row in objective[:10]],
        ))
    return reports


def directory(db, staff, cohort, page, search, sort):
    require_cohort(db, staff, cohort, "individual")
    query = select(User.id, User.full_name, Membership.roll).select_from(Membership).join(User, User.id == Membership.user_id)
    query = query.where(Membership.cohort_id == cohort, Membership.revoked_at.is_(None), User.role == "student")
    if search:
        query = query.where(User.full_name.icontains(search, autoescape=True) | Membership.roll.icontains(search, autoescape=True))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = Membership.roll if sort == "roll" else func.lower(User.full_name)
    records = db.execute(query.order_by(order, User.id).offset((page - 1) * 20).limit(20)).all()
    private = {"preparation", "recent", "objective"}
    return dict(total=total, page=page, students=[{k: v for k, v in result.items() if k not in private}
                                                  for result in summaries(db, records)])


def individual(db, staff, cohort, student):
    require_cohort(db, staff, cohort, "individual")
    record = db.execute(select(User.id, User.full_name, Membership.roll).select_from(Membership)
                        .join(User, User.id == Membership.user_id).where(
                            Membership.cohort_id == cohort, Membership.revoked_at.is_(None),
                            User.id == student, User.role == "student")).one_or_none()
    if record is None:
        raise HTTPException(404, "Student is unavailable in this cohort.")
    audit(db, "student_summary", student, actor=staff.id, cohort=cohort)
    result = summaries(db, [record])[0]
    result["training"] = [
        dict(title=row.title, completion=training.completion(row, link, attempt)[0])
        for row, link, attempt in training.student_rows(db, db.get(User, student), recent=5)
    ]
    return result
