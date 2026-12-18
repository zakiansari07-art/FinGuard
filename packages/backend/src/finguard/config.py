import os
from functools import lru_cache

from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "FinGuard"
    app_env: str = "local"
    log_level: str = "INFO"
    cognito_issuer_url: str | None = None
    cognito_client_id: str | None = None
    database_url: str = "postgresql+psycopg://finguard:finguard@localhost:5432/finguard"

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", "FinGuard"),
            app_env=os.getenv("APP_ENV", "local"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            cognito_issuer_url=os.getenv("COGNITO_ISSUER_URL") or None,
            cognito_client_id=os.getenv("COGNITO_CLIENT_ID") or None,
            database_url=os.getenv(
                "DATABASE_URL", "postgresql+psycopg://finguard:finguard@localhost:5432/finguard"
            ),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_environment()
