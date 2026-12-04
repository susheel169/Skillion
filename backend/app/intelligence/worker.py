import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.assessment.attempts import database_now
from app.intelligence import plans, service
from app.intelligence.models import RefreshQueue
from app.intelligence.policy import DEFAULT_ROLE, POLICY_KEY

logger = logging.getLogger(__name__)
BATCH_SIZE = 12


def sweep_readiness(factory: sessionmaker[Session]) -> int:
    with factory() as db:
        now = database_now(db)
        pending = db.scalars(select(RefreshQueue.user_id).where(service.due_users(now))
                             .order_by(RefreshQueue.due_at.nulls_first(), RefreshQueue.user_id)
                             .limit(BATCH_SIZE)).all()
    updated = 0
    for user_id in pending:
        try:
            with factory.begin() as db:
                now = database_now(db)
                queue = db.scalar(select(RefreshQueue)
                                  .where(RefreshQueue.user_id == user_id, service.due_users(now))
                                  .with_for_update(skip_locked=True))
                if queue is None:
                    continue
                available = service.roles(db)
                if DEFAULT_ROLE not in available:
                    queue.policy_key = POLICY_KEY
                    queue.due_at = now + timedelta(seconds=60)
                    continue
                role = service.primary_role(db, user_id, available)
                context = service.load_context(db, user_id, now)
                service.record_snapshot(db, user_id, role, context.assess(role), context)
                service.update_schedule(queue, context, role)
                plans.reconcile(db, user_id)
            updated += 1
        except (SQLAlchemyError, ValueError) as error:
            logger.warning("Readiness refresh deferred after %s.", type(error).__name__)
            with factory.begin() as db:
                now = database_now(db)
                queue = db.scalar(select(RefreshQueue)
                                  .where(RefreshQueue.user_id == user_id, service.due_users(now))
                                  .with_for_update(skip_locked=True))
                if queue is not None:
                    queue.policy_key = POLICY_KEY
                    queue.due_at = now + timedelta(seconds=60)
    return updated
