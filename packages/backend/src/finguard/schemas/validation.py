from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyCreate(BaseModel):
    absolute_tolerance: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    percentage_tolerance: Decimal = Field(ge=0, le=1, max_digits=8, decimal_places=6)


class PolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    absolute_tolerance: Decimal
    percentage_tolerance: Decimal
    created_at: datetime


class FindingRead(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    field: str | None
    message: str
    evidence: dict[str, str | None]


class ValidationRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    extraction_run_id: UUID
    policy_version: int
    policy_snapshot: dict[str, str]
    input_snapshot: dict[str, object]
    status: Literal["passed", "review", "failed", "not_applicable"]
    findings: list[FindingRead]
    created_at: datetime
