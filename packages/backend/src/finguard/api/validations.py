from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from finguard.auth import require_tenant_roles
from finguard.database import get_session
from finguard.models import (
    Document,
    ExtractionCorrection,
    ExtractionRun,
    InvoiceCase,
    ValidationPolicy,
    ValidationRun,
    Vendor,
)
from finguard.models.identity import Membership
from finguard.schemas.validation import PolicyCreate, PolicyRead, ValidationRunRead
from finguard.validation.domain import Tolerance, outcome_dict, validate_invoice

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["validation"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")
admin_tenant = require_tenant_roles("admin")


def _effective_data(db: Session, run: ExtractionRun) -> dict[str, object]:
    data: dict[str, object] = dict(run.normalized_data or {})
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


def _latest_policy(db: Session, tenant_id: UUID) -> ValidationPolicy | None:
    return db.scalar(
        select(ValidationPolicy)
        .where(ValidationPolicy.tenant_id == tenant_id)
        .order_by(ValidationPolicy.version.desc())
        .limit(1)
    )


@router.get(
    "/validation-policies", response_model=list[PolicyRead], dependencies=[Depends(read_tenant)]
)
def list_policies(
    tenant_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[ValidationPolicy]:
    return list(
        db.scalars(
            select(ValidationPolicy)
            .where(ValidationPolicy.tenant_id == tenant_id)
            .order_by(ValidationPolicy.version)
        ).all()
    )


@router.post("/validation-policies", response_model=PolicyRead, status_code=status.HTTP_201_CREATED)
def create_policy(
    tenant_id: UUID,
    payload: PolicyCreate,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(admin_tenant)],
) -> ValidationPolicy:
    latest_version = (
        db.scalar(
            select(func.max(ValidationPolicy.version)).where(
                ValidationPolicy.tenant_id == tenant_id
            )
        )
        or 0
    )
    policy = ValidationPolicy(
        tenant_id=tenant_id,
        version=latest_version + 1,
        absolute_tolerance=payload.absolute_tolerance,
        percentage_tolerance=payload.percentage_tolerance,
        created_by_id=membership.user_id,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return policy


@router.post(
    "/documents/{document_id}/validate",
    response_model=ValidationRunRead,
    status_code=status.HTTP_201_CREATED,
)
def validate_document(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    _: Annotated[Membership, Depends(write_tenant)],
) -> ValidationRun:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == tenant_id,
            Document.status != "deleted",
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    run = db.scalar(
        select(ExtractionRun)
        .where(
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
            ExtractionRun.status == "succeeded",
        )
        .order_by(ExtractionRun.run_number.desc())
        .limit(1)
    )
    if run is None or run.normalized_data is None:
        raise HTTPException(status_code=409, detail="A completed extraction is required")
    data = _effective_data(db, run)
    case = db.scalar(
        select(InvoiceCase).where(
            InvoiceCase.id == document.case_id, InvoiceCase.tenant_id == tenant_id
        )
    )
    vendor: Vendor | None = None
    if case and case.vendor_id:
        vendor = db.scalar(
            select(Vendor).where(Vendor.id == case.vendor_id, Vendor.tenant_id == tenant_id)
        )
    elif data.get("vendor_gstin"):
        vendor = db.scalar(
            select(Vendor).where(
                Vendor.tenant_id == tenant_id,
                func.upper(Vendor.gstin) == str(data["vendor_gstin"]).upper(),
            )
        )

    duplicate = False
    number = str(data.get("document_number") or "").strip().casefold()
    gstin = str(data.get("vendor_gstin") or "").strip().upper()
    if number and gstin:
        previous_runs = db.scalars(
            select(ExtractionRun)
            .join(Document, Document.id == ExtractionRun.document_id)
            .where(
                ExtractionRun.tenant_id == tenant_id,
                Document.tenant_id == tenant_id,
                ExtractionRun.status == "succeeded",
                Document.id != document_id,
            )
            .order_by(ExtractionRun.document_id, ExtractionRun.run_number.desc())
        ).all()
        seen_docs: set[UUID] = set()
        for prior in previous_runs:
            if prior.document_id in seen_docs:
                continue
            seen_docs.add(prior.document_id)
            prior_data = _effective_data(db, prior)
            if (
                str(prior_data.get("document_number") or "").strip().casefold() == number
                and str(prior_data.get("vendor_gstin") or "").strip().upper() == gstin
            ):
                duplicate = True
                break

    policy = _latest_policy(db, tenant_id)
    absolute = Decimal(str(policy.absolute_tolerance)) if policy else Decimal("0.01")
    percentage = Decimal(str(policy.percentage_tolerance)) if policy else Decimal("0")
    result = validate_invoice(
        data,
        vendor={"name": vendor.name, "gstin": vendor.gstin} if vendor else None,
        duplicate=duplicate,
        tolerance=Tolerance(absolute, percentage),
    )
    serialized = outcome_dict(result)
    record = ValidationRun(
        tenant_id=tenant_id,
        document_id=document_id,
        extraction_run_id=run.id,
        policy_id=policy.id if policy else None,
        policy_version=policy.version if policy else 0,
        policy_snapshot={
            "absolute_tolerance": str(absolute),
            "percentage_tolerance": str(percentage),
        },
        input_snapshot=data,
        status=result.status,
        findings=serialized["findings"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get(
    "/documents/{document_id}/validations",
    response_model=list[ValidationRunRead],
    dependencies=[Depends(read_tenant)],
)
def list_validations(
    tenant_id: UUID, document_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[ValidationRun]:
    document = db.scalar(
        select(Document.id).where(
            Document.id == document_id,
            Document.tenant_id == tenant_id,
            Document.status != "deleted",
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return list(
        db.scalars(
            select(ValidationRun)
            .where(ValidationRun.tenant_id == tenant_id, ValidationRun.document_id == document_id)
            .order_by(ValidationRun.created_at.desc())
        ).all()
    )
