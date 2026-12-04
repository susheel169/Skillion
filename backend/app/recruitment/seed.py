import argparse
import json
from collections import Counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import TypeAdapter
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.assessment.models import Question, Topic
from app.assessment.seed import normalized
from app.assessment.schemas import Difficulty
from app.config import BACKEND_ROOT, Settings
from app.db import make_engine, make_session_factory
from app.recruitment.models import InterviewQuestion, RecruitmentRound, RecruitmentTemplate
from app.recruitment.schemas import Category, Guidance, Template
from app.recruitment.workflow import template_view

BANK = BACKEND_ROOT / "recruitment_bank"
category_parser = TypeAdapter(Category)


def read_bank():
    templates = TypeAdapter(list[Template]).validate_json((BANK / "templates.json").read_text(encoding="utf-8"))
    if len(templates) < 6 or len({item.slug for item in templates}) != len(templates):
        raise ValueError("Supply at least six recruitment templates with distinct slugs.")
    questions = []
    stems: set[str] = set()
    for template in templates:
        counts: Counter[str] = Counter()
        path = BANK / f"{template.slug}.txt"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split("|")]
            if len(parts) != 8 or not all(parts):
                raise ValueError(f"{path.name}:{number}: eight nonempty fields are required.")
            category, difficulty, prompt, concepts, reference, rubric, mistake, improvement = parts
            if normalized(prompt) in stems:
                raise ValueError(f"{path.name}:{number}: duplicate interview prompt.")
            stems.add(normalized(prompt))
            category = category_parser.validate_python(category)
            guidance = Guidance(
                concepts=[part.strip() for part in concepts.split(";")], reference=reference,
                rubric=[part.strip() for part in rubric.split(";")], common_mistake=mistake, improvement=improvement,
            )
            if not all(guidance.concepts + guidance.rubric) or len(set(guidance.rubric)) != len(guidance.rubric):
                raise ValueError(f"{path.name}:{number}: rubric and concepts must be distinct and nonempty.")
            questions.append(dict(
                id=uuid5(NAMESPACE_URL, f"skillion/interview/{template.slug}/{normalized(prompt)}"),
                role=template.slug, prompt=prompt, category=category,
                difficulty=Difficulty(difficulty), guidance=guidance.model_dump(mode="json"),
            ))
            counts[category] += 1
        if counts.total() < 15 or len(counts) != 7 or min(counts.values()) < 2:
            raise ValueError(f"{path.name}: all seven interview categories need coverage and 15 prompts per role.")
    return templates, questions


def seed_bank(db: Session) -> tuple[int, int]:
    templates, rows = read_bank()
    db.execute(text("SELECT pg_advisory_xact_lock(2026120204)"))
    counts = {
        (category, slug, difficulty): count
        for category, slug, difficulty, count in db.execute(
            select(Topic.category, Topic.slug, Question.difficulty, func.count())
            .join(Question, Topic.id == Question.topic_id).group_by(Topic.category, Topic.slug, Question.difficulty)
        )
    }
    existing = {item.slug: item for item in db.scalars(select(RecruitmentTemplate))}
    added_templates = 0
    for item in templates:
        for round_ in item.rounds[:2]:
            for cell in round_.allocations:
                if counts.get((round_.kind, cell.topic, cell.difficulty), 0) < cell.count:
                    raise ValueError(f"Insufficient MCQs for {item.slug}: seed the Phase 3 assessment bank first.")
        old = existing.get(item.slug)
        if old is not None:
            if template_view(old) != item:
                raise ValueError(f"Stored template differs from {item.slug}. Existing configurations were preserved.")
            continue
        db.add(RecruitmentTemplate(
            slug=item.slug, title=item.title, role=item.role, description=item.description, difficulty=item.difficulty,
            rounds=[RecruitmentRound(position=i, config=row.model_dump(mode="json")) for i, row in enumerate(item.rounds, 1)],
        ))
        added_templates += 1

    existing_questions = {item.id: item for item in db.scalars(select(InterviewQuestion))}
    added_questions = 0
    for row in rows:
        old = existing_questions.get(row["id"])
        if old is not None:
            if any(getattr(old, key) != value for key, value in row.items()):
                raise ValueError(f"Stored interview question differs from {row['id']}. Existing data was preserved.")
            continue
        db.add(InterviewQuestion(**row))
        added_questions += 1
    return added_templates, added_questions


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and seed the Phase 4 recruitment catalogue.")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_only:
            templates, rows = read_bank()
            print(f"Validated {len(templates)} templates and {len(rows)} interview questions.")
            return
        engine = make_engine(Settings())
        try:
            with make_session_factory(engine).begin() as db:
                templates, questions = seed_bank(db)
        finally:
            engine.dispose()
        print(f"Added {templates} templates and {questions} interview questions. Existing seed rows were reused.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
