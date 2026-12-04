# Skillion · Phase 5 reference

For the cumulative Phase 6 installation, use the [current upgrade guide](../README.md).

Skillion is a campus placement preparation workspace. Phase 5 adds a role-specific readiness index, competency gaps, career role comparisons, adaptive practice, and a learning planner. Each estimate comes from finalized assessment evidence. The index describes preparation against internal benchmarks and does not estimate the chance of getting hired.

| Documentation | Use it for |
| --- | --- |
| [Architecture and API](phase-5-architecture.md) | Models, transactions, evidence flow, ownership and API contracts |
| [Algorithm and viva methodology](phase-5-methodology.md) | Formulas, exact examples, policy version, role profiles, limitations and evaluation |
| [New and modified files](phase-5-files.md) | Cumulative release inventory and responsibilities |
| [Phase 4 reference](phase-4-reference.md) | Recruitment simulation, interview self-review and elimination reports |
| [Phase 3 reference](phase-3-reference.md) | Original database setup, authentication, profiles and assessment engine |

## Upgrade from Phase 4 on Windows 11

These steps reuse your existing `skillion_db` database and `skillion_app` PostgreSQL role on `127.0.0.1:5432`. Your Phase 4 folder is kept separately. Use Python 3.12.6, Node.js 24.18.1 and PostgreSQL 18.7 as in the working Phase 4 installation.

### 1. Stop Phase 4 and back up your database

Press **Ctrl+C** in the Phase 4 backend and frontend terminals. Leave the PostgreSQL service running. In a fresh PowerShell terminal, run the following commands. If PostgreSQL 18 was installed in another folder, update `$pgBin`. At the hidden password prompt, enter your existing `skillion_app` password.

```powershell
Get-Service *postgres*
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$backupFolder = Join-Path $env:USERPROFILE 'Documents\SkillionBackups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$backup = Join-Path $backupFolder ('skillion_db_pre_phase5_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump')
& (Join-Path $pgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --format=custom --file="$backup" skillion_db
if ($LASTEXITCODE -ne 0) { throw 'Database backup failed. Resolve it before applying migrations.' }
& (Join-Path $pgBin 'pg_restore.exe') --list "$backup"
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL could not read the backup archive.' }
Get-Item -LiteralPath $backup | Select-Object Name, Length, FullName
Get-FileHash -LiteralPath $backup -Algorithm SHA256
```

Check that the archive list contains the student, assessment and recruitment tables. `--list` checks the archive catalogue. A full restore rehearsal uses a separate database. Keep the database dump private because it contains student data.

### 2. Extract Phase 5 and copy your configuration privately

The following assumes the ZIP is in Downloads. Enter the full Phase 4 project folder when prompted, for example `C:\Users\YourName\Downloads\Skillion_Phase_4\skillion-phase-4`. Enter the folder containing `backend` and `frontend`, without surrounding quotes.

```powershell
$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_5.zip'
$destination = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_5'
if (Test-Path -LiteralPath $destination) { throw 'Choose a new destination folder.' }
Expand-Archive -LiteralPath $zip -DestinationPath $destination
$project = Join-Path $destination 'skillion-phase-5'
$phase4 = Read-Host 'Enter the full path to your working skillion-phase-4 folder'
$previousSettings = Join-Path $phase4 'backend\.env'
if (-not (Test-Path -LiteralPath $previousSettings -PathType Leaf)) { throw 'Phase 4 backend\.env was not found. Check the folder path.' }
Set-Location -LiteralPath (Join-Path $project 'backend')
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath $previousSettings -Destination '.env' }
```

Open the new `skillion-phase-5` folder in VS Code. The commands reuse the private file without displaying its content. Keep `backend\.env` outside Git and shared archives. Phase 5 needs no additional environment settings. Use new terminals without leftover disposable-test database overrides.

### 3. Install the backend, migrate, seed, and start it

Run these commands in the Phase 5 `backend` folder. Your working Phase 4 database should initially show `20261202_0003`. The Phase 5 head is `20261203_0004`.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
.\.venv\Scripts\python.exe -m alembic current
if ($LASTEXITCODE -ne 0) { throw 'Could not read the current schema version.' }
```

Once you have checked the database and revision, run the upgrade.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Resolve the error before continuing.' }
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.intelligence.seed
if ($LASTEXITCODE -ne 0) { throw 'Career role seeding failed.' }
.\.venv\Scripts\python.exe -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
```

The migration adds tables, indexes and a readiness refresh queue. It queues existing scored attempts for calculation and leaves existing Phase 4 records intact. Your installed assessment and recruitment catalogues are reused. A successful first intelligence seed adds six roles. A repeat seed reuses them.

### 4. Start the frontend

Open another PowerShell terminal at the project root in VS Code.

```powershell
Set-Location .\frontend
node --version
npm.cmd --version
npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'Node dependency installation failed.' }
npm.cmd run dev
```

Open [Skillion](http://localhost:5173) and sign in with your existing account. Check the [API health endpoint](http://127.0.0.1:8000/api/v1/health) if the frontend cannot sign in. Keep both terminals running.

### 5. Verify the upgrade

1. Confirm your student profile, standalone assessment history, and mock recruitment history. Reopen an old result and its answer explanations.
2. Open **Career Alignment**. Compare two roles, review the competency limitations, and set your primary target. On the dashboard, confirm that the role and evidence coverage update.
3. Open **Skill Gaps**. With little evidence, the workspace shows **Insufficient evidence to calculate readiness**, along with the missing critical topics. Open **How this score was calculated** to inspect weights, targets, required question counts, and the algorithm version.
4. Expand a topic, open **Start adaptive practice**, answer questions and submit. The latest valid response replaces earlier evidence for any repeated question ID. A repeat set can be clearly marked as revision practice. Return to the dashboard to see coverage, assessment counts and the 4-, 8- or 12-week readiness history.
5. Generate a **Learning Plan** for your preferred days. Complete a concept task manually. Start a diagnostic through **Start task assessment**, submit it, and verify that it counts as assessment-verified. Reload and check both labels. Move a pending task to a permitted day with spare minutes, then create a revised plan and reopen the archived one.
6. Open the site in a narrow browser window. Use Tab and Enter to navigate and open the scoring explanation. Escape closes the dashboard dialog. Check that signed-out users are sent to sign-in.

### Common errors

| Symptom | Resolution |
| --- | --- |
| `pg_dump` or `psql` unavailable on PATH | Use the full executable path under `C:\Program Files\PostgreSQL\18\bin` as shown above. |
| Connection refused | Check `Get-Service *postgres*` and verify the database host and port in your private settings. |
| Password authentication failed | Confirm the private `backend\.env` in the Phase 5 folder points to the same role and database as Phase 4. Remove temporary test overrides from that terminal. |
| `No module named …` | Run the dependency install from `backend` with the new `.venv\Scripts\python.exe`. |
| Missing role configuration | Check that Alembic shows `20261203_0004` and rerun `app.intelligence.seed`. On an empty installation, seed assessments and recruitment first. |
| Port already in use | Stop the earlier Phase 4 Vite or Uvicorn process. The local frontend expects ports 5173 and 8000. |
| Login says the origin is invalid | Open `http://localhost:5173` and check that the private origin list and local cookie settings match the running address. |
| Score remains unavailable | Read the gates and topic counts in **Skill Gaps**. Extra practice on the same question IDs contributes only one latest response per ID. |

For a fresh installation, follow the database and role creation instructions in the [Phase 3 guide](phase-3-reference.md). Use the Phase 5 migration head and then run the three seeds in order, `app.assessment.seed`, `app.recruitment.seed`, and `app.intelligence.seed`. This setup is for an empty database. For rollback rehearsal, restore the backup to a separate database and test it with the archived Phase 4 application. Keep the upgraded database available while verifying the restore.

## Reproduce the automated checks on Windows

In a PostgreSQL administrator session, create disposable databases. Run these statements once. The pytest suite clears test tables and the browser tests add synthetic evidence. Use separate disposable databases and fresh browser test databases for a full rerun.

```sql
CREATE DATABASE skillion_db_test OWNER skillion_app;
CREATE DATABASE skillion_db_e2e_test OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db_test FROM PUBLIC;
REVOKE CONNECT ON DATABASE skillion_db_e2e_test FROM PUBLIC;
```

Open a fresh PowerShell terminal at `backend`. The test overrides below use host, user and password from your unchanged private file. Close any process on ports 4173 and 8011 before running browser tests.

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
    if ($LASTEXITCODE -ne 0) { throw 'Question bank seeding failed.' }
    .\.venv\Scripts\python.exe -m app.recruitment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Recruitment seeding failed.' }
    .\.venv\Scripts\python.exe -m app.intelligence.seed
    if ($LASTEXITCODE -ne 0) { throw 'Career role seeding failed.' }
} finally {
    if ($null -eq $previousDb) { Remove-Item Env:\SKILLION_DB_NAME -ErrorAction SilentlyContinue }
    else { $env:SKILLION_DB_NAME = $previousDb }
}
Set-Location ..\frontend
npm.cmd ci
npm.cmd exec -- playwright install chromium
npm.cmd run build
$env:SKILLION_E2E_DB_NAME = 'skillion_db_e2e_test'
npm.cmd run test:e2e
```

The browser runner starts its own FastAPI and Vite Preview servers. The Playwright fixtures authenticate normally. The intelligence helper writes synthetic scored evidence only to the designated browser test database. See the [methodology and reproducibility guide](phase-5-methodology.md) for expected calculations.
