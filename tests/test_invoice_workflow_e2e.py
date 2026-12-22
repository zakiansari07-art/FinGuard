"""End-to-end API coverage for the invoice-to-human-decision workflow."""

from uuid import uuid4

from fastapi.testclient import TestClient
from finguard import queue, storage
from finguard.models import Membership, Tenant, User
from finguard.worker.main import DocumentJob, process_job
from pytest import MonkeyPatch
from sqlalchemy.orm import Session


def test_invoice_upload_reconciliation_analysis_and_human_decision(
    client: TestClient,
    db_session: Session,
    tenant: Tenant,
    user: User,
    monkeypatch: MonkeyPatch,
) -> None:
    base = f"/api/v1/tenants/{tenant.id}"
    created_vendor = client.post(
        f"{base}/vendors",
        json={"name": "MAHARASHTRA INDUSTRIAL SUPPLIES PVT LTD", "gstin": "27ABCDE1234F1Z5"},
    )
    assert created_vendor.status_code == 201, created_vendor.text
    vendor = created_vendor.json()
    created_case = client.post(f"{base}/cases", json={"vendor_id": vendor["id"]})
    assert created_case.status_code == 201, created_case.text
    case_id = created_case.json()["id"]

    monkeypatch.setattr(storage, "create_upload_url", lambda *_: "http://storage/upload")
    monkeypatch.setattr(
        storage,
        "head_document",
        lambda *_: {"ContentLength": 32, "ContentType": "application/pdf"},
    )
    monkeypatch.setattr(storage, "read_signature", lambda *_: b"%PDF-1.7 synthetic")
    enqueued: list[tuple[str, str, str]] = []
    monkeypatch.setattr(queue, "enqueue_document", lambda *args: enqueued.append(args))

    created_upload = client.post(
        f"{base}/cases/{case_id}/documents",
        json={
            "filename": "synthetic-invoice.pdf",
            "media_type": "application/pdf",
            "byte_size": 32,
        },
    )
    assert created_upload.status_code == 201, created_upload.text
    upload = created_upload.json()
    document_id = upload["document_id"]
    completed = client.post(f"{base}/documents/{document_id}/complete")
    assert completed.status_code == 200, completed.text
    assert len(enqueued) == 1

    assert (
        process_job(
            db_session,
            DocumentJob(tenant_id=tenant.id, document_id=document_id, object_key=enqueued[0][2]),
        )
        is True
    )

    extraction_response = client.get(f"{base}/documents/{document_id}/extractions")
    assert extraction_response.status_code == 200
    extraction = extraction_response.json()[0]
    assert extraction["effective_data"]["document_number"] == "INV-2026-1042"

    validation = client.post(f"{base}/documents/{document_id}/validate")
    assert validation.status_code == 201, validation.text
    assert validation.json()["status"] == "passed"

    order_response = client.post(
        f"{base}/purchase-orders",
        json={
            "number": "PO-7781",
            "vendor_id": vendor["id"],
            "lines": [
                {
                    "line_number": 1,
                    "description": "Industrial supplies",
                    "quantity": "1",
                    "unit_price": "10000.00",
                    "amount": "10000.00",
                }
            ],
        },
    )
    assert order_response.status_code == 201, order_response.text
    order = order_response.json()
    receipt = client.post(
        f"{base}/purchase-orders/{order['id']}/goods-receipts",
        json={
            "number": "GRN-2026-332",
            "lines": [
                {
                    "purchase_order_line_id": order["lines"][0]["id"],
                    "received_quantity": "1",
                }
            ],
        },
    )
    assert receipt.status_code == 201, receipt.text

    reconciliation = client.post(
        f"{base}/documents/{document_id}/reconcile",
        json={
            "invoice_lines": [
                {
                    "line_number": 1,
                    "description": "Industrial supplies",
                    "quantity": "1",
                    "unit_price": "10000.00",
                    "amount": "10000.00",
                }
            ]
        },
    )
    assert reconciliation.status_code == 201, reconciliation.text
    assert reconciliation.json()["status"] == "matched"

    analysis = client.post(f"{base}/documents/{document_id}/analysis", json={})
    assert analysis.status_code == 201, analysis.text
    assert analysis.json()["status"] == "completed"
    assert client.get(f"{base}/documents/{document_id}/review").json()["state"] == "pending"

    approver = User(email=f"approver-{uuid4()}@example.test")
    db_session.add(approver)
    db_session.flush()
    db_session.add(Membership(tenant_id=tenant.id, user_id=approver.id, role="approver"))
    db_session.flush()
    client.headers["Authorization"] = f"Bearer local:{approver.id}"
    decision = client.post(
        f"{base}/documents/{document_id}/analysis/{analysis.json()['id']}/decision",
        json={"decision": "approve", "reason": "Invoice and receipt evidence match."},
    )
    assert decision.status_code == 201, decision.text
    assert decision.json()["analysis_run_id"] == analysis.json()["id"]
    assert decision.json()["actor_id"] == str(approver.id)
    assert client.get(f"{base}/documents/{document_id}/review").json()["state"] == "approved"

    audit = client.get(f"{base}/documents/{document_id}/audit-events")
    assert audit.status_code == 200
    assert [event["event_type"] for event in audit.json()] == [
        "analysis_generated",
        "invoice_decision",
    ]
