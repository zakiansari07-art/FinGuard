"""Track private source files for policy documents."""

import sqlalchemy as sa
from alembic import op

revision = "0014_policy_source_files"
down_revision = "0013_membership_admin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("policy_documents", sa.Column("source_object_key", sa.String(length=1024)))
    op.add_column("policy_documents", sa.Column("source_filename", sa.String(length=255)))
    op.add_column("policy_documents", sa.Column("source_media_type", sa.String(length=100)))


def downgrade() -> None:
    op.drop_column("policy_documents", "source_media_type")
    op.drop_column("policy_documents", "source_filename")
    op.drop_column("policy_documents", "source_object_key")
