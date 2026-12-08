"""Persist administrator review of a proposed document replacement.

Revision ID: 20261202_change_review
Revises: 20261128_content_review
"""

import sqlalchemy as sa
from alembic import op

revision = "20261202_change_review"
down_revision = "20261128_content_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_change_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("request_version", sa.Integer(), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("analyzed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_document_change_reviews_request_id", "document_change_reviews", ["request_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_document_change_reviews_request_id", table_name="document_change_reviews")
    op.drop_table("document_change_reviews")
