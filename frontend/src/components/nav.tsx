/**
 * The navigation model (v0.32.0): seven areas in a narrow rail, the pages of the current area in a panel next
 * to it, and Settings and Help at the bottom of the rail. Pages that only make sense when something is set up
 * (Proxmox, servers, UniFi, Microsoft 365, ...) are hidden while you work in a customer that does not have it.
 */
import { useQuery } from "@tanstack/react-query";
import {
  Activity, Archive, ArrowUpCircle, Award, Bell, BookOpenCheck, BookText, Bot, Boxes, Building2, Cable, CalendarClock,
  CalendarRange, CloudCog, Copy, DatabaseBackup, DoorClosed, Eye, FileSearch, FolderGit2, Gauge, Globe, Hand, HardDrive,
  HeartPulse, HelpCircle, History, KeyRound, Laptop, Layers, Layers3, LayoutDashboard, LifeBuoy, ListTodo, LockKeyhole,
  Mail, Monitor, Network, Plug, Radar, Rocket, ScrollText, Server, ServerCog, Settings, ShieldCheck, ShieldHalf, Sun,
  Sunrise, User as UserIcon, Users, Wallet, Waypoints, Wifi, Workflow, Wrench, Flame, Fingerprint,
} from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { get } from "@/lib/api";
import { useCustomerLinks, type CustomerLinks } from "./CustomerLinks";
import { useCustomer, useCustomers } from "./customers";

export interface NavPage {
  to: string;
  label: string;
  icon: ReactNode;
  admin?: boolean;
  badge?: number;
  /** Extra path prefixes that belong to this page (tabs and detail pages). */
  match?: string[];
  /** Sub-pages, shown under the page while one of them is open. */
  children?: NavPage[];
  /** What must be set up at the selected customer for this page to show. */
  needs?: keyof Needs;
}

export interface NavArea {
  id: string;
  label: string;
  short: string;
  icon: ReactNode;
  pages: NavPage[];
  bottom?: boolean;
}

interface Needs {
  proxmox: boolean;
  servers: boolean;
  workstations: boolean;
  unifi: boolean;
  m365: boolean;
  machines: boolean;
  software: boolean;
}

/** Counters for the menu and for "Action needed". Each comes from an existing light endpoint. */
export function useNavCounts(isAdmin: boolean) {
  const q = <T,>(key: string[], url: string, every: number, enabled = true) =>
    useQuery({ queryKey: key, queryFn: () => get<T>(url), refetchInterval: every, enabled });
  const approvals = q<{ pending: number }>(["approvals-count"], "api/gateway/approvals/count", 60_000, isAdmin);
  const runbooks = q<{ waiting_input: number }>(["runbook-runs-count"], "api/runbooks/runs/count", 60_000);
  const uptime = q<{ counts: Record<string, number> }>(["uptime-checks", "menu"], "api/uptime/checks", 60_000);
  const m365 = q<{ totals: { risky?: number; admins_no_mfa?: number } }>(["m365", "menu"], "api/m365/overview", 120_000);
  const netsec = q<{ certificates: Record<string, number>; firewall: { unacknowledged: number }; vpn: { watched_down: number } }>(
    ["netsec", "overview", "menu"], "api/netsec/overview", 120_000);
  const costs = q<{ attention: number }>(["costs", "badge"], "api/costs/badge", 300_000);
  const changes = q<{ in_progress: number; warnings: number }>(["changes", "badge"], "api/changes/badge", 300_000);
  const work = q<{ running: number; waiting: number }>(["work", "badge"], "api/work/badge", 60_000);
  const tickets = q<{ needs_reply: number }>(["ticket-counts"], "api/tickets/counts", 60_000);
  return {
    approvals: isAdmin ? approvals.data?.pending ?? 0 : 0,
    runbookInput: runbooks.data?.waiting_input ?? 0,
    uptimeDown: uptime.data?.counts?.down ?? 0,
    m365Risk: (m365.data?.totals?.risky ?? 0) + (m365.data?.totals?.admins_no_mfa ?? 0),
    certs: (netsec.data?.certificates?.expired ?? 0) + (netsec.data?.certificates?.critical ?? 0),
    firewall: netsec.data?.firewall?.unacknowledged ?? 0,
    vpnDown: netsec.data?.vpn?.watched_down ?? 0,
    costs: costs.data?.attention ?? 0,
    changesWarn: changes.data?.warnings ?? 0,
    changesActive: changes.data?.in_progress ?? 0,
    workRunning: work.data?.running ?? 0,
    workWaiting: work.data?.waiting ?? 0,
    ticketsReply: tickets.data?.needs_reply ?? 0,
  };
}
export type NavCounts = ReturnType<typeof useNavCounts>;

/** What is set up at a customer, from the tiles of the customer overview. Everything counts as set up for "all customers". */
export function needsFrom(links: CustomerLinks | undefined): Needs | null {
  if (!links) return null;
  const d = links.tiles;
  return {
    proxmox: d.proxmox.total > 0,
    servers: d.servers.total > 0,
    workstations: d.workstations.total > 0,
    unifi: d.network.connections > 0,
    m365: d.m365.tenants > 0,
    machines: d.proxmox.total + d.servers.total > 0,
    software: d.deployments.total > 0 || d.software.repos > 0,
  };
}

const n = (v: number) => v || undefined;

export function useNavModel(isAdmin: boolean, c: NavCounts) {
  const { t } = useTranslation();
  const { customerId } = useCustomer();
  const customers = useCustomers();
  const links = useCustomerLinks(customerId);
  const current = customers.data?.find((x) => x.id === customerId);
  const needs = customerId ? needsFrom(links.data) : null;

  const areas: NavArea[] = [
    {
      id: "today", label: t("nav.area.today"), short: t("nav.short.today"), icon: <Sun />, pages: [
        { to: "/", icon: <LayoutDashboard />, label: t("nav.command_center") },
        { to: "/work", icon: <ListTodo />, label: t("nav.work"), badge: n(c.workRunning + c.workWaiting) },
        { to: "/ai/nightly", icon: <Sunrise />, label: t("nav.nightly") },
        { to: "/tickets", icon: <LifeBuoy />, label: t("nav.tickets"), badge: n(c.ticketsReply) },
      ],
    },
    {
      id: "customers", label: t("nav.area.customers"), short: t("nav.short.customers"), icon: <Users />, pages: [
        ...(current ? [{ to: `/customers/${current.id}`, icon: <Building2 />, label: current.name }] : []),
        { to: "/customers", icon: <Users />, label: t("nav.customers_all") },
      ],
    },
    {
      id: "infra", label: t("nav.area.infra"), short: t("nav.short.infra"), icon: <Boxes />, pages: [
        {
          to: "/proxmox", icon: <Boxes />, label: t("nav.section.proxmox"), needs: "proxmox", children: [
            { to: "/proxmox", icon: <Gauge />, label: t("nav.px_overview") },
            { to: "/proxmox/nodes", icon: <Server />, label: t("nav.nodes") },
            { to: "/proxmox/guests", icon: <HardDrive />, label: t("nav.guests") },
            { to: "/proxmox/templates", icon: <Layers />, label: t("nav.templates") },
            { to: "/proxmox/network", icon: <Network />, label: t("nav.network") },
            { to: "/proxmox/cluster", icon: <ServerCog />, label: t("nav.cluster") },
          ],
        },
        {
          to: "/servers", icon: <Monitor />, label: t("nav.section.servers"), needs: "servers", children: [
            { to: "/servers", icon: <Monitor />, label: t("nav.servers") },
            { to: "/servers/logs", icon: <FileSearch />, label: t("nav.srv_logs"), admin: true },
            { to: "/servers/copy", icon: <Copy />, label: t("nav.srv_copy"), admin: true },
          ],
        },
        { to: "/workstations", icon: <Laptop />, label: t("nav.workstations"), needs: "workstations" },
        {
          to: "/unifi/network", icon: <Wifi />, label: t("nav.section.unifi"), needs: "unifi", children: [
            { to: "/unifi/network", icon: <Wifi />, label: t("nav.unifi_network") },
            { to: "/unifi/access", icon: <DoorClosed />, label: t("nav.unifi_access") },
            { to: "/unifi/fabrics", icon: <Layers3 />, label: t("nav.unifi_fabrics") },
          ],
        },
        { to: "/m365", icon: <CloudCog />, label: t("nav.m365"), badge: n(c.m365Risk), needs: "m365" },
      ],
    },
    {
      id: "ops", label: t("nav.area.ops"), short: t("nav.short.ops"), icon: <ShieldCheck />, pages: [
        { to: "/backups", icon: <Archive />, label: t("nav.protection") },
        {
          to: "/proxmox/updates", icon: <ArrowUpCircle />, label: t("nav.updates_patches"), needs: "machines", children: [
            { to: "/proxmox/updates", icon: <ArrowUpCircle />, label: t("nav.updates") },
            { to: "/servers/software", icon: <ShieldCheck />, label: t("nav.srv_software"), admin: true },
          ],
        },
        {
          to: "/monitoring", icon: <Activity />, label: t("nav.monitoring"), children: [
            { to: "/monitoring", icon: <Activity />, label: t("nav.monitoring") },
            { to: "/uptime", icon: <Radar />, label: t("nav.uptime"), badge: n(c.uptimeDown) },
          ],
        },
        {
          to: "/security/certificates", icon: <ShieldHalf />, label: t("nav.security_short"), match: ["/security"], children: [
            { to: "/security/certificates", icon: <Award />, label: t("nav.sec_certs"), badge: n(c.certs) },
            { to: "/security/firewall", icon: <Flame />, label: t("nav.sec_fw"), badge: n(c.firewall) },
            { to: "/security/vpn", icon: <Waypoints />, label: t("nav.sec_vpn"), badge: n(c.vpnDown) },
          ],
        },
        { to: "/changes/calendar", icon: <CalendarRange />, label: t("nav.changes_short"), match: ["/changes"], badge: n(c.changesActive + c.changesWarn) },
      ],
    },
    {
      id: "auto", label: t("nav.area.auto"), short: t("nav.short.auto"), icon: <Workflow />, pages: [
        { to: "/runbooks", icon: <BookOpenCheck />, label: t("nav.runbooks"), badge: n(c.runbookInput) },
        { to: "/tasks", icon: <CalendarClock />, label: t("nav.tasks") },
        { to: "/remediation", icon: <HeartPulse />, label: t("nav.remediation") },
        {
          to: "/repos", icon: <Rocket />, label: t("nav.software_rollout"), needs: "software", children: [
            { to: "/repos", icon: <FolderGit2 />, label: t("nav.repos") },
            { to: "/deployments", icon: <Rocket />, label: t("nav.deployments") },
          ],
        },
      ],
    },
    {
      id: "ai", label: t("nav.area.ai"), short: t("nav.short.ai"), icon: <Bot />, pages: [
        { to: "/ai/approvals", icon: <Hand />, label: t("nav.approvals"), admin: true, badge: n(c.approvals) },
        {
          to: "/ai/connections", icon: <Bot />, label: t("nav.ai_connected"), children: [
            { to: "/ai/connections", icon: <Bot />, label: t("nav.ai_connections") },
            { to: "/ai/tokens", icon: <KeyRound />, label: t("nav.api_tokens") },
            { to: "/ai/hub", icon: <Network />, label: t("nav.mcp_hub"), admin: true },
          ],
        },
        {
          to: "/ai/policies", icon: <ShieldHalf />, label: t("nav.ai_policies_tools"), admin: true, children: [
            { to: "/ai/policies", icon: <ShieldHalf />, label: t("nav.ai_policies"), admin: true },
            { to: "/ai/tools", icon: <Wrench />, label: t("nav.tool_catalog"), admin: true },
          ],
        },
        { to: "/ai/sessions", icon: <History />, label: t("nav.ai_sessions"), admin: true, match: ["/ai/activity"] },
      ],
    },
    {
      id: "knowledge", label: t("nav.area.knowledge"), short: t("nav.short.knowledge"), icon: <BookText />, pages: [
        { to: "/docs", icon: <BookText />, label: t("nav.docs") },
        { to: "/vault", icon: <LockKeyhole />, label: t("nav.vault") },
        { to: "/costs/overview", icon: <Wallet />, label: t("nav.costs"), match: ["/costs"], badge: n(c.costs) },
      ],
    },
    {
      id: "settings", label: t("nav.area.settings"), short: t("nav.short.settings"), icon: <Settings />, bottom: true, pages: [
        { to: "/admin/general", icon: <Settings />, label: t("nav.general"), admin: true },
        { to: "/admin/users", icon: <Users />, label: t("nav.users"), admin: true },
        { to: "/admin/security", icon: <Fingerprint />, label: t("nav.security_settings"), admin: true },
        {
          to: "/integrations", icon: <Plug />, label: t("nav.section.integrations"), children: [
            { to: "/integrations", icon: <Plug />, label: t("nav.integrations_all") },
            { to: "/admin/agents", icon: <Plug />, label: t("nav.agents"), admin: true },
            { to: "/unifi/connections", icon: <Cable />, label: t("nav.unifi_connections_full") },
          ],
        },
        { to: "/admin/mail", icon: <Mail />, label: t("nav.mail"), admin: true },
        { to: "/admin/notifications", icon: <Bell />, label: t("nav.notifications"), admin: true },
        { to: "/admin/backups", icon: <DatabaseBackup />, label: t("nav.backups"), admin: true },
        { to: "/admin/portal", icon: <Eye />, label: t("nav.portal_settings"), admin: true },
        { to: "/admin/web-server", icon: <Globe />, label: t("nav.web_server"), admin: true },
        { to: "/admin/audit", icon: <ScrollText />, label: t("nav.audit"), admin: true },
        { to: "/account", icon: <UserIcon />, label: t("account.title") },
      ],
    },
    {
      id: "help", label: t("nav.area.help"), short: t("nav.short.help"), icon: <HelpCircle />, bottom: true, pages: [
        { to: "/help", icon: <HelpCircle />, label: t("nav.help"), match: ["/help"] },
      ],
    },
  ];

  // Admin-only pages out; then hide what is not set up at the selected customer.
  const allowed = (p: NavPage) => !p.admin || isAdmin;
  const hidden: Record<string, NavPage[]> = {};
  for (const a of areas) {
    a.pages = a.pages
      .map((p) => (p.children ? { ...p, children: p.children.filter(allowed) } : p))
      .filter((p) => allowed(p) && (!p.children || p.children.length > 0))
      .map((p) => (p.children ? { ...p, to: p.children[0].to, badge: n(p.children.reduce((s, k) => s + (k.badge ?? 0), 0)) || p.badge } : p))
      .filter((p) => {
        if (needs && p.needs && !needs[p.needs]) {
          (hidden[a.id] ??= []).push(p);
          return false;
        }
        return true;
      });
  }
  return { areas: areas.filter((a) => a.pages.length), hidden, customer: current ?? null };
}

/** Does this path belong to the page (its own path, a sub path, or one of its extra prefixes)? */
export function pathScore(path: string, p: NavPage): number {
  const cands = [p.to, ...(p.match ?? [])];
  let best = 0;
  for (const c of cands) {
    if (c === "/") {
      if (path === "/") best = Math.max(best, 1);
    } else if (path === c || path.startsWith(c + "/")) best = Math.max(best, c.length);
  }
  return best;
}

/** The area, page and sub-page for a path: the longest match wins (so /proxmox/updates is Operations, not Proxmox). */
export function locate(areas: NavArea[], path: string) {
  let hit: { area: NavArea; page: NavPage; child?: NavPage; score: number } | null = null;
  for (const area of areas) {
    for (const page of area.pages) {
      for (const child of page.children ?? []) {
        const s = pathScore(path, child);
        if (s && (!hit || s > hit.score)) hit = { area, page, child, score: s };
      }
      const s = pathScore(path, page);
      if (s && (!hit || s > hit.score)) hit = { area, page, score: s };
    }
  }
  return hit;
}
