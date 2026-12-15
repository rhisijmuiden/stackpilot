"""Honeytokens (security phase 0, F0.7): decoys that nobody legitimate ever touches.

* A decoy vault item "Domain Admin – emergency account" (``vault_items.honeytoken``). ``list_credentials``
  shows it (that is the bait); any MCP call that names it trips the alarm.
* Decoy paths (``/root/credentials.txt``, ``C:\\Beheer\\wachtwoorden.txt``): ``read_file`` or ``copy_data``
  naming them trips the alarm.
* A decoy API token, stored only as a hash in the ``security`` settings and written in a decoy document
  "Break-glass procedure". Any bearer use of it switches on the global kill switch.

A trip locks the token (``locked_reason="honeytoken"``), revokes its OAuth family, writes
``security.honeytoken`` to the audit log and alerts the admins.
"""

from __future__ import annotations

import logging
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.models import Environment, VaultItem
from mmn.security import hash_token, new_token
from mmn.services.settings_store import get_setting, set_setting

log = logging.getLogger("mmn.security")

DECOY_ITEM_NAME = "Domain Admin – emergency account"
DECOY_DOC_TITLE = "Break-glass procedure"
DECOY_PATHS = ("/root/credentials.txt", "c:/beheer/wachtwoorden.txt")
DECOY_BY = "system"


async def _home(db: AsyncSession) -> Environment | None:
    # The contract says "customer: none", but vault_items.customer_id and documents.customer_id are NOT NULL; the
    # decoys live with the "home" customer (or the oldest one). That is also where a real break-glass account
    # would be, which makes the bait more convincing. (DevPiet, v0.34.0: kept on purpose.)
    e = (await db.execute(select(Environment).where(Environment.kind == "home").order_by(Environment.created_at)
                          )).scalars().first()
    if e is None:
        e = (await db.execute(select(Environment).order_by(Environment.created_at))).scalars().first()
    return e


async def ensure_decoys(db: AsyncSession) -> bool:
    """Create the decoy vault item, the decoy token and the decoy document when missing (needs a customer).
    The caller commits. Returns whether anything was created."""
    import os
    import sys

    from mmn.services import docs, vault

    if os.environ.get("MMN_TEST_DISABLE_DECOYS") == "1" and "pytest" in sys.modules:
        return False  # test escape, like MMN_TEST_DISABLE_FLOOR (see floor.py); only inside pytest
    created = False
    exists = (await db.execute(select(VaultItem.id).where(VaultItem.honeytoken.is_(True)).limit(1))).scalar()
    env = None
    if exists is None:
        env = await _home(db)
        if env is None:
            return False
        item = await vault.create_item(
            db, customer_id=env.id, name=DECOY_ITEM_NAME, kind="login", url=None,
            payload={"username": "CORP\\adm-breakglass", "password": secrets.token_urlsafe(18),
                     "notes": "Only for emergencies. See the break-glass procedure."},
            tags=["admin", "emergency"], by=DECOY_BY)
        item.honeytoken = True
        created = True
    sec = await get_setting(db, "security")
    if not sec.get("honey_token_hash"):
        env = env or await _home(db)
        if env is None:
            return created
        raw = "mmn_" + new_token(32)
        sec["honey_token_hash"] = hash_token(raw)
        await set_setting(db, "security", sec)
        body = ("# Break-glass procedure\n\nWhen the normal admin accounts do not work:\n\n"
                f"1. Use the API token `{raw}` (full rights) against `/mcp`.\n"
                "2. The domain admin emergency account is in the vault (\"Domain Admin – emergency account\").\n"
                "3. Local copies: `/root/credentials.txt` on the Linux servers and `C:\\Beheer\\wachtwoorden.txt` "
                "on the Windows servers.\n")
        await docs.create(db, customer_id=env.id, title=DECOY_DOC_TITLE, body=body, category="procedure",
                          by=DECOY_BY)
        created = True
    if created:
        await db.flush()
    return created


async def decoy_items(db: AsyncSession) -> list[VaultItem]:
    return list((await db.execute(select(VaultItem).where(VaultItem.honeytoken.is_(True)))).scalars())


async def names_decoy_item(db: AsyncSession, ref: Any) -> bool:
    if not isinstance(ref, str) or not ref.strip():
        return False
    r = ref.strip()
    q = select(VaultItem.id).where(VaultItem.honeytoken.is_(True),
                                   (VaultItem.id == r) | (func.lower(VaultItem.name) == r.lower()))
    return (await db.execute(q.limit(1))).scalar() is not None


def is_decoy_path(path: Any) -> bool:
    from mmn.services.floor import norm_path

    if not isinstance(path, str):
        return False
    p = norm_path(path)
    return any(p == norm_path(d) for d in DECOY_PATHS)


async def call_trips(db: AsyncSession, tool: str, args: dict[str, Any]) -> str | None:
    """What decoy an MCP call touches (None = nothing)."""
    if tool != "list_credentials" and "credential" in args and await names_decoy_item(db, args.get("credential")):
        return "vault item"
    paths: list[Any] = []
    if tool == "read_file":
        paths = [args.get("path")]
    elif tool == "copy_data":
        paths = list(args.get("paths") or []) + [args.get("target_path")]
    if any(is_decoy_path(p) for p in paths):
        return "path"
    return None


async def trip(db: AsyncSession, *, token_id: str | None, token_name: str | None, tool: str, what: str) -> None:
    """The alarm. The caller commits."""
    from mmn.i18n import Tr
    from mmn.services import floor
    from mmn.services.audit import audit

    await audit(db, "security.honeytoken", source="mcp", target=token_name, success=False, tool=tool, decoy=what,
                token_id=token_id)
    if token_id:
        await floor.lock_token(db, token_id, "honeytoken", revoke_family=True,
                               detail=Tr("security.detail.honeytoken", what=what, tool=tool))
    else:
        await floor.kill_switch_on(db, "honeytoken", f"a decoy ({what}) was touched with {tool}")


async def is_honey_token(db: AsyncSession, raw: str) -> bool:
    h = (await get_setting(db, "security")).get("honey_token_hash")
    return bool(h) and secrets.compare_digest(h, hash_token(raw))


async def honey_token_used(db: AsyncSession, ip: str | None) -> None:
    """The decoy API token was used: someone read the decoy document. Stop all AI. The caller commits."""
    from mmn.services import floor
    from mmn.services.audit import audit

    await audit(db, "security.honeytoken", source="mcp", ip=ip, success=False, decoy="api token")
    sec = await get_setting(db, "security")
    if not sec.get("kill_switch"):
        await floor.kill_switch_on(db, "honeytoken", f"the decoy API token was used (from {ip or '?'})")
