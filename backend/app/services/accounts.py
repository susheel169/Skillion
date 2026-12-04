from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import StudentProfile, User, UserRole
from app.schemas.user import RegistrationRequest
from app.services.security import hash_password


class EmailAlreadyRegistered(Exception):
    pass


def commit_account(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig.diag, "constraint_name", None) == "uq_users_email":
            raise EmailAlreadyRegistered from error
        raise


def create_account(db: Session, data: RegistrationRequest, role: UserRole) -> User:
    user = User(
        email=data.email,
        full_name=data.full_name,
        role=role,
        password_hash=hash_password(data.password.get_secret_value()),
    )
    if role == UserRole.STUDENT:
        user.profile = StudentProfile()
    db.add(user)
    commit_account(db)
    return user
