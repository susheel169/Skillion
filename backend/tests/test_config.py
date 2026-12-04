from secrets import token_urlsafe

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_loads_windows_dotenv_without_putting_password_in_url_repr(tmp_path, monkeypatch):
    password = token_urlsafe(24) + "@:%"
    monkeypatch.delenv("SKILLION_DB_PASSWORD", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"SKILLION_DB_PASSWORD={password}\n", encoding="utf-8-sig")
    settings = Settings(db_user="skillion_app", _env_file=env_file)
    assert settings.database_url.password == password
    assert password not in str(settings.database_url)
    assert password not in repr(settings)


@pytest.mark.parametrize(
    ("origin", "secure"),
    [("https://*.example.org", True), ("http://skillion.example.org", True), ("https://skillion.example.org", False)],
)
def test_non_loopback_origins_require_exact_https_and_secure_cookies(origin, secure):
    with pytest.raises(ValidationError):
        Settings(db_user="skillion_app", db_password=token_urlsafe(24), allowed_origins=(origin,), cookie_secure=secure)
