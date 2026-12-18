import json
import os

import boto3
import httpx
import pytest
from fastapi.testclient import TestClient
from finguard.config import get_settings
from finguard.models import Document, InvoiceCase, Tenant
from finguard.worker.main import DocumentJob, process_job
from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.orm import Session

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LOCALSTACK_INTEGRATION") != "1",
    reason="Set RUN_LOCALSTACK_INTEGRATION=1 to run LocalStack integration tests",
)


def test_document_lifecycle_against_localstack(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    monkeypatch: MonkeyPatch,
) -> None:
    endpoint = os.environ["LOCALSTACK_ENDPOINT_URL"]
    region = os.environ["AWS_DEFAULT_REGION"]
    sqs = boto3.client("sqs", endpoint_url=endpoint, region_name=region)
    main_queue_url = os.environ["DOCUMENT_QUEUE_URL"]
    redrive_policy = sqs.get_queue_attributes(
        QueueUrl=main_queue_url, AttributeNames=["RedrivePolicy"]
    )["Attributes"]["RedrivePolicy"]
    assert json.loads(redrive_policy)["maxReceiveCount"] == "3"
    isolated_queue_url = sqs.create_queue(QueueName=f"finguard-test-{tenant.id}")["QueueUrl"]
    monkeypatch.setattr(get_settings(), "document_queue_url", isolated_queue_url)
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add(case)
    db_session.flush()
    base = f"/api/v1/tenants/{tenant.id}"
    content = b"%PDF-1.7 synthetic integration invoice"
    object_key: str | None = None

    try:
        target = client.post(
            f"{base}/cases/{case.id}/documents",
            json={
                "filename": "synthetic.pdf",
                "media_type": "application/pdf",
                "byte_size": len(content),
            },
        )
        assert target.status_code == 201
        upload = target.json()
        document = db_session.scalar(select(Document).where(Document.id == upload["document_id"]))
        assert document is not None
        object_key = document.object_key
        response = httpx.put(
            upload["upload_url"],
            content=content,
            headers=upload["required_headers"],
            trust_env=False,
        )
        assert response.status_code == 200, response.text

        document_url = f"{base}/documents/{upload['document_id']}"
        completed = client.post(document_url + "/complete")
        assert completed.status_code == 200
        job_response = sqs.receive_message(
            QueueUrl=isolated_queue_url, MaxNumberOfMessages=1, WaitTimeSeconds=2
        )
        message = job_response["Messages"][0]
        payload = json.loads(message["Body"])
        assert set(payload) == {"tenant_id", "document_id", "object_key"}
        assert payload["tenant_id"] == str(tenant.id)
        assert process_job(db_session, DocumentJob.model_validate(payload)) is True
        sqs.delete_message(QueueUrl=isolated_queue_url, ReceiptHandle=message["ReceiptHandle"])

        retrieval = client.get(document_url)
        assert retrieval.status_code == 200
        download = httpx.get(retrieval.json()["download_url"], trust_env=False)
        assert download.content == content
        assert client.delete(document_url).status_code == 204
        assert client.get(document_url).status_code == 404
    finally:
        if object_key:
            s3 = boto3.client("s3", endpoint_url=endpoint, region_name=region)
            s3.delete_object(Bucket=os.environ["S3_BUCKET"], Key=object_key)
        sqs.delete_queue(QueueUrl=isolated_queue_url)
