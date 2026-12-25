"""One passkey covers 24 hours (v0.34.2)

Work session of an unlock lasts as long as the unlock, unlocks and admin sessions go up to 24 hours, and an
approver passkey covers the next step-ups of its browser session (user_sessions.stepup_grace_until). Settings
that still hold the old defaults move to the new ones; a value the admin chose on purpose is kept.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-25
"""
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0031'
down_revision = '0030'
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')
# setting: (old default, new default)
CHANGES = {
    "unlock_default_hours": (4, 24),
    "unlock_max_hours": (12, 24),
    "commands_max_minutes": (120, 1440),
    "admin_session_hours": (12, 24),
}


def _move(direction: int) -> None:
    conn = op.get_bind()
    row = conn.execute(sa.text("SELECT value FROM settings WHERE key = 'security'")).first()
    if row is None:
        return
    value = row[0] if isinstance(row[0], dict) else json.loads(row[0] or "{}")
    changed = False
    for key, (old, new) in CHANGES.items():
        frm, to = (old, new) if direction > 0 else (new, old)
        if value.get(key) == frm:
            value[key] = to
            changed = True
    if changed:
        conn.execute(sa.text("UPDATE settings SET value = :v WHERE key = 'security'").bindparams(
            sa.bindparam("v", value, type_=JSON)))


def upgrade() -> None:
    op.add_column('user_sessions', sa.Column('stepup_grace_until', sa.DateTime(timezone=True), nullable=True))
    _move(1)


def downgrade() -> None:
    _move(-1)
    op.drop_column('user_sessions', 'stepup_grace_until')
