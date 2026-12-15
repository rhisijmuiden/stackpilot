"""Rate limits per AI token (security phase 0, F0.8): in-memory sliding windows.

``security.limits`` = {"read_per_min", "write_per_hour", "vault_per_hour", "rejects_per_hour"}:

* reads above ``read_per_min``: the call is refused ("rate limit"); 5 refusals within 10 minutes lock the token;
* calls that change something above ``write_per_hour``, or vault uses above ``vault_per_hour``: the token is
  locked and the admins are alerted;
* ``rejects_per_hour`` rejected approvals of one token within an hour lock it (counted from the database).

Only calls the AI makes count: approved executions and runbook steps never reach this module.
The windows live in this process (one app process).
"""

from __future__ import annotations

import time
from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.services.settings_store import DEFAULTS, get_setting

VAULT_TOOLS = frozenset({"reveal_credential", "run_with_credential"})
REFUSALS_TO_LOCK = 5
REFUSAL_WINDOW = 600.0

_windows: dict[tuple[str, str], deque[float]] = {}


class RateLimited(Exception):
    """The call is refused; ``locked`` says whether the token was locked as well."""

    def __init__(self, message: str, *, locked: bool = False, reason: str | None = None) -> None:
        super().__init__(message)
        self.locked = locked
        self.reason = reason


def _disabled_for_tests() -> bool:
    """Test escape like MMN_TEST_DISABLE_FLOOR (see floor.py): only honoured inside pytest."""
    import os
    import sys

    return os.environ.get("MMN_TEST_DISABLE_LIMITS") == "1" and "pytest" in sys.modules


def reset() -> None:
    _windows.clear()


def _hit(token_id: str, bucket: str, window: float, now: float) -> int:
    """Record one event and return how many fall inside the window (this one included)."""
    q = _windows.setdefault((token_id, bucket), deque())
    q.append(now)
    while q and q[0] <= now - window:
        q.popleft()
    return len(q)


def limits(sec: dict[str, Any]) -> dict[str, int]:
    base = dict(DEFAULTS["security"]["limits"])
    for k, v in (sec.get("limits") or {}).items():
        try:
            base[k] = max(1, int(v))
        except (TypeError, ValueError):
            pass
    return base


async def check(db: AsyncSession, token_id: str, tool: str, risk: str) -> None:
    """Count one call. Raises RateLimited when it must not run; the caller locks the token when ``locked``."""
    if _disabled_for_tests():
        return
    lim = limits(await get_setting(db, "security"))
    now = time.monotonic()
    if tool in VAULT_TOOLS and _hit(token_id, "vault", 3600.0, now) > lim["vault_per_hour"]:
        raise RateLimited("rate limit: too many uses of the vault", locked=True,
                          reason=f"more than {lim['vault_per_hour']} vault uses in an hour")
    if risk == "read":
        if _hit(token_id, "read", 60.0, now) > lim["read_per_min"]:
            if _hit(token_id, "refused", REFUSAL_WINDOW, now) >= REFUSALS_TO_LOCK:
                raise RateLimited("rate limit", locked=True,
                                  reason=f"{REFUSALS_TO_LOCK} calls above the read limit within 10 minutes")
            raise RateLimited("rate limit: too many calls; wait a minute")
        return
    if _hit(token_id, "write", 3600.0, now) > lim["write_per_hour"]:
        raise RateLimited("rate limit: too many changing calls", locked=True,
                          reason=f"more than {lim['write_per_hour']} changing calls in an hour")


async def rejects_exceeded(db: AsyncSession, token_id: str, locked_at: datetime | None) -> int | None:
    """How many approvals of this token were rejected in the last hour (since its last lock), when that
    reaches the limit; None otherwise."""
    from mmn.models import AiApproval

    if _disabled_for_tests():
        return None
    lim = limits(await get_setting(db, "security"))
    since = datetime.now(UTC) - timedelta(hours=1)
    if locked_at is not None and locked_at > since:
        since = locked_at
    n = (await db.execute(select(func.count()).select_from(AiApproval).where(
        AiApproval.token_id == token_id, AiApproval.status == "rejected", AiApproval.decided_at > since,
        AiApproval.decided_by != "kill switch"))).scalar() or 0
    return n if n >= lim["rejects_per_hour"] else None
