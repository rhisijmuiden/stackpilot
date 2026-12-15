"""Security phase 1: passkeys (WebAuthn), recovery codes, step-up, signed approvals (v0.34.0)

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None

json = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade() -> None:
    op.create_table(
        'webauthn_credentials',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('user_id', sa.String(32), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('credential_id', sa.String(512), nullable=False, unique=True, index=True),
        sa.Column('public_key', sa.Text(), nullable=False),
        sa.Column('sign_count', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('transports', json, nullable=False, server_default='[]'),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('is_approver', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('backup_eligible', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('backed_up', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('aaguid', sa.String(64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        'recovery_codes',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('user_id', sa.String(32), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('code_hash', sa.String(255), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'webauthn_challenges',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.String(32), nullable=True, index=True),
        sa.Column('session_id', sa.String(64), nullable=True),
        sa.Column('purpose', sa.String(32), nullable=False),
        sa.Column('action_hash', sa.String(64), nullable=True),
        sa.Column('payload', json, nullable=False, server_default='{}'),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column('used', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column('user_sessions', sa.Column('passkey_verified', sa.Boolean(), nullable=False,
                                             server_default=sa.false()))
    op.add_column('user_sessions', sa.Column('enrollment_only', sa.Boolean(), nullable=False,
                                             server_default=sa.false()))
    op.add_column('user_sessions', sa.Column('absolute_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('ai_approvals', sa.Column('action_hash', sa.String(64), nullable=True))
    op.add_column('ai_approvals', sa.Column('signature', json, nullable=True))
    op.add_column('ai_approvals', sa.Column('signed_by_credential', sa.String(512), nullable=True))
    # Admin sessions now end after 12 hours and need a passkey: everyone signs in again once.
    op.execute("DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM users WHERE role = 'admin')")
    # "Pause all AI actions" became the kill switch: a pause that is on now carries over to security.kill_switch,
    # and the old keys leave ai_gateway (the app reports them from the kill switch).
    op.execute("""
        INSERT INTO settings (key, value, updated_at)
        SELECT 'security', jsonb_build_object('kill_switch', true, 'kill_switch_by', g.value->>'paused_by',
               'kill_switch_at', g.value->>'paused_at', 'kill_switch_note', coalesce(g.value->>'pause_note', '')), now()
        FROM settings g WHERE g.key = 'ai_gateway' AND (g.value->>'paused')::boolean IS TRUE
        ON CONFLICT (key) DO UPDATE SET value = settings.value::jsonb || EXCLUDED.value::jsonb, updated_at = now()
    """)
    op.execute("UPDATE settings SET value = value::jsonb - 'paused' - 'pause_reads' - 'pause_note' - 'paused_by' "
               "- 'paused_at' WHERE key = 'ai_gateway'")


def downgrade() -> None:
    for c in ('signed_by_credential', 'signature', 'action_hash'):
        op.drop_column('ai_approvals', c)
    for c in ('absolute_expires_at', 'enrollment_only', 'passkey_verified'):
        op.drop_column('user_sessions', c)
    op.drop_table('webauthn_challenges')
    op.drop_table('recovery_codes')
    op.drop_table('webauthn_credentials')
