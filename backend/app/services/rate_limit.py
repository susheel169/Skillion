from datetime import datetime, timedelta
from hashlib import sha256
from math import ceil
from typing import NamedTuple

from fastapi import HTTPException, Request
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import AuthRateLimit

WINDOW = timedelta(minutes=15)
COUNTER = AuthRateLimit.__table__


class RateLimit(NamedTuple):
    scope: str
    identifier: str
    limit: int

    @property
    def key(self) -> str:
        return f"{self.scope}:{sha256(self.identifier.encode('utf-8')).hexdigest()}"


def consume_limit(db: Session, bucket: RateLimit, now: datetime) -> int | None:
    new_expiry = now + WINDOW
    expired = COUNTER.c.expires_at <= now
    statement = insert(COUNTER).values(key=bucket.key, hits=1, expires_at=new_expiry)
    accepted = db.scalar(
        statement.on_conflict_do_update(
            index_elements=[COUNTER.c.key],
            set_={
                "hits": case((expired, 1), else_=COUNTER.c.hits + 1),
                "expires_at": case((expired, new_expiry), else_=COUNTER.c.expires_at),
            },
            where=expired | (COUNTER.c.hits < bucket.limit),
        ).returning(COUNTER.c.hits)
    )
    if accepted is not None:
        return None
    expires_at = db.execute(select(COUNTER.c.expires_at).where(COUNTER.c.key == bucket.key)).scalar_one()
    return max(1, ceil((expires_at - now).total_seconds()))


def enforce_rate_limits(request: Request, *buckets: RateLimit) -> None:
    retry_after = None
    with request.app.state.session_factory.begin() as db:
        now = db.execute(select(func.now())).scalar_one()
        db.execute(delete(AuthRateLimit).where(AuthRateLimit.expires_at <= now))
        for bucket in buckets:
            retry_after = consume_limit(db, bucket, now)
            if retry_after is not None:
                break

    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"
