from decimal import Decimal
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finguard.auth import require_tenant_roles
from finguard.database import get_session
from finguard.models import (
    Document,
    ExtractionCorrection,
    ExtractionRun,
    GoodsReceipt,
    GoodsReceiptLine,
    InvoiceCase,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationRun,
    ValidationPolicy,
    Vendor,
)
from finguard.models.identity import Membership
from finguard.reconciliation.domain import (
    OrderLine,
    ReceiptLine,
    parse_line,
    reconcile,
    result_dict,
)
from finguard.schemas.reconciliation import (
    GoodsReceiptCreate,
    GoodsReceiptRead,
    PurchaseOrderCreate,
    PurchaseOrderRead,
    ReconciliationCreate,
    ReconciliationRead,
)

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["reconciliation"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Procurement record conflicts with tenant data"
        ) from exc


def _order_read(db: Session, order: PurchaseOrder) -> PurchaseOrderRead:
    lines = db.scalars(
        select(PurchaseOrderLine)
        .where(
            PurchaseOrderLine.tenant_id == order.tenant_id,
            PurchaseOrderLine.purchase_order_id == order.id,
        )
        .order_by(PurchaseOrderLine.line_number)
    ).all()
    return PurchaseOrderRead.model_validate(
        {
            **{
                key: getattr(order, key)
                for key in ("id", "vendor_id", "number", "order_date", "created_at")
            },
            "lines": lines,
        }
    )


def _receipt_read(db: Session, receipt: GoodsReceipt) -> GoodsReceiptRead:
    lines = db.scalars(
        select(GoodsReceiptLine).where(
            GoodsReceiptLine.tenant_id == receipt.tenant_id,
            GoodsReceiptLine.goods_receipt_id == receipt.id,
        )
    ).all()
    return GoodsReceiptRead.model_validate(
        {
            **{
                key: getattr(receipt, key)
                for key in ("id", "purchase_order_id", "number", "receipt_date")
            },
            "lines": lines,
        }
    )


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


@router.post(
    "/purchase-orders", response_model=PurchaseOrderRead, status_code=status.HTTP_201_CREATED
)
def create_purchase_order(
    tenant_id: UUID,
    payload: PurchaseOrderCreate,
    db: Annotated[Session, Depends(get_session)],
    _: Annotated[Membership, Depends(write_tenant)],
) -> PurchaseOrderRead:
    if (
        db.scalar(
            select(Vendor.id).where(Vendor.id == payload.vendor_id, Vendor.tenant_id == tenant_id)
        )
        is None
    ):
        raise HTTPException(
            status_code=422, detail="Vendor must belong to the purchase order tenant"
        )
    if payload.case_id is not None:
        invoice_case = db.scalar(
            select(InvoiceCase).where(
                InvoiceCase.id == payload.case_id,
                InvoiceCase.tenant_id == tenant_id,
                InvoiceCase.status != "deleted",
            )
        )
        if invoice_case is None:
            raise HTTPException(status_code=404, detail="Case not found")
        if invoice_case.vendor_id not in (None, payload.vendor_id):
            raise HTTPException(status_code=409, detail="Case is linked to a different supplier")
        invoice_case.vendor_id = payload.vendor_id
    existing_order = db.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.tenant_id == tenant_id,
            func.lower(PurchaseOrder.number) == payload.number.strip().casefold(),
        )
    )
    if existing_order is not None:
        existing = _order_read(db, existing_order)
        same_lines = len(existing.lines) == len(payload.lines) and all(
            (
                current.line_number,
                current.item_code,
                current.description,
                current.ordered_quantity,
                current.unit_price,
                current.amount,
            )
            == (
                incoming.line_number,
                incoming.item_code,
                incoming.description,
                incoming.quantity,
                incoming.unit_price,
                incoming.amount,
            )
            for current, incoming in zip(existing.lines, payload.lines, strict=True)
        )
        if (
            existing_order.vendor_id == payload.vendor_id
            and existing_order.order_date == payload.order_date
            and same_lines
        ):
            return existing
        raise HTTPException(
            status_code=409, detail="A different purchase order already uses this number"
        )
    order = PurchaseOrder(
        tenant_id=tenant_id,
        vendor_id=payload.vendor_id,
        number=payload.number.strip(),
        order_date=payload.order_date,
    )
    db.add(order)
    db.flush()
    db.add_all(
        [
            PurchaseOrderLine(
                tenant_id=tenant_id,
                purchase_order_id=order.id,
                line_number=line.line_number,
                item_code=line.item_code,
                description=line.description,
                ordered_quantity=line.quantity,
                unit_price=line.unit_price,
                amount=line.amount,
            )
            for line in payload.lines
        ]
    )
    _commit(db)
    db.refresh(order)
    return _order_read(db, order)


@router.get(
    "/purchase-orders", response_model=list[PurchaseOrderRead], dependencies=[Depends(read_tenant)]
)
def list_purchase_orders(
    tenant_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[PurchaseOrderRead]:
    orders = db.scalars(
        select(PurchaseOrder)
        .where(PurchaseOrder.tenant_id == tenant_id)
        .order_by(PurchaseOrder.created_at.desc())
    ).all()
    return [_order_read(db, order) for order in orders]


@router.get(
    "/purchase-orders/{order_id}",
    response_model=PurchaseOrderRead,
    dependencies=[Depends(read_tenant)],
)
def get_purchase_order(
    tenant_id: UUID, order_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> PurchaseOrderRead:
    order = db.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.id == order_id, PurchaseOrder.tenant_id == tenant_id
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return _order_read(db, order)


@router.post(
    "/purchase-orders/{order_id}/goods-receipts",
    response_model=GoodsReceiptRead,
    status_code=status.HTTP_201_CREATED,
)
def create_goods_receipt(
    tenant_id: UUID,
    order_id: UUID,
    payload: GoodsReceiptCreate,
    db: Annotated[Session, Depends(get_session)],
    _: Annotated[Membership, Depends(write_tenant)],
) -> GoodsReceiptRead:
    order = db.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.id == order_id, PurchaseOrder.tenant_id == tenant_id
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    line_ids = {
        line.id
        for line in db.scalars(
            select(PurchaseOrderLine).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == order_id,
            )
        ).all()
    }
    if any(line.purchase_order_line_id not in line_ids for line in payload.lines):
        raise HTTPException(
            status_code=422,
            detail="Every receipt line must reference a line on this purchase order",
        )
    existing_receipt = db.scalar(
        select(GoodsReceipt).where(
            GoodsReceipt.tenant_id == tenant_id,
            GoodsReceipt.purchase_order_id == order_id,
            func.lower(GoodsReceipt.number) == payload.number.strip().casefold(),
        )
    )
    if existing_receipt is not None:
        existing = _receipt_read(db, existing_receipt)
        existing_lines = {
            line.purchase_order_line_id: line.received_quantity for line in existing.lines
        }
        incoming_lines = {
            line.purchase_order_line_id: line.received_quantity for line in payload.lines
        }
        if (
            existing_receipt.receipt_date == payload.receipt_date
            and existing_lines == incoming_lines
        ):
            return existing
        raise HTTPException(status_code=409, detail="A different GRN already uses this number")
    receipt = GoodsReceipt(
        tenant_id=tenant_id,
        purchase_order_id=order_id,
        number=payload.number.strip(),
        receipt_date=payload.receipt_date,
    )
    db.add(receipt)
    db.flush()
    db.add_all(
        [
            GoodsReceiptLine(
                tenant_id=tenant_id,
                goods_receipt_id=receipt.id,
                purchase_order_line_id=line.purchase_order_line_id,
                received_quantity=line.received_quantity,
            )
            for line in payload.lines
        ]
    )
    _commit(db)
    db.refresh(receipt)
    return _receipt_read(db, receipt)


@router.get(
    "/purchase-orders/{order_id}/goods-receipts",
    response_model=list[GoodsReceiptRead],
    dependencies=[Depends(read_tenant)],
)
def list_goods_receipts(
    tenant_id: UUID, order_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[GoodsReceiptRead]:
    if (
        db.scalar(
            select(PurchaseOrder.id).where(
                PurchaseOrder.id == order_id, PurchaseOrder.tenant_id == tenant_id
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="Purchase order not found")
    receipts = db.scalars(
        select(GoodsReceipt)
        .where(GoodsReceipt.tenant_id == tenant_id, GoodsReceipt.purchase_order_id == order_id)
        .order_by(GoodsReceipt.receipt_date, GoodsReceipt.created_at)
    ).all()
    return [_receipt_read(db, receipt) for receipt in receipts]


@router.post(
    "/documents/{document_id}/reconcile",
    response_model=ReconciliationRead,
    status_code=status.HTTP_201_CREATED,
)
def reconcile_document(
    tenant_id: UUID,
    document_id: UUID,
    payload: ReconciliationCreate,
    db: Annotated[Session, Depends(get_session)],
    _: Annotated[Membership, Depends(write_tenant)],
) -> ReconciliationRun:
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
    data = _effective_data(db, extraction)
    if data.get("document_type") != "invoice":
        raise HTTPException(status_code=409, detail="Only invoice documents can be reconciled")
    po_number = (data.get("purchase_order_number") or "").strip()
    order = (
        db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == tenant_id,
                func.lower(PurchaseOrder.number) == po_number.lower(),
            )
        )
        if po_number
        else None
    )
    case = db.scalar(
        select(InvoiceCase).where(
            InvoiceCase.id == document.case_id, InvoiceCase.tenant_id == tenant_id
        )
    )
    if order and case and case.vendor_id and order.vendor_id != case.vendor_id:
        order = None
    invoice_lines = [parse_line(line.model_dump(mode="json")) for line in payload.invoice_lines]
    serialized_lines = [line.model_dump(mode="json") for line in payload.invoice_lines]
    findings: list[dict[str, object]]
    if order is None:
        findings = [
            {
                "code": "PO_MISSING",
                "severity": "warning",
                "message": "No matching purchase order was found; reconciliation is incomplete.",
                "evidence": {"purchase_order_number": po_number or None},
            }
        ]
        outcome_status = "incomplete"
        evidence_snapshot: dict[str, object] = {
            "purchase_order_number": po_number or None,
            "absolute_tolerance": "0.01",
            "percentage_tolerance": "0",
            "order_lines": [],
            "receipt_lines": [],
        }
    else:
        po_rows = db.scalars(
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == order.id,
            )
            .order_by(PurchaseOrderLine.line_number)
        ).all()
        receipt_rows = db.execute(
            select(GoodsReceiptLine.purchase_order_line_id, GoodsReceiptLine.received_quantity)
            .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptLine.goods_receipt_id)
            .where(
                GoodsReceiptLine.tenant_id == tenant_id,
                GoodsReceipt.tenant_id == tenant_id,
                GoodsReceipt.purchase_order_id == order.id,
            )
        ).all()
        policy = db.scalar(
            select(ValidationPolicy)
            .where(ValidationPolicy.tenant_id == tenant_id)
            .order_by(ValidationPolicy.version.desc())
            .limit(1)
        )
        absolute = Decimal(str(policy.absolute_tolerance)) if policy else Decimal("0.01")
        percentage = Decimal(str(policy.percentage_tolerance)) if policy else Decimal("0")
        evidence_snapshot = {
            "purchase_order_number": order.number,
            "absolute_tolerance": str(absolute),
            "percentage_tolerance": str(percentage),
            "order_lines": [
                {
                    "id": str(row.id),
                    "line_number": row.line_number,
                    "item_code": row.item_code,
                    "description": row.description,
                    "quantity": str(row.ordered_quantity),
                    "unit_price": str(row.unit_price),
                    "amount": str(row.amount),
                }
                for row in po_rows
            ],
            "receipt_lines": [
                {
                    "purchase_order_line_id": str(row.purchase_order_line_id),
                    "quantity": str(row.received_quantity),
                }
                for row in receipt_rows
            ],
        }
        result = reconcile(
            invoice_lines,
            [
                OrderLine(
                    id=str(row.id),
                    line_number=row.line_number,
                    item_code=row.item_code,
                    description=row.description,
                    quantity=row.ordered_quantity,
                    unit_price=row.unit_price,
                    amount=row.amount,
                )
                for row in po_rows
            ],
            [
                ReceiptLine(
                    purchase_order_line_id=str(row.purchase_order_line_id),
                    quantity=row.received_quantity,
                )
                for row in receipt_rows
            ],
            has_goods_receipts=bool(receipt_rows),
            absolute_tolerance=absolute,
            percentage_tolerance=percentage,
        )
        serialized = result_dict(result)
        findings = cast(list[dict[str, object]], serialized["findings"])
        outcome_status = result.status
    record = ReconciliationRun(
        tenant_id=tenant_id,
        document_id=document_id,
        extraction_run_id=extraction.id,
        purchase_order_id=order.id if order else None,
        invoice_lines=serialized_lines,
        evidence_snapshot=evidence_snapshot,
        findings=findings,
        status=outcome_status,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get(
    "/documents/{document_id}/reconciliations",
    response_model=list[ReconciliationRead],
    dependencies=[Depends(read_tenant)],
)
def list_reconciliations(
    tenant_id: UUID, document_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[ReconciliationRun]:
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
            select(ReconciliationRun)
            .where(
                ReconciliationRun.tenant_id == tenant_id,
                ReconciliationRun.document_id == document_id,
            )
            .order_by(ReconciliationRun.created_at.desc())
        ).all()
    )
