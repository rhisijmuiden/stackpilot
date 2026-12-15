import * as DM from "@radix-ui/react-dropdown-menu";
import { useQuery } from "@tanstack/react-query";
import { Bell, ChevronDown, ChevronRight, ChevronsLeft, Eye, Info, Languages, ListTodo, LogOut, Menu, Monitor, Moon, Plus, Rows3, Rows4, Search, Sun, User as UserIcon, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { post, get, patch } from "@/lib/api";
import { applyDensity, applyTheme, localStorageGet, localStorageSet, useAuth } from "@/lib/auth";
import type { SystemInfo } from "@/lib/types";
import { appUrl, cn } from "@/lib/utils";
import { InfoDialog } from "./InfoDialog";
import { CUSTOMER_CSS, CustomerSwitcher, useCustomer, useCustomers } from "./customers";
import { CommandPalette, type PageEntry } from "./CommandPalette";
import { locate, useNavCounts, useNavModel, type NavArea, type NavCounts, type NavPage } from "./nav";
import { Kbd } from "./ui/misc";
import { useLiveEvents } from "./useLiveEvents";
import { PausedBanner } from "@/pages/Gateway";
import { KillSwitchBanner } from "@/components/security/KillSwitch";
import { NoApproverBanner } from "@/components/security/NoApproverBanner";
import i18n from "@/i18n";
import { toast } from "sonner";

export function Layout() {
  const { t } = useTranslation();
  const { user, status, refresh } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [infoOpen, setInfoOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const info = useQuery({ queryKey: ["system-info"], queryFn: () => get<SystemInfo>("api/system/info"), refetchInterval: 5 * 60_000 });
  useLiveEvents();
  const isAdmin = user?.role === "admin";
  const { customerId } = useCustomer();

  useEffect(() => {
    if (!isAdmin) return;
    const onApproval = (e: Event) => {
      const d = (e as CustomEvent).detail as { id?: string; tool?: string; who?: string; test?: boolean };
      toast(d.test ? t("gw.toast.test") : t("gw.toast.new", { tool: d.tool ?? "", who: d.who ?? "AI" }), {
        duration: 12_000,
        action: { label: t("gw.appr.review"), onClick: () => navigate(d.id ? `/ai/approvals?id=${d.id}` : "/ai/approvals") },
      });
    };
    const onNightly = (e: Event) => {
      const d = (e as CustomEvent).detail as { high?: number; new?: number; proposals?: number };
      toast(t("nightly.toast", { high: d.high ?? 0, new: d.new ?? 0, proposals: d.proposals ?? 0 }), {
        duration: 20_000,
        action: { label: t("nightly.toast_open"), onClick: () => navigate("/ai/nightly") },
      });
    };
    const onRemediation = (e: Event) => {
      const d = (e as CustomEvent).detail as { status?: string; target?: string; rule?: string; note?: string };
      const text = d.status === "paused" ? t("rem.toast.paused", { note: d.note || "–" })
        : t(`rem.toast.${d.status}`, { target: d.target ?? "–", rule: d.rule ?? "", defaultValue: "" });
      if (!text) return;
      const show = d.status === "succeeded" ? toast.success : d.status === "failed" || d.status === "paused" || d.status === "skipped" ? toast.error : toast;
      show(text, { duration: 15_000, action: { label: t("rem.toast.open"), onClick: () => navigate("/remediation") } });
    };
    const onTicket = (e: Event) => {
      const d = (e as CustomEvent).detail as { id?: string; number?: number };
      toast(t("tk.toast", { number: d.number ?? "" }), {
        duration: 15_000,
        action: { label: t("tk.toast_open"), onClick: () => navigate(d.id ? `/tickets/${d.id}` : "/tickets") },
      });
    };
    const onVault = (e: Event) => {
      const d = (e as CustomEvent).detail as { item?: string; token?: string; action?: string; machine?: string };
      toast(t(d.action === "use" ? "vault.toast_use" : "vault.toast_reveal", { item: d.item ?? "", token: d.token ?? "AI", machine: d.machine ?? "" }), {
        duration: 15_000,
        action: { label: t("vault.toast_open"), onClick: () => navigate("/vault") },
      });
    };
    window.addEventListener("mmn:vault", onVault);
    window.addEventListener("mmn:ticket", onTicket);
    window.addEventListener("mmn:approval", onApproval);
    window.addEventListener("mmn:nightly", onNightly);
    window.addEventListener("mmn:remediation", onRemediation);
    return () => {
      window.removeEventListener("mmn:vault", onVault);
      window.removeEventListener("mmn:ticket", onTicket);
      window.removeEventListener("mmn:approval", onApproval);
      window.removeEventListener("mmn:nightly", onNightly);
      window.removeEventListener("mmn:remediation", onRemediation);
    };
  }, [isAdmin, navigate, t]);

  const counts = useNavCounts(isAdmin);
  const { areas, hidden, customer } = useNavModel(isAdmin, counts);
  const loc = useLocation();
  const here = locate(areas, loc.pathname);
  // Pages outside the menu (a detail page, the console) keep the last area open.
  const [lastArea, setLastArea] = useState<string>(() => localStorageGet("sp.area") || "today");
  const areaId = here?.area.id ?? lastArea;
  const area = areas.find((a) => a.id === areaId) ?? areas[0];
  useEffect(() => {
    if (!here) return;
    setLastArea(here.area.id);
    localStorageSet("sp.area", here.area.id);
    // Remember the last page per area, so the rail brings you back where you were.
    const m = readJson<Record<string, string>>("sp.area-pages", {});
    m[here.area.id] = loc.pathname + loc.search;
    localStorageSet("sp.area-pages", JSON.stringify(m));
  }, [here?.area.id, loc.pathname, loc.search]); // eslint-disable-line react-hooks/exhaustive-deps
  const [panelOpen, setPanelOpen] = useState(() => localStorageGet("sp.panel") !== "closed");
  const togglePanel = (v?: boolean) => setPanelOpen((cur) => {
    const next = v ?? !cur;
    localStorageSet("sp.panel", next ? "open" : "closed");
    return next;
  });
  const openArea = (a: NavArea) => {
    if (a.id === area.id && here) {
      togglePanel(true);
      return;
    }
    const m = readJson<Record<string, string>>("sp.area-pages", {});
    const last = m[a.id];
    const ok = last && locate(areas, last.split("?")[0])?.area.id === a.id;
    navigate(ok ? last : a.pages[0].to);
    togglePanel(true);
  };

  // Every page for the Ctrl+K search, with the area it lives in.
  const pages: PageEntry[] = [];
  for (const a of areas) {
    for (const p of a.pages) {
      if (p.children) p.children.forEach((k) => pages.push({ to: k.to, label: k.label, group: `${a.label} › ${p.label}` }));
      else pages.push({ to: p.to, label: p.label, group: a.label });
    }
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const logout = async () => {
    await post("api/auth/logout");
    await refresh();
    navigate("/login");
  };

  const [density, setDensity] = useState(() => localStorageGet("mmn-density") || "compact");
  const pickDensity = (d: string) => {
    localStorageSet("mmn-density", d);
    applyDensity(d);
    setDensity(d);
  };

  const setPref = async (data: { language?: string; theme?: string }) => {
    if (data.language) {
      localStorageSet("mmn-lang", data.language);
      i18n.changeLanguage(data.language);
    }
    if (data.theme) {
      localStorageSet("mmn-theme", data.theme);
      applyTheme(data.theme);
    }
    await patch("api/auth/me", data);
    await refresh();
  };

  const close = () => setMobileOpen(false);
  const rail = (
    <nav className="flex w-[72px] shrink-0 flex-col gap-0.5 overflow-y-auto bg-[#1b2a4a] px-1.5 py-2 text-white/75 dark:bg-[#0b1220]" aria-label={t("nav.menu")}>
      {areas.filter((a) => !a.bottom).map((a) => <RailButton key={a.id} area={a} active={a.id === area.id} onClick={() => { openArea(a); }} />)}
      <span className="flex-1" />
      {areas.filter((a) => a.bottom).map((a) => <RailButton key={a.id} area={a} active={a.id === area.id} onClick={() => { openArea(a); }} />)}
    </nav>
  );
  const hiddenHere = hidden[area.id] ?? [];
  const panel = (
    <aside className="flex w-[216px] shrink-0 flex-col border-r border-line bg-raised" aria-label={area.label}>
      <div className="flex items-center justify-between py-2.5 pl-4 pr-2">
        <span className="display truncate text-[15px]">{area.label}</span>
        <button type="button" onClick={() => togglePanel(false)} className="hidden cursor-pointer rounded p-1 text-muted hover:bg-sunken hover:text-ink lg:block" title={t("nav.panel_collapse")} aria-label={t("nav.panel_collapse")}>
          <ChevronsLeft className="size-4" />
        </button>
      </div>
      {customer && area.id !== "settings" && area.id !== "help" && <CustomerChip />}
      <div className="flex-1 space-y-px overflow-y-auto px-2 pb-3">
        {area.pages.map((p) => <PanelItem key={p.to + p.label} page={p} here={here} onNavigate={close} />)}
        {customer && hiddenHere.length > 0 && (
          <NavLink to={`/customers/${customer.id}`} onClick={close} className="mt-2 flex items-center gap-2 rounded-md px-2 py-1.5 text-[12.5px] font-semibold text-accent-text hover:bg-sunken"
            title={hiddenHere.map((p) => p.label).join(", ")}>
            <Plus className="size-4 shrink-0" />
            <span className="truncate">{hiddenHere.length === 1 ? t("nav.connect_one", { name: hiddenHere[0].label }) : t("nav.connect_many", { count: hiddenHere.length })}</span>
          </NavLink>
        )}
      </div>
      <div className="hidden items-center gap-1.5 border-t border-line px-4 py-2 text-[11.5px] text-muted lg:flex">
        <Kbd>[</Kbd> {t("nav.panel_hint")}
      </div>
    </aside>
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.key !== "[" || e.ctrlKey || e.metaKey || e.altKey) return;
      if (el && (el.isContentEditable || /^(input|textarea|select)$/i.test(el.tagName))) return;
      togglePanel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const userMenu = (
    <DM.Root>
      <DM.Trigger className="flex cursor-pointer items-center gap-2 rounded-md px-1.5 py-1 text-white hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-lucht" aria-label={t("account.title")}>
        <span className="grid size-8 place-items-center rounded-full bg-lucht text-sm font-bold text-nacht">
          {(user?.full_name || user?.username || "?").slice(0, 1).toUpperCase()}
        </span>
        <span className="hidden text-left text-sm leading-tight xl:block">
          <span className="block font-semibold">{user?.full_name || user?.username}</span>
          <span className="block text-xs text-white/60">{user?.role === "admin" ? t("roles.admin") : t("roles.viewer")}</span>
        </span>
        <ChevronDown className="hidden size-4 text-white/60 sm:block" />
      </DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={6} className="z-50 min-w-56 rounded-md border border-line bg-raised p-1 shadow-xl">
          <DM.Item onSelect={() => navigate("/account")} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken">
            <UserIcon className="size-4" /> {t("account.title")}
          </DM.Item>
          <DM.Item onSelect={() => setInfoOpen(true)} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken">
            <Info className="size-4" /> {t("info.button")}
          </DM.Item>
          <DM.Separator className="my-1 h-px bg-line" />
          <div className="px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-muted">{t("account.language")}</div>
          {(["en", "nl"] as const).map((lng) => (
            <DM.Item key={lng} onSelect={() => setPref({ language: lng })} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken">
              <Languages className="size-4" /> {lng === "nl" ? "Nederlands" : "English"}
              {i18n.language === lng && <span className="ml-auto size-1.5 rounded-full bg-koraal" />}
            </DM.Item>
          ))}
          <DM.Separator className="my-1 h-px bg-line" />
          <div className="px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-muted">{t("account.theme")}</div>
          {(["system", "light", "dark"] as const).map((th) => (
            <DM.Item key={th} onSelect={() => setPref({ theme: th })} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken">
              {th === "light" ? <Sun className="size-4" /> : th === "dark" ? <Moon className="size-4" /> : <Monitor className="size-4" />}
              {t(`account.theme_${th}`)}
              {user?.theme === th && <span className="ml-auto size-1.5 rounded-full bg-koraal" />}
            </DM.Item>
          ))}
          <DM.Separator className="my-1 h-px bg-line" />
          <div className="px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-muted">{t("account.density")}</div>
          {(["compact", "comfortable"] as const).map((d) => (
            <DM.Item key={d} onSelect={() => pickDensity(d)} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-sunken">
              {d === "compact" ? <Rows4 className="size-4" /> : <Rows3 className="size-4" />}
              {t(`account.density_${d}`)}
              {density === d && <span className="ml-auto size-1.5 rounded-full bg-koraal" />}
            </DM.Item>
          ))}
          <DM.Separator className="my-1 h-px bg-line" />
          <DM.Item onSelect={logout} className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 text-sm text-offline outline-none data-[highlighted]:bg-sunken">
            <LogOut className="size-4" /> {t("auth.logout")}
          </DM.Item>
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );

  const pill = "flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full border border-white/20 px-3 py-1 text-xs font-semibold text-white/90 hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-lucht [&_svg]:size-3.5";

  return (
    <div className="flex h-full flex-col">
      <header className="z-30 flex h-12 shrink-0 items-center gap-2 bg-nacht px-3 text-white sm:gap-3 dark:border-b dark:border-line dark:bg-[#0a111e]">
        <button className="rounded-md p-2 hover:bg-white/10 lg:hidden" onClick={() => setMobileOpen(true)} aria-label={t("nav.open_menu")}>
          <Menu className="size-5" />
        </button>
        <NavLink to="/" className="flex shrink-0 items-center gap-2.5 lg:w-[188px]" aria-label={status?.app_name || "Stackpilot"}>
          <img src="brand/rhis-icon.svg" alt="" className="size-7 rounded-[7px]" />
          <span className="hidden leading-tight sm:block">
            <span className="display block text-[14px] leading-tight">{status?.app_name || "Stackpilot"}</span>
            <span className="block text-[9.5px] font-semibold uppercase tracking-wider text-white/55">Powered by RHIS</span>
          </span>
        </NavLink>
        <CustomerSwitcher onNavigate={() => setMobileOpen(false)} />
        <button
          type="button"
          onClick={() => setSearchOpen(true)}
          className="ml-1 hidden h-8 min-w-0 max-w-[380px] flex-1 cursor-pointer items-center gap-2 rounded-md border border-white/15 bg-white/[0.06] px-3 text-left text-[13px] text-white/60 hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-lucht md:flex"
        >
          <Search className="size-4 shrink-0" />
          <span className="flex-1 truncate">{t("top.search_ph")}</span>
          <kbd className="mono rounded border border-white/20 px-1.5 text-[10.5px]">Ctrl K</kbd>
        </button>
        <button type="button" onClick={() => setSearchOpen(true)} className="rounded-md p-2 hover:bg-white/10 md:hidden" aria-label={t("top.search")}>
          <Search className="size-5" />
        </button>
        <div className="ml-auto flex items-center gap-2">
          <ActionInbox counts={counts} isAdmin={isAdmin} />
          {isAdmin && customerId && (
            <a href={appUrl(`/portal?preview=${encodeURIComponent(customerId)}`)} target="_blank" rel="noreferrer" className={cn(pill, "hidden xl:flex")} title={t("top.view_as_customer_hint")}>
              <Eye /> {t("top.view_as_customer")}
            </a>
          )}
          <button type="button" onClick={() => setInfoOpen(true)} className={cn(pill, "hidden sm:flex")} title={t("info.button")}>
            <Info />
            <span className="mono">{info.data ? `${info.data.tag}${info.data.channel === "test" ? " · test" : ""}` : "…"}</span>
            {info.data?.update_available && <span className="rounded-full bg-koraal px-1.5 text-[10px] font-bold uppercase text-nacht">{t("info.update_badge")}</span>}
          </button>
          {userMenu}
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <div className="hidden shrink-0 lg:flex">
          {rail}
          {panelOpen && panel}
        </div>
        {mobileOpen && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <div className="absolute inset-0 bg-nacht/50" onClick={() => setMobileOpen(false)} />
            <div className="absolute inset-y-0 left-0 flex shadow-2xl">
              {rail}
              <div className="relative flex">
                {panel}
                <button className="absolute right-2 top-2 rounded p-1 hover:bg-sunken" onClick={() => setMobileOpen(false)} aria-label={t("nav.close_menu")}>
                  <X className="size-5" />
                </button>
              </div>
            </div>
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <KillSwitchBanner />
          <PausedBanner />
          <NoApproverBanner />
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-[1680px] px-4 py-3.5 lg:px-5 comfy:max-w-[1280px] comfy:py-6 comfy:lg:px-8 comfy:lg:py-8">
              {here && <Breadcrumbs here={here} path={loc.pathname} />}
              <Outlet />
            </div>
          </main>
        </div>
      </div>
      <InfoDialog open={infoOpen} onOpenChange={setInfoOpen} />
      <CommandPalette open={searchOpen} onOpenChange={setSearchOpen} pages={pages} />
    </div>
  );
}
function readJson<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorageGet(key) || "") as T;
  } catch {
    return fallback;
  }
}

function RailButton({ area, active, onClick }: { area: NavArea; active: boolean; onClick: () => void }) {
  const sum = area.pages.reduce((s, p) => s + (p.badge ?? 0), 0);
  return (
    <button type="button" onClick={onClick} title={area.label} aria-current={active ? "page" : undefined}
      className={cn("relative flex cursor-pointer flex-col items-center gap-1 rounded-lg px-0.5 pb-1.5 pt-2 text-center text-[10px] font-semibold leading-tight tracking-[-0.01em] transition-colors [&_svg]:size-5 focus:outline-none focus-visible:ring-2 focus-visible:ring-lucht",
        active ? "bg-white/[0.13] text-white" : "hover:bg-white/[0.08] hover:text-white")}>
      {active && <span className="absolute -left-1.5 bottom-2 top-2 w-[3px] rounded-r bg-koraal" />}
      {area.icon}
      <span className="w-full truncate">{area.short}</span>
      {sum > 0 && <span className="absolute right-1 top-0.5 min-w-4 rounded-full bg-koraal px-1 text-[9.5px] font-bold leading-4 text-nacht">{sum > 99 ? "99+" : sum}</span>}
    </button>
  );
}

type Here = NonNullable<ReturnType<typeof locate>>;

function PanelItem({ page, here, onNavigate }: { page: NavPage; here: Here | null; onNavigate: () => void }) {
  const active = here?.page === page || (!!here && here.page.to === page.to && here.page.label === page.label);
  const base = "flex h-[30px] items-center gap-2.5 rounded-md px-2 text-[13.5px] font-medium transition-colors [&_svg]:size-4 [&_svg]:shrink-0";
  return (
    <div>
      <NavLink to={page.to} end onClick={onNavigate}
        className={cn(base, active ? "bg-nacht text-white dark:bg-lucht/15 dark:text-ink [&_svg]:text-koraal" : "text-ink hover:bg-sunken [&_svg]:text-muted")}
        aria-current={active ? "page" : undefined}>
        {page.icon}
        <span className="min-w-0 flex-1 truncate">{page.label}</span>
        {!!page.badge && !(active && page.children) && <span className="min-w-5 rounded-full bg-koraal px-1.5 text-center text-[10.5px] font-bold leading-[18px] text-nacht">{page.badge}</span>}
      </NavLink>
      {active && page.children && page.children.length > 1 && (
        <div className="my-0.5 ml-[17px] space-y-px border-l border-line pl-2">
          {page.children.map((k) => {
            const on = here?.child?.to === k.to;
            return (
              <NavLink key={k.to} to={k.to} end onClick={onNavigate}
                className={cn("flex items-center gap-2 rounded px-2 py-[3px] text-[12.5px]", on ? "bg-sunken font-bold text-ink" : "text-muted hover:bg-sunken hover:text-ink")}>
                <span className="min-w-0 flex-1 truncate">{k.label}</span>
                {!!k.badge && <span className="min-w-4 rounded-full bg-koraal px-1 text-center text-[10px] font-bold leading-4 text-nacht">{k.badge}</span>}
              </NavLink>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** The selected customer at the top of the panel: everything below is limited to it. */
function CustomerChip() {
  const { t } = useTranslation();
  const { customerId, setCustomer } = useCustomer();
  const list = useCustomers();
  const current = list.data?.find((c) => c.id === customerId);
  if (!current) return null;
  const color = CUSTOMER_CSS[current.color] ?? "var(--lucht)";
  return (
    <div className="mx-2 mb-1.5 flex items-center gap-2 rounded-md px-2.5 py-1.5 text-[12.5px]" style={{ background: `color-mix(in srgb, ${color} 18%, var(--surface-raised))` }}
      title={t("top.band_filtered")}>
      <span className="size-2 shrink-0 rounded-full" style={{ background: color }} />
      <NavLink to={`/customers/${current.id}`} className="min-w-0 flex-1 truncate font-bold hover:underline">{current.name}</NavLink>
      <button type="button" onClick={() => setCustomer("")} className="shrink-0 cursor-pointer text-[11.5px] text-muted hover:text-ink hover:underline">{t("nav.clear_customer")}</button>
    </div>
  );
}

function Breadcrumbs({ here, path }: { here: Here; path: string }) {
  const { t } = useTranslation();
  const parts: { label: string; to?: string }[] = [{ label: here.area.label }];
  if (here.page.label !== here.area.label) parts.push({ label: here.page.label, to: here.child ? here.page.to : undefined });
  if (here.child && here.child.label !== here.page.label) parts.push({ label: here.child.label });
  // A detail page under a list (a node, a guest, a ticket): the list becomes a link.
  const target = here.child ?? here.page;
  const last = parts[parts.length - 1];
  if (path !== target.to && path !== "/") last.to = target.to;
  return (
    <nav aria-label={t("nav.breadcrumb")} className="mb-1 flex min-w-0 flex-wrap items-center gap-1 text-[12px] text-muted comfy:mb-2 comfy:text-[13px]">
      {parts.map((p, i) => (
        <span key={i} className="flex items-center gap-1">
          {i > 0 && <ChevronRight className="size-3 opacity-60" />}
          {p.to ? <NavLink to={p.to} className="hover:text-ink hover:underline">{p.label}</NavLink>
            : <span className={cn(i === parts.length - 1 && "font-semibold text-ink")}>{p.label}</span>}
        </span>
      ))}
    </nav>
  );
}

/** "Action needed": everything that waits for you, in one list instead of badges all over the menu. */
function ActionInbox({ counts: c, isAdmin }: { counts: NavCounts; isAdmin: boolean }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const items: { key: string; count: number; to: string; tone: "bad" | "warn" | "info" }[] = [
    { key: "approvals", count: isAdmin ? c.approvals : 0, to: "/ai/approvals", tone: "bad" },
    { key: "tickets", count: c.ticketsReply, to: "/tickets", tone: "bad" },
    { key: "runbooks", count: c.runbookInput, to: "/runbooks", tone: "bad" },
    { key: "uptime", count: c.uptimeDown, to: "/uptime", tone: "bad" },
    { key: "certs", count: c.certs, to: "/security/certificates", tone: "warn" },
    { key: "vpn", count: c.vpnDown, to: "/security/vpn", tone: "bad" },
    { key: "firewall", count: c.firewall, to: "/security/firewall", tone: "warn" },
    { key: "m365", count: c.m365Risk, to: "/m365", tone: "warn" },
    { key: "changes", count: c.changesWarn, to: "/changes/calendar", tone: "warn" },
    { key: "costs", count: c.costs, to: "/costs/overview", tone: "info" },
  ].filter((x) => x.count > 0) as { key: string; count: number; to: string; tone: "bad" | "warn" | "info" }[];
  const total = items.reduce((s, x) => s + x.count, 0);
  const dot = { bad: "bg-offline", warn: "bg-warning", info: "bg-lucht" };
  return (
    <DM.Root>
      <DM.Trigger
        className={cn("flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-lucht [&_svg]:size-3.5",
          total ? "border-koraal bg-koraal text-nacht hover:bg-koraal/90" : "border-white/20 text-white/80 hover:bg-white/10")}
        aria-label={t("inbox.title")}>
        <Bell />
        <span className="hidden sm:inline">{total ? t("inbox.title") : t("inbox.quiet")}</span>
        {total > 0 && <span className="font-bold tabular-nums">{total}</span>}
      </DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={8} className="z-50 w-[min(380px,calc(100vw-24px))] overflow-hidden rounded-md border border-line bg-raised shadow-xl">
          <div className="flex items-center justify-between border-b border-line px-3.5 py-2.5 text-[13px] font-bold">
            <span>{t("inbox.title")}</span>
            <span className="font-medium text-muted">{t("inbox.count", { count: items.length })}</span>
          </div>
          {items.length === 0 && <div className="px-3.5 py-5 text-center text-sm text-muted">{t("inbox.empty")}</div>}
          {items.map((x) => (
            <DM.Item key={x.key} onSelect={() => navigate(x.to)}
              className="flex cursor-pointer items-center gap-2.5 border-b border-line px-3.5 py-2 text-[13px] outline-none last:border-0 data-[highlighted]:bg-sunken">
              <span className={cn("size-2 shrink-0 rounded-full", dot[x.tone])} />
              <span className="min-w-0 flex-1">{t(`inbox.item.${x.key}`, { count: x.count })}</span>
              <ChevronRight className="size-4 shrink-0 text-muted" />
            </DM.Item>
          ))}
          <DM.Item onSelect={() => navigate("/work")} className="flex cursor-pointer items-center gap-2 border-t border-line bg-sunken/60 px-3.5 py-2 text-[12.5px] font-semibold outline-none data-[highlighted]:bg-sunken">
            <ListTodo className="size-4" /> {t("inbox.all_work")}
          </DM.Item>
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );
}
