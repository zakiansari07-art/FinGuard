from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ExtractionField = Literal[
    "document_type",
    "document_number",
    "document_date",
    "vendor_name",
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
    "line_description",
    "quantity",
    "unit_price",
    "received_quantity",
    "line_items",
]


class ExtractionCorrectionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    value: str | None


class ExtractionCorrectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    field_name: str
    corrected_value: str | None
    created_by_id: UUID
    created_at: datetime


class ExtractionRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    document_id: UUID
    run_number: int
    provider: str
    status: str
    raw_ocr: dict[str, object] | None
    normalized_data: dict[str, str | None] | None
    effective_data: dict[str, str | None] | None
    field_confidence: dict[str, float | None] | None
    failure_code: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    corrections: list[ExtractionCorrectionRead]
