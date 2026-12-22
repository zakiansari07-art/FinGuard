from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AnonymizedContentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    extraction_run_id: UUID
    anonymized_text: str
    entity_types: list[str]
    created_at: datetime


class PolicyCreate(BaseModel):
    policy_key: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=250)
    content: str = Field(min_length=1, max_length=200_000)
    effective_from: date
    effective_until: date | None = None
    source_reference: str | None = Field(default=None, max_length=500)
    source_object_key: str | None = Field(default=None, max_length=1024)
    source_filename: str | None = Field(default=None, max_length=255)
    source_media_type: str | None = Field(default=None, max_length=100)


class PolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    policy_key: str
    version: int
    title: str
    status: str
    effective_from: date
    effective_until: date | None
    source_reference: str | None
    source_filename: str | None = None
    created_at: datetime


class PolicySearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=20)


class PolicySearchResult(BaseModel):
    policy_id: UUID
    policy_key: str
    version: int
    title: str
    source_reference: str | None
    effective_from: date
    effective_until: date | None
    chunk_index: int
    text: str
    similarity: float
