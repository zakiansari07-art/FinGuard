"""Add human decisions and append-only audit events."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_human_approval_audit"
down_revision: str | None = "0009_langgraph_reporting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("analysis_runs", sa.Column("requested_by_id", sa.Uuid(), nullable=True))
    op.add_column(
        "analysis_runs", sa.Column("extraction_correction_order", sa.BigInteger(), nullable=True)
    )
    op.create_foreign_key(
        "fk_analysis_runs_tenant_requester",
        "analysis_runs",
        "memberships",
        ["tenant_id", "requested_by_id"],
        ["tenant_id", "user_id"],
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_run_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "event_type IN ('analysis_generated', 'extraction_corrected', 'invoice_decision')",
            name="ck_audit_events_event_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_audit_events_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_audit_events_tenant_document",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "analysis_run_id"],
            ["analysis_runs.tenant_id", "analysis_runs.id"],
            name="fk_audit_events_tenant_analysis",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_audit_events_tenant_actor",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_events_tenant_document_created",
        "audit_events",
        ["tenant_id", "document_id", "created_at"],
    )
    op.create_index(
        "uq_audit_events_analysis_decision",
        "audit_events",
        ["tenant_id", "analysis_run_id"],
        unique=True,
        postgresql_where=sa.text("event_type = 'invoice_decision'"),
    )
    op.execute(
        """
        CREATE FUNCTION reject_audit_event_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events are append-only';
        END;
        $$;
        CREATE TRIGGER audit_events_append_only
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION reject_audit_event_mutation();
        CREATE TRIGGER audit_events_append_only_no_truncate
        BEFORE TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_event_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_events_append_only_no_truncate ON audit_events")
    op.execute("DROP TRIGGER audit_events_append_only ON audit_events")
    op.execute("DROP FUNCTION reject_audit_event_mutation()")
    op.drop_index("uq_audit_events_analysis_decision", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_document_created", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_constraint("fk_analysis_runs_tenant_requester", "analysis_runs", type_="foreignkey")
    op.drop_column("analysis_runs", "extraction_correction_order")
    op.drop_column("analysis_runs", "requested_by_id")
