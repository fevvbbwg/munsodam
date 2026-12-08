"""Support immediate account deactivation.

Revision ID: 20261111_accounts
Revises: 20261111_roles
"""

import sqlalchemy as sa
from alembic import op

revision = "20261111_accounts"
down_revision = "20261111_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("users", "is_active")
