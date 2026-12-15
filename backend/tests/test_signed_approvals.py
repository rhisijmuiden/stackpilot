"""Security phase 1: approvals signed with a passkey, verified again before they run, and the hard kill switch."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from test_passkeys import enroll, passkey_env, set_security, stepup  # noqa: F401 - the fixture is used by name
from webauthn_soft import SoftAuthenticator

from mmn.db import sessionmaker
from mmn.models import AiApproval
from mmn.security import encrypt_secret
from mmn.services import gateway, passkeys
from mmn.services.settings_store import set_setting

pytestmark = pytest.mark.usefixtures("passkey_env")


async def _approval(customer: dict, sla: str, *, later: bool = False) -> str:
    """A pending approval of Stackpilot itself (nightly), so it runs with the rights of the approving admin."""
    async with sessionmaker()() as db:
        a, _ = await gateway.create_system_approval(
            db, source="nightly", label="Nightly test", tool="update_customer",
            args={"customer": customer["name"], "sla": sla}, target=customer["name"],
            customers=[(customer["id"], customer["name"])], reason="test",
            run_after=datetime.now(UTC) + timedelta(hours=6) if later else None)
        await db.commit()
        return a.id


async def _sign(c, key: SoftAuthenticator, aid: str) -> dict:
    r = await c.post(f"/api/security/approvals/{aid}/options")
    assert r.status_code == 200, r.text
    opts = r.json()
    return {"challenge_id": opts["challenge_id"], "credential": key.sign(opts["options"])}


async def _status(aid: str) -> AiApproval:
    async with sessionmaker()() as db:
        return await db.get(AiApproval, aid)


async def test_signed_approval(admin_client):
    c, key = admin_client, SoftAuthenticator()
    cust = (await c.post("/api/customers", json={"name": "Signed Klant"})).json()

    # Before strict mode an approval needs no signature (bootstrap).
    aid = await _approval(cust, "bootstrap")
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json={"note": "ok"})
    assert r.status_code == 200, r.text
    assert (await gateway.wait_for(aid, 10)).status == "executed"

    assert (await enroll(c, key)).status_code == 201  # first passkey: approver, strict mode on
    aid = await _approval(cust, "gold")
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json={"note": "no key"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "signature_required"

    r = await c.post(f"/api/security/approvals/{aid}/options")
    s = r.json()["summary"]
    assert s["tool"] == "update_customer" and s["args"] == {"customer": cust["name"], "sla": "gold"}
    assert "update_customer" in s["text"] and cust["name"] in s["text"]
    assert r.json()["options"]["challenge"] == passkeys.b64(bytes.fromhex(r.json()["action_hash"]))
    body = {"note": "signed", "challenge_id": r.json()["challenge_id"], "credential": key.sign(r.json()["options"])}
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json=body)
    assert r.status_code == 200, r.text
    a = await gateway.wait_for(aid, 10)
    assert a.status == "executed", a.error
    assert a.signature and a.signed_by_credential == key.id and len(a.action_hash) == 64
    assert (await c.get(f"/api/customers/{cust['id']}")).json()["sla"] == "gold"

    # Approving a whole nightly run at once is not possible in strict mode.
    r = await c.post("/api/nightly/runs/whatever/approve", json={})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "signature_required"

    # A signature from another origin (phishing site) is refused.
    aid = await _approval(cust, "phish")
    r = await c.post(f"/api/security/approvals/{aid}/options")
    body = {"challenge_id": r.json()["challenge_id"],
            "credential": key.sign(r.json()["options"], origin="https://evil.example")}
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=body)).status_code == 403


async def test_tampered_args_fail(admin_client):
    c, key = admin_client, SoftAuthenticator()
    cust = (await c.post("/api/customers", json={"name": "Tamper Klant"})).json()
    assert (await enroll(c, key)).status_code == 201

    # Signed and approved, waiting for the maintenance window; then somebody changes the stored arguments.
    aid = await _approval(cust, "honest", later=True)
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))
    assert r.status_code == 200 and r.json()["status"] == "approved"
    async with sessionmaker()() as db:
        a = await db.get(AiApproval, aid)
        a.args_enc = encrypt_secret(json.dumps({"customer": cust["name"], "sla": "evil"}))
        await db.commit()
    await gateway.execute(aid)
    a = await _status(aid)
    assert a.status == "failed" and a.error == "no valid signature"
    assert (await c.get(f"/api/customers/{cust['id']}")).json().get("sla") != "evil"

    # The same flow untouched runs.
    aid = await _approval(cust, "honest2", later=True)
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))).status_code == 200
    await gateway.execute(aid)
    assert (await _status(aid)).status == "executed"

    # A changed run_after (part of what was signed) fails as well.
    aid = await _approval(cust, "honest3", later=True)
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))).status_code == 200
    async with sessionmaker()() as db:
        a = await db.get(AiApproval, aid)
        a.run_after = a.run_after + timedelta(minutes=1)
        await db.commit()
    await gateway.execute(aid)
    assert (await _status(aid)).error == "no valid signature"

    # Arguments changed before the approval: the signature over the shown hash no longer fits.
    aid = await _approval(cust, "before", later=True)
    signed = await _sign(c, key, aid)
    async with sessionmaker()() as db:
        a = await db.get(AiApproval, aid)
        a.args_enc = encrypt_secret(json.dumps({"customer": cust["name"], "sla": "evil"}))
        await db.commit()
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=signed)).status_code == 403

    # The stored signature is verified with the RP id and origin it was made for, and only while they are still
    # the app's configured address.
    aid = await _approval(cust, "moved", later=True)
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))).status_code == 200
    async with sessionmaker()() as db:
        await set_setting(db, "general", {"base_url": "https://other.example"})
        await db.commit()
    try:
        await gateway.execute(aid)
        assert (await _status(aid)).error == "no valid signature"
    finally:
        async with sessionmaker()() as db:
            await set_setting(db, "general", {"base_url": ""})
            await db.commit()
    aid = await _approval(cust, "same", later=True)
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))).status_code == 200
    async with sessionmaker()() as db:
        await set_setting(db, "general", {"base_url": "http://testserver/"})  # the address it was signed for
        await db.commit()
    try:
        await gateway.execute(aid)
        assert (await _status(aid)).status == "executed"
    finally:
        async with sessionmaker()() as db:
            await set_setting(db, "general", {"base_url": ""})
            await db.commit()


async def test_non_approver_refused(admin_client):
    c, key = admin_client, SoftAuthenticator()
    cust = (await c.post("/api/customers", json={"name": "Approver Klant"})).json()
    assert (await enroll(c, key)).status_code == 201
    phone = SoftAuthenticator()
    r = await enroll(c, phone, name="Phone", password=None,
                     headers=await stepup(c, key, "passkey.add", {"name": "Phone", "password": None}, "POST",
                                         "/api/security/passkeys/register/options"))
    assert r.status_code == 201 and r.json()["is_approver"] is False
    aid = await _approval(cust, "silver")
    r = await c.post(f"/api/security/approvals/{aid}/options")
    assert [x["id"] for x in r.json()["options"]["allowCredentials"]] == [key.id]
    body = {"challenge_id": r.json()["challenge_id"], "credential": phone.sign(r.json()["options"])}
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json=body)
    assert r.status_code == 403 and r.json()["detail"] == "not_approver"
    assert (await _status(aid)).status == "pending"

    # An approval signed by a passkey that later stops being approver does not run.
    aid = await _approval(cust, "bronze", later=True)
    assert (await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))).status_code == 200
    await set_security(hardware_approvers_only=True)
    async with sessionmaker()() as db:
        from sqlalchemy import update

        from mmn.models import WebAuthnCredential

        await db.execute(update(WebAuthnCredential).values(backup_eligible=True))
        await db.commit()
    await gateway.execute(aid)
    assert (await _status(aid)).error == "no valid signature"


async def test_kill_switch_off_with_delay(admin_client):
    c, key = admin_client, SoftAuthenticator()
    assert (await enroll(c, key)).status_code == 201
    r = await c.post("/api/security/kill-switch/on", json={"note": "incident"})
    assert r.status_code == 200 and r.json()["on"] is True
    assert (await c.get("/api/gateway/status")).json()["paused"] is True

    # Off needs a step-up by an approver, then only after the cooling-off time.
    r = await c.post("/api/security/kill-switch/off")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "stepup_required"
    r = await c.post("/api/security/kill-switch/off", headers=await stepup(c, key, "killswitch.off", {}, "POST",
                                                                                "/api/security/kill-switch/off"))
    assert r.status_code == 200, r.text
    resume_at = datetime.fromisoformat(r.json()["resume_at"])
    assert resume_at > datetime.now(UTC) + timedelta(minutes=9)
    ks = (await c.get("/api/security/status")).json()["kill_switch"]
    assert ks["on"] is True and ks["resume_at"]
    async with sessionmaker()() as db:
        assert await passkeys.resume_due(db) is False
        await db.commit()
    assert (await c.get("/api/security/status")).json()["kill_switch"]["on"] is True
    async with sessionmaker()() as db:
        assert await passkeys.resume_due(db, now=resume_at + timedelta(seconds=1)) is True
        await db.commit()
    assert (await c.get("/api/security/status")).json()["kill_switch"]["on"] is False
    assert (await c.get("/api/gateway/status")).json()["paused"] is False

    # Turning it on again cancels a scheduled off.
    await c.post("/api/security/kill-switch/on", json={"note": "again"})
    r = await c.post("/api/security/kill-switch/off", headers=await stepup(c, key, "killswitch.off", {}, "POST",
                                                                                "/api/security/kill-switch/off"))
    assert r.status_code == 200
    await c.post("/api/security/kill-switch/on", json={"note": "it was not me"})
    ks = (await c.get("/api/security/status")).json()["kill_switch"]
    assert ks["on"] is True and ks["resume_at"] is None
    async with sessionmaker()() as db:
        assert await passkeys.resume_due(db, now=datetime.now(UTC) + timedelta(days=1)) is False
        await db.commit()
    assert (await c.get("/api/security/status")).json()["kill_switch"]["on"] is True

    # While it is on nothing can be approved.
    cust = (await c.post("/api/customers", json={"name": "Kill Klant"})).json()
    aid = await _approval(cust, "x")
    r = await c.post(f"/api/gateway/approvals/{aid}/approve", json=await _sign(c, key, aid))
    assert r.status_code == 409 and r.json()["detail"] == "kill_switch"


async def test_kill_switch_link(admin_client, client):
    token = passkeys.killswitch_link_token("abc123")
    r = await client.get(f"/api/security/kill-switch/link/{token}")
    assert r.status_code == 200 and "<form" in r.text
    assert (await client.get("/api/security/kill-switch/link/abc123.1.deadbeef")).status_code == 404
    r = await client.post(f"/api/security/kill-switch/link/{token}")
    assert r.status_code == 200
    assert (await admin_client.get("/api/security/status")).json()["kill_switch"]["on"] is True
    # Forged or expired tokens do nothing.
    assert passkeys.check_killswitch_link(token[:-1] + ("0" if token[-1] != "0" else "1")) is None
