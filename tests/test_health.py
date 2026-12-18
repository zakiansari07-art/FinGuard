from fastapi.testclient import TestClient

from services.api.main import app


def test_health_is_live_without_database() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_available_database(monkeypatch) -> None:
    from finguard.api import main

    monkeypatch.setattr(main, "check_database", lambda: None)
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_database_failure(monkeypatch) -> None:
    from finguard.api import main
    from sqlalchemy.exc import OperationalError

    def fail_database_check() -> None:
        raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

    monkeypatch.setattr(main, "check_database", fail_database_check)
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
