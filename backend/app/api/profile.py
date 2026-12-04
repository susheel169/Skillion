from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select

from app.api.dependencies import Db, password_capacity, require_browser_write, require_student
from app.models import StudentProfile, User
from app.schemas.profile import ProfileUpdate, StudentProfileView
from app.services.accounts import commit_account
from app.services.rate_limit import RateLimit, enforce_rate_limits
from app.services.security import verify_password

router = APIRouter(prefix="/students", tags=["student profiles"])
Student = Annotated[User, Depends(require_student)]


def profile_for(db: Db, student: Student) -> StudentProfile:
    profile = db.get(StudentProfile, student.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Student profile was not found.")
    return profile


@router.get("/me", response_model=StudentProfileView)
def read_profile(db: Db, student: Student) -> StudentProfile:
    return profile_for(db, student)


@router.put("/me", response_model=StudentProfileView, dependencies=[Depends(require_browser_write), Depends(password_capacity)])
def update_profile(data: ProfileUpdate, request: Request, db: Db, student: Student) -> StudentProfile:
    if data.current_password is not None:
        enforce_rate_limits(request, RateLimit("email-change", str(student.id), 8))
    # Serialize saves for this account so email confirmation uses the latest address.
    user = db.execute(
        select(User).where(User.id == student.id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    profile = profile_for(db, user)
    if data.email != user.email:
        if data.current_password is None:
            raise HTTPException(status_code=400, detail="Enter your current password to change your email.")
        if not verify_password(data.current_password.get_secret_value(), user.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        user.email = data.email

    user.full_name = data.full_name
    for field, value in data.model_dump(exclude={"full_name", "email", "current_password"}).items():
        setattr(profile, field, value)
    profile.updated_at = func.now()
    commit_account(db)
    db.refresh(profile)
    return profile
