from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from finguard.api.main import app
from finguard.database import engine, get_session
from finguard.models import Tenant
from sqlalchemy.orm import Session


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_session() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def tenant(db_session: Session) -> Tenant:
    tenant = Tenant(name="Test company", slug=f"test-{uuid4()}")
    db_session.add(tenant)
    db_session.flush()
    return tenant
