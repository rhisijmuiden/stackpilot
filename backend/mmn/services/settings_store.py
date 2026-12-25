"""Key/value application settings stored in the database."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from mmn.models import Setting
from mmn.version import get_build_info

DEFAULTS: dict[str, dict[str, Any]] = {
    "general": {
        "app_name": "Stackpilot",
        "base_url": "",
        "default_language": "en",
    },
    "mail": {
        "enabled": False,
        "host": "",
        "port": 587,
        "security": "starttls",  # none | starttls | tls
        "username": "",
        "password_enc": None,
        "from_name": "Stackpilot",
        "from_address": "",
        "reply_to": "",
        "verify_tls": True,
        "min_tls": "1.2",
        "timeout": 20,
        "dkim_enabled": False,
        "dkim_domain": "",
        "dkim_selector": "",
        "dkim_key_enc": None,
    },
    "notifications": {
        "backup_failure_to": "",
        "backup_success_to": "",
        "update_to": "",
        "node_update_to": "",
    },
    "updates": {
        "channel": "production",  # production | test
        "auto_check": True,
        "last_check": None,
        "latest": None,
    },
    "agents": {
        # Address agents connect to (host or host:port), e.g. mmn.example.nl:8443. Empty: derived
        # from the public address in General settings.
        "address": "",
        "port": 8443,
        "auto_update": True,
        "updates_check_hours": 6,
    },
    "templates": {
        "storage": "local",  # storage that receives library templates when a template sets none
    },
    "community": {
        "repo": "community-scripts/ProxmoxVE",
        "branch": "main",
        "raw_base": "https://raw.githubusercontent.com/community-scripts/ProxmoxVE/main",
        "sync_cron": "15 3 * * *",
    },
    "schedules": {
        "timezone": "Europe/Amsterdam",  # time zone of scheduled tasks
    },
    "ai_gateway": {
        # v0.34.0: "pause all AI actions" is the kill switch (security.kill_switch); gateway.gateway_settings
        # reports paused / pause_note / paused_by / paused_at from there. Nothing stores them here any more.
        # How long an MCP call that needs approval waits for a decision before it answers "pending".
        "approval_wait_seconds": 25,
        "approval_expiry_hours": 24,
        # Notification channels for new approval requests (see services/ai_notify.py).
        "notify_app": True,
        "notify_mail": True,
        "notify_mail_to": "",  # empty: every admin with an email address
    },
    "nightly": {
        # Phase 12: every night the checks run for every customer; in the morning one summary with
        # proposals that are approved with one click (see services/nightly.py). Times are local
        # (schedules.timezone).
        "enabled": True,
        "run_at": "02:30",
        "summary_at": "07:00",
        "notify_app": True,
        "notify_mail": True,
        "mail_to": "",  # empty: every admin with an email address
        "checks": {"updates": True, "cves": True, "disks": True, "certificates": True, "backups": True,
                   "identity": True, "netsec": True, "contracts": True, "other": True},
        "cert_warn_days": 21,
        "cve_lookup": True,  # look up the CVE numbers that pending security updates fix (OSV.dev)
        "proposals": True,  # turn findings into approval requests that run with one click
        "use_window": True,  # approved changes wait for the customer's maintenance window
        "mail_when_clean": True,  # also mail when nothing needs attention
    },
    "remediation": {
        # Phase 14: automatic recovery of known problems with runbooks (see services/remediation.py).
        "enabled": True,
        "paused": False,  # the emergency stop: no new recoveries, running ones are cancelled
        "paused_by": None,
        "paused_at": None,
        "pause_note": "",
        "resumed_at": None,
        "max_runs_per_hour": 20,  # for the whole app
        "max_failures_per_hour": 5,  # more failed recoveries in an hour pause everything (circuit breaker)
        "service_check_minutes": 5,  # how often watched services are checked
        "verify_minutes": 15,  # after a run, the problem must be gone within this time to count as fixed
        "notify_app": True,
        "notify_mail": "failure",  # always | failure | never
        "mail_to": "",  # empty: every admin with an email address
    },
    "portal": {
        # Phase 17: the customer portal with tickets (see services/tickets.py).
        "enabled": True,
        "staff_to": "",  # new tickets and customer replies; empty: the assignee, else every admin with an email
        "auto_diagnose": True,  # run the first diagnosis on the linked machines when a ticket comes in
        "auto_close_days": 7,  # resolved tickets close after this many days without a reply (0 = never)
        "welcome": "",  # optional text on the portal start page
    },
    "security": {
        # Security phase 0 + 1 (v0.34.0, see docs/security/PHASE_0_1_CONTRACT.md). Some of these can only be made
        # stricter from the app; the CLI on the server (``mmn security``) is the way back.
        "passkeys_required_for_admins": True,  # admins without a passkey can only enroll one
        "hardware_approvers_only": False,  # refuse synced passkeys (BE flag) as approvers
        "admin_session_hours": 24,  # absolute session lifetime for admins
        "unlock_default_hours": 24,  # how long an AI connection stays unlocked
        "unlock_max_hours": 24,
        "commands_max_minutes": 1440,  # the work session of an unlock lasts at most this long (5-1440), never past it
        # Kinds of protected actions that keep a passkey per action during a work session (see floor.SESSION_KEEP):
        # vault, doors, m365, automation, stackpilot. Empty (Reinder, 25-12): one passkey covers the whole unlock.
        "session_keep": [],
        "stepup_grace_minutes": 1440,  # an approver passkey covers the session's next step-ups this long (0-1440, 0 = off)
        "resume_delay_minutes": 10,  # cooling-off time before the kill switch goes off
        "mcp_allowed_networks": [],  # CIDRs allowed to reach /mcp; empty = no network binding
        "cimd_allowed_hosts": ["claude.ai", "claude.com"],  # CIMD client ids accepted without a registration window
        "registration_open_until": None,  # ISO time: dynamic client registration is open until then
        "limits": {"read_per_min": 120, "write_per_hour": 30, "vault_per_hour": 3, "rejects_per_hour": 2},
        # The hard kill switch (phase 1). On = every AI call refused, reads too.
        "kill_switch": False,
        "kill_switch_by": None,
        "kill_switch_at": None,
        "kill_switch_note": "",
        "kill_switch_resume_at": None,  # ISO time: goes off then, unless switched on again
        "kill_switch_resume_by": None,  # the approver who signed the resume
        "honey_token_hash": None,
    },
    "vault": {
        # Phase 18: the password vault (see services/vault.py).
        "unlock_minutes": 15,  # how long the vault stays unlocked after an admin entered their password again
        "require_unlock": True,  # admins enter their password again before they see or copy a secret
        "grant_minutes": 15,  # how long an approved AI request may read the secret
        "grant_uses": 1,  # how many reads one approval allows
        "history_keep": 10,  # earlier passwords kept per item
        "notify_ai_use": True,  # show the admins a notification in the app when the AI read or used a secret
    },
    "netsec": {
        # Phase 20: certificates, firewall changes and VPN tunnels (see services/certs.py and netsec.py).
        "cert_interval_hours": 6,  # how often endpoints and certificate stores are read
        "cert_warn_days": 21,  # alert and finding this many days before the expiry
        "cert_critical_days": 7,  # critical from here
        "alert_certs": True,
        "alert_untrusted": True,  # endpoints with an untrusted chain or the wrong name
        "uptime_endpoints": True,  # HTTPS and SSL VPN uptime checks become certificate endpoints
        "extra_paths": [],  # extra certificate files on Linux machines (absolute paths, * allowed)
        "fw_interval_minutes": 30,
        "fw_keep_versions": 50,
        "alert_fw_changes": True,  # an alert while a firewall change is not reviewed
        "auto_ack_own": True,  # changes made through Stackpilot are acknowledged automatically
        "fw_ignore": ["DOCKER", r"\bdocker0\b", r"\bbr-[0-9a-f]{12}\b", r"\bveth[0-9a-f]+", r"\bcali", "KUBE-",
                      r"\bf2b-", "fail2ban", "crowdsec"],  # firewall lines left out (regular expressions)
        "vpn_interval_minutes": 5,
        "vpn_down_minutes": 10,  # a watched tunnel down this long is an alert
        "alert_vpn": True,
        "wg_handshake_seconds": 300,  # WireGuard peer with keepalive: down after this long without handshake
    },
    "costs": {
        # Phase 21: costs and licences per customer (see services/costs.py).
        "currency": "EUR",
        "vat_pct": 21,
        "warn_days": 60,  # warn this many days before an end date or the date to give notice
        "alert_expiring": True,  # monitoring alert for contracts, licences and warranties that run out
        "auto_renew": True,  # move the end date of items with automatic renewal on when their term ends
        "usage_basis": "average",  # average | peak of the daily readings of a month
        "include_stopped": True,  # stopped VMs and containers still count (their resources stay reserved)
        "m365_quantity": "enabled",  # enabled (bought) | consumed (assigned) Microsoft 365 licences are billed
    },
    "changes": {
        # Phase 22: change calendar per customer (see services/changes.py).
        "notify_before": [4320, 60],  # minutes before the start: 3 days and 1 hour
        "notify_after": True,  # a notice when a change is completed or failed
        "notify_cancel": True,  # a notice when an announced change is cancelled
        "recipients": "both",  # contacts | portal | both | none (only the extra addresses of a customer)
        "auto_status": True,  # in progress at the start, completed at the end (a linked runbook decides itself)
        "default_minutes": 120,  # length of a new change
        "ical_token": "",  # staff feed of every customer; empty: off
        # v0.24.0: work that Stackpilot does itself is written to the calendar as well, with its origin.
        "record_tasks": True,  # scheduled tasks that change machines (updates, commands)
        "record_recovery": True,  # automatic recovery (fixed or attempted)
    },
    "m365": {
        # Phase 19: Microsoft 365 / Entra ID tenants per customer (see services/m365.py).
        "sync_minutes": 15,  # how often every tenant is read through Microsoft Graph
        "signin_keep_days": 30,  # how long sign-ins that stood out are kept
        "mfa_fallback_hours": 6,  # tenants without Entra ID P1: how often MFA is read per user
    },
    "netwatch": {
        # Phase 15: network adapters that automatic recovery watches (see services/netwatch.py).
        "seen_up": {},  # {node id: {adapter: last time it was up}}
        "applied": {},  # {node id: hash of the watchdog configuration the agent has}
        "unsupported": [],  # machines with a local-fallback rule whose agent is too old
    },
    "proxy": {
        "mode": "direct",  # direct | proxy
        "trusted_proxies": [],
        "server_name": "_",
        "http_port": 80,
        "https_port": 443,
    },
}


# Names the product had before it was called Stackpilot. Settings saved under an older version store
# the full section, so a stored default name is shown as the current name instead.
LEGACY_NAMES = {"MCP Management Node", "Proxmox Management"}
_NAME_FIELDS = {"general": "app_name", "mail": "from_name"}


def _rename_legacy(key: str, value: dict[str, Any]) -> dict[str, Any]:
    field = _NAME_FIELDS.get(key)
    if field and value.get(field) in LEGACY_NAMES:
        value[field] = DEFAULTS[key][field]
    return value


APPLIED_PROXY_FILE = Path("/etc/mcp-management-node/proxy.json")


def _defaults(key: str) -> dict[str, Any]:
    value = dict(DEFAULTS.get(key, {}))
    if key == "updates":
        # A fresh install follows the channel of the build it was installed from.
        value["channel"] = get_build_info().channel
    elif key == "proxy":
        # Before anything is saved in the app, show what the installer configured.
        try:
            applied = json.loads(APPLIED_PROXY_FILE.read_text())
            value.update({k: v for k, v in applied.items() if k != "base_path"})
        except (OSError, ValueError):
            pass
    return value


_ROWS = "mmn_settings_rows"


def _keep(db: AsyncSession, row: Setting | None) -> None:
    """Keep the row referenced until the transaction ends: the identity map holds rows weakly, so without this
    every get_setting of the same key in one transaction (an MCP call reads "security" three times) is a query.
    After a commit or rollback the next read goes to the database again (see _forget)."""
    if row is not None:
        db.info.setdefault(_ROWS, {})[row.key] = row


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop(_ROWS, None)


async def get_setting(db: AsyncSession, key: str) -> dict[str, Any]:
    row = await db.get(Setting, key)
    _keep(db, row)
    value = _defaults(key)
    if row is not None:
        value.update(row.value or {})
    return _rename_legacy(key, value)


async def set_setting(db: AsyncSession, key: str, value: dict[str, Any]) -> dict[str, Any]:
    row = await db.get(Setting, key)
    merged = _defaults(key)
    if row is not None:
        merged.update(row.value or {})
        _rename_legacy(key, merged)
    merged.update(value)
    if row is None:
        row = Setting(key=key, value=merged)
        db.add(row)
    else:
        row.value = merged
    await db.flush()
    _keep(db, row)
    return merged
