# Skillion on Render Free and Neon

This patch serves the existing React build and FastAPI API from one Render Docker web service. Render serves HTTPS on the assigned `.onrender.com` hostname and forwards requests to one Uvicorn worker on `PORT`. Keep this deployment on the public-only Free service. Its trust boundary relies on Render routing public traffic through Cloudflare and excluding inbound private traffic on the Free plan. Revisit the proxy configuration before adding another ingress path or a custom domain. [Render web services](https://render.com/docs/web-services) · [Private network restrictions](https://render.com/docs/private-network) · [Render guidance on Cloudflare's client address](https://render.com/articles/host-pocketbase-on-render#client-ip-and-trusted-proxy-headers)

The deployment adapter derives the sole trusted origin from `RENDER_EXTERNAL_HOSTNAME`, checks every Host, and sets the application scheme to HTTPS based on Render's ingress. Uvicorn's generic proxy-header processing is disabled. For rate limiting the adapter uses the single valid `CF-Connecting-IP` from that ingress, with the socket peer as fallback. The existing SameSite, Secure, HttpOnly session, CSRF checks and API security headers remain in use. The static build uses the Phase 7 content policy. HTML and non-fingerprinted assets are revalidated. Fingerprinted assets can be cached. Request bodies submitted to the API are limited to 256 KiB.

## 1. Apply the patch to the Phase 7 Git checkout

In PowerShell, set the full path to the existing repository containing the Phase 7 `backend` and `frontend` folders. The commands assume the patch ZIP is in Downloads. The existing `.dockerignore` is the only file replaced by the patch. Review its diff if you have already customized it.

```powershell
$repo = Read-Host 'Full path to your Phase 7 Git checkout'
Set-Location -LiteralPath $repo
git status --short
if ($LASTEXITCODE -ne 0) { throw 'Open your existing Phase 7 Git checkout first.' }

$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_7_Render_Patch.zip'
$patch = Join-Path $env:TEMP ('skillion-render-patch-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $zip -DestinationPath $patch
New-Item -ItemType Directory -Path 'deploy\render' -Force | Out-Null

$files = @(
    'Dockerfile'
    '.dockerignore'
    'render.yaml'
    'deploy/render/entrypoint.py'
    'deploy/render/neon-runtime-grants.sql'
    'deploy/render/README.md'
)
foreach ($file in $files) {
    Copy-Item -LiteralPath (Join-Path $patch $file) -Destination $file -Force
}
git add -- @files
git diff --cached --check -- @files
if ($LASTEXITCODE -ne 0) { throw 'Review the Git diff before committing.' }
git diff --cached --stat -- @files
git commit --only -m 'Deploy Skillion Phase 7 on Render with Neon' -- @files
if ($LASTEXITCODE -ne 0) { throw 'Deployment commit failed.' }
git push -u origin HEAD
```

Point Render at the branch you push. The project root, `Dockerfile` and `render.yaml` belong beside `backend` and `frontend`. If the ZIP is your only project copy, put the Phase 7 source into your Git repository first. Review Git staging for private configuration before publishing a baseline.

## 2. Create the Neon database and restricted role

In a dedicated Neon Free project, select PostgreSQL 18 and use the direct host from **Connect**, with connection pooling switched off. Keep the project's existing owner role for database setup. Create the application role with SQL. Neon roles created through its Console, API or CLI receive membership in `neon_superuser` by default. A SQL-created role has only the roles and grants you explicitly assign. [Neon role management](https://neon.com/docs/manage/roles) · [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)

Open a dedicated PowerShell terminal at the Git repository root. These commands export a temporary PEM bundle from Windows' trusted certificates for `psql` and the Python migration tools. The Render image uses its own Debian CA bundle. Use the full PostgreSQL binary path if `psql` is unavailable on PATH. [Neon secure connections](https://neon.com/docs/connect/connect-securely) · [PostgreSQL verify-full](https://www.postgresql.org/docs/18/libpq-ssl.html)

```powershell
$repo = (Get-Location).Path
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$psql = Join-Path $pgBin 'psql.exe'
$py = Join-Path $repo 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    python -m venv (Join-Path $repo 'backend\.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
}
& $py -m pip install -r (Join-Path $repo 'backend\requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install backend dependencies.' }

$neonHost = Read-Host 'Neon direct hostname only, without a URL or port'
if ($neonHost -notmatch '^ep-[a-z0-9-]+\.[a-z0-9.-]+\.neon\.tech$' -or $neonHost -match '-pooler\.') {
    throw 'Use the direct Neon endpoint hostname from Connect.'
}
$neonOwner = Read-Host 'Neon database owner role'
$ca = Join-Path $env:TEMP ('skillion-neon-ca-' + [guid]::NewGuid().ToString('N') + '.pem')
& $py -c "import ssl, sys; from pathlib import Path; roots = ssl.create_default_context().get_ca_certs(binary_form=True); assert roots, 'The Windows trust store has no usable certificates'; Path(sys.argv[1]).write_text(''.join(map(ssl.DER_cert_to_PEM_cert, roots)), encoding='ascii')" $ca
if ($LASTEXITCODE -ne 0) { throw 'Could not export the trusted CA certificates.' }

$env:PGSSLMODE = 'verify-full'
$env:PGSSLROOTCERT = $ca
$env:PGCHANNELBINDING = 'require'
& $psql -X -h $neonHost -p 5432 -U $neonOwner -d neondb -W -v ON_ERROR_STOP=1
```

Use your project's initial database in place of `neondb` if it has a different name. At the hidden prompt, enter the Neon owner's password. The following SQL is for a new deployment. At `\password`, enter a strong password generated for `skillion_app`. Use that password in Render later. An existing Neon database and role can skip creation and proceed to verification, backup and migrations.

```sql
CREATE ROLE skillion_app
    LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
\password skillion_app

CREATE DATABASE skillion_db;
SELECT pg_has_role('skillion_app', 'neon_superuser', 'MEMBER') AS neon_superuser_member;
\q
```

The membership result must be false. The owner login that created the database owns it and performs schema operations. Preserve the local Windows `skillion_db` separately.

## 3. Migrate and seed from Windows

Run this stage from the same dedicated terminal before the first Render deploy. On an existing Neon database, back up first. Save and verify the archive outside Git. You may skip this backup block for a newly created empty database.

```powershell
$backupFolder = Join-Path $env:LOCALAPPDATA 'Skillion\NeonBackups'
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$backup = Join-Path $backupFolder ('skillion_neon_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.dump')
& (Join-Path $pgBin 'pg_dump.exe') -h $neonHost -p 5432 -U $neonOwner -d skillion_db -W --format=custom "--file=$backup"
if ($LASTEXITCODE -ne 0) { throw 'Neon backup failed.' }
& (Join-Path $pgBin 'pg_restore.exe') --list $backup
if ($LASTEXITCODE -ne 0) { throw 'Could not read the Neon backup archive.' }
```

Use the Neon owner for this maintenance session only. The environment overrides explicitly target Neon and keep your existing `backend\.env` intact. The password is read at a hidden prompt. This block restores the previous terminal settings when it exits.

```powershell
$overrides = @{
    SKILLION_ENVIRONMENT = 'development'
    SKILLION_DB_HOST = $neonHost
    SKILLION_DB_PORT = '5432'
    SKILLION_DB_NAME = 'skillion_db'
    SKILLION_DB_USER = $neonOwner
    SKILLION_DB_SSLMODE = 'verify-full'
    SKILLION_DB_SSLROOTCERT = $ca
}
$oldValues = @{}
foreach ($name in (@($overrides.Keys) + @('SKILLION_DB_PASSWORD'))) {
    $oldValues[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
$ownerPassword = Read-Host 'Neon owner password for this maintenance session' -AsSecureString
Push-Location -LiteralPath (Join-Path $repo 'backend')
try {
    foreach ($name in $overrides.Keys) {
        [Environment]::SetEnvironmentVariable($name, [string]$overrides[$name], 'Process')
    }
    $env:SKILLION_DB_PASSWORD = [System.Net.NetworkCredential]::new('', $ownerPassword).Password

    & $py -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Neon migration failed.' }
    & $py -m alembic current
    if ($LASTEXITCODE -ne 0) { throw 'Could not verify the schema revision.' }
    & $py -m app.assessment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Assessment seed failed.' }
    & $py -m app.recruitment.seed
    if ($LASTEXITCODE -ne 0) { throw 'Recruitment seed failed.' }
    & $py -m app.intelligence.seed
    if ($LASTEXITCODE -ne 0) { throw 'Career profile seed failed.' }
}
finally {
    foreach ($name in $oldValues.Keys) {
        [Environment]::SetEnvironmentVariable($name, $oldValues[$name], 'Process')
    }
    Remove-Variable ownerPassword -ErrorAction SilentlyContinue
    Pop-Location
}

& $psql -X -h $neonHost -p 5432 -U $neonOwner -d skillion_db -W -v ON_ERROR_STOP=1 -f (Join-Path $repo 'deploy\render\neon-runtime-grants.sql')
if ($LASTEXITCODE -ne 0) { throw 'Runtime role grants failed.' }
& $psql -X -h $neonHost -p 5432 -U skillion_app -d skillion_db -W -v ON_ERROR_STOP=1 -c "SELECT current_database(), current_user, pg_has_role(current_user, 'neon_superuser', 'MEMBER') AS elevated_member, has_schema_privilege(current_user, 'public', 'CREATE') AS schema_create, version_num FROM alembic_version;"
if ($LASTEXITCODE -ne 0) { throw 'Could not connect as the restricted role.' }
```

Expect `skillion_db`, `skillion_app`, false for both permission checks, and revision `20261203_0005`. Close the dedicated terminal after maintenance. Use your normal local terminal for Windows development.

The three catalogues use stable identifiers and can be seeded repeatedly. Run migrations, seeds and the grant script before deploying a release that needs them. A Free web service does not provide a paid pre-deploy command or shell. Startup reads the schema revision and connects as `skillion_app`. It never migrates or seeds. This keeps database-owner credentials out of Render and avoids changing data during cold starts. For future migrations, confirm that the currently serving release is compatible with the migration before applying it. [Render deploy stages](https://render.com/docs/deploys) · [Render Free limitations](https://render.com/docs/free)

## 4. Configure Render

From Render choose **New → Blueprint**, select the repository and pushed branch, and use `render.yaml` at the repository root. Confirm the web service is on the **Free** plan. Provide the Neon **direct hostname** and the private `skillion_app` password at the Blueprint prompts. The region is Singapore. You can choose another supported region before creating the service if it is closer to your Neon compute.

For an existing Render Docker service, apply the equivalent settings manually. Use Docker with `./Dockerfile` and the repository root as the Docker context. Leave **Docker Command** empty so the image's command is used. Configure **Health Check Path** as `/api/v1/health/ready`. Use one instance and turn automatic deploys off so maintenance can precede a release.

| Name | Value in Render |
| --- | --- |
| `SKILLION_ENVIRONMENT` | `production` |
| `SKILLION_COOKIE_SECURE` | `true` |
| `SKILLION_PASSWORD_WORKERS` | `1` |
| `SKILLION_DB_HOST` | Your direct Neon hostname, without any URL, path, port or `-pooler` suffix |
| `SKILLION_DB_PORT` | `5432` |
| `SKILLION_DB_NAME` | `skillion_db` |
| `SKILLION_DB_USER` | `skillion_app` |
| `SKILLION_DB_PASSWORD` | The private application-role password you set with `\password` |
| `SKILLION_DB_SSLMODE` | `verify-full` |
| `SKILLION_DB_SSLROOTCERT` | `/etc/ssl/certs/ca-certificates.crt` |
| `PGCHANNELBINDING` | `require` |

Render supplies `RENDER=true`, `RENDER_EXTERNAL_HOSTNAME` and `PORT`. The app derives `SKILLION_ALLOWED_ORIGINS` from the hostname. Leave `SKILLION_DB_PASSWORD_FILE` and `SKILLION_ALLOWED_ORIGINS` unset on Render. Keep database passwords in the Render configuration. The Dockerfile does not read database settings as build arguments or put them into layers. Render automatically supplies environment variables as build arguments, so avoid adding an `ARG` that consumes the password. [Render Docker builds](https://render.com/docs/docker) · [Render environment variables](https://render.com/docs/environment-variables)

The single worker permits one simultaneous Argon2 operation with the existing 64 MiB settings. Uvicorn bounds concurrency at 32. A timed attempt still uses the database deadline when the instance sleeps or restarts. Free Render can sleep after 15 idle minutes. Neon can also suspend idle compute. Readiness probes and the timed-assessment worker query the database while the web service is running, so check your Neon usage against its Free allowance. [Render free compute](https://render.com/docs/free) · [Neon plans](https://neon.com/docs/introduction/plans) · [Neon scale to zero](https://neon.com/docs/introduction/scale-to-zero)

## 5. Verify the deployed service

After Render reports a healthy deploy, enter its assigned origin, including `https://` and without a trailing slash.

```powershell
$origin = Read-Host 'Render public origin, for example https://skillion.onrender.com'
curl.exe -fS "$origin/api/v1/health/ready"
curl.exe -sSI "$origin/"
curl.exe -sS -o NUL -w '%{http_code}\n' "$origin/api/v1/auth/me"
```

Readiness returns `{"status":"ok"}` and an anonymous session check returns `401`. Confirm HSTS and the content policy on the landing page. In the browser, register or log in, refresh, and open the dashboard. Inspect the `__Host-skillion_session` cookie flags in Developer Tools. Use the frontend and API under the same assigned hostname.

If readiness fails, confirm the app role's access to `alembic_version`, the installed revision and the Neon region and hostname. If TLS validation fails, verify the direct hostname and trusted CA before retrying. If login reports an invalid origin, open the public HTTPS hostname and remove custom domain or forward-proxy overrides. A Render HTTP health check uses the verified custom domain as its Host when one exists, so keep the default `.onrender.com` hostname for this patch. [Render health checks](https://render.com/docs/health-checks)

## Local development

Use your existing Windows Uvicorn and Vite commands and the private local `backend\.env` from Phase 7. The Render entrypoint and Blueprint are separate from local startup. The earlier Compose and Caddy deployment files still have the build inputs required by their existing contexts.

## Executed verification

The staged runtime built the React bundle and ran the image's startup command on a non-default port. Disposable PostgreSQL 18.7 verified the CA and hostname with channel binding, rejected a hostname mismatch, migrated to `20261203_0005`, and seeded twice without duplicates. The grant script ran twice. The application login could write application records, read the revision and had neither schema-create permission nor `neon_superuser` membership.

Local HTTP tests covered readiness, strict Host validation, CSRF, session flags, trusted client-IP handling, cache and content-security headers, and the chunked request limit. Chromium behind a local TLS proxy passed registration, login, refresh, assessment navigation and logout without a content-policy violation.

The verification environment blocked the BuildKit Unix socket. The full Docker image build and live Render/Neon deployment still require verification. If you already have Docker Desktop, build the image from the repository root with `docker build --file .\Dockerfile --tag skillion:render .`. The build uses no database credentials.
