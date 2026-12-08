"""Add invite-bound administrator and member roles.

Revision ID: 20261111_roles
Revises: 20261111_initial
"""

import sqlalchemy as sa
from alembic import op

revision = "20261111_roles"
down_revision = "20261111_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("role", sa.String(12), nullable=False, server_default="admin"))
    op.add_column("registration_invites", sa.Column("role", sa.String(12), nullable=False, server_default="member"))


def downgrade() -> None:
    op.drop_column("registration_invites", "role")
    op.drop_column("users", "role")
