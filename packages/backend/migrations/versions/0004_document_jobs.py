"""Track document upload and processing state."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_document_jobs"
down_revision: str | None = "0003_authentication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("status", sa.String(length=20), server_default="pending_upload", nullable=False),
    )
    op.add_column("documents", sa.Column("failure_code", sa.String(length=50), nullable=True))
    op.create_check_constraint(
        "ck_documents_status",
        "documents",
        "status IN ('pending_upload', 'uploaded', 'queued', 'stored', 'failed', 'deleted')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_documents_status", "documents", type_="check")
    op.drop_column("documents", "failure_code")
    op.drop_column("documents", "status")
