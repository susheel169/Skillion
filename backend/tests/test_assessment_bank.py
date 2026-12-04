from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from itertools import permutations
from math import comb
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assessment.models import AnswerOption, Question, Topic
from app.assessment.schemas import Difficulty
from app.assessment.seed import normalized, read_bank, seed_bank


def test_bank_coverage_and_uniqueness():
    bank = read_bank()
    assert len(bank) >= 260
    topics = {question.topic for question in bank}
    assert len(topics) == 13
    counts = Counter((question.topic, question.difficulty) for question in bank)
    assert all(counts[topic, level] >= 10 for topic in topics for level in Difficulty)
    assert len({question.id for question in bank}) == len({normalized(question.prompt) for question in bank}) == len(bank)
    assert all(len(set(question.options)) == 4 and len(question.explanation) > 25 for question in bank)
    assert len(list(Path(__file__).parents[1].joinpath("question_bank").glob("*.txt"))) == 13


def test_calculation_and_logic_keys():
    rows = read_bank()

    def key(prefix):
        matches = [row for row in rows if row.prompt.startswith(prefix)]
        assert len(matches) == 1, prefix
        return matches[0].options[0]

    assert key("A crate has five good") == str(Fraction(comb(3, 1) * comb(5, 2), comb(8, 3)))
    assert key("Find the smallest positive integer") == str(next(n for n in range(1, 200) if (n % 3, n % 5, n % 7) == (2, 3, 2)))
    assert key("An arithmetic sequence") == str(sum(7 + 4 * n for n in range(12)))
    assert key("Train A of length") == f"{(150 + 210) / ((54 + 36) / 3.6)} seconds"
    assert key("A game pays") == f"₹{sum([0, 0, 0, 12, 12, 60]) // 6}"
    assert key("In a paired survey") == "7:4"
    assert Fraction(95 - 60, 80 - 60) == Fraction(7, 4)
    assert key("Two cohorts of 40") == str((70 * 120 - (75 * 40 + 65 * 60)) // 20)
    assert key("Morning transactions") == str(Fraction(255 - 180, 300 - 180))
    assert key("What is the result of 17 // 5") == str(17 // 5)
    assert key("What is printed by print(-7") == f"{-7 // 3} {-7 % 3}"
    assert key("What is the result of {True:") == f'"{{}}"'.format({True: "a", 1: "b"}[True])
    schedules = [
        order for order in permutations("HJKLMN")
        if order[0] == "M" and order[3] == "H" and order[2] == "J"
        and order.index("K") == order.index("L") + 1 and order.index("N") > 3
    ]
    assert not schedules
    assert key("Six events are all distinct") == "No schedule satisfies all the clues."
    assert key("How many total IPv4 addresses") == str(2 ** (32 - 27))
    assert key("For a 100 Mb/s path") == f"{100_000_000 * 40 // 1000 // 8:,} bytes"
    assert key("A link carries 1500-byte") == f"{1500 - 20 - 20} bytes"


def test_quantitative_and_data_answer_keys_against_calculations():
    from math import gcd, lcm

    bank = read_bank()
    checks = {
        "A lab stocks 450": str(450 * 18 // 100),
        "A shirt marked": f"₹{800 - 800 * 15 // 100}",
        "A class splits 72": str(72 * 5 // 9),
        "What is the greatest common divisor": str(gcd(42, 66)),
        "A student solves 48": str(48 * 15 // 40),
        "Find the simple interest": f"₹{2500 * 6 * 2 // 100}",
        "What is the mean of 9": str(sum([9, 12, 16, 23]) // 4),
        "If 3x": str((20 + 7) // 3),
        "How many minutes are in": str(int(Decimal("2.35") * 60)),
        "Two reminder lights": f"{lcm(14, 21)} seconds",
        "A 12-litre solution": f"{int(12 * Decimal('0.25') / Decimal('0.15') - 12)} litres",
        "An item receives successive": f"{100 - 80 * 85 // 100}%",
        "A cyclist travels 18": f"{36 / (18 / 12 + 18 / 18)} km/h",
        "An item sells at": f"{(960 - 750) * 100 // 750}%",
        "How many three-letter codes": str(len([code for code in permutations("ABCDE", 3) if code[0] in "AE"])),
        "What is the balance after": f"₹{int(4000 * Decimal('1.05') ** 2):,}",
        "A bag holds 6 green": str(Fraction(5, 6 + 5 + 4)),
        "What remainder does 7": str(pow(7, 4, 5)),
        "The mean of five distinct": str(5 * 42 - 4 * 46),
        "A plan uses a": f"{(4 * 250 // 100) * (6 * 250 // 100)} m²",
        "A 40-litre container": f"{40 * (3 / 4) ** 2} litres",
        "A can finish a task": str(int((1 - 6 * (Fraction(1, 12) + Fraction(1, 18))) * 18)),
        "Two savings plans": f"₹{int(8000 * (Decimal('1.1') ** 3 - Decimal('1.3')))}",
        "A shop must keep": f"₹{int(1080 / Decimal('1.08') / Decimal('0.80')):,}",
        "A right triangle": f"{(9 * 12) // (9 + 12 + 15)} cm",
        "A chart lists 11 Java": str(sum([11, 15, 9])),
        "A report shows 42": str(60 - 42),
        "A pie chart assigns": str(200 // 4),
        "Readings at 9 am": f"{21 - 16}°C",
        "A table lists 64": str(Fraction(48, 64)),
        "A chart with an axis": f"{int(7.5 * 1000):,}",
        "A survey allows one choice": str(33 - 27),
        "Production rises from": f"{(195 - 150) * 100 // 150}%",
        "Average daily sales": str(sum([230, 280, 330]) // 3),
        "A pie chart allocates": str(250 * 72 // 360),
        "Three stores sell": f"{55 * 100 // sum([20, 25, 55])}%",
        "The recorded waiting times": f"{sum(sorted([8, 5, 23, 12, 6, 14])[2:4]) // 2} minutes",
        "A ticket table reports": f"{(16 + 22) / (24 + 16 + 18 + 22):.1%}",
        "A store's average order": f"₹{(240 * 50 + 360 * 25) // 75}",
        "A survey's positive share": f"{60 - 48} percentage points",
        "An index was 200": str(int(200 * Decimal("0.85") * Decimal("1.20"))),
        "A drive sent": str(int(1200 * Decimal("0.30") * Decimal("0.40") * Decimal("0.25"))),
        "An inventory chart lists": f"{(6000 * .20 + 6000 * .35) / 12000:.1%}",
        "A report shows 65": str(65 + 35 - 80),
        "An accuracy rate of 96%": f"{next(n for n in range(200) if (Decimal(n) / 2).quantize(Decimal('1'), rounding=ROUND_HALF_UP) == 96)} correct",
    }
    for prefix, expected in checks.items():
        matches = [row for row in bank if row.prompt.startswith(prefix)]
        assert len(matches) == 1, prefix
        assert matches[0].options[0] == expected, prefix


def test_seed_reuses_existing_rows(engine):
    bank = read_bank()
    with Session(engine) as db, db.begin():
        first = seed_bank(db, bank)
    with Session(engine) as db, db.begin():
        second = seed_bank(db, bank)
        assert sum(first) == len(bank)
        assert second == (0, len(bank))
        assert db.scalar(select(func.count()).select_from(Question)) == len(bank)
        assert db.scalar(select(func.count()).select_from(AnswerOption)) == len(bank) * 4
        assert db.scalar(select(func.count()).select_from(Topic)) == 13
