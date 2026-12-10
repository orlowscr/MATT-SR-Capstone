"""add play card and day to evaluations

Revision ID: 20261210_add_play_card_day
Revises: 
Create Date: 2026-12-10 00:00:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261210_add_play_card_day"
down_revision = "9b39b6b2c50f"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("play_card", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("day", sa.Integer(), nullable=True))

    op.execute("UPDATE evaluations SET play_card = 'general' WHERE play_card IS NULL")
    op.execute("UPDATE evaluations SET day = 1 WHERE day IS NULL")

    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.alter_column("play_card", existing_type=sa.String(length=120), nullable=False)
        batch_op.alter_column("day", existing_type=sa.Integer(), nullable=False)
        batch_op.create_index(batch_op.f("ix_evaluations_play_card"), ["play_card"], unique=False)
        batch_op.create_index(batch_op.f("ix_evaluations_day"), ["day"], unique=False)
        batch_op.drop_constraint("uq_eval_node_team", type_="unique")
        batch_op.create_unique_constraint(
            "uq_eval_node_team_card_day",
            ["node_id", "team_id", "play_card", "day"],
        )


def downgrade():
    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.drop_constraint("uq_eval_node_team_card_day", type_="unique")
        batch_op.create_unique_constraint("uq_eval_node_team", ["node_id", "team_id"])
        batch_op.drop_index(batch_op.f("ix_evaluations_day"))
        batch_op.drop_index(batch_op.f("ix_evaluations_play_card"))
        batch_op.drop_column("day")
        batch_op.drop_column("play_card")
