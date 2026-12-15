"""Notifications for approval requests. Channels are pluggable: each one registers itself in
CHANNELS with a name, the setting that switches it on, and a send function. Built in: "app" (live
event in the web interface) and "mail" (the configured SMTP server)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.i18n import t
from mmn.models import AiApproval, Role, User
from mmn.services import events
from mmn.services.settings_store import get_setting

log = logging.getLogger("mmn.gateway")


@dataclass
class Notice:
    approval: AiApproval | None
    url: str | None
    test: bool = False


@dataclass
class Channel:
    name: str
    setting: str  # key in the ai_gateway settings that switches it on
    send: Callable[[AsyncSession, dict[str, Any], Notice], Awaitable[None]]


CHANNELS: dict[str, Channel] = {}


def register(ch: Channel) -> None:
    CHANNELS[ch.name] = ch


async def _app(db: AsyncSession, cfg: dict[str, Any], n: Notice) -> None:
    a = n.approval
    events.publish("approval.created", {"id": a.id if a else None, "tool": a.tool if a else None,
                                        "who": (a.client or {}).get("name") or (a.token_name if a else None),
                                        "test": n.test})


async def _recipients(db: AsyncSession, cfg: dict[str, Any]) -> list[tuple[str, str]]:
    """(address, language). The configured list, or every active admin with an address."""
    configured = [x.strip() for x in (cfg.get("notify_mail_to") or "").replace(";", ",").split(",") if x.strip()]
    admins = (await db.execute(select(User).where(User.role == Role.admin, User.is_active.is_(True)))).scalars().all()
    lang_of = {u.email.lower(): u.language for u in admins if u.email}
    if configured:
        return [(x, lang_of.get(x.lower(), "en")) for x in configured]
    return [(u.email, u.language or "en") for u in admins if u.email]


async def _mail(db: AsyncSession, cfg: dict[str, Any], n: Notice) -> None:
    from mmn.services.mailer import MailContent, MailNotConfigured, send_mail

    if not (await get_setting(db, "mail")).get("enabled"):
        if n.test:
            raise MailNotConfigured("Mail is disabled")
        return
    app = (await get_setting(db, "general"))["app_name"]
    by_lang: dict[str, list[str]] = {}
    for addr, lang in await _recipients(db, cfg):
        by_lang.setdefault(lang if lang in ("en", "nl") else "en", []).append(addr)
    from mmn.services.gateway import reason_text

    for lang, to in by_lang.items():
        a = n.approval
        if n.test or a is None:
            content = MailContent(subject=t(lang, "approval.test_subject", app=app), title=t(lang, "approval.title"),
                                  paragraphs=[t(lang, "approval.test_body")], muted=[])
        else:
            who = (a.client or {}).get("name") or a.username or "AI"
            paras = [t(lang, "approval.body", who=who, token=a.token_name or "-", tool=a.tool, risk=a.risk,
                       target=a.target or ", ".join(a.customer_names or []) or "-")]
            if a.ai_reason:
                paras.append(t(lang, "approval.reason", reason=a.ai_reason))
            if a.reasons:
                paras.append(t(lang, "approval.why", why="; ".join(reason_text(r) for r in a.reasons)))
            muted = [t(lang, "approval.expires", expires=a.expires_at.strftime("%Y-%m-%d %H:%M"))]
            if n.url:
                # Security phase 1: "This wasn't me — stop everything" (a signed link, works without login).
                from mmn.services.passkeys import killswitch_link_token

                base = n.url.split("/ai/approvals", 1)[0]
                muted.append(t(lang, "approval.not_me",
                               url=f"{base}/api/security/kill-switch/link/{killswitch_link_token(a.id)}"))
            content = MailContent(subject=t(lang, "approval.subject", tool=a.tool, who=who), title=t(lang, "approval.title"),
                                  paragraphs=paras, muted=muted,
                                  button_url=n.url, button_label=t(lang, "approval.button") if n.url else None)
        await send_mail(db, to, content, lang)


register(Channel("app", "notify_app", _app))
register(Channel("mail", "notify_mail", _mail))


async def approval_url(db: AsyncSession, approval_id: str | None) -> str | None:
    from mmn.services.links import public_base_url

    base = await public_base_url(db)
    if not base:
        return None
    return f"{base}/ai/approvals" + (f"?id={approval_id}" if approval_id else "")


async def notify(db: AsyncSession, approval: AiApproval) -> dict[str, bool]:
    """Send a new approval request to every enabled channel. Never raises."""
    cfg = await get_setting(db, "ai_gateway")
    notice = Notice(approval=approval, url=await approval_url(db, approval.id))
    sent: dict[str, bool] = {}
    for ch in CHANNELS.values():
        if not cfg.get(ch.setting):
            continue
        try:
            await ch.send(db, cfg, notice)
            sent[ch.name] = True
        except Exception:  # noqa: BLE001 - a broken channel must not block the AI call
            log.exception("Approval notification via %s failed", ch.name)
            sent[ch.name] = False
    return sent


async def send_test(db: AsyncSession, channel: str) -> None:
    ch = CHANNELS.get(channel)
    if ch is None:
        raise ValueError("unknown channel")
    cfg = await get_setting(db, "ai_gateway")
    await ch.send(db, cfg, Notice(approval=None, url=await approval_url(db, None), test=True))


# ------------------------------------------------------------------ security alerts (security phase 0)
async def security_alert(db: AsyncSession, key: str, link: str | None = None, **params: Any) -> None:
    """Tell every admin right away that something security related happened (a locked AI connection, a reused
    refresh token, a honeytoken, the kill switch): an app notification and a mail to every active admin with
    an address, whatever the approval channels say. ``key`` names the texts ``security.<key>.title`` and
    ``security.<key>.body`` in mmn/i18n.py; every admin gets the mail in their own language, the app notification
    is in the app's default language. Never raises."""
    try:
        default = (await get_setting(db, "general")).get("default_language") or "en"
        events.publish("security.alert", {"key": key, "title": t(default, f"security.{key}.title", **params),
                                          "body": t(default, f"security.{key}.body", **params), "link": link})
    except Exception:  # noqa: BLE001
        log.exception("security alert event")
    try:
        from mmn.services.mailer import MailContent, send_mail

        if not (await get_setting(db, "mail")).get("enabled"):
            return
        admins = (await db.execute(select(User).where(User.role == Role.admin, User.is_active.is_(True)))).scalars().all()
        by_lang: dict[str, list[str]] = {}
        for u in admins:
            if u.email:
                by_lang.setdefault(u.language if u.language in ("en", "nl") else "en", []).append(u.email)
        if not by_lang:
            return
        if link is None:
            from mmn.services.links import public_base_url

            base = await public_base_url(db)
            link = f"{base}/ai" if base else None
        app = (await get_setting(db, "general"))["app_name"]
        for lang, to in by_lang.items():
            title = t(lang, f"security.{key}.title", **params)
            await send_mail(db, to, MailContent(
                subject=t(lang, "security.mail.subject", app=app, title=title), title=title,
                paragraphs=[t(lang, f"security.{key}.body", **params)], muted=[], button_url=link,
                button_label=t(lang, "security.mail.button", app=app) if link else None), lang)
    except Exception:  # noqa: BLE001 - an alert must never break the caller
        log.exception("security alert mail")


_UNLOCK_ASKED: dict[str, float] = {}
UNLOCK_NOTICE_SECONDS = 15 * 60


async def unlock_request(db: AsyncSession, token_id: str, token_name: str) -> bool:
    """A locked AI connection tried to work: ask the admins to unlock it (at most once per 15 minutes per
    token). Returns whether a notice went out."""
    import time

    now = time.monotonic()
    last = _UNLOCK_ASKED.get(token_id)
    if last is not None and now - last < UNLOCK_NOTICE_SECONDS:
        return False
    _UNLOCK_ASKED[token_id] = now
    from mmn.services.links import public_base_url

    base = await public_base_url(db)
    await security_alert(db, "unlock_request", f"{base}/ai" if base else None, name=token_name)
    return True
