from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.cli import provision_staff
from app.main import create_app
from app.models import AuthRateLimit, LoginSession, StudentProfile, User, UserRole
from app.services.security import session_digest

API = "/api/v1"
REGISTER = f"{API}/auth/register"
LOGIN = f"{API}/auth/login"
LOGOUT = f"{API}/auth/logout"
ME = f"{API}/auth/me"
PROFILE = f"{API}/students/me"
FACULTY = f"{API}/faculty/analytics/access"
STUDENT = {"full_name": "Student Example", "email": "student@example.org", "password": token_urlsafe(24)}
OTHER_STUDENT = {"full_name": "Another Student", "email": "other@example.org", "password": STUDENT["password"]}
PROFILE_DATA = {
    "full_name": "Updated Student",
    "email": STUDENT["email"],
    "roll_number": "23-CSE/001",
    "college": "Example Institute of Technology",
    "department": "Computer Science and Engineering",
    "graduation_year": 2027,
    "cgpa": "7.30",
    "preferred_languages": ["Java", "Python"],
    "technical_skills": ["SQL", "React"],
    "target_job_roles": ["Backend Developer", "QA Engineer"],
}


def register(client, student=STUDENT):
    return client.post(REGISTER, json=student)


def login(client, student=STUDENT, password=None):
    return client.post(LOGIN, json={"email": student["email"], "password": password or student["password"]})


def test_registration_login_hash_and_profile_created(client, engine, settings):
    registration = register(client)
    assert registration.status_code == 201, registration.text
    account = registration.json()
    assert set(account) == {"id", "email", "full_name", "role"}
    assert account["role"] == "student"
    assert UUID(account["id"]).version == 4
    assert client.get(ME).status_code == 401

    signed_in = login(client)
    assert signed_in.status_code == 200, signed_in.text
    assert signed_in.json() == account
    assert signed_in.headers["cache-control"] == "no-store"
    cookie = signed_in.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    assert client.get(ME).json() == account
    profile = client.get(PROFILE).json()
    assert profile["user"] == account
    assert profile["technical_skills"] == []
    assert profile["cgpa"] is None
    assert profile["created_at"] and profile["updated_at"]

    raw_session = client.cookies.get(settings.cookie_name)
    with Session(engine) as db:
        user = db.get(User, UUID(account["id"]))
        assert user.password_hash.startswith("$argon2id$")
        assert STUDENT["password"] not in user.password_hash
        assert db.get(StudentProfile, user.id) is not None
        stored = db.scalar(select(LoginSession))
        assert stored.token_digest == session_digest(raw_session)
        assert stored.token_digest != raw_session
        assert stored.expires_at > stored.created_at


def test_duplicate_email_is_case_insensitive(client, engine):
    assert register(client).status_code == 201
    duplicate = register(client, {**STUDENT, "email": "STUDENT@EXAMPLE.ORG"})
    assert duplicate.status_code == 409
    assert "already uses" in duplicate.json()["detail"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(StudentProfile)) == 1


def test_concurrent_registration_creates_one_account_and_profile(client, engine, settings):
    both_ready = Barrier(2, timeout=5)
    headers = dict(client.headers)

    def attempt(email: str) -> int:
        with TestClient(create_app(settings), headers=headers) as other_client:
            both_ready.wait()
            return register(other_client, {**STUDENT, "email": email}).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        codes = sorted(workers.map(attempt, [STUDENT["email"], STUDENT["email"].upper()]))
    assert codes == [201, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(StudentProfile)) == 1


def test_bad_credentials_have_the_same_response(client):
    assert register(client).status_code == 201
    wrong = login(client, password="invalid password")
    unknown = login(client, OTHER_STUDENT)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Email or password is incorrect."}
    assert not client.cookies


@pytest.mark.parametrize(
    "invalid",
    [
        {"email": "not-an-email"},
        {"full_name": " "},
        {"password": "too short"},
        {"role": "placement_officer"},
    ],
)
def test_invalid_registration_is_rejected_without_echoing_input(client, invalid):
    response = register(client, {**STUDENT, **invalid})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] in invalid
    assert "input" not in response.json()["detail"][0]
    assert STUDENT["password"] not in response.text


def test_anonymous_access_is_denied(client):
    for path in (ME, PROFILE, FACULTY):
        assert client.get(path).status_code == 401
    assert client.put(PROFILE, json=PROFILE_DATA).status_code == 401
    assert client.get(f"{API}/health").json() == {"status": "ok"}


def test_student_can_update_profile_with_persistence_and_isolation(client, settings):
    account = register(client).json()
    assert login(client).status_code == 200
    response = client.put(PROFILE, json=PROFILE_DATA)
    assert response.status_code == 200, response.text
    saved = response.json()
    for name, value in PROFILE_DATA.items():
        if name not in ("full_name", "email"):
            assert saved[name] == value
    assert saved["user"]["id"] == account["id"]
    assert saved["user"]["full_name"] == PROFILE_DATA["full_name"]
    assert saved["updated_at"] > saved["created_at"]
    assert client.get(ME).json()["full_name"] == PROFILE_DATA["full_name"]

    with TestClient(create_app(settings), cookies={settings.cookie_name: client.cookies.get(settings.cookie_name)}) as restarted:
        assert restarted.get(PROFILE).json() == saved

    assert client.post(LOGOUT).status_code == 204
    assert register(client, OTHER_STUDENT).status_code == 201
    assert login(client, OTHER_STUDENT).status_code == 200
    other_profile = client.get(PROFILE).json()
    assert other_profile["user"]["id"] != account["id"]
    assert other_profile["cgpa"] is None


@pytest.mark.parametrize(
    "invalid",
    [
        {"cgpa": "10.01"},
        {"cgpa": "7.301"},
        {"roll_number": "invalid roll number"},
        {"graduation_year": "2027"},
        {"graduation_year": 2101},
        {"college": "College\nName"},
        {"department": "C"},
        {"technical_skills": ["SQL", "sql"]},
        {"technical_skills": ["Unverified"], "verified_skills": ["Pretend"]},
        {"preferred_languages": [str(i) for i in range(13)]},
        {"role": "faculty"},
    ],
)
def test_profile_rejects_invalid_or_untrusted_fields(client, invalid):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    response = client.put(PROFILE, json={**PROFILE_DATA, **invalid})
    assert response.status_code == 422, response.text
    assert response.json()["detail"][0]["field"] in invalid
    assert client.get(PROFILE).json()["roll_number"] is None


def test_email_change_requires_password_and_respects_uniqueness(client):
    assert register(client).status_code == 201
    assert register(client, OTHER_STUDENT).status_code == 201
    assert login(client).status_code == 200
    changed = {**PROFILE_DATA, "email": "new-address@example.org"}
    assert client.put(PROFILE, json=changed).status_code == 400
    assert client.put(PROFILE, json={**changed, "current_password": "incorrect"}).status_code == 400
    taken = {**changed, "email": OTHER_STUDENT["email"], "current_password": STUDENT["password"]}
    assert client.put(PROFILE, json=taken).status_code == 409
    assert client.get(PROFILE).json()["user"]["email"] == STUDENT["email"]

    changed["current_password"] = STUDENT["password"]
    response = client.put(PROFILE, json=changed)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["email"] == changed["email"]
    assert "current_password" not in response.text
    assert client.post(LOGOUT).status_code == 204
    assert login(client).status_code == 401
    assert login(client, {**STUDENT, "email": changed["email"]}).status_code == 200


@pytest.mark.parametrize("role", [UserRole.FACULTY, UserRole.PLACEMENT_OFFICER])
def test_staff_cli_and_role_permissions(client, engine, settings, monkeypatch, role):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    assert client.get(FACULTY).status_code == 403
    assert client.post(LOGOUT).status_code == 204

    staff = {**STUDENT, "email": f"{role.value}@example.org"}
    entries = iter([staff["full_name"], staff["email"]])
    monkeypatch.setattr("sys.argv", ["provision_staff", "--role", role.value])
    monkeypatch.setattr("builtins.input", lambda _: next(entries))
    monkeypatch.setattr(provision_staff, "getpass", lambda _: staff["password"])
    monkeypatch.setattr(provision_staff, "Settings", lambda: settings)
    assert provision_staff.main() == 0

    assert login(client, staff).json()["role"] == role.value
    assert client.get(FACULTY).json() == {"allowed": True}
    assert client.get(PROFILE).status_code == 403
    assert client.put(PROFILE, json=PROFILE_DATA).status_code == 403
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(StudentProfile)) == 1


def test_session_expiry_rotation_and_logout(client, engine, settings):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    token = client.cookies.get(settings.cookie_name)
    assert login(client).status_code == 200
    replacement = client.cookies.get(settings.cookie_name)
    assert replacement != token

    with TestClient(create_app(settings)) as replay:
        replay.cookies.set(settings.cookie_name, token)
        assert replay.get(ME).status_code == 401
        replay.cookies.set(settings.cookie_name, replacement)
        assert replay.get(ME).status_code == 200
        with engine.begin() as connection:
            connection.execute(
                update(LoginSession)
                .where(LoginSession.token_digest == session_digest(replacement))
                .values(created_at=func.now() - timedelta(hours=2), expires_at=func.now() - timedelta(hours=1))
            )
        assert replay.get(ME).status_code == 401
        assert client.get(PROFILE).status_code == 401

        assert login(client).status_code == 200
        valid_until_logout = client.cookies.get(settings.cookie_name)
        replay.cookies.set(settings.cookie_name, valid_until_logout)
        assert replay.get(ME).status_code == 200
        assert client.post(LOGOUT).status_code == 204
        assert client.cookies.get(settings.cookie_name) is None
        assert replay.get(ME).status_code == 401

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LoginSession)) == 0


def test_https_cookie_uses_secure_host_prefix(client, settings):
    assert register(client).status_code == 201
    https = settings.model_copy(update={"allowed_origins": ("https://skillion.example.org",), "cookie_secure": True})
    with TestClient(
        create_app(https),
        base_url="https://skillion.example.org",
        headers={"Origin": "https://skillion.example.org", "X-Skillion-Request": "1"},
    ) as secure_client:
        response = login(secure_client)
        assert response.status_code == 200, response.text
        assert response.headers["set-cookie"].startswith("__Host-skillion_session=")
        assert "; Secure" in response.headers["set-cookie"]
        assert "Domain=" not in response.headers["set-cookie"]
        assert secure_client.get(ME).status_code == 200
        assert secure_client.post(LOGOUT).status_code == 204
        assert secure_client.cookies.get(https.cookie_name) is None
        assert secure_client.get(ME).status_code == 401


def test_csrf_guard_and_cors_allowlist(client):
    assert client.post(REGISTER, json=STUDENT, headers={"Origin": "http://localhost.example.org"}).status_code == 403
    header = client.headers.pop("X-Skillion-Request")
    assert register(client).status_code == 403
    client.headers["X-Skillion-Request"] = header
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    assert client.put(PROFILE, json=PROFILE_DATA, headers={"Origin": "null"}).status_code == 403
    assert client.post(LOGOUT, headers={"Origin": "http://untrusted.example.org"}).status_code == 403
    origin = client.headers.pop("Origin")
    assert client.post(LOGOUT).status_code == 403
    client.headers["Origin"] = origin

    preflight = {
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "Content-Type, X-Skillion-Request",
    }
    allowed = client.options(PROFILE, headers=preflight)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == origin
    assert allowed.headers["access-control-allow-credentials"] == "true"
    denied = client.options(PROFILE, headers={**preflight, "Origin": "https://untrusted.example.org"})
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers


def test_login_limit_shared_across_app_instances_and_expires(client, engine, settings):
    assert register(client).status_code == 201
    for _ in range(8):
        assert login(client, password="incorrect password").status_code == 401
    with TestClient(create_app(settings), headers=dict(client.headers)) as second_app:
        blocked = login(second_app)
        assert blocked.status_code == 429
        assert 0 < int(blocked.headers["retry-after"]) <= 900
        with engine.begin() as connection:
            connection.execute(update(AuthRateLimit).values(expires_at=func.now() - timedelta(seconds=1)))
        assert login(second_app).status_code == 200


def test_registration_ip_rate_limit(client):
    assert register(client).status_code == 201
    for _ in range(7):
        assert register(client).status_code == 409
    assert register(client, OTHER_STUDENT).status_code == 429
