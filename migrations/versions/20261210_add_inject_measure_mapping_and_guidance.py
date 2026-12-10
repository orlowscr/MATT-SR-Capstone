"""add inject measure mapping and node guidance

Revision ID: 20261210_add_inject_measure_mapping
Revises: 20261210_add_play_card_day
Create Date: 2026-12-10 00:10:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261210_add_inject_measure_mapping"
down_revision = "20261210_add_play_card_day"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("nodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("guidance", sa.Text(), nullable=True))

    op.create_table(
        "inject_measures",
        sa.Column("inject_id", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["inject_id"], ["injects.id"]),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"]),
        sa.PrimaryKeyConstraint("inject_id", "node_id"),
    )


def downgrade():
    op.drop_table("inject_measures")
    with op.batch_alter_table("nodes", schema=None) as batch_op:
        batch_op.drop_column("guidance")
