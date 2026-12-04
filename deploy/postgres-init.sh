#!/bin/sh
# Runs only when the official Postgres image initializes an empty volume.
set -eu

SKILLION_BOOTSTRAP_PASSWORD="$(cat /run/secrets/skillion_app_password)"
test -n "$SKILLION_BOOTSTRAP_PASSWORD"
export SKILLION_BOOTSTRAP_PASSWORD
psql -X --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 <<'SQL'
\getenv app_password SKILLION_BOOTSTRAP_PASSWORD
CREATE ROLE skillion_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'app_password';
CREATE DATABASE skillion_db OWNER skillion_app;
REVOKE CONNECT ON DATABASE skillion_db FROM PUBLIC;
SQL
unset SKILLION_BOOTSTRAP_PASSWORD
