from uuid import uuid4

from fastapi.testclient import TestClient
from finguard import queue, storage
from finguard.models import Document, ExtractionRun, InvoiceCase, Membership, Tenant, User
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_document_upload_validation_rejects_unsafe_inputs(
    client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    endpoint = f"/api/v1/tenants/{tenant.id}/cases/{case.id}/documents"
    bad_type = client.post(
        endpoint,
        json={"filename": "invoice.exe", "media_type": "application/octet-stream", "byte_size": 10},
    )
    unsafe_name = client.post(
        endpoint,
        json={"filename": "../invoice.pdf", "media_type": "application/pdf", "byte_size": 10},
    )
    too_large = client.post(
        endpoint,
        json={
            "filename": "invoice.pdf",
            "media_type": "application/pdf",
            "byte_size": 20 * 1024 * 1024 + 1,
        },
    )
    assert bad_type.status_code == unsafe_name.status_code == too_large.status_code == 422
    assert db_session.scalars(select(Document)).all() == []


def test_document_upload_stores_procurement_document_type(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    monkeypatch: MonkeyPatch,
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    monkeypatch.setattr(storage, "create_upload_url", lambda *_: "http://storage/upload")
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/cases/{case.id}/documents",
        json={
            "filename": "purchase-order.pdf",
            "media_type": "application/pdf",
            "byte_size": 12,
            "document_type": "purchase_order",
        },
    )

    assert response.status_code == 201
    document = db_session.scalar(
        select(Document).where(Document.id == response.json()["document_id"])
    )
    assert document is not None
    assert document.document_type == "purchase_order"


def test_upload_completion_retrieval_and_deletion(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    monkeypatch: MonkeyPatch,
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    monkeypatch.setattr(storage, "create_upload_url", lambda *_: "http://storage/upload")
    monkeypatch.setattr(
        storage, "head_document", lambda *_: {"ContentLength": 12, "ContentType": "application/pdf"}
    )
    monkeypatch.setattr(storage, "delete_document", lambda *_: None)
    monkeypatch.setattr(storage, "read_signature", lambda *_: b"%PDF-1.7")
    queued: list[tuple[str, str, str]] = []
    monkeypatch.setattr(queue, "enqueue_document", lambda *args: queued.append(args))

    endpoint = f"/api/v1/tenants/{tenant.id}/cases/{case.id}/documents"
    upload = client.post(
        endpoint,
        json={"filename": "invoice.pdf", "media_type": "application/pdf", "byte_size": 12},
    )
    assert upload.status_code == 201
    target = upload.json()
    assert target["required_headers"] == {"Content-Type": "application/pdf"}
    assert "invoice.pdf" not in target["upload_url"]

    document_url = f"/api/v1/tenants/{tenant.id}/documents/{target['document_id']}"
    complete = client.post(document_url + "/complete")
    assert complete.status_code == 200
    assert complete.json()["status"] == "queued"
    assert len(queued) == 1
    assert client.post(document_url + "/complete").status_code == 200
    assert len(queued) == 1

    monkeypatch.setattr(storage, "create_download_url", lambda *_: "http://storage/download")
    retrieved = client.get(document_url)
    assert retrieved.status_code == 200
    assert retrieved.json()["download_url"] == "http://storage/download"
    assert client.get(endpoint).json()[0]["id"] == target["document_id"]

    deleted = client.delete(document_url)
    assert deleted.status_code == 204
    assert client.get(document_url).status_code == 404
    assert (
        db_session.scalar(select(Document).where(Document.id == target["document_id"])).status
        == "deleted"
    )


def test_procurement_document_verification_is_persisted_and_idempotent(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    user: User,
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="po.pdf",
        document_type="purchase_order",
        media_type="application/pdf",
        byte_size=12,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
    )
    db_session.add(document)
    db_session.flush()
    db_session.add(
        ExtractionRun(
            tenant_id=tenant.id,
            document_id=document.id,
            run_number=1,
            provider="mock_textract",
            status="succeeded",
            normalized_data={"document_number": "PO-1"},
        )
    )
    db_session.flush()

    endpoint = f"/api/v1/tenants/{tenant.id}/documents/{document.id}/verify"
    response = client.post(endpoint)
    assert response.status_code == 200
    assert response.json()["verified_at"] is not None
    verified_document = db_session.get(Document, document.id)
    assert verified_document is not None and verified_document.verified_by_id == user.id
    verified_at = verified_document.verified_at
    assert client.post(endpoint).json()["verified_at"] == response.json()["verified_at"]
    assert verified_document.verified_at == verified_at


def test_document_upload_rejects_signature_mismatch(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    monkeypatch: MonkeyPatch,
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    monkeypatch.setattr(storage, "create_upload_url", lambda *_: "upload")
    monkeypatch.setattr(
        storage, "head_document", lambda *_: {"ContentLength": 4, "ContentType": "application/pdf"}
    )
    monkeypatch.setattr(storage, "read_signature", lambda *_: b"NOPE")
    removed: list[str] = []
    monkeypatch.setattr(storage, "delete_document", lambda key: removed.append(key))
    monkeypatch.setattr(queue, "enqueue_document", lambda *_: None)

    target = client.post(
        f"/api/v1/tenants/{tenant.id}/cases/{case.id}/documents",
        json={"filename": "invoice.pdf", "media_type": "application/pdf", "byte_size": 4},
    ).json()
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/documents/{target['document_id']}/complete"
    )
    assert response.status_code == 422
    assert len(removed) == 1
    document = db_session.scalar(select(Document).where(Document.id == target["document_id"]))
    assert document is not None
    assert document.status == "failed"
    assert document.failure_code == "invalid_upload"


def test_approver_cannot_upload_documents(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    user: User,
) -> None:
    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "approver"
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/cases/{case.id}/documents",
        json={"filename": "invoice.pdf", "media_type": "application/pdf", "byte_size": 12},
    )
    assert response.status_code == 403


def test_cross_tenant_document_is_hidden(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    other = Tenant(name="Other company", slug=f"other-{uuid4()}")
    db_session.add(other)
    db_session.flush()
    db_session.add(Membership(tenant_id=other.id, user_id=user.id, role="member"))
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    doc = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=12,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
    )
    db_session.add(doc)
    db_session.flush()
    response = client.get(f"/api/v1/tenants/{other.id}/documents/{doc.id}")
    assert response.status_code == 404
