"""Add immutable guide revision lineage."""

import sqlalchemy as sa
from alembic import op

revision = "20261117_guide_revisions"
down_revision = "20261117_work_guides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work_guide_templates", sa.Column("family_id", sa.Uuid(), nullable=True))
    op.add_column("work_guide_templates", sa.Column("parent_template_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE work_guide_templates SET family_id=id")
    op.create_index("ix_work_guide_templates_family_id", "work_guide_templates", ["family_id"])
    op.create_unique_constraint("uq_work_guide_template_family_revision", "work_guide_templates", ["family_id", "revision"])
    op.create_foreign_key("fk_work_guide_template_parent", "work_guide_templates", "work_guide_templates", ["parent_template_id"], ["id"], ondelete="RESTRICT")


def downgrade() -> None:
    op.drop_constraint("uq_work_guide_template_family_revision", "work_guide_templates", type_="unique")
    op.drop_constraint("fk_work_guide_template_parent", "work_guide_templates", type_="foreignkey")
    op.drop_index("ix_work_guide_templates_family_id", table_name="work_guide_templates")
    op.drop_column("work_guide_templates", "parent_template_id")
    op.drop_column("work_guide_templates", "family_id")
