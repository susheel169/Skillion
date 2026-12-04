from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class RecruitmentTemplate(Base):
    __tablename__ = "recruitment_templates"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(90))
    description: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(String(6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    rounds: Mapped[list["RecruitmentRound"]] = relationship(
        order_by="RecruitmentRound.position", lazy="selectin", cascade="all, delete-orphan", passive_deletes=True,
    )


class RecruitmentRound(Base):
    __tablename__ = "recruitment_round_configs"
    __table_args__ = (CheckConstraint("position BETWEEN 1 AND 3", name="ck_recruitment_config_position"),)

    template_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_templates.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    config: Mapped[dict] = mapped_column(JSONB)


class Simulation(Base):
    __tablename__ = "recruitment_simulations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('not_started','in_progress','qualified','eliminated','awaiting_self_review','completed','abandoned')",
            name="ck_simulation_status",
        ),
        CheckConstraint(
            "(status IN ('eliminated','completed','abandoned')) = (finished_at IS NOT NULL)",
            name="ck_simulation_finished",
        ),
        Index("ix_recruitment_simulations_user_started", "user_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    template_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_templates.id"), index=True)
    template_snapshot: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(24))
    restarted_from: Mapped[UUID | None] = mapped_column(ForeignKey("recruitment_simulations.id", ondelete="SET NULL"), unique=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rounds: Mapped[list["RoundAttempt"]] = relationship(
        order_by="RoundAttempt.position", lazy="selectin", cascade="all, delete-orphan", passive_deletes=True,
    )
    report: Mapped["FinalReport | None"] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class RoundAttempt(Base):
    __tablename__ = "recruitment_round_attempts"
    __table_args__ = (
        UniqueConstraint("simulation_id", "position", name="uq_recruitment_round_position"),
        CheckConstraint("position BETWEEN 1 AND 3", name="ck_recruitment_attempt_position"),
        CheckConstraint("(assessment_id IS NULL) = (position = 3)", name="ck_recruitment_round_assessment"),
        CheckConstraint("deadline > started_at", name="ck_recruitment_round_deadline"),
        Index("ix_recruitment_round_due", "deadline", postgresql_where=text("finished_at IS NULL")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    simulation_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_simulations.id", ondelete="CASCADE"))
    position: Mapped[int]
    assessment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"), unique=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evaluation: Mapped["RoundEvaluation | None"] = relationship(
        lazy="selectin", cascade="all, delete-orphan", passive_deletes=True,
    )
    responses: Mapped[list["InterviewResponse"]] = relationship(
        order_by="InterviewResponse.position", cascade="all, delete-orphan", passive_deletes=True,
    )


class InterviewQuestion(Base):
    __tablename__ = "recruitment_interview_questions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    prompt: Mapped[str] = mapped_column(Text, unique=True)
    category: Mapped[str] = mapped_column(String(20), index=True)
    role: Mapped[str] = mapped_column(String(50))
    difficulty: Mapped[str] = mapped_column(String(6))
    guidance: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InterviewResponse(Base):
    __tablename__ = "recruitment_interview_responses"
    __table_args__ = (
        CheckConstraint("position > 0", name="ck_interview_response_position"),
        UniqueConstraint("round_id", "question_id", name="uq_interview_round_question"),
    )
    round_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_round_attempts.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_interview_questions.id"), index=True)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    answer: Mapped[str] = mapped_column(Text, default="")
    ratings: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RoundEvaluation(Base):
    __tablename__ = "recruitment_round_evaluations"

    round_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_round_attempts.id", ondelete="CASCADE"), primary_key=True)
    qualified: Mapped[bool | None]
    evidence: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FinalReport(Base):
    __tablename__ = "recruitment_final_reports"

    simulation_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_simulations.id", ondelete="CASCADE"), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
