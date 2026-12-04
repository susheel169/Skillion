from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class CareerRole(Base):
    __tablename__ = "readiness_roles"
    __table_args__ = (
        UniqueConstraint("slug", "version", name="uq_readiness_role_version"),
        CheckConstraint("version >= 1", name="ck_readiness_role_version"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(40))
    version: Mapped[int]
    config: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TargetRole(Base):
    __tablename__ = "readiness_target_roles"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[UUID] = mapped_column(ForeignKey("readiness_roles.id"), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RefreshQueue(Base):
    __tablename__ = "readiness_refresh_queue"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    policy_key: Mapped[str | None] = mapped_column(String(64))


class ReadinessSnapshot(Base):
    __tablename__ = "readiness_snapshots"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", "policy_key", "evidence_key", name="uq_readiness_evidence"),
        Index("ix_readiness_snapshot_history", "user_id", "role_id", "policy_key", "calculated_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[UUID] = mapped_column(ForeignKey("readiness_roles.id"), index=True)
    policy_key: Mapped[str] = mapped_column(String(64))
    evidence_key: Mapped[str] = mapped_column(String(64))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    result: Mapped[dict] = mapped_column(JSONB)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LearningPlan(Base):
    __tablename__ = "intelligence_learning_plans"
    __table_args__ = (
        CheckConstraint("duration_days IN (7, 14, 30)", name="ck_learning_plan_duration"),
        CheckConstraint("minutes_per_day BETWEEN 1 AND 1440", name="ck_learning_plan_minutes"),
        Index("ix_learning_plan_active", "user_id", unique=True, postgresql_where=text("archived_at IS NULL")),
        Index("ix_learning_plan_history", "user_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[UUID] = mapped_column(ForeignKey("readiness_roles.id"), index=True)
    start_on: Mapped[date] = mapped_column(Date)
    minutes_per_day: Mapped[int]
    duration_days: Mapped[int]
    study_days: Mapped[list[int]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tasks: Mapped[list["LearningTask"]] = relationship(
        order_by="(LearningTask.scheduled_on, LearningTask.position)", lazy="selectin",
        cascade="all, delete-orphan", passive_deletes=True,
    )


class LearningTask(Base):
    __tablename__ = "intelligence_learning_tasks"
    __table_args__ = (
        UniqueConstraint("plan_id", "position", name="uq_learning_task_position"),
        CheckConstraint("position >= 1 AND minutes BETWEEN 1 AND 1440", name="ck_learning_task_size"),
        Index("ix_learning_tasks_schedule", "plan_id", "scheduled_on"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("intelligence_learning_plans.id", ondelete="CASCADE"))
    position: Mapped[int]
    scheduled_on: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int]
    details: Mapped[dict] = mapped_column(JSONB)
    attempt_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("assessment_attempts.id", ondelete="SET NULL"), unique=True,
    )
    completion: Mapped["TaskCompletion | None"] = relationship(
        lazy="selectin", cascade="all, delete-orphan", passive_deletes=True,
    )


class TaskCompletion(Base):
    __tablename__ = "intelligence_task_completions"
    __table_args__ = (CheckConstraint("source IN ('manual', 'verified')", name="ck_learning_completion_source"),)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("intelligence_learning_tasks.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[str] = mapped_column(String(8))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
