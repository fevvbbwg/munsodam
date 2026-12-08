"""Record account-based document content review and feedback resolution."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_content_review"
down_revision = "20261118_document_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("document_requests", sa.Column("content_reviewer_id", sa.Uuid(), nullable=True))
    op.add_column("document_requests", sa.Column("content_review_sha256", sa.String(64), nullable=True))
    op.add_column("document_requests", sa.Column("content_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_request_content_reviewer", "document_requests", "users", ["content_reviewer_id"], ["id"], ondelete="SET NULL")
    op.add_column("answer_feedback", sa.Column("status", sa.String(20), nullable=False, server_default="open"))
    op.add_column("answer_feedback", sa.Column("resolution_note", sa.Text(), nullable=True))
    op.add_column("answer_feedback", sa.Column("resolved_by", sa.Uuid(), nullable=True))
    op.add_column("answer_feedback", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("answer_feedback", "resolved_at")
    op.drop_column("answer_feedback", "resolved_by")
    op.drop_column("answer_feedback", "resolution_note")
    op.drop_column("answer_feedback", "status")
    op.drop_constraint("fk_request_content_reviewer", "document_requests", type_="foreignkey")
    op.drop_column("document_requests", "content_reviewed_at")
    op.drop_column("document_requests", "content_review_sha256")
    op.drop_column("document_requests", "content_reviewer_id")
