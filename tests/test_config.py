import pytest
from finguard.config import Settings


def test_database_url_uses_explicit_url_when_provided(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://explicit/db")
    monkeypatch.setenv("DATABASE_HOST", "ignored.example.test")
    monkeypatch.delenv("DATABASE_USER", raising=False)
    monkeypatch.delenv("DATABASE_PASSWORD", raising=False)

    assert Settings.from_environment().database_url == "postgresql+psycopg://explicit/db"


def test_database_url_can_be_built_from_secret_injected_components(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_HOST", "db.example.test")
    monkeypatch.setenv("DATABASE_PORT", "5433")
    monkeypatch.setenv("DATABASE_NAME", "finguard-prod")
    monkeypatch.setenv("DATABASE_USER", "finguard-admin")
    monkeypatch.setenv("DATABASE_PASSWORD", "p@ss:/word")

    assert Settings.from_environment().database_url == (
        "postgresql+psycopg://finguard-admin:p%40ss%3A%2Fword@db.example.test:5433/finguard-prod"
    )


def test_database_host_requires_secret_injected_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_HOST", "db.example.test")
    monkeypatch.delenv("DATABASE_USER", raising=False)
    monkeypatch.delenv("DATABASE_PASSWORD", raising=False)

    with pytest.raises(ValueError, match="DATABASE_USER and DATABASE_PASSWORD"):
        Settings.from_environment()
