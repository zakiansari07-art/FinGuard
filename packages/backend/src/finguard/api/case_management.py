from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finguard import storage
from finguard.auth import require_tenant_roles
from finguard.database import get_session
from finguard.models import Document, InvoiceCase, Vendor
from finguard.models.identity import Membership
from finguard.schemas.case_management import CaseCreate, CaseRead, VendorCreate, VendorRead

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["case-management"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")


def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="The record conflicts with existing tenant data"
        ) from exc


@router.post(
    "/vendors",
    response_model=VendorRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(write_tenant)],
)
def create_vendor(
    tenant_id: UUID,
    payload: VendorCreate,
    db: Annotated[Session, Depends(get_session)],
) -> Vendor:
    vendor = Vendor(tenant_id=tenant_id, name=payload.name, gstin=payload.gstin)
    db.add(vendor)
    _commit_or_conflict(db)
    db.refresh(vendor)
    return vendor


@router.get("/vendors", response_model=list[VendorRead], dependencies=[Depends(read_tenant)])
def list_vendors(
    tenant_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    limit: int = Query(default=50, ge=1, le=100),
) -> Sequence[Vendor]:
    return db.scalars(
        select(Vendor).where(Vendor.tenant_id == tenant_id).order_by(Vendor.name).limit(limit)
    ).all()


@router.post(
    "/cases",
    response_model=CaseRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(write_tenant)],
)
def create_case(
    tenant_id: UUID,
    payload: CaseCreate,
    db: Annotated[Session, Depends(get_session)],
) -> InvoiceCase:
    if (
        payload.vendor_id is not None
        and db.scalar(
            select(Vendor.id).where(Vendor.id == payload.vendor_id, Vendor.tenant_id == tenant_id)
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="Vendor must belong to the case tenant")

    case = InvoiceCase(tenant_id=tenant_id, vendor_id=payload.vendor_id)
    db.add(case)
    _commit_or_conflict(db)
    db.refresh(case)
    return case


@router.get("/cases", response_model=list[CaseRead], dependencies=[Depends(read_tenant)])
def list_cases(
    tenant_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    limit: int = Query(default=50, ge=1, le=100),
) -> Sequence[InvoiceCase]:
    return db.scalars(
        select(InvoiceCase)
        .where(InvoiceCase.tenant_id == tenant_id, InvoiceCase.status != "deleted")
        .order_by(InvoiceCase.created_at.desc())
        .limit(limit)
    ).all()


@router.get("/cases/{case_id}", response_model=CaseRead, dependencies=[Depends(read_tenant)])
def get_case(
    tenant_id: UUID,
    case_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> InvoiceCase:
    case = db.scalar(
        select(InvoiceCase).where(
            InvoiceCase.id == case_id,
            InvoiceCase.tenant_id == tenant_id,
            InvoiceCase.status != "deleted",
        )
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


@router.delete("/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(
    tenant_id: UUID,
    case_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    _: Annotated[Membership, Depends(write_tenant)],
) -> None:
    case = db.scalar(
        select(InvoiceCase).where(
            InvoiceCase.id == case_id,
            InvoiceCase.tenant_id == tenant_id,
            InvoiceCase.status != "deleted",
        )
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    documents = db.scalars(
        select(Document).where(Document.tenant_id == tenant_id, Document.case_id == case_id)
    ).all()
    try:
        for document in documents:
            if document.object_key and document.status != "deleted":
                storage.delete_document(document.object_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Case files could not be deleted") from exc
    for document in documents:
        document.status = "deleted"
        document.failure_code = None
    case.status = "deleted"
    db.commit()
