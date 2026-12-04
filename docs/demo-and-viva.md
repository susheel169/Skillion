# Demonstration and viva

## Prepare a separate demonstration database

Keep your working `skillion_db` for real practice. The demonstration database below contains explicitly synthetic institution records and a separate account for your walkthrough. Complete the normal local dependency install first. From the PostgreSQL administrator prompt create a new database. Use the full Windows PostgreSQL executable path in the README if needed. [Windows setup](../README.md#automated-checks-on-disposable-databases)

```sql
CREATE DATABASE skillion_disposable_demo OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_disposable_demo FROM PUBLIC;
```

In a fresh PowerShell terminal at `backend`, run the existing migrations and seeds against that dedicated database. Provision two staff accounts with separate email addresses and private passwords at the interactive prompts.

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
    if ($LASTEXITCODE -ne 0) { throw 'Role seed failed.' }
    & $py -m app.cli.provision_staff --role placement_officer
    if ($LASTEXITCODE -ne 0) { throw 'Demo officer provisioning failed.' }
    & $py -m app.cli.provision_staff --role faculty
    if ($LASTEXITCODE -ne 0) { throw 'Demo faculty provisioning failed.' }
} finally {
    Remove-Item Env:\SKILLION_DB_NAME -ErrorAction SilentlyContinue
}
$officer = Read-Host 'Email of the dedicated demonstration officer'
& $py -m app.cli.demo --database skillion_disposable_demo --officer $officer
if ($LASTEXITCODE -ne 0) { throw 'Synthetic demonstration setup failed.' }

$env:SKILLION_DB_NAME = 'skillion_disposable_demo'
$faculty = Read-Host 'Email of the dedicated demonstration faculty account'
$cohort = & $py -m app.cli.institution cohort 2027 --institution synthetic --department varied
if ($LASTEXITCODE -ne 0) { throw 'Could not find the synthetic cohort.' }
& $py -m app.cli.institution grant $faculty --cohort $cohort --individual --training
if ($LASTEXITCODE -ne 0) { throw 'Demo faculty grant failed.' }
```

Stop the normal Uvicorn process. Start the demo Uvicorn process from the same terminal, where the demo database override is set.

```powershell
& $py -m uvicorn --factory app.main:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Start or keep Vite as documented in the README. Use separate browser profiles or sign out when switching roles. After student registration and before publishing a cohort report, use a third backend terminal to enroll your demo student. Paste the synthetic computing cohort UUID from the first terminal by printing `$cohort` there before startup, or retrieve it with the same cohort command in the new terminal.

```powershell
$env:SKILLION_DB_NAME = 'skillion_disposable_demo'
$py = '.\.venv\Scripts\python.exe'
$cohort = & $py -m app.cli.institution cohort 2027 --institution synthetic --department varied
if ($LASTEXITCODE -ne 0) { throw 'Could not find the synthetic cohort.' }
$student = Read-Host 'Email of the student account created for this demonstration'
& $py -m app.cli.institution enroll $student --cohort $cohort --roll DEMO-PRESENTER
```

The guarded synthetic command runs once in its designated database. The browser fixtures use different test databases. To return to your normal environment, stop demo Uvicorn, close terminals that set the demo override, and start the backend in a fresh terminal using the usual private configuration.

## Presentation sequence

Prepare the longer practice and successful recruitment flows before the viva. Use the rendered screenshots as backups if the network projector or time is limited. [Visual preview](visual-preview/README.md)

| Step | Demonstrate |
| --- | --- |
| 1. Registration and login | From the public page create a student account named Demo Presenter. Sign in. Refresh to show the session persists. |
| 2. Assessment setup | Choose Technical, SQL, Easy and 10 questions. Show available combinations. Open a timed attempt to explain the server deadline. |
| 3. Results | Save an answer, refresh to show persistence, then submit. Explain score versus attempted accuracy. Open a question explanation and the history link. |
| 4. Recruitment failure | Start a mock simulation and submit an unanswered aptitude attempt. Show the simulated cutoff, shortfall, locked next round and improvement topics. |
| 5. Recruitment qualification and self-review | Open a prepared simulation that passed both objective rounds. Show objective scores, the written response, the rubric self-review and the printable report. The mock result describes the simulation. |
| 6. Evidence requirements | With a new learner, open Skill Gaps or the dashboard. Show a missing critical topic and why the readiness value is unavailable. |
| 7. Numerical readiness | On the demo account choose Backend Developer as target. Before the viva, complete one 10-question set for each required positive-weight topic visible in Skill Gaps. Use the displayed distinct-response counts to verify eligibility. When coverage and critical-topic gates pass, open the real index, coverage and calculation dialog. |
| 8. Gaps and alignment | Compare two career profiles, current versus target proficiency and at least one unmeasured competency. |
| 9. Recommendations | Show why a recommendation appears. Open linked adaptive practice and examine unseen and repeated question counts. |
| 10. Learning plan | Generate a one-week plan. Reschedule one pending task. Show a manual task and a linked assessment whose submission verifies completion. |
| 11. Faculty analytics | Sign in as scoped faculty. Choose Synthetic computing cohort and publish its monthly report after enrollment. Show preparation search, the cohort scope and denominators. |
| 12. Placement officer analytics | Show department and batch analytics, the separate authorized small and empty cohorts, and the suppression notice. |
| 13. Training | In the scoped staff view create and publish an assessment-linked SQL diagnostic covering today's UTC date. As student open Assigned Training and finalize the linked attempt. Return to staff participation to explain verified completion. |
| 14. Institutional report | Open the published report, run the print view, and download the authorized CSV. Contrast an available measure with one withheld under the privacy rule. |
| 15. Themes and mobile | Switch Dark → Light → System, refresh, then use browser device emulation at 390 px. Open the drawer using Enter and close it with Escape. |
| 16. Production | Explain the same-origin Caddy gateway, private FastAPI and PostgreSQL, strict cookie policy, readiness endpoint, migrations and protected backups. Show the local config rather than needing public hosting for the viva. |

The synthetic benchmark in the screenshot shows a prepared account with an actual calculated score over synthetic scored responses. An examiner can also replay the configurable examples in the methodology. [Worked examples](phase-5-methodology.md#worked-examples-using-synthetic-inputs)

## Technical viva

| Question | Answer |
| --- | --- |
| Why this project? | To turn disconnected practice results into explainable study decisions and support educator-led cohort training. |
| How do the frontend and backend interact? | React sends typed JSON requests under `/api/v1`. FastAPI validates them, checks the session and scope, and applies database transactions. |
| Why PostgreSQL? | It gives persistent relational data, constraints, row locks, transactional submissions, reliable access checks and versioned migrations. |
| How is sign-in secured? | Argon2id hashes passwords. PostgreSQL stores a digest of a random expiring token. The browser carries the token in an HttpOnly cookie and sends it only as allowed by the cookie policy. |
| How is an objective assessment scored? | The server compares saved option indexes with snapshotted keys and reports correct, incorrect and unanswered counts. Score uses all questions, accuracy uses answered questions. |
| How is readiness different from score? | The latest eligible responses produce weighted topic proficiency. Role targets and weights produce attainment. Coverage and critical-topic gates determine whether an index can be shown. |
| Why deduplicate? | Repeat attempts can improve familiarity but do not add independent question coverage. One stable ID supplies its latest valid answer. |
| How are recommendations generated? | Deterministic rules rank missing critical evidence, weighted gaps, prerequisites, observed recruitment evidence and maintenance. Each action carries its reason. |
| What limits staff access? | A valid session, correct role and active cohort or institution grant are required. Named support and training permissions are separate. Publications apply group-size and complementary suppression. |
| What can the system predict? | The index describes attainment of internal preparation benchmarks. Validity for real hiring, workplace performance and long-term success requires a separate study. |

[Project report](project-report.md) · [Deployment guide](deployment.md)
