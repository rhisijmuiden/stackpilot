"""Output schemas of the most used MCP tools, so AI clients know what comes back (structured content).

Every schema is open (additionalProperties allowed, nothing required, every typed field may be null): it
documents the main fields without making a result invalid when a tool adds a field or answers with a pending
approval. Fields without a type are documented only.
"""

from __future__ import annotations

from typing import Any


def _f(t: str | list[str] | None = None, d: str | None = None, **more: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if t is not None:
        types = [t] if isinstance(t, str) else list(t)
        out["type"] = types if "null" in types else [*types, "null"]
    if d:
        out["description"] = d
    out.update(more)
    return out


def _obj(props: dict[str, Any], d: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "object", "properties": props, "additionalProperties": True}
    if d:
        out["description"] = d
    return out


def _list(item: dict[str, Any], d: str | None = None) -> dict[str, Any]:
    return _f("array", d, items=item)


S, INT, N, B = "string", "integer", "number", "boolean"

_CUSTOMER = _obj({
    "id": _f(S), "name": _f(S), "kind": _f(S, "home or customer"), "status": _f(S, "ok, attention or empty"),
    "machines": _f(INT), "online": _f(INT), "counts": _f(d="machines per kind: proxmox, servers, workstations"),
    "updates": _f(INT, "pending package updates"), "alerts": _f(INT, "open alerts"),
    "unifi": _f(d="connections, errors, devices, firmware updates"), "clusters": _list({"type": "string"}),
    "maintenance_window": _f(S), "sla": _f(d="the customer's SLA"), "contact_name": _f(S),
    "has_notes": _f(B, "the customer has notes for the AI: read get_customer_context"),
})

_NODE = _obj({
    "id": _f(S), "name": _f(S), "kind": _f(S, "proxmox, linux or windows"), "role": _f(S, "server or workstation"),
    "hostname": _f(S), "customer_id": _f(S), "customer": _f(S), "cluster_name": _f(S), "online": _f(B),
    "agent_version": _f(S), "agent_update_available": _f(B), "os": _f(S), "arch": _f(S),
    "capabilities": _list({"type": "string"}, "what the agent on this machine can do"),
    "info": _f(d="kernel, os_pretty_name, cpu_model, pve_version"),
    "metrics": _f(d="latest metrics: cpus, cpu_percent, mem_used/mem_total, disks, load, uptime_seconds, guests"),
    "updates": _f(d="pending updates: count, checked_at, reboot_required, error"),
    "last_seen_at": _f(S), "remote_ip": _f(S),
})

_GUEST = _obj({
    "vmid": _f(INT), "type": _f(S, "qemu (VM) or lxc (container)"), "name": _f(S), "status": _f(S, "running, stopped, ..."),
    "node_id": _f(S), "node": _f(S), "environment_id": _f(S, "customer id"), "environment": _f(S, "customer name"),
    "cluster": _f(S), "cpu": _f(N, "CPU use, 0-1 per core"), "maxcpu": _f(INT), "mem": _f(INT, "bytes"),
    "maxmem": _f(INT, "bytes"), "disk": _f(INT, "bytes"), "maxdisk": _f(INT, "bytes"), "uptime": _f(INT, "seconds"),
    "tags": _list({"type": "string"}), "template": _f(B), "lock": _f(S), "hastate": _f(S),
    "community_script": _f(B, "made by community-scripts.org"),
})

_ALERT = _obj({
    "id": _f(S), "node_id": _f(S), "node": _f(S),
    "kind": _f(S, "offline, cpu, memory, disk, storage, smart, service, network, backup, unifi, ..."),
    "key": _f(S), "severity": _f(S, "warning or critical"), "message": _f(S), "value": _f(N),
    "detail": _f(d="kind-specific details"), "started_at": _f(S), "resolved_at": _f(S), "notified_at": _f(S),
})

_TASK = _obj({
    "id": _f(S), "name": _f(S), "kind": _f(S), "cron": _f(S), "enabled": _f(B), "targets": _f(d="what it runs on"),
    "options": _f(d="snapshot, rollback, command, ..."), "next_run_at": _f(S), "last_run": _f(d="the last run"),
})

_WORKSTATION = _obj({
    "id": _f(S), "name": _f(S), "customer": _f(S), "online": _f(B), "last_seen_at": _f(S), "os": _f(S),
    "user": _f(d="logged-in user"), "security": _f(d="status ok, warning or critical with issue codes"),
    "updates": _f(d="pending updates"),
})

OUTPUT_ITEMS: dict[str, dict[str, Any]] = {
    "list_customers": _CUSTOMER,
    "list_nodes": _NODE,
    "list_guests": _GUEST,
    "list_scheduled_tasks": _TASK,
    "list_runbooks": _obj({"id": _f(S), "name": _f(S), "customer": _f(S), "description": _f(S),
                           "params": _f(d="parameters to give run_runbook"), "steps": _f(d="the steps")}),
    "list_templates": _obj({"name": _f(d="template name"), "volid": _f(d="volume id to use in create_container"),
                            "node": _f(d="node it is on"), "size": _f(d="bytes")}),
    "list_snapshots": _obj({"name": _f(d="snapshot name"), "description": _f(d="what it is for"),
                            "snaptime": _f(d="when it was taken (unix time)"), "vmstate": _f(d="includes RAM"),
                            "parent": _f(d="previous snapshot")}),
    "list_deployments": _obj({"id": _f(d="deployment id"), "name": _f(d="name"), "repo": _f(d="GitHub repository"),
                              "branch": _f(d="branch"), "target": _f(d="container or server"),
                              "customer_id": _f(d="customer"), "last_sha": _f(d="last deployed commit"),
                              "last_status": _f(d="result of the last run"), "last_run_at": _f(d="when"),
                              "auto_deploy": _f(d="deploys on every push")}),
    "find_errors": _obj({"machine": _f(d="machine name"), "customer": _f(d="customer"),
                         "errors": _f(d="error lines or events with time and source"), "error": _f(d="why it failed")}),
    "list_unifi_connections": _obj({"id": _f(d="connection id"), "name": _f(d="name"), "customer": _f(d="customer"),
                                    "status": _f(d="state of the connection"), "kind": _f(d="network, access, cloud")}),
}

OUTPUT_SCHEMAS: dict[str, dict[str, Any]] = {
    # Tools that return a list but have a `limit` of their own: the list is sent as {"result": [...]}.
    "list_alerts": _list(_ALERT),
    "list_workstations": _obj({"workstations": _list(_WORKSTATION), "totals": _f(d="counts per status")}),
    "get_overview": _obj({"environments": _f("array", "the customers"), "nodes": _list(_NODE, "every machine"),
                          "totals": _f(d="nodes, online, updates, reboot_required, agents_outdated, VMs and "
                                         "containers"), "agent_version": _f(S, "current agent version")}),
    "get_customer_overview": _obj({
        "customer": _f(d="the customer: counts, maintenance window, SLA, contacts"),
        "machines": _f("array", "every machine: name, type, kind, online, os, cpu, mem_pct, updates, "
                                "reboot_required, attention (reasons), agent version, guests"),
        "unifi": _f("array", "UniFi connections"), "alerts": _list(_ALERT, "open alerts"),
        "totals": _f(d="per proxmox, servers, workstations and network"),
        "context": _f(d="notes for you, maintenance window, SLA, contacts: follow them"),
    }),
    "get_customer_context": _obj({
        "id": _f(S), "name": _f(S), "kind": _f(S), "description": _f(S),
        "notes": _f(S, "notes for the AI: follow them"), "maintenance_window": _f(S),
        "sla": _f(d="service level"), "contact": _f(d="main contact"), "contacts": _f("array"),
        "markdown": _f(S, "everything as Markdown"), "documentation": _f("array", "pages marked for the AI"),
        "microsoft_365": _f("array", "connected tenants"),
    }),
    "get_node": _NODE,
    "list_servers": _obj({"servers": _f("array", "every server with status, OS, updates and attention"),
                          "totals": _obj({
                              "servers": _f(INT), "online": _f(INT), "linux": _f(INT), "windows": _f(INT),
                              "attention": _f(INT), "workstations": _f(INT), "updates": _f(INT),
                              "servers_with_updates": _f(INT), "failed_services": _f(INT)})}),
    "list_backup_coverage": _obj({
        "customer": _f(d="id, name, sla"), "policy": _f(d="max_age_hours, alerts, workstations, recipients, exclude"),
        "collected_at": _f(S), "error": _f(S), "note": _f(S),
        "summary": _f(d="counts per status for guests and machines, protected_pct, problems, last_backup"),
        "clusters": _f("array"),
        "guests": _f("array", "Proxmox VE guests: key, status (ok, stale, failed, no_job, never, none, external, "
                              "backup_server, excluded, not_monitored), last backup, age_hours, size, jobs, error"),
        "machines": _f("array", "servers and workstations with the same fields"), "pbs": _f("array"),
    }),
    "list_tickets": _obj({"counts": _f(d="per status"), "tickets": _f("array", "number, title, customer, status, "
                                                                                "priority, needs_reply, updated_at")}),
    "list_certificates": _obj({"counts": _f(d="per status"), "warn_days": _f(INT),
                               "certificates": _f("array", "subject, issuer, where, days_left, status, problems")}),
    "list_uptime_checks": _obj({"counts": _f(d="per status"),
                                "checks": _f("array", "id, name, kind, target, status (up, down, degraded), last "
                                                      "check, response time, customer")}),
    "list_changes": _obj({"changes": _f("array", "CHG number, title, customer, start, end, status, impact, "
                                                 "conflicts"), "timezone": _f(S)}),
    "list_documents": _obj({"documents": _f("array", "id, title, kind, customer, updated_at, pinned")}),
    "list_active_work": _obj({
        "items": _f("array", "source, id, title, status, customer_name, display_title (\"[Customer] - Task\"), "
                             "started_at, finished_at, next_at, detail, kind"),
        "counts": _f(d="per status: running, waiting, blocked, planned, failed, done"),
        "per_customer": _f(d="counts per customer"), "generated_at": _f(S), "recent_hours": _f(INT),
        "horizon_days": _f(INT)}),
    "get_morning_summary": _obj({
        "id": _f(S), "started_at": _f(S), "finished_at": _f(S), "status": _f(S), "running": _f(B),
        "customers": _f("array", "per customer: counts per severity and category, new, resolved, proposals"),
        "totals": _f(d="over all customers"), "findings": _f("array", "the findings (only new ones with only_new)"),
        "pending_proposals": _f(INT, "proposals that wait for an admin"), "remediation": _f(d="automatic recovery"),
        "url": _f(S, "the morning summary in Stackpilot"), "note": _f(S)}),
    "run_command": _obj({"exit_code": _f(INT), "stdout": _f(S), "stderr": _f(S), "timed_out": _f(B)}),
    "get_system_info": _obj({"name": _f(S), "version": _f(S), "tag": _f(S), "channel": _f(S, "production or test"),
                             "commit": _f(S), "built_at": _f(S), "update_available": _f(B),
                             "latest": _f(d="the newest release on the channel")}),
    "get_approval": _obj({
        "id": _f(S), "status": _f(S, "pending, approved, running, executed, failed, rejected or expired"),
        "tool": _f(S), "target": _f(S), "customer_names": _f("array"), "reason_texts": _f("array"),
        "created_at": _f(S), "expires_at": _f(S), "decided_at": _f(S), "decided_by": _f(S),
        "decision_note": _f(S), "executed_at": _f(S), "error": _f(S), "result": _f(d="the tool's result once executed"),
    }),
    "get_job": _obj({"kind": _f(S, "node_job, transfer, task_run, runbook_run or approval"), "id": _f(S),
                     "status": _f(S), "finished": _f(B)}),
    "get_guest": _obj({**_GUEST["properties"], "config": _f(d="Proxmox configuration"),
                       "snapshots": _f(d="snapshots")}),
    "diagnose_server": _obj({"findings": _f(d="what stood out, most important first"),
                             "failed_services": _f(d="failed services"), "processes": _f(d="busiest processes"),
                             "errors": _f(d="error log lines of the last hour")}),
    "get_guide": _obj({"area": _f(S), "about": _f(S), "guide": _f(S),
                       "your_tools": _f("array", "tools of this area this connection can use", items={"type": "string"})}),
}
