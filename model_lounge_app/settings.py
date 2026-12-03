"""Application settings (env-driven)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5438/model_lounge"
    CORS_ORIGINS: str = "http://localhost:3042,http://127.0.0.1:3042"
    ENVIRONMENT: str = "development"

    ARTIFACT_STORAGE: str = "local"
    ARTIFACT_LOCAL_ROOT: str = "/tmp/model-lounge-artifacts"
    ARTIFACT_GCS_BUCKET: str = ""

    DATA_CONCIERGE_BASE_URL: str = "http://localhost:8030"
    DATA_CONCIERGE_ADMIN_API_KEY: str = ""

    MODEL_LOUNGE_ADMIN_API_KEY: str = ""

    EXTERNAL_JOB_POLL_INTERVAL_SECONDS: int = 30
    SERVING_RECONCILE_INTERVAL_SECONDS: int = 30

    SERVING_MODE: str = "local"
    # Local driver: bind address for model-server subprocess; endpoint host stored in DB for probes/proxy.
    SERVING_LOCAL_BIND_HOST: str = "127.0.0.1"
    SERVING_LOCAL_ENDPOINT_HOST: str = "127.0.0.1"
    SERVING_KUBE_NAMESPACE: str = "default"
    SERVING_KUBE_IMAGE: str = ""
    SERVING_KUBE_IMAGE_PULL_POLICY: str = "IfNotPresent"
    SERVING_KUBE_SERVICE_ACCOUNT: str = ""
    SERVING_KUBE_IMAGE_PULL_SECRET: str = ""
    SERVING_CONTAINER_PORT: int = 9000
    SERVING_DEFAULT_REPLICAS: int = 1
    MODEL_LOUNGE_INTERNAL_BASE_URL: str = "http://127.0.0.1:8031"
    MODEL_SERVER_BACKEND_URL: str = ""
    EXPERIMENTS_CONFIG_DIR: str = "/app/examples/experiments"
    AUTO_LOAD_EXPERIMENTS: bool = True

    RUN_LOG_MIN_LEVEL: str = "INFO"
    RUN_LOG_FLUSH_INTERVAL_SECONDS: float = 2.0

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _strip_database_url(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip()
        return v

    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def model_server_backend_url(self) -> str:
        explicit = (self.MODEL_SERVER_BACKEND_URL or "").strip()
        if explicit:
            return explicit
        return (self.MODEL_LOUNGE_INTERNAL_BASE_URL or "http://127.0.0.1:8031").strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
