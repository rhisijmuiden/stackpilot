"""Security phase 1 API: passkeys, recovery codes, step-up, signed approvals, the hard kill switch and the JIT
unlocking of AI connections. See docs/security/PHASE_0_1_CONTRACT.md."""

from __future__ import annotations

import hashlib
import html
import ipaddress
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.api.deps import client_ip, current_user, get_session, in_enrollment, require_admin, require_stepup
from mmn.api.ratelimit import RateLimiter
from mmn.db import get_db
from mmn.models import AiApproval, ApiToken, User, UserSession, WebAuthnCredential
from mmn.security import verify_password
from mmn.services import events, gateway, passkeys
from mmn.services.audit import audit
from mmn.services.floor import reset_strict_cache
from mmn.services.settings_store import get_setting, set_setting

router = APIRouter(prefix="/api/security", tags=["security"])
password_limiter = RateLimiter(limit=10, window_seconds=15 * 60)


def _err(e: passkeys.PasskeyError) -> HTTPException:
    return HTTPException(e.status, detail={"code": e.code, **e.extra} if e.extra else e.code)


def _session(sess: UserSession | None) -> UserSession:
    if sess is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="not_authenticated")
    return sess


async def _stepup(db: AsyncSession, request: Request, sess: UserSession, action: str) -> None:
    try:
        await passkeys.check_stepup(db, request, sess, action, await passkeys.stepup_payload(request))
    except passkeys.PasskeyError as e:
        raise HTTPException(e.status, detail={"code": e.code, "action": action, **e.extra}) from e


# ------------------------------------------------------------------ status
@router.get("/status")
async def security_status(db: AsyncSession = Depends(get_db), sess: UserSession | None = Depends(get_session),
                          user: User = Depends(current_user)):
    from mmn.services.floor import strict_mode

    cfg = await passkeys.security_settings(db)
    return {
        "strict": await strict_mode(db), "has_passkey": await passkeys.has_passkey(db, user.id),
        "enrollment_only": await in_enrollment(db, _session(sess)),
        "approver_count": await passkeys.approver_count(db),
        "hardware_approvers_only": bool(cfg.get("hardware_approvers_only")),
        "kill_switch": passkeys.kill_switch_out(cfg),
        "registration_open_until": cfg.get("registration_open_until"),
        "recovery_codes_left": await passkeys.recovery_codes_left(db, user.id),
    }


# ------------------------------------------------------------------ passkeys
@router.get("/passkeys")
async def list_passkeys(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    return [passkeys.credential_out(c) for c in await passkeys.credentials_of(db, user.id)]


class RegisterOptionsIn(BaseModel):
    name: str = Field("Passkey", min_length=1, max_length=100)
    password: str | None = Field(default=None, max_length=1024)


@router.post("/passkeys/register/options")
async def register_options(body: RegisterOptionsIn, request: Request, db: AsyncSession = Depends(get_db),
                           sess: UserSession | None = Depends(get_session), user: User = Depends(current_user)):
    """First passkey: the password again. Later ones: a step-up with an existing passkey (``passkey.add``),
    except right after signing in with a recovery code."""
    sess = _session(sess)
    if not await passkeys.has_passkey(db, user.id):
        if not password_limiter.hit(user.id):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="too_many_attempts")
        if not body.password or not verify_password(user.password_hash, body.password):
            await audit(db, "security.passkey.options", user=user, ip=client_ip(request), success=False)
            await db.commit()
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="wrong_password")
        password_limiter.reset(user.id)
    elif not sess.enrollment_only:
        await _stepup(db, request, sess, "passkey.add")
    try:
        out = await passkeys.registration_options(db, request, user, name=body.name, session_id=sess.id)
    except passkeys.PasskeyError as e:
        raise _err(e) from e
    await db.commit()
    return out


class RegisterVerifyIn(BaseModel):
    challenge_id: str = Field(max_length=64)
    credential: dict[str, Any]
    approver: bool = False


@router.post("/passkeys/register/verify", status_code=201)
async def register_verify(body: RegisterVerifyIn, request: Request, db: AsyncSession = Depends(get_db),
                          sess: UserSession | None = Depends(get_session), user: User = Depends(current_user)):
    """Store the new passkey. ``approver=true`` needs a step-up by an approver (``passkey.add_approver``) unless
    no approver exists yet: the first passkey of the app becomes approver by itself."""
    sess = _session(sess)
    allowed = False
    if body.approver and await passkeys.any_approver(db):
        await _stepup(db, request, sess, "passkey.add_approver")
        allowed = True
    first = not await passkeys.has_passkey(db, user.id)
    try:
        cred = await passkeys.register(db, user, challenge_id=body.challenge_id, credential=body.credential,
                                       session_id=sess.id, approver=body.approver, approver_allowed=allowed)
    except passkeys.PasskeyError as e:
        raise _err(e) from e
    sess.enrollment_only = False
    sess.passkey_verified = True
    await audit(db, "security.passkey.add", user=user, target=cred.name, ip=client_ip(request),
                approver=cred.is_approver, synced=cred.backup_eligible, first=first)
    # Every new passkey is mailed to the admins, the first one of a user (and the bootstrap approver) too: a
    # stolen password plus a fresh passkey is exactly how a takeover would start (security review).
    await passkeys.alert(db, "approver_added" if cred.is_approver else "passkey_added", username=user.username,
                         name=cred.name)
    await db.commit()
    reset_strict_cache()  # an approver passkey switches strict mode on
    events.publish("security.changed", {})
    return passkeys.credential_out(cred)


@router.delete("/passkeys/{pid}", status_code=204, dependencies=[Depends(require_stepup("passkey.remove"))])
async def delete_passkey(pid: str, request: Request, db: AsyncSession = Depends(get_db),
                         user: User = Depends(current_user)):
    cred = await db.get(WebAuthnCredential, pid)
    if cred is None or cred.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    if cred.is_approver and await passkeys.approver_count(db) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="last_approver")
    name = cred.name
    await db.delete(cred)
    await audit(db, "security.passkey.remove", user=user, target=name, ip=client_ip(request))
    await passkeys.alert(db, "passkey_removed", username=user.username, name=name)
    await db.commit()
    reset_strict_cache()
    events.publish("security.changed", {})
    return Response(status_code=204)


# ------------------------------------------------------------------ recovery codes
@router.post("/recovery-codes")
async def recovery_codes(request: Request, db: AsyncSession = Depends(get_db),
                         sess: UserSession | None = Depends(get_session), user: User = Depends(current_user)):
    """10 new recovery codes, shown once. Needs a step-up, except the very first set right after the first
    passkey (the enrollment flow)."""
    sess = _session(sess)
    creds = await passkeys.credentials_of(db, user.id)
    if not creds:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="no_passkey")
    newest = max(c.created_at for c in creds)
    enrolling = not await passkeys.has_recovery_codes(db, user.id) \
        and newest > datetime.now(UTC) - timedelta(minutes=15)
    if not enrolling:
        await _stepup(db, request, sess, "recovery.generate")
    codes = await passkeys.generate_recovery_codes(db, user.id)
    await audit(db, "security.recovery_codes", user=user, ip=client_ip(request), count=len(codes))
    await db.commit()
    return {"codes": codes}


# ------------------------------------------------------------------ step-up
class StepUpOptionsIn(BaseModel):
    action: str = Field(min_length=1, max_length=64)
    payload: Any = None
    # The request the step-up is for, as the 403 stepup_required answer names it. The token only fits a request
    # with exactly this method, path and body: the server checks that against the real request.
    method: str = Field(min_length=1, max_length=10)
    path: str = Field(min_length=1, max_length=2000)


@router.post("/stepup/options")
async def stepup_options(body: StepUpOptionsIn, request: Request, db: AsyncSession = Depends(get_db),
                         sess: UserSession | None = Depends(get_session), user: User = Depends(current_user)):
    from mmn.services.signing import action_hash

    sess = _session(sess)
    binding = passkeys.stepup_binding(body.method, body.path, body.payload)
    try:
        out = await passkeys.assertion_options(
            db, request, purpose="stepup", user=user, session_id=sess.id, ahash=action_hash(body.action, binding),
            approver_only=body.action in passkeys.APPROVER_ACTIONS,
            payload={"action": body.action, "method": binding["method"], "path": binding["path"]})
    except passkeys.PasskeyError as e:
        raise _err(e) from e
    await db.commit()
    return out


class AssertionIn(BaseModel):
    challenge_id: str = Field(max_length=64)
    credential: dict[str, Any]


@router.post("/stepup/verify")
async def stepup_verify(body: AssertionIn, request: Request, db: AsyncSession = Depends(get_db),
                        sess: UserSession | None = Depends(get_session), user: User = Depends(current_user)):
    sess = _session(sess)
    try:
        cred, row = await passkeys.verify_assertion(db, challenge_id=body.challenge_id, credential=body.credential,
                                                    purpose="stepup", user_id=user.id, session_id=sess.id)
    except passkeys.PasskeyError as e:
        await audit(db, "security.stepup", user=user, ip=client_ip(request), success=False, error=e.code)
        await db.commit()
        raise _err(e) from e
    token = await passkeys.issue_stepup(db, sess, cred, row)
    await audit(db, "security.stepup", user=user, target=row.payload.get("action"), ip=client_ip(request),
                passkey=cred.name)
    await db.commit()
    return {"stepup_token": token, "expires_in": int(passkeys.STEPUP_TTL.total_seconds())}


# ------------------------------------------------------------------ signed approvals
SECRET_ARGS = {"password", "passphrase", "token", "private_key", "secret", "ssh_key"}  # as in mcp_server


def _secret_view(v: Any, *, reveal: bool) -> dict[str, Any]:
    raw = v if isinstance(v, str) else json.dumps(v, sort_keys=True, default=str)
    out: dict[str, Any] = {"length": len(raw), "sha256": hashlib.sha256(raw.encode()).hexdigest()[:12]}
    if reveal:
        out["value"] = v
    return {"$secret": out}


def _redact(v: Any, key: str = "", *, vault: bool = False) -> Any:
    """Every argument in full. Arguments with a secret-like name (as in mcp_server._redact, but recursive and not
    cut) come as {"$secret": {length, sha256 prefix, value}}: the app hides the value behind a "Show" button, so a
    command smuggled in as "token" can still be read before signing (security review). For the real vault tools
    the value is never sent, only its length and hash."""
    if key and any(s in key.lower() for s in SECRET_ARGS):
        return _secret_view(v, reveal=not vault)
    if isinstance(v, dict):
        return {k: _redact(x, str(k), vault=vault) for k, x in v.items()}
    if isinstance(v, list):
        return [_redact(x, vault=vault) for x in v]
    return v


def approval_summary(a: AiApproval, args: Any) -> dict[str, Any]:
    """What the approver sees above the passkey prompt: made by the server from the stored call, never from
    the AI's own explanation (that is ``ai_reason``, shown apart as unverified)."""
    spec = gateway.REGISTRY.get(a.tool)
    customers = ", ".join(a.customer_names or []) or "-"
    who = a.token_name or (a.client or {}).get("name") or "-"
    text = (f"{a.tool} ({a.risk}) on {a.target or customers}; customers: {customers}; asked by {who}"
            + (f"; runs after {a.run_after.isoformat()}" if a.run_after else ""))
    lines = [f"Tool: {a.tool} ({a.risk})", f"Target: {a.target or '-'}", f"Customers: {customers}",
             f"Asked by: {who}", f"Asked at: {a.created_at.isoformat()}"]
    if a.run_after:
        lines.append(f"Runs after: {a.run_after.isoformat()}")
    return {"title": f"Approve {a.tool} on {a.target or customers}", "text": text, "lines": lines, "tool": a.tool, "risk": a.risk, "description": spec.description if spec else None,
            "target": a.target, "customers": a.customer_names or [], "customer_ids": a.customer_ids or [],
            "token": who, "created_at": a.created_at, "run_after": a.run_after,
            "args": _redact(args, vault=bool(spec and spec.scope == "vault")) if isinstance(args, dict) else args, "ai_reason": a.ai_reason}


@router.post("/approvals/{aid}/options")
async def approval_options(aid: str, request: Request, db: AsyncSession = Depends(get_db),
                           sess: UserSession | None = Depends(get_session), admin: User = Depends(require_admin)):
    sess = _session(sess)
    a = await db.get(AiApproval, aid)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    if a.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"already {a.status}")
    args = gateway.approval_args(a)
    if args is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="arguments_unreadable")
    ahash = gateway.approval_hash(a, args)
    try:
        out = await passkeys.assertion_options(db, request, purpose="approval", user=admin, session_id=sess.id,
                                               ahash=ahash, approver_only=True, payload={"approval_id": a.id})
    except passkeys.PasskeyError as e:
        raise _err(e) from e
    await db.commit()
    return {**out, "action_hash": ahash, "summary": approval_summary(a, args)}


async def verify_approval_signature(db: AsyncSession, a: AiApproval, admin: User, sess: UserSession,
                                    challenge_id: str | None, credential: dict[str, Any] | None) -> dict[str, Any]:
    """Check the passkey signature of an approval. Returns the kwargs for gateway.decide_approval."""
    from mmn.services.floor import strict_mode

    if not challenge_id or not credential:
        if await strict_mode(db):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "signature_required"})
        return {}
    args = gateway.approval_args(a)
    if args is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="arguments_unreadable")
    ahash = gateway.approval_hash(a, args)
    try:
        cred, row = await passkeys.verify_assertion(db, challenge_id=challenge_id, credential=credential,
                                                    purpose="approval", user_id=admin.id, session_id=sess.id,
                                                    expected_hash=ahash)
    except passkeys.PasskeyError as e:
        raise _err(e) from e
    return {"signature": passkeys.signature_of(credential, row), "action_hash": ahash,
            "credential_id": cred.credential_id}


# ------------------------------------------------------------------ kill switch
class KillSwitchIn(BaseModel):
    note: str = Field("", max_length=500)


async def switch_on(db: AsyncSession, by: str | None, note: str) -> None:
    from mmn.services.floor import kill_switch_on

    await kill_switch_on(db, by, note)


@router.post("/kill-switch/on")
async def kill_on(body: KillSwitchIn, request: Request, db: AsyncSession = Depends(get_db),
                  admin: User = Depends(require_admin)):
    await switch_on(db, admin.username, body.note)
    await audit(db, "security.kill_switch.on", user=admin, ip=client_ip(request), note=body.note or None)
    await db.commit()
    events.publish("gateway.paused", {"paused": True})
    events.publish("security.changed", {})
    return passkeys.kill_switch_out(await passkeys.security_settings(db))


@router.post("/kill-switch/off", dependencies=[Depends(require_stepup("killswitch.off"))])
async def kill_off(request: Request, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    """Signed by an approver; the kill switch goes off after ``resume_delay_minutes``. Turning it on again in the
    meantime cancels that."""
    from mmn.services.floor import ai_stopped

    if not await ai_stopped(db):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="not_on")
    at = await passkeys.request_resume(db, admin.username)
    await audit(db, "security.kill_switch.resume_requested", user=admin, ip=client_ip(request),
                resume_at=at.isoformat())
    await passkeys.alert(db, "killswitch.off_requested", by=admin.username, at=at.strftime("%Y-%m-%d %H:%M UTC"))
    await db.commit()
    events.publish("security.changed", {})
    return {"resume_at": at}


_LINK_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Stackpilot</title><style>body{{font-family:system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem}}
button{{background:#b91c1c;color:#fff;border:0;border-radius:.5rem;padding:.8rem 1.4rem;font-size:1.1rem}}</style>
</head><body><h1>{title}</h1><p>{body}</p>{form}</body></html>"""


def _page(title: str, body: str, form: str = "", code: int = 200) -> HTMLResponse:
    return HTMLResponse(_LINK_PAGE.format(title=html.escape(title), body=html.escape(body), form=form),
                        status_code=code, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/kill-switch/link/{token}", include_in_schema=False)
async def kill_link_page(token: str, db: AsyncSession = Depends(get_db)):
    from mmn.i18n import t

    lang = (await get_setting(db, "general")).get("default_language") or "en"
    if passkeys.check_killswitch_link(token) is None:
        return _page(t(lang, "security.link.invalid_title"), t(lang, "security.link.invalid_body"), code=404)
    form = f'<form method="post"><button type="submit">{html.escape(t(lang, "security.link.button"))}</button></form>'
    return _page(t(lang, "security.link.title"), t(lang, "security.link.body"), form)


@router.post("/kill-switch/link/{token}", include_in_schema=False)
async def kill_link(token: str, request: Request, db: AsyncSession = Depends(get_db)):
    """No login: a valid link only ever turns the kill switch on."""
    from mmn.i18n import t

    lang = (await get_setting(db, "general")).get("default_language") or "en"
    ref = passkeys.check_killswitch_link(token)
    if ref is None:
        return _page(t(lang, "security.link.invalid_title"), t(lang, "security.link.invalid_body"), code=404)
    await switch_on(db, "mail link", f"'This wasn't me' link (approval {ref})")
    await audit(db, "security.kill_switch.on", source="mail", target=ref, ip=client_ip(request), via="link")
    await passkeys.alert(db, "killswitch.on_link", ref=ref, ip=client_ip(request) or "-")
    await db.commit()
    events.publish("gateway.paused", {"paused": True})
    return _page(t(lang, "security.link.done_title"), t(lang, "security.link.done_body"))


# ------------------------------------------------------------------ AI connections: JIT unlocking
# Lock reasons that a normal unlock never lifts (see clear_lock).
STICKY_LOCKS = frozenset({"honeytoken", "refresh_reuse"})

def _locked(t: ApiToken, now: datetime) -> bool:
    return bool(t.locked_reason) or t.unlocked_until is None or t.unlocked_until < now


def _connection_out(t: ApiToken, now: datetime) -> dict[str, Any]:
    return {"token_id": t.id, "name": t.name, "kind": t.kind, "username": t.user.username,
            "client": (t.last_client or {}).get("name") or None, "last_used_at": t.last_used_at,
            "locked": _locked(t, now), "unlocked_until": t.unlocked_until, "locked_reason": t.locked_reason,
            "locked_at": t.locked_at, "read_while_locked": t.read_while_locked,
            "commands_until": t.commands_until if t.commands_until and t.commands_until > now and not _locked(t, now)
            else None, "commands_customers": t.commands_customers}


@router.get("/ai-connections")
async def ai_connections(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    now = datetime.now(UTC)
    rows = (await db.execute(select(ApiToken).where(ApiToken.revoked.is_(False)).order_by(ApiToken.created_at.desc())
                             .limit(500))).scalars()
    return [_connection_out(t, now) for t in rows if not (t.expires_at and t.expires_at < now)]


class UnlockIn(BaseModel):
    token_ids: list[str] | Literal["all"]
    hours: int | None = Field(default=None, ge=1, le=24)  # never more than unlock_max_hours (1-24)
    # A period of the admin's own choice (wins over hours): from 5 minutes up to unlock_max_hours.
    minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    # Work session ("allow_commands", the v0.34.1 name): the protected actions follow the policy without a passkey per
    # call (see floor.commands_allowed), for at most commands_minutes (capped by security.commands_max_minutes and
    # the unlock; by default the whole unlock), on these customers (None = all).
    allow_commands: bool = False
    commands_minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    command_customers: list[str] | None = Field(default=None, max_length=500)


@router.post("/ai-connections/unlock", dependencies=[Depends(require_stepup("ai.unlock"))])
async def unlock_connections(body: UnlockIn, request: Request, db: AsyncSession = Depends(get_db),
                             admin: User = Depends(require_admin)):
    cfg = await passkeys.security_settings(db)
    max_minutes = min(int(cfg.get("unlock_max_hours") or 24), 24) * 60
    minutes = body.minutes or (body.hours or int(cfg.get("unlock_default_hours") or 4)) * 60
    minutes = min(minutes, max_minutes)
    hours = round(minutes / 60, 2)
    now = datetime.now(UTC)
    until = now + timedelta(minutes=minutes)
    commands_until, commands_customers = None, None
    if body.allow_commands:
        cmax = max(5, min(int(cfg.get("commands_max_minutes") or 1440), 1440))
        commands_until = min(until, now + timedelta(minutes=min(body.commands_minutes or cmax, cmax)))
        if body.command_customers is not None:
            from mmn.models import Environment

            wanted = sorted(set(body.command_customers))
            known = set((await db.execute(select(Environment.id).where(Environment.id.in_(wanted)))).scalars())
            if not wanted or known != set(wanted):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="unknown_customer")
            commands_customers = wanted
    q = select(ApiToken).where(ApiToken.revoked.is_(False))
    if body.token_ids != "all":
        q = q.where(ApiToken.id.in_(body.token_ids[:200]))
    toks = list((await db.execute(q)).scalars())
    # A lock because the connection touched a decoy or an old refresh token came back means it is compromised:
    # an unlock (also "all") leaves those alone; only the explicit clear-lock below lifts them.
    done = [t for t in toks if t.locked_reason not in STICKY_LOCKS]
    kept = [t for t in toks if t.locked_reason in STICKY_LOCKS]
    for t in done:
        t.unlocked_until, t.locked_reason, t.locked_at = until, None, None
        t.commands_until, t.commands_customers = commands_until, commands_customers
    await audit(db, "security.ai.unlock", user=admin, ip=client_ip(request), hours=hours, minutes=minutes,
                commands_until=commands_until.isoformat() if commands_until else None,
                command_customers=commands_customers,
                tokens=[t.name for t in done][:50], still_locked=[t.name for t in kept][:50] or None)
    await db.commit()
    events.publish("security.changed", {})
    return {"unlocked_until": until, "commands_until": commands_until, "count": len(done),
            "still_locked": [{"token_id": t.id, "name": t.name, "locked_reason": t.locked_reason} for t in kept]}


@router.post("/ai-connections/{tid}/clear-lock", dependencies=[Depends(require_stepup("ai.clear_lock"))])
async def clear_lock(tid: str, request: Request, db: AsyncSession = Depends(get_db),
                     admin: User = Depends(require_admin)):
    """Lift any lock of one AI connection, also a honeytoken or refresh-reuse lock, signed by an approver. The
    connection stays locked in strict mode until it is unlocked as usual; a revoked token stays revoked."""
    t = await db.get(ApiToken, tid)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    reason = t.locked_reason
    t.locked_reason, t.locked_at, t.unlocked_until = None, None, None
    t.commands_until, t.commands_customers = None, None
    await audit(db, "security.ai.clear_lock", user=admin, target=t.name, ip=client_ip(request), reason=reason)
    await db.commit()
    events.publish("security.changed", {})
    return _connection_out(t, datetime.now(UTC))


@router.post("/ai-connections/{tid}/lock")
async def lock_connection(tid: str, request: Request, db: AsyncSession = Depends(get_db),
                          admin: User = Depends(require_admin)):
    t = await db.get(ApiToken, tid)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    now = datetime.now(UTC)
    t.unlocked_until, t.locked_reason, t.locked_at = None, "manual", now
    t.commands_until, t.commands_customers = None, None
    await audit(db, "security.ai.lock", user=admin, target=t.name, ip=client_ip(request))
    await db.commit()
    events.publish("security.changed", {})
    return _connection_out(t, now)


class ReadWhileLockedIn(BaseModel):
    enabled: bool


@router.put("/ai-connections/{tid}/read-while-locked",
            dependencies=[Depends(require_stepup("ai.read_while_locked"))])
async def read_while_locked(tid: str, body: ReadWhileLockedIn, request: Request, db: AsyncSession = Depends(get_db),
                            admin: User = Depends(require_admin)):
    t = await db.get(ApiToken, tid)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    t.read_while_locked = body.enabled
    await audit(db, "security.ai.read_while_locked", user=admin, target=t.name, ip=client_ip(request),
                enabled=body.enabled)
    await db.commit()
    return _connection_out(t, datetime.now(UTC))


# ------------------------------------------------------------------ settings and the registration window
SETTINGS_FIELDS = ("hardware_approvers_only", "mcp_allowed_networks", "cimd_allowed_hosts", "limits",
                   "unlock_default_hours", "unlock_max_hours", "commands_max_minutes", "session_keep", "stepup_grace_minutes",
                   "resume_delay_minutes",
                   "passkeys_required_for_admins", "admin_session_hours", "registration_open_until")


@router.get("/settings")
async def get_security_settings(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    cfg = await passkeys.security_settings(db)
    return {k: cfg.get(k) for k in SETTINGS_FIELDS}


class SecuritySettingsIn(BaseModel):
    hardware_approvers_only: bool = False
    mcp_allowed_networks: list[str] = Field(default_factory=list, max_length=100)
    cimd_allowed_hosts: list[str] = Field(default_factory=lambda: ["claude.ai", "claude.com"], max_length=50)
    limits: dict[str, int] = Field(default_factory=dict)
    unlock_default_hours: int = Field(24, ge=1, le=24)
    unlock_max_hours: int = Field(24, ge=1, le=24)
    commands_max_minutes: int = Field(1440, ge=5, le=24 * 60)
    session_keep: list[Literal["vault", "doors", "m365", "automation", "stackpilot"]] = Field(default_factory=list)
    stepup_grace_minutes: int = Field(1440, ge=0, le=24 * 60)
    resume_delay_minutes: int = Field(10, ge=1, le=24 * 60)

    @field_validator("mcp_allowed_networks")
    @classmethod
    def _networks(cls, v: list[str]) -> list[str]:
        try:
            return [str(ipaddress.ip_network(x.strip(), strict=False)) for x in v if x.strip()]
        except ValueError as e:
            raise ValueError(f"invalid network: {e}") from e

    @field_validator("cimd_allowed_hosts")
    @classmethod
    def _hosts(cls, v: list[str]) -> list[str]:
        return [x.strip().lower() for x in v if x.strip()][:50]

    @field_validator("limits")
    @classmethod
    def _limits(cls, v: dict[str, int]) -> dict[str, int]:
        allowed = {"read_per_min", "write_per_hour", "vault_per_hour", "rejects_per_hour"}
        if set(v) - allowed:
            raise ValueError(f"unknown limit: {', '.join(sorted(set(v) - allowed))}")
        if any(n < 1 or n > 100_000 for n in v.values()):
            raise ValueError("limits are between 1 and 100000")
        return v


@router.put("/settings", dependencies=[Depends(require_stepup("security.settings"))])
async def put_security_settings(body: SecuritySettingsIn, request: Request, db: AsyncSession = Depends(get_db),
                                admin: User = Depends(require_admin)):
    """``passkeys_required_for_admins`` is not here on purpose: only the CLI on the server turns it off."""
    data = body.model_dump()
    data["unlock_default_hours"] = min(data["unlock_default_hours"], data["unlock_max_hours"])
    if data["hardware_approvers_only"]:
        approvers = list((await db.execute(select(WebAuthnCredential).where(
            WebAuthnCredential.is_approver.is_(True)))).scalars())
        if approvers and all(c.backup_eligible for c in approvers):
            # Nobody could sign any more: only the CLI on the server would get the app back.
            raise HTTPException(status.HTTP_409_CONFLICT, detail="no_hardware_approver")
    limits = {**(await passkeys.security_settings(db)).get("limits", {}), **data.pop("limits")}
    cfg = await set_setting(db, "security", {**data, "limits": limits})
    await audit(db, "security.settings", user=admin, ip=client_ip(request), **{k: cfg.get(k) for k in data})
    await db.commit()
    return {k: cfg.get(k) for k in SETTINGS_FIELDS}


@router.post("/registration-window", dependencies=[Depends(require_stepup("oauth.registration"))])
async def registration_window(request: Request, db: AsyncSession = Depends(get_db),
                              admin: User = Depends(require_admin)):
    until = datetime.now(UTC) + timedelta(minutes=10)
    await set_setting(db, "security", {"registration_open_until": until.isoformat()})
    await audit(db, "security.registration_window", user=admin, ip=client_ip(request), open_until=until.isoformat())
    await db.commit()
    return {"open_until": until}
