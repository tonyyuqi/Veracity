"""
Centralized configuration — loads from config.toml, exports a `cfg` singleton.

Usage anywhere in the codebase:
    from config import cfg
    cfg.app.verbose
    cfg.database.echo
    cfg.argon2.memory_cost
"""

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


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: AppConfig = AppConfig()
    database: DatabaseConfig = DatabaseConfig()
    argon2: Argon2Config = Argon2Config()


def _load_config() -> Config:
    config_path = Path(__file__).parent / "config.toml"
    if config_path.exists():
        with open(config_path, "rb") as f:
            data = tomllib.load(f)
        return Config(**data)
    return Config()


cfg = _load_config()
