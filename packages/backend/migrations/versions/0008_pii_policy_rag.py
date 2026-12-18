"""Persist anonymized extraction text and tenant-scoped policy vectors."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0008_pii_policy_rag"
down_revision: str | None = "0007_po_grn_reconciliation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "anonymized_document_content",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("anonymized_text", sa.Text(), nullable=False),
        sa.Column("entity_types", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_anonymized_content_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_anonymized_content_tenant_document",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_anonymized_content_tenant_extraction",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "extraction_run_id", name="uq_anonymized_content_extraction"
        ),
    )
    op.create_table(
        "policy_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("policy_key", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("source_reference", sa.String(500), nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("embedding_provider", sa.String(20), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("version > 0", name="ck_policy_documents_version_positive"),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'retired')", name="ck_policy_documents_status"
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_policy_documents_effective_dates",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_policy_documents_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_policy_documents_tenant_creator",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_policy_documents_tenant_approver",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_policy_documents_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "policy_key", "version", name="uq_policy_documents_tenant_key_version"
        ),
    )
    op.create_index(
        "ix_policy_documents_tenant_active",
        "policy_documents",
        ["tenant_id", "status", "effective_from", "effective_until"],
    )
    op.create_table(
        "policy_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("policy_document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_policy_chunks_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_document_id"],
            ["policy_documents.tenant_id", "policy_documents.id"],
            name="fk_policy_chunks_tenant_document",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "policy_document_id", "chunk_index", name="uq_policy_chunks_document_index"
        ),
    )
    op.create_index(
        "ix_policy_chunks_tenant_document", "policy_chunks", ["tenant_id", "policy_document_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_policy_chunks_tenant_document", table_name="policy_chunks")
    op.drop_table("policy_chunks")
    op.drop_index("ix_policy_documents_tenant_active", table_name="policy_documents")
    op.drop_table("policy_documents")
    op.drop_table("anonymized_document_content")
