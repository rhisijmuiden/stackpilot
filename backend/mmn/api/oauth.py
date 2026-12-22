"""OAuth 2.1 authorization server for MCP clients (Claude, ChatGPT, Copilot, ...).

* Discovery: RFC 9728 protected-resource metadata and RFC 8414 authorization-server metadata.
* Dynamic client registration (RFC 7591) for public clients, and Client ID Metadata Documents (CIMD): a client
  may use the https URL of a JSON document describing it as its client_id (MCP 2025-11-25 and later).
* The authorization response carries `iss` (RFC 9207).
* Authorization code flow with PKCE (S256 only). The user approves on a consent page in the app,
  and chooses which scopes the AI client gets.
* Access tokens are API tokens of kind "oauth"; refresh tokens rotate on every use.

Security phase 0 (F0.3): access tokens live 15 minutes; a refresh token family lives 7 days without use and 30
days at most. Using a refresh token that was already rotated revokes the whole family (it was stolen). Dynamic
client registration only works while an admin opened the registration window; CIMD client ids only from
allowed hosts (or while the window is open). Clients that are already registered keep working.
"""

from __future__ import annotations

import base64
import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.api.deps import client_ip, current_user, require_stepup
from mmn.api.tokens import ADMIN_ONLY_SCOPES, SCOPES, TOKEN_PREFIX
from mmn.db import get_db
from mmn.models import ApiToken, OAuthClient, OAuthCode, OAuthUsedRefresh, Role, User
from mmn.security import hash_token, new_token
from mmn.services.audit import audit
from mmn.services.links import public_base_url

router = APIRouter(tags=["oauth"])

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)  # idle: every rotation starts it again
REFRESH_MAX = timedelta(days=30)  # absolute, from the start of the family
REFRESH_GRACE = timedelta(seconds=30)  # a retry of the same refresh by the same client is not theft
CODE_TTL = timedelta(minutes=10)


def _err(error: str, desc: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": desc}, status_code=code,
                        headers={"Cache-Control": "no-store"})


async def _base(db: AsyncSession, request: Request) -> str:
    return await public_base_url(db, request)


# ------------------------------------------------------------------ discovery
async def resource_metadata(request: Request, db: AsyncSession = Depends(get_db)):
    base = await _base(db, request)
    return {"resource": f"{base}/mcp", "authorization_servers": [base],
            "scopes_supported": list(SCOPES), "bearer_methods_supported": ["header"],
            "resource_name": "Stackpilot"}


async def as_metadata(request: Request, db: AsyncSession = Depends(get_db)):
    base = await _base(db, request)
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "scopes_supported": list(SCOPES),
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "service_documentation": f"{base}/help/mcp",
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }


for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/{rest:path}"):
    router.add_api_route(path, resource_metadata, methods=["GET"], include_in_schema=False)
for path in ("/.well-known/oauth-authorization-server", "/.well-known/oauth-authorization-server/{rest:path}",
             "/.well-known/openid-configuration"):
    router.add_api_route(path, as_metadata, methods=["GET"], include_in_schema=False)


# ------------------------------------------------------------------ registration
class RegisterIn(BaseModel):
    redirect_uris: list[str] = Field(min_length=1, max_length=10)
    client_name: str | None = Field(default=None, max_length=200)
    client_uri: str | None = Field(default=None, max_length=500)
    token_endpoint_auth_method: str | None = "none"
    grant_types: list[str] | None = None
    response_types: list[str] | None = None
    scope: str | None = None


def _valid_redirect(uri: str) -> bool:
    u = urlparse(uri)
    if u.fragment:
        return False
    if u.scheme == "https" and u.netloc:
        return True
    if u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"):
        return True
    # Native apps (e.g. VS Code) may use a private-use scheme such as vscode://...
    return bool(u.scheme) and u.scheme not in ("http", "javascript", "data", "file", "vbscript", "about")


async def registration_open(db: AsyncSession) -> bool:
    from mmn.services.settings_store import get_setting

    until = (await get_setting(db, "security")).get("registration_open_until")
    if not until:
        return False
    try:
        when = datetime.fromisoformat(str(until))
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when > datetime.now(UTC)


async def cimd_host_allowed(db: AsyncSession, client_id: str) -> bool:
    from mmn.services.settings_store import get_setting

    host = (urlparse(client_id).hostname or "").lower().rstrip(".")
    for allowed in (await get_setting(db, "security")).get("cimd_allowed_hosts") or []:
        a = str(allowed).lower().strip().rstrip(".")
        if a and (host == a or host.endswith("." + a)):
            return True
    return await registration_open(db)


@router.post("/oauth/register", status_code=201, include_in_schema=False)
async def register(body: RegisterIn, request: Request, db: AsyncSession = Depends(get_db)):
    if not await registration_open(db):
        await audit(db, "oauth.register", source="mcp", target=body.client_name, ip=client_ip(request), success=False,
                    error="registration_closed")
        await db.commit()
        return JSONResponse({"error": "registration_closed",
                             "error_description": "Client registration is closed. An admin opens it in Stackpilot "
                                                  "(Settings, Security) for 10 minutes."}, status_code=403,
                            headers={"Cache-Control": "no-store"})
    bad = [u for u in body.redirect_uris if not _valid_redirect(u)]
    if bad:
        return _err("invalid_redirect_uri", f"redirect URI not allowed: {bad[0]}")
    client = OAuthClient(client_id="mmnc_" + new_token(18), client_name=(body.client_name or "MCP client")[:200],
                         redirect_uris=body.redirect_uris, client_uri=body.client_uri)
    db.add(client)
    await audit(db, "oauth.register", source="mcp", target=client.client_name, ip=client_ip(request),
                client_id=client.client_id)
    await db.commit()
    return JSONResponse({
        "client_id": client.client_id, "client_name": client.client_name,
        "redirect_uris": client.redirect_uris, "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "client_id_issued_at": int(client.created_at.timestamp()) if client.created_at else None,
    }, status_code=201)


# ------------------------------------------------------------------ Client ID Metadata Documents
CIMD_MAX_BYTES = 64 * 1024
CIMD_REFRESH = timedelta(hours=24)


class CimdError(Exception):
    pass


def _public_https_url(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and bool(u.hostname) and bool(u.path and u.path != "/") and not u.fragment \
        and not u.username and not u.password and ".." not in u.path.split("/")


async def _check_public_host(host: str, port: int) -> None:
    """Refuse metadata URLs that point into the local network (SSRF)."""
    import asyncio
    import ipaddress
    import socket

    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise CimdError(f"cannot resolve {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise CimdError("the client metadata URL points to a private or local address")


async def fetch_client_metadata(url: str) -> dict:
    import httpx

    u = urlparse(url)
    await _check_public_host(u.hostname or "", u.port or 443)
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as http, \
                http.stream("GET", url, headers={"Accept": "application/json"}) as r:
            if r.status_code != 200:
                raise CimdError(f"client metadata document answered HTTP {r.status_code}")
            body = b""
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > CIMD_MAX_BYTES:
                    raise CimdError("client metadata document is too large")
    except httpx.HTTPError as e:
        raise CimdError(f"cannot fetch the client metadata document: {type(e).__name__}") from e
    try:
        import json

        doc = json.loads(body)
    except ValueError as e:
        raise CimdError("client metadata document is not JSON") from e
    if not isinstance(doc, dict) or doc.get("client_id") != url:
        raise CimdError("client_id in the metadata document does not match its URL")
    uris = doc.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > 10 or not all(isinstance(x, str) for x in uris):
        raise CimdError("the metadata document needs redirect_uris")
    if any(not _valid_redirect(x) for x in uris):
        raise CimdError("a redirect URI in the metadata document is not allowed")
    if doc.get("token_endpoint_auth_method", "none") != "none" or "client_secret" in doc:
        raise CimdError("only public clients (token_endpoint_auth_method none) are supported")
    return doc


async def get_client(db: AsyncSession, client_id: str) -> OAuthClient | None:
    """A registered client, or for an https client_id its metadata document (fetched and cached for a day)."""
    client = await db.get(OAuthClient, client_id) if client_id else None
    if not client_id.startswith("https://"):
        return client
    if not _public_https_url(client_id) or len(client_id) > 512:
        return None
    if client is None and not await cimd_host_allowed(db, client_id):
        return None  # a new CIMD client from a host that is not allowed
    now = datetime.now(UTC)
    if client is not None and client.fetched_at and client.fetched_at > now - CIMD_REFRESH:
        return client
    try:
        doc = await fetch_client_metadata(client_id)
    except CimdError:
        return client if client is not None and client.fetched_at and client.fetched_at > now - 7 * CIMD_REFRESH \
            else None
    name = str(doc.get("client_name") or urlparse(client_id).hostname or "MCP client")[:200]
    client_uri = doc.get("client_uri") if isinstance(doc.get("client_uri"), str) else None
    if client is None:
        client = OAuthClient(client_id=client_id, client_name=name, redirect_uris=list(doc["redirect_uris"]),
                             client_uri=(client_uri or None) and client_uri[:500], source="cimd", fetched_at=now)
        db.add(client)
    else:
        client.client_name, client.redirect_uris, client.fetched_at = name, list(doc["redirect_uris"]), now
        client.client_uri = (client_uri or None) and client_uri[:500]
    await db.commit()
    return client


# ------------------------------------------------------------------ authorize
@router.get("/oauth/authorize", include_in_schema=False)
async def authorize(request: Request, db: AsyncSession = Depends(get_db)):
    q = request.query_params
    client = await get_client(db, q.get("client_id", ""))
    redirect_uri = q.get("redirect_uri", "")
    if client is None:
        return _err("invalid_client", "unknown client_id")
    if redirect_uri not in client.redirect_uris:
        return _err("invalid_request", "redirect_uri is not registered for this client")
    if q.get("response_type") != "code" or q.get("code_challenge_method") != "S256" or not q.get("code_challenge"):
        sep = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(f"{redirect_uri}{sep}" + urlencode({
            "error": "invalid_request", "error_description": "response_type=code with PKCE S256 is required",
            **({"state": q["state"]} if q.get("state") else {})}), status_code=302)
    base = await _base(db, request)
    return RedirectResponse(f"{base}/connect/consent?{request.url.query}", status_code=302)


@router.get("/api/oauth/clients/{client_id:path}")
async def client_info(client_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    client = await get_client(db, client_id)
    if client is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    allowed = [s for s in SCOPES if user.role == Role.admin or s not in ADMIN_ONLY_SCOPES]
    return {"client_id": client.client_id, "client_name": client.client_name, "client_uri": client.client_uri,
            "redirect_hosts": sorted({urlparse(u).netloc or urlparse(u).scheme for u in client.redirect_uris}),
            "scopes": [{"scope": s, "description": SCOPES[s]} for s in allowed]}


class ApproveIn(BaseModel):
    client_id: str
    redirect_uri: str
    code_challenge: str = Field(min_length=43, max_length=128)
    state: str | None = Field(default=None, max_length=2000)
    resource: str | None = Field(default=None, max_length=500)
    scopes: list[str] = Field(default_factory=lambda: ["read"])
    # None = all customers; otherwise the AI app only sees these customers.
    customer_ids: list[str] | None = Field(default=None, max_length=500)
    approve: bool = True


@router.post("/api/oauth/approve")
async def approve(body: ApproveIn, request: Request, db: AsyncSession = Depends(get_db),
                  user: User = Depends(current_user), _stepup: None = Depends(require_stepup(
                      "oauth.connect", when=lambda p: not isinstance(p, dict) or p.get("approve", True) is not False))):
    client = await get_client(db, body.client_id)
    if client is None or body.redirect_uri not in client.redirect_uris:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="invalid_client")
    sep = "&" if "?" in body.redirect_uri else "?"
    state = {"state": body.state} if body.state else {}
    state["iss"] = await _base(db, request)  # RFC 9207
    if not body.approve:
        await audit(db, "oauth.deny", user=user, target=client.client_name, ip=client_ip(request))
        await db.commit()
        return {"redirect": f"{body.redirect_uri}{sep}" + urlencode({"error": "access_denied", **state})}
    scopes = sorted({s for s in body.scopes if s in SCOPES} | {"read"})
    if user.role != Role.admin:
        scopes = [s for s in scopes if s not in ADMIN_ONLY_SCOPES]
    from mmn.api.tokens import clean_customer_ids

    customer_ids = await clean_customer_ids(db, body.customer_ids)
    code = new_token(32)
    db.add(OAuthCode(code_hash=hash_token(code), client_id=client.client_id, user_id=user.id,
                     customer_ids=customer_ids,
                     redirect_uri=body.redirect_uri, scopes=scopes, code_challenge=body.code_challenge,
                     resource=body.resource, expires_at=datetime.now(UTC) + CODE_TTL))
    await audit(db, "oauth.approve", user=user, target=client.client_name, ip=client_ip(request), scopes=scopes)
    await db.commit()
    return {"redirect": f"{body.redirect_uri}{sep}" + urlencode({"code": code, **state})}


# ------------------------------------------------------------------ token
def _issue(db: AsyncSession, user_id: str, client: OAuthClient, scopes: list[str],
           customer_ids: list[str] | None = None, tool_profile: dict | None = None, *,
           old: ApiToken | None = None) -> dict:
    """A new access + refresh token. On a refresh (``old``) the family, its start and the lock state carry over."""
    access, refresh = TOKEN_PREFIX + new_token(32), "mmnr_" + new_token(32)
    now = datetime.now(UTC)
    family = (old.refresh_family if old is not None else None) or new_token(16)[:32]
    started = (old.family_started_at if old is not None else None) or now
    refresh_expires = min(now + REFRESH_TTL, started + REFRESH_MAX)
    db.add(ApiToken(user_id=user_id, name=client.client_name, token_hash=hash_token(access), prefix=access[:12],
                    scopes=scopes, kind="oauth", oauth_client_id=client.client_id, customer_ids=customer_ids,
                    tool_profile=tool_profile,
                    expires_at=now + ACCESS_TTL, refresh_hash=hash_token(refresh),
                    refresh_expires_at=refresh_expires, refresh_family=family, family_started_at=started,
                    unlocked_until=old.unlocked_until if old is not None else None,
                    read_while_locked=bool(old.read_while_locked) if old is not None else False,
                    locked_reason=old.locked_reason if old is not None else None,
                    locked_at=old.locked_at if old is not None else None,
                    commands_until=old.commands_until if old is not None else None,
                    commands_customers=list(old.commands_customers) if old is not None and old.commands_customers
                    is not None else None))
    return {"access_token": access, "token_type": "Bearer", "expires_in": int(ACCESS_TTL.total_seconds()),
            "refresh_token": refresh, "scope": " ".join(scopes)}


@router.post("/oauth/token", include_in_schema=False)
async def token(request: Request, db: AsyncSession = Depends(get_db), grant_type: str = Form(...),
                code: str | None = Form(None), redirect_uri: str | None = Form(None),
                client_id: str | None = Form(None), code_verifier: str | None = Form(None),
                refresh_token: str | None = Form(None)):
    client = await get_client(db, client_id or "")
    if client is None:
        return _err("invalid_client", "unknown client_id", 401)
    if grant_type == "authorization_code":
        row = await db.get(OAuthCode, hash_token(code or ""))
        if row is None or row.client_id != client.client_id or row.expires_at < datetime.now(UTC):
            return _err("invalid_grant", "code is invalid or expired")
        await db.delete(row)  # single use
        if row.redirect_uri != redirect_uri:
            await db.commit()
            return _err("invalid_grant", "redirect_uri mismatch")
        digest = base64.urlsafe_b64encode(hashlib.sha256((code_verifier or "").encode()).digest()).decode().rstrip("=")
        if digest != row.code_challenge:
            await db.commit()
            return _err("invalid_grant", "PKCE verification failed")
        result = _issue(db, row.user_id, client, row.scopes, row.customer_ids)
        await audit(db, "oauth.token", source="mcp", target=client.client_name, ip=client_ip(request))
        await db.commit()
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    if grant_type == "refresh_token":
        rhash = hash_token(refresh_token or "")
        old = (await db.execute(select(ApiToken).where(ApiToken.refresh_hash == rhash))).scalar_one_or_none()
        if old is None:
            used = await db.get(OAuthUsedRefresh, rhash)
            if used is not None and not _refresh_retry(used, client.client_id):
                await _refresh_reuse(db, used, request)
                await db.commit()
            return _err("invalid_grant", "refresh token is invalid")
        now = datetime.now(UTC)
        if (old.revoked or old.oauth_client_id != client.client_id
                or (old.refresh_expires_at and old.refresh_expires_at < now)
                or (old.family_started_at and old.family_started_at + REFRESH_MAX < now)
                or not old.user.is_active):
            return _err("invalid_grant", "refresh token is invalid")
        if not old.refresh_family:  # issued before v0.34.0: starts a family now
            old.refresh_family, old.family_started_at = new_token(16)[:32], now
        db.add(OAuthUsedRefresh(hash=rhash, family=old.refresh_family, used_at=now, client_id=client.client_id,
                                ip=(client_ip(request) or None)))
        old.revoked, old.refresh_hash = True, None
        result = _issue(db, old.user_id, client, list(old.scopes),
                        list(old.customer_ids) if old.customer_ids is not None else None,
                        dict(old.tool_profile) if old.tool_profile else None, old=old)
        await db.commit()
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    return _err("unsupported_grant_type", grant_type)


def _refresh_retry(used: OAuthUsedRefresh, client_id: str) -> bool:
    """A client that lost the answer to its refresh (a timeout, two requests at once) sends the old refresh token
    again. Within REFRESH_GRACE of the rotation, from the same client, that is not treated as theft: it gets
    invalid_grant (the new tokens are never handed out twice, so the grace gives nothing away) but the family is
    not revoked. The address is not compared: claude.ai refreshes from a pool of outgoing addresses, so a retry
    from another one would break a legitimate connection. It is kept in ``used.ip`` for the audit log."""
    used_at = used.used_at if used.used_at.tzinfo else used.used_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - used_at <= REFRESH_GRACE and used.client_id == client_id


async def _refresh_reuse(db: AsyncSession, used: OAuthUsedRefresh, request: Request) -> None:
    """A rotated refresh token came back: someone kept a copy. Revoke the whole family and alert the admins."""
    from sqlalchemy import update

    from mmn.services import ai_notify

    toks = []
    if used.family:
        toks = (await db.execute(select(ApiToken).where(ApiToken.refresh_family == used.family))).scalars().all()
        await db.execute(update(ApiToken).where(ApiToken.refresh_family == used.family)
                         .values(revoked=True, refresh_hash=None, locked_reason="refresh_reuse",
                                 locked_at=datetime.now(UTC)))
    name = toks[0].name if toks else "?"
    await audit(db, "oauth.refresh_reuse", source="mcp", target=name, ip=client_ip(request), success=False,
                family=used.family, revoked=len(toks))
    await ai_notify.security_alert(db, "refresh_reuse", name=name, ip=client_ip(request) or "?")


@router.post("/oauth/revoke", include_in_schema=False)
async def revoke(db: AsyncSession = Depends(get_db), token: str = Form(...)):
    h = hash_token(token)
    tok = (await db.execute(select(ApiToken).where((ApiToken.token_hash == h) | (ApiToken.refresh_hash == h))
                            )).scalar_one_or_none()
    if tok is not None:
        tok.revoked = True
        await db.commit()
    return JSONResponse({}, status_code=200)
