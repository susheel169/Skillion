from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.user import AccountIdentity, EnteredPassword, UserView, printable_text

RollNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9./_-]{1,31}$")]
College = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Department = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
GraduationYear = Annotated[int, Field(strict=True, ge=2000, le=2100)]
Cgpa = Annotated[Decimal, Field(ge=0, le=10, max_digits=4, decimal_places=2)]
Language = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
ProfileTag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class ProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roll_number: RollNumber | None = None
    college: College | None = None
    department: Department | None = None
    graduation_year: GraduationYear | None = None
    cgpa: Cgpa | None = None
    preferred_languages: list[Language] = Field(default_factory=list, max_length=12)
    technical_skills: list[ProfileTag] = Field(default_factory=list, max_length=24)
    target_job_roles: list[ProfileTag] = Field(default_factory=list, max_length=12)

    @field_validator("college", "department")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        return printable_text(value) if value is not None else None

    @field_validator("preferred_languages", "technical_skills", "target_job_roles")
    @classmethod
    def unique_tags(cls, values: list[str]) -> list[str]:
        normalized = {printable_text(value).casefold() for value in values}
        if len(normalized) != len(values):
            raise ValueError("Remove duplicate entries.")
        return values


class ProfileUpdate(AccountIdentity, ProfileFields):
    current_password: EnteredPassword | None = None


class StudentProfileView(ProfileFields):
    model_config = ConfigDict(from_attributes=True)
    user: UserView
    created_at: datetime
    updated_at: datetime
