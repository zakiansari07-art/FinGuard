from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from finguard.schemas.analysis import AnalysisRunRead


class DecisionCreate(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=2_000)


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_order: int
    document_id: UUID
    analysis_run_id: UUID | None
    actor_id: UUID
    event_type: str
    details: dict[str, object]
    created_at: datetime


class WorkspaceAuditEventRead(BaseModel):
    id: str
    source: Literal["document", "membership"]
    event_type: str
    actor_id: UUID
    created_at: datetime
    details: dict[str, object]
    document_id: UUID | None = None
    target_user_id: UUID | None = None


class ReviewStatusRead(BaseModel):
    document_id: UUID
    state: Literal[
        "awaiting_analysis",
        "analysis_failed",
        "reanalysis_required",
        "pending",
        "approved",
        "rejected",
    ]
    analysis: AnalysisRunRead | None
    decision: AuditEventRead | None


class DecisionRead(AuditEventRead):
    pass
