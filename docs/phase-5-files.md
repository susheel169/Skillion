# Phase 5 file changes

The cumulative archive extends the Phase 4 project in place within a new release folder. These entries cover every file added or edited for Phase 5. The prior source code and catalogues are shipped alongside them.

## Backend and data

| Path | Change | Responsibility |
| --- | --- | --- |
| `backend/app/main.py` | Updated | Registers the intelligence router and Phase 5 API version. |
| `backend/app/db.py` | Updated | Sets UTC for PostgreSQL connections. |
| `backend/app/models/__init__.py` | Updated | Registers the new models in shared ORM metadata. |
| `backend/app/assessment/attempts.py` | Updated | Lets adaptive practice supply an idempotent attempt ID and store exposure metadata in the existing snapshots. |
| `backend/app/assessment/expiry.py` | Updated | Runs a bounded readiness sweep after assessment and recruitment expiry work. |
| `backend/app/assessment/schemas.py` | Updated | Adds the backwards-compatible repeated-question field. |
| `backend/app/assessment/scoring.py` | Updated | Returns the exposure field through the existing public question view. |
| `backend/app/intelligence/__init__.py` | Added | Defines the intelligence package. |
| `backend/app/intelligence/models.py` | Added | ORM models and integrity constraints for roles, refreshes, snapshots, plans and completions. |
| `backend/app/intelligence/policy.py` | Added | Validates and identifies versioned policy and role definitions. |
| `backend/app/intelligence/evidence.py` | Added | Reads, checks and deduplicates finalized question evidence and counts bank availability. |
| `backend/app/intelligence/scoring.py` | Added | Computes the weighted estimates, evidence gates, readiness, skill gaps and bands. |
| `backend/app/intelligence/schemas.py` | Added | Pydantic contracts for readiness, practice and learning tools. |
| `backend/app/intelligence/recommendations.py` | Added | Explains diagnostic, prerequisite, remediation and maintenance priorities and adaptive transitions. |
| `backend/app/intelligence/practice.py` | Added | Reuses the assessment engine to prefer unseen questions and mark repeats. |
| `backend/app/intelligence/planner.py` | Added | Maps recommendations to task types, study days and time budgets. |
| `backend/app/intelligence/plans.py` | Added | Persists revisions, verifies linked assessments and handles task updates. |
| `backend/app/intelligence/service.py` | Added | Coordinates scoped calculations, role selection, snapshots and history. |
| `backend/app/intelligence/seed.py` | Added | Validates and seeds immutable career role versions. |
| `backend/app/intelligence/routes.py` | Added | Provides protected career, evidence, practice and planner APIs. |
| `backend/app/intelligence/worker.py` | Added | Recalculates queued students in bounded, lock-protected transactions. |
| `backend/intelligence_bank/policy.json` | Added | Version 1.0.0 mathematics, evidence thresholds and progression parameters. |
| `backend/intelligence_bank/roles.json` | Added | Six distinct career benchmarks and their limitations. |
| `backend/intelligence_bank/resources.json` | Added | Topic summaries, exercises, prerequisites and reviewed learning references. |
| `backend/migrations/versions/20261203_0004_add_readiness_and_learning_plans.py` | Added | Adds Phase 5 tables and transactional refresh triggers. |

## Frontend

| Path | Change | Responsibility |
| --- | --- | --- |
| `frontend/src/App.tsx` | Updated | Integrates the student-only intelligence pages with the existing session router. |
| `frontend/src/navigation.ts` | Updated | Adds Career Alignment and activates the Phase 5 workspaces. |
| `frontend/src/main.tsx` | Updated | Loads the intelligence styles. |
| `frontend/src/intelligence.css` | Added | Styles responsive evidence, comparison, chart and planner components. |
| `frontend/src/api/intelligence.ts` | Added | Typed API client and response contracts. |
| `frontend/src/api/assessments.ts` | Updated | Types the new question exposure flag. |
| `frontend/src/features/assessments/AssessmentBuilder.tsx` | Updated | Opens optional practice links at the recommended topic and difficulty. |
| `frontend/src/features/assessments/AttemptPage.tsx` | Updated | Labels previously seen adaptive questions. |
| `frontend/src/features/assessments/shared.tsx` | Updated | Adds background refresh for active schedule changes. |
| `frontend/src/features/dashboard/Dashboard.tsx` | Updated | Renders real readiness, evidence, study progress and objective outcomes alongside the prior metrics. |
| `frontend/src/features/intelligence/HistoryChart.tsx` | Added | Displays version-matched readiness trends and accessible tabular history. |
| `frontend/src/features/intelligence/SkillGaps.tsx` | Added | Shows competency bars, topic filters, history, and recommendations. |
| `frontend/src/features/intelligence/CareerAlignment.tsx` | Added | Compares roles and manages the primary target. |
| `frontend/src/features/intelligence/LearningPlan.tsx` | Added | Configures study schedules, task completion and archived plans. |
| `frontend/src/features/intelligence/shared.tsx` | Added | Shared explanation, evidence labels, display formatting and practice links. |
| `frontend/src/features/recruitment/RecruitmentPage.tsx` | Updated | Passes linked template IDs into the catalogue. |
| `frontend/src/features/recruitment/Workspace.tsx` | Updated | Previews the recruitment template selected by a plan link. |

## Tests and documentation

| Path | Change | Responsibility |
| --- | --- | --- |
| `backend/tests/conftest.py` | Updated | Includes Phase 5 student data in disposable test isolation. |
| `backend/tests/intelligence_fixtures.py` | Added | Creates deterministic synthetic evidence through the real assessment scorer. |
| `backend/tests/intelligence_browser_data.py` | Added | Seeds browser learners only in the designated test database. |
| `backend/tests/test_intelligence_math.py` | Added | Verifies exact examples, coverage, precision, weighting, deduplication, progression and scheduling. |
| `backend/tests/test_intelligence.py` | Added | Verifies PostgreSQL evidence, API security, concurrent operations, version history and learning progress. |
| `backend/tests/test_intelligence_migration.py` | Added | Verifies an additive upgrade of a populated Phase 4 schema. |
| `frontend/e2e/intelligence.spec.ts` | Added | Tests actual Chromium interactions across different evidence levels, input methods and screen sizes. |
| `README.md` | Updated | Documents Windows backup, upgrade, configuration, startup, tests and troubleshooting. |
| `docs/phase-4-reference.md` | Added | Retains the previous release documentation, including recruitment workflow and testing. |
| `docs/phase-5-architecture.md` | Added | Documents data flow, API, ownership, schema and snapshot consistency. |
| `docs/phase-5-methodology.md` | Added | Documents formulas, worked examples, roles, limitations and an academic evaluation approach. |
| `docs/phase-5-files.md` | Added | This file inventory. |
