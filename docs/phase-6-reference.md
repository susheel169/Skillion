# Skillion · Phase 6

Phase 6 adds staff workspaces, verified cohort membership, privacy-protected institutional analytics, training initiatives, and preparation reports to Skillion. Students may continue to practise independently. Institutional reports describe preparation and training participation.

| Documentation | Use it for |
| --- | --- |
| [Institutional architecture and methodology](phase-6-methodology.md) | Permissions, models, metrics, privacy, training, validation and viva examples |
| [Phase 5 architecture](phase-5-architecture.md) | Student intelligence and snapshot design |
| [Algorithm and viva methodology](phase-5-methodology.md) | Formulas, exact examples, policy version, role profiles, limitations and evaluation |
| [Phase 6 file inventory](phase-6-files.md) | Cumulative release inventory and responsibilities |
| [Phase 5 reference](phase-5-reference.md) | Student readiness upgrade and workflow |
| [Phase 4 reference](phase-4-reference.md) | Recruitment simulation, interview self-review and elimination reports |
| [Phase 3 reference](phase-3-reference.md) | Original database setup, authentication, profiles and assessment engine |

## Upgrade from Phase 5 on Windows 11

These steps reuse your existing `skillion_db` database and `skillion_app` PostgreSQL role on `127.0.0.1:5432`. Your Phase 5 folder is kept separately. Use Python 3.12.6, Node.js 24.18.1 and PostgreSQL 18.7 as in the working Phase 5 installation.

### 1. Stop Phase 5 and back up your database

Press **Ctrl+C** in the Phase 5 backend and frontend terminals. Leave the PostgreSQL service running. In a fresh PowerShell terminal, run the following commands. If PostgreSQL 18 was installed in another folder, update `$pgBin`. At the hidden password prompt, enter your existing `skillion_app` password.

```powershell
Get-Service *postgres*
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$backupFolder = Join-Path $env:USERPROFILE 'Documents\SkillionBackups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$backup = Join-Path $backupFolder ('skillion_db_pre_phase6_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump')
& (Join-Path $pgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --format=custom --file="$backup" skillion_db
if ($LASTEXITCODE -ne 0) { throw 'Database backup failed. Resolve it before applying migrations.' }
& (Join-Path $pgBin 'pg_restore.exe') --list "$backup"
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL could not read the backup archive.' }
Get-Item -LiteralPath $backup | Select-Object Name, Length, FullName
Get-FileHash -LiteralPath $backup -Algorithm SHA256
```

Check that the archive list contains the student, assessment and recruitment tables. `--list` checks the archive catalogue. A full restore rehearsal uses a separate database. Keep the database dump private because it contains student data.

### 2. Extract Phase 6 and copy your configuration privately

The following assumes the ZIP is in Downloads. Enter the full Phase 5 project folder when prompted, for example `C:\Users\YourName\Downloads\Skillion_Phase_5\skillion-phase-5`. Enter the folder containing `backend` and `frontend`, without surrounding quotes.

```powershell
$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_6.zip'
$destination = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_6'
if (Test-Path -LiteralPath $destination) { throw 'Choose a new destination folder.' }
Expand-Archive -LiteralPath $zip -DestinationPath $destination
$project = Join-Path $destination 'skillion-phase-6'
$phase5 = Read-Host 'Enter the full path to your working skillion-phase-5 folder'
$previousSettings = Join-Path $phase5 'backend\.env'
if (-not (Test-Path -LiteralPath $previousSettings -PathType Leaf)) { throw 'Phase 5 backend\.env was not found. Check the folder path.' }
Set-Location -LiteralPath (Join-Path $project 'backend')
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath $previousSettings -Destination '.env' }
```

Open the new `skillion-phase-6` folder in VS Code. The commands reuse the private file without displaying its content. Keep `backend\.env` outside Git and shared archives. Phase 6 needs no additional environment settings. Use new terminals without leftover disposable-test database overrides.

### 3. Install the backend, migrate, seed, and start it

Run these commands in the Phase 6 `backend` folder. Your working Phase 5 database should initially show `20261203_0004`. The Phase 6 head is `20261203_0005`.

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
.\.venv\Scripts\python.exe -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
```

The migration creates the institutional tables and indexes. Your installed assessment, recruitment and intelligence catalogues are reused. Phase 6 requires no new production seed. Institutions and grants are created explicitly.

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

### 5. Create verified memberships and staff access

In a third PowerShell terminal in the Phase 6 `backend` folder, create the demonstration structure. These commands create empty organizational records. Choose names suitable for your local demonstration.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m app.cli.institution institution skillion-demo 'Skillion Demonstration'
& $py -m app.cli.institution department CSE 'Computer Science and Engineering' --institution skillion-demo
& $py -m app.cli.institution batch 2027 --institution skillion-demo
$cohort = & $py -m app.cli.institution cohort 2027 --institution skillion-demo --department CSE
if ($LASTEXITCODE -ne 0) { throw 'Cohort creation failed.' }
& $py -m app.cli.provision_staff --role faculty
& $py -m app.cli.provision_staff --role placement_officer
```

Enter distinct staff email addresses and private passwords at the interactive prompts. Next enter those same email addresses and the email of your existing Skillion student account. Copy the membership and grant UUIDs printed by the CLI if you want to test revocation later.

```powershell
$student = Read-Host 'Existing student email'
$roll = Read-Host 'Verified roll number'
$faculty = Read-Host 'Faculty email created above'
$officer = Read-Host 'Placement officer email created above'
$membership = & $py -m app.cli.institution enroll $student --cohort $cohort --roll $roll
$facultyGrant = & $py -m app.cli.institution grant $faculty --cohort $cohort --individual --training
$officerGrant = & $py -m app.cli.institution grant $officer --institution skillion-demo --individual --training
$membership
$facultyGrant
$officerGrant
```

The two flags add separate individual-support and training permissions. You can omit either flag for an aggregate-only assignment. Public signup continues to create student accounts.

### 6. Test the three workspaces

1. Sign in as your original student. Confirm that your dashboard, learning plans, assessments and recruitment history open. **Assigned Training** shows your verified membership and staff with individual-support permission.
2. Open a private browser window and sign in as faculty. **Faculty Overview** should open automatically. Choose the assigned cohort. A cohort with one student shows a privacy notice, which is expected. **Student Preparation** should still let you search by your verified roll number because you granted individual-support access.
3. As faculty, open **Training Initiatives**. Set a title, learning objective, SQL topic, and dates that include today in UTC. Save a diagnostic draft and publish it. Its roster comes from the verified cohort. As student, open **Assigned Training**, take the linked assessment, and check the verified completion after submission. A workshop uses self-reported participation.
4. As placement officer, open **Placement Overview**, **Department and Batch Analytics**, and **Reports**. Select the authorized cohort. Download the availability CSV from a small cohort. The file should show the period, generation time and suppression status. For an example with enough learners to publish metrics, use the separate synthetic database instructions below.
5. Keep a staff session open while you revoke its grant. Reload and confirm that the scope disappears. If you revoke the membership, the student's assigned-training access and the staff summary lookup should disappear. Use the same administrative grant or enroll command to create a new active record if you want to continue the demonstration.

```powershell
& $py -m app.cli.institution revoke-staff $facultyGrant
& $py -m app.cli.institution revoke-membership $membership
```

### Optional synthetic demonstration database

Use the synthetic fixture only to demonstrate report behavior. Your existing database remains the source for your real practice history. From an administrator PostgreSQL session create the dedicated database once.

```sql
CREATE DATABASE skillion_disposable_demo OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_disposable_demo FROM PUBLIC;
```

In a fresh Phase 6 backend terminal run the setup below. When prompted by staff provisioning, enter an officer email and a private password that you will use for the demo sign-in.

```powershell
$py = '.\.venv\Scripts\python.exe'
try {
    $env:SKILLION_DB_NAME = 'skillion_disposable_demo'
    & $py -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Demo migration failed.' }
    & $py -m app.assessment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Assessment seed failed.' }
    & $py -m app.recruitment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Recruitment seed failed.' }
    & $py -m app.intelligence.seed
    if ($LASTEXITCODE -ne 0) { throw 'Readiness configuration seed failed.' }
    & $py -m app.cli.provision_staff --role placement_officer
    if ($LASTEXITCODE -ne 0) { throw 'Demo staff provisioning failed.' }
} finally {
    Remove-Item Env:\SKILLION_DB_NAME -ErrorAction SilentlyContinue
}
$demoOfficer = Read-Host 'Email of the demonstration placement officer'
& $py -m app.cli.demo --database skillion_disposable_demo --officer $demoOfficer
```

Stop the normal backend and start the demo backend with `$env:SKILLION_DB_NAME = 'skillion_disposable_demo'` in that terminal. Use the same Uvicorn command and the normal Vite frontend. Sign in using the demo officer account, select **Synthetic computing cohort**, and publish its current-month report. Open Reports, filter report headings, download the CSV and check the browser print view. **Synthetic small group** and **Synthetic empty group** show privacy and absence states. Close the test terminal and restart the backend in a fresh terminal to reconnect to `skillion_db`.

### Common errors

| Symptom | Resolution |
| --- | --- |
| `pg_dump` or `psql` unavailable on PATH | Use the full executable path under `C:\Program Files\PostgreSQL\18\bin` as shown above. |
| Connection refused | Check `Get-Service *postgres*` and verify the database host and port in your private settings. |
| Password authentication failed | Confirm the private `backend\.env` in the Phase 6 folder points to the same role and database as Phase 5. Remove temporary test overrides from that terminal. |
| `No module named …` | Run the dependency install from `backend` with the new `.venv\Scripts\python.exe`. |
| Missing role configuration | Check that Alembic shows `20261203_0005` and rerun `app.intelligence.seed`. On an empty installation, seed assessments and recruitment first. |
| Staff workspace shows no cohorts | Verify the scope UUID, institution code, staff role and active grant. Creating a staff account alone grants no institutional access. |
| Report is empty or suppressed | Inspect verified memberships. A small cohort needs at least five members, and some measures need larger complementary groups. |
| Report shows a changed roster | Use the next reporting month. A published month cannot be regenerated after roster changes. |
| Port already in use | Stop the earlier Phase 5 Vite or Uvicorn process. The local frontend expects ports 5173 and 8000. |
| Login says the origin is invalid | Open `http://localhost:5173` and check that the private origin list and local cookie settings match the running address. |
| Score remains unavailable | Read the gates and topic counts in **Skill Gaps**. Extra practice on the same question IDs contributes only one latest response per ID. |

For a fresh installation, follow the database and role creation instructions in the [Phase 3 guide](phase-3-reference.md). Use the Phase 6 migration head and then run the three seeds in order, `app.assessment.seed`, `app.recruitment.seed`, and `app.intelligence.seed`. This setup is for an empty database. For rollback rehearsal, restore the backup to a separate database and test it with the archived Phase 5 application. Keep the upgraded database available while verifying the restore.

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
