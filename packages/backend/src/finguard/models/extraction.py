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
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_extraction_runs_tenant_id"),
        UniqueConstraint("document_id", "run_number", name="uq_extraction_runs_document_run"),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_extraction_runs_tenant_document",
        ),
        CheckConstraint("run_number > 0", name="ck_extraction_runs_run_number_positive"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'succeeded', 'failed')",
            name="ck_extraction_runs_status",
        ),
        Index(
            "ix_extraction_runs_tenant_document_created", "tenant_id", "document_id", "created_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_extraction_runs_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    raw_ocr: Mapped[dict[str, object] | None] = mapped_column(JSON)
    normalized_data: Mapped[dict[str, str | None] | None] = mapped_column(JSON)
    field_confidence: Mapped[dict[str, float | None] | None] = mapped_column(JSON)
    failure_code: Mapped[str | None] = mapped_column(String(50))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ExtractionCorrection(Base):
    __tablename__ = "extraction_corrections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_extraction_corrections_tenant_run",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_extraction_corrections_tenant_creator",
        ),
        Index(
            "ix_extraction_corrections_run_field_created",
            "tenant_id",
            "extraction_run_id",
            "field_name",
            "created_at",
        ),
        UniqueConstraint("correction_order", name="uq_extraction_corrections_order"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    correction_order: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "tenants.id", name="fk_extraction_corrections_tenant_id_tenants", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    extraction_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    field_name: Mapped[str] = mapped_column(String(50), nullable=False)
    corrected_value: Mapped[str | None] = mapped_column(JSON)
    created_by_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
