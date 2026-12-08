"""Add explicit document audience and user department."""

import sqlalchemy as sa
from alembic import op

revision = "20261118_document_visibility"
down_revision = "20261117_guide_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("department", sa.String(100), nullable=True))
    op.create_index("ix_users_department", "users", ["department"])
    op.add_column("documents", sa.Column("access_scope", sa.String(20), nullable=False, server_default="company"))
    op.add_column("documents", sa.Column("access_department", sa.String(100), nullable=True))
    op.create_index("ix_documents_access_department", "documents", ["access_department"])
    op.add_column("document_requests", sa.Column("confirmed_access_scope", sa.String(20), nullable=False, server_default="company"))
    op.add_column("document_requests", sa.Column("confirmed_access_department", sa.String(100), nullable=True))
    op.create_table(
        "user_department_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("previous_department", sa.String(100)),
        sa.Column("next_department", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_department_events_target_id", "user_department_events", ["target_id"])


def downgrade() -> None:
    op.drop_index("ix_user_department_events_target_id", table_name="user_department_events")
    op.drop_table("user_department_events")
    op.drop_column("document_requests", "confirmed_access_department")
    op.drop_column("document_requests", "confirmed_access_scope")
    op.drop_index("ix_documents_access_department", table_name="documents")
    op.drop_column("documents", "access_department")
    op.drop_column("documents", "access_scope")
    op.drop_index("ix_users_department", table_name="users")
    op.drop_column("users", "department")
