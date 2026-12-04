import argparse
import json
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.assessment.models import AnswerOption, Question, Topic
from app.assessment.schemas import Category, Difficulty
from app.config import BACKEND_ROOT, Settings
from app.db import make_engine, make_session_factory

BANK_PATH = BACKEND_ROOT / "question_bank"


@dataclass(frozen=True)
class SeedQuestion:
    id: UUID
    category: Category
    topic: str
    topic_name: str
    difficulty: Difficulty
    prompt: str
    options: tuple[str, str, str, str]
    explanation: str


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def read_bank(directory: Path = BANK_PATH) -> list[SeedQuestion]:
    topics = json.loads((directory / "topics.json").read_text(encoding="utf-8"))
    rows: list[SeedQuestion] = []
    stems: set[str] = set()
    for category_name, definitions in topics.items():
        category = Category(category_name)
        for slug, name in definitions.items():
            difficulty = None
            path = directory / f"{slug}.txt"
            counts: Counter[Difficulty] = Counter()
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    difficulty = Difficulty(line[1:-1])
                    continue
                parts = [part.strip() for part in line.split("|")]
                if difficulty is None or len(parts) != 6 or not all(parts):
                    raise ValueError(f"{path.name}:{number}: expected a level and six nonempty fields.")
                prompt, correct, first, second, third, explanation = parts
                options = (correct, first, second, third)
                stem = normalized(prompt)
                if stem in stems or len(set(map(normalized, options))) != 4:
                    raise ValueError(f"{path.name}:{number}: duplicate prompt or answer options.")
                stems.add(stem)
                counts[difficulty] += 1
                rows.append(SeedQuestion(
                    id=uuid5(NAMESPACE_URL, f"skillion/bank/{slug}/{stem}"),
                    category=category, topic=slug, topic_name=name, difficulty=difficulty,
                    prompt=prompt, options=options, explanation=explanation,
                ))
            if any(counts[level] < 10 for level in Difficulty):
                raise ValueError(f"{path.name}: include at least 10 questions at each level.")
    if len(rows) < 260:
        raise ValueError("Include at least 260 questions.")
    return rows


def seed_bank(db: Session, rows: list[SeedQuestion]) -> tuple[int, int]:
    # Coordinate concurrent executions of the local administrative seed command.
    db.execute(text("SELECT pg_advisory_xact_lock(2026120203)"))
    topics = {topic.slug: topic for topic in db.scalars(select(Topic))}
    existing = {question.id: question for question in db.scalars(select(Question))}
    inserted = 0
    for row in rows:
        topic = topics.get(row.topic)
        if topic is None:
            topic = Topic(slug=row.topic, name=row.topic_name, category=row.category)
            topics[row.topic] = topic
            db.add(topic)
        elif (topic.name, topic.category) != (row.topic_name, row.category):
            raise ValueError(f"Conflicting metadata for topic {row.topic}.")

        question = existing.get(row.id)
        if question is not None:
            if (
                question.topic.slug, question.difficulty, question.prompt, question.correct_index,
                tuple(option.text for option in question.options), question.explanation,
            ) != (row.topic, row.difficulty, row.prompt, 0, row.options, row.explanation):
                raise ValueError(f"Existing content differs for {row.id}. Review the question before reseeding.")
            continue
        db.add(Question(
            id=row.id, topic=topic, difficulty=row.difficulty, prompt=row.prompt, correct_index=0,
            explanation=row.explanation,
            options=[AnswerOption(position=index, text=option) for index, option in enumerate(row.options)],
        ))
        inserted += 1
    return inserted, len(rows) - inserted


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and seed Skillion's original MCQ bank.")
    parser.add_argument("--validate-only", action="store_true", help="Verify the files without connecting to PostgreSQL.")
    args = parser.parse_args()
    try:
        rows = read_bank()
        if args.validate_only:
            print(f"Validated {len(rows)} unique questions across {len({row.topic for row in rows})} topics.")
            return
        engine = make_engine(Settings())
        try:
            with make_session_factory(engine).begin() as db:
                inserted, reused = seed_bank(db, rows)
        finally:
            engine.dispose()
        print(f"Question bank ready. Added {inserted}, reused {reused}.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
