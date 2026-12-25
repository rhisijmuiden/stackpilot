"""The hard floor of the AI gateway (security phase 0, see docs/security/PHASE_0_1_CONTRACT.md).

Some tools are dangerous enough that no policy may let the AI run them on its own: every destructive tool,
commands, copies, vault use, firewall changes, automatic actions that run code later, and so on. For those
``gateway.decide`` always ends at least at "approve" (a policy can still make it "block"); an allow rule for
them is dropped when a policy is saved.

This module also holds:

* the content hashes of automatic actions (scheduled custom commands, deployments, runbooks, remediation
  rules) that a person signs once, so they may run unattended while the content is unchanged;
* the "strict mode" check (an approver passkey exists, phase 1) and the global kill switch;
* the per-token lock (``ApiToken.locked_reason``) that rate limits and honeytokens set;
* the list of sensitive paths that the backend refuses to read, copy or restore over.

Test escape: the test suite calls destructive tools directly with a permissive global policy. When the
environment variable ``MMN_TEST_DISABLE_FLOOR=1`` is set **and** pytest is loaded (``"pytest" in
sys.modules``), ``floor_check`` returns None. Outside a pytest process the variable does nothing, so it
cannot be used to switch the floor off in production. The floor tests switch it back on with monkeypatch.
"""

from __future__ import annotations

import logging
import os
import posixpath
import re
import sys
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.services.signing import content_hash as _content_hash

log = logging.getLogger("mmn.security")

# ------------------------------------------------------------------ the floor
# Always at least "approve". Every destructive tool is floor too (see is_floor_tool).
FLOOR_TOOLS: frozenset[str] = frozenset({
    "run_command", "run_in_container", "copy_data", "restore_files", "save_scheduled_task", "save_deployment",
    "save_runbook", "save_remediation_rule", "install_community_script", "create_pairing_code", "update_node_agent",
    "add_firewall_rule", "set_firewall", "delete_firewall_rule", "set_guest_access", "revert_network_changes",
    "apply_network_changes", "update_mail_settings", "update_customer_notifications", "set_update_channel",
    "install_update", "reveal_credential", "run_with_credential", "save_credential", "m365_user_action",
    "unlock_door", "set_door_lock_rule",
})
# Floor only in some cases, resolved from the database in floor_check.
CONDITIONAL_FLOOR: frozenset[str] = frozenset({"run_scheduled_task", "run_deployment"})

FLOOR_TEXT = "protected action: always needs a signed approval"


def _disabled_for_tests() -> bool:
    return os.environ.get("MMN_TEST_DISABLE_FLOOR") == "1" and "pytest" in sys.modules



def _is_hub(tool: str) -> bool:
    return "__" in tool and not tool.startswith("__")


def floor_reason(tool: str, risk: str, args: dict[str, Any] | None = None, *,
                 task_kind: str | None = None) -> dict[str, Any] | None:
    """The floor reason for a call, without database lookups (conditional tools need ``task_kind``; see
    floor_check). None = not protected. Dry runs (risk "read") are never protected."""
    if risk == "read":
        return None
    reason = {"code": "floor", "params": {"tool": tool}}
    if tool in FLOOR_TOOLS or risk == "destructive":
        return reason
    if _is_hub(tool):  # hub tool with risk other than read
        return reason
    if tool == "run_scheduled_task" and task_kind == "custom_command":
        return reason
    return None


async def floor_check(db: AsyncSession, tool: str, risk: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """floor_reason, with the conditional cases resolved from the database."""
    if _disabled_for_tests():
        return None
    if risk == "read":
        return None
    if tool == "run_scheduled_task":
        from mmn.models import ScheduledTask

        ref = str(args.get("task_id") or "")
        t = await db.get(ScheduledTask, ref) if ref else None
        if t is None and ref:
            t = (await db.execute(select(ScheduledTask).where(ScheduledTask.name == ref))).scalars().first()
        # Unknown task: the tool reports it; protect it anyway.
        return floor_reason(tool, risk, args, task_kind=t.kind if t is not None else "custom_command")
    if tool == "run_deployment":
        from mmn.models import Deployment

        ref = str(args.get("deployment") or "")
        d = await db.get(Deployment, ref) if ref else None
        if d is None and ref:
            d = (await db.execute(select(Deployment).where(Deployment.name == ref))).scalars().first()
        if d is None or not is_signed(d):
            return {"code": "floor", "params": {"tool": tool}}
        return None
    return floor_reason(tool, risk, args)


# Work session: when an approver unlocks an AI connection with a passkey, the protected tools follow the policy for
# the chosen period and customers, so one passkey covers the session. The admin can keep a passkey per action for
# some kinds (security.session_keep, changed only with a passkey step-up "security.settings"); by default none.
SESSION_KEEP: dict[str, frozenset[str]] = {
    "vault": frozenset({"reveal_credential", "run_with_credential", "save_credential"}),
    "doors": frozenset({"unlock_door", "set_door_lock_rule"}),
    "m365": frozenset({"m365_user_action"}),
    # automation that keeps running after the session
    "automation": frozenset({"save_scheduled_task", "save_deployment", "save_runbook", "save_remediation_rule"}),
    # Stackpilot itself: new agents, its mail, customer notices, its own code and the agents' code
    "stackpilot": frozenset({"create_pairing_code", "update_mail_settings", "update_customer_notifications",
                             "set_update_channel", "install_update", "update_node_agent"}),
}
SESSION_KEEP_TOOLS: frozenset[str] = frozenset().union(*SESSION_KEEP.values())
# Kept for v0.34.1 callers: the tools the old "allow commands" window covered.
COMMAND_TOOLS: frozenset[str] = frozenset({"run_command", "run_in_container"})


async def session_covers(db: AsyncSession, tool: str) -> bool:
    """Whether a work session may let this protected tool follow the policy (not on a kept kind)."""
    from mmn.services.passkeys import security_settings

    keep = (await security_settings(db)).get("session_keep") or []
    return not any(tool in SESSION_KEEP.get(k, ()) for k in keep)


async def commands_allowed(db: AsyncSession, tool: str, token_id: str | None, customer_ids: list[str]) -> bool:
    """Whether this call falls in a work session that an approver opened with a passkey when unlocking the token
    (stored as commands_until / commands_customers): still open, not locked, the tool is not of a kept kind, and
    every customer the call touches is in the session (a call whose customers are unknown never is)."""
    if not token_id or not customer_ids:
        return False
    from mmn.models import ApiToken

    tok = await db.get(ApiToken, token_id)
    now = datetime.now(UTC)
    if tok is None or tok.revoked or tok.locked_reason or tok.commands_until is None or tok.commands_until <= now:
        return False
    if tok.unlocked_until is None or tok.unlocked_until <= now:
        return False
    if tok.commands_customers is not None and not set(customer_ids) <= set(tok.commands_customers):
        return False
    return await session_covers(db, tool)


def is_floor_tool(name: str) -> bool:
    """Whether a policy rule ``allow`` for this tool name is meaningless (and dropped). Conditional tools are
    not counted: an allow rule still applies to their unprotected cases."""
    from mmn.services import gateway

    if name in FLOOR_TOOLS:
        return True
    spec = gateway.REGISTRY.get(name)
    if spec is not None:
        return spec.risk == "destructive" or (spec.source == "hub" and spec.risk != "read")
    return False


def floor_tool_names() -> list[str]:
    """Every registered tool that is always protected (for the policy editor)."""
    from mmn.services import gateway

    return sorted(n for n in gateway.REGISTRY if is_floor_tool(n))


# ------------------------------------------------------------------ signed content of automatic actions
def content_hash(obj: Any) -> str:
    return _content_hash(obj)


# NOTE: migration 0028 has a copy of these four functions to grandfather existing rows; keep them in sync.
def task_content(t: Any) -> dict[str, Any]:
    opts = dict(t.options or {})
    if t.kind == "pve_maintenance":
        # Every option decides what the unattended run does (restarts, guests, approval mode): all signed.
        return {"kind": t.kind, "targets": t.targets or {}, "options": opts}
    return {"kind": t.kind, "targets": t.targets or {}, "command": opts.get("command"),
            "command_windows": opts.get("command_windows"), "run_on": opts.get("run_on", "ct")}


def deployment_content(d: Any) -> dict[str, Any]:
    # The contract names deploy_cmd + node + repo + branch + auto_deploy; setup_cmd, path, vmid, target, service
    # and both branches are signed too because they change what runs where (DevPiet, v0.34.0: kept on purpose).
    return {"repo": d.repo, "node_id": d.node_id, "vmid": d.vmid, "target": d.target, "path": d.path,
            "branch_prod": d.branch_prod, "branch_test": d.branch_test, "setup_cmd": d.setup_cmd or "",
            "deploy_cmd": d.deploy_cmd or "", "service": d.service, "auto_deploy": d.auto_deploy}


def runbook_content(steps: Any) -> dict[str, Any]:
    return {"steps": steps or []}


def rule_content(r: Any) -> dict[str, Any]:
    return {"trigger": r.trigger, "match": r.match or {}, "runbook_id": r.runbook_id, "params": r.params or {},
            "customer_id": r.customer_id}


def hash_of(obj: Any) -> str:
    """The current content hash of a ScheduledTask, Deployment, Runbook or RemediationRule."""
    from mmn.models import Deployment, RemediationRule, Runbook, ScheduledTask

    if isinstance(obj, ScheduledTask):
        return content_hash(task_content(obj))
    if isinstance(obj, Deployment):
        return content_hash(deployment_content(obj))
    if isinstance(obj, Runbook):
        return content_hash(runbook_content(obj.steps))
    if isinstance(obj, RemediationRule):
        return content_hash(rule_content(obj))
    raise TypeError(f"cannot sign {type(obj).__name__}")


def is_signed(obj: Any) -> bool:
    return bool(obj.signed_hash) and obj.signed_hash == hash_of(obj)


def signature_out(obj: Any) -> dict[str, Any]:
    """For the API: whether the current content is signed (``signed``), by whom and when it was last signed."""
    return {"signed": is_signed(obj), "signed_by": obj.signed_by, "signed_at": obj.signed_at}


async def sign_saved(db: AsyncSession, obj: Any, by: str | None, *, approver: bool) -> bool:
    """A person saved an automatic action in the app. In strict mode it is only signed when their step-up came
    from an approver passkey; otherwise the content stays unsigned (it does not run unattended, the app shows
    "Not signed") until an approver saves it. Before strict mode the person's save signs it (bootstrap)."""
    if not approver and await strict_mode(db):
        return False
    sign(obj, by)
    return True


def sign(obj: Any, by: str | None) -> None:
    """Mark the current content as signed by a person (an approved MCP save or a save in the app)."""
    obj.signed_hash = hash_of(obj)
    obj.signed_by = (by or "?")[:64]
    obj.signed_at = datetime.now(UTC)


async def sign_approved(db: AsyncSession, obj: Any) -> None:
    """After a save through MCP: sign it when the call ran because a person approved it."""
    from mmn.models import AiApproval
    from mmn.services import gateway

    aid = gateway.approved_call.get()
    if aid is None:
        return
    a = await db.get(AiApproval, aid)
    if a is not None and a.decided_by:
        sign(obj, a.decided_by)


UNSIGNED_TEXT = "changed since it was signed; sign it again"


async def run_signed(db: AsyncSession, run: Any) -> bool:
    """A runbook run may skip the floor when its runbook (and, for automatic recovery, the rule) is signed and
    what runs is exactly what was signed."""
    from mmn.models import RemediationRule, Runbook

    rb = await db.get(Runbook, run.runbook_id) if run.runbook_id else None
    if rb is None or not rb.signed_hash:
        return False
    if rb.signed_hash != content_hash(runbook_content((run.definition or {}).get("steps"))):
        return False
    if rb.signed_hash != hash_of(rb):
        return False
    if run.trigger == "remediation":
        rid = ((run.context or {}).get("remediation") or {}).get("rule_id")
        rule = await db.get(RemediationRule, rid) if rid else None
        if rule is None or not is_signed(rule):
            return False
    return True


# ------------------------------------------------------------------ strict mode (phase 1 passkeys)
_STRICT_CACHE: dict[str, Any] = {"at": 0.0, "value": False}
STRICT_TTL = 10.0


async def strict_mode(db: AsyncSession) -> bool:
    """At least one approver passkey exists. The table comes with phase 1 (migration 0029); without it: False.
    Cached for 10 seconds."""
    now = time.monotonic()
    if now - _STRICT_CACHE["at"] < STRICT_TTL:
        return bool(_STRICT_CACHE["value"])
    value = False
    try:
        exists = (await db.execute(text("SELECT to_regclass('webauthn_credentials') IS NOT NULL"))).scalar()
        if exists:
            value = bool((await db.execute(text(
                "SELECT EXISTS(SELECT 1 FROM webauthn_credentials WHERE is_approver)"))).scalar())
    except Exception:  # noqa: BLE001 - be strict only when we know
        log.exception("strict mode check failed")
        value = False
    _STRICT_CACHE.update(at=now, value=value)
    return value


def reset_strict_cache() -> None:
    """Call after passkeys or approvers change (registration, removal, CLI reset, user deleted)."""
    _STRICT_CACHE.update(at=0.0, value=False)


# ------------------------------------------------------------------ kill switch
def kill_switch_active(sec: dict[str, Any]) -> bool:
    if not sec.get("kill_switch"):
        return False
    resume = sec.get("kill_switch_resume_at")
    if resume:
        try:
            when = datetime.fromisoformat(str(resume))
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            if when <= datetime.now(UTC):
                return False  # the cooling-off time is over (the scheduler switches it off for real)
        except ValueError:
            pass
    return True


async def ai_stopped(db: AsyncSession) -> bool:
    """The one question every part of the app asks: is the kill switch on? ``security.kill_switch`` (with its
    ``kill_switch_resume_at``) is the only source of truth; the old "pause all AI actions" of the gateway
    (``ai_gateway.paused``) is the same switch (see gateway.gateway_settings)."""
    from mmn.services.settings_store import get_setting

    return kill_switch_active(await get_setting(db, "security"))


async def kill_switch_on(db: AsyncSession, by: str, note: str | None) -> dict[str, Any]:
    """Stop all AI: switch the kill switch on (this also cancels a pending resume), reject every pending approval,
    revoke the vault grants and pause automatic recovery. Every way to stop (Command center, gateway pause, the
    mail link, the MCP tool emergency_stop, honeytokens, the CLI) ends here. The caller commits."""
    from mmn.models import AiApproval
    from mmn.services import ai_notify, events, remediation, vault
    from mmn.services.audit import audit
    from mmn.services.settings_store import get_setting, set_setting

    now = datetime.now(UTC)
    sec = await get_setting(db, "security")
    sec.update(kill_switch=True, kill_switch_by=(by or "?")[:100], kill_switch_at=now.isoformat(),
               kill_switch_note=(note or "").strip()[:500], kill_switch_resume_at=None,
               kill_switch_resume_by=None)
    await set_setting(db, "security", sec)
    rejected = 0
    for a in (await db.execute(select(AiApproval).where(AiApproval.status == "pending"))).scalars():
        a.status, a.decided_at, a.decided_by, a.decision_note, a.args_enc = "rejected", now, "kill switch", \
            "kill switch", None
        rejected += 1
    grants = await vault.revoke_grants(db)
    try:
        await remediation.set_paused(db, True, by=f"kill switch ({by})", note=note, source="system")
    except Exception:  # noqa: BLE001 - the switch itself must never fail
        log.exception("pausing automatic recovery")
    await audit(db, "security.kill_switch_on", source="system", target=by, note=note, rejected=rejected,
                grants=grants)
    await db.flush()
    events.publish("security.kill_switch", {"on": True, "by": by})
    events.publish("approval.changed", {"count": rejected})
    await ai_notify.security_alert(db, "killswitch.on", by=by or "?", note=f" ({note})" if note else "",
                                   rejected=rejected)
    return sec


# ------------------------------------------------------------------ locking one AI token
LOCKED_TEXT = "This AI connection is locked. Ask the user to unlock it in Stackpilot (passkey). Nothing was done."


async def lock_token(db: AsyncSession, token_id: str, reason: str, *, revoke_family: bool = False,
                     detail: Any = None) -> None:
    """Lock an AI token (rate limit, honeytoken, ...) and alert the admins. The caller commits."""
    from mmn.models import ApiToken
    from mmn.services import ai_notify
    from mmn.services.audit import audit

    tok = await db.get(ApiToken, token_id)
    if tok is None:
        return
    first = tok.locked_reason is None
    now = datetime.now(UTC)
    if first:
        tok.locked_reason, tok.locked_at = reason[:32], now
    tok.unlocked_until = None
    tok.commands_until, tok.commands_customers = None, None
    if revoke_family:
        q = update(ApiToken).values(revoked=True, refresh_hash=None)
        if tok.refresh_family:
            q = q.where(ApiToken.refresh_family == tok.refresh_family)
        else:
            q = q.where(ApiToken.id == tok.id)
        await db.execute(q)
    await audit(db, "security.token_locked", source="system", target=tok.name, token_id=tok.id, reason=reason,
                detail=str(detail).strip() if detail else None, revoked=revoke_family or None)
    if first:
        from mmn.i18n import Tr

        await ai_notify.security_alert(db, "token_locked", name=tok.name, reason=Tr(f"security.lock_reason.{reason}"),
                                       detail=detail or "")


# ------------------------------------------------------------------ sensitive paths (F0.6)
SENSITIVE_TEXT = "refused: sensitive path"

# Directories (and everything below them).
_SENSITIVE_DIRS = (
    "/var/lib/mcp-management-node", "/etc/mcp-management-node", "/opt/mcp-management-node",
    "/etc/ssl/private", "/etc/mmn-agent", "/etc/pve/priv", "/root/.ssh",
    # The Proxmox VE cluster database holds every file of /etc/pve, /etc/pve/priv included.
    "/var/lib/pve-cluster",
)
# Windows locations: also matched after a volume prefix (a shadow copy \\?\GLOBALROOT\Device\...\Windows\...,
# an admin share \\host\C$\...).
_SENSITIVE_DIRS_WINDOWS = (
    "/windows/system32/config/sam", "/windows/system32/config/system", "/windows/system32/config/security",
    "/programdata/stackpilot/agent",
)
_SENSITIVE_FILES = ("/etc/shadow", "/etc/gshadow", "/etc/shadow-", "/etc/gshadow-",
                    "/etc/proxmox-backup/shadow.json", "/etc/proxmox-backup/token.shadow")
_SENSITIVE_BASENAMES = ("ntds.dit", "login data", "logins.json", "key4.db")
_HOME_SSH = re.compile(r"^/home/[^/]+/\.ssh(/|$)")
_SSH_HOST_KEY = re.compile(r"^ssh_host_[a-z0-9]+_key$")


def norm_path(path: str) -> str:
    """Lower case, forward slashes, no drive letter, ``..`` resolved. Lower case for Linux too: refusing a few
    more paths is fine."""
    p = (path or "").strip().replace("\\", "/").lower()
    p = re.sub(r"^[a-z]:", "", p)
    p = re.sub(r"^//[?.]/(?:[a-z]:)?", "/", p)  # \\?\C:\...
    if not p.startswith("/"):
        p = "/" + p
    return posixpath.normpath(p)


def _windows_form(p: str) -> str:
    """What Windows opens: an alternate data stream (``SAM::$DATA``, ``logins.json:x``) and trailing dots and spaces
    (``ntds.dit.``) of every component are dropped."""
    parts = []
    for c in p.split("/"):
        if c in (".", ".."):
            parts.append(c)
            continue
        parts.append(c.split(":", 1)[0].rstrip(". "))
    return posixpath.normpath("/" + "/".join(x for x in parts if x))


def _sensitive_norm(p: str) -> bool:
    if p in _SENSITIVE_FILES or p.startswith("/etc/sudoers"):
        return True
    for d in _SENSITIVE_DIRS:
        if p == d or p.startswith(d + "/"):
            return True
    for d in _SENSITIVE_DIRS_WINDOWS:
        if p.endswith(d) or d + "/" in p:
            return True
    if _HOME_SSH.match(p):
        return True
    base = posixpath.basename(p)
    if base.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")) or base in _SENSITIVE_BASENAMES:
        return True
    if base.endswith(".key") or _SSH_HOST_KEY.match(base):
        return True
    # .pem holds certificates as well as private keys: refused, except under a */certs/ directory, where
    # certificates stay readable for diagnosis (a private key belongs in */private/, which stays refused).
    return base.endswith(".pem") and "/certs/" not in p + "/"


def sensitive_path(path: str) -> bool:
    p = norm_path(path)
    return _sensitive_norm(p) or _sensitive_norm(_windows_form(p))


def contains_sensitive(path: str) -> bool:
    """A folder that holds a sensitive location (copying "/etc" copies /etc/shadow)."""
    p = norm_path(path)
    if sensitive_path(p):
        return True
    if p == "/" or re.match(r"^/home(/[^/]+)?$", p):
        return True  # holds /home/<user>/.ssh
    # A Windows user profile holds browser login databases. Refusing every C:\Users\<name> copy would block normal
    # work; the agent's compiled-in list skips those files while it copies (agent/internal/transfer), so the
    # backend does not refuse the folder itself.
    roots = [*_SENSITIVE_DIRS, *_SENSITIVE_DIRS_WINDOWS, *_SENSITIVE_FILES, "/etc/sudoers"]
    forms = {p, _windows_form(p)}
    if any(r.startswith(q + "/") for r in roots for q in forms):
        return True
    # A Windows folder above a sensitive location, also after a volume prefix (shadow copy, admin share).
    parents = {d[:i] for d in _SENSITIVE_DIRS_WINDOWS for i in range(1, len(d)) if d[i] == "/"}
    return any(q.endswith(x) for x in parents for q in forms)


def log_paths_sensitive(paths: list[str] | None) -> bool:
    """search_logs with text files: a path (a file, a folder searched 4 levels deep, or a glob) that is or holds a
    sensitive location. For a glob the folder before the first wildcard counts (``/etc/sha*`` -> ``/etc``)."""
    for raw in paths or []:
        if not isinstance(raw, str):
            return True
        p = raw
        m = re.search(r"[*?\[]", p)
        if m:
            p = posixpath.dirname(norm_path(p[:m.start()] + "x"))
        if contains_sensitive(p) or sensitive_path(raw):
            return True
    return False
