"""Metadata for the MCP tools that the tool functions themselves do not carry: the area a tool belongs to
(for tool profiles), its title, whether it reaches the outside world, and helpers that keep the tool list
small (compact JSON schemas) and lists pageable.

Tool profiles: an AI connection (token) can be limited to some areas and/or to read-only tools, so the AI
client only loads the tools it needs. Every built-in tool belongs to exactly one area; MCP hub tools belong to
the area "hub". The area "core" is always included.
"""

from __future__ import annotations

import base64
import binascii
import copy
import json
from dataclasses import dataclass
from typing import Any

# ------------------------------------------------------------------ areas
AREAS: tuple[str, ...] = ("core", "proxmox", "servers", "network", "backup", "automation", "service", "knowledge",
                          "m365", "app", "hub")
# Areas a user can switch on or off (core is always on).
SELECTABLE_AREAS: tuple[str, ...] = tuple(a for a in AREAS if a != "core")

_AREA_TOOLS: dict[str, str] = {
    # core: finding your way, customers, what needs attention, approvals and jobs
    "core": """list_customers get_overview get_customer_overview get_customer_context update_customer optimisation_scan
        get_morning_summary run_nightly_checks list_alerts list_active_work save_work_item get_approval get_guardrails
        emergency_stop get_security_status
        get_job get_guide get_node_job get_task_run get_transfer list_nodes get_node rename_node suggest_node""",
    "proxmox": """create_pairing_code refresh_node_updates install_node_updates reboot_node set_cpu_governor
        get_customer_notifications update_customer_notifications send_node_test_notification update_node_agent
        list_guests get_guest guest_power list_snapshots create_snapshot rollback_snapshot delete_snapshot migrate_guest
        set_guest_resources delete_guest get_node_resources create_container create_vm run_in_container list_templates
        list_template_catalog add_official_template sync_templates list_community_scripts get_community_script
        install_community_script get_ha_status set_ha_resource create_ha_rule list_replication manage_replication
        list_storage add_storage set_storage_enabled get_monitoring get_node_metrics get_disk_smart""",
    "servers": """read_logs list_services get_service_status manage_service find_packages read_file run_command list_servers
        diagnose_server search_logs read_event_log find_errors check_cve copy_data list_workstations get_workstation
        refresh_workstation_inventory find_software diagnose_workstation workstation_action log_off_workstation_user
        cleanup_disk recover_agent list_network_adapters restart_network_adapter""",
    "network": """get_bridge_map get_node_network stage_bridge apply_network_changes revert_network_changes
        list_config_backups restore_config_backup get_firewall set_firewall add_firewall_rule delete_firewall_rule get_sdn
        list_sdn_designs save_sdn_design apply_sdn_design list_unifi_connections get_unifi_overview refresh_unifi
        get_unifi_device list_unifi_clients diagnose_wifi_client list_wifi_networks check_guest_isolation
        find_firmware_updates list_unifi_events get_unifi_cloud list_unifi_fabrics sync_unifi_fabric restart_unifi_device
        power_cycle_switch_port set_guest_access set_wifi_enabled list_doors get_access_log list_door_schedules
        unlock_door set_door_lock_rule list_certificates save_cert_endpoint delete_cert_endpoint set_certificate_ignored
        list_firewall_changes get_firewall_change acknowledge_firewall_change list_vpn_tunnels set_vpn_watch
        refresh_netsec""",
    "backup": """list_backup_coverage list_backup_jobs save_backup_job run_backup_job delete_backup_job set_backup_policy
        backup_guest_now list_guest_backups restore_guest list_backup_files restore_files get_pbs save_pbs_job run_pbs_job
        delete_pbs_job add_pbs_datastore add_pbs_remote""",
    "automation": """list_scheduled_tasks save_scheduled_task delete_scheduled_task run_scheduled_task continue_maintenance
        get_maintenance_report list_runbooks get_runbook run_runbook get_runbook_run list_runbook_runs complete_runbook_step
        cancel_runbook_run save_runbook delete_runbook get_remediation save_remediation_rule delete_remediation_rule
        pause_remediation list_uptime_checks get_uptime_check run_uptime_check save_uptime_check delete_uptime_check
        list_deployments get_deployment save_deployment run_deployment list_software_repos list_github_repos
        sync_github_repos create_github_repo link_repo_to_customer""",
    "service": """list_tickets get_ticket diagnose_ticket reply_ticket update_ticket create_ticket list_changes get_change
        get_change_calendar check_change_slot save_change set_change_status send_change_notice get_customer_report
        send_customer_report get_sla_report set_uptime_sla get_cost_overview get_cost_statement list_cost_items
        list_expiring_contracts get_resource_usage list_cost_rates set_cost_rate save_cost_item delete_cost_item
        finalize_cost_statement""",
    "knowledge": """list_documents get_document save_document list_credentials reveal_credential run_with_credential
        save_credential""",
    "m365": """list_m365_tenants list_m365_users get_m365_user list_m365_licences list_m365_signins refresh_m365
        m365_user_action""",
    "app": """get_system_info check_for_updates get_update_status set_update_channel install_update list_backup_targets
        list_backup_runs list_remote_backups run_backup restore_backup get_mail_settings update_mail_settings
        send_test_mail get_audit_log create_customer list_mcp_servers refresh_mcp_server""",
}

TOOL_AREA: dict[str, str] = {name: area for area, names in _AREA_TOOLS.items() for name in names.split()}


def area_of(name: str, *, hub: bool = False) -> str | None:
    return "hub" if hub else TOOL_AREA.get(name)


# Ready-made profiles; "custom" lets the admin pick areas. read_only is a separate switch.
@dataclass(frozen=True)
class Preset:
    key: str
    areas: tuple[str, ...] | None  # None = every area


PRESETS: tuple[Preset, ...] = (
    Preset("everything", None),
    Preset("daily", ("proxmox", "servers", "backup", "automation", "service", "knowledge")),
    Preset("infrastructure", ("proxmox", "servers", "network", "backup")),
    Preset("network", ("network",)),
    Preset("backup", ("backup", "proxmox")),
    Preset("servicedesk", ("service", "knowledge", "servers")),
    Preset("m365", ("m365", "knowledge")),
)


def clean_profile(raw: Any) -> dict[str, Any] | None:
    """Normalise a stored or posted profile. None means: every tool (the default)."""
    if not isinstance(raw, dict):
        return None
    areas = raw.get("areas")
    if areas is not None:
        areas = sorted({a for a in areas if isinstance(a, str) and a in SELECTABLE_AREAS})
    read_only = bool(raw.get("read_only"))
    preset = raw.get("preset") if isinstance(raw.get("preset"), str) else None
    if areas is None and not read_only:
        return None
    return {"areas": areas, "read_only": read_only, "preset": preset}


def allows(profile: dict[str, Any] | None, *, area: str | None, risk: str) -> bool:
    """Whether a tool of this area and risk is part of the profile."""
    if not profile:
        return True
    if profile.get("read_only") and risk != "read":
        return False
    areas = profile.get("areas")
    if areas is None or area in (None, "core"):
        return True
    return area in areas


# ------------------------------------------------------------------ titles and hints
_WORDS = {"ha": "HA", "pbs": "PBS", "sdn": "SDN", "m365": "Microsoft 365", "vpn": "VPN", "cve": "CVE",
          "smart": "SMART", "sla": "SLA", "unifi": "UniFi", "mcp": "MCP", "github": "GitHub", "cpu": "CPU",
          "wifi": "Wi-Fi", "vm": "VM", "ai": "AI", "pve": "Proxmox VE"}
TITLE_OVERRIDES = {
    "get_disk_smart": "Get disk SMART status",
    "optimisation_scan": "Scan a customer for improvements",
    "get_morning_summary": "Morning summary",
    "run_nightly_checks": "Run the nightly checks now",
    "guest_power": "Start, stop or restart a VM or container",
    "get_guardrails": "Show AI guardrails",
    "list_active_work": "List active work",
    "m365_user_action": "Microsoft 365 user action",
    "get_overview": "Overview of all machines",
    "get_job": "Follow a job",
}


def title_for(name: str) -> str:
    if name in TITLE_OVERRIDES:
        return TITLE_OVERRIDES[name]
    words = [_WORDS.get(w, w) for w in name.split("_")]
    words[0] = words[0][:1].upper() + words[0][1:]
    return " ".join(words)


# Tools that reach services outside the customer's machines (internet APIs, mail to people, arbitrary
# commands): openWorldHint=true.
OPEN_WORLD = set("""list_m365_tenants list_m365_users get_m365_user list_m365_licences list_m365_signins refresh_m365
    m365_user_action get_unifi_cloud list_unifi_fabrics sync_unifi_fabric list_github_repos sync_github_repos
    create_github_repo run_deployment list_template_catalog add_official_template sync_templates list_community_scripts
    get_community_script install_community_script check_for_updates install_update send_test_mail send_change_notice
    set_change_status send_customer_report reply_ticket run_uptime_check refresh_netsec run_command run_in_container
    run_with_credential refresh_mcp_server""".split())


# ------------------------------------------------------------------ compact schemas
def compact_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Shrink a pydantic-generated JSON schema without changing what it accepts: drop generated titles,
    and write an optional parameter (`anyOf: [X, null]` with default null) as plain X."""

    def walk(node: Any, *, in_props: bool = False) -> Any:
        if isinstance(node, list):
            return [walk(x) for x in node]
        if not isinstance(node, dict):
            return node
        if in_props:
            return {k: walk(v) for k, v in node.items()}
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k == "title" and isinstance(v, str):
                continue
            if k == "properties" and isinstance(v, dict):
                out[k] = walk(v, in_props=True)
            else:
                out[k] = walk(v)
        any_of = out.get("anyOf")
        if (isinstance(any_of, list) and len(any_of) == 2 and {"type": "null"} in any_of
                and "default" in out and out["default"] is None):
            other = next(x for x in any_of if x != {"type": "null"})
            if isinstance(other, dict):
                merged = {**other, **{k: v for k, v in out.items() if k not in ("anyOf", "default")}}
                return merged
        return out

    return walk(copy.deepcopy(schema))


def compact_tool(tool: Any) -> Any:
    """A copy of an MCP Tool with compact input and output schemas."""
    upd: dict[str, Any] = {"input_schema": compact_schema(tool.input_schema)}
    if tool.output_schema:
        upd["output_schema"] = compact_schema(tool.output_schema)
    return tool.model_copy(update=upd)


def estimate_tokens(tools: list[Any]) -> int:
    """Rough token count of a tools/list answer (about 4 characters per token)."""
    data = [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools]
    return len(json.dumps(data, separators=(",", ":"))) // 4


# ------------------------------------------------------------------ pagination
DEFAULT_PAGE = 100
MAX_PAGE = 500


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        pad = "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(cursor + pad))
        offset = int(data["o"])
    except (ValueError, KeyError, TypeError, binascii.Error) as e:
        raise ValueError("invalid cursor: pass the next_cursor of the previous page, or leave it out") from e
    if offset < 0:
        raise ValueError("invalid cursor")
    return offset


def page(items: list[Any], limit: int | None, cursor: str | None) -> dict[str, Any]:
    """One page of a list, with the total and the cursor of the next page (null on the last page)."""
    size = max(1, min(int(limit or DEFAULT_PAGE), MAX_PAGE))
    start = decode_cursor(cursor)
    chunk = items[start:start + size]
    nxt = start + len(chunk)
    more = nxt < len(items)
    return {"items": chunk, "total": len(items), "count": len(chunk), "has_more": more,
            "next_cursor": encode_cursor(nxt) if more else None}


def page_schema(item_schema: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "items": {"type": "array", "items": item_schema or {"type": "object", "additionalProperties": True}},
            "total": {"type": "integer"},
            "count": {"type": "integer"},
            "has_more": {"type": "boolean"},
            "next_cursor": {"type": ["string", "null"]},
        },
    }
