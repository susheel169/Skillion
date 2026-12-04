"""Shared, privacy-controlled institutional reports."""

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from statistics import mean, median
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select

from app.assessment.attempts import database_now
from app.assessment.models import Topic
from app.institution.access import audit, describe, require_cohort
from app.institution.models import Cohort, Institution, Membership, Publication
from app.intelligence import service
from app.intelligence.evidence import extract_many, latest_distinct
from app.intelligence.models import CareerRole, LearningPlan, LearningTask, TargetRole, TaskCompletion
from app.intelligence.policy import DEFAULT_ROLE, POLICY, POLICY_KEY
from app.intelligence.scoring import estimates, evaluate
from app.models import StudentProfile, User
from app.recruitment.models import RecruitmentTemplate, RoundAttempt, Simulation


def ratio(n, d):
    return round(100 * n / d, 2) if d else None


def protected_partition(parts, minimum):
    """Zero cells can be shown only when every nonempty complementary cell is large enough."""
    return sum(parts) >= minimum and all(n == 0 or n >= minimum for n in parts)


def readiness_stats(decisions):
    scores = [float(row.index) for row in decisions if row.index is not None]
    return dict(eligible=len(scores), unavailable=len(decisions) - len(scores),
                mean=round(mean(scores), 2) if scores else None,
                median=round(median(scores), 2) if scores else None)


def role_assignments(db, ids, available):
    aliases = {label.casefold(): role for role in available.values() for label in (role.config.title, *role.config.aliases)}
    profiles = dict(db.execute(select(StudentProfile.user_id, StudentProfile.target_job_roles)
                              .where(StudentProfile.user_id.in_(ids))).all())
    explicit = dict(db.execute(select(TargetRole.user_id, CareerRole.slug)
                               .join(CareerRole, CareerRole.id == TargetRole.role_id)
                               .where(TargetRole.user_id.in_(ids))).all())
    return {identifier: available.get(explicit.get(identifier)) or next(
        (aliases[label.strip().casefold()] for label in profiles.get(identifier, []) if label.strip().casefold() in aliases),
        available[DEFAULT_ROLE],
    ) for identifier in ids}


def roster_key(minimum, assignments):
    return sha256(repr((minimum, sorted(str(item) for item in assignments))).encode()).hexdigest()


def scoped_members(db, cohort_id):
    return db.execute(select(Membership.id, Membership.user_id)
                      .join(User, User.id == Membership.user_id)
                      .where(Membership.cohort_id == cohort_id, Membership.revoked_at.is_(None), User.role == "student")
                      .order_by(Membership.id).limit(2001)).all()


def period_bounds(period, now):
    if period is None:
        period = now.date().replace(day=1)
    if period.day != 1 or period > now.date():
        raise HTTPException(422, "Select the first day of a current or past UTC month.")
    end = date(period.year + (period.month == 12), period.month % 12 + 1, 1)
    start_at = datetime.combine(period, time.min, tzinfo=timezone.utc)
    end_at = min(now, datetime.combine(end, time.min, tzinfo=timezone.utc))
    return start_at, end_at


def report(db, staff, cohort_id, period):
    cohort = require_cohort(db, staff, cohort_id)
    now = database_now(db)
    start, end = period_bounds(period, now)
    roster = scoped_members(db, cohort.id)
    minimum = db.get(Institution, cohort.institution_id).privacy_minimum
    header = dict(cohort_id=str(cohort.id), period=start.date().isoformat(), through=end.isoformat(),
                  algorithm=POLICY.version, minimum=minimum, rows=[], priorities=[])
    if len(roster) > 2000:
        return {**header, "state": "capacity"}
    key = roster_key(minimum, (row.id for row in roster))
    publication = db.get(Publication, (cohort.id, start.date()))
    if publication is not None:
        if publication.roster_key != key:
            return {**header, "state": "roster_changed"}
        return publication.data
    if not roster:
        return {**header, "state": "empty"}
    if len(roster) < minimum:
        return {**header, "state": "suppressed"}
    # No retrospective release is generated for a prior month using today's roster or role preferences.
    return {**header, "state": "unpublished"}


def publish(db, staff, cohort_id, period):
    require_cohort(db, staff, cohort_id)
    db.get(Cohort, cohort_id, with_for_update=True)
    state = report(db, staff, cohort_id, period)
    if state["state"] != "unpublished":
        return state
    now = database_now(db)
    start, end = period_bounds(period, now.replace(minute=0, second=0, microsecond=0))
    if start.date() != now.date().replace(day=1):
        return state
    roster = scoped_members(db, cohort_id)
    minimum = state["minimum"]
    key = roster_key(minimum, (row.id for row in roster))
    payload = aggregate(db, [row.user_id for row in roster], start, end, minimum)
    state.update(payload, through=end.isoformat(), state="published")
    db.add(Publication(cohort_id=cohort_id, period=start.date(), roster_key=key, policy_key=POLICY_KEY,
                       captured_at=end, data=state))
    audit(db, "cohort_publish", cohort_id, actor=staff.id, cohort=cohort_id, period=state["period"])
    return state


def aggregate(db, ids, start, end, minimum):
    from app.institution.recommendations import priorities

    # Half-open reporting period. The earlier 90-day lookback is solely for Phase 5 readiness.
    cutoff = end - timedelta(microseconds=1)
    evidence = extract_many(db, ids, cutoff, POLICY)
    available = service.roles(db)
    if DEFAULT_ROLE not in available:
        raise HTTPException(503, "Seed the career profiles before publishing a report.")
    names = service.topic_names(db)
    topics = {row.slug: row.category for row in db.scalars(select(Topic))}
    assignments = role_assignments(db, ids, available)
    role_groups = defaultdict(list)
    estimates_by_student = {}
    for identifier in ids:
        samples = estimates(evidence[identifier].events, names, cutoff, POLICY)
        estimates_by_student[identifier] = samples
        role = assignments[identifier].config
        role_groups[role.slug].append((role, evaluate(role, samples, POLICY)))

    sims = db.execute(select(Simulation.id, Simulation.user_id, Simulation.status, Simulation.finished_at,
                             RecruitmentTemplate.slug, RoundAttempt.position, RoundAttempt.started_at)
                      .select_from(Simulation)
                      .join(RecruitmentTemplate, RecruitmentTemplate.id == Simulation.template_id)
                      .join(RoundAttempt, RoundAttempt.simulation_id == Simulation.id)
                      .where(Simulation.user_id.in_(ids), RoundAttempt.started_at < end,
                             (RoundAttempt.started_at >= start) | (RoundAttempt.finished_at >= start) | (Simulation.finished_at >= start))
                      ).all()
    started = {r.id: r.user_id for r in sims if r.position == 1 and start <= r.started_at < end}
    completed = {r.user_id for r in sims if r.status == "completed" and r.finished_at and start <= r.finished_at < end}
    completed_runs = {r.id for r in sims if r.status == "completed" and r.finished_at and start <= r.finished_at < end}
    template_names = {r.id: r.slug for r in sims}
    scored_attempts = {r.attempt_id: r for grade in evidence.values() for r in grade.objective_rounds}
    missing_topics = defaultdict(dict)
    for identifier, grade in evidence.items():
        for attempt in grade.events:
            stage = scored_attempts.get(attempt.attempt_id)
            if stage and not stage.qualified and start <= stage.completed_at < end and attempt.outcome != "correct":
                key = template_names.get(stage.simulation_id, "older-run"), stage.position, attempt.topic, attempt.outcome
                missing_topics[key][identifier] = missing_topics[key].get(identifier, 0) + 1
    rounds = defaultdict(list)
    standalone = defaultdict(dict)
    for identifier, results in evidence.items():
        for row in results.objective_rounds:
            if start <= row.completed_at < end:
                rounds[(template_names.get(row.simulation_id, "older-run"), row.position)].append((identifier, row))
        attempts = defaultdict(list)
        for event in results.events:
            if event.source == "standalone" and start <= event.completed_at < end:
                attempts[event.attempt_id].append(event)
        standalone[identifier] = attempts

    plans = set(db.scalars(select(LearningPlan.user_id)
                           .where(LearningPlan.user_id.in_(ids), LearningPlan.created_at < end,
                                  (LearningPlan.archived_at.is_(None)) | (LearningPlan.archived_at >= start))))
    task_rows = db.execute(select(LearningPlan.user_id, TaskCompletion.source, func.count())
                           .select_from(TaskCompletion).join(LearningTask, LearningTask.id == TaskCompletion.task_id)
                           .join(LearningPlan, LearningPlan.id == LearningTask.plan_id)
                           .where(LearningPlan.user_id.in_(ids), TaskCompletion.completed_at >= start,
                                  TaskCompletion.completed_at < end).group_by(LearningPlan.user_id, TaskCompletion.source)).all()
    assessed = {u for u, attempts in standalone.items() if attempts}
    contributors = {u for u, data in evidence.items() if data.events}
    enough = sum(decision.index is not None for group in role_groups.values() for _, decision in group)
    participants = set(started.values())
    active = assessed | participants | completed | {u for batch in rounds.values() for u, _ in batch} | {r.user_id for r in task_rows}
    rows = []

    def metric(section, group, label, value, denominator, definition, unit="count", category=None, role=None, version=None,
               template=None, sufficiency=None):
        rows.append(dict(section=section, group=group, metric=label, value=value, denominator=denominator,
                         definition=definition, unit=unit, category=category, role=role, version=version, template=template,
                         sufficiency=sufficiency))

    def share(section, group, label, count, total, definition, **fields):
        visible = protected_partition((count, total - count), minimum)
        metric(section, group, label, ratio(count, total) if visible else None,
               total if visible else None, definition, "percent", **fields)

    metric("overview", "Cohort", "Verified enrollment", len(ids), None, "Active memberships at publication.")
    for label, count, definition in (
        ("Active students", len(active), "Members with finalized assessments, recruitment or logged plan work in the reporting period."),
        ("Assessment participation", len(assessed), "Members with at least one valid scored standalone assessment in the reporting period divided by enrollment."),
        ("Recruitment participation", len(participants), "Members who opened objective round one during the period divided by enrollment."),
        ("Simulation completion", len(completed), "Members who finished recruitment practice during the period divided by enrollment."),
        ("Scored evidence", len(contributors), "Members with valid distinct question evidence in the readiness window divided by enrollment."),
        ("Readiness available", enough, "Members meeting all Phase 5 evidence gates divided by enrollment."),
        ("Needs more diagnostic evidence", len(ids) - enough, "Members with unavailable readiness divided by enrollment."),
        ("Learning plan participation", len(plans), "Members with a plan overlapping the reporting period divided by enrollment."),
        ("Verified learning activity", len({row.user_id for row in task_rows if row.source == "verified"}), "Members with an assessment-verified learning task completion during the period divided by enrollment."),
        ("Self-reported learning activity", len({row.user_id for row in task_rows if row.source == "manual"}), "Members with a self-reported task completion during the period divided by enrollment."),
    ):
        share("overview", "Cohort", label, count, len(ids), definition)
    if protected_partition((len(assessed), len(ids) - len(assessed)), minimum):
        metric("overview", "Cohort", "Assessment completions", sum(map(len, standalone.values())),
               len(assessed), "Number of scored standalone assessments. Denominator is unique participating students.")
        scores = [100 * sum(e.outcome == "correct" for e in events) / len(events)
                  for attempts in standalone.values() for events in attempts.values()]
        metric("overview", "Cohort", "Average standalone score", round(mean(scores), 2) if scores else None,
               len(scores) or None, "Mean score across valid standalone attempts, including unanswered items.", "percent")

    for label, count, users in (
        ("Simulations started", len(started), participants),
        ("Simulations completed", len(completed_runs), completed),
    ):
        if protected_partition((len(users), len(ids) - len(users)), minimum):
            metric("overview", "Cohort", label, count, len(users), "Simulation count. Denominator is distinct participating students.")
    category_attempts = {
        category: {u: [group for group in groups.values() if topics[group[0].topic] == category]
                   for u, groups in standalone.items()}
        for category in ("aptitude", "technical")
    }
    if all(protected_partition((sum(bool(series) for series in cell.values()),
                                len(ids) - sum(bool(series) for series in cell.values())), minimum)
           for cell in category_attempts.values()):
        for category, cell in category_attempts.items():
            contributors_at_level = sum(bool(series) for series in cell.values())
            if protected_partition((contributors_at_level, len(ids) - contributors_at_level), minimum):
                metric("overview", category.title(), "Assessment completions",
                       sum(map(len, cell.values())), contributors_at_level,
                       "Scored standalone assessments in this category. Sample is contributing learners.", category=category)
    coverage = Counter("0%" if decision.coverage == 0 else "Above 0% to below 70%" if decision.coverage < 70 else "70% or above"
                       for group in role_groups.values() for _, decision in group)
    if protected_partition(list(coverage.values()), minimum):
        for label in ("0%", "Above 0% to below 70%", "70% or above"):
            metric("readiness", "Evidence coverage", label, coverage[label], len(ids), "Weighted eligible topic coverage, grouped by coverage range.")
    if protected_partition([len(group) for group in role_groups.values()], minimum):
        for slug, group in role_groups.items():
            config = group[0][0]
            decisions = [row for _, row in group]
            fields = dict(role=slug, version=config.version)
            stats = readiness_stats(decisions)
            if protected_partition((stats["eligible"], stats["unavailable"]), minimum):
                for label, value in (("Mean readiness", stats["mean"]), ("Median readiness", stats["median"])):
                    metric("readiness", config.title, label, value, stats["eligible"],
                           "Only eligible indices with the same role and algorithm versions.", "index", sufficiency="sufficient", **fields)
                metric("readiness", config.title, "Insufficient evidence", stats["unavailable"], len(group),
                       "Learners whose index is unavailable. Excluded from the index averages.", sufficiency="insufficient", **fields)
                bands = Counter(row.band for row in decisions if row.band)
                if protected_partition(list(bands.values()), minimum):
                    for band in POLICY.bands:
                        metric("readiness", config.title, band.label, bands[band.label], stats["eligible"],
                               "Internal preparation band for eligible indices.", sufficiency="sufficient", **fields)

            for requirement in config.competencies:
                slug_topic = requirement.topic
                gap_rows = [next(g for g in row.gaps if g.requirement.topic == slug_topic) for row in decisions]
                groups = Counter(g.status for g in gap_rows)
                insufficient = groups["not_assessed"] + groups["insufficient"]
                sufficient = len(group) - insufficient
                detail = dict(role=slug, version=config.version, category=topics[slug_topic])
                if not protected_partition((sufficient, insufficient), minimum):
                    continue
                label = names[slug_topic]
                metric("topics", label, "Sufficient topic evidence", sufficient, len(group), "Distinct question minimum for this role competency.", **detail)
                metric("topics", label, "Needs diagnostics", insufficient, len(group), "Missing or limited evidence, without an inferred performance deficit.", **detail)
                if sufficient:
                    measured = [float(g.estimate.proficiency) for g in gap_rows if g.remaining == 0]
                    metric("topics", label, "Median proficiency", round(median(measured), 2), sufficient,
                           f"Phase 5 weighted proficiency. Role target {requirement.target:g}%.", "percent", **detail)
                    if protected_partition([groups[key] for key in ("benchmark_met", "improvement", "significant_improvement")], minimum):
                        for key, name in (("benchmark_met", "Benchmark met"), ("improvement", "Improvement recommended"),
                                          ("significant_improvement", "Significant gap")):
                            metric("topics", label, name, groups[key], sufficient, "Student count against this role target.", **detail)

    for topic, label in names.items():
        for level in POLICY.difficulty_weights:
            values = [sample[topic].by_level[level] for sample in estimates_by_student.values()
                      if sample[topic].difficulties[level].total >= POLICY.adaptive_minimum]
            if len(values) >= minimum:
                metric("difficulty", label, f"{level.title()} weighted accuracy", round(float(mean(values)) * 100, 2), len(values),
                       "Mean of learner-level difficulty accuracy estimates with at least five distinct questions each.", "percent", category=topics[topic])

    attempted = defaultdict(list)
    for r in sims:
        if r.position <= 2 and start <= r.started_at < end:
            attempted[r.slug, r.position].append(r.user_id)
    for (template, position), users in sorted(attempted.items()):
        if protected_partition((len(set(users)), len(ids) - len(set(users))), minimum):
            metric("recruitment", f"{template} · {'aptitude' if position == 1 else 'technical'}",
                   "Objective rounds opened", len(users), len(set(users)), "Opened rounds including unscored starts. Sample is unique learners.",
                   template=template)
    for (template, position), batch in sorted(rounds.items()):
        students = {}
        for identifier, row in sorted(batch, key=lambda item: (item[1].completed_at, item[1].attempt_id.int)):
            students[identifier] = row
        unique_qualified = sum(row.qualified for row in students.values())
        if not protected_partition((unique_qualified, len(students) - unique_qualified), minimum):
            continue
        successful_students = {u for u, row in batch if row.qualified}
        failed_students = {u for u, row in batch if not row.qualified}
        title = f"{template} · {'aptitude' if position == 1 else 'technical'}"
        metric("recruitment", title, "Latest round qualification", ratio(unique_qualified, len(students)), len(students),
               "Each student contributes only their latest evaluated round within the template and stage.", "percent", template=template)
        if len(successful_students) in range(1, minimum) or len(failed_students) in range(1, minimum):
            continue
        qualified = sum(row.qualified for _, row in batch)
        metric("recruitment", title, "Attempt qualification", ratio(qualified, len(batch)), len(batch),
               "Qualified objective results divided by evaluated rounds. Repeat attempts are included.", "percent", template=template)
        metric("recruitment", title, "Eliminations", len(batch) - qualified, len(batch),
               "Scored objective attempts below their simulated cutoff.", template=template)
        metric("recruitment", title, "Qualified objective attempts", qualified, len(batch),
               "Number meeting the simulated cutoff. Includes repeat attempts.", template=template)
        elapsed = [row.duration_seconds for _, row in batch if row.duration_seconds is not None]
        if elapsed:
            metric("recruitment", title, "Median time used", round(median(elapsed), 1), len(elapsed),
                   "Elapsed time from round start to valid scored finalization.", "seconds", template=template)
        failed = [row for _, row in batch if not row.qualified]
        if failed:
            metric("recruitment", title, "Median cutoff shortfall", round(median(r.cutoff - r.score for r in failed), 2),
                   len(failed), "Median simulated cutoff less achieved score among failed rounds.", "points", template=template)

        for (matching_template, stage, topic, outcome), by_student in sorted(missing_topics.items()):
            if (matching_template, stage) != (template, position):
                continue
            if protected_partition((len(by_student), len(failed_students) - len(by_student)), minimum):
                metric("recruitment", names[topic], f"{outcome.title()} questions in {title}", sum(by_student.values()),
                       len(by_student), "Item outcomes in evaluated eliminations. Sample is distinct learners with this outcome.",
                       category=topics[topic], template=template)

    trend = defaultdict(dict)
    for identifier, attempts in standalone.items():
        for events in attempts.values():
            week = (events[0].completed_at.date() - start.date()).days // 7 + 1
            trend[week][identifier] = trend[week].get(identifier, 0) + 1
    # A fully visible time partition is required before showing component counts next to monthly totals.
    if len(trend) > 1 and all(len(cell) >= minimum for cell in trend.values()):
        for week, cell in sorted(trend.items()):
            metric("trends", f"Days {(week - 1) * 7 + 1}–{week * 7}", "Assessment completions", sum(cell.values()),
                   len(cell), "Standalone scored attempts grouped into seven-day slices of the chosen reporting month.")
    return {"rows": rows, "priorities": priorities(rows, minimum, names)}


def institution_overview(db, staff, institution_id, period):
    scopes = [row for row in describe(db, staff) if row["institution_id"] == institution_id]
    if not scopes:
        raise HTTPException(404, "Institution is unavailable in your authorized scope.")
    ids = [row["id"] for row in scopes]
    start, end = period_bounds(period, database_now(db))
    minimum = db.get(Institution, institution_id).privacy_minimum
    members = defaultdict(list)
    for cohort, identifier in db.execute(
        select(Membership.cohort_id, Membership.id).join(User, User.id == Membership.user_id)
        .where(Membership.cohort_id.in_(ids), Membership.revoked_at.is_(None), User.role == "student")
    ):
        members[cohort].append(identifier)
    publications = {row.cohort_id: row for row in db.scalars(
        select(Publication).where(Publication.cohort_id.in_(ids), Publication.period == start.date())
    )}
    results = []
    for scope in scopes:
        cohort = scope["id"]
        released = publications.get(cohort)
        roster = members[cohort]
        if released and released.roster_key == roster_key(minimum, roster):
            metrics = {m["metric"]: m for m in released.data["rows"] if m["section"] == "overview"}
            results.append(dict(**scope, state="published", through=released.data["through"], metrics=metrics))
        else:
            state = "roster_changed" if released else "empty" if not roster else "suppressed" if len(roster) < minimum else "unpublished"
            results.append(dict(**scope, state=state, through=None, metrics={}))
    return dict(period=start.date(), cohorts=results)
