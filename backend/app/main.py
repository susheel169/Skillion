import asyncio
from contextlib import asynccontextmanager
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.api import auth, faculty, health, profile
from app.api.production import api_headers, denied_request
from app.assessment import routes as assessments
from app.assessment.expiry import expire_timed_attempts
from app.recruitment import routes as recruitment
from app.intelligence import routes as intelligence
from app.institution import routes as institutional
from app.config import Settings
from app.db import make_engine, make_session_factory
from app.services.accounts import EmailAlreadyRegistered


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    engine = make_engine(config)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = asyncio.Event()
        worker = None
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                if config.production and (
                    not health.role_is_restricted(connection) or not health.schema_is_current(connection)
                ):
                    raise RuntimeError("Production needs a restricted database role and the release schema. Run migrations first.")
            worker = asyncio.create_task(expire_timed_attempts(session_factory, stop))
            yield
        finally:
            stop.set()
            if worker is not None:
                await worker
            engine.dispose()

    app = FastAPI(
        title="Skillion API", version="0.7.0", lifespan=lifespan,
        docs_url=None if config.production else "/docs",
        redoc_url=None if config.production else "/redoc",
        openapi_url=None if config.production else "/openapi.json",
    )
    app.state.settings = config
    app.state.session_factory = session_factory
    app.state.password_slots = BoundedSemaphore(config.password_workers)

    if not config.production:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.allowed_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Content-Type", "X-Skillion-Request"],
        )

    @app.middleware("http")
    async def protect_api_responses(request: Request, call_next):
        response = denied_request(request, config)
        if response is None:
            response = await call_next(request)
        if config.production or request.url.path.startswith("/api/"):
            response.headers.update(api_headers(request, config))
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's default error includes submitted input, which can contain passwords.
        details = [
            {"field": ".".join(str(part) for part in issue["loc"][1:]), "message": issue["msg"]}
            for issue in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": details})

    @app.exception_handler(EmailAlreadyRegistered)
    async def duplicate_email(_: Request, __: EmailAlreadyRegistered) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": "An account already uses this email address."})

    @app.exception_handler(OperationalError)
    async def database_unavailable(_: Request, __: OperationalError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "The database is unavailable. Try again shortly."})

    for router in (health.router, auth.router, profile.router, faculty.router, assessments.router, recruitment.router, intelligence.router, institutional.router):
        app.include_router(router, prefix="/api/v1")
    return app
