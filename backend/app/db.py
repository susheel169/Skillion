from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings


class Base(DeclarativeBase):
    pass


def make_engine(settings: Settings) -> Engine:
    connect_args = {"connect_timeout": 5, "options": "-c timezone=UTC", "sslmode": settings.db_sslmode}
    if settings.db_sslrootcert is not None:
        connect_args["sslrootcert"] = str(settings.db_sslrootcert)
    return create_engine(
        settings.database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
