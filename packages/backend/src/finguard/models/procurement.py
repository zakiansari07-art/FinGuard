from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from finguard.models.base import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_purchase_orders_tenant_id"),
        UniqueConstraint("tenant_id", "number", name="uq_purchase_orders_tenant_number"),
        Index(
            "uq_purchase_orders_tenant_number_lower",
            "tenant_id",
            text("lower(number)"),
            unique=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "vendor_id"],
            ["vendors.tenant_id", "vendors.id"],
            name="fk_purchase_orders_tenant_vendor",
        ),
        Index("ix_purchase_orders_tenant_vendor", "tenant_id", "vendor_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_purchase_orders_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    vendor_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    number: Mapped[str] = mapped_column(String(100), nullable=False)
    order_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_purchase_order_lines_tenant_id"),
        UniqueConstraint(
            "tenant_id", "purchase_order_id", "line_number", name="uq_po_lines_number"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_po_lines_tenant_order",
            ondelete="CASCADE",
        ),
        CheckConstraint("line_number > 0", name="ck_po_lines_number_positive"),
        CheckConstraint("ordered_quantity > 0", name="ck_po_lines_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_po_lines_price_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_po_lines_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    item_code: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_goods_receipts_tenant_id"),
        UniqueConstraint(
            "tenant_id", "purchase_order_id", "number", name="uq_grns_tenant_po_number"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_grns_tenant_order",
        ),
        Index("ix_grns_tenant_order", "tenant_id", "purchase_order_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_grns_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    number: Mapped[str] = mapped_column(String(100), nullable=False)
    receipt_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GoodsReceiptLine(Base):
    __tablename__ = "goods_receipt_lines"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "goods_receipt_id"],
            ["goods_receipts.tenant_id", "goods_receipts.id"],
            name="fk_grn_lines_tenant_grn",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_lines.tenant_id", "purchase_order_lines.id"],
            name="fk_grn_lines_tenant_po_line",
        ),
        CheckConstraint("received_quantity > 0", name="ck_grn_lines_quantity_positive"),
        Index("ix_grn_lines_tenant_po_line", "tenant_id", "purchase_order_line_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", name="fk_grn_lines_tenant_id_tenants", ondelete="RESTRICT"),
        nullable=False,
    )
    goods_receipt_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_line_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_reconciliation_runs_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_reconciliation_runs_tenant_document",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "extraction_run_id"],
            ["extraction_runs.tenant_id", "extraction_runs.id"],
            name="fk_reconciliation_runs_tenant_extraction",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_orders.tenant_id", "purchase_orders.id"],
            name="fk_reconciliation_runs_tenant_order",
        ),
        CheckConstraint(
            "status IN ('matched', 'review', 'discrepancy', 'incomplete')",
            name="ck_reconciliation_runs_status",
        ),
        Index(
            "ix_reconciliation_runs_tenant_document_created",
            "tenant_id",
            "document_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "tenants.id", name="fk_reconciliation_runs_tenant_id_tenants", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    extraction_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    invoice_lines: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    evidence_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    findings: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
