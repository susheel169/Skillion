# Phase 5 architecture

React renders role readiness, topic evidence, learning progress and chart history through typed API contracts. FastAPI derives the learner from the existing PostgreSQL-backed session and calculates every numeric result server-side. The Phase 3 assessment attempt and Phase 4 simulation models remain the sources of scored evidence.

```mermaid
flowchart TD
    A["Finalized assessment snapshot"] --> C["Validate and normalize evidence"]
    B["Finalized objective round"] --> C
    C --> D["Latest response per question"]
    D --> E["Proficiency and evidence quality"]
    E --> F["Role benchmarks and readiness gates"]
    F --> G["Skill gaps and recommendations"]
    G --> H["Learning tasks and adaptive practice"]
    F --> I["Versioned readiness snapshots"]
```

## Schema and transactions

| Table | Purpose and integrity rule |
| --- | --- |
| `readiness_roles` | Immutable seed rows keyed by role slug and version. Validated config carries weights, targets, minimum evidence, limitations, and the corresponding recruitment template. |
| `readiness_target_roles` | One explicit target per student. A historical selection continues to resolve to the latest version of the same role, while snapshots retain the version they used. |
| `readiness_refresh_queue` | One refresh job per student, with a due time and the policy checksum last applied. |
| `readiness_snapshots` | Immutable calculation with target role version, policy hash, normalized evidence signature and UTC calculation time. A uniqueness constraint prevents duplicate snapshots of equal inputs. |
| `intelligence_learning_plans` | One active plan per student, enforced by a partial unique index. A revision archives the previous plan in the same transaction. |
| `intelligence_learning_tasks` | Ordered tasks tied to a plan. Scheduled date, preferred days and the daily budget are enforced on the server. An assessment attempt can verify at most one task. |
| `intelligence_task_completions` | One completion record per task, typed as manual or verified and stamped with the appropriate date. |

Upgrade `20261202_0003 → 20261203_0004` adds seven tables, indexes and foreign-key constraints in one migration. Two PostgreSQL triggers schedule refreshes after scored assessment finalization and a change to saved profile target roles. Existing scored accounts are queued once. Phase 4 assessment and recruitment rows, option snapshots, review flags, account sessions and reports are retained. Alembic can check that the ORM schema matches the database. Treat the private database backup as the rollback reference. The Alembic downgrade removes the new Phase 5 tables and their data.

## Automatic recalculation

1. Objective finalization writes a score and completion date through the shared assessment scorer. Phase 4 writes its round evaluation in the same transaction. The assessment trigger enqueues the student in that transaction, so rollbacks cannot leave phantom evidence.
2. The existing deadline worker runs a bounded readiness sweep after closing due assessments and simulations. It checks the policy checksum and due times and locks a student refresh row with `FOR UPDATE SKIP LOCKED`. A refresh calculates the currently selected role and schedules its next relevance change. Transient failures are retried.
3. Authenticated summary and history reads also refresh the primary role under the same lock. Setting an explicit target stores the preference and its calculation atomically. A profile target can supply the default before an explicit choice.
4. A role-specific snapshot changes with accepted evidence, policy or role version, or at evidence recency and expiry boundaries. Identical normalized inputs reuse the stored timestamp and result. Several rapid events can be combined into one snapshot. There is no back-dated reconstruction. After downtime, the worker calculates current evidence when it next runs.

A read takes the per-student lock across the evidence queries. A concurrent assessment completion must enqueue before committing, which keeps attempt and answer reads consistent. Assessment closure takes the assessment or simulation lock first. Readiness does not acquire those locks. Practice requests, plan writes, verified task linkage and manual completion use the per-student lock and database constraints. UUID start keys are namespaced by student. Repeating the same request returns the same plan or attempt. Changing the payload under the same request ID yields a conflict.

## API reference

All paths below are under `/api/v1/intelligence`. They require a student session. Writes require the existing allowed-origin check and `X-Skillion-Request` header. The application sends no-store responses for private API content.

| Method and path | Result |
| --- | --- |
| `GET /roles` | Latest benchmark configuration cards and primary role |
| `PUT /target-role` | Set the student's primary role and record its current calculation |
| `GET /summary?role=…` | Readiness, full topic breakdown, recommendations, objective preparation indicators and learning progress |
| `GET /explanation?role=…`, `GET /skill-gaps?role=…` | Formula metadata and the role's topic weights, estimates, eligibility, contributions and gap status |
| `GET /topics/{topic}` | Distinct counts and recent valid attempt-level topic evidence |
| `GET /comparison` | The six role comparisons and the recommendations for each |
| `GET /recommendations?role=…` | Ordered recommendations and available practice options |
| `GET /adaptive/{topic}`, `POST /adaptive/attempts` | Difficulty and availability guidance, then an idempotent practice launch |
| `GET /history?role=…&weeks=…` | Actual snapshots for the role and current policy fingerprint. Supported ranges are 4, 8 and 12 weeks. |
| `GET /learning-plans?plan_id=…`, `POST /learning-plans` | Retrieve the active or archived plan, or create a revised plan |
| `PUT /learning-tasks/{id}/schedule` | Move a pending active task to a permitted study date |
| `POST /learning-tasks/{id}/complete`, `POST /learning-tasks/{id}/start` | Record self-reported study or launch an assessment linked to a verification task |

Topic evidence returns counts, contexts and dates. It contains no question text, correct option index or explanation. Adaptive practice reuses the assessment engine's public question schema with one additional repeat flag. Answer keys remain in the existing finalized result endpoint. Student data is fetched using the authenticated account, with ownership checked on task, plan and result lookups. Faculty analytics retains the existing role guard.

## Data and dependencies

The only seed changes are a versioned role catalogue, a policy JSON file and a resource catalogue. A role seed validates stable topic IDs, weights, versions and resource links. Reusing a version with different content fails. Release a higher role version for a benchmark change and bump the policy version for formula or threshold changes. The policy fingerprint is used even if the displayed version is mistakenly reused. Historical snapshots retain the old configuration identity. Graphs group by exact role and policy version. The latest compatible history is shown; older versions remain available in the database for academic audit.

Plan completion checks the task's explicitly linked, owned, finalized assessment, question snapshot totals and configured mode, topic and question count. Ordinary practice can inform proficiency without completing a study task. A completed historical plan can still receive verification for an assessment linked before it was archived. The plan uses inclusive calendar dates and Monday–Sunday preferences. Each task is scheduled within the daily budget; a short study slot receives a manual concept task instead of a partial assessment.

The implementation uses the existing SQLAlchemy, Alembic, Pydantic, React, TypeScript, Recharts and Playwright stacks. It introduces no paid service or additional runtime package. Topic evidence queries are scoped by the student's completed attempts and date window. Exposure counts also check historical question IDs outside the scoring window so that a previously seen question stays identifiable to practice selection.
