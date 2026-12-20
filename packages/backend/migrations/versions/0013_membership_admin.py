"""Tenant workspace onboarding and membership audit events."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013_membership_admin"
down_revision = "0012_analysis_version_order"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "membership_audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("""
        CREATE FUNCTION reject_membership_audit_mutation() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'membership audit events are append-only'; END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER membership_audit_events_immutable
        BEFORE UPDATE OR DELETE OR TRUNCATE ON membership_audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION reject_membership_audit_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER membership_audit_events_immutable ON membership_audit_events")
    op.drop_table("membership_audit_events")
    op.execute("DROP FUNCTION reject_membership_audit_mutation()")
