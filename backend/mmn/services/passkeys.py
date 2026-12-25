"""Passkeys (WebAuthn) for security phase 1: registration, sign-in, step-up, signed approvals, recovery codes and
turning the hard kill switch off with a cooling-off time.

Principle: everything that talks to Stackpilot over the network is untrusted; only a passkey in the admin's hand
can release a dangerous action. A signature covers one action: its challenge is the action hash from
``services/signing.py``, which the server builds itself from the stored action.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from fastapi import Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from mmn.models import RecoveryCode, Role, User, UserSession, WebAuthnChallenge, WebAuthnCredential
from mmn.security import hash_password, hash_token, load_or_create_secret_key, verify_password
from mmn.services.links import public_base_url
from mmn.services.settings_store import get_setting, set_setting
from mmn.services.signing import action_hash

log = logging.getLogger("mmn.passkeys")

CHALLENGE_TTL = timedelta(minutes=5)
STEPUP_TTL = timedelta(seconds=120)
ALGORITHMS = [COSEAlgorithmIdentifier.ECDSA_SHA_256, COSEAlgorithmIdentifier.EDDSA,
              COSEAlgorithmIdentifier.RSASSA_PKCS1_v1_5_SHA_256]
# Step-up actions that only an approver passkey can confirm.
APPROVER_ACTIONS = frozenset({
    "killswitch.off", "ai.unlock", "ai.clear_lock", "passkey.add_approver", "security.settings",
    "ai.read_while_locked", "ai.policy", "user.create", "token.create", "settings.base_url",
    # Actions in the app that run code, open a shell or overwrite machines and data (security review H4).
    "console.open", "node.exec", "guest.destroy", "guest.rollback", "restore", "transfer.start", "task.run",
    "deployment.run", "runbook.run", "workstation.action", "script.install",
    # Second pass (SecPiet): the app's own versions of the floor tools reboot_node, install_node_updates,
    # apply_network_changes / apply_sdn_design, delete_snapshot, unlock_door / set_door_lock_rule, m365_user_action,
    # power_cycle_switch_port and the destructive cluster / PBS deletes.
    "node.reboot", "node.updates", "network.apply", "snapshot.delete", "door.action", "m365.action",
    "device.power", "config.delete",
})
# Step-up grace: an approver passkey in a browser session (for any step-up, the unlock of AI connections too)
# covers the following step-ups of that session for security.stepup_grace_minutes (0 = off; the session's own
# absolute lifetime still ends it). These always need a passkey of their own: the kill switch, unlocking and the
# policy of AI connections, passkeys, users, tokens and security settings, and every save that signs automation
# (the signature has to come from the passkey itself).
GRACE_EXCLUDED = frozenset({
    "killswitch.off", "ai.unlock", "ai.clear_lock", "ai.policy", "ai.settings", "ai.read_while_locked",
    "passkey.add_approver", "passkey.remove", "security.settings", "oauth.registration", "settings.base_url",
    "user.create", "user.update", "user.delete", "token.create", "token.change",
    "task.save", "deployment.save", "runbook.save", "remediation.save",
})
# Saves that sign an automatic action: any passkey may save, but the content is only signed (and so only runs
# unattended) when the step-up came from an approver passkey (see floor.sign_saved).
SIGNING_ACTIONS = frozenset({"task.save", "deployment.save", "runbook.save", "remediation.save"})
RECOVERY_CODES = 10
STEPUP_HEADER = "x-stackpilot-stepup"
_ANY = object()


class PasskeyError(Exception):
    """A refusal with a machine-readable code (the API answers it as ``detail``)."""

    def __init__(self, code: str, status: int = 400, **extra: Any):
        super().__init__(code)
        self.code, self.status, self.extra = code, status, extra


def b64(data: bytes) -> str:
    return bytes_to_base64url(data)


def unb64(data: str) -> bytes:
    return base64url_to_bytes(data)


async def security_settings(db: AsyncSession) -> dict[str, Any]:
    return await get_setting(db, "security")


async def rp(db: AsyncSession, request: Request | None) -> tuple[str, str]:
    """(RP id, origin) from the public base URL of the app."""
    base = await public_base_url(db, request)
    if not base:
        raise PasskeyError("no_base_url", 409)
    parts = urlsplit(base)
    if not parts.hostname:
        raise PasskeyError("no_base_url", 409)
    return parts.hostname, f"{parts.scheme}://{parts.netloc}"


# ------------------------------------------------------------------ credentials
async def credentials_of(db: AsyncSession, user_id: str) -> list[WebAuthnCredential]:
    return list((await db.execute(select(WebAuthnCredential).where(WebAuthnCredential.user_id == user_id)
                                  .order_by(WebAuthnCredential.created_at))).scalars())


async def has_passkey(db: AsyncSession, user_id: str) -> bool:
    return bool((await db.execute(select(func.count()).select_from(WebAuthnCredential)
                                  .where(WebAuthnCredential.user_id == user_id))).scalar())


async def any_approver(db: AsyncSession) -> bool:
    return bool((await db.execute(select(func.count()).select_from(WebAuthnCredential)
                                  .where(WebAuthnCredential.is_approver.is_(True)))).scalar())


async def approver_count(db: AsyncSession) -> int:
    return int((await db.execute(select(func.count()).select_from(WebAuthnCredential)
                                 .where(WebAuthnCredential.is_approver.is_(True)))).scalar() or 0)


def effective_approver(cred: WebAuthnCredential, cfg: dict[str, Any]) -> bool:
    """An approver credential that may sign now: synced passkeys don't count with ``hardware_approvers_only``."""
    if not cred.is_approver:
        return False
    if cfg.get("hardware_approvers_only") and cred.backup_eligible:
        return False
    return cred.user is not None and cred.user.is_active and cred.user.role == Role.admin


async def needs_enrollment(db: AsyncSession, user: User) -> bool:
    """An admin without a passkey while passkeys are required: may only enroll one."""
    if user.role != Role.admin:
        return False
    if not (await security_settings(db)).get("passkeys_required_for_admins", True):
        return False
    return not await has_passkey(db, user.id)


def credential_out(c: WebAuthnCredential) -> dict[str, Any]:
    return {"id": c.id, "name": c.name, "is_approver": c.is_approver, "backup_eligible": c.backup_eligible,
            "backed_up": c.backed_up, "created_at": c.created_at, "last_used_at": c.last_used_at,
            "transports": c.transports or []}


# ------------------------------------------------------------------ challenges
async def _new_challenge(db: AsyncSession, *, purpose: str, challenge: bytes, user_id: str | None = None,
                         session_id: str | None = None, ahash: str | None = None,
                         payload: dict[str, Any] | None = None) -> str:
    now = datetime.now(UTC)
    await db.execute(delete(WebAuthnChallenge).where(WebAuthnChallenge.expires_at < now - timedelta(hours=1)))
    cid = secrets.token_urlsafe(24)
    db.add(WebAuthnChallenge(id=cid, user_id=user_id, session_id=session_id, purpose=purpose, action_hash=ahash,
                             payload={**(payload or {}), "challenge": b64(challenge)}, expires_at=now + CHALLENGE_TTL))
    await db.flush()
    return cid


async def _take(db: AsyncSession, cid: str | None, purpose: str, *, user_id: Any = _ANY,
                session_id: Any = _ANY) -> WebAuthnChallenge:
    """Load a challenge and mark it used. Single use, 5 minutes, bound to its purpose, user and session."""
    if not cid:
        raise PasskeyError("challenge_expired", 403)
    row = (await db.execute(select(WebAuthnChallenge).where(WebAuthnChallenge.id == cid)
                            .with_for_update())).scalar_one_or_none()
    if row is None or row.used or row.purpose != purpose or row.expires_at < datetime.now(UTC):
        raise PasskeyError("challenge_expired", 403)
    if (user_id is not _ANY and row.user_id != user_id) or (session_id is not _ANY and row.session_id != session_id):
        raise PasskeyError("challenge_expired", 403)
    row.used = True
    await db.flush()
    return row


def _strict_changed() -> None:
    """Passkeys or approvers changed: strict mode is computed again (the API calls it once more after commit)."""
    from mmn.services.floor import reset_strict_cache

    reset_strict_cache()


# ------------------------------------------------------------------ registration
async def registration_options(db: AsyncSession, request: Request, user: User, *, name: str,
                               session_id: str | None) -> dict[str, Any]:
    rp_id, origin = await rp(db, request)
    app_name = (await get_setting(db, "general"))["app_name"]
    existing = await credentials_of(db, user.id)
    opts = generate_registration_options(
        rp_id=rp_id, rp_name=app_name, user_name=user.username, user_id=user.id.encode(),
        user_display_name=user.full_name or user.username,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=unb64(c.credential_id)) for c in existing],
        supported_pub_key_algs=ALGORITHMS)
    cid = await _new_challenge(db, purpose="register", challenge=opts.challenge, user_id=user.id,
                               session_id=session_id, payload={"name": name[:100], "rp_id": rp_id, "origin": origin})
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


async def register(db: AsyncSession, user: User, *, challenge_id: str, credential: dict[str, Any],
                   session_id: str | None, approver: bool, approver_allowed: bool) -> WebAuthnCredential:
    """Verify a new passkey and store it. The first passkey of the app becomes approver by itself; later
    approvers need ``approver_allowed`` (a step-up signed by an approver)."""
    row = await _take(db, challenge_id, "register", user_id=user.id, session_id=session_id)
    try:
        v = verify_registration_response(
            credential=credential, expected_challenge=unb64(row.payload["challenge"]),
            expected_rp_id=row.payload["rp_id"], expected_origin=row.payload["origin"],
            require_user_verification=True, supported_pub_key_algs=ALGORITHMS)
    except (WebAuthnException, KeyError, ValueError, TypeError) as e:
        log.info("passkey registration refused: %s", e)
        raise PasskeyError("invalid_credential", 400) from e
    cred_id = b64(v.credential_id)
    if (await db.execute(select(WebAuthnCredential.id).where(WebAuthnCredential.credential_id == cred_id))).first():
        raise PasskeyError("already_registered", 409)
    synced = v.credential_device_type == CredentialDeviceType.MULTI_DEVICE
    cfg = await security_settings(db)
    bootstrap = not await any_approver(db)
    if approver and not (bootstrap or approver_allowed):
        raise PasskeyError("not_approver", 403)
    make_approver = (approver or bootstrap) and user.role == Role.admin
    if make_approver and synced and cfg.get("hardware_approvers_only"):
        if approver:
            raise PasskeyError("hardware_required", 409)
        make_approver = False
    transports = (credential.get("response") or {}).get("transports") or []
    c = WebAuthnCredential(user_id=user.id, credential_id=cred_id, public_key=b64(v.credential_public_key),
                           sign_count=v.sign_count, transports=[str(t) for t in transports][:8],
                           name=(row.payload.get("name") or "Passkey")[:100], is_approver=make_approver,
                           backup_eligible=synced, backed_up=v.credential_backed_up, aaguid=v.aaguid)
    db.add(c)
    await db.flush()
    await db.refresh(c)
    _strict_changed()
    return c


# ------------------------------------------------------------------ assertions (sign-in, step-up, approvals)
async def assertion_options(db: AsyncSession, request: Request, *, purpose: str, user: User | None = None,
                            session_id: str | None = None, ahash: str | None = None, approver_only: bool = False,
                            payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Options for navigator.credentials.get(). With ``ahash`` the challenge is that action hash (a signature);
    otherwise 32 random bytes. With ``user`` only that user's passkeys (approver passkeys with ``approver_only``)."""
    rp_id, origin = await rp(db, request)
    challenge = bytes.fromhex(ahash) if ahash else secrets.token_bytes(32)
    allow = None
    if user is not None:
        creds = await credentials_of(db, user.id)
        if approver_only:
            cfg = await security_settings(db)
            creds = [c for c in creds if effective_approver(c, cfg)]
        if not creds:
            raise PasskeyError("not_approver" if approver_only else "no_passkey", 403)
        allow = [PublicKeyCredentialDescriptor(id=unb64(c.credential_id)) for c in creds]
    opts = generate_authentication_options(rp_id=rp_id, challenge=challenge, allow_credentials=allow,
                                           user_verification=UserVerificationRequirement.REQUIRED)
    cid = await _new_challenge(db, purpose=purpose, challenge=challenge, user_id=user.id if user else None,
                               session_id=session_id, ahash=ahash,
                               payload={**(payload or {}), "rp_id": rp_id, "origin": origin,
                                        "approver_only": approver_only})
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


async def _credential_by_id(db: AsyncSession, cred_id: str | None) -> WebAuthnCredential | None:
    if not cred_id or not isinstance(cred_id, str):
        return None
    return (await db.execute(select(WebAuthnCredential).where(WebAuthnCredential.credential_id == cred_id)))\
        .scalar_one_or_none()


async def verify_assertion(db: AsyncSession, *, challenge_id: str | None, credential: dict[str, Any] | None,
                           purpose: str, user_id: Any = _ANY, session_id: Any = _ANY,
                           expected_hash: str | None = None) -> tuple[WebAuthnCredential, WebAuthnChallenge]:
    """Check a response of navigator.credentials.get() against a stored challenge."""
    if not isinstance(credential, dict):
        raise PasskeyError("invalid_credential", 400)
    row = await _take(db, challenge_id, purpose, user_id=user_id, session_id=session_id)
    if expected_hash is not None and row.action_hash != expected_hash:
        raise PasskeyError("invalid_signature", 403)
    cred = await _credential_by_id(db, credential.get("rawId") or credential.get("id"))
    if cred is None or (row.user_id and cred.user_id != row.user_id) or not cred.user.is_active:
        raise PasskeyError("invalid_signature", 403)
    if row.payload.get("approver_only") and not effective_approver(cred, await security_settings(db)):
        raise PasskeyError("not_approver", 403)
    try:
        v = verify_authentication_response(
            credential=credential, expected_challenge=unb64(row.payload["challenge"]),
            expected_rp_id=row.payload["rp_id"], expected_origin=row.payload["origin"],
            credential_public_key=unb64(cred.public_key), credential_current_sign_count=cred.sign_count,
            require_user_verification=True)
    except (WebAuthnException, KeyError, ValueError, TypeError) as e:
        log.info("passkey assertion refused: %s", e)
        raise PasskeyError("invalid_signature", 403) from e
    cred.sign_count = v.new_sign_count
    cred.backed_up = v.credential_backed_up
    cred.last_used_at = datetime.now(UTC)
    await db.flush()
    return cred, row


def signature_of(credential: dict[str, Any], row: WebAuthnChallenge) -> dict[str, Any]:
    """What is stored with a signed approval: enough to verify it again later, without the browser."""
    resp = credential.get("response") or {}
    return {"credential_id": credential.get("rawId") or credential.get("id"),
            "authenticator_data": resp.get("authenticatorData"), "client_data_json": resp.get("clientDataJSON"),
            "signature": resp.get("signature"), "rp_id": row.payload.get("rp_id"), "origin": row.payload.get("origin")}


async def verify_stored_signature(db: AsyncSession, signature: dict[str, Any] | None, expected_hash: str, *,
                                  approver_only: bool = True) -> WebAuthnCredential | None:
    """Verify a stored signature again (cryptographically, with the public key from the database). Returns the
    credential, or None when it is missing, not an approver (any more) or does not cover ``expected_hash``."""
    if not isinstance(signature, dict):
        return None
    cred = await _credential_by_id(db, signature.get("credential_id"))
    if cred is None:
        return None
    if approver_only and not effective_approver(cred, await security_settings(db)):
        return None
    # Verify with the RP id and origin that applied when it was signed, and only while they are still the app's
    # configured address: a signature made for another address (or with the stored values changed) is invalid.
    rp_id, origin = signature.get("rp_id"), signature.get("origin")
    if not rp_id or not origin:
        return None
    configured = (await get_setting(db, "general")).get("base_url")
    if configured:
        parts = urlsplit(configured.rstrip("/"))
        if (parts.hostname, f"{parts.scheme}://{parts.netloc}") != (rp_id, origin):
            log.warning("stored signature refused: signed for %s, the app is now %s", origin, configured)
            return None
    response = {"id": signature.get("credential_id"), "rawId": signature.get("credential_id"), "type": "public-key",
                "response": {"authenticatorData": signature.get("authenticator_data"),
                             "clientDataJSON": signature.get("client_data_json"),
                             "signature": signature.get("signature")},
                "clientExtensionResults": {}}
    try:
        verify_authentication_response(
            credential=response, expected_challenge=bytes.fromhex(expected_hash), expected_rp_id=rp_id,
            expected_origin=origin, credential_public_key=unb64(cred.public_key), credential_current_sign_count=0,
            require_user_verification=True)
    except (WebAuthnException, KeyError, ValueError, TypeError) as e:
        log.warning("stored signature refused: %s", e)
        return None
    return cred


# ------------------------------------------------------------------ step-up
class StepUpRequired(PasskeyError):
    pass


async def issue_stepup(db: AsyncSession, sess: UserSession, cred: WebAuthnCredential,
                       row: WebAuthnChallenge) -> str:
    token = secrets.token_urlsafe(32)
    db.add(WebAuthnChallenge(
        id=hash_token(token), user_id=sess.user_id, session_id=sess.id, purpose="stepup_token",
        action_hash=row.action_hash,
        payload={"action": row.payload.get("action"),
                 "approver": effective_approver(cred, await security_settings(db))},
        expires_at=datetime.now(UTC) + STEPUP_TTL))
    await db.flush()
    return token


def stepup_binding(method: str, path: str, body: Any) -> dict[str, Any]:
    """What a step-up signature covers besides the action: the HTTP method, the path (with its parameters, so a
    token for ``DELETE /x/1`` does not fit ``DELETE /x/2``) and the JSON body ({} without a body)."""
    return {"method": (method or "").upper(), "path": path or "", "body": body if body is not None else {}}


def request_target(request: Request) -> tuple[str, str]:
    """(method, path) of a request as the step-up binding uses it; the query string is part of the path."""
    path = request.url.path
    if request.url.query:
        path += "?" + request.url.query
    return request.method.upper(), path


async def check_stepup(db: AsyncSession, request: Request, sess: UserSession, action: str, payload: Any) -> bool:
    """Raise StepUpRequired unless the request carries a fresh step-up token for exactly this action, method,
    path and body (see stepup_binding).

    A refusal changes nothing: the token it carried (maybe one for another request) is not used up, and nothing
    is written. Only a matching token is marked used, and that is committed at once: single use, also when the
    request fails later on.

    Bootstrap: a user without any passkey passes before strict mode. In strict mode an admin without a passkey
    (only possible when the CLI switched ``passkeys_required_for_admins`` off) is refused, so nothing that signs
    automatic actions or changes security can be done with a password alone.

    Returns whether the step-up was signed by an approver passkey (also noted as ``request.state.stepup_approver``
    for floor.sign_saved)."""
    from mmn.services.floor import strict_mode

    user = sess.user
    approver = action in APPROVER_ACTIONS
    if not await has_passkey(db, user.id):
        if (approver or user.role == Role.admin) and await strict_mode(db):
            raise StepUpRequired("not_approver" if approver else "no_passkey", 403, action=action)
        request.state.stepup_approver = False
        return False
    method, path = request_target(request)
    ahash = action_hash(action, stepup_binding(method, path, payload))
    token = request.headers.get(STEPUP_HEADER, "")
    row = None
    if token:
        row = (await db.execute(select(WebAuthnChallenge).where(WebAuthnChallenge.id == hash_token(token))
                                .with_for_update())).scalar_one_or_none()
    ok = (row is not None and row.purpose == "stepup_token" and not row.used and row.session_id == sess.id
          and row.expires_at >= datetime.now(UTC) and (row.payload or {}).get("action") == action
          and row.action_hash == ahash and (not approver or (row.payload or {}).get("approver")))
    if not ok:
        if _in_grace(sess, action):
            request.state.stepup_approver = False
            return False
        raise StepUpRequired("stepup_required", 403, action=action, payload=payload, method=method, path=path,
                             approver=approver)
    # Conditional UPDATE: of two requests racing with one token, only one gets it.
    done = await db.execute(update(WebAuthnChallenge).where(WebAuthnChallenge.id == row.id,
                                                             WebAuthnChallenge.used.is_(False)).values(used=True))
    if done.rowcount != 1:
        raise StepUpRequired("stepup_required", 403, action=action, payload=payload, method=method, path=path,
                             approver=approver)
    by_approver = bool((row.payload or {}).get("approver"))
    if by_approver:
        minutes = max(0, min(int((await security_settings(db)).get("stepup_grace_minutes") or 0), 24 * 60))
        grace = datetime.now(UTC) + timedelta(minutes=minutes) if minutes else None
        sess.stepup_grace_until = grace
        await db.execute(update(UserSession).where(UserSession.id == sess.id).values(stepup_grace_until=grace))
    await db.commit()
    request.state.stepup_approver = by_approver
    return by_approver


def _in_grace(sess: UserSession, action: str) -> bool:
    """Whether this session is in the grace period of an approver passkey and the action may ride on it."""
    until = sess.stepup_grace_until
    return action not in GRACE_EXCLUDED and until is not None and until > datetime.now(UTC)


async def stepup_payload(request: Request) -> Any:
    """The body part of a step-up binding: the JSON body ({} without a body). Method and path are bound as well
    (see stepup_binding), so a bodyless ``DELETE /x/1`` and ``DELETE /x/2`` need different tokens."""
    raw = await request.body()
    if raw.strip():
        try:
            return json.loads(raw)
        except ValueError:
            return {"raw": hashlib.sha256(raw).hexdigest()}
    return {}


# ------------------------------------------------------------------ recovery codes
def _new_code() -> str:
    raw = base64.b32encode(secrets.token_bytes(8)).decode().lower()[:12]
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}"


def _norm_code(code: str) -> str:
    c = "".join(ch for ch in (code or "").lower() if ch.isalnum())
    return f"{c[:4]}-{c[4:8]}-{c[8:12]}" if len(c) == 12 else ""


async def generate_recovery_codes(db: AsyncSession, user_id: str) -> list[str]:
    """Replace the codes of a user by 10 new ones (only their argon2 hashes are stored)."""
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    codes = [_new_code() for _ in range(RECOVERY_CODES)]
    for c in codes:
        db.add(RecoveryCode(user_id=user_id, code_hash=hash_password(c)))
    await db.flush()
    return codes


async def recovery_codes_left(db: AsyncSession, user_id: str) -> int:
    return int((await db.execute(select(func.count()).select_from(RecoveryCode).where(
        RecoveryCode.user_id == user_id, RecoveryCode.used_at.is_(None)))).scalar() or 0)


async def has_recovery_codes(db: AsyncSession, user_id: str) -> bool:
    return bool((await db.execute(select(func.count()).select_from(RecoveryCode)
                                  .where(RecoveryCode.user_id == user_id))).scalar())


async def use_recovery_code(db: AsyncSession, user_id: str, code: str) -> bool:
    norm = _norm_code(code)
    if not norm:
        return False
    rows = (await db.execute(select(RecoveryCode).where(RecoveryCode.user_id == user_id,
                                                        RecoveryCode.used_at.is_(None)).with_for_update())).scalars()
    for r in rows:
        if verify_password(r.code_hash, norm):
            r.used_at = datetime.now(UTC)
            await db.flush()
            return True
    return False


async def reset_user(db: AsyncSession, user_id: str) -> int:
    """Delete every passkey and recovery code of a user, and their sessions (CLI ``reset-passkeys``)."""
    n = len(await credentials_of(db, user_id))
    await db.execute(delete(WebAuthnCredential).where(WebAuthnCredential.user_id == user_id))
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    await db.flush()
    _strict_changed()
    return n


# ------------------------------------------------------------------ kill switch: off only after a cooling-off time
def _iso(v: Any) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def kill_switch_out(cfg: dict[str, Any]) -> dict[str, Any]:
    """``on``: AI is stopped now. ``resume_at``: an approver signed the resume; AI stays stopped until then."""
    from mmn.services.floor import kill_switch_active

    on = kill_switch_active(cfg)
    return {"on": on, "by": cfg.get("kill_switch_by") if on else None, "at": cfg.get("kill_switch_at") if on else None,
            "note": (cfg.get("kill_switch_note") or "") if on else "",
            "resume_at": cfg.get("kill_switch_resume_at") if on else None,
            "resume_by": cfg.get("kill_switch_resume_by") if on else None}


async def request_resume(db: AsyncSession, by: str) -> datetime:
    """Schedule the kill switch to go off after ``resume_delay_minutes`` (signed by an approver). The caller
    checks that it is on."""
    cfg = await security_settings(db)
    minutes = max(0, int(cfg.get("resume_delay_minutes") or 0))
    at = datetime.now(UTC) + timedelta(minutes=minutes)
    await set_setting(db, "security", {"kill_switch_resume_at": at.isoformat(), "kill_switch_resume_by": by})
    return at


async def switch_off(db: AsyncSession) -> None:
    """The kill switch goes off now (scheduler after the cooling-off time, or the CLI on the server)."""
    await set_setting(db, "security", {"kill_switch": False, "kill_switch_by": None, "kill_switch_at": None,
                                       "kill_switch_note": "", "kill_switch_resume_at": None,
                                       "kill_switch_resume_by": None})


async def resume_due(db: AsyncSession, now: datetime | None = None) -> bool:
    """Scheduler: turn the kill switch off once its resume time has passed. True when it went off."""
    from mmn.services import events
    from mmn.services.audit import audit

    cfg = await security_settings(db)
    at = _iso(cfg.get("kill_switch_resume_at"))
    if at is None:
        return False
    if not cfg.get("kill_switch"):
        await set_setting(db, "security", {"kill_switch_resume_at": None})
        return False
    if at > (now or datetime.now(UTC)):
        return False
    by = cfg.get("kill_switch_resume_by")
    await switch_off(db)
    await audit(db, "security.kill_switch.off", source="system", target=by, resumed_at=at.isoformat())
    events.publish("gateway.paused", {"paused": False})
    await alert(db, "killswitch.off_done", by=by or "-")
    return True


# ------------------------------------------------------------------ "This wasn't me" link in approval mails
def _link_key() -> bytes:
    return hashlib.sha256(b"stackpilot/killswitch-link\n" + load_or_create_secret_key()).digest()


def killswitch_link_token(ref: str, days: int = 14) -> str:
    """A signed token for the "stop everything" link: works without login, only turns the kill switch on."""
    body = f"{ref}.{int(time.time()) + days * 86400}"
    sig = hmac.new(_link_key(), body.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{body}.{sig}"


def check_killswitch_link(token: str) -> str | None:
    """The reference of a valid link token, or None."""
    try:
        ref, exp, sig = token.rsplit(".", 2)
        good = hmac.new(_link_key(), f"{ref}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        if hmac.compare_digest(good, sig) and int(exp) >= time.time():
            return ref
    except ValueError:
        pass
    return None


async def alert(db: AsyncSession, key: str, link: str | None = None, **params: Any) -> None:
    """A security alert (mail + app), each admin in their own language. Never raises."""
    from mmn.services.ai_notify import security_alert

    try:
        await security_alert(db, key, link, **params)
    except Exception:  # noqa: BLE001 - an alert must never break the action itself
        log.exception("security alert %s failed", key)
