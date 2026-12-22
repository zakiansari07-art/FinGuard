from uuid import uuid4

from fastapi.testclient import TestClient
from finguard import storage
from finguard.models import Document, InvoiceCase, Membership, Tenant, User
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def test_vendor_and_case_crud_is_tenant_scoped(
    client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    vendor_response = client.post(
        f"/api/v1/tenants/{tenant.id}/vendors",
        json={"name": "  Example Supplier  ", "gstin": "abc123"},
    )
    assert vendor_response.status_code == 201
    vendor = vendor_response.json()
    assert vendor["name"] == "Example Supplier"
    assert vendor["gstin"] == "ABC123"

    case_response = client.post(
        f"/api/v1/tenants/{tenant.id}/cases",
        json={"vendor_id": vendor["id"]},
    )
    assert case_response.status_code == 201
    case = case_response.json()
    assert case["tenant_id"] == str(tenant.id)
    assert case["vendor_id"] == vendor["id"]

    assert client.get(f"/api/v1/tenants/{tenant.id}/cases/{case['id']}").json() == case
    assert client.get(f"/api/v1/tenants/{tenant.id}/cases").json() == [case]
    assert client.get(f"/api/v1/tenants/{tenant.id}/vendors").json() == [vendor]

    other_tenant = Tenant(name="Other company", slug=f"other-{uuid4()}")
    db_session.add(other_tenant)
    db_session.flush()
    hidden_case = client.get(f"/api/v1/tenants/{other_tenant.id}/cases/{case['id']}")
    assert hidden_case.status_code == 403


def test_duplicate_vendor_gstin_returns_conflict(client: TestClient, tenant: Tenant) -> None:
    endpoint = f"/api/v1/tenants/{tenant.id}/vendors"
    assert client.post(endpoint, json={"name": "Supplier A", "gstin": "gst-1"}).status_code == 201
    duplicate = client.post(endpoint, json={"name": "Supplier B", "gstin": "GST-1"})
    assert duplicate.status_code == 409


def test_vendor_from_another_tenant_cannot_be_attached(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    other_tenant = Tenant(name="Other company", slug=f"other-{uuid4()}")
    db_session.add(other_tenant)
    db_session.flush()
    db_session.add(Membership(tenant_id=other_tenant.id, user_id=user.id, role="member"))
    db_session.flush()
    vendor = client.post(
        f"/api/v1/tenants/{other_tenant.id}/vendors", json={"name": "Private Supplier"}
    ).json()

    response = client.post(f"/api/v1/tenants/{tenant.id}/cases", json={"vendor_id": vendor["id"]})
    assert response.status_code == 422
    assert client.get(f"/api/v1/tenants/{tenant.id}/cases").json() == []


def test_database_rejects_document_link_to_another_tenant_case(
    db_session: Session, tenant: Tenant
) -> None:
    other_tenant = Tenant(name="Other company", slug=f"other-{uuid4()}")
    db_session.add(other_tenant)
    db_session.flush()
    other_case = InvoiceCase(tenant_id=other_tenant.id)
    db_session.add(other_case)
    db_session.flush()

    db_session.add(
        Document(
            tenant_id=tenant.id,
            case_id=other_case.id,
            filename="invoice.pdf",
            byte_size=10,
        )
    )
    try:
        db_session.flush()
    except IntegrityError:
        db_session.rollback()
    else:
        raise AssertionError(
            "cross-tenant document relationship should violate a database constraint"
        )


def test_case_delete_removes_private_documents_and_hides_case(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    monkeypatch: MonkeyPatch,
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="po.pdf",
        byte_size=10,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
    )
    db_session.add(document)
    db_session.flush()
    deleted_keys: list[str] = []
    monkeypatch.setattr(storage, "delete_document", lambda key: deleted_keys.append(key))

    response = client.delete(f"/api/v1/tenants/{tenant.id}/cases/{case.id}")

    assert response.status_code == 204
    assert deleted_keys == [document.object_key]
    assert client.get(f"/api/v1/tenants/{tenant.id}/cases").json() == []
    assert client.get(f"/api/v1/tenants/{tenant.id}/cases/{case.id}").status_code == 404
    assert client.get(f"/api/v1/tenants/{tenant.id}/documents/{document.id}").status_code == 404
    assert db_session.scalar(select(Document).where(Document.id == document.id)).status == "deleted"
