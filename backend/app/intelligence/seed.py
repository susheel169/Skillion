import argparse

from pydantic import TypeAdapter
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.assessment.models import Topic
from app.config import Settings
from app.db import make_engine, make_session_factory
from app.intelligence.models import CareerRole, RefreshQueue
from app.intelligence.policy import BANK, DEFAULT_ROLE, POLICY, RoleConfig
from app.intelligence.recommendations import RESOURCES


def read_roles() -> list[RoleConfig]:
    rows = TypeAdapter(list[RoleConfig]).validate_json((BANK / "roles.json").read_text(encoding="utf-8"))
    keys = {(row.slug, row.version) for row in rows}
    if len(keys) != len(rows) or len({row.slug for row in rows}) < 6 or not any(row.slug == DEFAULT_ROLE for row in rows):
        raise ValueError("Include the default role and at least six distinct, versioned roles.")
    return rows


def seed_roles(db: Session, rows: list[RoleConfig]) -> tuple[int, int]:
    db.execute(text("SELECT pg_advisory_xact_lock(2026120305)"))
    topics = set(db.scalars(select(Topic.slug)))
    required = {item.topic for role in rows for item in role.competencies}
    if not required <= topics or not required <= RESOURCES.keys():
        raise ValueError("Install the assessment question bank before adding mapped career competencies.")
    active = {(row.slug, row.version): row for row in db.scalars(select(CareerRole))}
    added = 0
    for item in rows:
        old = active.get((item.slug, item.version))
        if old is not None:
            if RoleConfig.model_validate(old.config) != item:
                raise ValueError(f"{item.slug} v{item.version} is already stored. Use a new role version.")
            continue
        db.add(CareerRole(slug=item.slug, version=item.version, config=item.model_dump(mode="json")))
        added += 1
    if added:
        db.execute(update(RefreshQueue).values(due_at=None, policy_key=None))
    return added, len(rows) - added


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and seed Skillion career role benchmarks.")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    try:
        rows = read_roles()
        if args.validate_only:
            print(f"Validated {len(rows)} career role configurations and {len(RESOURCES)} resources. Algorithm {POLICY.version}.")
            return
        engine = make_engine(Settings())
        try:
            with make_session_factory(engine).begin() as db:
                added, reused = seed_roles(db, rows)
        finally:
            engine.dispose()
        print(f"Career roles ready. Added {added}, reused {reused}.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
