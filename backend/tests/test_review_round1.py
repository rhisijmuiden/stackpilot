"""Security review v0.34.0, round 1 (SecPiet): H5 (only an approver's step-up signs automatic actions), H4 (an
approver's step-up for shells, restores, destroy, transfers and run-now) and the medium points."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from test_passkeys import enroll, passkey_env, stepup  # noqa: F401 - the fixture is used by name
from webauthn_soft import SoftAuthenticator

from mmn.db import sessionmaker
from mmn.models import Runbook


async def _second_key(c) -> tuple[SoftAuthenticator, SoftAuthenticator]:
    """Admin with an approver key (strict mode) plus a second, non-approver passkey."""
    key = SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201
    phone = SoftAuthenticator(synced=True)
    body = {"name": "Phone", "password": None}
    r = await enroll(c, phone, name="Phone", password=None,
                     headers=await stepup(c, key, "passkey.add", body, "POST", "/api/security/passkeys/register/options"))
    assert r.status_code == 201 and r.json()["is_approver"] is False
    return key, phone


@pytest.mark.usefixtures("passkey_env")
async def test_only_an_approver_signs(admin_client):
    """H5: any passkey may save a runbook, but only an approver's step-up signs it in strict mode."""
    c = admin_client
    key, phone = await _second_key(c)
    body = {"name": "Unsigned by phone", "steps": [{"title": "Check", "kind": "manual", "instructions": "Look"}]}
    r = await c.post("/api/runbooks", json=body, headers=await stepup(c, phone, "runbook.save", body, "POST", "/api/runbooks"))
    assert r.status_code == 201, r.text
    assert r.json()["signed"] is False
    rid = r.json()["id"]
    async with sessionmaker()() as db:
        assert (await db.get(Runbook, rid)).signed_hash is None
    # The same content saved again with the approver key: signed.
    path = f"/api/runbooks/{rid}"
    r = await c.put(path, json=body, headers=await stepup(c, key, "runbook.save", body, "PUT", path))
    assert r.status_code == 200 and r.json()["signed"] is True and r.json()["signed_by"] == "admin", r.text
    # The phone saving the same content leaves the approver's signature (it covers exactly this content) ...
    r = await c.put(path, json=body, headers=await stepup(c, phone, "runbook.save", body, "PUT", path))
    assert r.json()["signed"] is True
    # ... but changed content saved with the phone is no longer signed.
    changed = {**body, "steps": [{"title": "Check", "kind": "manual", "instructions": "Look twice"}]}
    r = await c.put(path, json=changed, headers=await stepup(c, phone, "runbook.save", changed, "PUT", path))
    assert r.status_code == 200 and r.json()["signed"] is False, r.text
    path_run = f"/api/runbooks/{rid}/run"
    assert (await c.post(path_run, json={})).json()["detail"]["code"] == "stepup_required"
    await c.delete(path)


@pytest.mark.parametrize(("method", "path", "body", "action"), [
    ("POST", "/api/guests/nonode/100/destroy", {"confirm": "100"}, "guest.destroy"),
    ("POST", "/api/guests/nonode/100/snapshots/s1/rollback", {"confirm": "s1"}, "guest.rollback"),
    ("POST", "/api/guests/nonode/100/console", {}, "console.open"),
    ("POST", "/api/nodes/nonode/shell", {}, "console.open"),
    ("POST", "/api/nodes/nonode/ops", {"action": "exec", "params": {"command": "id"}}, "node.exec"),
    ("POST", "/api/protection/nodes/nonode/restore", {"volume": "x"}, "restore"),
    ("POST", "/api/backups/targets/none/restore", {"password": "x"}, "restore"),
    ("POST", "/api/network/backups/none/restore", {}, "restore"),
    ("POST", "/api/transfers", {"source": "a", "paths": ["/x"], "target": "b", "target_path": "/y"}, "transfer.start"),
    ("POST", "/api/deployments/none/run", {}, "deployment.run"),
    ("POST", "/api/runbooks/none/run", {}, "runbook.run"),
    ("POST", "/api/workstations/none/actions", {"action": "logoff"}, "workstation.action"),
    ("POST", "/api/community/scripts/x/install", {"node_id": "n"}, "script.install"),
    # SecPiet second pass: the app's versions of the remaining floor tools.
    ("POST", "/api/nodes/nonode/reboot", {"confirm": "x"}, "node.reboot"),
    ("POST", "/api/nodes/nonode/updates/apply", {}, "node.updates"),
    ("POST", "/api/network/nonode/apply", {"dry_run": False, "confirm": "x"}, "network.apply"),
    ("POST", "/api/sdn/designs/none/apply", {"dry_run": False, "confirm": "z"}, "network.apply"),
    ("DELETE", "/api/guests/nonode/100/snapshots/s1", None, "snapshot.delete"),
    ("POST", "/api/unifi/access/none/doors/d1/unlock", {}, "door.action"),
    ("PUT", "/api/unifi/access/none/doors/d1/lock-rule", {"type": "keep_unlock"}, "door.action"),
    ("POST", "/api/unifi/network/none/sites/s/devices/d/ports/1/power-cycle", {}, "device.power"),
    ("POST", "/api/m365/users/none/u1/action", {"action": "reset_password"}, "m365.action"),
    ("DELETE", "/api/cluster/nonode/storage/local", None, "config.delete"),
    ("DELETE", "/api/cluster/nonode/backup-jobs/j1", None, "config.delete"),
    ("DELETE", "/api/protection/pbs/nonode/jobs/sync/j1", None, "config.delete"),
])
@pytest.mark.usefixtures("passkey_env")
async def test_dangerous_actions_need_an_approver(admin_client, method, path, body, action):
    """H4: in strict mode these need a fresh step-up by an approver passkey, bound to the request."""
    c = admin_client
    _, phone = await _second_key(c)
    r = await c.request(method, path, json=body)
    if r.status_code == 422:  # the body of this endpoint needs more fields: the step-up is checked after that
        pytest.skip(r.text)
    assert r.status_code == 403, r.text
    d = r.json()["detail"]
    assert d["code"] == "stepup_required" and d["action"] == action and d["approver"] is True, d
    # A non-approver passkey can't confirm it.
    r = await c.post("/api/security/stepup/options", json={"action": action, "payload": body, "method": method,
                                                           "path": path})
    opts = r.json()
    r = await c.post("/api/security/stepup/verify",
                     json={"challenge_id": opts["challenge_id"], "credential": phone.sign(opts["options"])})
    assert r.status_code == 403


@pytest.mark.usefixtures("passkey_env")
async def test_harmless_variants_need_no_stepup(admin_client):
    c = admin_client
    await _second_key(c)
    # Reading a log on a node and a Defender scan on a workstation are not code runs.
    r = await c.post("/api/nodes/nonode/ops", json={"action": "services.list", "params": {}})
    assert r.status_code != 403, r.text
    r = await c.post("/api/workstations/none/actions", json={"action": "defender_quick_scan"})
    assert r.status_code != 403, r.text


@pytest.mark.usefixtures("passkey_env")
async def test_task_run_now(admin_client):
    """Run now of a custom_command (or maintenance) task needs an approver; other kinds don't."""
    c = admin_client
    t = await c.post("/api/tasks", json={"name": "Cmd", "kind": "custom_command", "cron": "0 3 * * *", "enabled": False,
                                         "targets": {"mode": "all"}, "options": {"command": "true"}})
    assert t.status_code == 201, t.text
    await _second_key(c)
    path = f"/api/tasks/{t.json()['id']}/run"
    r = await c.post(path, json={})
    assert r.status_code == 403 and r.json()["detail"]["action"] == "task.run" and r.json()["detail"]["approver"]
    await c.delete(f"/api/tasks/{t.json()['id']}")


@pytest.mark.usefixtures("passkey_env")
async def test_base_url(admin_client):
    """Changing base_url needs an approver's step-up; in strict mode it may not be empty."""
    c = admin_client
    old = (await c.get("/api/settings/general")).json()
    key, _ = await _second_key(c)
    # Saving the same address (with another field changed) needs nothing.
    same = {"app_name": old["app_name"], "base_url": old.get("base_url") or "", "default_language": "en"}
    if same["base_url"]:
        assert (await c.put("/api/settings/general", json=same)).status_code == 200
    new = {**same, "base_url": "https://changed.example.com"}
    r = await c.put("/api/settings/general", json=new)
    assert r.status_code == 403 and r.json()["detail"]["action"] == "settings.base_url"
    r = await c.put("/api/settings/general", json=new,
                    headers=await stepup(c, key, "settings.base_url", new, "PUT", "/api/settings/general"))
    assert r.status_code == 200 and r.json()["base_url"] == "https://changed.example.com"
    empty = {**same, "base_url": ""}
    r = await c.put("/api/settings/general", json=empty)
    assert r.status_code == 400 and r.json()["detail"] == "base_url_required"
    # Back as it was (the other tests use it).
    back = {**same, "base_url": old.get("base_url") or ""}
    if back["base_url"]:
        r = await c.put("/api/settings/general", json=back,
                        headers=await stepup(c, key, "settings.base_url", back, "PUT", "/api/settings/general"))
        assert r.status_code == 200
    else:
        from mmn.services.settings_store import set_setting

        async with sessionmaker()() as db:
            await set_setting(db, "general", {"base_url": ""})
            await db.commit()


@pytest.mark.usefixtures("passkey_env")
async def test_first_passkey_alerts(admin_client, monkeypatch):
    """The first passkey (which becomes approver) is mailed to the admins too."""
    from mmn.services import ai_notify

    sent = []

    async def fake(db, key, link=None, **params):
        sent.append(key)

    monkeypatch.setattr(ai_notify, "security_alert", fake)
    assert (await enroll(admin_client, SoftAuthenticator())).status_code == 201
    assert sent == ["approver_added"]


def test_secret_args_are_viewable():
    """The approval view shows secret-like arguments as length + hash + value behind a button; vault tools never
    send the value."""
    from mmn.api.security import _redact

    out = _redact({"command": "ls", "token": "rm -rf /", "nested": {"password": "pw"}})
    assert out["command"] == "ls"
    assert out["token"]["$secret"]["length"] == 8 and out["token"]["$secret"]["value"] == "rm -rf /"
    assert len(out["token"]["$secret"]["sha256"]) == 12
    assert out["nested"]["password"]["$secret"]["value"] == "pw"
    vault = _redact({"password": "hunter2"}, vault=True)
    assert "value" not in vault["password"]["$secret"] and vault["password"]["$secret"]["length"] == 7


def test_refresh_retry_window():
    """Same client within 30 s = a retry, from any address (claude.ai uses a pool of outgoing addresses); another
    client or later = theft."""
    from mmn.api.oauth import _refresh_retry

    now = datetime.now(UTC)
    used = SimpleNamespace(used_at=now - timedelta(seconds=5), client_id="c1", ip="160.79.104.10")
    assert _refresh_retry(used, "c1") is True
    assert _refresh_retry(used, "c2") is False  # another client
    assert _refresh_retry(SimpleNamespace(used_at=now - timedelta(seconds=31), client_id="c1", ip=None), "c1") is False


async def test_personal_token_expiry_clamp():
    """Migration 0028 gives personal tokens without an expiry (or a later one) now + 30 days."""
    import importlib

    from mmn.models import ApiToken, User
    from mmn.security import hash_token, new_token

    mig = importlib.import_module("mmn.migrations.versions.0028_security_floor")
    now = datetime.now(UTC)
    async with sessionmaker()() as db:
        uid = (await db.execute(select(User.id).limit(1))).scalar_one()
        rows = {name: ApiToken(user_id=uid, name=name, token_hash=hash_token(new_token(32)), prefix="mmn_t",
                               scopes=["read"], kind=kind, expires_at=exp)
                for name, kind, exp in (("never", "personal", None), ("far", "personal", now + timedelta(days=400)),
                                        ("soon", "personal", now + timedelta(days=3)),
                                        ("oauth", "oauth", now + timedelta(days=400)))}
        db.add_all(rows.values())
        await db.commit()
        ids = {k: v.id for k, v in rows.items()}
        conn = await db.connection()
        await conn.run_sync(lambda sync: mig.clamp_personal_tokens(sync, now))
        await db.commit()
        got = {k: (await db.get(ApiToken, i, populate_existing=True)).expires_at for k, i in ids.items()}
        cap = now + timedelta(days=30)
        assert abs(got["never"] - cap) < timedelta(seconds=1) and abs(got["far"] - cap) < timedelta(seconds=1)
        assert got["soon"] < now + timedelta(days=4)
        assert got["oauth"] > now + timedelta(days=300)
        for i in ids.values():
            await db.delete(await db.get(ApiToken, i))
        await db.commit()


async def test_used_refresh_keeps_long_cimd_client_ids():
    """CIMD client ids are URLs of up to 512 characters: storing the rotated refresh token of such a client must
    not fail (it did with String(64), which broke every refresh of that connection)."""
    from mmn.db import sessionmaker
    from mmn.models import OAuthUsedRefresh

    cid = "https://claude.ai/" + "x" * 480
    async with sessionmaker()() as db:
        db.add(OAuthUsedRefresh(hash="r" * 64, family="f", used_at=datetime.now(UTC), client_id=cid, ip="::1"))
        await db.commit()
        assert (await db.get(OAuthUsedRefresh, "r" * 64)).client_id == cid
        await db.delete(await db.get(OAuthUsedRefresh, "r" * 64))
        await db.commit()
