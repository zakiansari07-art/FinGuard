"""Add external identity mapping and tenant membership roles."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_authentication"
down_revision: str | None = "0002_case_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("identity_subject", sa.String(length=255), nullable=True))
    op.create_unique_constraint("uq_users_identity_subject", "users", ["identity_subject"])
    op.add_column(
        "memberships",
        sa.Column("role", sa.String(length=20), server_default="member", nullable=False),
    )
    op.create_check_constraint(
        "ck_memberships_role", "memberships", "role IN ('admin', 'member', 'approver')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_memberships_role", "memberships", type_="check")
    op.drop_column("memberships", "role")
    op.drop_constraint("uq_users_identity_subject", "users", type_="unique")
    op.drop_column("users", "identity_subject")
