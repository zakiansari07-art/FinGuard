from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class ValidationPolicy(Base):
    __tablename__ = "validation_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_validation_policies_tenant_id"),
        UniqueConstraint("tenant_id", "version", name="uq_validation_policies_tenant_version"),
        CheckConstraint("version > 0", name="ck_validation_policies_version_positive"),
        CheckConstraint(
            "absolute_tolerance >= 0", name="ck_validation_policies_absolute_nonnegative"
        ),
        CheckConstraint(
            "percentage_tolerance >= 0 AND percentage_tolerance <= 1",
            name="ck_validation_policies_percentage_range",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_validation_policies_tenant_creator",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "tenants.id", name="fk_validation_policies_tenant_id_tenants", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    absolute_tolerance: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    percentage_tolerance: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ValidationRun(Base):
    __tablename__ = "validation_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_validation_runs_tenant_document",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_validation_runs_tenant_extraction",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_id"],
            ["validation_policies.tenant_id", "validation_policies.id"],
            name="fk_validation_runs_tenant_policy",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_validation_runs_tenant_id"),
        CheckConstraint(
            "status IN ('passed', 'review', 'failed', 'not_applicable')",
            name="ck_validation_runs_status",
        ),
        Index(
            "ix_validation_runs_tenant_document_created", "tenant_id", "document_id", "created_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_validation_runs_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    extraction_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    policy_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_snapshot: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    input_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    findings: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
