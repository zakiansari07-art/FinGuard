from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        UniqueConstraint("analysis_order", name="uq_analysis_runs_order"),
        UniqueConstraint("tenant_id", "id", name="uq_analysis_runs_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_analysis_runs_tenant_document",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_analysis_runs_tenant_extraction",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "validation_run_id"],
            ["validation_runs.tenant_id", "validation_runs.id"],
            name="fk_analysis_runs_tenant_validation",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reconciliation_run_id"],
            ["reconciliation_runs.tenant_id", "reconciliation_runs.id"],
            name="fk_analysis_runs_tenant_reconciliation",
        ),
        CheckConstraint(
            "status IN ('processing', 'completed', 'failed')", name="ck_analysis_runs_status"
        ),
        Index("ix_analysis_runs_tenant_document_created", "tenant_id", "document_id", "created_at"),
        ForeignKeyConstraint(
            ["tenant_id", "requested_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_analysis_runs_tenant_requester",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_order: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_analysis_runs_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    extraction_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    validation_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reconciliation_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    requested_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    extraction_correction_order: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="processing")
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(30), nullable=False)
    policy_references: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    report: Mapped[dict[str, object] | None] = mapped_column(JSON)
    failure_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
