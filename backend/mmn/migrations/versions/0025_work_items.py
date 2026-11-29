"""Active work: work items next to the jobs Stackpilot tracks itself (v0.30.0)

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade() -> None:
    json = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')
    op.create_table(
        'work_items',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('customer_id', sa.String(32), sa.ForeignKey('environments.id', ondelete='CASCADE'), nullable=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False, server_default='project'),
        sa.Column('status', sa.String(16), nullable=False, server_default='in_progress'),
        sa.Column('progress', sa.Integer(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('next_step', sa.String(500), nullable=True),
        sa.Column('waiting_on', sa.String(300), nullable=True),
        sa.Column('steps', json, nullable=False, server_default='[]'),
        sa.Column('links', json, nullable=False, server_default='[]'),
        sa.Column('log', json, nullable=False, server_default='[]'),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(100), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_by', sa.String(100), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_work_items_customer_id', 'work_items', ['customer_id'])
    op.create_index('ix_work_items_status', 'work_items', ['status'])


def downgrade() -> None:
    op.drop_table('work_items')
