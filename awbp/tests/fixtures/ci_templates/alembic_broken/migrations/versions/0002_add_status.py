"""add status and remove the legacy flag (BROKEN version, planted fault marked PLANTED)

Revision ID: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("notes", sa.Column("status", sa.String(32), nullable=False, server_default="open"))
    op.alter_column("notes", "title", existing_type=sa.String(200), type_=sa.String(500))
    op.create_index("ix_notes_org", "notes", ["org"], postgresql_concurrently=True)
    op.drop_column("notes", "legacy_flag")  # PLANTED: destroys data in the same release that stops writing it


def downgrade():
    op.drop_index("ix_notes_org", table_name="notes")
    op.alter_column("notes", "title", existing_type=sa.String(500), type_=sa.String(200))
    op.drop_column("notes", "status")
