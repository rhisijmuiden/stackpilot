from __future__ import annotations

import hmac
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.config import get_settings
from mmn.db import get_db
from mmn.models import Role, User, UserSession
from mmn.security import hash_token

SESSION_COOKIE = "mmn_session"
CSRF_COOKIE = "mmn_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str | None:
    # uvicorn's ProxyHeadersMiddleware already resolved X-Forwarded-For from trusted proxies only.
    return request.client.host if request.client else None


async def get_session(request: Request, db: AsyncSession = Depends(get_db)) -> UserSession | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    sess = await db.get(UserSession, hash_token(token))
    now = datetime.now(UTC)
    if sess is None or sess.expires_at < now or not sess.user.is_active:
        return None
    if sess.absolute_expires_at is not None and sess.absolute_expires_at < now:
        return None
    # Sliding expiry for normal sessions, refreshed at most every 5 minutes (never past the absolute end).
    if not sess.remember:
        new_exp = now + timedelta(hours=get_settings().session_hours)
        if sess.absolute_expires_at is not None:
            new_exp = min(new_exp, sess.absolute_expires_at)
        if new_exp - sess.expires_at > timedelta(minutes=5):
            sess.expires_at = new_exp
            await db.commit()
    return sess


def check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    if not cookie or not hmac.compare_digest(cookie, header):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="csrf_failed")


# What a session in enrollment mode may still call (security phase 1).
ENROLLMENT_PATHS = ("/api/auth/", "/api/security/passkeys", "/api/security/recovery-codes", "/api/security/status",
                    "/api/system/info")


async def in_enrollment(db: AsyncSession, sess: UserSession) -> bool:
    from mmn.services.passkeys import needs_enrollment

    return sess.enrollment_only or await needs_enrollment(db, sess.user)


async def current_user(
    request: Request, sess: UserSession | None = Depends(get_session), db: AsyncSession = Depends(get_db)
) -> User:
    if sess is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="not_authenticated")
    check_csrf(request)
    if not request.url.path.startswith(ENROLLMENT_PATHS) and await in_enrollment(db, sess):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="passkey_enrollment_required")
    return sess.user


async def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="admin_required")
    return user


def stepup_by_approver(request: Request) -> bool:
    """Whether this request's passkey step-up came from an approver passkey (set by require_stepup)."""
    return bool(getattr(request.state, "stepup_approver", False))


async def enforce_stepup(db: AsyncSession, request: Request, sess: UserSession | None, action: str) -> bool:
    """A step-up checked inside an endpoint (when only the endpoint knows whether it is needed)."""
    from mmn.services import passkeys

    if sess is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="not_authenticated")
    try:
        return await passkeys.check_stepup(db, request, sess, action, await passkeys.stepup_payload(request))
    except passkeys.PasskeyError as e:
        raise HTTPException(e.status, detail={"code": e.code, "action": action, **e.extra}) from e


def require_stepup(action: str, *, when: Callable[[Any], bool] | None = None):
    """Dependency: the request needs a fresh passkey step-up for exactly this action and body (header
    ``X-Stackpilot-Stepup``, see services/passkeys.check_stepup). ``when(payload)`` limits it to some bodies."""

    async def dep(request: Request, db: AsyncSession = Depends(get_db),
                  sess: UserSession | None = Depends(get_session)) -> None:
        from mmn.services import passkeys

        if sess is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="not_authenticated")
        payload = await passkeys.stepup_payload(request)
        if when is not None and not when(payload):
            return
        try:
            await passkeys.check_stepup(db, request, sess, action, payload)
        except passkeys.PasskeyError as e:
            raise HTTPException(e.status, detail={"code": e.code, "action": action, **e.extra}) from e

    return dep


async def user_by_username(db: AsyncSession, username: str) -> User | None:
    return (await db.execute(select(User).where(User.username == username.lower()))).scalar_one_or_none()
