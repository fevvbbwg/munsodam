"""Separate employee submission requests from published documents.

Revision ID: 20261113_document_requests
Revises: 20261111_accounts
"""

import sqlalchemy as sa
from alembic import op

revision = "20261113_document_requests"
down_revision = "20261111_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("publication_status", sa.String(20), nullable=False, server_default="legacy_review"))
    op.add_column("documents", sa.Column("title", sa.String(255)))
    op.add_column("documents", sa.Column("department", sa.String(100)))
    op.add_column("documents", sa.Column("effective_date", sa.String(10)))
    op.add_column("documents", sa.Column("supersedes_document_id", sa.Uuid()))
    op.add_column("documents", sa.Column("source_request_id", sa.Uuid()))
    op.create_index("ix_documents_publication_status", "documents", ["publication_status"])
    op.create_unique_constraint("uq_documents_source_request_id", "documents", ["source_request_id"])
    # Existing release documents were never reviewed through this workflow.
    op.execute("UPDATE documents SET publication_status = 'legacy_review'")

    op.create_table(
        "document_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("requester_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("suggested_source", sa.String(255)),
        sa.Column("suggested_department", sa.String(100)),
        sa.Column("suggested_effective_date", sa.String(10)),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("preview", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reviewer_id", sa.Uuid()),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("published_document_id", sa.Uuid()),
        sa.Column("confirmed_department", sa.String(100)),
        sa.Column("confirmed_effective_date", sa.String(10)),
        sa.Column("supersedes_document_id", sa.Uuid()),
        sa.Column("ai_review", sa.JSON()),
        sa.Column("ai_review_version", sa.Integer()),
        sa.Column("publication_worker_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_document_requests_requester_id", "document_requests", ["requester_id"])
    op.create_index("ix_document_requests_status", "document_requests", ["status"])
    op.create_table(
        "document_request_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", sa.String(24)),
        sa.Column("next_status", sa.String(24), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_document_request_events_request_id", "document_request_events", ["request_id"])


def downgrade() -> None:
    op.drop_table("document_request_events")
    op.drop_table("document_requests")
    op.drop_constraint("uq_documents_source_request_id", "documents", type_="unique")
    op.drop_index("ix_documents_publication_status", table_name="documents")
    for name in ("source_request_id", "supersedes_document_id", "effective_date", "department", "title", "publication_status"):
        op.drop_column("documents", name)
