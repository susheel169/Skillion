# Deployment and hosting

Caddy serves the built React files and forwards `/api/*` to FastAPI on one HTTPS origin. PostgreSQL runs inside a private Compose network or behind a managed database allowlist. Caddy publishes ports 80 and 443. The API and bundled database use private networks.

```mermaid
flowchart TD
    Browser["Browser"] -->|HTTPS| Gateway["Caddy"]
    Gateway -->|Static files| Frontend["Vite build"]
    Gateway -->|API requests| Api["FastAPI"]
    Api -->|SQLAlchemy and psycopg| Db["PostgreSQL"]
    Operator["Authorized operator"] -->|Alembic and seeds| Db
```

## Hosting options

| Option | Cost and resources | Operational details |
| --- | --- | --- |
| Windows localhost | Existing computer and PostgreSQL. No external hosting bill. | Suitable for a live demonstration. Keep the backend and Vite running. |
| One Ubuntu VM with bundled PostgreSQL | DigitalOcean Basic Regular, 1 vCPU, 2 GiB RAM, 50 GiB SSD and 2,000 GiB included outbound transfer, listed at US $12/month on 3 December 2026. Pricing may vary by region and tax. | No idle-sleep feature on a provisioned VM. A powered-off Droplet remains billable. Docker, the database and the app share capacity. Manage off-host backups separately. |
| VM plus managed PostgreSQL | VM charge plus the managed cluster charge. DigitalOcean lists basic single-node PostgreSQL from US $15/month with 1 GiB database RAM. | Confirm actual database storage, connection limits, PostgreSQL 18 availability, and backup retention for the selected plan. Configure TLS hostname verification and a client-IP allowlist. |

Skillion requires no paid APIs. Public DNS, the hosting account and any provider charges are managed by the operator. Caddy obtains and renews certificates with correct public DNS and open incoming ports. Preserve its certificate volume across restarts. Validate capacity with representative loads before increasing institutional use. [VM pricing](https://www.digitalocean.com/pricing/droplets) · [Droplet billing](https://docs.digitalocean.com/products/droplets/details/pricing/) · [Managed PostgreSQL pricing](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/) · [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)

## 1. Prepare on Windows

Build and run the local checklist first. Choose a public DNS hostname you control and an authorized Ubuntu host. Use the release ZIP and keep your Windows `backend\.env` and database on the local laptop. Enter your actual SSH user and VM address.

```powershell
$zip = Join-Path $env:USERPROFILE 'Downloads\Skillion_Phase_7.zip'
Get-FileHash -LiteralPath $zip -Algorithm SHA256
$server = Read-Host 'SSH user and public VM IP, for example operator@203.0.113.10'
scp $zip "$($server):~/Skillion_Phase_7.zip"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed.' }
ssh $server
```

Confirm the SSH fingerprint with the provider and use your existing SSH key. These commands transfer only the release ZIP.

## 2. Prepare the Ubuntu host

On an Ubuntu LTS host, install Docker Engine and Compose from Docker's apt repository. [Official Docker setup](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository)

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl unzip openssl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<SOURCES
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $VERSION_CODENAME
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
SOURCES
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version

umask 077
release_dir="$HOME/skillion-release-7"
test ! -e "$release_dir" || { echo "Choose a new extraction folder."; exit 1; }
unzip -q "$HOME/Skillion_Phase_7.zip" -d "$release_dir"
cd "$release_dir/skillion-phase-7"
```

Set the hostname's DNS **A** record to the VM's public IPv4. Add **AAAA** only for a reachable IPv6 address. In the provider firewall, allow TCP 80 and 443 publicly and restrict SSH to the operator's source address. Keep ports 5432 and 8000 private. In the environment file set `SKILLION_PUBLIC_HOST` to a hostname only. If the default `172.28.71.0/24` subnet conflicts with an existing network, change the subnet, the fixed Caddy IP and `FORWARDED_ALLOW_IPS` together.

## 3. First setup with bundled PostgreSQL

These commands initialize a **new** deployment. On updates, carry forward the existing production settings, database secrets and named volumes. The PostgreSQL image runs `postgres-init.sh` only for a new data directory. The script provisions `skillion_app` and `skillion_db`.

```bash
umask 077
install -d -m 0700 ops-secrets
cp -n deploy/production.env.example deploy/.env.production
test -s ops-secrets/postgres-admin || openssl rand -hex 32 > ops-secrets/postgres-admin
test -s ops-secrets/skillion-app || openssl rand -hex 32 > ops-secrets/skillion-app
chmod 644 ops-secrets/postgres-admin ops-secrets/skillion-app
chmod 600 deploy/.env.production
nano deploy/.env.production
```

Set `SKILLION_PUBLIC_HOST` and `SKILLION_ACME_EMAIL` in the private file. The containing secret directory has mode 0700. Individual files are readable by the unprivileged container users that mount them. Keep the release folder under the operator's private home. [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)

Run the following from the extracted project root after DNS and secrets are set.

```bash
set -e
sudo docker compose --env-file deploy/.env.production --profile bundled-db config --quiet
sudo docker compose --env-file deploy/.env.production --profile bundled-db up -d --wait db
sudo docker compose --env-file deploy/.env.production --profile bundled-db build api gateway
sudo docker compose --env-file deploy/.env.production --profile bundled-db run --rm --no-deps api python -m alembic upgrade head
sudo docker compose --env-file deploy/.env.production --profile bundled-db run --rm --no-deps api python -m alembic current
sudo docker compose --env-file deploy/.env.production --profile bundled-db run --rm --no-deps api python -m app.assessment.seed
sudo docker compose --env-file deploy/.env.production --profile bundled-db run --rm --no-deps api python -m app.recruitment.seed
sudo docker compose --env-file deploy/.env.production --profile bundled-db run --rm --no-deps api python -m app.intelligence.seed
sudo docker compose --env-file deploy/.env.production --profile bundled-db up -d --wait
sudo docker compose --env-file deploy/.env.production --profile bundled-db ps
```

The data volume mounts at `/var/lib/postgresql` as required by this PostgreSQL 18 image. The project name `skillion` keeps volumes stable across release folders. Start one deployment per named project. FastAPI readiness checks the schema revision. [PostgreSQL image](https://hub.docker.com/_/postgres) · [Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/)

```bash
read -rp "Skillion hostname: " skillion_host
curl --fail --show-error "https://$skillion_host/api/v1/health/ready"
curl -I "http://$skillion_host/"
curl -I "https://$skillion_host/"
```

Check the certificate, ready endpoint, HTTP redirect, response headers and the three sign-in workflows. Provision staff from an authorized host shell. Apply institution and cohort grants separately. [Institution administration](phase-6-reference.md#5-create-verified-memberships-and-staff-access)

```bash
sudo docker compose --env-file deploy/.env.production --profile bundled-db exec api \
  python -m app.cli.provision_staff --role faculty
sudo docker compose --env-file deploy/.env.production --profile bundled-db exec api \
  python -m app.cli.provision_staff --role placement_officer
```

## 4. Use managed PostgreSQL instead

Use a private PostgreSQL 18 endpoint where available. If your provider uses a public TLS endpoint, allowlist the VM's source IP. Connect as the provider's administrator over verified TLS and create a restricted application login and database. If the provider requires its console for role or database management, use that equivalent. The application role needs control of its own database schema for migration DDL.

```sql
CREATE ROLE skillion_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
\password skillion_app
CREATE DATABASE skillion_db OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db FROM PUBLIC;
```

Copy `deploy/production.env.example` to `deploy/.env.production` and set the public host, ACME contact, and managed database hostname, port, name and user. Use the documented DNS hostname that matches the provider certificate. Save the trusted provider CA as `ops-secrets/postgres-ca.crt` inside the private directory. [Managed PostgreSQL connection example](https://docs.digitalocean.com/products/databases/postgresql/how-to/connect/)

```bash
umask 077
install -d -m 0700 ops-secrets
cp -n deploy/production.env.example deploy/.env.production
nano deploy/.env.production
read -rsp "Managed application role password: " skillion_db_secret
printf '\n'
printf '%s\n' "$skillion_db_secret" > ops-secrets/skillion-app
unset skillion_db_secret
chmod 644 ops-secrets/skillion-app ops-secrets/postgres-ca.crt
chmod 600 deploy/.env.production
```

The override enables `verify-full` and mounts the CA. Run with the bundled profile off.

```bash
set -e
skillion_compose() { sudo docker compose --env-file deploy/.env.production -f compose.yml -f compose.managed.yml "$@"; }
skillion_compose config --quiet
skillion_compose build api gateway
skillion_compose run --rm --no-deps api python -m alembic upgrade head
skillion_compose run --rm --no-deps api python -m alembic current
skillion_compose run --rm --no-deps api python -m app.assessment.seed
skillion_compose run --rm --no-deps api python -m app.recruitment.seed
skillion_compose run --rm --no-deps api python -m app.intelligence.seed
skillion_compose up -d --wait
skillion_compose ps
```

Repeat the HTTPS and application checks above. Confirm the provider's backup and point-in-time recovery options, quota and retention. Verify restore access. Caddy remains the public TLS gateway in both modes.

## Backup and recovery

For Windows, the README creates a custom-format dump and lists its catalogue. To rehearse the restore, open the administrator `psql` prompt and create a separate empty database. Use a fresh name if the database already exists. Keep `$backup` and `$pgBin` from the README steps or set them to your backup and PostgreSQL executable paths.

```sql
CREATE DATABASE skillion_restore_check OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_restore_check FROM PUBLIC;
```

```powershell
& (Join-Path $pgBin 'pg_restore.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W --no-owner --no-privileges --exit-on-error --single-transaction -d skillion_restore_check "$backup"
if ($LASTEXITCODE -ne 0) { throw 'Restore rehearsal failed.' }
& (Join-Path $pgBin 'psql.exe') -h 127.0.0.1 -p 5432 -U skillion_app -W -d skillion_restore_check -c 'SELECT version_num FROM alembic_version;'
```

For bundled production PostgreSQL, back up before updating. Keep backups outside the code directory and preserve a protected off-host copy. Access is through the container's private Unix socket with peer authentication.

```bash
set -e
umask 077
install -d -m 0700 "$HOME/skillion-backups"
backup="$HOME/skillion-backups/skillion_db-$(date -u +%Y%m%dT%H%M%SZ).dump"
sudo docker compose --env-file deploy/.env.production --profile bundled-db exec -T -u postgres db \
  pg_dump -U postgres -d skillion_db --format=custom > "$backup"
sudo docker compose --env-file deploy/.env.production --profile bundled-db exec -T -u postgres db \
  pg_restore --list < "$backup"
sha256sum "$backup"
```

Test recovery in a clean database before attempting a production restore. Phase 7 retains revision `20261203_0005`. Reverting to the prior Windows project folder requires no schema downgrade.

## Operations and security

- Restart the bundled API and gateway with `sudo docker compose --env-file deploy/.env.production --profile bundled-db restart api gateway`. For the managed path, use `skillion_compose restart api gateway`.
- For an update, back up first. Extract separately, privately reuse the deployment env and secrets, build, apply migrations as a distinct maintenance step, then serve the new version. Preserve all volumes and the earlier release folder.
- If the API is unhealthy, run `docker compose ps` and `docker compose logs --tail=80 api gateway` with the corresponding env file and deployment mode. Check schema head, the PostgreSQL role, the mounted secret and TLS settings.
- Review backup and infrastructure log retention with the institution before storing real student data. Coordinate database password rotation and mounted-file changes in a maintenance window.
- Uvicorn trusts the fixed Caddy IP. For a CDN or extra proxy, explicitly configure and retest the trust chain before enabling it. [Caddy proxy trust](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) · [Uvicorn settings](https://www.uvicorn.org/settings/)

Production uses a `Secure`, `HttpOnly`, `SameSite=Strict`, `__Host-` session cookie. Same-origin writes check the origin and application header. FastAPI CORS and interactive docs are disabled in production. The gateway sets a self-hosted content policy and HSTS, the API serves private responses with `no-store`, and only fingerprinted assets receive immutable caching. Local development uses the documented loopback origins.

Public DNS, ACME issuance on the target host, firewalls, provider connectivity and operational backups require verification on the eventual deployment. [Executed release checks](phase-7-release.md)
