from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.assessment.schemas import Difficulty, DifficultyFilter, Mode, QuestionCount, TopicSlug

AssessmentKind = Literal["diagnostic", "targeted_practice", "timed_practice"]
TaskKind = Literal[
    "diagnostic", "concept_revision", "targeted_practice", "timed_practice",
    "recruitment_prep", "interview_practice", "review_errors",
]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoleChoice(InputModel):
    role: TopicSlug


class RoleCard(BaseModel):
    slug: str
    title: str
    version: int
    rationale: str
    unmeasured: list[str]


class Tally(BaseModel):
    correct: int
    incorrect: int
    unanswered: int
    total: int


class TopicView(BaseModel):
    topic: str
    label: str
    counts: Tally
    proficiency: float | None
    weighted_accuracy: float | None
    latest_at: datetime | None
    sufficiency: Literal["none", "limited", "moderate", "stronger"]
    recency: Literal["none", "recent", "older"]
    difficulties: dict[Difficulty, Tally]
    difficulty_accuracy: dict[Difficulty, float | None]
    difficulty_diversity: int
    quality_notes: list[str]
    practice: int
    timed: int
    standalone: int
    recruitment: int
    repeated_exposures: int
    improved: int
    declined: int


class CompetencyView(BaseModel):
    topic: TopicView
    weight: float
    target: float
    core: bool
    critical: bool
    minimum_questions: int
    remaining: int
    eligible: bool
    gap: float | None
    priority: float | None
    attainment: float | None
    weighted_attainment: float | None
    contribution: float | None
    status: Literal["benchmark_met", "improvement", "significant_improvement", "insufficient", "not_assessed"]


class Readiness(BaseModel):
    role: RoleCard
    index: float | None
    coverage: float
    eligible_weight: float
    band: str | None
    eligible_questions: int
    missing_critical: list[str]
    gates: list[str]
    competencies: list[CompetencyView]
    calculated_at: datetime
    algorithm_version: str
    window_days: int
    half_life_days: int
    minimum_coverage: float
    minimum_role_questions: int
    difficulty_weights: dict[Difficulty, float]


class PracticeSpec(InputModel):
    topic: TopicSlug
    difficulty: DifficultyFilter
    count: QuestionCount = 10
    mode: Mode = "practice"


class AdaptiveStart(InputModel):
    request_id: UUID
    spec: PracticeSpec


class Resource(BaseModel):
    summary: str = Field(min_length=10)
    exercise: str = Field(min_length=10)
    title: str | None = None
    url: str | None = None
    prerequisites: list[TopicSlug] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_reference(self):
        if (self.title is None) != (self.url is None) or (self.url and not self.url.startswith("https://")):
            raise ValueError("Optional references need an HTTPS URL and label.")
        return self


class ReviewLink(BaseModel):
    attempt_id: UUID
    simulation_id: UUID | None = None
    round_position: int | None = None


class Recommendation(BaseModel):
    topic: str
    label: str
    kind: TaskKind
    priority: int
    objective: str
    reason: str
    criteria: str
    minutes: int
    practice: PracticeSpec | None = None
    available: int | None = None
    unseen: int | None = None
    resource: Resource | None = None
    review: ReviewLink | None = None
    simulation_template: str | None = None


class ObjectiveMetrics(BaseModel):
    rounds: int
    qualified: int
    rate: float | None
    timed_distinct: int
    timed_correct: int
    timed_score: float | None
    latest_score: float | None
    latest_cutoff: int | None
    latest_qualified: bool | None
    latest_simulation: UUID | None
    interview_submitted: int
    interview_self_reviewed: int


class Progress(BaseModel):
    manual: int = 0
    verified: int = 0
    pending: int = 0
    total: int = 0


class Overview(BaseModel):
    primary_role: str
    readiness: Readiness
    suggestions: list[Recommendation]
    assessed_topics: int
    excluded_attempts: int
    objective: ObjectiveMetrics
    progress: Progress


class TopicHistoryPoint(BaseModel):
    attempt_id: UUID
    completed_at: datetime
    source: str
    mode: str
    counts: Tally


class TopicDetail(BaseModel):
    estimate: TopicView
    history: list[TopicHistoryPoint]


class HistoryPoint(BaseModel):
    calculated_at: datetime
    coverage: float
    index: float | None


class ReadinessHistory(BaseModel):
    role: RoleCard
    algorithm_version: str
    policy_key: str
    points: list[HistoryPoint]


class CreatePlan(InputModel):
    request_id: UUID
    role: TopicSlug
    start_on: date | None = None
    minutes_per_day: int = Field(strict=True, ge=1, le=1440)
    duration_days: Literal[7, 14, 30]
    study_days: list[Annotated[int, Field(strict=True, ge=1, le=7)]] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def validate_days(self):
        if len(set(self.study_days)) != len(self.study_days):
            raise ValueError("Choose unique study days from Monday (1) to Sunday (7).")
        return self


class Reschedule(InputModel):
    scheduled_on: date


class TaskView(BaseModel):
    id: UUID
    scheduled_on: date
    minutes: int
    task: Recommendation
    completed_at: datetime | None
    completion: Literal["manual", "verified"] | None
    attempt_id: UUID | None


class PlanSummary(BaseModel):
    id: UUID
    role: RoleCard
    start_on: date
    end_on: date
    minutes_per_day: int
    duration_days: int
    study_days: list[int]
    archived_at: datetime | None
    progress: Progress


class PlanView(PlanSummary):
    tasks: list[TaskView]


class Plans(BaseModel):
    selected: PlanView | None
    history: list[PlanSummary]


class RoleList(BaseModel):
    primary_role: str
    roles: list[RoleCard]


class Alignment(BaseModel):
    readiness: Readiness
    suggestions: list[Recommendation]


class Comparison(BaseModel):
    primary_role: str
    roles: list[Alignment]
