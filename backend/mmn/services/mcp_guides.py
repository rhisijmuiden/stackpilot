"""Instructions for AI clients, kept short, plus a longer guide per area (`get_guide` tool and the
stackpilot://guide/<area> resources). The instructions are sent with every connection; the guides only when
the AI asks for them."""

from __future__ import annotations

GUIDES: dict[str, str] = {
    "core": """Customers are the top layer: everything hangs under a customer ("Home" is a customer too). Start with
`list_customers`; for "check customer X" use `get_customer_overview` and, to find improvements,
`optimisation_scan`. "What happened last night" / "what needs attention today": `get_morning_summary`
(the nightly checks of every customer, with what is new and proposals an admin approves with one
click). Every customer has notes for you, a maintenance window and an SLA
(`get_customer_context`, or the resource stackpilot://customers/<id>): read and follow them before
changing anything, and plan restarts and updates inside the maintenance window. Most list tools take
`customer` (name or id) to limit them to one customer. A token can be tied to some customers: it then
only sees their machines. Remember facts the user tells you about a customer with `update_customer`
(append_note). `get_overview` and `list_nodes` list all machines.
Per node you can read status and metrics, pending package updates, logs (`read_logs`, systemd
journal), service status (`list_services`, `get_service_status`), installed packages
(`find_packages` across all nodes, e.g. to check a CVE), files (`read_file`), and run commands
(`run_command`). You can also install updates, restart services, set the CPU governor, push the
notification mail settings to the nodes and update the agent.

Active work: `list_active_work` shows everything that runs, waits or is planned per customer ("[Customer] - Task"):
tasks and runs, runbooks, transfers, jobs, deployments, approvals, changes. Keep longer work Stackpilot cannot follow
itself (a disk or mail migration, a project) as a work item with `save_work_item` and update it as it moves on.""",
    "proxmox": """VMs and containers ("guests"): `list_guests`, `get_guest`, power actions, snapshots (scheduled
tasks take one before updates and roll back on failure), migration inside a cluster, creating
containers from the template library (`list_templates`) and VMs from an ISO or a cloud image, and
apps from community-scripts.org (`list_community_scripts`, review with `get_community_script`,
then `install_community_script`). `suggest_node` picks the least loaded node. Scheduled tasks:
`list_scheduled_tasks`, `save_scheduled_task`, `run_scheduled_task`, `get_task_run`.

Network: `get_bridge_map` (which guests are on which bridge/VLAN), `get_node_network`, firewall
(`get_firewall`, `set_firewall`, `add_firewall_rule`), SDN (`get_sdn`, `save_sdn_design`,
`apply_sdn_design`). Network and SDN changes are staged and shown as a diff first; applying needs
dry_run=false plus `confirm`, saves a backup and rolls back automatically on failure
(`list_config_backups`, `restore_config_backup`). Cluster: `get_ha_status`, `set_ha_resource`,
replication, Proxmox backup jobs and storage. Monitoring: `get_monitoring`, `get_node_metrics`,
`list_alerts`, `get_disk_smart`. Software: `list_software_repos` (the library: every GitHub repository,
synced automatically, and which may go to which customer), `sync_github_repos`, `create_github_repo`,
`link_repo_to_customer`, `list_github_repos`; deployments into
containers or onto Linux servers: `list_deployments`, `save_deployment`, `run_deployment`.

Proxmox maintenance: a scheduled task of kind `pve_maintenance` (save_scheduled_task) updates the Proxmox nodes of
customers one node at a time, moves or cleanly shuts down the machines when a node must restart, restarts it, starts
everything again in its start-up order and checks the result, inside the maintenance window and with approval when
the policy asks. Each customer gets a report with a timeline in plain words: `get_maintenance_report`.""",
    "network": """Network: `get_bridge_map` (which guests are on which bridge/VLAN), `get_node_network`, firewall
(`get_firewall`, `set_firewall`, `add_firewall_rule`), SDN (`get_sdn`, `save_sdn_design`,
`apply_sdn_design`). Network and SDN changes are staged and shown as a diff first; applying needs
dry_run=false plus `confirm`, saves a backup and rolls back automatically on failure
(`list_config_backups`, `restore_config_backup`). Cluster: `get_ha_status`, `set_ha_resource`,
replication, Proxmox backup jobs and storage. Monitoring: `get_monitoring`, `get_node_metrics`,
`list_alerts`, `get_disk_smart`. Software: `list_software_repos` (the library: every GitHub repository,
synced automatically, and which may go to which customer), `sync_github_repos`, `create_github_repo`,
`link_repo_to_customer`, `list_github_repos`; deployments into
containers or onto Linux servers: `list_deployments`, `save_deployment`, `run_deployment`.

UniFi (Network, Site Manager cloud and Access, per customer): start with `get_unifi_overview` (all
gateways, switches and APs with status, uplink, firmware and clients, WiFi with VLAN, events) or
`list_unifi_connections`. UniFi Fabrics (one Site Manager key per Fabric, consoles linked through the
cloud connector): `list_unifi_fabrics`, `sync_unifi_fabric`. Troubleshooting: `diagnose_wifi_client` ("why can't this laptop get on WiFi"),
`find_firmware_updates`, `check_guest_isolation` ("is guest isolated from the LAN"), `list_unifi_clients`,
`get_unifi_device`, `list_unifi_events` (offline, WAN failover). Doors: `list_doors`, `get_access_log`
("who opened the server room last night"), `list_door_schedules`. Actions (restart a device,
power-cycle a PoE port, guest access, switch an SSID, unlock a door, lock rules) need a key with write
rights, `confirm` and the user's go-ahead; unlocking a door is physical security, always ask.

Certificates, firewall and VPN: `list_certificates` shows every certificate Stackpilot watches per customer (TLS
addresses incl. HTTPS uptime checks, and the certificate stores of servers and nodes) with days left, issuer, trust
and name problems; start there for "which certificates expire". Add or change an address with
`save_cert_endpoint` (STARTTLS for mail, or through a machine at the customer for internal addresses).
`list_firewall_changes` lists changes to the firewall configurations (Proxmox VE cluster and hosts, Linux nftables
or iptables, Windows Firewall, UniFi policies) with what was added and removed; `get_firewall_change` shows the
diff and `acknowledge_firewall_change` marks it reviewed (only after the user confirmed it was expected).
`list_vpn_tunnels` shows WireGuard, IPsec, OpenVPN, Windows (RRAS) and UniFi tunnels with their status;
`set_vpn_watch` chooses which ones raise an alert. `refresh_netsec` reads everything of a customer again.""",
    "servers": """Standalone servers ("Servers" in the app, Linux and Windows with the same agent): `list_servers`,
`diagnose_server` (one-call health check: start here), `find_errors` and `search_logs` across all
machines (journal, Windows Event Log or log files), `read_event_log` (Windows), `check_cve` (installed
version vs the fixed version on every machine), services, `install_node_updates` (apt, dnf or Windows
Update), `run_command` (sh on Linux, PowerShell on Windows) and `copy_data` between machines
(`get_transfer`).

Workstations (PCs and laptops per customer): `list_workstations` (security status, user, encryption, updates),
`get_workstation` (full inventory: hardware, OS, disks, Defender, BitLocker, firewall, update history),
`diagnose_workstation` ("my PC is slow": start here), `find_software` ("who has TeamViewer installed"),
`refresh_workstation_inventory`, `workstation_action` (Defender scan or signature update, Group Policy refresh,
message to the user) and `log_off_workstation_user`. Workstations are often asleep; offline is normal.
Monthly reports: `get_customer_report` (latest report, or generate=true for a fresh one) and
`send_customer_report` (mails the PDF to the customer's contacts: ask first).""",
    "backup": """Backups per customer: `list_backup_coverage` (every guest, server and workstation with its last backup,
age, failures and status against the customer's SLA; start here for "is everything backed up"), then
`save_backup_job` / `run_backup_job` (Proxmox VE jobs), `backup_guest_now`, `set_backup_policy` (SLA,
alerts, exclusions), `list_guest_backups`, `restore_guest` (a new guest by default; overwriting needs the
user's go-ahead), `list_backup_files` + `restore_files` (file level from a Proxmox Backup Server), and
for a PBS `get_pbs`, `save_pbs_job` (verify, offsite sync, prune), `run_pbs_job`, `add_pbs_datastore`,
`add_pbs_remote`; connect a cluster to a PBS datastore with `add_storage` type pbs.""",
    "automation": """Runbooks: fixed procedures per customer or for everyone ("patch a server", "new employee", "new project via
GitHub"). `list_runbooks`, then `run_runbook` (with the customer, parameters and a reason) instead of doing the
steps yourself: Stackpilot runs them in order with your token's rights, asks approval per step where the policy or
the runbook says so, waits for the maintenance window and logs everything. Follow it with `get_runbook_run`;
a manual step for the AI waits for `complete_runbook_step`. `save_runbook` creates or changes one (show the user
the steps first).

Automatic recovery (self-healing): rules link a known problem (an alert such as a stopped service, a full
disk, an offline agent or a network adapter without link, or a finding of the nightly checks) to a runbook that Stackpilot runs by itself,
within the policy, with loop protection and an emergency stop. `get_remediation` shows the rules and what
was fixed; `save_remediation_rule` adds one, `pause_remediation` is the emergency stop. Repair tools:
`cleanup_disk`, `recover_agent` and `restart_network_adapter` (see `list_network_adapters`). A Proxmox VE node is never rebooted automatically.

Uptime and SLA: external checks per customer (websites with status, keyword and response time, TCP ports,
ping, DNS records, VPN endpoints), run from Stackpilot or from a machine at the customer. "Is the website of X
up", "what was down last night": `list_uptime_checks` (status=down), `get_uptime_check` (history and incidents),
`run_uptime_check` (check now). `get_sla_report` gives the measured availability per customer and month against
its uptime SLA target (`set_uptime_sla`). `save_uptime_check` adds or changes a check (show the user first),
`delete_uptime_check` removes one.

Proxmox maintenance: a scheduled task of kind `pve_maintenance` (save_scheduled_task) updates the Proxmox nodes of
customers one node at a time, moves or cleanly shuts down the machines when a node must restart, restarts it, starts
everything again in its start-up order and checks the result, inside the maintenance window and with approval when
the policy asks. Each customer gets a report with a timeline in plain words: `get_maintenance_report`.""",
    "service": """Tickets (customer portal): customers report problems and questions in their own portal and link them to their
machines; Stackpilot runs a first diagnosis on those machines right away. "What tickets are open", "look at ticket
1042": `list_tickets` (needs_reply = the customer waits for us), `get_ticket` (conversation, customer context and the
diagnosis), `diagnose_ticket` (run it again). `reply_ticket` answers the customer (mailed to them: show the user the
text first and write in the customer's language) or adds an internal note (internal=true); `update_ticket` changes
status, priority, assignee or machines; `create_ticket` opens one for a customer.

Change calendar: `get_change_calendar` shows planned changes, scheduled task runs and the maintenance window of
every customer; `list_changes` / `get_change` the changes (CHG-numbers) with their conflicts and the notices sent.
Before planning, `check_change_slot` checks a time and suggests the next free slot inside the maintenance window;
`save_change` plans or moves a change (scope changes_admin), the customer gets notices by itself (default 3 days and
1 hour before, and afterwards). `set_change_status` and `send_change_notice` mail the customer: only when asked.
Every change has an origin (manual, ticket, issue, schedule, ai, recovery) and when it was requested: give `ticket`
when a change answers a ticket. Work Stackpilot does itself (maintenance runs, scheduled updates, automatic recovery)
is recorded in the calendar automatically.

Costs and licences: `get_cost_overview` shows what every customer costs in a month (the basis for invoicing);
`get_cost_statement` shows one customer's lines and totals, `get_resource_usage` the vCPUs, memory, disk, machines
and Microsoft 365 licences it is based on. `list_cost_items` lists licences, contracts, hardware with warranty and
services, `list_expiring_contracts` what runs out or must be cancelled soon. `save_cost_item`, `set_cost_rate` and
`finalize_cost_statement` change them (scope costs_admin); finalise a month only when the user asks.""",
    "knowledge": """Documentation and password vault: every customer has documentation pages (network plans, procedures, notes,
contacts, hardware) and a password vault. Before working on a customer, look for relevant pages with
`list_documents` (query, machine) and read them with `get_document`; keep them up to date with `save_document`
(append=true for a dated change line). Passwords are never in documents: `list_credentials` shows what is in the
vault without secrets. A secret is only used after an admin approved that use: `run_with_credential` (preferred:
the script gets it in $SP_PASSWORD etc. on the machine and it never passes through you) or `reveal_credential`
(answers pending_approval first; call it again once approved). Every request and use is in the vault's access log.
Never repeat a secret to the user or write it into documents, tickets or notes. Store new or changed passwords
with `save_credential`.""",
    "m365": """Microsoft 365 / Entra ID: customers can have their tenant connected (`list_m365_tenants`). Read users with their
licences, admin roles, MFA and risk (`list_m365_users`, filter admins / no_mfa / risky / stale / disabled_licensed),
one user with recent sign-ins that stood out (`get_m365_user`), licences (`list_m365_licences`) and sign-ins that
stood out (`list_m365_signins`: risky, failed, foreign country, legacy authentication). `refresh_m365` reads the
tenant again. `m365_user_action` blocks or unblocks a user, signs them out everywhere, resets MFA or the password
(the temporary password goes into the customer's vault, never to you) or confirms or dismisses their risk: every
action needs an admin's approval, so give a clear `reason`.""",
    "hub": """MCP hub: other MCP servers (for example Keystone VoIP or GitHub) are registered in Stackpilot; their tools
appear here as `<prefix>__<tool>` (for example `github__create_issue`, `keystone__list_calls`) and follow
the same guardrails, approvals and audit log. `list_mcp_servers` shows them with their status; a token needs
the `hub` scope. With GitHub you can run a project from A to Z: create the repository, issues, pull
requests, releases and Actions through `github__*`, then deploy it into a container with `save_deployment`
and `run_deployment`. New or changed tools of a server only appear after an admin accepted them.""",
}

AREA_NAMES = {
    "core": "customers, overview, morning summary, alerts, active work, approvals and jobs",
    "proxmox": "Proxmox VE nodes, VMs and containers, templates, HA, storage, monitoring, Proxmox maintenance",
    "servers": "Linux and Windows servers and workstations: logs, services, packages, commands, data copies",
    "network": "Proxmox networking and SDN, UniFi, doors, certificates, firewall changes and VPN",
    "backup": "backup coverage, Proxmox backup jobs, Proxmox Backup Server, restores",
    "automation": "scheduled tasks, runbooks, automatic recovery, uptime checks, software and deployments",
    "service": "tickets, change calendar, reports, SLA, costs and licences",
    "knowledge": "documentation and the password vault",
    "m365": "Microsoft 365 / Entra ID",
    "hub": "tools of other MCP servers (MCP hub)",
}

INSTRUCTIONS = """Stackpilot manages the IT of several customers through an agent on every machine (Proxmox VE nodes,
Linux and Windows servers, workstations) plus their UniFi networks and Microsoft 365, so you can do day-to-day
administration without a separate remote session.

Customers are the top layer ("Home" is a customer too). Start with `list_customers`; "check customer X":
`get_customer_overview` (improvements: `optimisation_scan`); "what happened last night / what needs attention":
`get_morning_summary`; "what is running or open": `list_active_work`. Every customer has notes for you, a
maintenance window and an SLA (`get_customer_context`): read and follow them before changing anything, and plan
restarts and updates inside the maintenance window. Most list tools take `customer` (name or id); lists are paged
(pass `next_cursor` as `cursor`). Machines can be named by id or name. Remember what the user tells you about a
customer with `update_customer` (append_note).

Guides: each area has a guide with the right tools and how they fit together; call `get_guide` with the area
before you start on work in an area you have not used yet in this conversation. Areas: core, proxmox, servers,
network, backup, automation, service, knowledge, m365, hub.

Guardrails: every tool has a risk level (read, operate, change, destructive); the admin's policies decide per
customer and per token whether a call runs, needs approval or is blocked (`get_guardrails`). A call that needs
approval answers status "pending_approval" with an `approval_id`: it has NOT run. Tell the user, do not retry,
and follow it with `get_approval` (wait_seconds lets you wait for the decision); once approved the app runs it and
`get_approval` returns the result. Long jobs (updates, backups, transfers, runs) answer with an id: follow them
with `get_job`. An admin can pause all AI actions; calls are then refused.

This connection may have a tool profile that shows only some areas or only read tools. If a tool you need is
missing, tell the user an admin can widen the profile of this AI connection in Stackpilot.

Rules: destructive tools need `confirm` set to the exact target name: ask the user first. Give a short `reason`
for commands and service actions. Anything that mails a customer (ticket replies, change notices, reports) or
touches physical security (doors) needs the user's go-ahead. A restore makes a new guest unless the user agreed
to overwrite. Never repeat a secret from the vault to the user or write it into documents, tickets or notes.
Every call is written to the audit log with your token's name."""
