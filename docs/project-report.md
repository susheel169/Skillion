# Skillion · Technical project report

**Placement Readiness Intelligence Platform** · B.Tech Computer Science and Engineering

## Overview and objectives

Skillion links objective assessment evidence to role-specific placement preparation. It collects responses, explains proficiency and readiness, recommends practice, and helps educators organize training. Students may use it independently or through a verified cohort. The project includes 390 MCQs across 13 topics and three difficulties, six mock recruitment templates, 90 written interview prompts and six career profiles.

Students can complete numerous mock tests without knowing which relevant topics they covered, whether their scores use new questions, or what to work on next. Instructors may have a roster without consistent evidence of participation. The objectives are to collect reproducible evidence, account for its coverage and limits, connect gaps to actionable practice, support educator-led interventions and control exposure of cohort data.

| Dimension | Existing separate-tool workflow | Skillion workflow |
| --- | --- | --- |
| Practice | Review independent quizzes and spreadsheets | Persist drafts, results, explanations and history for each student |
| Feedback | Interpret a raw test percentage | Separate assessment results, proficiency, evidence coverage and role readiness |
| Study planning | Maintain a disconnected task list | Link diagnostics, exercises and practice to a persistent schedule |
| Cohort intervention | Collect records manually and circulate ad hoc totals | Publish scoped cohort metrics, apply suppression and track training |
| Interview practice | Keep unstructured notes | Separate written responses, reference rubrics and self-review |

The scope is student preparation and staff support. Live interviews, executable coding, hiring decisions and predictive modeling are outside that scope. The workflow comparison is a description of the problem and proposed implementation.

## System architecture

```mermaid
flowchart TD
    UI["React and TypeScript UI"] -->|JSON and session cookie| API["FastAPI"]
    API --> Guards["Session, role and scope checks"]
    Guards --> Services["Domain services"]
    Services -->|SQLAlchemy and psycopg| Database["PostgreSQL 18"]
    Maintenance["Alembic and administration CLI"] --> Database
```

Vite builds the React application. Lucide provides interface icons and Recharts visualizes available data. Pydantic parses API requests and SQLAlchemy manages queries and transactions. PostgreSQL enforces foreign keys, uniqueness, ownership relationships and transactional updates. Alembic owns schema versions. On Windows the development servers use loopback HTTP. In production, Caddy serves the static build and proxies the API on the same HTTPS origin. [Deployment architecture](deployment.md)

| Module | Responsibility |
| --- | --- |
| Accounts and profiles | Student signup, trusted staff provisioning, session lifecycle, editable profile |
| Assessments | Configuration, question selection, deadlines, saved answers, scoring and review |
| Mock recruitment | Objective qualification, timed written interview, self-review and elimination evidence |
| Student intelligence | Evidence filtering, role comparison, proficiency, readiness history and recommendations |
| Learning plans | Study schedule, rescheduling, plan history and verified or manual completion |
| Institution | Scope grants, protected cohort publications, support summaries, training and audit |

## Database design

UUIDs identify domain rows. Foreign keys enforce links between users, attempts, submissions, profiles, memberships and scopes. Unique or partial unique indexes protect active memberships, grants and idempotent requests. Each attempt snapshots its selected questions, option order and keys. Row locks serialize competing writes such as attempt submission and rounds. Each institutional publication has a fixed reporting cut and a roster check.

```mermaid
erDiagram
    USER ||--o| STUDENT_PROFILE : has
    USER ||--o{ LOGIN_SESSION : authenticates
    USER ||--o{ ASSESSMENT_ATTEMPT : owns
    ASSESSMENT_ATTEMPT ||--|{ ATTEMPT_QUESTION : snapshots
    ATTEMPT_QUESTION ||--o| SUBMITTED_ANSWER : receives
    BANK_QUESTION ||--o{ ATTEMPT_QUESTION : supplies
```

```mermaid
erDiagram
    INSTITUTION ||--o{ COHORT : defines
    COHORT ||--o{ MEMBERSHIP : enrolls
    USER ||--o{ MEMBERSHIP : joins
    COHORT ||--o{ INITIATIVE : schedules
    INITIATIVE ||--o{ ASSIGNMENT : assigns
    MEMBERSHIP ||--o{ ASSIGNMENT : receives
```

A cohort also links a department and graduation year. A student can have at most one active membership. Faculty grants reference a cohort, placement officer grants reference an institution, and training assignments can link an assessment attempt. A readiness snapshot links a student and a versioned career profile. An objective recruitment round links a simulation and an assessment attempt. [ORM source](../backend/app/) · [Alembic revisions](../backend/migrations/versions/)

## Authentication and authorization

Argon2id hashes passwords. Successful login sends a cryptographically random session token in an HttpOnly cookie and stores only its SHA-256 digest with an expiry in PostgreSQL. Logout deletes the session and clears the cookie. Database-backed request throttles and a per-worker capacity limit protect login and registration. The production cookie additionally uses Secure, SameSite=Strict and the `__Host-` prefix.

Public registration creates only students. Trusted operators provision staff and separately create current grants. Student APIs constrain object IDs to the authenticated owner. Staff APIs recheck active grants for aggregate, named-student and training access. State-changing browser requests present an exact configured Origin and an application header. API inputs are validated and query parameters are bound. Public landing pages contain no private preparation records. [Deployment security](deployment.md#operations-and-security)

## Assessment and recruitment methodology

Students select topic, difficulty, available question count and mode. The server samples without replacement and snapshots option order. Active attempts show prompts and options. The server reveals answer keys and explanations only in authorized finalized review. Timed mode uses a server deadline and automatically finalizes overdue attempts. Transactional submission is idempotent.

For a finalized attempt, let `C` be correct answers, `I` incorrect answers, `U` unanswered questions and `N = C + I + U`.

```text
Score (%)    = 100 × C / N
Accuracy (%) = 100 × C / (C + I) if at least one question was answered
```

Accuracy displays zero when the student answered no questions. For example, 6 correct, 2 incorrect and 2 unanswered out of 10 gives 60% score and 75% accuracy. There is no negative marking. Each result also provides topic and difficulty breakdowns.

A simulated template progresses through aptitude, technical assessment and a written interview as configured. Passing each objective cutoff unlocks the next round. A failed round records the score, simulated cutoff, shortfall, time, observed mistakes and revision links. Limited samples receive an evidence notice. The written interview saves responses, then exposes a rubric for self-review. Written practice and self-review appear separately from objective qualification. [Recruitment methodology](phase-4-reference.md)

## Explainable readiness

Readiness describes objective preparation against the competencies of one selected benchmark profile. Evidence comes from finalized standalone assessments and validated objective recruitment rounds. Self-reported abilities, profile attributes, written answers and manual tasks supply no numeric proficiency evidence.

```mermaid
flowchart TD
    Responses["Finalized objective responses"] --> Window["Validate and apply evidence window"]
    Window --> Distinct["Keep latest valid response per question"]
    Distinct --> Topic["Compute weighted topic proficiency"]
    Topic --> Gates{"Role evidence gates met?"}
    Gates -->|Yes| Index["Report readiness and coverage"]
    Gates -->|No| Missing["Report missing evidence"]
    Index --> Practice["Recommend and schedule practice"]
    Missing --> Practice
```

The policy uses the latest valid response per stable question ID in the inclusive 90-day window. A correct answer has `c = 1` and an incorrect or finalized unanswered question has `c = 0`. Let `a` be fractional days of age, `d` difficulty, `pⱼ` proficiency, `tⱼ` target and `wⱼ` role weight.

```text
difficulty(Easy, Medium, Hard) = (1, 1.25, 1.5)
response weight = difficulty(d) × 2^(-a/60)
topic proficiency = 100 × sum(response weight × c) / sum(response weight)

attainmentⱼ = min(pⱼ / tⱼ, 1)
evidence coverage = 100 × sum(eligible wⱼ) / sum(all role wⱼ)
role readiness = 100 × sum(eligible wⱼ × attainmentⱼ) / sum(eligible wⱼ)
gap priority = wⱼ × max(tⱼ − pⱼ, 0) / tⱼ for an eligible topic
```

Empty topic samples give unavailable proficiency. The role index requires coverage of at least 70%, enough distinct responses in every critical topic and at least 30 distinct responses across eligible role topics. Initial profiles require at least 10 distinct responses for each contributing topic. Missing evidence reduces coverage. The versioned policy and benchmark accompany every saved index and trend.

**Worked example.** Two hypothetical topics have weights 0.6 and 0.4 and 20 distinct questions each. Proficiencies of 60 and 90 against targets of 80 and 90 yield attainment 0.75 and 1.0. Coverage is 100% and readiness is `100 × (0.6 × 0.75 + 0.4 × 1) = 85`. If only the first topic contributes, coverage is 60% and the index is unavailable. [Methodology and detailed examples](phase-5-methodology.md)

| Benchmark profile | Critical competencies |
| --- | --- |
| IT Services Graduate Engineer | Quantitative aptitude, logical reasoning and Java |
| Software Engineer | Data structures and algorithms, Java and object-oriented programming |
| Full-Stack Developer | SQL, Python and computer networks |
| Backend Developer | SQL, DBMS and Java |
| Quality Assurance / Software Tester | Logical reasoning, SQL and data interpretation |
| Technical Support Associate | Computer networks, operating systems and verbal ability |

Recommendations rank missing critical evidence, significant gaps, prerequisites, recent objective elimination, remaining diagnostics and maintenance. Each action carries an explanation. Adaptive practice checks the evidence by difficulty and prioritizes unseen questions while honoring bank constraints. Planning schedules activities around the learner's selected days and minutes. A finalized linked assessment verifies completion. Other eligible activities can record self-reported completion. [Versioned role targets](../backend/intelligence_bank/roles.json) · [Planning rules](phase-5-methodology.md#recommendation-and-study-logic)

## Institutional analytics and training

Institutional metrics use verified enrollments and fixed UTC monthly publications. Denominators reflect the question being asked, such as enrolled learners, assessed learners or evaluated attempts. Readiness results stay grouped by role, benchmark version and policy version. The institution sets a privacy minimum of at least five. Small subgroups and their small complements can withhold linked measures. The same protected publication supplies tables, charts and authorized CSV. Support summaries require separate scope, private content is excluded and sensitive actions are audited.

```mermaid
flowchart TD
    A["Verify memberships and grants"] --> B["Staff saves initiative draft"]
    B --> C["Publish to verified members"]
    C --> D["Students perform assigned activity"]
    D --> E["Record manual or verified completion"]
    E --> F["Review participation and close initiative"]
```

Assessment-linked completion uses the student's scored attempt within the assigned dates. Manual attendance remains self-reported. Before/after analysis requires sufficient paired learners, comparable difficulty and mode, equal windows and disjoint question IDs. Observed changes describe participation and performance. [Institutional methods and privacy rules](phase-6-methodology.md)

## Interface and verification

Phase 7 uses black, white and lime identity, semantic colours, accessible labels and alternate data views, local fonts and responsive role navigation. The test process uses synthetic fixtures and disposable PostgreSQL databases, checks deterministic scoring and scope, runs browser workflows, inspects captures, and validates the production configuration. [Design system](phase-7-design-system.md) · [Executed verification](phase-7-release.md)

## Limitations and future work

The question bank measures covered competencies. Its finite items and repeated exposure can influence responses. Difficulty, sample thresholds, targets and bands are engineering choices. The knowledge-based engine estimates preparation against these internal benchmarks. Practical competence, real hiring outcomes and subgroup validity require separate, consented studies using unseen work and human review. Cohort suppression mitigates disclosure, with residual inference risk across periods or outside data. Email ownership verification, secure account recovery and MFA remain future work. [Demo and viva](demo-and-viva.md)
