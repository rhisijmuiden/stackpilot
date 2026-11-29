import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive, ArrowLeftRight, BookOpenCheck, Building2, CalendarClock, CalendarRange, CheckCircle2, ChevronRight, CircleDashed,
  Clock, Cpu, Hand, HeartPulse, ListChecks, Loader2, Pencil, Plus, RefreshCw, Rocket, Sunrise, Trash2, TriangleAlert, X,
} from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { useJobLabel } from "@/components/jobs";
import { useEnvironments } from "@/components/proxmox";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Segmented, Select, Switch, Textarea } from "@/components/ui/form";
import { Badge, EmptyState, PageHeader, Spinner, Stat } from "@/components/ui/misc";
import { del, errorMessage, get, post, put } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ActiveWork, ActiveWorkEntry, WorkItem, WorkSource, WorkStatus, WorkStep } from "@/lib/types";
import { cn, formatDate, timeAgo } from "@/lib/utils";

type View = "active" | "running" | "waiting" | "planned" | "problems" | "all";
const VIEWS: View[] = ["active", "running", "waiting", "planned", "problems", "all"];
const VIEW_STATUSES: Record<View, WorkStatus[]> = {
  active: ["running", "waiting", "blocked", "planned"],
  running: ["running"],
  waiting: ["waiting", "blocked"],
  planned: ["planned"],
  problems: ["failed", "blocked"],
  all: ["running", "waiting", "blocked", "planned", "failed", "done"],
};
const SOURCES: WorkSource[] = ["work_item", "task", "task_run", "runbook_run", "transfer", "node_job", "deployment",
  "approval", "change", "remediation", "nightly", "app_backup"];

const SOURCE_ICON: Record<WorkSource, ReactNode> = {
  work_item: <ListChecks />, task: <CalendarClock />, task_run: <CalendarClock />, runbook_run: <BookOpenCheck />,
  transfer: <ArrowLeftRight />, node_job: <Cpu />, deployment: <Rocket />, approval: <Hand />, change: <CalendarRange />,
  remediation: <HeartPulse />, nightly: <Sunrise />, app_backup: <Archive />,
};

const STATUS_TONE: Record<WorkStatus, "accent" | "warning" | "offline" | "neutral" | "online"> = {
  running: "accent", waiting: "warning", blocked: "offline", planned: "neutral", failed: "offline", done: "online",
};

function StatusBadge({ status }: { status: WorkStatus }) {
  const { t } = useTranslation();
  const icon = status === "running" ? <Loader2 className="size-3 animate-spin" />
    : status === "done" ? <CheckCircle2 className="size-3" />
      : status === "planned" ? <Clock className="size-3" />
        : status === "failed" || status === "blocked" ? <TriangleAlert className="size-3" /> : <CircleDashed className="size-3" />;
  return <Badge tone={STATUS_TONE[status]}>{icon}{t(`work.status_${status}`)}</Badge>;
}

function Progress({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2" title={`${value}%`}>
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-sunken">
        <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${Math.max(2, value)}%` }} />
      </div>
      <span className="mono w-9 text-right text-[11px] text-muted">{value}%</span>
    </div>
  );
}

/** The localised title: agent jobs get the name of their job kind; everything else keeps its own title. */
function useEntryTitle() {
  const { t } = useTranslation();
  const jobLabel = useJobLabel();
  return (e: ActiveWorkEntry) => {
    const customer = e.all_customers ? t("work.all_customers") : e.customer_name;
    let title = e.title;
    if (e.source === "node_job" && e.kind) title = `${e.machine ?? ""}: ${jobLabel(e.kind)}`;
    if (e.source === "nightly") title = t("work.nightly_title");
    if (e.source === "app_backup") title = t("work.app_backup_title", { kind: e.kind ?? "" });
    return { customer, title, full: `[${customer}] - ${title}` };
  };
}

function When({ e }: { e: ActiveWorkEntry }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  if (e.status === "planned" && e.next_at) return <span title={formatDate(e.next_at, lang)}>{t("work.starts", { when: timeAgo(e.next_at, lang) })}</span>;
  if ((e.status === "done" || e.status === "failed") && e.finished_at) return <span title={formatDate(e.finished_at, lang)}>{t("work.finished", { when: timeAgo(e.finished_at, lang) })}</span>;
  if (e.started_at) return <span title={formatDate(e.started_at, lang)}>{t("work.since", { when: timeAgo(e.started_at, lang) })}</span>;
  return null;
}

function EntryRow({ e, onOpenItem, showCustomer }: { e: ActiveWorkEntry; onOpenItem: (id: string) => void; showCustomer: boolean }) {
  const { t } = useTranslation();
  const title = useEntryTitle()(e);
  const waiting = e.waiting_on ? t(`work.waiting_${e.waiting_on}`, { defaultValue: e.waiting_on }) : null;
  const body = (
    <div className="flex items-center gap-4 px-5 py-3.5">
      <div className={cn("grid size-9 shrink-0 place-items-center rounded-md [&_svg]:size-[18px]",
        e.status === "running" ? "bg-accent-soft text-accent-text" : e.status === "failed" || e.status === "blocked" ? "bg-offline-soft text-offline"
          : e.status === "waiting" ? "bg-warning-soft text-warning" : "bg-sunken text-muted")}>
        {SOURCE_ICON[e.source]}
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-semibold">
          {showCustomer && <span className="text-muted">[{title.customer}] - </span>}{title.title}
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
          <span className="font-medium text-ink/80">{t(`work.source_${e.source}`)}</span>
          {e.source === "work_item" && e.kind && <span>· {t(`work.kind_${e.kind}`)}</span>}
          {e.source === "transfer" && e.stage && e.status === "running" && <span>· {t(`work.stage_${e.stage}`, { defaultValue: e.stage })}</span>}
          <span>·</span><When e={e} />
          {waiting && <span className="text-warning">· {t("work.waiting_for", { who: waiting })}</span>}
          {e.next_step && <span>· {t("work.next_step_short", { step: e.next_step })}</span>}
          {e.detail && e.source !== "task" && <span className="max-w-[40ch] truncate" title={e.detail}>· {e.detail}</span>}
          {e.source === "task" && e.detail && <span className="mono">· {e.detail}</span>}
        </div>
      </div>
      {e.progress != null && <div className="hidden sm:block"><Progress value={e.progress} /></div>}
      <StatusBadge status={e.status} />
      {(e.link || e.source === "work_item") && <ChevronRight className="size-4 shrink-0 text-muted" />}
    </div>
  );
  if (e.source === "work_item") {
    return <button type="button" onClick={() => onOpenItem(e.id)} className="block w-full cursor-pointer text-left transition-colors hover:bg-sunken/60">{body}</button>;
  }
  if (e.link) return <Link to={e.link} className="block transition-colors hover:bg-sunken/60">{body}</Link>;
  return body;
}

interface Draft {
  id?: string;
  customer_id: string;
  title: string;
  kind: WorkItem["kind"];
  status: WorkItem["status"];
  progress: string;
  description: string;
  next_step: string;
  waiting_on: string;
  steps: WorkStep[];
  due_at: string;
  note: string;
}

const emptyDraft = (customerId: string): Draft => ({
  customer_id: customerId, title: "", kind: "project", status: "in_progress", progress: "", description: "",
  next_step: "", waiting_on: "", steps: [], due_at: "", note: "",
});

const toDraft = (w: WorkItem): Draft => ({
  id: w.id, customer_id: w.customer_id ?? "", title: w.title, kind: w.kind, status: w.status,
  progress: w.progress == null ? "" : String(w.progress), description: w.description ?? "", next_step: w.next_step ?? "",
  waiting_on: w.waiting_on ?? "", steps: w.steps, due_at: w.due_at ? w.due_at.slice(0, 10) : "", note: "",
});

function WorkItemDialog({ itemId, initialCustomer, onClose }: { itemId: string | null; initialCustomer: string; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const envs = useEnvironments();
  const existing = useQuery({ queryKey: ["work", "item", itemId], queryFn: () => get<WorkItem>(`api/work/items/${itemId}`), enabled: !!itemId });
  const [d, setD] = useState<Draft | null>(itemId ? null : emptyDraft(initialCustomer));
  const [newStep, setNewStep] = useState("");
  if (itemId && existing.data && d === null) setD(toDraft(existing.data));
  const set = (p: Partial<Draft>) => setD((o) => (o ? { ...o, ...p } : o));
  const done = () => { qc.invalidateQueries({ queryKey: ["work"] }); onClose(); };
  const save = useMutation({
    mutationFn: () => {
      if (!d) throw new Error("no draft");
      const body = {
        customer_id: d.customer_id || null, title: d.title.trim(), kind: d.kind, status: d.status,
        progress: d.progress === "" ? null : Math.max(0, Math.min(100, Number(d.progress))), description: d.description || null,
        next_step: d.next_step || null, waiting_on: d.waiting_on || null, steps: d.steps,
        links: existing.data?.links ?? [], due_at: d.due_at || null, note: d.note || null,
      };
      return d.id ? put<WorkItem>(`api/work/items/${d.id}`, body) : post<WorkItem>("api/work/items", body);
    },
    onSuccess: () => { toast.success(t("common.saved")); done(); },
    onError: (e) => toast.error(errorMessage(e, t)),
  });
  const remove = useMutation({
    mutationFn: () => del(`api/work/items/${d?.id}`),
    onSuccess: () => { toast.success(t("work.deleted")); done(); },
    onError: (e) => toast.error(errorMessage(e, t)),
  });
  const ro = !isAdmin;
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()} wide title={d?.id ? t("work.edit_item") : t("work.new_item")}
      description={t("work.item_hint")}
      footer={d && <>
        {d.id && isAdmin && <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}><Trash2 /> {t("common.delete")}</Button>}
        <div className="flex-1" />
        <Button onClick={onClose}>{ro ? t("common.close") : t("common.cancel")}</Button>
        {!ro && <Button variant="primary" loading={save.isPending} disabled={!d.title.trim()} onClick={() => save.mutate()}>{t("common.save")}</Button>}
      </>}>
      {!d ? <div className="grid place-items-center py-10"><Spinner /></div> : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
            <Field label={t("work.customer")}>
              <Select value={d.customer_id} disabled={ro} onChange={(e) => set({ customer_id: e.target.value })}>
                <option value="">{t("work.no_customer")}</option>
                {envs.data?.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </Select>
            </Field>
            <Field label={t("work.item_title")} hint={t("work.title_preview", { title: `[${envs.data?.find((e) => e.id === d.customer_id)?.name ?? "Stackpilot"}] - ${d.title || "…"}` })}>
              <Input value={d.title} disabled={ro} autoFocus onChange={(e) => set({ title: e.target.value })} placeholder={t("work.title_placeholder")} />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label={t("work.kind")}>
              <Select value={d.kind} disabled={ro} onChange={(e) => set({ kind: e.target.value as Draft["kind"] })}>
                {(["migration", "project", "maintenance", "incident", "other"] as const).map((k) => <option key={k} value={k}>{t(`work.kind_${k}`)}</option>)}
              </Select>
            </Field>
            <Field label={t("work.state")}>
              <Select value={d.status} disabled={ro} onChange={(e) => set({ status: e.target.value as Draft["status"] })}>
                {(["planned", "in_progress", "waiting", "blocked", "done", "cancelled"] as const).map((s) => <option key={s} value={s}>{t(`work.item_status_${s}`)}</option>)}
              </Select>
            </Field>
            <Field label={t("work.progress")} hint={t("work.progress_hint")}>
              <Input type="number" min={0} max={100} value={d.progress} disabled={ro} onChange={(e) => set({ progress: e.target.value })} />
            </Field>
            <Field label={t("work.due")}>
              <Input type="date" value={d.due_at} disabled={ro} onChange={(e) => set({ due_at: e.target.value })} />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("work.next_step")}><Input value={d.next_step} disabled={ro} onChange={(e) => set({ next_step: e.target.value })} /></Field>
            <Field label={t("work.waiting_on")}><Input value={d.waiting_on} disabled={ro} onChange={(e) => set({ waiting_on: e.target.value })} placeholder={t("work.waiting_on_placeholder")} /></Field>
          </div>
          <div className="rounded-md border border-line p-4">
            <div className="mb-2 text-sm font-bold">{t("work.steps")}</div>
            {d.steps.length === 0 && <p className="text-xs text-muted">{t("work.no_steps")}</p>}
            <ul className="space-y-1.5">
              {d.steps.map((s, i) => (
                <li key={i} className="flex items-center gap-2">
                  <Switch checked={s.done} disabled={ro} onCheckedChange={(v) => set({ steps: d.steps.map((x, j) => (j === i ? { ...x, done: v } : x)) })} label={<span className={cn(s.done && "text-muted line-through")}>{s.title}</span>} />
                  <div className="flex-1" />
                  {!ro && <button type="button" className="cursor-pointer text-muted hover:text-offline" onClick={() => set({ steps: d.steps.filter((_, j) => j !== i) })} aria-label={t("common.delete")}><X className="size-4" /></button>}
                </li>
              ))}
            </ul>
            {!ro && (
              <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newStep.trim()) { set({ steps: [...d.steps, { title: newStep.trim(), done: false }] }); setNewStep(""); } }}>
                <Input value={newStep} onChange={(e) => setNewStep(e.target.value)} placeholder={t("work.add_step")} />
                <Button type="submit" disabled={!newStep.trim()}><Plus /> {t("work.add")}</Button>
              </form>
            )}
          </div>
          <Field label={t("work.description")}><Textarea rows={4} value={d.description} disabled={ro} onChange={(e) => set({ description: e.target.value })} /></Field>
          {!ro && <Field label={t("work.note")} hint={t("work.note_hint")}><Input value={d.note} onChange={(e) => set({ note: e.target.value })} /></Field>}
          {existing.data && existing.data.log.length > 0 && (
            <div>
              <div className="mb-1.5 text-sm font-bold">{t("work.log")}</div>
              <ul className="max-h-48 space-y-1 overflow-auto rounded-md bg-sunken p-3 text-xs">
                {[...existing.data.log].reverse().map((l, i) => (
                  <li key={i} className="flex gap-2"><span className="mono shrink-0 text-muted">{formatDate(l.at, i18n.language)}</span><span className="shrink-0 font-semibold">{l.by}</span><span className="break-words">{l.text}</span></li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Dialog>
  );
}

export function WorkPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState<View>("active");
  const [source, setSource] = useState<"" | WorkSource>("");
  const [grouped, setGrouped] = useState(true);
  const [creating, setCreating] = useState(false);
  const openItem = params.get("item");
  const entryTitle = useEntryTitle();

  const q = useQuery({
    queryKey: ["work", "overview"],
    queryFn: () => get<ActiveWork>("api/work?recent_hours=24&horizon_days=7"),
    refetchInterval: 15_000,
  });

  const items = useMemo(() => {
    const want = VIEW_STATUSES[view];
    return (q.data?.items ?? []).filter((i) => want.includes(i.status) && (!source || i.source === source));
  }, [q.data, view, source]);

  const groups = useMemo(() => {
    const map = new Map<string, ActiveWorkEntry[]>();
    for (const i of items) {
      const name = i.all_customers ? t("work.all_customers") : i.customer_name;
      map.set(name, [...(map.get(name) ?? []), i]);
    }
    return [...map.entries()].sort(([a, ai], [b, bi]) => {
      const busy = (l: ActiveWorkEntry[]) => l.filter((x) => x.status !== "planned" && x.status !== "done").length;
      return busy(bi) - busy(ai) || a.localeCompare(b);
    });
  }, [items, t]);

  const c = q.data?.counts;
  const setItem = (id: string | null) => {
    const next = new URLSearchParams(params);
    if (id) next.set("item", id); else next.delete("item");
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader title={t("work.title")} description={t("work.description_page")}
        actions={<>
          <Button onClick={() => q.refetch()} loading={q.isFetching}><RefreshCw /> {t("common.refresh")}</Button>
          {isAdmin && <Button variant="primary" onClick={() => setCreating(true)}><Plus /> {t("work.new_item")}</Button>}
        </>} />

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={t("work.stat_running")} value={c?.running ?? "–"} tone="accent" icon={<Loader2 />} />
        <Stat label={t("work.stat_waiting")} value={c ? c.waiting + c.blocked : "–"} tone="warning" icon={<Hand />} hint={t("work.stat_waiting_hint")} />
        <Stat label={t("work.stat_planned")} value={c?.planned ?? "–"} icon={<Clock />} hint={t("work.stat_planned_hint", { days: q.data?.horizon_days ?? 7 })} />
        <Stat label={t("work.stat_failed")} value={c?.failed ?? "–"} tone={c?.failed ? "offline" : "online"} icon={<TriangleAlert />} hint={t("work.stat_failed_hint", { hours: q.data?.recent_hours ?? 24 })} />
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Segmented value={view} onChange={setView} options={VIEWS.map((v) => ({ value: v, label: t(`work.view_${v}`) }))} />
        <Select className="w-auto" value={source} onChange={(e) => setSource(e.target.value as "" | WorkSource)} aria-label={t("work.source")}>
          <option value="">{t("work.all_sources")}</option>
          {SOURCES.map((s) => <option key={s} value={s}>{t(`work.source_${s}`)}</option>)}
        </Select>
        <div className="flex-1" />
        <Switch checked={grouped} onCheckedChange={setGrouped} label={t("work.group_by_customer")} />
      </div>

      {q.isLoading ? <div className="grid place-items-center py-16"><Spinner /></div> : items.length === 0 ? (
        <Card><EmptyState icon={<CheckCircle2 />} title={t("work.empty_title")}
          action={isAdmin ? <Button onClick={() => setCreating(true)}><Plus /> {t("work.new_item")}</Button> : undefined}>{t("work.empty")}</EmptyState></Card>
      ) : grouped ? (
        <div className="space-y-5">
          {groups.map(([name, list]) => {
            const busy = list.filter((x) => x.status === "running").length;
            const waiting = list.filter((x) => x.status === "waiting" || x.status === "blocked").length;
            return (
              <Card key={name} className="overflow-hidden">
                <CardHeader icon={<Building2 />} title={name}
                  description={t("work.group_summary", { count: list.length })}
                  action={<>
                    {busy > 0 && <Badge tone="accent">{t("work.n_running", { count: busy })}</Badge>}
                    {waiting > 0 && <Badge tone="warning">{t("work.n_waiting", { count: waiting })}</Badge>}
                  </>} />
                <div className="divide-y divide-line">
                  {list.map((e) => <EntryRow key={e.key} e={e} onOpenItem={setItem} showCustomer />)}
                </div>
              </Card>
            );
          })}
        </div>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y divide-line">
            {[...items].sort((a, b) => entryTitle(a).full.localeCompare(entryTitle(b).full)).map((e) => <EntryRow key={e.key} e={e} onOpenItem={setItem} showCustomer />)}
          </div>
        </Card>
      )}

      {(creating || openItem) && (
        <WorkItemDialog key={openItem ?? "new"} itemId={creating ? null : openItem} initialCustomer={""}
          onClose={() => { setCreating(false); setItem(null); }} />
      )}
      {isAdmin && <p className="mt-6 flex items-center gap-1.5 text-xs text-muted"><Pencil className="size-3.5" />{t("work.footer_hint")}</p>}
    </>
  );
}
