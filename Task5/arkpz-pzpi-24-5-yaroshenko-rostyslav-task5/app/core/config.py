import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import Crypto

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    app_name: str = "LikoLens API"
    app_version: str = "0.5.0"
    app_description: str = "REST API серверної частини програмної системи LikoLens"
    api_prefix: str = "/api/v1"

    database_url: str
    test_database_url: str | None = None
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    jwt_secret: str = Field(min_length=Crypto.JWT_SECRET_MIN_LENGTH)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30

    field_encryption_key: str

    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_mb: int = 8
    backup_dir: Path = BASE_DIR / "backups"
    tesseract_cmd: str | None = None
    worker_poll_seconds: int = Field(30, ge=1)
    heartbeat_dir: Path = Path(tempfile.gettempdir())

    schedule_horizon_days: int = 30

    mqtt_host: str | None = None
    mqtt_port: int = Field(8883, ge=1, le=65535)
    mqtt_tls: bool = True
    mqtt_ca_file: Path | None = None
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_client_id: str = "likolens-gateway"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
