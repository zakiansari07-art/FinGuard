from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class InvoiceCase(Base):
    __tablename__ = "invoice_cases"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_invoice_cases_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "vendor_id"],
            ["vendors.tenant_id", "vendors.id"],
            name="fk_invoice_cases_tenant_vendor",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_invoice_cases_tenant_creator",
        ),
        Index("ix_invoice_cases_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_invoice_cases_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    vendor_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_documents_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["invoice_cases.tenant_id", "invoice_cases.id"],
            name="fk_documents_tenant_case",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "verified_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_documents_tenant_verifier",
        ),
        CheckConstraint("byte_size >= 0", name="ck_documents_byte_size_nonnegative"),
        CheckConstraint(
            "status IN ('pending_upload', 'uploaded', 'queued', 'stored', 'failed', 'deleted')",
            name="ck_documents_status",
        ),
        CheckConstraint(
            "document_type IN ('invoice', 'purchase_order', 'goods_receipt')",
            name="ck_documents_type",
        ),
        UniqueConstraint("object_key", name="uq_documents_object_key"),
        Index("ix_documents_tenant_case", "tenant_id", "case_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_documents_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(30), nullable=False, server_default="invoice")
    media_type: Mapped[str | None] = mapped_column(String(255))
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    object_key: Mapped[str | None] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending_upload")
    failure_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
