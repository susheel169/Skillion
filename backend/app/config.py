from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SKILLION_",
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
        hide_input_in_errors=True,
    )

    environment: Literal["development", "production"] = "development"
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = "skillion_db"
    db_user: str = Field(min_length=1)
    db_password: SecretStr | None = Field(default=None, min_length=1)
    db_password_file: Path | None = None
    db_sslmode: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] = "prefer"
    db_sslrootcert: Path | None = None
    password_workers: int = Field(default=4, ge=1, le=16)
    allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    )
    cookie_secure: bool = True
    session_minutes: int = Field(default=480, ge=1, le=1440)

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        if not origins:
            raise ValueError("Configure at least one frontend origin.")
        for origin in origins:
            parsed = urlsplit(origin)
            port = parsed.port
            default_port = 443 if parsed.scheme == "https" else 80
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or origin != f"{parsed.scheme}://{parsed.netloc.lower()}"
                or any(char.isspace() or char in "*,\\#" for char in origin)
                or port in (0, default_port)
                or parsed.netloc.endswith(":")
            ):
                raise ValueError("Use a canonical origin such as http://localhost:5173 or https://skillion.example.org.")
        return origins

    @model_validator(mode="after")
    def require_secure_cookies_off_loopback(self) -> "Settings":
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if parsed.hostname not in {"localhost", "127.0.0.1", "::1"} and (
                not self.cookie_secure or parsed.scheme != "https"
            ):
                raise ValueError("Use HTTPS origins and secure cookies outside loopback.")
        return self

    @model_validator(mode="after")
    def validate_environment(self) -> "Settings":
        if self.db_password is not None and self.db_password_file is not None:
            raise ValueError("Set exactly one PostgreSQL password source.")
        if self.db_password_file is not None:
            try:
                value = self.db_password_file.read_text(encoding="utf-8").rstrip("\r\n")
            except (OSError, UnicodeError):
                raise ValueError("The PostgreSQL password file cannot be read.") from None
            if not value:
                raise ValueError("The PostgreSQL password file is empty.")
            # Resolve a mounted secret once. Erase the alternative source for model copies.
            self.db_password = SecretStr(value)
            self.db_password_file = None
        if self.db_password is None:
            raise ValueError("Configure a PostgreSQL password or a mounted password file.")
        if self.production:
            if len(self.allowed_origins) != 1 or not self.allowed_origins[0].startswith("https://") or not self.cookie_secure:
                raise ValueError("Production requires one HTTPS origin and secure cookies.")
            local_db = self.db_host in {"db", "localhost", "127.0.0.1", "::1"}
            if not local_db and self.db_sslmode != "verify-full":
                raise ValueError("An external production database requires verify-full TLS.")
            if self.db_sslmode == "verify-full" and (
                self.db_sslrootcert is None or not self.db_sslrootcert.is_file()
            ):
                raise ValueError("Provide the trusted PostgreSQL CA certificate for verify-full TLS.")
        return self

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value() if self.db_password is not None else None,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    @property
    def cookie_name(self) -> str:
        return "__Host-skillion_session" if self.cookie_secure else "skillion_session"
