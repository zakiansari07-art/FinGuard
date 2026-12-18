"""Add immutable tolerance policies and saved deterministic validation runs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_deterministic_validation"
down_revision: str | None = "0005_ocr_extraction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "validation_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("absolute_tolerance", sa.Numeric(14, 2), nullable=False),
        sa.Column("percentage_tolerance", sa.Numeric(8, 6), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("version > 0", name="ck_validation_policies_version_positive"),
        sa.CheckConstraint(
            "absolute_tolerance >= 0", name="ck_validation_policies_absolute_nonnegative"
        ),
        sa.CheckConstraint(
            "percentage_tolerance >= 0 AND percentage_tolerance <= 1",
            name="ck_validation_policies_percentage_range",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_validation_policies_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_validation_policies_tenant_creator",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_validation_policies_tenant_id"),
        sa.UniqueConstraint("tenant_id", "version", name="uq_validation_policies_tenant_version"),
    )
    op.create_table(
        "validation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("policy_snapshot", sa.JSON(), nullable=False),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('passed', 'review', 'failed', 'not_applicable')",
            name="ck_validation_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_validation_runs_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_validation_runs_tenant_document",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_validation_runs_tenant_extraction",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_id"],
            ["validation_policies.tenant_id", "validation_policies.id"],
            name="fk_validation_runs_tenant_policy",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_validation_runs_tenant_document_created",
        "validation_runs",
        ["tenant_id", "document_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_validation_runs_tenant_document_created", table_name="validation_runs")
    op.drop_table("validation_runs")
    op.drop_table("validation_policies")
