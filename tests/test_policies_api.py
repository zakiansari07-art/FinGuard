from datetime import date, timedelta

from fastapi.testclient import TestClient
from finguard.models import Membership, PolicyChunk, PolicyDocument, Tenant, User
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_policy_is_draft_until_admin_approves_then_search_is_traceable(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    base = f"/api/v1/tenants/{tenant.id}"
    create = client.post(
        f"{base}/policies",
        json={
            "policy_key": "invoice-matching",
            "title": "Invoice matching policy",
            "content": (
                "Invoices must include purchase order evidence. "
                "Escalate quantity mismatches to a reviewer."
            ),
            "effective_from": date.today().isoformat(),
            "source_reference": "Finance Manual 4.2",
        },
    )
    assert create.status_code == 201, create.text
    policy = create.json()
    assert policy["version"] == 1
    assert policy["status"] == "draft"
    assert db_session.scalar(
        select(PolicyChunk).where(PolicyChunk.policy_document_id == policy["id"])
    )

    assert client.post(f"{base}/policies/{policy['id']}/approve").status_code == 403
    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "admin"
    approved = client.post(f"{base}/policies/{policy['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    results = client.post(
        f"{base}/policies/search", json={"query": "purchase order quantity mismatch"}
    )
    assert results.status_code == 200
    assert results.json()[0]["policy_key"] == "invoice-matching"
    assert results.json()[0]["version"] == 1
    assert results.json()[0]["source_reference"] == "Finance Manual 4.2"


def test_search_excludes_future_and_unapproved_policies(
    client: TestClient, tenant: Tenant, user: User, db_session: Session
) -> None:
    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "admin"
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies",
        json={
            "policy_key": "future",
            "title": "Future policy",
            "content": "A future control about supplier invoice evidence.",
            "effective_from": (date.today() + timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 201
    search = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/search",
        json={"query": "supplier invoice evidence"},
    )
    assert search.status_code == 200
    assert search.json() == []
    assert db_session.scalar(
        select(PolicyDocument).where(PolicyDocument.id == response.json()["id"])
    )


def test_policy_routes_are_tenant_scoped(client: TestClient) -> None:
    import uuid

    response = client.post(
        f"/api/v1/tenants/{uuid.uuid4()}/policies/search",
        json={"query": "invoice policy"},
    )
    assert response.status_code == 403
