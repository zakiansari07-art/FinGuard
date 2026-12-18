from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient
from finguard.auth import decode_cognito_subject
from finguard.config import Settings, get_settings
from finguard.models import Membership, Tenant, User
from sqlalchemy.orm import Session


def test_protected_route_rejects_missing_credentials(
    anonymous_client: TestClient, tenant: Tenant
) -> None:
    response = anonymous_client.get(f"/api/v1/tenants/{tenant.id}/cases")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_protected_route_rejects_invalid_credentials(client: TestClient, tenant: Tenant) -> None:
    response = client.get(
        f"/api/v1/tenants/{tenant.id}/cases",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert response.status_code == 401


def test_user_without_tenant_membership_is_forbidden(
    anonymous_client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    unassigned_user = User(email="unassigned@example.test")
    db_session.add(unassigned_user)
    db_session.flush()
    response = anonymous_client.get(
        f"/api/v1/tenants/{tenant.id}/cases",
        headers={"Authorization": f"Bearer local:{unassigned_user.id}"},
    )

    assert response.status_code == 403


def test_approver_can_read_but_cannot_write(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    membership = db_session.get(Membership, (tenant.id, user.id))
    assert membership is not None
    membership.role = "approver"
    db_session.flush()

    assert client.get(f"/api/v1/tenants/{tenant.id}/cases").status_code == 200
    assert (
        client.post(f"/api/v1/tenants/{tenant.id}/vendors", json={"name": "Supplier"}).status_code
        == 403
    )


def test_local_credentials_are_rejected_outside_local_environment(
    client: TestClient, tenant: Tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    response = client.get(f"/api/v1/tenants/{tenant.id}/cases")

    assert response.status_code == 401


def test_cognito_access_token_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    issuer = "https://cognito.example.test/pool"
    client_id = "test-client"
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    fake_jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr("finguard.auth._jwks_client", lambda _issuer: fake_jwks)
    settings = Settings(
        app_env="production", cognito_issuer_url=issuer, cognito_client_id=client_id
    )
    token = jwt.encode(
        {
            "sub": "cognito-subject",
            "iss": issuer,
            "client_id": client_id,
            "token_use": "access",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    assert decode_cognito_subject(token, settings) == "cognito-subject"


@pytest.mark.parametrize(
    "claim,value",
    [("token_use", "id"), ("client_id", "wrong-client"), ("iss", "https://wrong.test")],
)
def test_cognito_rejects_wrong_claims(
    monkeypatch: pytest.MonkeyPatch, claim: str, value: str
) -> None:
    issuer = "https://cognito.example.test/pool"
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    fake_jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=private_key.public_key())
    )
    monkeypatch.setattr("finguard.auth._jwks_client", lambda _issuer: fake_jwks)
    settings = Settings(
        app_env="production", cognito_issuer_url=issuer, cognito_client_id="test-client"
    )
    payload = {
        "sub": "cognito-subject",
        "iss": issuer,
        "client_id": "test-client",
        "token_use": "access",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    payload[claim] = value
    token = jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-key"})

    with pytest.raises(HTTPException) as error:
        decode_cognito_subject(token, settings)
    assert error.value.status_code == 401


def test_cognito_rejects_invalid_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    issuer = "https://cognito.example.test/pool"
    trusted_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    untrusted_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    fake_jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=trusted_key.public_key())
    )
    monkeypatch.setattr("finguard.auth._jwks_client", lambda _issuer: fake_jwks)
    settings = Settings(
        app_env="production", cognito_issuer_url=issuer, cognito_client_id="test-client"
    )
    token = jwt.encode(
        {
            "sub": "cognito-subject",
            "iss": issuer,
            "client_id": "test-client",
            "token_use": "access",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        untrusted_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    with pytest.raises(HTTPException) as error:
        decode_cognito_subject(token, settings)
    assert error.value.status_code == 401
