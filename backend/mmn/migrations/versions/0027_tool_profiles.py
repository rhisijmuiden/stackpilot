"""MCP 2.0: tool profiles per AI connection, and OAuth clients identified by a metadata document URL
(Client ID Metadata Documents) (v0.33.0)

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None

json = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade() -> None:
    op.add_column('api_tokens', sa.Column('tool_profile', json, nullable=True))
    # A CIMD client id is an https URL, longer than the generated ids.
    op.alter_column('oauth_clients', 'client_id', type_=sa.String(512), existing_type=sa.String(64))
    op.alter_column('oauth_codes', 'client_id', type_=sa.String(512), existing_type=sa.String(64))
    op.alter_column('api_tokens', 'oauth_client_id', type_=sa.String(512), existing_type=sa.String(64),
                    existing_nullable=True)
    op.add_column('oauth_clients', sa.Column('source', sa.String(16), nullable=False, server_default='dcr'))
    op.add_column('oauth_clients', sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('oauth_clients', 'fetched_at')
    op.drop_column('oauth_clients', 'source')
    op.drop_column('api_tokens', 'tool_profile')
