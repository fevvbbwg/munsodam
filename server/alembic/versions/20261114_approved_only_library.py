"""Quarantine documents without an approval record.

Revision ID: 20261114_approved_only_library
Revises: 20261113_document_requests
"""

import sqlalchemy as sa
from alembic import op


revision = "20261114_approved_only_library"
down_revision = "20261113_document_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "documents", "publication_status",
        existing_type=sa.String(length=20), existing_nullable=False,
        server_default="legacy_review",
    )
    op.execute(
        "UPDATE documents SET publication_status = 'legacy_review' "
        "WHERE publication_status = 'published' AND source_request_id IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM audit_events "
        "WHERE audit_events.document_id = documents.id "
        "AND audit_events.action = 'documents.publish_legacy')"
    )


def downgrade() -> None:
    op.alter_column(
        "documents", "publication_status",
        existing_type=sa.String(length=20), existing_nullable=False,
        server_default="published",
    )
