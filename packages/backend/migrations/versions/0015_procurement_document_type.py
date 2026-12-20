"""Classify uploaded invoice, purchase order, and goods receipt documents."""

import sqlalchemy as sa
from alembic import op

revision = "0015_procurement_document_type"
down_revision = "0014_policy_source_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("document_type", sa.String(length=30), server_default="invoice", nullable=False),
    )
    op.create_check_constraint(
        "ck_documents_type",
        "documents",
        "document_type IN ('invoice', 'purchase_order', 'goods_receipt')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_documents_type", "documents", type_="check")
    op.drop_column("documents", "document_type")
