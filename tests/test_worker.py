from uuid import uuid4

from finguard.models import Document, InvoiceCase, Tenant
from finguard.worker import main as worker
from finguard.worker.main import DocumentJob, process_job
from pytest import MonkeyPatch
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
    assert process_job(db_session, job) is False
    assert document.status == "stored"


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
