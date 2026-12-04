from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import User, UserRole
from app.services.sessions import user_for_cookie


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def require_browser_write(
    settings: AppSettings,
    origin: Annotated[str | None, Header()] = None,
    x_skillion_request: Annotated[str | None, Header()] = None,
) -> None:
    if origin not in settings.allowed_origins or x_skillion_request != "1":
        raise HTTPException(status_code=403, detail="Request origin or security header is invalid.")


def current_user(request: Request, settings: AppSettings) -> User:
    with request.app.state.session_factory() as db:
        user = user_for_cookie(db, request, settings)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user


AuthenticatedUser = Annotated[User, Depends(current_user)]


def require_student(user: AuthenticatedUser) -> User:
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="This page requires a student account.")
    return user


def require_staff(user: AuthenticatedUser) -> User:
    if user.role not in (UserRole.FACULTY, UserRole.PLACEMENT_OFFICER):
        raise HTTPException(status_code=403, detail="This page requires a faculty or placement officer account.")
    return user


def password_capacity(request: Request) -> Iterator[None]:
    """Bound the number of simultaneous memory-intensive Argon2 requests per worker."""
    slots = request.app.state.password_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(503, "Sign-in services are busy. Try again shortly.", headers={"Retry-After": "3"})
    try:
        yield
    finally:
        slots.release()
