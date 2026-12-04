import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select

from app.api.dependencies import AppSettings, AuthenticatedUser, Db, password_capacity, require_browser_write
from app.models import User, UserRole
from app.schemas.user import LoginRequest, RegistrationRequest, UserView
from app.services.accounts import create_account
from app.services.rate_limit import RateLimit, client_address, enforce_rate_limits
from app.services.security import hash_password, password_hasher, verify_password
from app.services.sessions import revoke_cookie_session, start_session

router = APIRouter(prefix="/auth", tags=["authentication"])
write_guard = [Depends(require_browser_write)]
dummy_password_hash = hash_password(secrets.token_urlsafe(32))


@router.post("/register", response_model=UserView, status_code=201, dependencies=[*write_guard, Depends(password_capacity)])
def register(data: RegistrationRequest, request: Request, db: Db) -> User:
    enforce_rate_limits(request, RateLimit("register-ip", client_address(request), 8))
    return create_account(db, data, UserRole.STUDENT)


@router.post("/login", response_model=UserView, dependencies=[*write_guard, Depends(password_capacity)])
def login(data: LoginRequest, request: Request, response: Response, db: Db, settings: AppSettings) -> User:
    enforce_rate_limits(
        request,
        RateLimit("login-ip", client_address(request), 30),
        RateLimit("login-account", data.email, 8),
    )
    user = db.scalar(select(User).where(User.email == data.email))
    password = data.password.get_secret_value()
    matches = verify_password(password, user.password_hash if user else dummy_password_hash)
    if user is None or not matches:
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    start_session(db, user, request, response, settings)
    return user


@router.get("/me", response_model=UserView)
def get_current_user(user: AuthenticatedUser) -> User:
    return user


@router.post("/logout", status_code=204, dependencies=write_guard)
def logout(request: Request, response: Response, db: Db, settings: AppSettings) -> None:
    revoke_cookie_session(db, request, settings)
    db.commit()
    response.delete_cookie(settings.cookie_name, path="/", httponly=True, secure=settings.cookie_secure, samesite="strict")
