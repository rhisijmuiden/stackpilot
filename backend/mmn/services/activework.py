"""Active work (v0.30.0): one overview of everything that runs, waits or is planned, per customer.

Stackpilot already tracks a lot of work on its own: scheduled tasks and their runs, runbook runs, data transfers
between machines, agent jobs, deployments, AI approvals that wait for an admin, changes in the change calendar,
automatic recovery and the nightly checks. This module gathers all of that into one list of items with the same
shape, so the interface and the MCP tool ``list_active_work`` can show it as "[Customer] - Task" with a status.

Work Stackpilot cannot see by itself (a disk migration done in several sessions, a mail migration, a project) is
kept as a :class:`~mmn.models.WorkItem`, which an admin or an AI keeps up to date.

Every item has a normalised ``status``:

* ``running``  – busy right now
* ``waiting``  – waits for someone (an approval, input, a time, a person)
* ``blocked``  – cannot go on until something is solved
* ``planned``  – will start later (next run of a task, a planned change)
* ``failed``   – finished with an error within the recent window
* ``done``     – finished within the recent window
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.models import (
    AiApproval,
    BackupRun,
    Change,
    Deployment,
    DeploymentRun,
    Environment,
    NightlyRun,
    Node,
    NodeJob,
    RemediationAttempt,
    RunbookRun,
    ScheduledTask,
    TaskRun,
    Transfer,
    WorkItem,
    utcnow,
)
from mmn.services import tenancy

STATUSES = ("running", "waiting", "blocked", "planned", "failed", "done")
ACTIVE = ("running", "waiting", "blocked", "planned")
SOURCES = ("work_item", "task", "task_run", "runbook_run", "transfer", "node_job", "deployment", "approval", "change",
           "remediation", "nightly", "app_backup")

WORK_KINDS = ("migration", "project", "maintenance", "incident", "other")
WORK_STATUSES = ("planned", "in_progress", "waiting", "blocked", "done", "cancelled")
WORK_FINAL = {"done", "cancelled"}

# Agent jobs that another source already shows (a transfer, a deployment run).
_JOBS_SHOWN_ELSEWHERE = {"copy.send", "copy.receive", "deploy.run"}
_RUNBOOK_WAITING = {"waiting_approval", "waiting_input", "waiting_time", "waiting_job"}
_RUNBOOK_FINAL = {"succeeded", "failed", "cancelled"}
_REMEDIATION_ACTIVE = {"running", "waiting_approval", "verifying"}

ALL_CUSTOMERS = "All customers"
NO_CUSTOMER = "Stackpilot"


def _utc(v: datetime | None) -> datetime | None:
    if v is None:
        return None
    return (v if v.tzinfo else v.replace(tzinfo=UTC)).astimezone(UTC)


def _iso(v: datetime | None) -> str | None:
    v = _utc(v)
    return v.isoformat() if v else None


def display_title(customer_name: str | None, title: str) -> str:
    """The title in the form "[Customer] - Task"."""
    return f"[{customer_name or NO_CUSTOMER}] - {title}"


def work_status(s: str) -> str:
    """The normalised status of a work item."""
    return {"planned": "planned", "in_progress": "running", "waiting": "waiting", "blocked": "blocked",
            "done": "done", "cancelled": "done"}.get(s, "running")


def work_progress(w: WorkItem) -> int | None:
    if w.progress is not None:
        return max(0, min(100, int(w.progress)))
    steps = [s for s in (w.steps or []) if isinstance(s, dict)]
    if steps:
        return round(100 * sum(1 for s in steps if s.get("done")) / len(steps))
    return None


def work_item_out(w: WorkItem, customer_name: str | None = None) -> dict[str, Any]:
    name = customer_name
    return {"id": w.id, "customer_id": w.customer_id, "customer_name": name, "title": w.title,
            "display_title": display_title(name, w.title), "kind": w.kind, "status": w.status,
            "progress": w.progress, "computed_progress": work_progress(w), "description": w.description,
            "next_step": w.next_step, "waiting_on": w.waiting_on, "steps": w.steps or [], "links": w.links or [],
            "log": (w.log or [])[-50:], "due_at": _iso(w.due_at), "created_at": _iso(w.created_at),
            "created_by": w.created_by, "updated_at": _iso(w.updated_at), "updated_by": w.updated_by,
            "finished_at": _iso(w.finished_at)}


class _Ctx:
    """What every collector needs: customer names, which customer a node belongs to and the filter."""

    def __init__(self, customers: dict[str, str], nodes: dict[str, tuple[str, str]], customer_id: str | None):
        self.customers = customers
        self.nodes = nodes  # node id -> (name, customer id)
        self.customer_id = customer_id
        self.allowed = tenancy.allowed()

    def node_name(self, nid: str | None) -> str | None:
        return self.nodes.get(nid, (None, None))[0] if nid else None

    def node_customer(self, nid: str | None) -> str | None:
        return self.nodes.get(nid, (None, None))[1] if nid else None

    def visible(self, custs: set[str] | None, *, app_level: bool = False) -> bool:
        """``custs`` None: the work is for every customer (a task with scope all)."""
        if app_level:
            return self.allowed is None and self.customer_id is None
        if custs is not None and not custs:
            custs = None
        if self.customer_id and custs is not None and self.customer_id not in custs:
            return False
        if self.allowed is not None and custs is not None and not custs & self.allowed:
            return False
        return True

    def item(self, *, source: str, id: str, title: str, status: str, custs: set[str] | None, raw_status: str | None,
             app_level: bool = False, **extra: Any) -> dict[str, Any]:
        ids = sorted(custs) if custs else []
        if self.allowed is not None:
            ids = [c for c in ids if c in self.allowed]
        if app_level:
            name = NO_CUSTOMER
        elif not ids:
            name = ALL_CUSTOMERS
        elif len(ids) == 1:
            name = self.customers.get(ids[0], "?")
        else:
            name = ", ".join(sorted(self.customers.get(c, "?") for c in ids))
        out = {"key": f"{source}:{id}", "source": source, "id": id, "title": title, "status": status,
               "raw_status": raw_status, "customer_ids": ids, "customer_id": ids[0] if len(ids) == 1 else None,
               "customer_name": name, "all_customers": not ids and not app_level, "display_title": f"[{name}] - {title}",
               "progress": None, "started_at": None, "updated_at": None, "next_at": None, "finished_at": None,
               "detail": None, "waiting_on": None, "next_step": None, "link": None, "kind": None}
        for k, v in extra.items():
            out[k] = _iso(v) if isinstance(v, datetime) else v
        return out


def _finished_status(ok: bool) -> str:
    return "done" if ok else "failed"


async def _work_items(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(WorkItem).where(or_(WorkItem.status.not_in(WORK_FINAL),
                                                        WorkItem.finished_at >= since)))).scalars().all()
    out = []
    for w in rows:
        custs = {w.customer_id} if w.customer_id else None
        if not c.visible(custs):
            continue
        out.append(c.item(source="work_item", id=w.id, title=w.title, status=work_status(w.status), custs=custs,
                          raw_status=w.status, kind=w.kind, progress=work_progress(w), started_at=w.created_at,
                          updated_at=w.updated_at, finished_at=w.finished_at, next_at=w.due_at, detail=w.description,
                          waiting_on=w.waiting_on, next_step=w.next_step, link=f"/work?item={w.id}",
                          steps=w.steps or [], links=w.links or []))
    return out


async def _tasks(db: AsyncSession, c: _Ctx, since: datetime, horizon: datetime) -> list[dict[str, Any]]:
    from mmn.services.changes import task_customers
    from mmn.services.cron import cron_trigger
    from mmn.services.settings_store import get_setting

    tz = (await get_setting(db, "schedules")).get("timezone") or "UTC"
    node_env = {nid: v[1] for nid, v in c.nodes.items()}
    node_by_name = {v[0]: nid for nid, v in c.nodes.items()}
    tasks = (await db.execute(select(ScheduledTask))).scalars().all()
    by_id = {t.id: t for t in tasks}
    out: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    for t in tasks:
        if not t.enabled:
            continue
        custs = task_customers(t, node_env, node_by_name)
        if not c.visible(custs):
            continue
        try:
            nxt = cron_trigger(t.cron, timezone=tz).get_next_fire_time(None, now)
        except ValueError:
            continue
        if nxt is None or _utc(nxt) > horizon:
            continue
        out.append(c.item(source="task", id=t.id, title=t.name, status="planned", custs=custs, raw_status=t.last_status,
                          kind=t.kind, next_at=_utc(nxt), updated_at=t.last_run_at, link="/tasks",
                          detail=t.cron))
    runs = (await db.execute(select(TaskRun).where(or_(TaskRun.status == "running", TaskRun.finished_at >= since))
                             .order_by(TaskRun.started_at.desc()).limit(200))).scalars().all()
    for r in runs:
        task = by_id.get(r.task_id) if r.task_id else None
        custs = set(r.customer_ids or []) or (task_customers(task, node_env, node_by_name) if task else None)
        if not c.visible(custs):
            continue
        res = r.results or []
        counts = {k: sum(1 for x in res if x.get("status") == k) for k in ("success", "failed", "skipped")}
        if r.status == "running":
            status = "waiting" if r.approval_id and not res else "running"
        else:
            status = _finished_status(r.status == "success")
        detail = ", ".join(f"{v} {k}" for k, v in counts.items() if v) or None
        out.append(c.item(source="task_run", id=r.id, title=r.name, status=status, custs=custs, raw_status=r.status,
                          kind=r.kind, started_at=r.started_at, finished_at=r.finished_at, detail=detail,
                          waiting_on="approval" if status == "waiting" else None, link=f"/tasks/runs/{r.id}",
                          approval_id=r.approval_id))
    return out


async def _runbook_runs(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(RunbookRun).where(or_(RunbookRun.status.not_in(_RUNBOOK_FINAL),
                                                          RunbookRun.finished_at >= since))
                             .order_by(RunbookRun.created_at.desc()).limit(200))).scalars().all()
    out = []
    for r in rows:
        custs = {r.customer_id} if r.customer_id else None
        if not c.visible(custs):
            continue
        steps = (r.definition or {}).get("steps") or []
        done = sum(1 for s in (r.state or []) if s.get("status") in ("succeeded", "failed", "rejected", "skipped",
                                                                      "cancelled"))
        if r.status in _RUNBOOK_FINAL:
            status = _finished_status(r.status == "succeeded")
        elif r.status in _RUNBOOK_WAITING and r.status != "waiting_job":
            status = "waiting"
        else:
            status = "running"
        cur = steps[r.current_step].get("title") if 0 <= r.current_step < len(steps) else None
        out.append(c.item(source="runbook_run", id=r.id, title=r.runbook_name, status=status, custs=custs,
                          raw_status=r.status, kind="runbook", started_at=r.created_at, updated_at=r.updated_at,
                          finished_at=r.finished_at, progress=round(100 * done / len(steps)) if steps else None,
                          detail=r.error or r.reason, next_step=cur if r.status not in _RUNBOOK_FINAL else None,
                          waiting_on=r.status.removeprefix("waiting_") if status == "waiting" else None,
                          link=f"/runbooks/runs/{r.id}"))
    return out


async def _transfers(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(Transfer).where(or_(Transfer.status == "running", Transfer.finished_at >= since))
                             .order_by(Transfer.started_at.desc()).limit(100))).scalars().all()
    out = []
    for t in rows:
        custs = {x for x in (c.node_customer(t.source_node_id), c.node_customer(t.target_node_id)) if x} or None
        if custs is None and c.allowed is not None:
            continue
        if not c.visible(custs):
            continue
        paths = ", ".join(t.source_paths[:2]) + (" …" if len(t.source_paths) > 2 else "")
        title = f"{t.source_name} → {t.target_name}: {paths}"
        status = "running" if t.status == "running" else _finished_status(t.status == "success")
        progress = {"send": 25, "receive": 70, "done": 100}.get(t.stage) if t.status == "running" else None
        out.append(c.item(source="transfer", id=t.id, title=title, status=status, custs=custs, raw_status=t.status,
                          kind="transfer", started_at=t.started_at, finished_at=t.finished_at, progress=progress,
                          detail=t.error or t.reason, stage=t.stage, bytes=t.bytes, files=t.files,
                          target_path=t.target_path, link="/servers/copy"))
    return out


async def _node_jobs(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(NodeJob.id, NodeJob.node_id, NodeJob.kind, NodeJob.status, NodeJob.started_at,
                                    NodeJob.finished_at, NodeJob.error, NodeJob.source, NodeJob.requested_by)
                             .where(NodeJob.kind.not_in(_JOBS_SHOWN_ELSEWHERE),
                                    or_(NodeJob.status == "running", NodeJob.finished_at >= since))
                             .order_by(NodeJob.started_at.desc()).limit(200))).all()
    out = []
    for j in rows:
        cust = c.node_customer(j.node_id)
        custs = {cust} if cust else None
        if custs is None and c.allowed is not None:
            continue
        if not c.visible(custs):
            continue
        node = c.node_name(j.node_id) or "?"
        status = "running" if j.status == "running" else _finished_status(j.status == "success")
        kind = c.nodes.get(j.node_id)
        path = f"/proxmox/nodes/{j.node_id}" if kind else None
        out.append(c.item(source="node_job", id=j.id, title=f"{node}: {j.kind}", status=status, custs=custs,
                          raw_status=j.status, kind=j.kind, machine=node, started_at=j.started_at,
                          finished_at=j.finished_at, detail=j.error, link=path, requested_by=j.requested_by))
    return out


async def _deployments(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(DeploymentRun, Deployment).join(Deployment, Deployment.id == DeploymentRun.deployment_id)
                             .where(or_(DeploymentRun.status == "running", DeploymentRun.finished_at >= since))
                             .order_by(DeploymentRun.started_at.desc()).limit(100))).all()
    out = []
    for r, d in rows:
        cust = d.customer_id or c.node_customer(d.node_id)
        custs = {cust} if cust else None
        if custs is None and c.allowed is not None:
            continue
        if not c.visible(custs):
            continue
        status = "running" if r.status == "running" else _finished_status(r.status == "success")
        out.append(c.item(source="deployment", id=r.id, title=f"{d.name} ({r.branch})", status=status, custs=custs,
                          raw_status=r.status, kind="deployment", started_at=r.started_at, finished_at=r.finished_at,
                          detail=r.error or (r.sha[:7] if r.sha else None), link=f"/deployments/{d.id}"))
    return out


async def _approvals(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    rows = (await db.execute(select(AiApproval).where(or_(
        (AiApproval.status == "pending") & (AiApproval.expires_at > now),
        (AiApproval.status == "approved") & AiApproval.run_after.is_not(None) & (AiApproval.run_after > now),
    )).order_by(AiApproval.created_at.desc()).limit(200))).scalars().all()
    out = []
    for a in rows:
        custs = set(a.customer_ids or []) or None
        if custs is None and c.allowed is not None:
            continue
        if not c.visible(custs):
            continue
        label = (a.client or {}).get("name") or a.token_name or a.username
        title = f"{a.tool}" + (f" – {a.target}" if a.target else "")
        if a.status == "pending":
            out.append(c.item(source="approval", id=a.id, title=title, status="waiting", custs=custs,
                              raw_status=a.status, kind=a.risk, started_at=a.created_at, next_at=a.expires_at,
                              waiting_on="approval", detail=a.ai_reason or "; ".join(map(str, a.reasons or [])) or None,
                              requested_by=label, link="/ai/approvals"))
        else:
            out.append(c.item(source="approval", id=a.id, title=title, status="planned", custs=custs,
                              raw_status=a.status, kind=a.risk, started_at=a.decided_at, next_at=a.run_after,
                              detail=a.decision_note, requested_by=label, link="/ai/approvals"))
    return out


async def _changes(db: AsyncSession, c: _Ctx, since: datetime, horizon: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(Change).where(or_(
        Change.status == "in_progress",
        (Change.status == "planned") & (Change.starts_at <= horizon),
        Change.status.in_(("completed", "failed")) & (Change.finished_at >= since),
    )).order_by(Change.starts_at).limit(200))).scalars().all()
    out = []
    for ch in rows:
        custs = {ch.customer_id}
        if not c.visible(custs):
            continue
        status = {"in_progress": "running", "planned": "planned", "completed": "done", "failed": "failed"}[ch.status]
        out.append(c.item(source="change", id=ch.id, title=f"CHG-{ch.number} {ch.title}", status=status, custs=custs,
                          raw_status=ch.status, kind=ch.kind, started_at=ch.started_at, finished_at=ch.finished_at,
                          next_at=ch.starts_at if ch.status == "planned" else ch.ends_at, detail=ch.description,
                          impact=ch.impact, link=f"/changes/list?change={ch.id}"))
    return out


async def _remediation(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(RemediationAttempt).where(or_(
        RemediationAttempt.status.in_(_REMEDIATION_ACTIVE), RemediationAttempt.finished_at >= since))
        .order_by(RemediationAttempt.created_at.desc()).limit(100))).scalars().all()
    out = []
    for a in rows:
        custs = {a.customer_id} if a.customer_id else None
        if custs is None and c.allowed is not None:
            continue
        if not c.visible(custs):
            continue
        if a.status in _REMEDIATION_ACTIVE:
            status = "waiting" if a.status == "waiting_approval" else "running"
        elif a.status == "skipped":
            continue
        else:
            status = _finished_status(a.status == "succeeded" or bool(a.resolved))
        title = f"{a.rule_name}" + (f" – {a.target}" if a.target else "")
        out.append(c.item(source="remediation", id=a.id, title=title, status=status, custs=custs, raw_status=a.status,
                          kind="remediation", started_at=a.created_at, finished_at=a.finished_at, detail=a.problem,
                          waiting_on="approval" if status == "waiting" else None, link="/remediation"))
    return out


async def _nightly(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    rows = (await db.execute(select(NightlyRun.id, NightlyRun.status, NightlyRun.started_at, NightlyRun.finished_at,
                                    NightlyRun.customer_ids)
                             .where(or_(NightlyRun.status == "running", NightlyRun.finished_at >= since))
                             .order_by(NightlyRun.started_at.desc()).limit(10))).all()
    out = []
    for r in rows:
        custs = set(r.customer_ids or []) or None
        if not c.visible(custs):
            continue
        status = "running" if r.status == "running" else _finished_status(r.status == "done")
        out.append(c.item(source="nightly", id=r.id, title="Nightly checks", status=status, custs=custs,
                          raw_status=r.status, kind="nightly", started_at=r.started_at, finished_at=r.finished_at,
                          link="/ai/nightly"))
    return out


async def _app_backups(db: AsyncSession, c: _Ctx, since: datetime) -> list[dict[str, Any]]:
    if not c.visible(None, app_level=True):
        return []
    rows = (await db.execute(select(BackupRun.id, BackupRun.kind, BackupRun.status, BackupRun.started_at,
                                    BackupRun.finished_at, BackupRun.error)
                             .where(or_(BackupRun.status == "running", BackupRun.finished_at >= since))
                             .order_by(BackupRun.started_at.desc()).limit(20))).all()
    out = []
    for r in rows:
        status = "running" if r.status == "running" else _finished_status(r.status == "success")
        out.append(c.item(source="app_backup", id=r.id, title=f"Stackpilot backup ({r.kind})", status=status, custs=None,
                          raw_status=r.status, kind=r.kind, app_level=True, started_at=r.started_at,
                          finished_at=r.finished_at, detail=r.error, link="/admin/backups"))
    return out


_ORDER = {"running": 0, "waiting": 1, "blocked": 2, "failed": 3, "planned": 4, "done": 5}


def _sort_key(it: dict[str, Any]) -> tuple:
    st = it["status"]
    if st == "planned":
        when = it.get("next_at") or "9999"
    else:
        when = it.get("finished_at") or it.get("updated_at") or it.get("started_at") or ""
        # newest first: invert the ISO string order
        when = "".join(chr(0x10FFFF - ord(ch)) for ch in when)
    return (_ORDER.get(st, 9), when)


async def collect(db: AsyncSession, *, customer_id: str | None = None, recent_hours: int = 24, horizon_days: int = 7,
                  sources: set[str] | None = None, statuses: set[str] | None = None) -> dict[str, Any]:
    """All work of the visible customers (or of ``customer_id``): running, waiting and blocked, planned within
    ``horizon_days`` and finished within ``recent_hours``."""
    recent_hours = max(0, min(int(recent_hours), 24 * 14))
    horizon_days = max(0, min(int(horizon_days), 60))
    now = utcnow()
    since = now - timedelta(hours=recent_hours)
    horizon = now + timedelta(days=horizon_days)
    customers = {e.id: e.name for e in (await db.execute(select(Environment))).scalars()}
    with tenancy.unrestricted():
        nodes = {n.id: (n.name, n.environment_id)
                 for n in (await db.execute(select(Node.id, Node.name, Node.environment_id))).all()}
    c = _Ctx(customers, nodes, customer_id)
    want = sources or set(SOURCES)
    items: list[dict[str, Any]] = []
    if "work_item" in want:
        items += await _work_items(db, c, since)
    if want & {"task", "task_run"}:
        items += [i for i in await _tasks(db, c, since, horizon) if i["source"] in want]
    if "runbook_run" in want:
        items += await _runbook_runs(db, c, since)
    if "transfer" in want:
        items += await _transfers(db, c, since)
    if "node_job" in want:
        items += await _node_jobs(db, c, since)
    if "deployment" in want:
        items += await _deployments(db, c, since)
    if "approval" in want:
        items += await _approvals(db, c, since)
    if "change" in want:
        items += await _changes(db, c, since, horizon)
    if "remediation" in want:
        items += await _remediation(db, c, since)
    if "nightly" in want:
        items += await _nightly(db, c, since)
    if "app_backup" in want:
        items += await _app_backups(db, c, since)
    counts = {s: sum(1 for i in items if i["status"] == s) for s in STATUSES}
    if statuses:
        items = [i for i in items if i["status"] in statuses]
    items.sort(key=_sort_key)
    per_customer: dict[str, dict[str, int]] = {}
    for i in items:
        row = per_customer.setdefault(i["customer_name"], {s: 0 for s in STATUSES})
        row[i["status"]] += 1
    return {"items": items, "counts": counts, "per_customer": per_customer, "generated_at": now.isoformat(),
            "recent_hours": recent_hours, "horizon_days": horizon_days}


async def badge(db: AsyncSession) -> dict[str, int]:
    """For the menu: what is running and what waits for someone now (no planned or finished work)."""
    data = await collect(db, recent_hours=0, horizon_days=0,
                         sources={"work_item", "task_run", "runbook_run", "transfer", "node_job", "deployment",
                                  "approval", "change", "remediation"})
    cnt = data["counts"]
    return {"running": cnt["running"], "waiting": cnt["waiting"] + cnt["blocked"]}


# ------------------------------------------------------------------ work items
class WorkError(ValueError):
    pass


def _clean_steps(steps: Any) -> list[dict[str, Any]]:
    if steps is None:
        return []
    if not isinstance(steps, list) or len(steps) > 50:
        raise WorkError("steps: a list of at most 50 steps")
    out = []
    for s in steps:
        if isinstance(s, str):
            s = {"title": s, "done": False}
        if not isinstance(s, dict) or not str(s.get("title") or "").strip():
            raise WorkError("every step needs a title")
        out.append({"title": str(s["title"]).strip()[:200], "done": bool(s.get("done"))})
    return out


def _clean_links(links: Any) -> list[dict[str, str]]:
    if links is None:
        return []
    if not isinstance(links, list) or len(links) > 30:
        raise WorkError("links: a list of at most 30 links")
    out = []
    for x in links:
        if not isinstance(x, dict) or not x.get("id"):
            raise WorkError("every link needs a kind and an id")
        kind = str(x.get("kind") or "url")
        if kind not in ("transfer", "task_run", "runbook_run", "change", "ticket", "url", "thread"):
            raise WorkError(f"unknown link kind: {kind}")
        item = {"kind": kind, "id": str(x["id"])[:500]}
        if x.get("label"):
            item["label"] = str(x["label"])[:200]
        out.append(item)
    return out


async def save_work_item(db: AsyncSession, data: dict[str, Any], *, by: str, item: WorkItem | None = None) -> WorkItem:
    """Create or change a work item. Only the keys in ``data`` change; ``note`` adds a line to its log."""
    new = item is None
    w = item or WorkItem(created_by=by[:100], steps=[], links=[], log=[])
    if "customer_id" in data or new:
        cid = data.get("customer_id")
        if cid:
            if await db.get(Environment, cid) is None:
                raise WorkError("unknown customer")
            if not tenancy.is_allowed(cid):
                raise WorkError("unknown customer")
        elif tenancy.allowed() is not None:
            raise WorkError("choose a customer")
        w.customer_id = cid or None
    if "title" in data or new:
        title = str(data.get("title") or "").strip()
        if not title:
            raise WorkError("give a title")
        w.title = title[:200]
    if "kind" in data and data["kind"] is not None:
        if data["kind"] not in WORK_KINDS:
            raise WorkError("kind must be one of " + ", ".join(WORK_KINDS))
        w.kind = data["kind"]
    elif new:
        w.kind = "project"
    old_status = None if new else w.status
    if "status" in data and data["status"] is not None:
        if data["status"] not in WORK_STATUSES:
            raise WorkError("status must be one of " + ", ".join(WORK_STATUSES))
        w.status = data["status"]
    elif new:
        w.status = "in_progress"
    if "progress" in data:
        p = data["progress"]
        if p is not None and (not isinstance(p, int) or isinstance(p, bool) or not 0 <= p <= 100):
            raise WorkError("progress: a whole number from 0 to 100")
        w.progress = p
    for k, n in (("description", 20000), ("next_step", 500), ("waiting_on", 300)):
        if k in data:
            v = (str(data[k]).strip() if data[k] is not None else "")
            setattr(w, k, v[:n] or None)
    if "steps" in data:
        w.steps = _clean_steps(data["steps"])
    if "links" in data:
        w.links = _clean_links(data["links"])
    if "due_at" in data:
        v = data["due_at"]
        if v in (None, ""):
            w.due_at = None
        else:
            try:
                d = v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            except ValueError as e:
                raise WorkError("due_at: an ISO date or date and time") from e
            w.due_at = d if d.tzinfo else d.replace(tzinfo=UTC)
    now = utcnow()
    log = list(w.log or [])
    if new:
        log.append({"at": now.isoformat(), "by": by[:100], "text": "created", "status": w.status})
    elif old_status != w.status:
        log.append({"at": now.isoformat(), "by": by[:100], "text": f"status {old_status} → {w.status}",
                    "status": w.status})
    note = str(data.get("note") or "").strip()
    if note:
        log.append({"at": now.isoformat(), "by": by[:100], "text": note[:2000]})
    w.log = log[-50:]
    if w.status in WORK_FINAL:
        w.finished_at = w.finished_at or now
        if w.status == "done" and w.progress is not None:
            w.progress = 100
    else:
        w.finished_at = None
    w.updated_at, w.updated_by = now, by[:100]
    if new:
        w.created_at = now
        db.add(w)
    await db.flush()
    return w


async def find_work_item(db: AsyncSession, ref: str) -> WorkItem | None:
    """By id, or by (part of) its title when that names exactly one open item."""
    w = await db.get(WorkItem, ref)
    if w is not None:
        return w
    rows = (await db.execute(select(WorkItem).where(WorkItem.title.ilike(f"%{ref}%")))).scalars().all()
    open_rows = [r for r in rows if r.status not in WORK_FINAL]
    if len(open_rows) == 1:
        return open_rows[0]
    if len(rows) == 1:
        return rows[0]
    return None
