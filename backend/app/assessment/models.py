from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    Integer, String, Text, UniqueConstraint, Uuid, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Topic(Base):
    __tablename__ = "assessment_topics"
    __table_args__ = (CheckConstraint("category IN ('aptitude', 'technical')", name="ck_topics_category"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(12), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Question(Base):
    __tablename__ = "assessment_bank_questions"
    __table_args__ = (
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name="ck_questions_difficulty"),
        CheckConstraint("correct_index BETWEEN 0 AND 3", name="ck_questions_correct_index"),
        Index("ix_bank_topic_difficulty", "topic_id", "difficulty"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_topics.id"))
    difficulty: Mapped[str] = mapped_column(String(6))
    prompt: Mapped[str] = mapped_column(Text)
    correct_index: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    topic: Mapped[Topic] = relationship()
    options: Mapped[list["AnswerOption"]] = relationship(
        order_by="AnswerOption.position", cascade="all, delete-orphan", passive_deletes=True, lazy="selectin",
    )


class AnswerOption(Base):
    __tablename__ = "assessment_answer_options"
    __table_args__ = (
        CheckConstraint("position BETWEEN 0 AND 3", name="ck_options_position"),
        UniqueConstraint("question_id", "text", name="uq_options_text"),
    )
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("assessment_bank_questions.id", ondelete="CASCADE"), primary_key=True,
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text)


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint("category IN ('aptitude', 'technical')", name="ck_assessments_category"),
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard', 'mixed')", name="ck_assessments_difficulty"),
        CheckConstraint("question_count IN (10, 20, 30)", name="ck_assessments_count"),
        CheckConstraint("mode IN ('practice', 'timed')", name="ck_assessments_mode"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(12))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("assessment_topics.id"), index=True)
    difficulty: Mapped[str] = mapped_column(String(6))
    question_count: Mapped[int]
    mode: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    topic: Mapped[Topic | None] = relationship()


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        CheckConstraint("purpose IN ('standalone', 'recruitment')", name="ck_assessment_attempt_purpose"),
        CheckConstraint("(completed_at IS NULL) = (result IS NULL)", name="ck_attempts_completion"),
        CheckConstraint("deadline IS NULL OR deadline > started_at", name="ck_attempts_deadline"),
        CheckConstraint("completed_at IS NULL OR completed_at >= started_at", name="ck_attempts_completed_at"),
        Index("ix_attempts_user_completed", "user_id", "completed_at"),
        Index(
            "ix_attempts_pending_deadline", "deadline",
            postgresql_where=text("completed_at IS NULL AND deadline IS NOT NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    assessment_id: Mapped[UUID] = mapped_column(ForeignKey("assessments.id"), index=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(12), server_default=text("'standalone'"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    assessment: Mapped[Assessment] = relationship()
    questions: Mapped[list["AttemptQuestion"]] = relationship(
        order_by="AttemptQuestion.position", cascade="all, delete-orphan", passive_deletes=True,
    )


class AttemptQuestion(Base):
    __tablename__ = "assessment_attempt_questions"
    __table_args__ = (
        CheckConstraint("position BETWEEN 1 AND 30", name="ck_attempt_questions_position"),
        UniqueConstraint("attempt_id", "question_id", name="uq_attempt_questions_question"),
    )
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_attempts.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_bank_questions.id"), index=True)
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_topics.id"), index=True)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    answer: Mapped["SubmittedAnswer | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin",
    )


class SubmittedAnswer(Base):
    __tablename__ = "assessment_submitted_answers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "position"],
            ["assessment_attempt_questions.attempt_id", "assessment_attempt_questions.position"],
            ondelete="CASCADE",
        ),
        CheckConstraint("selected_index BETWEEN 0 AND 3", name="ck_submitted_answers_index"),
    )
    attempt_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    selected_index: Mapped[int | None]
    marked_for_review: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
