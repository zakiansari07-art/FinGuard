from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from finguard.models import (
    AnonymizedDocumentContent,
    AuditEvent,
    Document,
    ExtractionCorrection,
    ExtractionRun,
    InvoiceCase,
    Membership,
    MembershipAuditEvent,
    ReconciliationRun,
    Tenant,
    User,
    ValidationRun,
    Vendor,
)
from sqlalchemy import select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session


def _document_with_analysis_inputs(
    db: Session, tenant: Tenant, *, case_creator_id: UUID | None = None
) -> Document:
    vendor = Vendor(tenant_id=tenant.id, name="Example Vendor", gstin="27ABCDE1234F1Z5")
    db.add(vendor)
    db.flush()
    case = InvoiceCase(tenant_id=tenant.id, vendor_id=vendor.id, created_by_id=case_creator_id)
    db.add(case)
    db.flush()
    document = Document(
        tenant_id=tenant.id,
        case_id=case.id,
        filename="invoice.pdf",
        byte_size=100,
        status="stored",
    )
    db.add(document)
    db.flush()
    extraction = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="succeeded",
        normalized_data={"document_number": "INV-42", "currency": "INR", "total_amount": "118"},
    )
    db.add(extraction)
    db.flush()
    db.add_all(
        [
            ValidationRun(
                tenant_id=tenant.id,
                document_id=document.id,
                extraction_run_id=extraction.id,
                policy_id=None,
                policy_version=0,
                policy_snapshot={},
                input_snapshot={},
                findings=[],
                status="passed",
            ),
            ReconciliationRun(
                tenant_id=tenant.id,
                document_id=document.id,
                extraction_run_id=extraction.id,
                purchase_order_id=None,
                invoice_lines=[],
                evidence_snapshot={},
                findings=[],
                status="matched",
            ),
            AnonymizedDocumentContent(
                tenant_id=tenant.id,
                document_id=document.id,
                extraction_run_id=extraction.id,
                anonymized_text="INVOICE INV-42 TOTAL INR 118",
                entity_types=[],
            ),
        ]
    )
    db.commit()
    return document


def test_human_decision_is_separate_audited_and_invalidated_by_correction(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    document = _document_with_analysis_inputs(db_session, tenant)
    base = f"/api/v1/tenants/{tenant.id}/documents/{document.id}"
    generated = client.post(f"{base}/analysis", json={})
    assert generated.status_code == 201, generated.text
    analysis = generated.json()
    analysis_id = analysis["id"]
    decision_url = f"{base}/analysis/{analysis_id}/decision"
    body = {"decision": "approve", "reason": "Invoice checked against the evidence."}

    assert client.get(f"{base}/review").json()["state"] == "pending"
    assert client.post(decision_url, json=body).status_code == 403

    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "approver"
    db_session.flush()
    assert client.post(decision_url, json=body).status_code == 403

    reviewer = User(email=f"{uuid4()}@example.test")
    db_session.add(reviewer)
    db_session.flush()
    db_session.add(Membership(tenant_id=tenant.id, user_id=reviewer.id, role="approver"))
    db_session.commit()
    client.headers["Authorization"] = f"Bearer local:{reviewer.id}"
    missing_reason = client.post(decision_url, json={"decision": "reject", "reason": ""})
    assert missing_reason.status_code == 422
    approved = client.post(decision_url, json=body)
    assert approved.status_code == 201, approved.text
    assert approved.json()["details"]["decision"] == "approve"
    assert client.post(decision_url, json=body).status_code == 409
    assert client.get(f"{base}/review").json()["state"] == "approved"

    events = client.get(f"{base}/audit-events").json()
    assert {event["event_type"] for event in events} == {
        "analysis_generated",
        "invoice_decision",
    }
    decision_event = db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.analysis_run_id == analysis_id,
            AuditEvent.event_type == "invoice_decision",
        )
    )
    assert decision_event is not None
    with pytest.raises(ProgrammingError), db_session.begin_nested():
        db_session.execute(
            update(AuditEvent)
            .where(AuditEvent.id == decision_event.id)
            .values(details={"decision": "reject"})
        )

    client.headers["Authorization"] = f"Bearer local:{user.id}"
    membership.role = "member"
    db_session.flush()
    correction = client.post(
        f"{base}/extractions/{analysis['extraction_run_id']}/corrections/total_amount",
        json={"value": "120.00"},
    )
    assert correction.status_code == 201, correction.text
    stale_review = client.get(f"{base}/review").json()
    assert stale_review["state"] == "reanalysis_required"
    assert stale_review["decision"]["details"]["decision"] == "approve"
    assert client.get(f"{base}/audit-events").json()[-1]["event_type"] == "extraction_corrected"

    extraction_id = UUID(analysis["extraction_run_id"])
    correction_record = db_session.get(ExtractionCorrection, UUID(correction.json()["id"]))
    assert correction_record is not None
    rerun_created_at = correction_record.created_at + timedelta(seconds=1)
    db_session.add_all(
        [
            ValidationRun(
                tenant_id=tenant.id,
                document_id=document.id,
                extraction_run_id=extraction_id,
                policy_id=None,
                policy_version=0,
                policy_snapshot={},
                input_snapshot={"total_amount": "120.00"},
                findings=[],
                status="passed",
                created_at=rerun_created_at,
            ),
            ReconciliationRun(
                tenant_id=tenant.id,
                document_id=document.id,
                extraction_run_id=extraction_id,
                purchase_order_id=None,
                invoice_lines=[],
                evidence_snapshot={},
                findings=[],
                status="matched",
                created_at=rerun_created_at,
            ),
        ]
    )
    db_session.commit()
    reanalysis = client.post(f"{base}/analysis", json={})
    assert reanalysis.status_code == 201, reanalysis.text
    assert reanalysis.json()["id"] != analysis_id
    assert client.get(f"{base}/review").json()["state"] == "pending"
    client.headers["Authorization"] = f"Bearer local:{reviewer.id}"
    reapproved = client.post(f"{base}/analysis/{reanalysis.json()['id']}/decision", json=body)
    assert reapproved.status_code == 201, reapproved.text
    assert client.get(f"{base}/review").json()["state"] == "approved"


def test_review_and_decision_are_tenant_scoped_and_require_a_reason(
    client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    document = _document_with_analysis_inputs(db_session, tenant)
    base = f"/api/v1/tenants/{tenant.id}/documents/{document.id}"
    assert client.get(f"{base}/review").json()["state"] == "awaiting_analysis"
    generated = client.post(f"{base}/analysis", json={})
    assert generated.status_code == 201
    analysis_id = generated.json()["id"]
    response = client.post(
        f"{base}/analysis/{analysis_id}/decision",
        json={"decision": "reject", "reason": "No"},
    )
    assert response.status_code == 403
    cross_tenant_review = client.get(f"/api/v1/tenants/{uuid4()}/documents/{document.id}/review")
    assert cross_tenant_review.status_code == 403
    cross_tenant_audit = client.get(
        f"/api/v1/tenants/{uuid4()}/documents/{document.id}/audit-events"
    )
    assert cross_tenant_audit.status_code == 403

    reviewer = User(email=f"{uuid4()}@example.test")
    db_session.add(reviewer)
    db_session.flush()
    db_session.add(Membership(tenant_id=tenant.id, user_id=reviewer.id, role="approver"))
    db_session.commit()
    client.headers["Authorization"] = f"Bearer local:{reviewer.id}"
    decision = client.post(
        f"{base}/analysis/{analysis_id}/decision",
        json={"decision": "reject", "reason": "The supporting documents do not match."},
    )
    assert decision.status_code == 201, decision.text
    assert client.get(f"{base}/review").json()["state"] == "rejected"


def test_invoice_case_creator_cannot_approve(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    document = _document_with_analysis_inputs(db_session, tenant, case_creator_id=user.id)
    worker = User(email=f"{uuid4()}@example.test")
    db_session.add(worker)
    db_session.flush()
    db_session.add(Membership(tenant_id=tenant.id, user_id=worker.id, role="member"))
    db_session.commit()
    client.headers["Authorization"] = f"Bearer local:{worker.id}"
    base = f"/api/v1/tenants/{tenant.id}/documents/{document.id}"
    analysis = client.post(f"{base}/analysis", json={}).json()

    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "approver"
    db_session.commit()
    client.headers["Authorization"] = f"Bearer local:{user.id}"
    response = client.post(
        f"{base}/analysis/{analysis['id']}/decision",
        json={"decision": "approve", "reason": "Reviewed independently."},
    )
    assert response.status_code == 403


def test_workspace_audit_feed_merges_scopes_orders_and_caps_events(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    document = _document_with_analysis_inputs(db_session, tenant)
    created_at = datetime(2026, 1, 1, tzinfo=UTC)
    db_session.add_all(
        [
            AuditEvent(
                tenant_id=tenant.id,
                document_id=document.id,
                actor_id=user.id,
                event_type="analysis_generated",
                details={"index": index},
                created_at=created_at + timedelta(seconds=index * 2),
            )
            for index in range(55)
        ]
        + [
            MembershipAuditEvent(
                tenant_id=tenant.id,
                actor_id=user.id,
                target_user_id=user.id,
                event_type="member_role_changed",
                details={"index": index},
                created_at=created_at + timedelta(seconds=index * 2 + 1),
            )
            for index in range(55)
        ]
    )
    foreign_tenant = Tenant(name="Other", slug=f"other-{uuid4().hex[:8]}")
    db_session.add(foreign_tenant)
    db_session.flush()
    db_session.add(
        MembershipAuditEvent(
            tenant_id=foreign_tenant.id,
            actor_id=user.id,
            target_user_id=user.id,
            event_type="member_removed",
            details={},
            created_at=created_at + timedelta(days=1),
        )
    )
    db_session.commit()

    response = client.get(f"/api/v1/tenants/{tenant.id}/audit-events?limit=100")

    assert response.status_code == 200, response.text
    events = response.json()
    assert len(events) == 100
    assert {event["source"] for event in events} == {"document", "membership"}
    timestamps = [event["created_at"] for event in events]
    assert timestamps == sorted(timestamps, reverse=True)
    assert all(event["source"] != "membership" or "target_user_id" in event for event in events)
    assert client.get(f"/api/v1/tenants/{foreign_tenant.id}/audit-events").status_code == 403
