"""ForgeOT backend application settings."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment configuration for ForgeOT."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="FORGEOT_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ForgeOT"
    app_env: str = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8100

    # Database & Cache
    database_url: str = "postgresql+asyncpg://forgeot:forgeot_dev_pw@127.0.0.1:5442/forgeot"
    redis_url: str = "redis://127.0.0.1:6390/0"

    # Security & Encryption (override via env in production)
    jwt_secret: str = Field(
        default_factory=lambda: os.environ.get(
            "FORGEOT_JWT_SECRET", "dev-insecure-change-me-in-prod-forgeot-jwt-secret-key-64chars"
        )
    )
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 120
    refresh_token_days: int = 7
    encryption_key: str = Field(
        default_factory=lambda: os.environ.get(
            "FORGEOT_ENCRYPTION_KEY", "Zm9yZ2VvdC1kZXYtZmVybmV0LWtleS0zMmJ5dGVzISE="
        )
    )
    edge_signing_secret: str = Field(
        default_factory=lambda: os.environ.get(
            "FORGEOT_EDGE_SIGNING_SECRET", "forgeot-dev-edge-hmac-signing-secret"
        )
    )

    # Cors
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3100"]

    # Storage & Execution Workspaces
    workspaces_root: str = "/tmp/forgeot_workspaces"
    artifacts_root: str = "/tmp/forgeot_artifacts"
    certs_root: str = "/tmp/forgeot_certs"
    docker_enabled: bool = True
    python_sandbox_image: str = "forgeot-python-sandbox:latest"
    linux_lab_image: str = "forgeot-linux-lab:latest"
    execution_timeout_sec: int = 30
    execution_memory_limit: str = "256m"
    execution_cpu_limit: str = "0.5"
    execution_pids_limit: int = 64

    # Modbus & Virtual Factory
    modbus_port_start: int = 15100
    modbus_port_end: int = 15299
    modbus_bind_host: str = "127.0.0.1"
    factory_tick_interval_sec: float = 1.0

    # Rate Limiting
    rate_limit_requests: int = 1200
    rate_limit_window_sec: int = 60

    # AI Provider defaults (keys stored encrypted per org, optional env defaults)
    default_ai_provider: str = "local_deterministic"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    ollama_base_url: str = "http://127.0.0.1:11434"

    # Bootstrap Admin (initial setup script/lifespan)
    bootstrap_admin_email: str = "admin@forgeot.local"
    bootstrap_admin_password: str = "ForgeOT!Admin2026"

    def ensure_dirs(self) -> None:
        for path in (self.workspaces_root, self.artifacts_root, self.certs_root):
            Path(path).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
