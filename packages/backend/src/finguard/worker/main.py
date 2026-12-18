"""Idempotent document queue consumer."""

import logging
import time
from typing import Any
from uuid import UUID

import boto3  # type: ignore[import-untyped]
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from finguard import storage
from finguard.config import get_settings
from finguard.database import SessionLocal
from finguard.models import Document

logger = logging.getLogger(__name__)


class DocumentJob(BaseModel):
    tenant_id: UUID
    document_id: UUID
    object_key: str


def process_job(db: Session, job: DocumentJob) -> bool:
    document = db.scalar(
        select(Document).where(
            Document.id == job.document_id,
            Document.tenant_id == job.tenant_id,
            Document.object_key == job.object_key,
        )
    )
    if document is None or document.status != "queued":
        return False
    storage.head_document(job.object_key)
    changed_id = db.scalar(
        update(Document)
        .where(
            Document.id == job.document_id,
            Document.tenant_id == job.tenant_id,
            Document.object_key == job.object_key,
            Document.status == "queued",
        )
        .values(status="stored", failure_code=None)
        .returning(Document.id)
    )
    db.commit()
    return changed_id is not None


def _delete_message(client: Any, queue_url: str, receipt: str) -> None:
    client.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt)


def _handle_main_message(client: Any, message: dict[str, Any], queue_url: str) -> None:
    receipt = message["ReceiptHandle"]
    try:
        job = DocumentJob.model_validate_json(message["Body"])
    except (ValidationError, ValueError, KeyError):
        logger.warning("Discarding malformed document job")
        _delete_message(client, queue_url, receipt)
        return
    try:
        with SessionLocal() as db:
            process_job(db, job)
    except Exception as exc:
        logger.warning(
            "Document job failed; allowing queue retry",
            extra={"document_id": str(job.document_id), "error_type": type(exc).__name__},
        )
        return
    _delete_message(client, queue_url, receipt)


def _handle_dead_letter(client: Any, message: dict[str, Any], queue_url: str) -> None:
    receipt = message["ReceiptHandle"]
    try:
        job = DocumentJob.model_validate_json(message["Body"])
    except (ValidationError, ValueError, KeyError):
        logger.warning("Discarding malformed dead-letter document job")
        _delete_message(client, queue_url, receipt)
        return
    with SessionLocal() as db:
        db.execute(
            update(Document)
            .where(
                Document.id == job.document_id,
                Document.tenant_id == job.tenant_id,
                Document.object_key == job.object_key,
                Document.status == "queued",
            )
            .values(status="failed", failure_code="processing_failed")
        )
        db.commit()
    _delete_message(client, queue_url, receipt)


def run() -> None:
    settings = get_settings()
    if not settings.document_queue_url:
        raise RuntimeError("DOCUMENT_QUEUE_URL is not configured")
    client = boto3.client(
        "sqs", region_name=settings.aws_region, endpoint_url=settings.sqs_endpoint_url
    )
    while True:
        had_message = False
        for queue_url, handler in (
            (settings.document_queue_url, _handle_main_message),
            (settings.document_dlq_url, _handle_dead_letter),
        ):
            if not queue_url:
                continue
            response = client.receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=5,
                WaitTimeSeconds=10,
                VisibilityTimeout=30,
            )
            for message in response.get("Messages", []):
                had_message = True
                handler(client, message, queue_url)
        if not had_message:
            time.sleep(0.5)


if __name__ == "__main__":
    logging.basicConfig(level=get_settings().log_level)
    run()
