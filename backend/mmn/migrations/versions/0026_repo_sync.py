"""Software library: every repository of the connected GitHub accounts, synced automatically (v0.31.0)

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('repos', sa.Column('source', sa.String(16), nullable=False, server_default='manual'))
    op.add_column('repos', sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('repos', sa.Column('missing', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('repos', sa.Column('pushed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('repos', sa.Column('seen_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('github_accounts', sa.Column('auto_sync', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('github_accounts', sa.Column('synced_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('github_accounts', sa.Column('sync_error', sa.Text(), nullable=True))
    op.add_column('github_accounts', sa.Column('repo_count', sa.Integer(), nullable=True))


def downgrade() -> None:
    for c in ('repo_count', 'sync_error', 'synced_at', 'auto_sync'):
        op.drop_column('github_accounts', c)
    for c in ('seen_at', 'pushed_at', 'missing', 'archived', 'source'):
        op.drop_column('repos', c)
