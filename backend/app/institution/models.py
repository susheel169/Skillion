from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Institution(Base):
    __tablename__ = "institutions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    privacy_minimum: Mapped[int] = mapped_column(default=5, server_default="5")
    __table_args__ = (CheckConstraint("privacy_minimum BETWEEN 5 AND 100"),)


class Department(Base):
    __tablename__ = "institution_departments"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    __table_args__ = (UniqueConstraint("institution_id", "code"), UniqueConstraint("institution_id", "id"))


class Batch(Base):
    __tablename__ = "institution_batches"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    year: Mapped[int]
    __table_args__ = (UniqueConstraint("institution_id", "year"), UniqueConstraint("institution_id", "id"),
                      CheckConstraint("year BETWEEN 2000 AND 2100"))


class Cohort(Base):
    __tablename__ = "institution_cohorts"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), index=True)
    department_id: Mapped[UUID]
    batch_id: Mapped[UUID]
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "department_id"], ["institution_departments.institution_id", "institution_departments.id"]),
        ForeignKeyConstraint(["institution_id", "batch_id"], ["institution_batches.institution_id", "institution_batches.id"]),
        UniqueConstraint("department_id", "batch_id"),
    )


class Membership(Base):
    __tablename__ = "institution_memberships"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    cohort_id: Mapped[UUID] = mapped_column(ForeignKey("institution_cohorts.id"), index=True)
    roll: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("uq_active_institution_membership", "user_id", unique=True, postgresql_where=text("revoked_at IS NULL")),
        Index("uq_active_cohort_roll", "cohort_id", "roll", unique=True, postgresql_where=text("revoked_at IS NULL")),
    )


class StaffGrant(Base):
    __tablename__ = "institution_staff_grants"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    institution_id: Mapped[UUID | None] = mapped_column(ForeignKey("institutions.id"))
    cohort_id: Mapped[UUID | None] = mapped_column(ForeignKey("institution_cohorts.id"))
    individual: Mapped[bool] = mapped_column(default=False)
    training: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("(institution_id IS NULL) <> (cohort_id IS NULL)"),
        Index("uq_active_faculty_scope", "user_id", "cohort_id", unique=True,
              postgresql_where=text("revoked_at IS NULL AND cohort_id IS NOT NULL")),
        Index("uq_active_officer_scope", "user_id", "institution_id", unique=True,
              postgresql_where=text("revoked_at IS NULL AND institution_id IS NOT NULL")),
    )


class Publication(Base):
    __tablename__ = "institution_report_publications"
    cohort_id: Mapped[UUID] = mapped_column(ForeignKey("institution_cohorts.id"), primary_key=True)
    period: Mapped[date] = mapped_column(primary_key=True)
    roster_key: Mapped[str] = mapped_column(String(64))
    policy_key: Mapped[str] = mapped_column(String(64))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict] = mapped_column(JSONB)


class Initiative(Base):
    __tablename__ = "institution_initiatives"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cohort_id: Mapped[UUID] = mapped_column(ForeignKey("institution_cohorts.id"), index=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1500))
    topic: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(16))
    difficulty: Mapped[str] = mapped_column(String(6))
    starts: Mapped[date]
    due: Mapped[date]
    minutes: Mapped[int]
    status: Mapped[str] = mapped_column(String(12), default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (
        CheckConstraint("kind IN ('diagnostic','practice','timed','workshop','mock_prep')"),
        CheckConstraint("difficulty IN ('easy','medium','hard','mixed')"),
        CheckConstraint("status IN ('draft','published','completed','archived','cancelled')"),
        CheckConstraint("minutes BETWEEN 5 AND 480 AND starts <= due"),
    )


class TrainingAssignment(Base):
    __tablename__ = "institution_training_assignments"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    initiative_id: Mapped[UUID] = mapped_column(ForeignKey("institution_initiatives.id"), index=True)
    membership_id: Mapped[UUID] = mapped_column(ForeignKey("institution_memberships.id"), index=True)
    attempt_id: Mapped[UUID | None] = mapped_column(ForeignKey("assessment_attempts.id"), unique=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    manual_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("initiative_id", "membership_id"),
                      CheckConstraint("attempt_id IS NULL OR manual_at IS NULL"))


class AuditEvent(Base):
    __tablename__ = "institution_audit_events"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(50), index=True)
    subject_id: Mapped[UUID]
    cohort_id: Mapped[UUID | None] = mapped_column(ForeignKey("institution_cohorts.id"), index=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
