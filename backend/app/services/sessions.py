from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import LoginSession, User
from app.services.security import new_session_token, session_digest


def revoke_cookie_session(db: Session, request: Request, settings: Settings) -> None:
    digest = session_digest(request.cookies.get(settings.cookie_name))
    if digest is not None:
        db.execute(delete(LoginSession).where(LoginSession.token_digest == digest))


def start_session(
    db: Session, user: User, request: Request, response: Response, settings: Settings
) -> None:
    token = new_session_token()
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= func.now()))
    revoke_cookie_session(db, request, settings)
    db.add(
        LoginSession(
            token_digest=session_digest(token),
            user_id=user.id,
            expires_at=func.now() + timedelta(minutes=settings.session_minutes),
        )
    )
    db.commit()
    response.set_cookie(
        settings.cookie_name,
        token,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def user_for_cookie(db: Session, request: Request, settings: Settings) -> User | None:
    digest = session_digest(request.cookies.get(settings.cookie_name))
    if digest is None:
        return None
    return db.scalar(
        select(User)
        .join(LoginSession)
        .where(LoginSession.token_digest == digest, LoginSession.expires_at > func.now())
    )
