"""v0.30.0: the Active work page. Everything Stackpilot tracks (task runs, runbook runs, transfers, agent jobs,
approvals, changes) in one list per customer as "[Customer] - Task", work items for longer work, the customer
filter and isolation, and the MCP tools."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from test_customers import _call, _machine
from test_gateway import _token
from test_mcp import _init

from mmn.db import sessionmaker
from mmn.models import AiApproval, Change, NodeJob, RunbookRun, ScheduledTask, TaskRun, Transfer
from mmn.services import activework


async def _seed(cust_a: str, cust_b: str) -> dict[str, str]:
    na = await _machine(cust_a, "plex-server-aw", kind="windows")
    nb = await _machine(cust_b, "srv-b-aw")
    now = datetime.now(UTC)
    async with sessionmaker()() as db:
        tr = Transfer(source_node_id=na, target_node_id=na, source_name="plex-server-aw", target_name="plex-server-aw",
                      source_paths=["D:\\Movies"], target_path="M:\\Movies", status="running", stage="receive")
        job = NodeJob(node_id=nb, kind="updates.apply", status="running", source="ui")
        copy_job = NodeJob(node_id=na, kind="copy.send", status="running", source="ui")
        old = NodeJob(node_id=nb, kind="agent.update", status="success", source="ui",
                      started_at=now - timedelta(days=3), finished_at=now - timedelta(days=3))
        rb = RunbookRun(runbook_name="Disk check", customer_id=cust_a, customer_name="x", status="waiting_input",
                        definition={"steps": [{"title": "Check"}, {"title": "Ask"}, {"title": "Fix"}]},
                        state=[{"status": "succeeded"}, {"status": "waiting_input"}, {"status": "pending"}],
                        current_step=1)
        task = ScheduledTask(name="Nightly apt AW", kind="ct_apt_upgrade", cron="0 3 * * *",
                             targets={"scope": "environments", "environment_ids": [cust_b]}, options={})
        db.add_all([tr, job, copy_job, old, rb, task])
        await db.flush()
        run = TaskRun(task_id=task.id, name="Nightly apt AW", kind="ct_apt_upgrade", status="failed",
                      customer_ids=[cust_b], results=[{"status": "failed"}], finished_at=now - timedelta(hours=1))
        ap = AiApproval(expires_at=now + timedelta(hours=4), status="pending", tool="reboot_node", risk="destructive",
                        fingerprint="aw", target="srv-b-aw", customer_ids=[cust_b], customer_names=["B"])
        ch = Change(customer_id=cust_a, title="Disk swap", status="planned", starts_at=now + timedelta(days=2),
                    ends_at=now + timedelta(days=2, hours=2))
        far = Change(customer_id=cust_a, title="Far away", status="planned", starts_at=now + timedelta(days=30),
                     ends_at=now + timedelta(days=30, hours=1))
        db.add_all([run, ap, ch, far])
        await db.commit()
        return {"transfer": tr.id, "job": job.id, "copy_job": copy_job.id, "old": old.id, "runbook": rb.id,
                "task": task.id, "run": run.id, "approval": ap.id, "change": ch.id, "far": far.id}


async def test_active_work_overview(admin_client, client):
    c = admin_client
    a = (await c.post("/api/customers", json={"name": "AW Home"})).json()
    b = (await c.post("/api/customers", json={"name": "AW Klant B"})).json()
    ids = await _seed(a["id"], b["id"])

    r = await c.get("/api/work")
    assert r.status_code == 200, r.text
    data = r.json()
    by_key = {i["key"]: i for i in data["items"]}
    t = by_key[f"transfer:{ids['transfer']}"]
    assert t["status"] == "running" and t["customer_name"] == "AW Home"
    assert t["display_title"] == "[AW Home] - plex-server-aw → plex-server-aw: D:\\Movies"
    assert f"node_job:{ids['copy_job']}" not in by_key  # shown as the transfer
    assert f"node_job:{ids['old']}" not in by_key  # finished long ago
    assert by_key[f"node_job:{ids['job']}"]["status"] == "running"
    rb = by_key[f"runbook_run:{ids['runbook']}"]
    assert rb["status"] == "waiting" and rb["waiting_on"] == "input" and rb["progress"] == 33 and rb["next_step"] == "Ask"
    assert by_key[f"task_run:{ids['run']}"]["status"] == "failed"
    task = by_key[f"task:{ids['task']}"]
    assert task["status"] == "planned" and task["next_at"] and task["customer_name"] == "AW Klant B"
    ap = by_key[f"approval:{ids['approval']}"]
    assert ap["status"] == "waiting" and ap["display_title"].startswith("[AW Klant B] - reboot_node")
    assert by_key[f"change:{ids['change']}"]["status"] == "planned"
    assert f"change:{ids['far']}" not in by_key  # beyond the 7-day horizon
    assert f"change:{ids['far']}" in {i["key"] for i in (await c.get("/api/work?horizon_days=40")).json()["items"]}
    # Running first, planned and finished later.
    order = [i["status"] for i in data["items"]]
    assert order.index("running") < order.index("planned")
    assert data["per_customer"]["AW Home"]["running"] >= 1

    # Filter on a customer, on a status and on a source.
    only_a = (await c.get(f"/api/work?customer_id={a['id']}")).json()["items"]
    assert only_a and all(i["customer_name"] in ("AW Home", "All customers") for i in only_a)
    waiting = (await c.get("/api/work?state=waiting")).json()["items"]
    assert waiting and all(i["status"] == "waiting" for i in waiting)
    assert {i["source"] for i in (await c.get("/api/work?source=transfer")).json()["items"]} == {"transfer"}
    assert (await c.get("/api/work?state=bogus")).status_code == 400
    # The customer switcher limits the page to that customer.
    sw = (await c.get("/api/work", headers={"x-stackpilot-customer": b["id"]})).json()["items"]
    assert sw and all(i["customer_name"] != "AW Home" for i in sw)

    badge = (await c.get("/api/work/badge")).json()
    assert badge["running"] >= 2 and badge["waiting"] >= 2


async def test_work_items_and_mcp(admin_client, client):
    c = admin_client
    a = (await c.post("/api/customers", json={"name": "AW Plex"})).json()
    b = (await c.post("/api/customers", json={"name": "AW Other"})).json()
    r = await c.post("/api/work/items", json={
        "customer_id": a["id"], "title": "Plex disk migration", "kind": "migration", "status": "in_progress",
        "next_step": "Add the 12 TB disk", "steps": [{"title": "Add 12 TB", "done": True}, {"title": "Move data"},
                                                     {"title": "Remove 3 TB disks"}, {"title": "Add 3x 12 TB"}]})
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["display_title"] == "[AW Plex] - Plex disk migration" and item["computed_progress"] == 25
    assert item["log"][0]["text"] == "created"
    rows = (await c.get("/api/work?source=work_item")).json()["items"]
    w = next(i for i in rows if i["id"] == item["id"])
    assert w["status"] == "running" and w["progress"] == 25 and w["next_step"] == "Add the 12 TB disk"
    bad = await c.post("/api/work/items", json={"customer_id": "nope", "title": "x"})
    assert bad.status_code == 400

    # MCP: a token with the work scope updates the item; one tied to another customer does not see it.
    token, _ = await _token(c, "claude-work", ["read", "work"])
    await _init(client, token)
    data, err = await _call(client, token, "save_work_item", {"item": "Plex disk", "status": "waiting",
                                                              "waiting_on": "Reinder: order the disk",
                                                              "note": "Disk ordered"})
    assert err is None, err
    assert data["status"] == "waiting" and data["log"][-1]["text"] == "Disk ordered"
    data, err = await _call(client, token, "save_work_item", {"title": "Mail migration", "customer": "AW Other",
                                                              "kind": "migration", "progress": 40})
    assert err is None, err
    data, err = await _call(client, token, "list_active_work", {"status": "waiting,running", "source": "work_item"})
    assert err is None, err
    titles = {i["display_title"]: i for i in data["items"]}
    assert titles["[AW Plex] - Plex disk migration"]["status"] == "waiting"
    assert titles["[AW Other] - Mail migration"]["progress"] == 40
    _, err = await _call(client, token, "save_work_item", {"title": "No customer"})
    assert err and "customer" in err
    _, err = await _call(client, token, "list_active_work", {"status": "bogus"})
    assert err

    limited, _ = await _token(c, "claude-work-b", ["read", "work"], customer_ids=[b["id"]])
    await _init(client, limited)
    data, err = await _call(client, limited, "list_active_work", {"source": "work_item"})
    assert err is None, err
    assert all(not i["display_title"].startswith("[AW Plex]") for i in data["items"])
    _, err = await _call(client, limited, "save_work_item", {"item": item["id"], "status": "done"})
    assert err

    # Read-only token: no work scope.
    ro, _ = await _token(c, "claude-ro-work", ["read"])
    await _init(client, ro)
    _, err = await _call(client, ro, "save_work_item", {"item": item["id"], "status": "done"})
    assert err

    # Done: finished, progress full, still in the recent list; deleting removes it.
    r = await c.put(f"/api/work/items/{item['id']}", json={**{k: item[k] for k in ("customer_id", "title", "kind")},
                                                          "status": "done", "progress": 60})
    assert r.status_code == 200 and r.json()["finished_at"] and r.json()["progress"] == 100
    done = next(i for i in (await c.get("/api/work?source=work_item")).json()["items"] if i["id"] == item["id"])
    assert done["status"] == "done"
    assert (await c.delete(f"/api/work/items/{item['id']}")).status_code == 204
    assert (await c.get(f"/api/work/items/{item['id']}")).status_code == 404


def test_display_title_and_status():
    assert activework.display_title("Home", "Plex") == "[Home] - Plex"
    assert activework.display_title(None, "Backup") == "[Stackpilot] - Backup"
    assert activework.work_status("in_progress") == "running"
    assert activework.work_status("cancelled") == "done"
