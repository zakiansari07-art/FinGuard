import json
from uuid import uuid4

import pytest
from finguard.models import AnonymizedDocumentContent, Document, ExtractionRun, InvoiceCase, Tenant
from finguard.ocr.provider import MockTextractAdapter, OCRProviderError
from finguard.worker import main as worker
from finguard.worker.main import DocumentJob, process_job
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_worker_processes_queued_document_once(
    db_session: Session, tenant: Tenant, monkeypatch: MonkeyPatch
) -> None:
    from finguard import storage

    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=10,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="queued",
    )
    db_session.add(document)
    db_session.flush()
    monkeypatch.setattr(storage, "head_document", lambda *_: {"ContentLength": 10})
    job = DocumentJob(tenant_id=tenant.id, document_id=document.id, object_key=document.object_key)

    assert process_job(db_session, job) is True
    assert document.status == "stored"
    run = db_session.scalar(select(ExtractionRun).where(ExtractionRun.document_id == document.id))
    assert run is not None
    assert run.status == "succeeded"
    assert run.normalized_data is not None
    assert run.normalized_data["document_number"] == "INV-2026-1042"
    assert run.raw_ocr is not None
    anonymized = db_session.scalar(
        select(AnonymizedDocumentContent).where(
            AnonymizedDocumentContent.extraction_run_id == run.id
        )
    )
    assert anonymized is not None
    assert "27ABCDE1234F1Z5" in anonymized.anonymized_text
    assert anonymized.entity_types == []
    assert process_job(db_session, job) is False
    assert document.status == "stored"


def test_worker_uses_table_ocr_for_procurement_documents(
    db_session: Session, tenant: Tenant, monkeypatch: MonkeyPatch
) -> None:
    from finguard import storage

    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="purchase-order.pdf",
        document_type="purchase_order",
        media_type="application/pdf",
        byte_size=10,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="queued",
    )
    db_session.add(document)
    db_session.flush()
    monkeypatch.setattr(storage, "head_document", lambda *_: {"ContentLength": 10})
    monkeypatch.setattr(worker, "get_ocr_provider", lambda: MockTextractAdapter("invoice"))
    job = DocumentJob(tenant_id=tenant.id, document_id=document.id, object_key=document.object_key)

    assert process_job(db_session, job) is True
    run = db_session.scalar(select(ExtractionRun).where(ExtractionRun.document_id == document.id))
    assert run is not None and run.normalized_data is not None
    assert len(json.loads(run.normalized_data["line_items"] or "[]")) == 2


def test_worker_persists_failure_and_recovers_in_a_new_run(
    db_session: Session, tenant: Tenant, monkeypatch: MonkeyPatch
) -> None:
    from finguard import storage

    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=10,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="queued",
    )
    db_session.add(document)
    db_session.flush()
    monkeypatch.setattr(storage, "head_document", lambda *_: {"ContentLength": 10})
    job = DocumentJob(tenant_id=tenant.id, document_id=document.id, object_key=document.object_key)

    with pytest.raises(OCRProviderError, match="mock_ocr_failure"):
        process_job(db_session, job, MockTextractAdapter("failure"))
    failed_run = db_session.scalar(
        select(ExtractionRun).where(ExtractionRun.document_id == document.id)
    )
    assert failed_run is not None
    assert failed_run.status == "failed"
    assert failed_run.failure_code == "mock_ocr_failure"
    assert document.status == "stored"

    assert process_job(db_session, job, MockTextractAdapter("invoice")) is True
    runs = db_session.scalars(
        select(ExtractionRun)
        .where(ExtractionRun.document_id == document.id)
        .order_by(ExtractionRun.run_number)
    ).all()
    assert [run.status for run in runs] == ["failed", "succeeded"]
    assert [run.run_number for run in runs] == [1, 2]


def test_dead_letter_marks_queued_document_failed(
    db_session: Session, tenant: Tenant, monkeypatch: MonkeyPatch
) -> None:
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        media_type="application/pdf",
        byte_size=10,
        object_key=f"tenants/{tenant.id}/{uuid4()}",
        status="queued",
    )
    db_session.add(document)
    db_session.flush()
    job = DocumentJob(tenant_id=tenant.id, document_id=document.id, object_key=document.object_key)

    class SessionContext:
        def __enter__(self) -> Session:
            return db_session

        def __exit__(self, *_args: object) -> None:
            return None

    deleted: list[tuple[str, str]] = []

    class QueueClient:
        def delete_message(self, *, QueueUrl: str, ReceiptHandle: str) -> None:
            deleted.append((QueueUrl, ReceiptHandle))

    monkeypatch.setattr(worker, "SessionLocal", lambda: SessionContext())
    worker._handle_dead_letter(
        QueueClient(),
        {"ReceiptHandle": "receipt", "Body": job.model_dump_json()},
        "dead-letter-queue",
    )

    db_session.refresh(document)
    assert document.status == "failed"
    assert document.failure_code == "processing_failed"
    assert deleted == [("dead-letter-queue", "receipt")]
