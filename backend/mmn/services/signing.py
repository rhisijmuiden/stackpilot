"""Canonical form and hash of an action that a person signs with a passkey (security phase 1).

The WebAuthn challenge of a signature is the raw SHA-256 of ``"stackpilot/v1/<kind>\\n" + canonical JSON``.
Because the server builds the canonical form itself from the stored action (never from what the browser or
the AI says), a signature covers exactly one action with exactly those parameters: change one character of
the arguments and the hash, and so the signature, no longer matches.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def action_hash(kind: str, payload: Any) -> str:
    """Hex SHA-256 of one action of the given kind ("approval", "killswitch.off", "ai.unlock", ...)."""
    return hashlib.sha256(b"stackpilot/v1/" + kind.encode() + b"\n" + canonical(payload)).hexdigest()


def content_hash(payload: Any) -> str:
    """Hash of the content of an automatic action (runbook steps, a scheduled command, a deployment)."""
    return hashlib.sha256(b"stackpilot/content/v1\n" + canonical(payload)).hexdigest()


def approval_payload(*, approval_id: str, tool: str, risk: str, args: Any, customer_ids: list[str] | None,
                     token_id: str | None, created_at: Any, run_after: Any) -> dict[str, Any]:
    """What an approval signature covers. ``args`` are the full, decrypted arguments."""
    def iso(v: Any) -> str | None:
        return v.isoformat() if hasattr(v, "isoformat") else (str(v) if v is not None else None)

    return {"id": approval_id, "tool": tool, "risk": risk, "args": json.loads(json.dumps(args, default=str)),
            "customer_ids": sorted(customer_ids or []), "token_id": token_id, "created_at": iso(created_at),
            "run_after": iso(run_after)}
