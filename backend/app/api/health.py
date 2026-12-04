from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import Db

router = APIRouter(tags=["health"])
SCHEMA_HEAD = "20261203_0005"


class HealthResponse(BaseModel):
    status: Literal["ok"]


def schema_is_current(connection: Connection) -> bool:
    revisions = connection.scalars(text("SELECT version_num FROM alembic_version")).all()
    return revisions == [SCHEMA_HEAD]


def role_is_restricted(connection: Connection) -> bool:
    return connection.scalar(text("""
        SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        FROM pg_roles WHERE rolname = current_user
    """)) is True


@router.get("/health", response_model=HealthResponse)
def check_health() -> HealthResponse:
    """Process liveness."""
    return HealthResponse(status="ok")


@router.get("/health/ready", response_model=HealthResponse)
def check_readiness(db: Db) -> HealthResponse:
    """Test database connectivity and the installed release revision without revealing database details."""
    try:
        if schema_is_current(db.connection()):
            return HealthResponse(status="ok")
    except SQLAlchemyError:
        pass
    raise HTTPException(503, "Service setup is incomplete or unavailable.")
