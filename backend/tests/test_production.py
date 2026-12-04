from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import health
from app.config import Settings
from app.main import create_app

SITE = "https://skillion.example.org"


@pytest.mark.parametrize("options", [
    {"allowed_origins": ("http://localhost:5173",)},
    {"allowed_origins": (SITE, "https://other.example.org")},
    {"allowed_origins": (f"{SITE}:443",)},
    {"allowed_origins": (f"{SITE}/api",)},
    {"allowed_origins": ("https://example.org:banana",)},
    {"cookie_secure": False},
    {"db_host": "database.example.org", "db_sslmode": "require"},
    {"db_host": "database.example.org", "db_sslmode": "verify-full"},
])
def test_production_configuration_fails_closed(options):
    config = dict(environment="production", allowed_origins=(SITE,), db_user="skillion_app",
                  db_password=token_urlsafe(24), db_password_file=None, db_host="db", cookie_secure=True)
    with pytest.raises(ValidationError):
        Settings(**(config | options), _env_file=None)


def test_password_file_is_private_and_managed_database_requires_ca(tmp_path, monkeypatch):
    monkeypatch.delenv("SKILLION_DB_PASSWORD_FILE", raising=False)
    monkeypatch.delenv("SKILLION_DB_PASSWORD", raising=False)
    passfile = tmp_path / "secret"
    secret = token_urlsafe(24)
    passfile.write_bytes((secret + "\r\n").encode())
    ca = tmp_path / "ca.crt"
    ca.write_text("fixture path only", encoding="utf-8")
    settings = Settings(
        environment="production", allowed_origins=(SITE,), db_user="app", db_host="postgres.example.org",
        db_password_file=passfile, db_sslmode="verify-full", db_sslrootcert=ca, cookie_secure=True, _env_file=None,
    )
    assert settings.database_url.password == secret and secret not in repr(settings)
    assert settings.production and settings.cookie_name == "__Host-skillion_session"
    with pytest.raises(ValidationError):
        Settings(db_user="skillion_app", db_password="two sources", db_password_file=passfile, _env_file=None)


def production_settings(settings):
    return Settings(**(settings.model_dump() | {
        "environment": "production", "allowed_origins": (SITE,), "cookie_secure": True,
    }), _env_file=None)


def test_production_auth_and_hardening(client, settings, monkeypatch):
    config = production_settings(settings)
    headers = {"Origin": SITE, "X-Skillion-Request": "1"}
    email = "production-fixture@example.org"
    password = token_urlsafe(24)
    app = create_app(config)
    with TestClient(app, base_url=SITE) as browser:
        assert browser.get("/docs").status_code == 404
        assert browser.get("/openapi.json").status_code == 404
        assert browser.get("/api/v1/health/ready").json() == {"status": "ok"}
        assert browser.get("http://skillion.example.org/api/v1/health", headers={"X-Forwarded-Proto": "https"}).status_code == 400
        assert browser.get("https://untrusted.example.org/api/v1/health").status_code == 400
        assert browser.get("/api/v1/auth/me").status_code == 401
        assert "access-control-allow-origin" not in browser.get("/api/v1/health", headers={"Origin": "https://untrusted.example.org"}).headers
        registration = {"full_name": "Synthetic Production Learner", "email": email, "password": password}
        assert browser.post("/api/v1/auth/register", json=registration).status_code == 403
        assert browser.post("/api/v1/auth/register", headers=headers, json=registration).status_code == 201
        login = browser.post("/api/v1/auth/login", headers=headers, json={"email": email, "password": password})
        assert login.status_code == 200
        cookie = login.headers["set-cookie"]
        assert cookie.startswith("__Host-skillion_session=")
        assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"))
        assert "Domain=" not in cookie
        assert "'none'" in login.headers["content-security-policy"]
        assert login.headers["x-frame-options"] == "DENY"
        assert login.headers["strict-transport-security"] == "max-age=31536000"
        assert login.headers["cache-control"] == "no-store"
        assert browser.get("/api/v1/auth/me").json()["email"] == email
        assert browser.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert browser.get("/api/v1/auth/me").status_code == 401
        monkeypatch.setattr(health, "schema_is_current", lambda connection: False)
        stale = browser.get("/api/v1/health/ready")
        assert stale.status_code == 503 and "alembic" not in stale.text.lower()


def test_loopback_can_probe_but_cannot_authenticate(settings, engine):
    with TestClient(create_app(production_settings(settings)),
                    base_url="http://127.0.0.1:8000", client=("127.0.0.1", 5200)) as browser:
        assert browser.get("/api/v1/health/ready").status_code == 200
        assert browser.get("/api/v1/auth/me").status_code == 400
    with TestClient(create_app(production_settings(settings)),
                    base_url="http://127.0.0.1:8000", client=("192.0.2.2", 5200)) as browser:
        assert browser.get("/api/v1/health/ready").status_code == 400


def test_password_worker_limit_releases_capacity(client, settings):
    slots = client.app.state.password_slots
    for _ in range(settings.password_workers):
        assert slots.acquire(blocking=False)
    credentials = {"email": "unknown-account@example.org", "password": token_urlsafe(24)}
    try:
        busy = client.post("/api/v1/auth/login", json=credentials)
        assert busy.status_code == 503 and busy.headers["retry-after"] == "3"
        assert client.get("/api/v1/health/ready").status_code == 200
    finally:
        for _ in range(settings.password_workers):
            slots.release()
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 401
    assert slots.acquire(blocking=False)
    slots.release()
