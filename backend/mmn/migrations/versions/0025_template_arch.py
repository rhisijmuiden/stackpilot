"""Container templates: CPU architecture per official template, amd64 by default (v0.29.1)

Following the newest version of an official template took the last line of the Proxmox VE index
for the family, which since the index lists arm64 builds too could be an arm64 file on amd64 nodes.
Official templates get an ``arch`` column; existing ones are set to amd64 so the next index refresh
(nightly template sync, or "Refresh" in the catalog) moves them back to the amd64 file.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from alembic import op

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('ct_templates', sa.Column('arch', sa.String(16), nullable=True))
    op.execute("UPDATE ct_templates SET arch = 'amd64' WHERE kind = 'official'")


def downgrade() -> None:
    op.drop_column('ct_templates', 'arch')
