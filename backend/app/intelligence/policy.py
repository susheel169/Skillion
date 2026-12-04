from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from json import dumps

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.assessment.schemas import Difficulty, TopicSlug
from app.config import BACKEND_ROOT

BANK = BACKEND_ROOT / "intelligence_bank"
LEVELS = tuple(Difficulty)
DEFAULT_ROLE = "it-services"


class Band(BaseModel):
    minimum: Decimal = Field(ge=0, le=100)
    label: str = Field(min_length=1, max_length=100)


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    window_days: int = Field(ge=1, le=365)
    half_life_days: int = Field(ge=1, le=365)
    recent_days: int = Field(ge=1, le=365)
    difficulty_weights: dict[Difficulty, Decimal]
    moderate_questions: int = Field(ge=1)
    stronger_questions: int = Field(ge=2)
    minimum_topic_questions: int = Field(ge=10)
    minimum_role_questions: int = Field(ge=30)
    minimum_coverage: Decimal = Field(ge=70, le=100)
    significant_gap_ratio: Decimal = Field(gt=0, le=1)
    adaptive_minimum: int = Field(ge=1)
    adaptive_lower: Decimal = Field(ge=0, le=1)
    adaptive_higher: Decimal = Field(ge=0, le=1)
    bands: list[Band] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_relationships(self):
        if set(self.difficulty_weights) != set(LEVELS) or any(
            not weight.is_finite() or weight <= 0 for weight in self.difficulty_weights.values()
        ):
            raise ValueError("Each difficulty needs a positive finite weight.")
        if not self.adaptive_lower < self.adaptive_higher:
            raise ValueError("Adaptive thresholds must be in ascending order.")
        if self.recent_days > self.window_days or self.moderate_questions >= self.stronger_questions:
            raise ValueError("Check the evidence thresholds and windows.")
        bounds = [band.minimum for band in self.bands]
        if bounds != sorted(set(bounds)) or bounds[0] != 0:
            raise ValueError("Bands must use unique ascending bounds starting at zero.")
        return self


class Competency(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: TopicSlug
    weight: Decimal = Field(ge=0, le=1)
    target: Decimal = Field(gt=0, le=100)
    core: bool
    critical: bool = False
    minimum_questions: int = Field(default=10, ge=10)

    @model_validator(mode="after")
    def validate_critical(self):
        if self.critical and (not self.core or self.weight == 0):
            raise ValueError("A critical topic needs a positive weight and must be core.")
        return self


class RoleConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: TopicSlug
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=100)
    rationale: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    simulation_template: str
    competencies: list[Competency] = Field(min_length=1)
    unmeasured: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_weights(self):
        topics = [row.topic for row in self.competencies]
        if len(set(topics)) != len(topics) or sum(Fraction(row.weight) for row in self.competencies) != 1:
            raise ValueError("Competencies must be unique and their decimal weights must sum exactly to 1.")
        return self


POLICY = Policy.model_validate_json((BANK / "policy.json").read_text(encoding="utf-8"))
POLICY_KEY = sha256(dumps(POLICY.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
