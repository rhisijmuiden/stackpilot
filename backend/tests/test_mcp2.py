"""MCP 2.0: tool profiles, scope filtering, paging, guides, jobs, prompts, the 2026-07-28 protocol and CIMD."""

from __future__ import annotations

import json

HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json",
           "mcp-protocol-version": "2025-06-18"}


async def _rpc(c, token, method, params=None, id_=1):
    return await c.post("/mcp/", headers={**HEADERS, "authorization": f"Bearer {token}"},
                        json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}})


async def _init(c, token):
    r = await _rpc(c, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                            "clientInfo": {"name": "test", "version": "1"}})
    assert r.status_code == 200, r.text
    return r.json()


MODERN = "2026-07-28"


async def _token(c, **body):
    r = await c.post("/api/tokens", json={"name": body.pop("name", "t"), **body})
    assert r.status_code == 201, r.text
    return r.json()


async def _tools(client, token) -> dict:
    await _init(client, token)
    r = await _rpc(client, token, "tools/list", id_=2)
    assert r.status_code == 200, r.text
    return {t["name"]: t for t in r.json()["result"]["tools"]}


async def _call(client, token, name, args, id_=9):
    res = (await _rpc(client, token, "tools/call", {"name": name, "arguments": args}, id_)).json()["result"]
    if res.get("isError"):
        return None, res["content"][0]["text"]
    return res.get("structuredContent") or json.loads(res["content"][0]["text"]), None


async def test_scopes_and_profiles_limit_the_tool_list(admin_client, client):
    c = admin_client
    all_scopes = [s["scope"] for s in (await c.get("/api/tokens/scopes")).json()]
    full = await _token(c, name="full", scopes=all_scopes)
    tools = await _tools(client, full["token"])
    assert {"run_command", "list_guests", "list_unifi_clients", "m365_user_action"} <= set(tools)

    # Profile "network": only core plus the network area.
    net = await _token(c, name="net", scopes=all_scopes, tool_profile={"areas": ["network"], "preset": "network"})
    assert net["tool_profile"]["areas"] == ["network"]
    tools = await _tools(client, net["token"])
    assert {"list_customers", "get_job", "get_guide", "list_unifi_clients", "get_firewall"} <= set(tools)
    assert not {"list_guests", "run_command", "m365_user_action", "list_tickets"} & set(tools)
    # A tool outside the profile is refused, also when the client calls it anyway.
    data, err = await _call(client, net["token"], "list_guests", {})
    assert data is None and "tool profile" in err

    # Read only: no tool that changes anything.
    ro = await c.put(f"/api/tokens/{full['id']}/profile", json={"preset": "everything", "read_only": True})
    assert ro.status_code == 200 and ro.json()["tool_profile"]["read_only"] is True
    tools = await _tools(client, full["token"])
    assert "list_guests" in tools and "run_command" not in tools and "guest_power" not in tools
    # emergency_stop (security phase 0) is always there, whatever the profile.
    assert all(t["annotations"]["readOnlyHint"] for n, t in tools.items() if n != "emergency_stop")
    # Back to every tool.
    r = await c.put(f"/api/tokens/{full['id']}/profile", json={"preset": "everything"})
    assert r.json()["tool_profile"] is None
    assert "run_command" in await _tools(client, full["token"])

    assert (await c.put(f"/api/tokens/{full['id']}/profile", json={"preset": "nope"})).status_code == 400
    assert (await c.put(f"/api/tokens/{full['id']}/profile",
                        json={"preset": "custom", "areas": ["bogus"]})).status_code == 400

    prof = (await c.get("/api/tokens/profiles")).json()
    by_key = {p["key"]: p for p in prof["presets"]}
    assert by_key["everything"]["tools"] == prof["total"]["tools"]
    assert by_key["network"]["tokens"] < by_key["daily"]["tokens"] < prof["total"]["tokens"]
    assert by_key["daily"]["read_only"]["tools"] < by_key["daily"]["tools"]
    assert {a["key"] for a in prof["areas"]} >= {"core", "proxmox", "network", "hub"}


async def test_schemas_titles_and_hints(admin_client, client):
    tok = await _token(admin_client, name="schemas", scopes=["read", "m365"])
    tools = await _tools(client, tok["token"])
    g = tools["list_guests"]
    assert g["title"] == "List guests"
    props = g["inputSchema"]["properties"]
    # Compact: no generated titles, optional parameters without anyOf/null.
    assert props["customer"] == {"type": "string"} and "title" not in g["inputSchema"]
    assert {"limit", "cursor"} <= set(props)
    assert g["outputSchema"]["properties"]["items"]["items"]["properties"]["vmid"]
    assert tools["list_m365_users"]["annotations"]["openWorldHint"] is True
    assert tools["list_guests"]["annotations"]["openWorldHint"] is False


async def test_list_tools_are_paged(admin_client, client):
    c = admin_client
    for i in range(3):
        assert (await c.post("/api/customers", json={"name": f"Paging {i}"})).status_code in (200, 201)
    tok = await _token(c, name="pages", scopes=["read"])
    await _init(client, tok["token"])
    data, err = await _call(client, tok["token"], "list_customers", {"limit": 2})
    assert err is None, err
    assert data["count"] == 2 and data["has_more"] is True and data["total"] >= 3
    seen = [x["name"] for x in data["items"]]
    while data["next_cursor"]:
        data, err = await _call(client, tok["token"], "list_customers", {"limit": 2, "cursor": data["next_cursor"]})
        assert err is None, err
        seen += [x["name"] for x in data["items"]]
    assert len(seen) == len(set(seen)) == data["total"]
    data, err = await _call(client, tok["token"], "list_customers", {"cursor": "not-a-cursor"})
    assert data is None and "cursor" in err


async def test_guides_jobs_prompts_and_resources(admin_client, client):
    tok = await _token(admin_client, name="guides", scopes=["read", "backups"])
    await _init(client, tok["token"])
    data, err = await _call(client, tok["token"], "get_guide", {"area": "backup"})
    assert err is None and "list_backup_coverage" in data["guide"]
    assert "list_backup_coverage" in data["your_tools"] and "restore_guest" not in data["your_tools"]
    data, err = await _call(client, tok["token"], "get_guide", {"area": "nope"})
    assert "unknown area" in err
    data, err = await _call(client, tok["token"], "get_job", {"job_id": "nope"})
    assert "no job" in err

    prompts = (await _rpc(client, tok["token"], "prompts/list", id_=3)).json()["result"]["prompts"]
    assert {"morning_round", "customer_check", "plan_maintenance", "investigate_incident", "backup_check"} <= {
        p["name"] for p in prompts}
    got = (await _rpc(client, tok["token"], "prompts/get",
                      {"name": "customer_check", "arguments": {"customer": "Home"}}, 4)).json()["result"]
    assert "get_customer_context" in got["messages"][0]["content"]["text"]
    res = (await _rpc(client, tok["token"], "resources/read", {"uri": "stackpilot://guide/network"}, 5)).json()
    assert "get_unifi_overview" in res["result"]["contents"][0]["text"]


async def test_instructions_are_short(admin_client, client):
    tok = await _token(admin_client, name="instr", scopes=["read"])
    init = await _init(client, tok["token"])
    text = init["result"]["instructions"]
    assert len(text) < 4000 and "get_guide" in text and "pending_approval" in text


async def test_modern_protocol(admin_client, client):
    """MCP 2026-07-28: no session or initialize; every request carries its version and capabilities."""
    tok = await _token(admin_client, name="modern", scopes=["read"])
    meta = {"io.modelcontextprotocol/protocolVersion": MODERN, "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "modern-test", "version": "1"}}

    async def post(method, params, id_, name=None):
        headers = {"accept": "application/json, text/event-stream", "content-type": "application/json",
                   "mcp-protocol-version": MODERN, "mcp-method": method,
                   "authorization": f"Bearer {tok['token']}"}
        if name:
            headers["mcp-name"] = name
        r = await client.post("/mcp/", headers=headers,
                              json={"jsonrpc": "2.0", "id": id_, "method": method, "params": {**params, "_meta": meta}})
        assert r.status_code == 200, r.text
        return r.json()

    disc = await post("server/discover", {}, 1)
    assert MODERN in disc["result"]["supportedVersions"], disc
    listed = await post("tools/list", {}, 2)
    assert listed["result"]["cacheScope"] == "private" and listed["result"]["ttlMs"] == 60000
    assert "list_customers" in {t["name"] for t in listed["result"]["tools"]}
    called = await post("tools/call", {"name": "get_system_info", "arguments": {}}, 3, name="get_system_info")
    assert called["result"]["structuredContent"]["name"] == "Stackpilot", called
    toks = (await admin_client.get("/api/tokens")).json()
    assert next(t for t in toks if t["id"] == tok["id"])["last_client"]["name"] == "modern-test"


async def test_oauth_cimd(admin_client, client, monkeypatch):
    from mmn.api import oauth

    meta = (await client.get("/.well-known/oauth-authorization-server")).json()
    assert meta["client_id_metadata_document_supported"] is True
    assert meta["authorization_response_iss_parameter_supported"] is True

    url = "https://client.example.com/oauth/metadata.json"
    doc = {"client_id": url, "client_name": "Example AI", "redirect_uris": ["https://client.example.com/cb"],
           "token_endpoint_auth_method": "none"}
    calls = []

    async def fake_fetch(u):
        calls.append(u)
        if u != url:
            raise oauth.CimdError("nope")
        return doc

    monkeypatch.setattr(oauth, "fetch_client_metadata", fake_fetch)

    async def allow_host(db, client_id):  # security phase 0: CIMD hosts are allow-listed
        return client_id.startswith("https://client.example.com/")

    monkeypatch.setattr(oauth, "cimd_host_allowed", allow_host)
    q = {"client_id": url, "redirect_uri": "https://client.example.com/cb", "response_type": "code",
         "code_challenge": "x" * 43, "code_challenge_method": "S256", "state": "s1"}
    r = await client.get("/oauth/authorize", params=q, follow_redirects=False)
    assert r.status_code == 302 and "/connect/consent" in r.headers["location"], r.text
    info = await admin_client.get(f"/api/oauth/clients/{url}")
    assert info.status_code == 200 and info.json()["client_name"] == "Example AI"
    assert len(calls) == 1  # cached for a day
    bad = await client.get("/oauth/authorize", params={**q, "redirect_uri": "https://evil.example/cb"},
                           follow_redirects=False)
    assert bad.status_code == 400
    # A metadata document whose client_id does not match is refused.
    r = await client.get("/oauth/authorize", params={**q, "client_id": "https://other.example.com/m.json"},
                         follow_redirects=False)
    assert r.status_code == 400

    # Approving redirects with code, state and iss (RFC 9207).
    r = await admin_client.post("/api/oauth/approve", json={
        "client_id": url, "redirect_uri": "https://client.example.com/cb", "code_challenge": "x" * 43,
        "state": "s1", "scopes": ["read"]})
    assert r.status_code == 200, r.text
    assert "iss=" in r.json()["redirect"] and "state=s1" in r.json()["redirect"]


async def test_cimd_refuses_local_addresses():
    import pytest

    from mmn.api import oauth

    with pytest.raises(oauth.CimdError):
        await oauth.fetch_client_metadata("https://127.0.0.1/metadata.json")
    assert not oauth._public_https_url("http://client.example.com/m.json")
    assert not oauth._public_https_url("https://client.example.com/")
