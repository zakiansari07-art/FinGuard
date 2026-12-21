from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finguard.auth import require_tenant_roles
from finguard.database import get_session
from finguard.models import (
    AnalysisRun,
    AuditEvent,
    Document,
    ExtractionCorrection,
    ExtractionRun,
    InvoiceCase,
    MembershipAuditEvent,
    ReconciliationRun,
    ValidationRun,
)
from finguard.models.identity import Membership
from finguard.schemas.reviews import (
    AuditEventRead,
    DecisionCreate,
    DecisionRead,
    ReviewStatusRead,
    WorkspaceAuditEventRead,
)

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["reviews"])
read_tenant = require_tenant_roles("admin", "member", "approver")
approver_tenant = require_tenant_roles("approver")


def _evidence_is_current(db: Session, analysis: AnalysisRun) -> bool:
    latest_analysis = db.scalar(
        select(AnalysisRun)
        .where(
            AnalysisRun.tenant_id == analysis.tenant_id,
            AnalysisRun.document_id == analysis.document_id,
        )
        .order_by(AnalysisRun.analysis_order.desc())
        .limit(1)
    )
    extraction = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.tenant_id == analysis.tenant_id,
            ExtractionRun.document_id == analysis.document_id,
            ExtractionRun.status == "succeeded",
        )
        .order_by(ExtractionRun.run_number.desc())
        .limit(1)
    )
    if extraction is None:
        return False
    validation = db.scalar(
        select(ValidationRun)
        .where(
            ValidationRun.tenant_id == analysis.tenant_id,
            ValidationRun.document_id == analysis.document_id,
            ValidationRun.extraction_run_id == extraction.id,
        )
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    reconciliation = db.scalar(
        select(ReconciliationRun)
        .where(
            ReconciliationRun.tenant_id == analysis.tenant_id,
            ReconciliationRun.document_id == analysis.document_id,
            ReconciliationRun.extraction_run_id == extraction.id,
        )
        .order_by(ReconciliationRun.created_at.desc())
        .limit(1)
    )
    latest_correction = db.scalar(
        select(ExtractionCorrection)
        .where(
            ExtractionCorrection.tenant_id == analysis.tenant_id,
            ExtractionCorrection.extraction_run_id == extraction.id,
        )
        .order_by(ExtractionCorrection.correction_order.desc())
        .limit(1)
    )
    correction_order = latest_correction.correction_order if latest_correction else None
    correction_is_validated = latest_correction is None or (
        validation is not None
        and reconciliation is not None
        and latest_correction.created_at <= validation.created_at
        and latest_correction.created_at <= reconciliation.created_at
    )
    return bool(
        latest_analysis is not None
        and latest_analysis.id == analysis.id
        and extraction.id == analysis.extraction_run_id
        and validation is not None
        and validation.id == analysis.validation_run_id
        and reconciliation is not None
        and reconciliation.id == analysis.reconciliation_run_id
        and correction_order == analysis.extraction_correction_order
        and correction_is_validated
    )


def _document(db: Session, tenant_id: UUID, document_id: UUID) -> Document:
    document = db.scalar(
        select(Document).where(
            Document.tenant_id == tenant_id,
            Document.id == document_id,
            Document.status != "deleted",
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get(
    "/documents/{document_id}/review",
    response_model=ReviewStatusRead,
    dependencies=[Depends(read_tenant)],
)
def get_review_status(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> ReviewStatusRead:
    _document(db, tenant_id, document_id)
    analysis = db.scalar(
        select(AnalysisRun)
        .where(
            AnalysisRun.tenant_id == tenant_id,
            AnalysisRun.document_id == document_id,
        )
        .order_by(AnalysisRun.analysis_order.desc())
        .limit(1)
    )
    if analysis is None:
        return ReviewStatusRead(
            document_id=document_id, state="awaiting_analysis", analysis=None, decision=None
        )
    if analysis.status != "completed":
        return ReviewStatusRead(
            document_id=document_id,
            state="analysis_failed",
            analysis=analysis,
            decision=None,
        )
    decision = db.scalar(
        select(AuditEvent).where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.analysis_run_id == analysis.id,
            AuditEvent.event_type == "invoice_decision",
        )
    )
    if not _evidence_is_current(db, analysis):
        return ReviewStatusRead(
            document_id=document_id,
            state="reanalysis_required",
            analysis=analysis,
            decision=decision,
        )
    if decision is None:
        return ReviewStatusRead(
            document_id=document_id, state="pending", analysis=analysis, decision=None
        )
    if decision.details.get("decision") == "approve":
        return ReviewStatusRead(
            document_id=document_id, state="approved", analysis=analysis, decision=decision
        )
    return ReviewStatusRead(
        document_id=document_id,
        state="rejected",
        analysis=analysis,
        decision=decision,
    )


@router.post(
    "/documents/{document_id}/analysis/{analysis_run_id}/decision",
    response_model=DecisionRead,
    status_code=status.HTTP_201_CREATED,
)
def decide_analysis(
    tenant_id: UUID,
    document_id: UUID,
    analysis_run_id: UUID,
    payload: DecisionCreate,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(approver_tenant)],
) -> AuditEvent:
    document = _document(db, tenant_id, document_id)
    analysis = db.scalar(
        select(AnalysisRun).where(
            AnalysisRun.tenant_id == tenant_id,
            AnalysisRun.document_id == document_id,
            AnalysisRun.id == analysis_run_id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    if analysis.status != "completed":
        raise HTTPException(status_code=409, detail="Only completed analyses can be decided")
    if analysis.requested_by_id == membership.user_id:
        raise HTTPException(
            status_code=403, detail="Analysis requester cannot approve their own work"
        )
    invoice_case = db.scalar(
        select(InvoiceCase).where(
            InvoiceCase.tenant_id == tenant_id,
            InvoiceCase.id == document.case_id,
        )
    )
    if invoice_case is not None and invoice_case.created_by_id == membership.user_id:
        raise HTTPException(status_code=403, detail="Case creator cannot approve their own case")
    if not _evidence_is_current(db, analysis):
        raise HTTPException(
            status_code=409,
            detail="Evidence changed; rerun validation, reconciliation and analysis before review",
        )
    if (
        db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.analysis_run_id == analysis.id,
                AuditEvent.event_type == "invoice_decision",
            )
        )
        is not None
    ):
        raise HTTPException(status_code=409, detail="This analysis already has a decision")

    event = AuditEvent(
        tenant_id=tenant_id,
        document_id=document_id,
        analysis_run_id=analysis.id,
        actor_id=membership.user_id,
        event_type="invoice_decision",
        details={
            "decision": payload.decision,
            "reason": payload.reason,
            "extraction_run_id": str(analysis.extraction_run_id),
            "validation_run_id": str(analysis.validation_run_id),
            "reconciliation_run_id": str(analysis.reconciliation_run_id),
        },
    )
    try:
        with db.begin_nested():
            db.add(event)
            db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="This analysis already has a decision") from exc
    db.commit()
    db.refresh(event)
    return event


@router.get(
    "/documents/{document_id}/audit-events",
    response_model=list[AuditEventRead],
    dependencies=[Depends(read_tenant)],
)
def list_audit_events(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> list[AuditEvent]:
    _document(db, tenant_id, document_id)
    return list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == tenant_id, AuditEvent.document_id == document_id)
            .order_by(AuditEvent.event_order)
        ).all()
    )


@router.get(
    "/audit-events",
    response_model=list[WorkspaceAuditEventRead],
    dependencies=[Depends(read_tenant)],
)
def list_workspace_audit_events(
    tenant_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[WorkspaceAuditEventRead]:
    document_events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
    ).all()
    membership_events = db.scalars(
        select(MembershipAuditEvent)
        .where(MembershipAuditEvent.tenant_id == tenant_id)
        .order_by(MembershipAuditEvent.created_at.desc(), MembershipAuditEvent.id.desc())
        .limit(limit)
    ).all()
    events = [
        WorkspaceAuditEventRead(
            id=f"document:{event.id}",
            source="document",
            event_type=event.event_type,
            actor_id=event.actor_id,
            created_at=event.created_at,
            details=event.details,
            document_id=event.document_id,
        )
        for event in document_events
    ] + [
        WorkspaceAuditEventRead(
            id=f"membership:{event.id}",
            source="membership",
            event_type=event.event_type,
            actor_id=event.actor_id,
            created_at=event.created_at,
            details=event.details,
            target_user_id=event.target_user_id,
        )
        for event in membership_events
    ]
    return sorted(events, key=lambda event: (event.created_at, event.id), reverse=True)[:limit]
