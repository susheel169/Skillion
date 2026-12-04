from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

from app.models import UserRole


def printable_text(value: str) -> str:
    if not all(character.isprintable() for character in value):
        raise ValueError("Enter text without line breaks or control characters.")
    return value


def canonical_email(value: str) -> str:
    normalized = value.lower()
    if len(normalized) > 254:
        raise ValueError("Enter an email address of at most 254 characters.")
    return normalized


Email = Annotated[EmailStr, AfterValidator(canonical_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100), AfterValidator(printable_text)]
NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]
EnteredPassword = Annotated[SecretStr, Field(min_length=1, max_length=128)]


class AccountIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: FullName
    email: Email


class RegistrationRequest(AccountIdentity):
    password: NewPassword


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email
    password: EnteredPassword


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    full_name: str
    role: UserRole
