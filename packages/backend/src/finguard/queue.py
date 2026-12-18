"""SQS-compatible document job queue."""

import json
from functools import lru_cache
from typing import Any
from uuid import UUID

import boto3  # type: ignore[import-untyped]

from finguard.config import get_settings


@lru_cache(maxsize=1)
def _sqs_client() -> Any:
    settings = get_settings()
    return boto3.client(
        "sqs", region_name=settings.aws_region, endpoint_url=settings.sqs_endpoint_url
    )


def enqueue_document(
    tenant_id: str,
    document_id: str,
    object_key: str,
    extraction_run_id: UUID | None = None,
) -> None:
    queue_url = get_settings().document_queue_url
    if not queue_url:
        raise RuntimeError("Document queue is not configured")
    body: dict[str, str] = {
        "tenant_id": tenant_id,
        "document_id": document_id,
        "object_key": object_key,
    }
    if extraction_run_id:
        body["extraction_run_id"] = str(extraction_run_id)
    _sqs_client().send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(body),
    )
