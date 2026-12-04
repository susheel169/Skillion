# Skillion · Phase 3
 
This is the Phase 3 release guide. Use the root README to install or upgrade Phase 4.

Skillion is a placement readiness platform for campus recruitment. Phase 3 adds aptitude and technical assessments, saved attempts, results, and searchable history. The dashboard keeps its original theme and now shows real assessment activity. The overall placement readiness score and mock-round metrics stay unavailable.

## Upgrade your working Phase 2 installation on Windows 11

Use the PostgreSQL 18.7 service, the `skillion_app` role, and the `skillion_db` database from Phase 2. Revision `20261202_0002` adds the assessment tables to the existing schema. Existing account, session, and profile tables remain available.

### 1. Back up the existing database

Stop your Phase 2 Vite and FastAPI terminals with **Ctrl+C**. Keep your Phase 2 folder as a backup. Leave the PostgreSQL service running.

In a fresh PowerShell terminal, run the commands below. Adjust the PostgreSQL installation path, host, or port if you chose custom values. Enter the **application role password** at the hidden prompt. Keep the archive private because it contains account and profile data.

```powershell
Get-Service *postgres*
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$backupFolder = Join-Path $env:USERPROFILE 'Documents\SkillionBackups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$dumpName = 'skillion_db_pre_phase3_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump'
$backup = Join-Path $backupFolder $dumpName
& (Join-Path $pgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --format=custom --file="$backup" skillion_db
if ($LASTEXITCODE -ne 0) { throw 'Database backup failed. Check PostgreSQL and retry before migrating.' }
& (Join-Path $pgBin 'pg_restore.exe') --list "$backup"
if ($LASTEXITCODE -ne 0) { throw 'The backup archive could not be read. Retry the backup before migrating.' }
```

The filename is in `$backup` for this terminal. The list command verifies that the archive has a readable table of contents. Keep backups outside the project folder.

### 2. Extract Phase 3 and copy your configuration privately

Extract `Skillion_Phase_3.zip` alongside Phase 2. Open the extracted `skillion-phase-3` folder in VS Code. Use a fresh PowerShell terminal from the project root, with Python 3.12 and Node.js 24 installed.

```powershell
cd .\backend
$phase2Root = Read-Host 'Enter the full path to your working skillion-phase-2 folder'
$oldSettings = Join-Path $phase2Root 'backend\.env'
if (-not (Test-Path -LiteralPath $oldSettings -PathType Leaf)) { throw 'Phase 2 backend\.env was not found. Check the folder path.' }
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath $oldSettings -Destination '.env' }
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Enter the Phase 2 folder path without surrounding quotation marks when prompted. This copies the existing settings file without displaying its contents or overwriting a Phase 3 `.env`. Keep `SKILLION_DB_NAME=skillion_db` and `SKILLION_DB_USER=skillion_app` for normal use. Phase 3 uses the same environment keys. Run the upgrade in a terminal without any test database overrides. Git ignores `.env`.

### 3. Apply the migration and seed the question bank

From the Phase 3 `backend` folder, run these commands in order.

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.assessment.seed --validate-only
.\.venv\Scripts\python.exe -m app.assessment.seed
.\.venv\Scripts\python.exe -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
```

A working Phase 2 database reports `20261202_0001` before the upgrade. The Phase 3 head is `20261202_0002`. The first seed adds 390 questions. Repeating it reports 0 added and 390 reused. If migration or seeding fails, read the error before starting the API. Keep the backend terminal running after a successful startup.

### 4. Start the frontend

Open another PowerShell terminal at the Phase 3 project root.

```powershell
cd .\frontend
npm.cmd ci
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173), sign in with your existing account, and confirm that Student Profile still shows your saved details. Open **Assessments** to start a practice attempt. The API health endpoint is [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health).

| If setup stops | What to check |
| --- | --- |
| PostgreSQL tools are missing from PATH | Use the full path to the PostgreSQL 18 `bin` directory in step 1. |
| Database authentication fails | Check the copied `backend\.env`, the PostgreSQL port, and the `skillion_app` password privately. |
| The builder shows zero eligible questions | Run the seed command in the same database used by the API. |
| Port 5173 or 8000 is occupied | Stop the earlier Skillion server. The packaged Vite proxy points to `http://127.0.0.1:8000`. |
| Registration or saving is blocked on local HTTP | Use a loopback origin listed in `SKILLION_ALLOWED_ORIGINS` and the existing local `SKILLION_COOKIE_SECURE=false` setting. |

### Fresh installation and staff provisioning

For a new installation without a Skillion database, use the PostgreSQL administrator to create the role and database. Enter `psql` with `& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' -h 127.0.0.1 -p 5432 -U postgres -d postgres -W` and run the following.

```sql
CREATE ROLE skillion_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
\password skillion_app
CREATE DATABASE skillion_db OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db FROM PUBLIC;
\q
```

In `backend`, run `Copy-Item .env.example .env` once and set the generated application-role password privately in the new file. Then create the virtual environment, install requirements, and run step 3. On a fresh database Alembic applies both revisions. Students can register in the app. Operators can provision staff via the existing interactive commands, run from `backend`.

```powershell
.\.venv\Scripts\python.exe -m app.cli.provision_staff --role faculty
.\.venv\Scripts\python.exe -m app.cli.provision_staff --role placement_officer
```

## How assessments work

- The original bank contains **390 MCQs**, with 10 for each of the three difficulty levels in all 13 topics. Each question has four distinct options, one correct answer and an explanation. Exact topic-plus-level selections currently support 10 questions. Use **Mixed levels** or **All topics** for larger sets. The builder and API both check availability.
- A new attempt randomly selects distinct eligible questions. Options are shuffled, and question wording, choice order, and the grading key are stored as an attempt snapshot. This keeps a saved attempt stable across refreshes. Retakes use the same filters and a new attempt ID. A pool of exactly 10 questions always supplies the same set for a 10-question attempt, in a new random order.
- Practice mode has no deadline. Timed mode gives **75 seconds per question**. PostgreSQL time governs the deadline, which is persisted with the attempt. The browser countdown, the server expiry worker, and subsequent attempt requests can all trigger finalization. A stopped API resumes expiry processing when it returns. Expired attempts use the original deadline as their completion time.
- Answers and review flags save as you go. On refresh, open the same attempt URL or use **In progress** to resume. The runner opens at the first unanswered question. The in-progress list shows the ten most recent active attempts.
- **Score** is correct answers divided by all questions. **Accuracy** is correct answers divided by answered questions, with 0% when there are no answers. Unanswered questions lower the assessment score. There is no negative marking. Time is elapsed wall-clock time, including breaks in practice mode.
- Results include per-topic and per-difficulty totals and scores. A topic needs at least three answered questions in the attempt before it can be labelled strong or weak. The thresholds are at least 80% correct and at most 50% correct, respectively, using all questions in that topic in the attempt. Practice suggestions prioritise up to three topics with the lowest non-perfect scores. These indicators describe this attempt rather than an overall skill certification.
- History lists completed attempts and supports category, topic, difficulty, and name search. Topic filtering includes questions from mixed-topic attempts. Difficulty filters the selected difficulty configuration. Results are paginated ten at a time.
- The dashboard counts completed attempts and distinct topics with at least one answer in a completed attempt. It displays recent completions, all-time averages, and daily mean assessment scores grouped by UTC date. Study the assessment scores separately from placement readiness.

## Database and API design

The database stores topics, question content and options, assessment configurations, attempts, question snapshots, and saved answers. Attempts belong to a student UUID. A row lock serializes answer writes, expiry, and submission for each attempt. Submission stores the final report on the existing attempt and returns that same report on retries. The public question response includes choices and saved answers. Correct choices and explanations are included only in the post-submission review response. Browser writes continue to require the Phase 2 origin and security header checks.

All routes below start with `/api/v1/assessments` and require a student session.

| Method and path | Purpose |
| --- | --- |
| `GET /catalog` | Available topics, counts, duration rule, and active attempts |
| `POST /attempts` | Create an attempt from selected filters |
| `GET /attempts/{id}` | Load the snapshot with saved choices and server time |
| `PUT /attempts/{id}/answers/{position}` | Save a choice and review flag or clear an answer |
| `POST /attempts/{id}/submit` | Finalize and return the persisted result |
| `GET /attempts/{id}/result` | Retrieve the result and explanations after submission |
| `POST /attempts/{id}/retake` | Start another attempt using the same configuration |
| `GET /history` | Search and page through completed attempts |
| `GET /dashboard` | Get this student's assessment activity and summaries |

Phase 2 authentication continues to use Argon2id and database-backed sessions in HttpOnly cookies. Keep the seeded answer-bank files and database credentials on the server in a deployed copy. The bundled source is suitable for practice and a project demonstration. A student who already knows questions from previous attempts or has access to the source can recognise them, so results should not be used for proctored placement decisions.

Assessment performance is implemented. Mock interviews, executable coding tasks, generated assessments, machine learning, overall readiness scoring, and faculty analytics remain planned work.

## Test Phase 3

### Manual Windows smoke test

1. Sign in with an existing Phase 2 student account and confirm the profile is still present.
2. Start **Technical → Python → Easy**. The builder should offer 10 questions and disable 20 and 30. Change Difficulty to **Mixed levels** to make up to 30 available.
3. Answer a question, mark it for review, and refresh. Use the palette to confirm that the answer and flag were saved.
4. Submit a partially answered attempt. Confirm that the result separates correct, incorrect and unanswered counts, and that review shows explanations.
5. Check history and the dashboard metrics. Sign out and confirm that an attempt link requires sign-in again.

### Automated tests on disposable databases

Create dedicated test databases once in `psql` as the PostgreSQL administrator. Keep them separate from the existing student database. The backend test fixture clears application rows in its designated test database between tests.

```sql
CREATE DATABASE skillion_db_test OWNER skillion_app;
CREATE DATABASE skillion_db_e2e_test OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db_test FROM PUBLIC;
REVOKE CONNECT ON DATABASE skillion_db_e2e_test FROM PUBLIC;
```

In `backend`, run the following in a fresh PowerShell terminal.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:SKILLION_TEST_DB_NAME = 'skillion_db_test'
.\.venv\Scripts\python.exe -m pytest -q
```

The backend suite also runs the Phase 2 authentication/profile tests. Prepare the separate browser database, then start the test runner from `frontend`.

```powershell
$previousDb = $env:SKILLION_DB_NAME
try {
    $env:SKILLION_DB_NAME = 'skillion_db_e2e_test'
    .\.venv\Scripts\python.exe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Test database migration failed.' }
    .\.venv\Scripts\python.exe -m app.assessment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Test database seeding failed.' }
} finally {
    $env:SKILLION_DB_NAME = $previousDb
}
cd ..\frontend
npm.cmd exec -- playwright install chromium
npm.cmd run build
$env:SKILLION_E2E_DB_NAME = 'skillion_db_e2e_test'
npm.cmd run test:e2e
```

The browser suite starts an API on port 8011 and a build preview on port 4173. It creates temporary student accounts in the browser test database. Repeated runs may hit the existing authentication rate limits before the 15-minute window resets. The timed browser test shortens only its own generated attempt in its dedicated test database.

## New and modified files in Phase 3

| Path | Change |
| --- | --- |
| `README.md` | Windows backup, migration, seeding, testing, and feature documentation |
| `backend/migrations/versions/20261202_0002_add_assessments_and_attempt_history.py` | Additive migration for assessment data |
| `backend/app/models/__init__.py` | Makes assessment tables discoverable by Alembic |
| `backend/app/main.py` | Registers assessment routes and starts the timing worker |
| `backend/app/assessment/__init__.py` | Assessment package marker |
| `backend/app/assessment/models.py` | Relational models, unique keys, foreign keys, and indexes |
| `backend/app/assessment/schemas.py` | Validated settings and separate public, internal, and review representations |
| `backend/app/assessment/attempts.py` | Random selection, immutable snapshots, timing, locks, and answer persistence |
| `backend/app/assessment/scoring.py` | Server-side score, accuracy, breakdowns, and practice indicators |
| `backend/app/assessment/reports.py` | Catalog, filtered history, and dashboard aggregation |
| `backend/app/assessment/routes.py` | Student-only assessment API endpoints |
| `backend/app/assessment/expiry.py` | Periodic server-side expiry worker |
| `backend/app/assessment/seed.py` | Validates and idempotently imports the question bank |
| `backend/question_bank/topics.json` | Topic names and category mapping |
| `backend/question_bank/quantitative-aptitude.txt`, `backend/question_bank/logical-reasoning.txt`, `backend/question_bank/verbal-ability.txt`, `backend/question_bank/data-interpretation.txt` | Aptitude bank, 30 questions per topic |
| `backend/question_bank/java.txt`, `backend/question_bank/python.txt`, `backend/question_bank/c-programming.txt`, `backend/question_bank/data-structures.txt`, `backend/question_bank/sql.txt`, `backend/question_bank/dbms.txt`, `backend/question_bank/operating-systems.txt`, `backend/question_bank/computer-networks.txt`, `backend/question_bank/oop.txt` | Technical bank, 30 questions per topic |
| `backend/tests/__init__.py` | Allows the timed browser test helper to run as a module |
| `backend/tests/conftest.py` | Clears assessment attempts in the disposable integration database |
| `backend/tests/test_assessment_bank.py` | Coverage, duplicate detection, independently recalculated sample answers, and repeat seeding |
| `backend/tests/test_assessments.py` | Creation, isolation, answer persistence, scoring, expiry, concurrency, history, and metrics |
| `backend/tests/shorten_browser_timer.py` | Shortens a single timed attempt in the dedicated browser test database |
| `frontend/src/api/assessments.ts` | Typed assessment API client |
| `frontend/src/App.tsx`, `frontend/src/navigation.ts` | Student routes, attempt deep links, and return after sign-in |
| `frontend/src/main.tsx`, `frontend/src/assessment.css` | Adds assessment and history styles alongside the existing theme |
| `frontend/src/features/assessments/shared.tsx` | Shared loading, error, formatting, and navigation helpers |
| `frontend/src/features/assessments/AssessmentBuilder.tsx` | Settings, availability, and active attempt list |
| `frontend/src/features/assessments/AttemptPage.tsx` | Assessment runner, persistent actions, and countdown |
| `frontend/src/features/assessments/ResultsPage.tsx`, `frontend/src/features/assessments/TopicChart.tsx` | Reports, results chart, answer review, and retakes |
| `frontend/src/features/assessments/HistoryPage.tsx` | Persistent history with filters and pagination |
| `frontend/src/features/dashboard/Dashboard.tsx`, `frontend/src/features/dashboard/ReadinessTrend.tsx` | Real dashboard counts, recent activity, and assessment performance chart |
| `frontend/src/features/profile/ProfilePage.tsx` | Explains the distinction between assessment topic performance and verified profile skills |
| `frontend/e2e/accounts.spec.ts` | Updates the existing dashboard assertions for actual assessment data |
| `frontend/e2e/assessments.spec.ts` | Browser tests for the practice and 320px timed flows |

Each topic file uses difficulty headers and six fields per question: prompt, correct answer, three distractors, and explanation. The seeder rejects repeated prompts and options. Append new original prompts to extend the bank. An existing prompt key whose content differs from the database causes the seed transaction to stop so existing question keys are not silently rewritten.

PostgreSQL references for [custom-format backups](https://www.postgresql.org/docs/18/app-pgdump.html) and [row-level locks](https://www.postgresql.org/docs/18/explicit-locking.html).
