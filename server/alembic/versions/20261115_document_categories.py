"""Add approved-library categories and request classifications.

Revision ID: 20261115_document_categories
Revises: 20261114_approved_only_library
"""

import sqlalchemy as sa
from alembic import op

revision = "20261115_document_categories"
down_revision = "20261114_approved_only_library"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("category", sa.String(length=40), nullable=True))
    op.add_column("documents", sa.Column("subcategory", sa.String(length=40), nullable=True))
    op.create_index("ix_documents_category", "documents", ["category"])
    op.create_index("ix_documents_subcategory", "documents", ["subcategory"])
    for name in ("suggested_category", "suggested_subcategory", "confirmed_category", "confirmed_subcategory"):
        op.add_column("document_requests", sa.Column(name, sa.String(length=40), nullable=True))
    op.execute("UPDATE documents SET category='출장·경비', subcategory='비용 정산' WHERE category IS NULL AND (filename LIKE '%출장비%' OR title LIKE '%출장비%' OR filename LIKE '%정산%' OR title LIKE '%정산%')")
    op.execute("UPDATE documents SET category='인사·근태', subcategory='휴가' WHERE category IS NULL AND (filename LIKE '%휴가%' OR title LIKE '%휴가%')")


def downgrade() -> None:
    for name in ("confirmed_subcategory", "confirmed_category", "suggested_subcategory", "suggested_category"):
        op.drop_column("document_requests", name)
    op.drop_index("ix_documents_subcategory", table_name="documents")
    op.drop_index("ix_documents_category", table_name="documents")
    op.drop_column("documents", "subcategory")
    op.drop_column("documents", "category")
