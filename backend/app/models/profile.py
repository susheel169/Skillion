from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.user import User


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint("graduation_year BETWEEN 2000 AND 2100", name="ck_student_profiles_graduation_year"),
        CheckConstraint("cgpa BETWEEN 0 AND 10", name="ck_student_profiles_cgpa"),
        CheckConstraint("cardinality(preferred_languages) <= 12", name="ck_student_profiles_languages_count"),
        CheckConstraint("cardinality(technical_skills) <= 24", name="ck_student_profiles_skills_count"),
        CheckConstraint("cardinality(target_job_roles) <= 12", name="ck_student_profiles_roles_count"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    roll_number: Mapped[str | None] = mapped_column(String(32))
    college: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(100))
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    cgpa: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    preferred_languages: Mapped[list[str]] = mapped_column(ARRAY(String(40)), server_default=text("'{}'"))
    technical_skills: Mapped[list[str]] = mapped_column(ARRAY(String(60)), server_default=text("'{}'"))
    target_job_roles: Mapped[list[str]] = mapped_column(ARRAY(String(60)), server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    user: Mapped[User] = relationship(back_populates="profile")
