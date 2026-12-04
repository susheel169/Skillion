from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Category(StrEnum):
    APTITUDE = "aptitude"
    TECHNICAL = "technical"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


DifficultyFilter = Difficulty | Literal["mixed"]
Mode = Literal["practice", "timed"]
QuestionCount = Literal[10, 20, 30]
TopicSlug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")]
OptionIndex = Annotated[int, Field(strict=True, ge=0, le=3)]


class CreateAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category
    topic: TopicSlug | None = None
    difficulty: DifficultyFilter
    question_count: QuestionCount
    mode: Mode


class AnswerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_index: OptionIndex | None
    marked_for_review: StrictBool


class TopicAvailability(BaseModel):
    slug: str
    name: str
    category: Category
    counts: dict[Difficulty, int]


class ActiveAttempt(BaseModel):
    id: UUID
    title: str
    mode: Mode
    started_at: datetime
    deadline: datetime | None


class Catalog(BaseModel):
    topics: list[TopicAvailability]
    active: list[ActiveAttempt]
    seconds_per_question: int


class LockedQuestion(BaseModel):
    prompt: str
    options: list[str]
    explanation: str
    correct_index: OptionIndex
    seen_before: bool = False
    topic: str
    topic_name: str
    difficulty: Difficulty


class PublicQuestion(BaseModel):
    position: int
    prompt: str
    options: list[str]
    topic_name: str
    difficulty: Difficulty
    selected_index: OptionIndex | None
    marked_for_review: bool
    seen_before: bool = False


class ReviewedQuestion(PublicQuestion):
    correct_index: OptionIndex
    explanation: str


class AttemptInfo(ActiveAttempt):
    configuration: CreateAttempt
    topic_name: str | None
    completed_at: datetime | None


class AttemptView(AttemptInfo):
    questions: list[PublicQuestion]
    server_now: datetime


class Breakdown(BaseModel):
    key: str
    label: str
    total: int
    correct: int
    incorrect: int
    unanswered: int
    score: float


class ResultSummary(BaseModel):
    total: int
    correct: int
    incorrect: int
    unanswered: int
    score: float
    accuracy: float
    duration_seconds: int
    timed_out: bool


class AssessmentResult(ResultSummary):
    topics: list[Breakdown]
    difficulties: list[Breakdown]
    strengths: list[str]
    weaknesses: list[str]
    practice_topics: list[str]


class ResultView(AttemptInfo):
    result: AssessmentResult
    review: list[ReviewedQuestion]


class HistoryEntry(AttemptInfo):
    result: ResultSummary


class History(BaseModel):
    entries: list[HistoryEntry]
    count: int
    page: int
    page_size: int


class ScorePoint(BaseModel):
    day: str
    score: float


class DashboardMetrics(BaseModel):
    completed: int
    evaluated_topics: int
    average_score: float | None
    average_accuracy: float | None
    categories: dict[Category, int]
    recent: list[HistoryEntry]
    daily_scores: list[ScorePoint]
