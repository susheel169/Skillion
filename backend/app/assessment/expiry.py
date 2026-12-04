import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.assessment.attempts import close_due_attempts
from app.recruitment.workflow import close_due_simulations
from app.intelligence.worker import sweep_readiness

logger = logging.getLogger(__name__)
EXPIRY_INTERVAL_SECONDS = 3


def sweep(factory: sessionmaker[Session]) -> int:
    with factory.begin() as db:
        ordinary = close_due_attempts(db)
    with factory.begin() as db:
        recruitment = close_due_simulations(db)
    sweep_readiness(factory)
    return ordinary + recruitment


async def expire_timed_attempts(factory: sessionmaker[Session], stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=EXPIRY_INTERVAL_SECONDS)
        except TimeoutError:
            try:
                await asyncio.to_thread(sweep, factory)
            except SQLAlchemyError:
                logger.exception("Could not complete the assessment and readiness sweep. The worker will retry.")
