"""Add tenant-scoped purchase orders, receipts, and reconciliation runs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_po_grn_reconciliation"
down_revision: str | None = "0006_deterministic_validation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("vendor_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(100), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_purchase_orders_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vendor_id"],
            ["vendors.tenant_id", "vendors.id"],
            name="fk_purchase_orders_tenant_vendor",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_orders_tenant_id"),
        sa.UniqueConstraint("tenant_id", "number", name="uq_purchase_orders_tenant_number"),
    )
    op.create_index(
        "ix_purchase_orders_tenant_vendor", "purchase_orders", ["tenant_id", "vendor_id"]
    )
    op.create_index(
        "uq_purchase_orders_tenant_number_lower",
        "purchase_orders",
        ["tenant_id", sa.text("lower(number)")],
        unique=True,
    )
    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("item_code", sa.String(100), nullable=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("amount", sa.Numeric(16, 2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_po_lines_number_positive"),
        sa.CheckConstraint("ordered_quantity > 0", name="ck_po_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_po_lines_price_nonnegative"),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_po_lines_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_po_lines_tenant_order",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_purchase_order_lines_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "purchase_order_id", "line_number", name="uq_po_lines_number"
        ),
    )
    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(100), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_grns_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_grns_tenant_order",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_goods_receipts_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "purchase_order_id", "number", name="uq_grns_tenant_po_number"
        ),
    )
    op.create_index("ix_grns_tenant_order", "goods_receipts", ["tenant_id", "purchase_order_id"])
    op.create_table(
        "goods_receipt_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("goods_receipt_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_line_id", sa.Uuid(), nullable=False),
        sa.Column("received_quantity", sa.Numeric(14, 3), nullable=False),
        sa.CheckConstraint("received_quantity > 0", name="ck_grn_lines_quantity_positive"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_grn_lines_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "goods_receipt_id"],
            ["goods_receipts.tenant_id", "goods_receipts.id"],
            name="fk_grn_lines_tenant_grn",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_lines.tenant_id", "purchase_order_lines.id"],
            name="fk_grn_lines_tenant_po_line",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_grn_lines_tenant_po_line",
        "goods_receipt_lines",
        ["tenant_id", "purchase_order_line_id"],
    )
    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=True),
        sa.Column("invoice_lines", sa.JSON(), nullable=False),
        sa.Column("evidence_snapshot", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('matched', 'review', 'discrepancy', 'incomplete')",
            name="ck_reconciliation_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_reconciliation_runs_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_reconciliation_runs_tenant_document",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_reconciliation_runs_tenant_extraction",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_reconciliation_runs_tenant_order",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_reconciliation_runs_tenant_document_created",
        "reconciliation_runs",
        ["tenant_id", "document_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reconciliation_runs_tenant_document_created", table_name="reconciliation_runs"
    )
    op.drop_table("reconciliation_runs")
    op.drop_index("ix_grn_lines_tenant_po_line", table_name="goods_receipt_lines")
    op.drop_table("goods_receipt_lines")
    op.drop_index("ix_grns_tenant_order", table_name="goods_receipts")
    op.drop_table("goods_receipts")
    op.drop_table("purchase_order_lines")
    op.drop_index("ix_purchase_orders_tenant_vendor", table_name="purchase_orders")
    op.drop_index("uq_purchase_orders_tenant_number_lower", table_name="purchase_orders")
    op.drop_table("purchase_orders")
