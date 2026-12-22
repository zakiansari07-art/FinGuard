from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PurchaseOrderLineCreate(BaseModel):
    line_number: int = Field(gt=0)
    item_code: str | None = Field(default=None, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)


class PurchaseOrderCreate(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    vendor_id: UUID
    case_id: UUID | None = None
    order_date: date | None = None
    lines: list[PurchaseOrderLineCreate] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_line_numbers(self) -> "PurchaseOrderCreate":
        numbers = [line.line_number for line in self.lines]
        if len(numbers) != len(set(numbers)):
            raise ValueError("PO line numbers must be unique")
        return self


class PurchaseOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    line_number: int
    item_code: str | None
    description: str
    ordered_quantity: Decimal
    unit_price: Decimal
    amount: Decimal


class PurchaseOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    vendor_id: UUID
    number: str
    order_date: date | None
    created_at: datetime
    lines: list[PurchaseOrderLineRead]


class GoodsReceiptLineCreate(BaseModel):
    purchase_order_line_id: UUID
    received_quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class GoodsReceiptCreate(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    receipt_date: date | None = None
    lines: list[GoodsReceiptLineCreate] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_po_lines(self) -> "GoodsReceiptCreate":
        line_ids = [line.purchase_order_line_id for line in self.lines]
        if len(line_ids) != len(set(line_ids)):
            raise ValueError("A goods receipt can reference each PO line only once")
        return self


class GoodsReceiptLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    purchase_order_line_id: UUID
    received_quantity: Decimal


class GoodsReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    purchase_order_id: UUID
    number: str
    receipt_date: date | None
    lines: list[GoodsReceiptLineRead]


class InvoiceLineInput(BaseModel):
    line_number: int = Field(gt=0)
    item_code: str | None = Field(default=None, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)


class ReconciliationCreate(BaseModel):
    invoice_lines: list[InvoiceLineInput] = Field(min_length=1, max_length=200)


class ReconciliationFindingRead(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    message: str
    evidence: dict[str, str | None]


class ReconciliationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    extraction_run_id: UUID
    purchase_order_id: UUID | None
    invoice_lines: list[dict[str, object]]
    evidence_snapshot: dict[str, object]
    findings: list[ReconciliationFindingRead]
    status: Literal["matched", "review", "discrepancy", "incomplete"]
    created_at: datetime
