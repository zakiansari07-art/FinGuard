"""SQS-compatible document job queue."""

import json
from functools import lru_cache
from typing import Any

import boto3  # type: ignore[import-untyped]

from finguard.config import get_settings


@lru_cache(maxsize=1)
def _sqs_client() -> Any:
    settings = get_settings()
    return boto3.client(
        "sqs", region_name=settings.aws_region, endpoint_url=settings.sqs_endpoint_url
    )


def enqueue_document(tenant_id: str, document_id: str, object_key: str) -> None:
    queue_url = get_settings().document_queue_url
    if not queue_url:
        raise RuntimeError("Document queue is not configured")
    _sqs_client().send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(
            {"tenant_id": tenant_id, "document_id": document_id, "object_key": object_key}
        ),
    )
