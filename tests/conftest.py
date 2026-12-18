from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from finguard.api.main import app
from finguard.database import engine, get_session
from finguard.models import Membership, Tenant, User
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
def client(db_session: Session, user: User) -> Generator[TestClient, None, None]:
    def override_session() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app, headers={"Authorization": f"Bearer local:{user.id}"}) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def anonymous_client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_session() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(email=f"{uuid4()}@example.test")
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def tenant(db_session: Session, user: User) -> Tenant:
    tenant = Tenant(name="Test company", slug=f"test-{uuid4()}")
    db_session.add(tenant)
    db_session.flush()
    db_session.add(Membership(tenant_id=tenant.id, user_id=user.id, role="member"))
    db_session.flush()
    return tenant
