from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from finguard import queue
from finguard.models import (
    Document,
    ExtractionCorrection,
    ExtractionRun,
    InvoiceCase,
    Membership,
    Tenant,
    User,
)
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_extraction_read_and_correction_preserve_ocr_output(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=12,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
        verified_at=datetime.now(UTC),
        verified_by_id=user.id,
    )
    db_session.add(document)
    db_session.flush()
    original_ocr = {"Blocks": [{"Text": "Invoice No: INV-1", "Confidence": 70.0}]}
    run = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="succeeded",
        raw_ocr=original_ocr,
        normalized_data={"document_number": "INV-I"},
        field_confidence={"document_number": 70.0},
    )
    db_session.add(run)
    db_session.flush()
    base = f"/api/v1/tenants/{tenant.id}/documents/{document.id}/extractions"

    correction = client.post(
        f"{base}/{run.id}/corrections/document_number", json={"value": "INV-1"}
    )
    assert correction.status_code == 201
    assert db_session.get(Document, document.id).verified_at is None
    correction_again = client.post(
        f"{base}/{run.id}/corrections/document_number", json={"value": "INV-01"}
    )
    assert correction_again.status_code == 201

    response = client.get(base)
    assert response.status_code == 200
    extracted = response.json()[0]
    assert extracted["raw_ocr"] == original_ocr
    assert extracted["normalized_data"]["document_number"] == "INV-I"
    assert extracted["effective_data"]["document_number"] == "INV-01"
    assert [row["corrected_value"] for row in extracted["corrections"]] == ["INV-1", "INV-01"]
    assert (
        len(
            db_session.scalars(
                select(ExtractionCorrection).where(ExtractionCorrection.extraction_run_id == run.id)
            ).all()
        )
        == 2
    )


def test_failed_extraction_can_be_retried_as_a_new_run(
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
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=12,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
    )
    db_session.add(document)
    db_session.flush()
    failed_run = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="failed",
        failure_code="textract_timeout",
    )
    db_session.add(failed_run)
    db_session.flush()
    enqueued: list[tuple[str, str, str, object]] = []
    monkeypatch.setattr(
        queue,
        "enqueue_document",
        lambda *args, **kwargs: enqueued.append((*args, kwargs.get("extraction_run_id"))),
    )

    response = client.post(f"/api/v1/tenants/{tenant.id}/documents/{document.id}/extractions/retry")
    assert response.status_code == 202
    assert response.json()["run_number"] == 2
    assert response.json()["status"] == "queued"
    assert len(enqueued) == 1
    assert str(enqueued[0][2]) == str(document.object_key)
    assert str(enqueued[0][3]) == response.json()["id"]
    assert (
        db_session.scalar(select(ExtractionRun).where(ExtractionRun.id == failed_run.id)).status
        == "failed"
    )


def test_approver_can_read_but_not_correct_or_retry(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    user: User,
    monkeypatch: MonkeyPatch,
) -> None:
    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "approver"
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=12,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="stored",
    )
    db_session.add(document)
    db_session.flush()
    run = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="succeeded",
        normalized_data={"document_number": "INV-1"},
        raw_ocr={"Blocks": []},
        field_confidence={},
    )
    db_session.add(run)
    db_session.flush()
    base = f"/api/v1/tenants/{tenant.id}/documents/{document.id}/extractions"

    assert client.get(base).status_code == 200
    assert (
        client.post(
            f"{base}/{run.id}/corrections/document_number", json={"value": "INV-2"}
        ).status_code
        == 403
    )
    failed = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=2,
        provider="mock_textract",
        status="failed",
    )
    db_session.add(failed)
    db_session.flush()
    monkeypatch.setattr(queue, "enqueue_document", lambda *_args, **_kwargs: None)
    retry = client.post(f"/api/v1/tenants/{tenant.id}/documents/{document.id}/extractions/retry")
    assert retry.status_code == 403
