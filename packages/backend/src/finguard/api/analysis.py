from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from finguard.auth import require_tenant_roles
from finguard.config import get_settings
from finguard.database import get_session
from finguard.models import (
    AnalysisRun,
    AnonymizedDocumentContent,
    AuditEvent,
    Document,
    ExtractionCorrection,
    ExtractionRun,
    ReconciliationRun,
    ValidationRun,
)
from finguard.models.identity import Membership
from finguard.pii.redaction import anonymize_text
from finguard.schemas.analysis import AnalysisCreate, AnalysisRunRead
from finguard.workflow.graph import PROMPT_VERSION, WorkflowState, build_report_workflow
from finguard.workflow.reporting import ReportDraft, ReportGenerationError, get_report_generator

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["analysis"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")


def _effective_data(db: Session, run: ExtractionRun) -> dict[str, str | None]:
    data = dict(run.normalized_data or {})
    corrections = db.scalars(
        select(ExtractionCorrection)
        .where(
            ExtractionCorrection.tenant_id == run.tenant_id,
            ExtractionCorrection.extraction_run_id == run.id,
        )
        .order_by(ExtractionCorrection.correction_order)
    ).all()
    for correction in corrections:
        data[correction.field_name] = correction.corrected_value
    return data


def _findings(run_id: UUID, kind: str, values: list[dict[str, object]]) -> list[dict[str, object]]:
    return [{"id": f"{kind}:{run_id}:{index}", **finding} for index, finding in enumerate(values)]


@router.post(
    "/documents/{document_id}/analysis",
    response_model=AnalysisRunRead,
    status_code=status.HTTP_201_CREATED,
)
def create_analysis(
    tenant_id: UUID,
    document_id: UUID,
    payload: AnalysisCreate,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(write_tenant)],
) -> AnalysisRun:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == tenant_id,
            Document.status != "deleted",
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    extraction = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
            ExtractionRun.status == "succeeded",
        )
        .order_by(ExtractionRun.run_number.desc())
        .limit(1)
    )
    if extraction is None:
        raise HTTPException(status_code=409, detail="A completed extraction is required")
    validation = db.scalar(
        select(ValidationRun)
        .where(
            ValidationRun.tenant_id == tenant_id,
            ValidationRun.document_id == document_id,
            ValidationRun.extraction_run_id == extraction.id,
        )
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    reconciliation = db.scalar(
        select(ReconciliationRun)
        .where(
            ReconciliationRun.tenant_id == tenant_id,
            ReconciliationRun.document_id == document_id,
            ReconciliationRun.extraction_run_id == extraction.id,
        )
        .order_by(ReconciliationRun.created_at.desc())
        .limit(1)
    )
    if validation is None or reconciliation is None:
        raise HTTPException(
            status_code=409, detail="Completed validation and reconciliation are required"
        )
    latest_correction = db.scalar(
        select(ExtractionCorrection)
        .where(
            ExtractionCorrection.tenant_id == tenant_id,
            ExtractionCorrection.extraction_run_id == extraction.id,
        )
        .order_by(ExtractionCorrection.correction_order.desc())
        .limit(1)
    )
    if latest_correction and (
        latest_correction.created_at > validation.created_at
        or latest_correction.created_at > reconciliation.created_at
    ):
        raise HTTPException(
            status_code=409,
            detail="Validation and reconciliation must be rerun after extraction corrections",
        )
    redacted = db.scalar(
        select(AnonymizedDocumentContent).where(
            AnonymizedDocumentContent.tenant_id == tenant_id,
            AnonymizedDocumentContent.document_id == document_id,
            AnonymizedDocumentContent.extraction_run_id == extraction.id,
        )
    )
    if redacted is None:
        raise HTTPException(status_code=409, detail="Redacted document content is required")

    data = _effective_data(db, extraction)
    preserved = [
        str(data[field])
        for field in (
            "document_number",
            "vendor_gstin",
            "purchase_order_number",
            "currency",
            "subtotal",
            "tax_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "cess_amount",
            "total_amount",
        )
        if data.get(field)
    ]
    try:
        safe_notes = anonymize_text(payload.user_notes or "", preserve=preserved).text
    except Exception as exc:
        raise HTTPException(status_code=503, detail="User note redaction failed") from exc

    validation_findings = _findings(validation.id, "validation", validation.findings)
    reconciliation_findings = _findings(
        reconciliation.id, "reconciliation", reconciliation.findings
    )
    findings = validation_findings + reconciliation_findings
    selected_fields = {
        field: data[field]
        for field in (
            "document_number",
            "document_date",
            "vendor_gstin",
            "purchase_order_number",
            "currency",
            "subtotal",
            "tax_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "cess_amount",
            "total_amount",
        )
        if data.get(field)
    }
    context: dict[str, object] = {
        "untrusted_redacted_ocr_excerpt": "\n".join(redacted.anonymized_text.splitlines()[:8])[
            :1_200
        ],
        "untrusted_redacted_user_notes": safe_notes[:2_000],
        "structured_business_fields": selected_fields,
        "validation_status": validation.status,
        "reconciliation_status": reconciliation.status,
        "findings": findings,
        "reconciliation_tolerance_snapshot": reconciliation.evidence_snapshot.get(
            "absolute_tolerance"
        ),
    }
    settings = get_settings()
    record = AnalysisRun(
        tenant_id=tenant_id,
        document_id=document_id,
        extraction_run_id=extraction.id,
        validation_run_id=validation.id,
        reconciliation_run_id=reconciliation.id,
        requested_by_id=membership.user_id,
        extraction_correction_order=(
            latest_correction.correction_order if latest_correction else None
        ),
        status="processing",
        provider=settings.llm_provider,
        model=settings.llm_model,
        prompt_version=PROMPT_VERSION,
        policy_references=[],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    failure_code: str | None = None
    state: WorkflowState = {
        "tenant_id": str(tenant_id),
        "context": context,
        "finding_ids": [str(item["id"]) for item in findings],
    }
    try:
        generator = get_report_generator(settings)
        record.provider = generator.provider
        record.model = generator.model
        workflow = build_report_workflow(db, generator)
        state = cast(WorkflowState, workflow.invoke(state))
        failure_code = state.get("failure_code")
        if state.get("status") == "completed":
            draft = state["report"]
            if not isinstance(draft, dict):
                failure_code = "report_output_missing"
            else:
                typed_draft = ReportDraft.model_validate(draft)
                explanations = typed_draft.explanations
                evidence_by_id = {
                    str(item["id"]): item for item in state.get("policy_evidence", [])
                }
                used_ids = {
                    str(reference)
                    for explanation in explanations
                    for reference in explanation.policy_evidence_ids
                }
                record.report = {
                    "summary": typed_draft.summary,
                    "summary_evidence_references": typed_draft.summary_evidence_ids,
                    "validation_status": validation.status,
                    "reconciliation_status": reconciliation.status,
                    "explanations": [
                        {
                            "finding_id": explanation.finding_id,
                            "explanation": explanation.explanation,
                            "evidence_references": [
                                explanation.finding_id,
                                *explanation.policy_evidence_ids,
                            ],
                        }
                        for explanation in explanations
                    ],
                    "policy_citations": [evidence_by_id[key] for key in sorted(used_ids)],
                }
                record.policy_references = state.get("policy_evidence", [])
        elif not failure_code:
            failure_code = "workflow_incomplete"
    except ReportGenerationError as exc:
        failure_code = str(exc)
    except Exception:
        failure_code = "workflow_failed"

    record.status = "completed" if failure_code is None else "failed"
    record.failure_code = failure_code
    record.completed_at = datetime.now(UTC)
    if record.status == "failed":
        record.report = None
    db.add(
        AuditEvent(
            tenant_id=tenant_id,
            document_id=document_id,
            analysis_run_id=record.id,
            actor_id=membership.user_id,
            event_type="analysis_generated",
            details={
                "status": record.status,
                "failure_code": record.failure_code,
                "extraction_run_id": str(extraction.id),
                "validation_run_id": str(validation.id),
                "reconciliation_run_id": str(reconciliation.id),
            },
        )
    )
    db.commit()
    db.refresh(record)
    return record


@router.get(
    "/documents/{document_id}/analysis",
    response_model=list[AnalysisRunRead],
    dependencies=[Depends(read_tenant)],
)
def list_analysis(
    tenant_id: UUID, document_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[AnalysisRun]:
    if (
        db.scalar(
            select(Document.id).where(
                Document.id == document_id,
                Document.tenant_id == tenant_id,
                Document.status != "deleted",
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="Document not found")
    return list(
        db.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.tenant_id == tenant_id, AnalysisRun.document_id == document_id)
            .order_by(AnalysisRun.analysis_order.desc())
        ).all()
    )
