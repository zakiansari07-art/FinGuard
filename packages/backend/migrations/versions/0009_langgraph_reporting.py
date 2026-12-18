"""Persist evidence-linked analysis workflow runs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_langgraph_reporting"
down_revision: str | None = "0008_pii_policy_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_validation_runs_tenant_id", "validation_runs", ["tenant_id", "id"]
    )
    op.create_unique_constraint(
        "uq_reconciliation_runs_tenant_id", "reconciliation_runs", ["tenant_id", "id"]
    )
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("validation_run_id", sa.Uuid(), nullable=False),
        sa.Column("reconciliation_run_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), server_default="processing", nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(30), nullable=False),
        sa.Column("policy_references", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.Column("failure_code", sa.String(50), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('processing', 'completed', 'failed')", name="ck_analysis_runs_status"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_analysis_runs_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_analysis_runs_tenant_document",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_analysis_runs_tenant_extraction",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "validation_run_id"],
            ["validation_runs.tenant_id", "validation_runs.id"],
            name="fk_analysis_runs_tenant_validation",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reconciliation_run_id"],
            ["reconciliation_runs.tenant_id", "reconciliation_runs.id"],
            name="fk_analysis_runs_tenant_reconciliation",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_analysis_runs_tenant_id"),
    )
    op.create_index(
        "ix_analysis_runs_tenant_document_created",
        "analysis_runs",
        ["tenant_id", "document_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_runs_tenant_document_created", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_constraint("uq_reconciliation_runs_tenant_id", "reconciliation_runs", type_="unique")
    op.drop_constraint("uq_validation_runs_tenant_id", "validation_runs", type_="unique")
