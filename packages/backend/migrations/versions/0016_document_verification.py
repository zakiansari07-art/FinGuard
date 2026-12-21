"""Track procurement document verification."""

import sqlalchemy as sa
from alembic import op

revision = "0016_document_verification"
down_revision = "0015_procurement_document_type"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("verified_at", sa.DateTime(timezone=True)))
    op.add_column("documents", sa.Column("verified_by_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_documents_tenant_verifier",
        "documents",
        "memberships",
        ["tenant_id", "verified_by_id"],
        ["tenant_id", "user_id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_documents_tenant_verifier", "documents", type_="foreignkey")
    op.drop_column("documents", "verified_by_id")
    op.drop_column("documents", "verified_at")
