"""Commands window of an AI connection's unlock (v0.34.1)

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0030'
down_revision = '0029'
branch_labels = None
depends_on = None

json = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade() -> None:
    op.add_column('api_tokens', sa.Column('commands_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('api_tokens', sa.Column('commands_customers', json, nullable=True))


def downgrade() -> None:
    op.drop_column('api_tokens', 'commands_customers')
    op.drop_column('api_tokens', 'commands_until')
