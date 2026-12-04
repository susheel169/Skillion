# Skillion · Phase 4 reference

For the cumulative Phase 5 installation, use the [Phase 5 upgrade guide](../README.md). The commands below describe the archived Phase 4 release.

Phase 4 extends the existing placement preparation workspace with mock recruitment and evidence-based elimination analysis. It includes six fictional hiring templates, two timed objective rounds, and a written interview with guided self-review. All cutoffs are simulated. The original assessment engine, assessment history, student accounts, and profiles are included.

## Upgrade your working Phase 3 installation on Windows 11

You will reuse PostgreSQL 18.7, your existing `skillion_db` database, and the `skillion_app` role. Keep the Phase 3 folder and make a database backup before applying the migration. The backup and the configuration contain private data. Keep both on your computer and outside any repository or shared archive.

### 1. Stop Phase 3 and back up PostgreSQL

In the two terminals that are running Phase 3 Vite and Uvicorn, press **Ctrl+C**. Leave the PostgreSQL Windows service running. In another PowerShell terminal, run the following. If you chose a different PostgreSQL folder, host, or port, adjust the corresponding value. At the hidden password prompt enter your existing `skillion_app` password.

```powershell
Get-Service *postgres*
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$backupFolder = Join-Path $env:USERPROFILE 'Documents\SkillionBackups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$backup = Join-Path $backupFolder ('skillion_db_pre_phase4_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump')
& (Join-Path $pgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --format=custom --file="$backup" skillion_db
if ($LASTEXITCODE -ne 0) { throw 'Backup failed. Fix the connection before migrating.' }
& (Join-Path $pgBin 'pg_restore.exe') --list "$backup"
if ($LASTEXITCODE -ne 0) { throw 'The backup archive could not be read.' }
Get-Item -LiteralPath $backup | Select-Object Name, Length, FullName
```

The list check verifies that PostgreSQL can read the archive catalogue. A full restore rehearsal, if needed, belongs in a separate database. Keep the original database and backup intact.

### 2. Extract Phase 4 and reuse your private settings

If the ZIP is in Downloads, the following creates a separate release folder. Update `$zip` if the browser saved the archive elsewhere. This command leaves an existing release folder in place and stops if the path already exists.

```powershell
$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_4.zip'
$destination = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_4'
if (Test-Path -LiteralPath $destination) { throw 'Choose a fresh destination folder.' }
Expand-Archive -LiteralPath $zip -DestinationPath $destination
$project = Join-Path $destination 'skillion-phase-4'
Set-Location -LiteralPath (Join-Path $project 'backend')
$phase3 = Read-Host 'Enter the full path to the working skillion-phase-3 folder'
$oldSettings = Join-Path $phase3 'backend\.env'
if (-not (Test-Path -LiteralPath $oldSettings -PathType Leaf)) { throw 'Phase 3 backend\.env was not found. Check the folder path.' }
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath $oldSettings -Destination '.env' }
```

Enter your Phase 3 folder without surrounding quotes. The copy preserves database credentials and origins without printing their values. Phase 4 uses the existing settings names. Open the new `skillion-phase-4` folder in VS Code. Use a fresh terminal without any temporary test-database variables.

### 3. Install, migrate, seed, and start FastAPI

Run these commands in the Phase 4 `backend` folder. Check that `alembic current` initially reports `20261202_0002` for a working Phase 3 database. The new head is `20261202_0003`. If any migration or seed command fails, resolve that error before starting Uvicorn.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.assessment.seed
.\.venv\Scripts\python.exe -m app.recruitment.seed --validate-only
.\.venv\Scripts\python.exe -m app.recruitment.seed
.\.venv\Scripts\python.exe -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
```

The Phase 3 bank seed reuses the existing 390 questions. The first Phase 4 seed adds six templates and 90 interview prompts. Repeating either seed is safe. Phase 4 adds new tables and assigns existing assessments to standalone practice. Use the Phase 4 backend after migrating. For a Phase 3 rollback rehearsal, restore the backup into a separate database.

### 4. Start React

Open a second PowerShell terminal at the new project root. Use Node.js 24 and the packaged lockfile.

```powershell
cd .\frontend
node --version
npm.cmd ci
npm.cmd run dev
```

Open [Skillion on localhost](http://localhost:5173) and sign in with your existing account. The API health endpoint is [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health). Keep both terminals running. If a port is occupied, check whether the earlier release is still running. If the catalogue is empty, run both seed commands against the same database as Uvicorn. The [Phase 3 reference guide](phase-3-reference.md) retains initial database and staff provisioning instructions for a fresh installation. A fresh Phase 4 database uses both seed commands above after running Alembic to head.

## Verify Phase 4 on Windows

1. Sign in and open **Student Profile** and **Assessment History**. Confirm that your old profile and assessment records are present.
2. Open **Mock Rounds**, select a template, and expand the round criteria. Confirm that the order, timing, counts, question weighting, and simulated cutoffs are visible before creating an attempt.
3. Create a simulation. Start the aptitude round, save an answer, and refresh the browser. Check that your answer remains saved and your timer continues. If you submit an empty round, it should end with a 0% result, show the cutoff and shortfall, and keep the next round locked.
4. In a separate run, reach both cutoffs to start the interview. Save a text response, refresh, and check that the saved text is restored and that the reference guidance is still hidden. Submit the writing, rate each answered prompt against its rubric, and finish self-review.
5. Open **Recruitment history** and search or filter for your runs. Reopen a report. Use **Print report** to verify the browser print preview. Check the dashboard for counts and recent outcomes, then confirm that standalone assessment history excludes recruitment rounds.
6. Open a narrow browser viewport and repeat a round. To verify automatic submission with ordinary settings, let its timer reach zero. The app uses the original deadline even if you close the browser and return later.

## How the simulation works

A simulation opens as **Not started**. Each objective round closes on submission or at its deadline. Passing the simulated cutoff unlocks the next round. Failing closes the run as **Eliminated** and creates a report. A student who passes both rounds can open the written interview. Submitting the interview opens **Awaiting interview self-review**. Closing the rubric moves the run to **Completed**. A completed run with no written answers explicitly reports that every prompt was unanswered. The report distinguishes written practice, self-review, and objective qualification.

**Abandon simulation** closes the run and preserves submitted evidence. **Restart simulation** creates a new run and closes the old one if it is still open. A retry of the same restart returns the same replacement. **Start another simulation** creates a new historical attempt. Unsubmitted drafts of an abandoned stage do not become a scored result or an interview review.

Objective cutoffs compare the exact ratio of correct answers to all questions. There is one point for a correct answer and zero for an incorrect or unanswered answer. Selection is random within each configured topic and difficulty cell. The browser can submit at zero, and a PostgreSQL-backed worker also closes overdue rounds while the API is running. On restart, the worker picks up expired runs. The launch and completion times measure wall-clock elapsed time, including gaps between rounds.

Interview prompts span technical, programming, HR, behavioral, situational, project, and workplace communication questions. Each role has a 15-question bank. Each simulation uses one prompt from each of its four configured interview categories. Text entry allows up to 4,000 characters per prompt. Explicitly saved responses survive reload or expiration. Manual submission saves edits before closing the round, subject to the server deadline. The application measures answered prompt counts and response length. It records rubric ratings only from the student. A human can use the reference and criteria to review the substance of the answer. Skillion does not evaluate speech or use the rubric to qualify anyone.

Elimination reports compare evidence against the simulated requirement. Topic accuracy uses answered questions. A strong signal requires at least three answers and at least 80% accuracy. A revision signal requires at least three answers and at most 50% accuracy. Topics with fewer answers show insufficient evidence. Practice priorities are explainable and favour revision signals, then more incorrect answers, then more unanswered questions. The report keeps observed counts, original question review, and suggested practice separate. It does not infer a hiring outcome or diagnose aptitude from small samples.

On the dashboard, **Simulations attempted** counts runs with at least one started round. **Simulations completed** counts completed self-review runs, including a review closed with all prompts unanswered. Elimination and abandonment remain separately visible in history and recent activity. **Objective rounds qualified** counts passed objective evaluations, even if the run later ended. Standalone assessment counters exclude recruitment rounds. Overall placement readiness remains unavailable.

## Architecture and design

```mermaid
flowchart TD
    A["Student session"] --> B["Simulation row lock"]
    B --> C["Validate current round"]
    C --> D["Objective assessment and scorer"]
    C --> E["Written draft and self-review"]
    D --> F["Stored round evaluation"]
    E --> F
    F --> G["Final report on terminal state"]
    H["Server expiry worker"] --> B
```

- FastAPI derives the student ID from the existing database-backed session. Each simulation query matches the owner and the requested ID together. All writes reuse the Phase 2 trusted-origin and CSRF header checks. Ordinary assessment APIs exclude recruitment attempts so a user cannot bypass simulated progression or count those attempts twice.
- PostgreSQL locks the owning simulation row before changing its current round. Unique keys protect the simulation start request, each round position, and the restart relationship. Closed rounds cannot be rewritten. Locks and a single transaction persist scoring, qualification, and any final report together. The worker takes the same lock and skips rows held by concurrent requests.
- A simulation stores its template snapshot. Objective attempts reuse Phase 3's saved question order, shuffled options, answer persistence, scorer, and result schemas. Interview responses keep private prompt and rubric snapshots. Public responses omit objective keys and explanations until submission and omit interview references and rubrics until the writing stage is closed by submission or expiry.
- Configuration stays in `backend/recruitment_bank/templates.json`. The seed validates MCQ allocations against the installed question bank. Each answer-guidance row in the six role files contains category, difficulty, prompt, expected concepts, reference, rubric criteria, common mistake, and improvement suggestion. Repeated seeds preserve historical content. A mismatched seed is rejected instead of silently replacing an existing configuration.

| API group under `/api/v1/recruitment` | Responsibility |
| --- | --- |
| `GET /templates`, `GET /history`, `GET /dashboard` | Template preview, student history filters and metrics |
| `POST /simulations`, `GET /simulations/{id}` | Idempotent creation and stage detail |
| `POST /simulations/{id}/rounds/{position}/start` | Start or return the allowed round |
| `/simulations/{id}/objective/{round_number}` | Load the round, update an answer, submit, and retrieve scored review |
| `/simulations/{id}/interview` | Load the interview, save responses, submit, and store self-review |
| `/simulations/{id}/report`, `/abandon`, `/restart` | Read the final report or close and repeat a run |

The last two actions are under `/simulations/{id}`. See the running API's [interactive documentation](http://127.0.0.1:8000/docs) for exact methods and request shapes.

### Known limits

This is practice software. The bank is reusable, so prior results or access to the project files can reveal questions and guidance. Keep seed data on the server if you share a student-facing deployment. The full production archive contains those files by design. Topic samples and simulated cutoffs are unsuitable for hiring predictions. The application runs without paid services or external AI. Executable coding challenges, voice interviews, validated placement readiness scores, and full faculty analytics are deferred. Reports support browser printing, including saving to PDF through the print dialog.

Templates are administered through seed files. To add a pattern, give it a new slug, define its allocations in the JSON file, and add a matching interview bank. Phase 4 has no template editor in the browser.

## Automated tests on disposable PostgreSQL databases

In a PostgreSQL administrator session, create the databases below once if they do not already exist. Use the test database for pytest only. The suite clears designated test tables and creates an isolated temporary migration schema.

```sql
CREATE DATABASE skillion_db_test OWNER skillion_app;
CREATE DATABASE skillion_db_e2e_test OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db_test FROM PUBLIC;
REVOKE CONNECT ON DATABASE skillion_db_e2e_test FROM PUBLIC;
```

Open a fresh PowerShell terminal in `backend`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:SKILLION_TEST_DB_NAME = 'skillion_db_test'
.\.venv\Scripts\python.exe -m pytest -q

$previousDb = $env:SKILLION_DB_NAME
try {
    $env:SKILLION_DB_NAME = 'skillion_db_e2e_test'
    .\.venv\Scripts\python.exe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Browser test migration failed.' }
    .\.venv\Scripts\python.exe -m app.assessment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Assessment bank seed failed.' }
    .\.venv\Scripts\python.exe -m app.recruitment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Recruitment bank seed failed.' }
} finally {
    $env:SKILLION_DB_NAME = $previousDb
}

cd ..\frontend
npm.cmd ci
npm.cmd exec -- playwright install chromium
npm.cmd run build
$env:SKILLION_E2E_DB_NAME = 'skillion_db_e2e_test'
npm.cmd run test:e2e
```

Playwright starts its own servers on ports 4173 and 8011. The tests use generated accounts, known question keys from the isolated browser test database, and a shortened test deadline. Rapid repeat runs can hit the existing account-registration rate limit. Use a new dedicated browser database or wait for the configured window to reset.

## New and modified files

| Path | Purpose |
| --- | --- |
| `README.md`, `docs/phase-3-reference.md` | Phase 4 guide and earlier reference |
| `backend/migrations/versions/20261202_0003_add_recruitment_simulations.py` | Adds recruitment tables and classifies assessment attempts |
| `backend/app/models/__init__.py`, `backend/app/main.py` | Model discovery and recruitment API registration |
| `backend/app/assessment/models.py`, `backend/app/assessment/attempts.py` | Shares the attempt creation and answer write path |
| `backend/app/assessment/reports.py`, `backend/app/assessment/expiry.py` | Separates ordinary reports and integrates recruitment expiry |
| `backend/app/recruitment/__init__.py`, `backend/app/recruitment/models.py`, `backend/app/recruitment/schemas.py` | Recruitment data model and validated contracts |
| `backend/app/recruitment/workflow.py`, `backend/app/recruitment/reporting.py`, `backend/app/recruitment/routes.py` | State transitions, scoring evidence, and authenticated routes |
| `backend/app/recruitment/seed.py`, `backend/recruitment_bank/templates.json` | Validated idempotent catalogue import |
| `backend/recruitment_bank/it-services.txt`, `backend/recruitment_bank/product-engineering.txt`, `backend/recruitment_bank/full-stack.txt`, `backend/recruitment_bank/backend.txt`, `backend/recruitment_bank/quality-assurance.txt`, `backend/recruitment_bank/technical-support.txt` | Original written interview prompts and review guidance by role |
| `backend/tests/conftest.py`, `backend/tests/test_recruitment.py`, `backend/tests/test_recruitment_migration.py`, `backend/tests/recruitment_browser_data.py` | Disposable database setup, progression, migration, and browser test support |
| `frontend/src/api/recruitment.ts`, `frontend/src/App.tsx`, `frontend/src/navigation.ts` | Typed API and guarded workspace routing |
| `frontend/src/features/assessments/AssessmentBuilder.tsx`, `frontend/src/features/assessments/AttemptPage.tsx`, `frontend/src/features/assessments/ResultsPage.tsx` | Topic links and shared objective runner and review |
| `frontend/src/features/dashboard/Dashboard.tsx` | Real recruitment metrics and recent activity |
| `frontend/src/features/recruitment/RecruitmentPage.tsx`, `frontend/src/features/recruitment/Workspace.tsx`, `frontend/src/features/recruitment/shared.tsx` | Template preview, rounds, history, and navigation |
| `frontend/src/features/recruitment/InterviewPage.tsx`, `frontend/src/features/recruitment/ReportPage.tsx`, `frontend/src/features/recruitment/ReportChart.tsx` | Written interview, self-review, final report and charts |
| `frontend/src/main.tsx`, `frontend/src/recruitment.css` | Responsive and print styles |
| `frontend/e2e/accounts.spec.ts`, `frontend/e2e/recruitment.spec.ts` | Updated UI regression and desktop/mobile recruitment workflows |

PostgreSQL reference for [SQL dumps](https://www.postgresql.org/docs/18/backup-dump.html) and [archive verification with pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html).
