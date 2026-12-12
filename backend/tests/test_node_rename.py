"""A machine's display name follows its host name (unless changed by hand) and can be changed over MCP."""

from __future__ import annotations

from test_customers import _call, _machine
from test_mcp import _init

from mmn.models import Node
from mmn.services import agent_hub


def _node(name: str, hostname: str | None) -> Node:
    return Node(environment_id="x", name=name, hostname=hostname, capabilities=[], info={}, metrics={}, updates={},
                governor={})


def test_name_from_hostname():
    assert agent_hub.name_from_hostname("pc-schuur") == "pc-schuur"
    assert agent_hub.name_from_hostname("srv01.corp.example") == "srv01"
    assert agent_hub.name_from_hostname("weird host!") == "weird-host-"
    assert agent_hub.name_from_hostname(None) == "node"


def test_display_name_follows_a_renamed_machine():
    n = _node("DESKTOP-9QE2088", "DESKTOP-9QE2088")
    agent_hub._hello_fields(n, {"hostname": "pc-schuur", "os": "windows"})
    assert (n.name, n.hostname) == ("pc-schuur", "pc-schuur")

    # A full name: the display name is the first label, and it keeps following later renames.
    n = _node("srv01", "srv01.corp.example")
    agent_hub._hello_fields(n, {"hostname": "srv02.corp.example", "os": "linux"})
    assert (n.name, n.hostname) == ("srv02", "srv02.corp.example")


def test_hand_made_name_is_kept():
    n = _node("Reception PC", "DESKTOP-9QE2088")
    agent_hub._hello_fields(n, {"hostname": "pc-balie", "os": "windows"})
    assert (n.name, n.hostname) == ("Reception PC", "pc-balie")
    # Only the case or the domain differs: no rename.
    n = _node("dc01", "dc01")
    agent_hub._hello_fields(n, {"hostname": "DC01.corp.example", "os": "windows"})
    assert (n.name, n.hostname) == ("dc01", "DC01.corp.example")
    # An agent that sends no host name changes nothing.
    n = _node("DESKTOP-9QE2088", "DESKTOP-9QE2088")
    agent_hub._hello_fields(n, {"os": "windows"})
    assert (n.name, n.hostname) == ("DESKTOP-9QE2088", "DESKTOP-9QE2088")


async def test_rename_over_mcp_and_api(admin_client, client):
    c = admin_client
    env = (await c.post("/api/customers", json={"name": "Rename BV"})).json()
    nid = await _machine(env["id"], "DESKTOP-ABC1234", kind="windows", role="workstation", hostname="pc-schuur")
    r = await c.post("/api/tokens", json={"name": "rename-ops", "scopes": ["read", "nodes"]})
    assert r.status_code == 201, r.text
    tok = r.json()["token"]
    await _init(client, tok)

    # The machine can be found by its (new) host name as well.
    data, err = await _call(client, tok, "get_node", {"node": "pc-schuur"})
    assert err is None and data["id"] == nid

    data, err = await _call(client, tok, "rename_node", {"node": "DESKTOP-ABC1234", "name": "Workshop PC"})
    assert err is None, err
    assert data == {"id": nid, "old_name": "DESKTOP-ABC1234", "name": "Workshop PC", "hostname": "pc-schuur",
                    "follows_hostname": False}
    data, err = await _call(client, tok, "rename_node", {"node": nid, "name": "bad/name"})
    assert data is None and "name" in err
    # Empty: back to the host name, which it then follows.
    data, err = await _call(client, tok, "rename_node", {"node": nid})
    assert err is None and data["name"] == "pc-schuur" and data["follows_hostname"] is True

    # The web interface: an empty name also means "use the host name".
    r = await c.patch(f"/api/nodes/{nid}", json={"name": "Shed"})
    assert r.status_code == 200 and r.json()["name"] == "Shed"
    r = await c.patch(f"/api/nodes/{nid}", json={"name": ""})
    assert r.status_code == 200 and r.json()["name"] == "pc-schuur"
    assert (await c.patch(f"/api/nodes/{nid}", json={"name": "a<b"})).status_code == 422
    assert (await c.delete(f"/api/nodes/{nid}")).status_code == 204  # keep the server totals of later tests clean


async def test_names_are_not_taken_over(admin_client, client):
    from mmn.db import sessionmaker

    c = admin_client
    a = (await c.post("/api/customers", json={"name": "Collision A"})).json()
    b = (await c.post("/api/customers", json={"name": "Collision B"})).json()
    dc = await _machine(a["id"], "dc-collide", hostname="dc-collide")
    pc = await _machine(b["id"], "DESKTOP-ZZZ9999", kind="windows", hostname="DESKTOP-ZZZ9999")

    # An agent that suddenly reports another machine's name (even of another customer) keeps its own display name.
    async with sessionmaker()() as db:
        n = await db.get(Node, pc)
        await agent_hub._apply_hello(db, n, {"hostname": "DC-COLLIDE", "os": "windows"})
        assert (n.name, n.hostname) == ("DESKTOP-ZZZ9999", "DC-COLLIDE")
        await db.commit()

    r = await c.post("/api/tokens", json={"name": "collide-ops", "scopes": ["read", "nodes"]})
    tok = r.json()["token"]
    await _init(client, tok)
    # By name the real machine is found; its host name is now shared, so that lookup is refused instead of guessed.
    data, err = await _call(client, tok, "get_node", {"node": "dc-collide"})
    assert err is None and data["id"] == dc
    data, err = await _call(client, tok, "rename_node", {"node": pc, "name": "DC-Collide"})
    assert data is None and "already called" in err
    r = await c.patch(f"/api/nodes/{pc}", json={"name": "dc-collide"})
    assert r.status_code == 409 and r.json()["detail"] == "node_name_in_use"
    # Two machines with the same host name and no matching display name: refused, use the id.
    async with sessionmaker()() as db:
        (await db.get(Node, dc)).name = "Domain controller"
        await db.commit()
    data, err = await _call(client, tok, "get_node", {"node": "dc-collide"})
    assert data is None and "more than one machine" in err
    for nid in (dc, pc):
        assert (await c.delete(f"/api/nodes/{nid}")).status_code == 204
