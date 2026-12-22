from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentUpload(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    media_type: str
    byte_size: int = Field(gt=0)
    document_type: Literal["invoice", "purchase_order", "goods_receipt"] = "invoice"


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    case_id: UUID
    filename: str
    document_type: str
    media_type: str | None
    byte_size: int
    status: str
    failure_code: str | None
    created_at: datetime
    verified_at: datetime | None = None


class UploadTarget(BaseModel):
    document_id: UUID
    status: str
    upload_url: str
    required_headers: dict[str, str]


class DocumentLocation(DocumentRead):
    download_url: str
