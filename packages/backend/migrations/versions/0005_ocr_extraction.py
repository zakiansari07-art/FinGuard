"""Persist OCR and structured extraction runs and analyst corrections."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_ocr_extraction"
down_revision: str | None = "0004_document_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_documents_tenant_id", "documents", ["tenant_id", "id"])
    op.create_table(
        "extraction_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("raw_ocr", sa.JSON(), nullable=True),
        sa.Column("normalized_data", sa.JSON(), nullable=True),
        sa.Column("field_confidence", sa.JSON(), nullable=True),
        sa.Column("failure_code", sa.String(length=50), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("run_number > 0", name="ck_extraction_runs_run_number_positive"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'succeeded', 'failed')",
            name="ck_extraction_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_extraction_runs_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_extraction_runs_tenant_document",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "run_number", name="uq_extraction_runs_document_run"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_extraction_runs_tenant_id"),
    )
    op.create_index(
        "ix_extraction_runs_tenant_document_created",
        "extraction_runs",
        ["tenant_id", "document_id", "created_at"],
    )
    op.create_table(
        "extraction_corrections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("correction_order", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(length=50), nullable=False),
        sa.Column("corrected_value", sa.JSON(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_extraction_corrections_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_extraction_corrections_tenant_run",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_extraction_corrections_tenant_creator",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("correction_order", name="uq_extraction_corrections_order"),
    )
    op.create_index(
        "ix_extraction_corrections_run_field_created",
        "extraction_corrections",
        ["tenant_id", "extraction_run_id", "field_name", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_extraction_corrections_run_field_created", table_name="extraction_corrections"
    )
    op.drop_table("extraction_corrections")
    op.drop_index("ix_extraction_runs_tenant_document_created", table_name="extraction_runs")
    op.drop_table("extraction_runs")
    op.drop_constraint("uq_documents_tenant_id", "documents", type_="unique")
