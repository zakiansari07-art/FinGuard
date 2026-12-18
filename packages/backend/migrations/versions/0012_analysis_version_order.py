"""Give analysis versions a deterministic per-database insertion order."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_analysis_version_order"
down_revision: str | None = "0011_audit_event_order"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "analysis_runs",
        sa.Column("analysis_order", sa.BigInteger(), sa.Identity(), nullable=False),
    )
    op.create_unique_constraint("uq_analysis_runs_order", "analysis_runs", ["analysis_order"])


def downgrade() -> None:
    op.drop_constraint("uq_analysis_runs_order", "analysis_runs", type_="unique")
    op.drop_column("analysis_runs", "analysis_order")
