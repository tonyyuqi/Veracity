import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "Veracity"
    verbose: bool = False


class DatabaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = "veracity.db"
    echo: bool = False


class Argon2Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    salt_len: int = Field(default=16, ge=16)
    hash_len: int = Field(default=32, ge=16)
    iterations: int = Field(default=1, ge=1)
    lanes: int = Field(default=1, ge=1)
    memory_cost: int = Field(default=47104, ge=19456)  # OWASP floor: 19 MiB


class AuthConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_ttl_seconds: int = Field(default=86400, ge=60)
    token_bytes: int = Field(default=32, ge=16)
    totp_period_seconds: int = Field(default=30, ge=30)
    totp_digits: int = Field(default=6, ge=6, le=8)
    totp_window_steps: int = Field(default=1, ge=0, le=2)
    register_rate_limit_attempts: int = Field(default=5, ge=1)
    register_rate_limit_window_seconds: int = Field(default=300, ge=1)
    login_rate_limit_attempts: int = Field(default=5, ge=1)
    login_rate_limit_window_seconds: int = Field(default=300, ge=1)


class QueueConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ttl_seconds: int = Field(default=604800, ge=60)
    max_per_recipient: int = Field(default=10000, ge=100)
    maintenance_interval_seconds: int = Field(default=3600, ge=60)


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: AppConfig = AppConfig()
    database: DatabaseConfig = DatabaseConfig()
    argon2: Argon2Config = Argon2Config()
    auth: AuthConfig = AuthConfig()
    queue: QueueConfig = QueueConfig()


def _load_config() -> Config:
    config_path = Path(__file__).parent / "config.toml"
    if config_path.exists():
        with open(config_path, "rb") as f:
            data = tomllib.load(f)
        return Config(**data)
    return Config()


cfg = _load_config()
