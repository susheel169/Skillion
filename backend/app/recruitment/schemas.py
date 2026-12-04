from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.assessment.schemas import Breakdown, Difficulty, HistoryEntry, TopicSlug

Status = Literal["not_started", "in_progress", "qualified", "eliminated", "awaiting_self_review", "completed", "abandoned"]
Kind = Literal["aptitude", "technical", "interview"]
Category = Literal["technical", "programming", "hr", "behavioral", "situational", "project", "communication"]
Rating = Literal["covered", "partial", "missing"]
TERMINAL = {"eliminated", "completed", "abandoned"}


class Allocation(BaseModel):
    topic: TopicSlug
    difficulty: Difficulty
    count: int = Field(ge=1, le=10)


class RoundConfig(BaseModel):
    kind: Kind
    title: str
    count: int = Field(ge=1, le=30)
    minutes: int = Field(ge=1, le=120)
    cutoff: int | None = Field(ge=1, le=100)
    criteria: str
    allocations: list[Allocation] = Field(default_factory=list)
    interview_categories: list[Category] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_distribution(self):
        if self.kind == "interview":
            if self.cutoff is not None or self.allocations or self.count != len(set(self.interview_categories)):
                raise ValueError("Interview needs distinct categories and has no cutoff.")
        elif (
            self.cutoff is None or self.interview_categories or self.count not in (10, 20, 30)
            or sum(row.count for row in self.allocations) != self.count
            or len({(row.topic, row.difficulty) for row in self.allocations}) != len(self.allocations)
        ):
            raise ValueError("Objective allocations must be distinct and sum to the question count.")
        return self


class Template(BaseModel):
    slug: TopicSlug
    title: str
    role: str
    description: str
    difficulty: Difficulty
    technical_topics: list[str]
    rounds: list[RoundConfig]

    @model_validator(mode="after")
    def validate_round_order(self):
        if [row.kind for row in self.rounds] != ["aptitude", "technical", "interview"]:
            raise ValueError("Templates require aptitude, technical and interview in that order.")
        if set(self.technical_topics) != {cell.topic for cell in self.rounds[1].allocations}:
            raise ValueError("Technical topics must match the technical allocation.")
        return self


class Guidance(BaseModel):
    concepts: list[str] = Field(min_length=2)
    reference: str = Field(min_length=35)
    rubric: list[str] = Field(min_length=2, max_length=3)
    common_mistake: str = Field(min_length=10)
    improvement: str = Field(min_length=10)


class DraftAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: Annotated[str, Field(max_length=4000)]

    @model_validator(mode="after")
    def clean(self):
        self.answer = self.answer.strip()
        if "\x00" in self.answer:
            raise ValueError("The response contains an unsupported character.")
        return self


class ReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: int = Field(strict=True, ge=1, le=30)
    ratings: list[Rating] = Field(min_length=2, max_length=3)


class SelfReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ReviewItem] = Field(max_length=30)


class StartSimulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: TopicSlug
    request_id: UUID


class InterviewPrompt(BaseModel):
    position: int
    prompt: str
    category: Category
    difficulty: Difficulty
    answer: str
    words: int
    guidance: Guidance | None = None
    ratings: list[Rating] | None = None


class InterviewView(BaseModel):
    prompts: list[InterviewPrompt]
    deadline: datetime
    server_now: datetime
    submitted: bool
    reviewed: bool
    review_available: bool


class RoundView(BaseModel):
    position: int
    assessment_id: UUID | None
    started_at: datetime
    deadline: datetime
    finished_at: datetime | None
    qualified: bool | None
    score: float | None
    cancelled: bool


class Summary(BaseModel):
    id: UUID
    title: str
    role: str
    status: Status
    started_at: datetime
    finished_at: datetime | None
    attempted: int
    qualified: int


class SimulationView(Summary):
    template: Template
    rounds: list[RoundView]


class TopicEvidence(BaseModel):
    key: str
    label: str
    correct: int
    incorrect: int
    unanswered: int
    total: int
    accuracy: float | None
    score: float
    evidence: Literal["insufficient", "strong", "revision", "mixed"]


class RevisionQuestion(BaseModel):
    position: int
    topic: str
    prompt: str
    outcome: Literal["incorrect", "unanswered"]


class Failure(BaseModel):
    position: int
    score: float
    cutoff: int
    shortfall: float
    time_seconds: int
    available_seconds: int
    timed_out: bool
    correct: int
    incorrect: int
    unanswered: int
    topics: list[TopicEvidence]
    difficulties: list[Breakdown]
    revisions: list[RevisionQuestion]


class ObjectiveReport(BaseModel):
    position: int
    title: str
    cutoff: int
    qualified: bool
    assessment: HistoryEntry


class InterviewReport(BaseModel):
    submitted: bool = False
    reviewed: bool = False
    answered: int = 0
    expected: int = 0
    timed_out: bool = False
    self_ratings: dict[Rating, int] | None = None


class Report(BaseModel):
    summary: Summary
    template: Template
    objective_rounds: list[ObjectiveReport]
    failure: Failure | None
    interview: InterviewReport
    topics: list[TopicEvidence]
    priority_topics: list[TopicEvidence]
    elapsed_seconds: int


class History(BaseModel):
    entries: list[Summary]
    count: int
    page: int
    page_size: int


class Dashboard(BaseModel):
    attempted: int
    completed: int
    objective_qualified: int
    recent: list[Summary]
