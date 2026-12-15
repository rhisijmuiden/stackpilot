"""Security phase 0: refresh token families and reuse detection, AI connection locks, signed content of
automatic actions (grandfathered), honeytoken vault items (v0.34.0)

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-15
"""
import hashlib
import json
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from alembic import op

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None

SIGNED = ('scheduled_tasks', 'deployments', 'runbooks', 'remediation_rules')


# Copies of mmn.services.signing.content_hash and the content functions in mmn.services.floor (a migration must
# not depend on app code that changes later). Keep them in sync with floor.py.
def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def _content_hash(payload):
    return hashlib.sha256(b"stackpilot/content/v1\n" + _canonical(payload)).hexdigest()


def _task_content(t):
    opts = dict(t.options or {})
    if t.kind == "pve_maintenance":
        return {"kind": t.kind, "targets": t.targets or {}, "options": opts}
    return {"kind": t.kind, "targets": t.targets or {}, "command": opts.get("command"),
            "command_windows": opts.get("command_windows"), "run_on": opts.get("run_on", "ct")}


def _deployment_content(d):
    return {"repo": d.repo, "node_id": d.node_id, "vmid": d.vmid, "target": d.target, "path": d.path,
            "branch_prod": d.branch_prod, "branch_test": d.branch_test, "setup_cmd": d.setup_cmd or "",
            "deploy_cmd": d.deploy_cmd or "", "service": d.service, "auto_deploy": d.auto_deploy}


def _runbook_content(r):
    return {"steps": r.steps or []}


def _rule_content(r):
    return {"trigger": r.trigger, "match": r.match or {}, "runbook_id": r.runbook_id, "params": r.params or {},
            "customer_id": r.customer_id}


_CONTENT = {
    'scheduled_tasks': ("id, kind, targets, options", _task_content),
    'deployments': ("id, repo, node_id, vmid, target, path, branch_prod, branch_test, setup_cmd, deploy_cmd, service, "
                    "auto_deploy", _deployment_content),
    'runbooks': ("id, steps", _runbook_content),
    'remediation_rules': ("id, trigger, match, runbook_id, params, customer_id", _rule_content),
}


def _load(v):
    # JSON columns come back decoded from asyncpg/psycopg; be safe for text too.
    return json.loads(v) if isinstance(v, str) else v


class _Row:
    def __init__(self, mapping):
        for k, v in mapping.items():
            setattr(self, k, _load(v) if k in ("targets", "options", "steps", "match", "params") else v)


def clamp_personal_tokens(bind, now) -> None:
    """Personal tokens live at most 30 days from now on: existing ones without an expiry, or with a later one, get
    now + 30 days (security review). OAuth tokens already expire with their refresh family."""
    bind.execute(sa.text("UPDATE api_tokens SET expires_at = :cap WHERE kind = 'personal' "
                         "AND (expires_at IS NULL OR expires_at > :cap)"), {"cap": now + timedelta(days=30)})


def upgrade() -> None:
    op.add_column('api_tokens', sa.Column('refresh_family', sa.String(32), nullable=True))
    op.create_index('ix_api_tokens_refresh_family', 'api_tokens', ['refresh_family'])
    op.add_column('api_tokens', sa.Column('family_started_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('api_tokens', sa.Column('unlocked_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('api_tokens', sa.Column('read_while_locked', sa.Boolean(), nullable=False,
                                          server_default=sa.false()))
    op.add_column('api_tokens', sa.Column('locked_reason', sa.String(32), nullable=True))
    op.add_column('api_tokens', sa.Column('locked_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        'oauth_used_refresh',
        sa.Column('hash', sa.String(64), primary_key=True),
        sa.Column('family', sa.String(32), nullable=True),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('client_id', sa.String(512), nullable=True),
        sa.Column('ip', sa.String(64), nullable=True),
    )
    op.create_index('ix_oauth_used_refresh_family', 'oauth_used_refresh', ['family'])
    for table in SIGNED:
        op.add_column(table, sa.Column('signed_hash', sa.String(64), nullable=True))
        op.add_column(table, sa.Column('signed_by', sa.String(64), nullable=True))
        op.add_column(table, sa.Column('signed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('vault_items', sa.Column('honeytoken', sa.Boolean(), nullable=False, server_default=sa.false()))

    bind = op.get_bind()
    now = datetime.now(UTC)
    clamp_personal_tokens(bind, now)
    # Grandfather what exists: it was made by the admins before signatures existed.
    for table, (cols, fn) in _CONTENT.items():
        rows = bind.execute(sa.text(f"SELECT {cols} FROM {table}")).mappings().all()  # noqa: S608 - fixed names
        for m in rows:
            h = _content_hash(fn(_Row(m)))
            bind.execute(sa.text(f"UPDATE {table} SET signed_hash = :h, signed_by = 'migration', signed_at = :now "  # noqa: S608
                                 "WHERE id = :id"), {"h": h, "now": now, "id": m["id"]})


def downgrade() -> None:
    op.drop_column('vault_items', 'honeytoken')
    for table in SIGNED:
        op.drop_column(table, 'signed_at')
        op.drop_column(table, 'signed_by')
        op.drop_column(table, 'signed_hash')
    op.drop_index('ix_oauth_used_refresh_family', table_name='oauth_used_refresh')
    op.drop_table('oauth_used_refresh')
    for col in ('locked_at', 'locked_reason', 'read_while_locked', 'unlocked_until', 'family_started_at'):
        op.drop_column('api_tokens', col)
    op.drop_index('ix_api_tokens_refresh_family', table_name='api_tokens')
    op.drop_column('api_tokens', 'refresh_family')
