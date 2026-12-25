"""Security phase 1: passkeys, sign-in, enrollment mode, recovery codes, step-up and the CLI."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime

import httpx
import pytest
from conftest import ADMIN, csrf
from sqlalchemy import delete, select
from webauthn_soft import SoftAuthenticator

from mmn.db import sessionmaker
from mmn.models import ApiToken, RecoveryCode, User, UserSession, WebAuthnChallenge, WebAuthnCredential
from mmn.security import hash_token, new_token
from mmn.services.floor import reset_strict_cache
from mmn.services.settings_store import set_setting


async def set_security(**values) -> None:
    async with sessionmaker()() as db:
        await set_setting(db, "security", values)
        await db.commit()


@pytest.fixture
async def passkey_env():
    """Each passkey test starts without passkeys and leaves none behind: an approver passkey puts the whole app in
    strict mode, which the other tests don't expect."""
    from mmn.services import passkeys

    async def clean():
        async with sessionmaker()() as db:
            for model in (WebAuthnCredential, RecoveryCode, WebAuthnChallenge):
                await db.execute(delete(model))
            await passkeys.switch_off(db)
            await set_setting(db, "security", {"passkeys_required_for_admins": False, "hardware_approvers_only": False,
                                               "resume_delay_minutes": 10, "stepup_grace_minutes": 0})
            await db.commit()
        reset_strict_cache()

    await clean()
    yield
    await clean()


async def enroll(c: httpx.AsyncClient, auth: SoftAuthenticator, *, name: str = "YubiKey", approver: bool = False,
                 password: str | None = ADMIN["password"], headers: dict | None = None) -> httpx.Response:
    r = await c.post("/api/security/passkeys/register/options", json={"name": name, "password": password},
                     headers=headers or {})
    assert r.status_code == 200, r.text
    opts = r.json()
    body = {"challenge_id": opts["challenge_id"], "credential": auth.register(opts["options"]), "approver": approver}
    return await c.post("/api/security/passkeys/register/verify", json=body)


async def stepup(c: httpx.AsyncClient, auth: SoftAuthenticator, action: str, payload, method: str,
                 path: str) -> dict[str, str]:
    """A step-up token for exactly one request: action, method, path and body."""
    r = await c.post("/api/security/stepup/options",
                     json={"action": action, "payload": payload, "method": method, "path": path})
    assert r.status_code == 200, r.text
    opts = r.json()
    r = await c.post("/api/security/stepup/verify",
                     json={"challenge_id": opts["challenge_id"], "credential": auth.sign(opts["options"])})
    assert r.status_code == 200, r.text
    return {"x-stackpilot-stepup": r.json()["stepup_token"]}


def new_client(c: httpx.AsyncClient) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=c._transport, base_url="http://testserver")


async def passkey_login(c: httpx.AsyncClient, auth: SoftAuthenticator) -> httpx.Response:
    r = await c.post("/api/auth/login", json={"username": ADMIN["username"], "password": ADMIN["password"]})
    assert r.status_code == 200 and r.json()["mfa_required"] is True, r.text
    opts = r.json()
    r = await c.post("/api/auth/login/passkey",
                     json={"challenge_id": opts["challenge_id"], "credential": auth.sign(opts["options"])})
    c.headers.update(csrf(c))
    return r


async def test_first_passkey_and_login(admin_client, passkey_env):
    c, key = admin_client, SoftAuthenticator()
    st = (await c.get("/api/security/status")).json()
    assert st["strict"] is False and st["has_passkey"] is False and st["approver_count"] == 0

    # The first passkey needs the password again, and becomes approver by itself.
    r = await c.post("/api/security/passkeys/register/options", json={"name": "x", "password": "wrong password!"})
    assert r.status_code == 403
    r = await enroll(c, key)
    assert r.status_code == 201, r.text
    assert r.json()["is_approver"] is True and r.json()["backup_eligible"] is False
    st = (await c.get("/api/security/status")).json()
    assert st["strict"] is True and st["has_passkey"] is True and st["approver_count"] == 1
    assert [p["name"] for p in (await c.get("/api/security/passkeys")).json()] == ["YubiKey"]

    async with new_client(c) as n:
        # Password alone gives no session.
        r = await n.post("/api/auth/login", json={"username": ADMIN["username"], "password": ADMIN["password"]})
        assert r.json()["mfa_required"] is True
        assert (await n.get("/api/auth/me")).status_code == 401
        # A passkey of somebody else (or a wrong signature) is refused.
        other = SoftAuthenticator()
        other.credential_id = key.credential_id
        bad = await n.post("/api/auth/login/passkey", json={"challenge_id": r.json()["challenge_id"],
                                                             "credential": other.sign(r.json()["options"])})
        assert bad.status_code == 403
        r = await passkey_login(n, key)
        assert r.status_code == 200, r.text
        assert (await n.get("/api/auth/me")).json()["username"] == ADMIN["username"]
        async with sessionmaker()() as db:
            sessions = (await db.execute(select(UserSession).where(UserSession.passkey_verified.is_(True)))).scalars()
            s = list(sessions)[-1]
            assert s.absolute_expires_at is not None and s.remember is False
            assert (s.absolute_expires_at - datetime.now(UTC)).total_seconds() <= 24 * 3600 + 5

    # Passwordless sign-in with the discoverable passkey.
    async with new_client(c) as n:
        opts = (await n.post("/api/auth/passkey/options")).json()
        assert "allowCredentials" not in opts["options"] or not opts["options"]["allowCredentials"]
        r = await n.post("/api/auth/passkey/login",
                         json={"challenge_id": opts["challenge_id"], "credential": key.sign(opts["options"])})
        assert r.status_code == 200, r.text
        # A challenge is single use.
        r = await n.post("/api/auth/passkey/login",
                         json={"challenge_id": opts["challenge_id"], "credential": key.sign(opts["options"])})
        assert r.status_code == 403


async def test_enrollment_mode(admin_client, passkey_env):
    await set_security(passkeys_required_for_admins=True)
    async with new_client(admin_client) as n:
        r = await n.post("/api/auth/login", json={"username": ADMIN["username"], "password": ADMIN["password"]})
        assert r.status_code == 200 and r.json()["username"] == ADMIN["username"]
        n.headers.update(csrf(n))
        r = await n.get("/api/customers")
        assert r.status_code == 403 and r.json()["detail"] == "passkey_enrollment_required"
        assert (await n.get("/api/gateway/overview")).status_code == 403
        st = (await n.get("/api/security/status")).json()
        assert st["enrollment_only"] is True
        r = await enroll(n, SoftAuthenticator())
        assert r.status_code == 201
        # Right after the first passkey: recovery codes without a step-up, then the app is open.
        codes = (await n.post("/api/security/recovery-codes")).json()["codes"]
        assert len(codes) == 10 and all(len(x) == 14 and x.count("-") == 2 for x in codes)
        assert (await n.get("/api/customers")).status_code == 200
        assert (await n.get("/api/security/status")).json()["enrollment_only"] is False
        # A second set needs a step-up.
        r = await n.post("/api/security/recovery-codes")
        assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"


async def test_recovery_code_login(admin_client, passkey_env):
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201
    codes = (await c.post("/api/security/recovery-codes")).json()["codes"]
    async with new_client(c) as n:
        body = {"username": ADMIN["username"], "password": ADMIN["password"], "code": "aaaa-bbbb-cccc"}
        r = await n.post("/api/auth/login/recovery", json=body)
        assert r.status_code == 401 and r.json()["detail"] == "invalid_recovery_code"
        r = await n.post("/api/auth/login/recovery", json={**body, "code": codes[3].upper().replace("-", " ")})
        assert r.status_code == 200, r.text
        n.headers.update(csrf(n))
        # Enrollment mode: only a new passkey.
        assert (await n.get("/api/customers")).status_code == 403
        st = (await n.get("/api/security/status")).json()
        assert st["enrollment_only"] is True and st["recovery_codes_left"] == 9
        new_key = SoftAuthenticator()
        r = await enroll(n, new_key, name="New key", password=None)
        assert r.status_code == 201 and r.json()["is_approver"] is False
        assert (await n.get("/api/customers")).status_code == 200
    async with new_client(c) as n:
        # Each code works once.
        r = await n.post("/api/auth/login/recovery", json={**body, "code": codes[3]})
        assert r.status_code == 401
    async with sessionmaker()() as db:
        from mmn.models import AuditLog

        rows = (await db.execute(select(AuditLog).where(AuditLog.action == "auth.login.recovery",
                                                        AuditLog.success.is_(True)))).scalars().all()
        assert rows


async def test_stepup(admin_client, passkey_env):
    c, key = admin_client, SoftAuthenticator()
    body = {"username": "stepup-user", "password": "a long password 123", "role": "viewer"}
    assert (await enroll(c, key)).status_code == 201

    r = await c.post("/api/users", json=body)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "stepup_required" and r.json()["detail"]["action"] == "user.create"

    # A step-up for another body (or another action) does not fit.
    h = await stepup(c, key, "user.create", {**body, "role": "admin"}, "POST", "/api/users")
    assert (await c.post("/api/users", json=body, headers=h)).status_code == 403
    h = await stepup(c, key, "user.delete", body, "POST", "/api/users")
    assert (await c.post("/api/users", json=body, headers=h)).status_code == 403

    h = await stepup(c, key, "user.create", body, "PUT", "/api/users")  # another method does not fit
    assert (await c.post("/api/users", json=body, headers=h)).status_code == 403
    h = await stepup(c, key, "user.create", body, "POST", "/api/users")
    r = await c.post("/api/users", json=body, headers=h)
    assert r.status_code == 201, r.text
    # Single use.
    r = await c.post("/api/users", json={**body, "username": "stepup-user2"}, headers=h)
    assert r.status_code == 403

    # Bodyless requests hash as {}, bound to their path: a token for another user's DELETE does not fit, and a
    # refused request does not use up the token it carried.
    users = (await c.get("/api/users")).json()
    uid = next(u["id"] for u in users if u["username"] == "stepup-user")
    r = await c.delete(f"/api/users/{uid}")
    d = r.json()["detail"]
    assert r.status_code == 403 and d["payload"] == {} and d["method"] == "DELETE" and d["path"] == f"/api/users/{uid}"
    h = await stepup(c, key, "user.delete", {}, d["method"], d["path"])
    other = next(u["id"] for u in users if u["username"] == "admin")
    r = await c.delete(f"/api/users/{other}", headers=h)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    assert (await c.delete(f"/api/users/{uid}", headers=h)).status_code == 204

    # read_while_locked on an AI connection: on needs a step-up, off does not.
    tok = (await c.post("/api/tokens", json={"name": "rwl", "scopes": ["read"]},
                        headers=await stepup(c, key, "token.create", {"name": "rwl", "scopes": ["read"]}, "POST",
                                             "/api/tokens"))).json()
    r = await c.patch(f"/api/tokens/{tok['id']}", json={"read_while_locked": True})
    assert r.status_code == 403 and r.json()["detail"]["action"] == "ai.read_while_locked"
    r = await c.patch(f"/api/tokens/{tok['id']}", json={"read_while_locked": True},
                      headers=await stepup(c, key, "ai.read_while_locked", {"read_while_locked": True}, "PATCH",
                                         f"/api/tokens/{tok['id']}"))
    assert r.status_code == 200 and r.json()["read_while_locked"] is True
    r = await c.patch(f"/api/tokens/{tok['id']}", json={"read_while_locked": False})
    assert r.status_code == 200 and r.json()["read_while_locked"] is False
    conns = (await c.get("/api/security/ai-connections")).json()
    assert any(x["token_id"] == tok["id"] and x["locked"] for x in conns)
    r = await c.post(f"/api/security/ai-connections/{tok['id']}/lock")
    assert r.json()["locked_reason"] == "manual"
    body = {"token_ids": [tok["id"]], "hours": 2}
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    assert r.status_code == 200 and r.json()["count"] == 1

    # A honeytoken (or refresh reuse) lock survives a normal unlock; only clear-lock (approver) lifts it.
    from mmn.models import ApiToken

    async with sessionmaker()() as db:
        t = await db.get(ApiToken, tok["id"])
        t.locked_reason, t.locked_at, t.unlocked_until = "honeytoken", datetime.now(UTC), None
        await db.commit()
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    assert r.status_code == 200 and r.json()["count"] == 0 and r.json()["still_locked"][0]["token_id"] == tok["id"]
    path = f"/api/security/ai-connections/{tok['id']}/clear-lock"
    r = await c.post(path, json={})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    r = await c.post(path, json={}, headers=await stepup(c, key, "ai.clear_lock", {}, "POST", path))
    assert r.status_code == 200 and r.json()["locked_reason"] is None and r.json()["locked"] is True
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    assert r.json()["count"] == 1

    # A period of one's own choice, in minutes, capped at unlock_max_hours.
    from datetime import timedelta

    for minutes, expect in ((90, 90), (12 * 60, 12 * 60)):
        body = {"token_ids": [tok["id"]], "minutes": minutes}
        r = await c.post("/api/security/ai-connections/unlock", json=body,
                         headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
        until = datetime.fromisoformat(r.json()["unlocked_until"])
        assert r.status_code == 200 and abs(until - datetime.now(UTC) - timedelta(minutes=expect)) < timedelta(minutes=1)
    # Work session: at most commands_max_minutes (720 by default) and never longer than the unlock itself.
    body = {"token_ids": [tok["id"]], "minutes": 60, "allow_commands": True, "commands_minutes": 240}
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    assert r.status_code == 200
    assert datetime.fromisoformat(r.json()["commands_until"]) <= datetime.fromisoformat(r.json()["unlocked_until"])
    conn = next(x for x in (await c.get("/api/security/ai-connections")).json() if x["token_id"] == tok["id"])
    assert conn["commands_until"] is not None and conn["commands_customers"] is None
    body = {"token_ids": [tok["id"]], "minutes": 600, "allow_commands": True}
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    cu = datetime.fromisoformat(r.json()["commands_until"])
    # By default the work session lasts the whole unlock (v0.34.2; it was capped at 120 minutes).
    assert abs(cu - datetime.now(UTC) - timedelta(minutes=600)) < timedelta(minutes=1)
    body = {"token_ids": [tok["id"]], "allow_commands": True, "command_customers": ["nope"]}
    r = await c.post("/api/security/ai-connections/unlock", json=body,
                     headers=await stepup(c, key, "ai.unlock", body, "POST", "/api/security/ai-connections/unlock"))
    assert r.status_code == 422
    r = await c.post(f"/api/security/ai-connections/{tok['id']}/lock")
    assert r.json()["commands_until"] is None
    body = {"token_ids": [tok["id"]], "minutes": 2}
    r = await c.post("/api/security/ai-connections/unlock", json=body)
    assert r.status_code in (403, 422)

    # The vault: a passkey replaces the password.
    r = await c.post("/api/vault/unlock", json={"password": ADMIN["password"]})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    h = await stepup(c, key, "vault.unlock", {}, "POST", "/api/vault/unlock")
    r = await c.post("/api/vault/unlock", json={}, headers=h)
    assert r.status_code == 200 and r.json()["unlocked"] is True


async def test_second_passkey_and_approvers(admin_client, passkey_env):
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201
    # Adding a passkey needs a step-up; an approver one a step-up by an approver.
    r = await c.post("/api/security/passkeys/register/options", json={"name": "Phone"})
    assert r.status_code == 403
    phone = SoftAuthenticator(synced=True)
    r = await enroll(c, phone, name="Phone", password=None,
                     headers=await stepup(c, key, "passkey.add", {"name": "Phone", "password": None}, "POST",
                                         "/api/security/passkeys/register/options"))
    assert r.status_code == 201 and r.json()["is_approver"] is False and r.json()["backup_eligible"] is True
    phone_id = r.json()["id"]

    # Approver-only actions refuse a non-approver passkey.
    r = await c.post("/api/security/stepup/options", json={"action": "killswitch.off", "payload": {}, "method": "POST",
                                                                   "path": "/api/security/kill-switch/off"})
    opts = r.json()
    assert [x["id"] for x in opts["options"]["allowCredentials"]] == [key.id]
    r = await c.post("/api/security/stepup/verify",
                     json={"challenge_id": opts["challenge_id"], "credential": phone.sign(opts["options"])})
    assert r.status_code == 403

    # hardware_approvers_only: a synced passkey can't become approver.
    await set_security(hardware_approvers_only=True)
    synced = SoftAuthenticator(synced=True)
    r = await c.post("/api/security/passkeys/register/options", json={"name": "Synced"},
                     headers=await stepup(c, key, "passkey.add", {"name": "Synced"}, "POST",
                                         "/api/security/passkeys/register/options"))
    opts = r.json()
    body = {"challenge_id": opts["challenge_id"], "credential": synced.register(opts["options"]), "approver": True}
    r = await c.post("/api/security/passkeys/register/verify", json=body,
                     headers=await stepup(c, key, "passkey.add_approver", body, "POST",
                                         "/api/security/passkeys/register/verify"))
    assert r.status_code == 409 and r.json()["detail"] == "hardware_required"

    # The last approver can't be removed; another passkey can.
    keys = {p["name"]: p["id"] for p in (await c.get("/api/security/passkeys")).json()}
    r = await c.delete(f"/api/security/passkeys/{keys['YubiKey']}",
                       headers=await stepup(c, key, "passkey.remove", {}, "DELETE",
                                            f"/api/security/passkeys/{keys['YubiKey']}"))
    assert r.status_code == 409
    r = await c.delete(f"/api/security/passkeys/{phone_id}",
                       headers=await stepup(c, key, "passkey.remove", {}, "DELETE", f"/api/security/passkeys/{phone_id}"))
    assert r.status_code == 204


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "mmn.cli", "security", *args], capture_output=True, text=True,
                          env=os.environ.copy(), check=False)


async def test_cli_reset_passkeys(admin_client, passkey_env):
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201
    r = _cli("list-passkeys", ADMIN["username"])
    assert r.returncode == 0 and "YubiKey" in r.stdout and "approver" in r.stdout
    r = _cli("status")
    assert r.returncode == 0 and "strict mode:        yes" in r.stdout
    r = _cli("reset-passkeys", ADMIN["username"])
    assert r.returncode == 0, r.stderr
    assert (await c.get("/api/auth/me")).status_code == 401  # signed out everywhere
    async with sessionmaker()() as db:
        assert not (await db.execute(select(WebAuthnCredential))).scalars().all()
    assert "strict mode:        no" in _cli("status").stdout
    r = _cli("recovery-codes", ADMIN["username"])
    assert r.returncode == 0 and len(r.stdout.split()) == 10
    assert _cli("reset-passkeys", "nobody").returncode == 1


async def test_strict_mode_needs_a_passkey_for_stepups(admin_client, passkey_env):
    """In strict mode an admin without a passkey (only possible when the CLI turned the enrollment requirement
    off) cannot do step-up actions with a password alone, e.g. sign a runbook."""
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201  # approver: strict mode
    body = {"username": "nokey-admin", "password": "a long password 456", "role": "admin"}
    assert (await c.post("/api/users", json=body,
                         headers=await stepup(c, key, "user.create", body, "POST", "/api/users"))).status_code == 201
    async with new_client(c) as other:
        r = await other.post("/api/auth/login", json={"username": body["username"], "password": body["password"]})
        assert r.status_code == 200, r.text
        other.headers.update(csrf(other))
        r = await other.post("/api/runbooks", json={"name": "x", "steps": []})
        assert r.status_code == 403 and r.json()["detail"]["code"] == "no_passkey"
    uid = next(u["id"] for u in (await c.get("/api/users")).json() if u["username"] == body["username"])
    path = f"/api/users/{uid}"
    assert (await c.delete(path, headers=await stepup(c, key, "user.delete", {}, "DELETE", path))).status_code == 204


async def test_read_while_locked_needs_an_approver(admin_client, passkey_env):
    """SecPiet review v0.34.0: PATCH /api/tokens/{id} {"read_while_locked": true} used the non-approver action
    "token.update", so in strict mode a viewer with only a password (or a synced, non-approver passkey) could let
    its locked AI connection read again. It is the same switch as /api/security/ai-connections/{id}/read-while-locked
    (approver)."""
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201  # approver: strict mode
    body = {"username": "viewer-rwl", "password": "a long password 789", "role": "viewer"}
    assert (await c.post("/api/users", json=body,
                         headers=await stepup(c, key, "user.create", body, "POST", "/api/users"))).status_code == 201
    async with new_client(c) as other:
        r = await other.post("/api/auth/login", json={"username": body["username"], "password": body["password"]})
        assert r.status_code == 200, r.text
        other.headers.update(csrf(other))
        # Making a token is approver-only in strict mode now (review round 1, H5): the viewer can't.
        r = await other.post("/api/tokens", json={"name": "viewer-ai", "scopes": ["read"]})
        assert r.status_code == 403 and r.json()["detail"]["code"] == "not_approver", r.text
        # A token it had from before strict mode.
        async with sessionmaker()() as db:
            v = (await db.execute(select(User).where(User.username == body["username"]))).scalar_one()
            tok = ApiToken(user_id=v.id, name="viewer-ai", token_hash=hash_token(new_token(32)), prefix="mmn_x",
                           scopes=["read"])
            db.add(tok)
            await db.commit()
            tid = tok.id
        r = await other.patch(f"/api/tokens/{tid}", json={"read_while_locked": True})
        assert r.status_code == 403 and r.json()["detail"]["code"] == "not_approver", r.text
        # Switching it off needs nothing.
        assert (await other.patch(f"/api/tokens/{tid}", json={"read_while_locked": False})).status_code == 200
    uid = next(u["id"] for u in (await c.get("/api/users")).json() if u["username"] == body["username"])
    path = f"/api/users/{uid}"
    assert (await c.delete(path, headers=await stepup(c, key, "user.delete", {}, "DELETE", path))).status_code == 204


async def test_stepup_grace_after_an_approver_passkey(admin_client, passkey_env):
    """v0.34.2: one approver passkey covers the session's next step-ups, except the security core."""
    c = admin_client
    key = SoftAuthenticator()
    await enroll(c, key, approver=True)
    await set_security(stepup_grace_minutes=60)
    body = {"token_ids": "all", "minutes": 60}
    path = "/api/security/ai-connections/unlock"
    # Before any step-up in this session: a passkey is asked.
    r = await c.post(path, json=body)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    r = await c.post(path, json=body, headers=await stepup(c, key, "ai.unlock", body, "POST", path))
    assert r.status_code == 200
    async with sessionmaker()() as db:
        sess = list((await db.execute(select(UserSession).where(UserSession.stepup_grace_until.is_not(None))))
                    .scalars())
        assert sess
    # Now: the security core still asks a passkey every time ...
    r = await c.post(path, json=body)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    r = await c.post("/api/security/kill-switch/off", json={})
    assert r.status_code in (403, 404, 409)
    if r.status_code == 403:
        assert r.json()["detail"]["code"] == "stepup_required"
    # ... routine work rides on the passkey: no stepup_required any more.
    r = await c.post("/api/nodes/nope/reboot", json={})
    assert not (r.status_code == 403 and isinstance(r.json().get("detail"), dict)
                and r.json()["detail"].get("code") == "stepup_required"), r.text
    # Grace off: back to a passkey per action.
    await set_security(stepup_grace_minutes=0)
    async with sessionmaker()() as db:
        for s in (await db.execute(select(UserSession))).scalars():
            s.stepup_grace_until = None
        await db.commit()
    r = await c.post("/api/nodes/nope/reboot", json={})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required", r.text
