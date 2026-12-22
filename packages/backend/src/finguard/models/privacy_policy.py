from __future__ import annotations

from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class AnonymizedDocumentContent(Base):
    __tablename__ = "anonymized_document_content"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_anonymized_content_tenant_document",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_anonymized_content_tenant_extraction",
        ),
        UniqueConstraint("tenant_id", "extraction_run_id", name="uq_anonymized_content_extraction"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "tenants.id", name="fk_anonymized_content_tenant_id_tenants", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    extraction_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    anonymized_text: Mapped[str] = mapped_column(Text, nullable=False)
    entity_types: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PolicyDocument(Base):
    __tablename__ = "policy_documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_policy_documents_tenant_id"),
        UniqueConstraint(
            "tenant_id", "policy_key", "version", name="uq_policy_documents_tenant_key_version"
        ),
        CheckConstraint("version > 0", name="ck_policy_documents_version_positive"),
        CheckConstraint(
            "status IN ('draft', 'approved', 'retired')", name="ck_policy_documents_status"
        ),
        CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_policy_documents_effective_dates",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_policy_documents_tenant_creator",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_policy_documents_tenant_approver",
        ),
        Index(
            "ix_policy_documents_tenant_active",
            "tenant_id",
            "status",
            "effective_from",
            "effective_until",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_policy_documents_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_key: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date)
    source_reference: Mapped[str | None] = mapped_column(String(500))
    source_object_key: Mapped[str | None] = mapped_column(String(1024))
    source_filename: Mapped[str | None] = mapped_column(String(255))
    source_media_type: Mapped[str | None] = mapped_column(String(100))
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_provider: Mapped[str] = mapped_column(String(20), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_document_id"],
            ["policy_documents.tenant_id", "policy_documents.id"],
            name="fk_policy_chunks_tenant_document",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "policy_document_id", "chunk_index", name="uq_policy_chunks_document_index"
        ),
        Index("ix_policy_chunks_tenant_document", "tenant_id", "policy_document_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_policy_chunks_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(1536), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
