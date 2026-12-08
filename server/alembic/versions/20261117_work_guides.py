"""Add approved work guide templates and private employee plans."""

import sqlalchemy as sa
from alembic import op

revision = "20261117_work_guides"
down_revision = "20261115_document_categories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_guide_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("input_schema", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_work_guide_templates_status", "work_guide_templates", ["status"])
    op.create_table(
        "work_guide_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("template_revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["template_id"], ["work_guide_templates.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "idempotency_key", name="uq_work_guide_plan_owner_idempotency"),
    )
    op.create_index("ix_work_guide_plans_owner_id", "work_guide_plans", ["owner_id"])
    op.create_index("ix_work_guide_plans_template_id", "work_guide_plans", ["template_id"])
    op.create_index("ix_work_guide_plans_status", "work_guide_plans", ["status"])


def downgrade() -> None:
    op.drop_index("ix_work_guide_plans_status", table_name="work_guide_plans")
    op.drop_index("ix_work_guide_plans_template_id", table_name="work_guide_plans")
    op.drop_index("ix_work_guide_plans_owner_id", table_name="work_guide_plans")
    op.drop_table("work_guide_plans")
    op.drop_index("ix_work_guide_templates_status", table_name="work_guide_templates")
    op.drop_table("work_guide_templates")
