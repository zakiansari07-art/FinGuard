from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AnalysisCreate(BaseModel):
    user_notes: str | None = Field(default=None, max_length=4_000)


class AnalysisRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    extraction_run_id: UUID
    validation_run_id: UUID
    reconciliation_run_id: UUID
    status: Literal["processing", "completed", "failed"]
    provider: str
    model: str
    prompt_version: str
    policy_references: list[dict[str, object]]
    report: dict[str, object] | None
    failure_code: str | None
    created_at: datetime
    completed_at: datetime | None
