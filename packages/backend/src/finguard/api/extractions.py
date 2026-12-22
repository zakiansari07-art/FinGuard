from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from finguard import queue
from finguard.auth import require_tenant_roles
from finguard.config import get_settings
from finguard.database import get_session
from finguard.models import AuditEvent, Document, ExtractionCorrection, ExtractionRun
from finguard.models.identity import Membership
from finguard.schemas.extractions import (
    ExtractionCorrectionCreate,
    ExtractionCorrectionRead,
    ExtractionField,
    ExtractionRunRead,
)

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["extractions"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")


def _document(db: Session, tenant_id: UUID, document_id: UUID) -> Document:
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id)
    )
    if document is None or document.status == "deleted":
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def _run_read(db: Session, run: ExtractionRun) -> ExtractionRunRead:
    corrections = db.scalars(
        select(ExtractionCorrection)
        .where(
            ExtractionCorrection.tenant_id == run.tenant_id,
            ExtractionCorrection.extraction_run_id == run.id,
        )
        .order_by(ExtractionCorrection.correction_order)
    ).all()
    effective_data = dict(run.normalized_data or {})
    latest_correction: dict[str, ExtractionCorrection] = {}
    for correction in corrections:
        latest_correction[correction.field_name] = correction
    for field_name, correction in latest_correction.items():
        effective_data[field_name] = correction.corrected_value
    return ExtractionRunRead(
        id=run.id,
        tenant_id=run.tenant_id,
        document_id=run.document_id,
        run_number=run.run_number,
        provider=run.provider,
        status=run.status,
        raw_ocr=run.raw_ocr,
        normalized_data=run.normalized_data,
        effective_data=effective_data if run.normalized_data is not None else None,
        field_confidence=run.field_confidence,
        failure_code=run.failure_code,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
        corrections=[ExtractionCorrectionRead.model_validate(row) for row in corrections],
    )


@router.get(
    "/documents/{document_id}/extractions",
    response_model=list[ExtractionRunRead],
    dependencies=[Depends(read_tenant)],
)
def list_extractions(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> list[ExtractionRunRead]:
    _document(db, tenant_id, document_id)
    runs = db.scalars(
        select(ExtractionRun)
        .where(
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
        )
        .order_by(ExtractionRun.run_number.desc())
    ).all()
    return [_run_read(db, run) for run in runs]


@router.post(
    "/documents/{document_id}/extractions/retry",
    response_model=ExtractionRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(write_tenant)],
)
def retry_extraction(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> ExtractionRunRead:
    document = _document(db, tenant_id, document_id)
    latest = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
        )
        .order_by(ExtractionRun.run_number.desc())
        .limit(1)
    )
    retryable_document = document.status == "stored" or (
        document.status == "failed" and document.failure_code == "processing_failed"
    )
    if not retryable_document or latest is None or latest.status != "failed":
        raise HTTPException(
            status_code=409, detail="Only failed document extractions can be retried"
        )
    if not document.object_key:
        raise HTTPException(status_code=409, detail="Document object is unavailable")

    run = ExtractionRun(
        id=uuid4(),
        tenant_id=tenant_id,
        document_id=document_id,
        run_number=latest.run_number + 1,
        provider=(
            "mock_textract"
            if get_settings().ocr_provider == "mock"
            else get_settings().ocr_provider
        ),
        status="queued",
    )
    db.add(run)
    db.commit()
    try:
        queue.enqueue_document(
            str(tenant_id), str(document_id), document.object_key, extraction_run_id=run.id
        )
    except Exception as exc:
        run.status = "failed"
        run.failure_code = "enqueue_failed"
        run.completed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(
            status_code=503, detail="Document processing queue is unavailable"
        ) from exc
    return _run_read(db, run)


@router.post(
    "/documents/{document_id}/extractions/{run_id}/corrections/{field_name}",
    response_model=ExtractionCorrectionRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(write_tenant)],
)
def correct_extracted_field(
    tenant_id: UUID,
    document_id: UUID,
    run_id: UUID,
    field_name: ExtractionField,
    payload: ExtractionCorrectionCreate,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(write_tenant)],
) -> ExtractionCorrection:
    document = _document(db, tenant_id, document_id)
    run = db.scalar(
        select(ExtractionRun).where(
            ExtractionRun.id == run_id,
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
            ExtractionRun.status == "succeeded",
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Completed extraction not found")
    correction = ExtractionCorrection(
        tenant_id=tenant_id,
        extraction_run_id=run_id,
        field_name=field_name,
        corrected_value=payload.value,
        created_by_id=membership.user_id,
    )
    document.verified_at = None
    document.verified_by_id = None
    db.add(correction)
    db.flush()
    db.add(
        AuditEvent(
            tenant_id=tenant_id,
            document_id=document_id,
            analysis_run_id=None,
            actor_id=membership.user_id,
            event_type="extraction_corrected",
            details={
                "correction_id": str(correction.id),
                "extraction_run_id": str(run_id),
                "field_name": field_name,
                "correction_order": correction.correction_order,
            },
        )
    )
    db.commit()
    db.refresh(correction)
    return correction
