from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.institution.models import AuditEvent, Batch, Cohort, Department, Institution, Membership, StaffGrant
from app.models import User, UserRole

Permission = Literal["aggregate", "individual", "training"]


def grants(staff: User, permission: Permission):
    scope = StaffGrant.cohort_id == Cohort.id if staff.role == UserRole.FACULTY else (
        StaffGrant.institution_id == Cohort.institution_id if staff.role == UserRole.PLACEMENT_OFFICER else False
    )
    checks = [StaffGrant.user_id == staff.id, StaffGrant.revoked_at.is_(None), scope]
    if permission != "aggregate":
        checks.append(getattr(StaffGrant, permission).is_(True))
    return select(StaffGrant.id).where(*checks).correlate(Cohort).exists()


def require_cohort(db: Session, staff: User, cohort_id: UUID, permission: Permission = "aggregate") -> Cohort:
    cohort = db.scalar(select(Cohort).where(Cohort.id == cohort_id, grants(staff, permission)))
    if cohort is None:
        raise HTTPException(404, "Cohort is unavailable in your authorized scope.")
    return cohort


def active_member(db: Session, student_id: UUID) -> Membership | None:
    return db.scalar(select(Membership).where(Membership.user_id == student_id, Membership.revoked_at.is_(None)))


def describe(db: Session, staff: User) -> list[dict]:
    query = select(Cohort.id, Institution.id, Institution.name, Department.id, Department.name, Batch.year,
                   grants(staff, "individual"), grants(staff, "training")).select_from(Cohort).join(
        Institution, Institution.id == Cohort.institution_id
    ).join(Department, Department.id == Cohort.department_id).join(Batch, Batch.id == Cohort.batch_id)
    return [
        dict(id=cohort, institution_id=org, institution=name, department_id=dept, department=department,
             year=year, individual=individual, training=training)
        for cohort, org, name, dept, department, year, individual, training in db.execute(
            query.where(grants(staff, "aggregate")).order_by(Institution.name, Department.name, Batch.year, Cohort.id)
        )
    ]


def audit(db: Session, action: str, subject: UUID, *, actor: UUID | None = None,
          cohort: UUID | None = None, **metadata) -> None:
    db.add(AuditEvent(action=action, subject_id=subject, actor_id=actor, cohort_id=cohort, metadata_=metadata))
