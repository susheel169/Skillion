# Skillion
## 🚀 Live Demo

[![Launch Skillion](https://img.shields.io/badge/Live_Demo-Launch_Skillion-brightgreen?style=for-the-badge)](https://skillion-rdtv.onrender.com)

**Live application:** https://skillion-rdtv.onrender.com

> Note: The application is hosted on Render's free tier.
> The initial load may take longer due to server cold starts.
**Placement Readiness Intelligence Platform** · B.Tech CSE project · 

Skillion connects objective assessments, recruitment simulations and role-specific evidence to preparation guidance. Students can plan their study and review progress. Authorized faculty and placement officers use privacy-controlled cohort analytics to plan training.

| Guide | Contents |
| --- | --- |
| [Release notes](docs/phase-7-release.md) | Verification, bundle measurements, limitations and Windows checklist |
| [Visual preview](docs/visual-preview/README.md) | Rendered student, staff, print and mobile screens |
| [System design and project report](docs/project-report.md) | Architecture, data model, modules, formulas and evaluation |
| [Demonstration and viva](docs/demo-and-viva.md) | Walkthrough for all three roles with a separate demo database |
| [Design system](docs/phase-7-design-system.md) | Theme tokens, components, responsive behavior and accessibility |
| [Deployment and hosting](docs/deployment.md) | Same-origin HTTPS, optional Docker, backups and managed PostgreSQL |
| [Readiness methodology](docs/phase-5-methodology.md) · [Institutional methodology](docs/phase-6-methodology.md) | Scoring rules, sample gates, privacy and audit behavior |
| [File inventory](docs/phase-7-files.md) | New and modified paths |
| [Phase 6 reference](docs/phase-6-reference.md) | Organization setup, access grants and training workflows |

## Windows 11 upgrade from Phase 6

Use Python 3.12, Node.js 24, npm and PostgreSQL 18. Phase 7 reuses **skillion_db** and **skillion_app** on **127.0.0.1:5432**. The expected Alembic head is **20261203_0005**. Phase 7 adds no database tables or seeds. Docker is optional.

### 1. Stop Phase 6 and back up PostgreSQL

Press **Ctrl+C** in the Phase 6 frontend and backend terminals. Leave the PostgreSQL service running. Open a fresh PowerShell terminal. Adjust the PostgreSQL installation path if needed. Enter the existing application-role password at the hidden prompt.

```powershell
Get-Service *postgres*
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
& (Join-Path $pgBin 'pg_dump.exe') --version
$backupFolder = Join-Path $env:LOCALAPPDATA 'Skillion\Backups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$backup = Join-Path $backupFolder ('skillion_db_pre_phase7_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump')
& (Join-Path $pgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --format=custom "--file=$backup" skillion_db
if ($LASTEXITCODE -ne 0) { throw 'The database backup failed.' }
& (Join-Path $pgBin 'pg_restore.exe') --list "$backup"
if ($LASTEXITCODE -ne 0) { throw 'The backup catalogue could not be read.' }
Get-Item -LiteralPath $backup | Select-Object Name, Length, FullName
Get-FileHash -LiteralPath $backup -Algorithm SHA256
```

Check the archive listing for users, assessment attempts, simulations, readiness snapshots and institutional tables. Keep the dump outside the project and any shared or synchronized folders. The listing verifies the catalogue. A full restore rehearsal verifies the data in a separate database. [Restore rehearsal](docs/deployment.md#backup-and-recovery)

### 2. Extract to a new folder and privately copy the settings

Save the ZIP in Downloads. When prompted, enter the full path of the working Phase 6 project folder that contains `backend` and `frontend`, without surrounding quotes.

```powershell
$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_7.zip'
$destination = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_7'
if (Test-Path -LiteralPath $destination) { throw 'Choose a new extraction folder.' }
Expand-Archive -LiteralPath $zip -DestinationPath $destination
$project = Join-Path $destination 'skillion-phase-7'
$phase6 = Read-Host 'Full path to your working skillion-phase-6 folder'
$oldEnv = Join-Path $phase6 'backend\.env'
if (-not (Test-Path -LiteralPath $oldEnv -PathType Leaf)) { throw 'Could not find the Phase 6 backend .env.' }
Set-Location -LiteralPath (Join-Path $project 'backend')
Copy-Item -LiteralPath $oldEnv -Destination '.env'
```

Open the new `skillion-phase-7` folder in VS Code. Keep `backend\.env` outside Git, shared archives and screenshots. For local development, keep `SKILLION_COOKIE_SECURE=false` and the working loopback origin list, and leave `SKILLION_ENVIRONMENT` unset or set it to `development`. Start local development in fresh terminals so disposable-test overrides are absent.

### 3. Install and start the backend

In the Phase 7 `backend` folder, create a new virtual environment. Calling its Python directly avoids PowerShell activation policy issues.

```powershell
python --version
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
& $py -m alembic current
if ($LASTEXITCODE -ne 0) { throw 'Could not read the database revision.' }
```

If the revision is `20261203_0005 (head)`, continue directly to startup. All existing catalogue rows and institutional records are reused. For an earlier revision, verify the backup and intended database before applying the existing migrations.

```powershell
# Run this block only for an earlier revision or an empty database.
& $py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
& $py -m alembic current
```

Run these idempotent seeds on a fresh database or to install missing catalogue data. For a fresh database, create the role and database first. [Fresh PostgreSQL setup](docs/phase-3-reference.md)

```powershell
& $py -m app.assessment.seed
if ($LASTEXITCODE -ne 0) { throw 'Assessment seed failed.' }
& $py -m app.recruitment.seed
if ($LASTEXITCODE -ne 0) { throw 'Recruitment seed failed.' }
& $py -m app.intelligence.seed
if ($LASTEXITCODE -ne 0) { throw 'Career profile seed failed.' }
```

Start the backend in that terminal.

```powershell
& $py -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
```

The ready endpoint checks the database and expected schema revision. [Backend readiness](http://127.0.0.1:8000/api/v1/health/ready)

### 4. Install and start the frontend

In a second PowerShell terminal at the project root, run the following.

```powershell
Set-Location .\frontend
node --version
npm.cmd --version
npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
npm.cmd run dev
```

Keep both processes running. [Open Skillion](http://localhost:5173)

### 5. Verify the three workspaces and build

1. As **student**, open your dashboard, profile, assessment history, mock rounds, skill gaps, career alignment, learning plan and assigned training. Check an existing result and print a recruitment report. An account with limited evidence shows why its readiness index is unavailable.
2. As **faculty**, sign in with your existing account. Choose an authorized cohort, open **Student Preparation** and **Training Initiatives**, and check that the actions match your Phase 6 grant.
3. As **placement officer**, open **Department and Batch Analytics** and **Reports**. Check a publication's print view and authorized CSV. For both available and suppressed metrics, use the separate demo database.
4. Open **Appearance** and switch among **Dark**, **Light** and **System**. Refresh to check persistence. Narrow the browser to mobile width, open navigation and close it with Escape. An existing session on the same origin may open its workspace directly.

Build in a new terminal at the project root.

```powershell
Set-Location .\frontend
npm.cmd run build
```

The bundle is in `frontend\dist`. For a local production-build preview using the running local API, run `npm.cmd run preview` and visit the address it prints. For online hosting, use the same-origin setup. [Deployment commands](docs/deployment.md)

## Automated checks on disposable databases

The pytest fixtures clear selected tables in a dedicated test database. Chromium adds synthetic accounts and evidence to a second database. Use fresh database names ending in `_test` if these names are already used for other work.

Open the administrator SQL prompt in PowerShell. Use the administrator password at the hidden prompt, then run the SQL once.

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -h 127.0.0.1 -p 5432 -U postgres -W -d postgres
```

```sql
CREATE DATABASE skillion_db_test OWNER skillion_app;
CREATE DATABASE skillion_db_e2e_test OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db_test FROM PUBLIC;
REVOKE CONNECT ON DATABASE skillion_db_e2e_test FROM PUBLIC;
\q
```

In a fresh PowerShell terminal at `backend`, run the commands below. They use host, user and password from the private file. Free ports 4173 and 8011 before starting the browser tests.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Test dependency installation failed.' }
$env:SKILLION_TEST_DB_NAME = 'skillion_db_test'
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed.' }

try {
    $env:SKILLION_DB_NAME = 'skillion_db_e2e_test'
    & $py -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Browser test migration failed.' }
    & $py -m app.assessment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Question seed failed.' }
    & $py -m app.recruitment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Recruitment seed failed.' }
    & $py -m app.intelligence.seed
    if ($LASTEXITCODE -ne 0) { throw 'Career profile seed failed.' }
} finally {
    Remove-Item Env:\SKILLION_DB_NAME -ErrorAction SilentlyContinue
}

Set-Location ..\frontend
npm.cmd ci
npm.cmd exec -- playwright install chromium
if ($LASTEXITCODE -ne 0) { throw 'Chromium setup failed.' }
npm.cmd run build
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
$env:SKILLION_E2E_DB_NAME = 'skillion_db_e2e_test'
npm.cmd run test:e2e
```

For visual captures, set `$env:SKILLION_VISUAL_DIR` to a new private directory and run `npm.cmd run test:e2e -- e2e/phase7.spec.ts` from the same terminal. [Demo walkthrough](docs/demo-and-viva.md)

## Troubleshooting

| Symptom | Check |
| --- | --- |
| PowerShell cannot find psql or pg_dump | Call the full executable path under `C:\Program Files\PostgreSQL\18\bin`. |
| PostgreSQL connection refused | Run `Get-Service *postgres*`. Check `127.0.0.1:5432` and the copied local settings. |
| Missing Python modules | Run the backend install with the new `.venv\Scripts\python.exe`. |
| Port already in use | Stop the old Uvicorn or Vite process with Ctrl+C. Local development uses ports 8000 and 5173. |
| Login cookie is missing in local development | Use `http://localhost:5173`. Confirm the configured local origin and development cookie setting. |
| Staff has no visible cohorts | Confirm the account role and active grant. Staff provisioning and cohort access are separate. |
| Cohort metrics are withheld | Check the report notice and sample sizes. Suppression can be the correct result. |
| Readiness is unavailable | Open **Skill Gaps** to see critical topics, coverage and distinct question counts. |
| Unexpected result after the upgrade | Stop Phase 7 and run your saved Phase 6 folder against the existing database. Both releases use the same schema. For recovery after unrelated database changes, first test a restore into a separate database. |
