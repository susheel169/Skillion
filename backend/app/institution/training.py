from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from statistics import mean
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.assessment.attempts import database_now
from app.assessment.models import AssessmentAttempt, Question, Topic
from app.assessment.schemas import DifficultyFilter, TopicSlug
from app.institution.access import audit, require_cohort
from app.institution.analytics import protected_partition, ratio
from app.institution.models import Cohort, Initiative, Institution, Membership, TrainingAssignment
from app.intelligence import evidence, practice
from app.intelligence.policy import POLICY
from app.intelligence.schemas import PracticeSpec
from app.intelligence.scoring import weighted_accuracy
from app.models import User

OBJECTIVE = {"diagnostic", "practice", "timed"}
TRANSITIONS = {
    "draft": {"published", "cancelled"}, "published": {"completed", "cancelled"},
    "completed": {"archived"}, "cancelled": {"archived"}, "archived": set(),
}


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    topic: TopicSlug
    kind: Literal["diagnostic", "practice", "timed", "workshop", "mock_prep"]
    difficulty: DifficultyFilter
    starts: date
    due: date
    minutes: int = Field(strict=True, ge=5, le=480)

    @model_validator(mode="after")
    def dates(self):
        if not self.starts <= self.due <= self.starts + timedelta(days=89) or not 2000 <= self.starts.year <= 2100:
            raise ValueError("Choose a date range of 1–90 days between 2000 and 2100.")
        if self.kind == "timed" and self.minutes < 13:
            raise ValueError("A timed activity needs at least 13 minutes.")
        return self


class Transition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["published", "completed", "cancelled", "archived"]


def check_config(db, config):
    topic = db.scalar(select(Topic).where(Topic.slug == config.topic))
    if topic is None:
        raise HTTPException(422, "Select an installed assessment topic.")
    query = select(Question.id).where(Question.topic_id == topic.id)
    if config.difficulty != "mixed":
        query = query.where(Question.difficulty == config.difficulty)
    if config.kind in OBJECTIVE and len(db.scalars(query.limit(10)).all()) < 10:
        raise HTTPException(422, "This activity requires 10 available questions.")


def create(db, staff, cohort_id, config):
    require_cohort(db, staff, cohort_id, "training")
    check_config(db, config)
    row = Initiative(cohort_id=cohort_id, creator_id=staff.id, **config.model_dump())
    db.add(row)
    db.flush()
    return row


def owned(db, staff, cohort_id, identifier):
    require_cohort(db, staff, cohort_id, "training")
    row = db.scalar(select(Initiative).where(Initiative.id == identifier, Initiative.cohort_id == cohort_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Training initiative was not found.")
    return row


def update(db, row, config):
    if row.status != "draft":
        raise HTTPException(409, "Only a draft can be edited.")
    check_config(db, config)
    for key, value in config.model_dump().items():
        setattr(row, key, value)
    db.flush()


def assign(db, staff, row):
    cohort = db.get(Cohort, row.cohort_id, with_for_update=True)
    members = db.scalars(select(Membership.id).join(User, User.id == Membership.user_id)
                         .where(Membership.cohort_id == cohort.id, Membership.revoked_at.is_(None), User.role == "student")).all()
    for offset in range(0, len(members), 500):
        statement = pg_insert(TrainingAssignment).values([
            dict(initiative_id=row.id, membership_id=member) for member in members[offset:offset + 500]
        ]).on_conflict_do_nothing(index_elements=[TrainingAssignment.initiative_id, TrainingAssignment.membership_id])
        db.execute(statement)
    audit(db, "training_assign", row.id, actor=staff.id, cohort=row.cohort_id)


def transition(db, staff, row, state):
    if state == row.status:
        return
    if state not in TRANSITIONS[row.status]:
        raise HTTPException(409, "This training status change is unavailable.")
    if state == "published":
        if row.due < database_now(db).date():
            raise HTTPException(409, "Choose a due date that has not passed.")
        row.published_at = database_now(db)
        assign(db, staff, row)
    if state in {"completed", "cancelled"}:
        row.closed_at = database_now(db)
    row.status = state
    audit(db, f"training_{state}", row.id, actor=staff.id, cohort=row.cohort_id)
    db.flush()


def student_rows(db, user, recent=40):
    return db.execute(select(Initiative, TrainingAssignment, AssessmentAttempt)
                      .select_from(TrainingAssignment).join(Initiative, Initiative.id == TrainingAssignment.initiative_id)
                      .join(Membership, Membership.id == TrainingAssignment.membership_id)
                      .outerjoin(AssessmentAttempt, AssessmentAttempt.id == TrainingAssignment.attempt_id)
                      .where(Membership.user_id == user.id, Membership.revoked_at.is_(None),
                             Initiative.cohort_id == Membership.cohort_id, Initiative.published_at.is_not(None))
                      .order_by(Initiative.due.desc(), Initiative.id).limit(recent)).all()


def student_action(db, user, assignment, action):
    match = db.execute(select(Initiative, TrainingAssignment)
                       .select_from(TrainingAssignment).join(Initiative, Initiative.id == TrainingAssignment.initiative_id)
                       .join(Membership, Membership.id == TrainingAssignment.membership_id)
                       .where(TrainingAssignment.id == assignment, Membership.user_id == user.id,
                              Membership.revoked_at.is_(None), Initiative.cohort_id == Membership.cohort_id,
                              Initiative.published_at.is_not(None)).with_for_update(of=(Initiative, TrainingAssignment))).one_or_none()
    if not match:
        raise HTTPException(404, "Assigned activity was not found.")
    row, link = match
    now = database_now(db)
    if action == "complete" and link.manual_at is not None:
        return row, link, None
    if action == "start" and link.attempt_id is not None:
        return row, link, db.get(AssessmentAttempt, link.attempt_id)
    if row.status != "published" or not row.starts <= now.date() <= row.due:
        raise HTTPException(409, "This activity is outside its published study window.")
    if action == "complete" and row.kind not in OBJECTIVE:
        link.manual_at = now
        audit(db, "training_manual", row.id, actor=user.id, cohort=row.cohort_id)
        return row, link, None
    if action != "start" or row.kind not in OBJECTIVE:
        raise HTTPException(409, "Use the participation method for this activity.")
    attempt = practice.start(db, user.id, PracticeSpec(topic=row.topic, difficulty=row.difficulty, count=10,
                                                       mode="timed" if row.kind == "timed" else "practice"), link.id)
    link.attempt_id = attempt.id
    return row, link, attempt


def view(row):
    return {field: getattr(row, field) for field in (
        "id", "cohort_id", "title", "description", "topic", "kind", "difficulty", "starts", "due", "minutes",
        "status", "published_at", "closed_at", "created_at", "updated_at", "creator_id",
    )}


def completion(row, link, attempt):
    if link.manual_at is not None:
        return "self_reported", None
    if attempt is None:
        return "assigned", None
    grade = evidence.valid_grade(attempt.result)
    if (grade and attempt.completed_at and link.assigned_at <= attempt.started_at <= attempt.completed_at
            and row.starts <= attempt.completed_at.date() <= row.due and attempt.purpose == "standalone"
            and (row.closed_at is None or attempt.completed_at <= row.closed_at)):
        return "verified", grade.score
    return "started", None


def participation(db, row, minimum):
    cohort = db.get(Cohort, row.cohort_id)
    links = db.execute(select(TrainingAssignment, AssessmentAttempt)
                       .outerjoin(AssessmentAttempt, AssessmentAttempt.id == TrainingAssignment.attempt_id)
                       .where(TrainingAssignment.initiative_id == row.id)).all()
    counts = Counter(completion(row, link, attempt)[0] for link, attempt in links)
    result = dict(state="suppressed", assigned=None, started=None, verified=None, self_reported=None, completion_rate=None)
    if protected_partition(list(counts.values()), minimum if minimum else db.get(Institution, cohort.institution_id).privacy_minimum):
        result.update(state="available", assigned=len(links), started=counts["started"] + counts["verified"],
                      verified=counts["verified"], self_reported=counts["self_reported"],
                      completion_rate=ratio(counts["verified"] + counts["self_reported"], len(links)))
    return result


def before_after(db, row, minimum):
    no = dict(state="insufficient", sample=None)
    start = datetime.combine(row.starts, time.min, timezone.utc)
    end = datetime.combine(row.due + timedelta(days=1), time.min, timezone.utc)
    span = end - start
    followup = end + span
    if row.status not in {"completed", "archived"} or span.days > 30 or database_now(db) < followup:
        return no
    ids = list(db.scalars(select(Membership.user_id).join(TrainingAssignment, TrainingAssignment.membership_id == Membership.id)
                          .where(TrainingAssignment.initiative_id == row.id, Membership.revoked_at.is_(None)).limit(2001)))
    if len(ids) < minimum or len(ids) > 2000:
        return no
    data = evidence.extract_many(db, ids, followup, POLICY)
    pairs = []
    for student in ids:
        entries = [e for e in data[student].events if e.topic == row.topic and e.source == "standalone"]
        before = list(evidence.latest_distinct(item for item in entries if start - span <= item.completed_at < start).values())
        after = list(evidence.latest_distinct(item for item in entries if end <= item.completed_at < followup).values())
        if len(before) < 10 or {e.question_id for e in before} & {e.question_id for e in after}:
            continue
        b = Counter(e.difficulty for e in before)
        if b != Counter(e.difficulty for e in after) or len({e.mode for e in before + after}) != 1:
            continue
        pairs.append((float(weighted_accuracy(before, POLICY)), float(weighted_accuracy(after, POLICY)), sum(b.values())))
    if not protected_partition((len(pairs), len(ids) - len(pairs)), minimum):
        return no
    return dict(state="descriptive", sample=len(pairs), before=round(mean(p[0] for p in pairs) * 100, 2),
                after=round(mean(p[1] for p in pairs) * 100, 2),
                questions=sum(p[2] for p in pairs), algorithm=POLICY.version, baseline=(start - span).date(),
                training_start=row.starts, training_end=row.due, followup_end=followup.date())
