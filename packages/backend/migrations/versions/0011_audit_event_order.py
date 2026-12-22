"""Order audit events by an immutable database sequence."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_audit_event_order"
down_revision: str | None = "0010_human_approval_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "audit_events",
        sa.Column("event_order", sa.BigInteger(), sa.Identity(), nullable=False),
    )
    op.create_unique_constraint("uq_audit_events_order", "audit_events", ["event_order"])


def downgrade() -> None:
    op.drop_constraint("uq_audit_events_order", "audit_events", type_="unique")
    op.drop_column("audit_events", "event_order")
