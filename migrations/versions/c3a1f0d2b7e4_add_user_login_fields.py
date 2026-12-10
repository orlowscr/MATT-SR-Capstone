"""add user login fields (password_hash, is_active)

Revision ID: c3a1f0d2b7e4
Revises: 20261210_add_inject_measure_mapping
Create Date: 2026-12-10

"""
from alembic import op
import sqlalchemy as sa


revision = 'c3a1f0d2b7e4'
down_revision = "20261210_add_inject_measure_mapping"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('password_hash', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('is_active', sa.Boolean(), nullable=False,
                                      server_default=sa.true()))


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('is_active')
        batch_op.drop_column('password_hash')
