/**
 * Just-in-time access of AI connections: locked by default, unlocked for a few hours with a passkey
 * (step-up "ai.unlock", approver), locked again with one click, optionally allowed to read while locked.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Ban, Bot, Lock, LockOpen, ShieldOff, Terminal, Unlock } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { useCustomers } from "@/components/customers";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Segmented, Switch } from "@/components/ui/form";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/misc";
import { get, patch, post } from "@/lib/api";
import { passkeyError } from "@/lib/passkeys";
import { clockTime, useNow, useSecurityInvalidate, useSecurityStatus, type AiConnectionLock, type SecuritySettings } from "@/lib/security";
import { timeAgo } from "@/lib/utils";

type LockState = "locked" | "unlocked" | "blocked";

/** Locks that a normal unlock never lifts: only "Clear lock" (step-up "ai.clear_lock", approver). Same list as
 * STICKY_LOCKS in backend/mmn/api/security.py. */
export const STICKY_LOCKS = ["honeytoken", "refresh_reuse"];
export const isSticky = (c: Pick<AiConnectionLock, "locked_reason">) => !!c.locked_reason && STICKY_LOCKS.includes(c.locked_reason);

export function lockState(c: Pick<AiConnectionLock, "unlocked_until" | "locked_reason">, now = Date.now()): LockState {
  if (c.locked_reason) return "blocked";
  if (c.unlocked_until && new Date(c.unlocked_until).getTime() > now) return "unlocked";
  return "locked";
}

export function LockBadge({ c }: { c: Pick<AiConnectionLock, "unlocked_until" | "locked_reason"> }) {
  const { t, i18n } = useTranslation();
  const now = useNow(30_000);
  const s = lockState(c, now);
  if (s === "blocked") {
    return <Badge tone="offline"><Ban className="size-3" aria-hidden /> {t("security.ai.blocked", { reason: t(`security.ai.reason.${c.locked_reason}`, { defaultValue: c.locked_reason ?? "" }) })}</Badge>;
  }
  if (s === "unlocked") return <Badge tone="online"><LockOpen className="size-3" aria-hidden /> {t("security.ai.unlocked_until", { time: clockTime(c.unlocked_until!, i18n.language) })}</Badge>;
  return <Badge tone="neutral"><Lock className="size-3" aria-hidden /> {t("security.ai.locked")}</Badge>;
}

export function useAiLocks() {
  return useQuery({ queryKey: ["ai-locks"], queryFn: () => get<AiConnectionLock[]>("api/security/ai-connections"), refetchInterval: 30_000, retry: false });
}

function useUnlockSettings() {
  const q = useQuery({ queryKey: ["security-settings"], queryFn: () => get<SecuritySettings>("api/security/settings"), retry: false, staleTime: 60_000 });
  return {
    defaultHours: q.data?.unlock_default_hours ?? 4,
    maxHours: q.data?.unlock_max_hours ?? 12,
    commandsMax: q.data?.commands_max_minutes ?? 120,
  };
}

export interface UnlockBody {
  token_ids: string[] | "all";
  minutes: number;
  allow_commands?: boolean;
  commands_minutes?: number;
  command_customers?: string[] | null;
}

function fmtMinutes(m: number, t: (k: string, o?: Record<string, unknown>) => string): string {
  return m < 60 ? t("security.unlock.min", { count: m }) : m % 60 === 0 ? t("security.unlock.hours", { count: m / 60 })
    : t("security.unlock.hours_min", { h: Math.floor(m / 60), m: m % 60 });
}

/** Minutes from now until the next HH:MM (tomorrow when that time has passed today). */
function minutesUntil(hhmm: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(hhmm);
  if (!m) return null;
  const now = new Date();
  const end = new Date(now);
  end.setHours(Number(m[1]), Number(m[2]), 0, 0);
  if (end.getTime() <= now.getTime()) end.setDate(end.getDate() + 1);
  return Math.round((end.getTime() - now.getTime()) / 60_000);
}

/**
 * Unlock one or all AI connections for a period of one's own choice, optionally with a short "allow commands"
 * window (run_command / run_in_container follow the policy without a passkey per call), limited to customers.
 * The whole body is signed with the approver's passkey (step-up "ai.unlock").
 */
export function UnlockDialog({ target, name, onClose }: { target: string[] | "all" | null; name?: string; onClose: () => void }) {
  const { t } = useTranslation();
  const { unlock } = useAiLockActions();
  const { defaultHours, maxHours, commandsMax } = useUnlockSettings();
  const customers = useCustomers();
  const maxMin = maxHours * 60;
  const presets = useMemo(() => [30, 60, 120, 240, 480, 720].filter((m) => m <= maxMin), [maxMin]);
  const [mode, setMode] = useState<string>(String(Math.min(defaultHours * 60, maxMin)));
  const [untilTime, setUntilTime] = useState("");
  const [cmd, setCmd] = useState(false);
  const [cmdMin, setCmdMin] = useState<string>(String(Math.min(60, commandsMax)));
  const [scope, setScope] = useState<"all" | "some">("some");
  const [picked, setPicked] = useState<string[]>([]);

  const minutes = mode === "until" ? minutesUntil(untilTime) : Number(mode);
  const tooLong = minutes != null && minutes > maxMin;
  const tooShort = minutes != null && minutes < 5;
  const effective = minutes == null ? null : Math.min(Math.max(minutes, 5), maxMin);
  const cmdPresets = [15, 30, 60, 120, 240].filter((m) => m <= commandsMax && (effective == null || m <= effective));
  const cmdEffective = effective == null ? 0 : Math.min(Number(cmdMin), commandsMax, effective);
  const invalid = minutes == null || tooShort || tooLong || (cmd && scope === "some" && picked.length === 0);

  const submit = () => {
    if (invalid || effective == null || !target) return;
    const body: UnlockBody = { token_ids: target, minutes: effective };
    if (cmd) Object.assign(body, { allow_commands: true, commands_minutes: cmdEffective, command_customers: scope === "all" ? null : picked });
    unlock.mutate(body, { onSuccess: onClose });
  };

  return (
    <Dialog open={target !== null} onOpenChange={(v) => !v && !unlock.isPending && onClose()} wide
      title={target === "all" ? t("security.unlock.title_all") : t("security.unlock.title", { name: name ?? "" })}
      description={t("security.unlock.desc")}
      footer={<><Button onClick={onClose} disabled={unlock.isPending}>{t("common.cancel")}</Button>
        <Button variant="primary" onClick={submit} loading={unlock.isPending} disabled={invalid}>
          {!unlock.isPending && <Unlock />} {effective != null ? t("security.unlock.submit", { duration: fmtMinutes(effective, t) }) : t("security.ai.unlock_all")}
        </Button></>}>
      <div className="space-y-5">
        {unlock.isError && <Alert tone="offline">{passkeyError(unlock.error, t)}</Alert>}
        <Field label={t("security.unlock.how_long")} hint={t("security.unlock.how_long_hint", { max: fmtMinutes(maxMin, t) })} htmlFor="unlock-until">
          <div className="flex flex-wrap items-center gap-2">
            <Segmented value={mode} onChange={setMode}
              options={[...presets.map((m) => ({ value: String(m), label: fmtMinutes(m, t) })), { value: "until", label: t("security.unlock.until") }]} />
            {mode === "until" && (
              <Input id="unlock-until" type="time" className="w-32" value={untilTime} onChange={(e) => setUntilTime(e.target.value)} aria-label={t("security.unlock.until_time")} autoFocus />
            )}
          </div>
        </Field>
        {mode === "until" && untilTime && minutes != null && (
          tooLong ? <Alert tone="warning">{t("security.unlock.too_long", { max: fmtMinutes(maxMin, t) })}</Alert>
            : tooShort ? <Alert tone="warning">{t("security.unlock.too_short")}</Alert>
              : <p className="text-xs text-muted">{t("security.unlock.lasts", { duration: fmtMinutes(minutes, t) })}</p>
        )}

        <div className="rounded-md border border-line p-3">
          <Checkbox checked={cmd} onCheckedChange={setCmd} label={t("security.unlock.allow_commands")} description={t("security.unlock.allow_commands_hint")} />
          {cmd && (
            <div className="mt-4 space-y-4 border-t border-line pt-4">
              <Alert tone="warning">{t("security.unlock.commands_warning")}</Alert>
              <Field label={t("security.unlock.commands_for")} hint={t("security.unlock.commands_for_hint", { max: fmtMinutes(commandsMax, t) })}>
                <Segmented value={String(cmdEffective)} onChange={setCmdMin}
                  options={(cmdPresets.length ? cmdPresets : [cmdEffective]).map((m) => ({ value: String(m), label: fmtMinutes(m, t) }))} />
              </Field>
              <Field label={t("security.unlock.commands_customers")}>
                <div className="space-y-2">
                  <Segmented value={scope} onChange={setScope}
                    options={[{ value: "some", label: t("security.unlock.some_customers") }, { value: "all", label: t("security.unlock.all_customers") }]} />
                  {scope === "some" && (
                    <div className="grid max-h-48 gap-2 overflow-y-auto rounded-md border border-line p-3 sm:grid-cols-2">
                      {(customers.data ?? []).map((c) => (
                        <Checkbox key={c.id} label={c.name} checked={picked.includes(c.id)}
                          onCheckedChange={(v) => setPicked((p) => (v ? [...p, c.id] : p.filter((x) => x !== c.id)))} />
                      ))}
                      {customers.isLoading && <Spinner />}
                    </div>
                  )}
                  {scope === "some" && picked.length === 0 && <p className="text-xs text-muted">{t("security.unlock.pick_customer")}</p>}
                </div>
              </Field>
            </div>
          )}
        </div>
      </div>
    </Dialog>
  );
}

export function useAiLockActions() {
  const { t } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const onError = (e: unknown) => toast.error(passkeyError(e, t));
  // Step-up "ai.unlock" (approver) signs exactly this body, through lib/api.ts.
  const unlock = useMutation({
    mutationFn: (v: UnlockBody) =>
      post<{ unlocked_until: string; commands_until?: string | null; count: number; still_locked?: { token_id: string }[] }>("api/security/ai-connections/unlock", v),
    onSuccess: (r) => {
      invalidate();
      if (r.still_locked?.length) toast.warning(t("security.ai.still_locked", { count: r.still_locked.length }));
      if (r.count) toast.success(t("security.ai.unlocked_toast"));
    },
    onError,
  });
  // Step-up "ai.clear_lock" (approver): the only way to lift a honeytoken or refresh-reuse lock.
  const clearLock = useMutation({
    mutationFn: (id: string) => post(`api/security/ai-connections/${id}/clear-lock`, {}),
    onSuccess: () => { invalidate(); toast.success(t("security.ai.cleared_toast")); },
    onError,
  });
  const lock = useMutation({
    mutationFn: (id: string) => post(`api/security/ai-connections/${id}/lock`, {}),
    onSuccess: () => { invalidate(); toast.success(t("security.ai.locked_toast")); },
    onError,
  });
  const reads = useMutation({
    mutationFn: (v: { id: string; value: boolean }) => patch(`api/tokens/${v.id}`, { read_while_locked: v.value }),
    onSuccess: () => invalidate(),
    onError,
  });
  return { unlock, lock, reads, clearLock };
}

function LockRow({ c, onUnlock }: { c: AiConnectionLock; onUnlock: (c: AiConnectionLock) => void }) {
  const { t, i18n } = useTranslation();
  const { lock, reads, clearLock } = useAiLockActions();
  const s = lockState(c);
  const name = c.client || c.name;
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-[var(--d-card-x)] py-3">
      <span className={`grid size-9 shrink-0 place-items-center rounded-md ${s === "unlocked" ? "bg-online-soft text-online" : s === "blocked" ? "bg-offline-soft text-offline" : "bg-sunken text-muted"}`} aria-hidden>
        {s === "unlocked" ? <LockOpen className="size-4" /> : s === "blocked" ? <Ban className="size-4" /> : <Lock className="size-4" />}
      </span>
      <div className="min-w-0 flex-1 basis-56">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{name}</span>
          <LockBadge c={c} />
          {s === "unlocked" && c.commands_until && new Date(c.commands_until).getTime() > Date.now() && (
            <Badge tone="warning"><Terminal className="size-3" aria-hidden /> {t("security.unlock.commands_badge", { time: clockTime(c.commands_until, i18n.language) })}</Badge>
          )}
        </div>
        <div className="truncate text-xs text-muted">
          {[c.client && c.client !== c.name ? c.name : null, c.username, c.kind === "oauth" ? "OAuth" : t("security.ai.token"),
            c.last_used_at ? t("security.ai.last_used", { when: timeAgo(c.last_used_at, i18n.language) }) : null].filter(Boolean).join(" · ")}
        </div>
      </div>
      <Switch checked={c.read_while_locked} disabled={reads.isPending} onCheckedChange={(v) => reads.mutate({ id: c.token_id, value: v })}
        label={<span className="text-[13px]">{t("security.ai.read_while_locked")}</span>} />
      <div className="flex shrink-0 items-center gap-2">
        {s === "unlocked" ? (
          <Button size="sm" loading={lock.isPending && lock.variables === c.token_id} onClick={() => lock.mutate(c.token_id)} aria-label={t("security.ai.lock_named", { name })}>
            <Lock /> {t("security.ai.lock_now")}
          </Button>
        ) : isSticky(c) ? (
          <Button size="sm" variant="danger" loading={clearLock.isPending && clearLock.variables === c.token_id} onClick={() => clearLock.mutate(c.token_id)}
            aria-label={t("security.ai.clear_lock_named", { name })} title={t("security.ai.clear_lock_hint")}>
            <ShieldOff /> {t("security.ai.clear_lock")}
          </Button>
        ) : (
          <Button size="sm" onClick={() => onUnlock(c)} aria-label={t("security.unlock.named", { name })}>
            <Unlock /> {t("security.unlock.button")}
          </Button>
        )}
      </div>
    </li>
  );
}

/** The list of AI connections with their lock state, for the command center and the AI connections page. */
export function AiAccessCard({ limit }: { limit?: number }) {
  const { t } = useTranslation();
  const q = useAiLocks();
  const status = useSecurityStatus();
  const [target, setTarget] = useState<{ ids: string[] | "all"; name?: string } | null>(null);
  const rows = q.data ?? [];
  const shown = limit ? rows.slice(0, limit) : rows;
  const anyLocked = rows.some((c) => lockState(c) !== "unlocked");
  return (
    <Card>
      <CardHeader icon={<Lock />} title={t("security.ai.title")} description={t("security.ai.desc")}
        action={rows.length > 0 && anyLocked ? (
          <Button size="sm" variant="dark" onClick={() => setTarget({ ids: "all" })}><Unlock /> {t("security.ai.unlock_all")}</Button>
        ) : undefined} />
      {status.data && !status.data.strict && <CardBody className="border-b border-line"><Alert tone="info">{t("security.ai.not_enforced")}</Alert></CardBody>}
      {q.isLoading ? <CardBody><Spinner /></CardBody> : q.isError ? <CardBody><Alert tone="offline">{passkeyError(q.error, t)}</Alert></CardBody> : !rows.length ? (
        <EmptyState icon={<Bot />} title={t("security.ai.none")}>{t("security.ai.none_hint")}</EmptyState>
      ) : (
        <ul className="divide-y divide-line">{shown.map((c) => <LockRow key={c.token_id} c={c} onUnlock={(x) => setTarget({ ids: [x.token_id], name: x.client || x.name })} />)}</ul>
      )}
      {limit && rows.length > limit && (
        <CardBody className="border-t border-line py-2.5 text-sm">
          <Link to="/ai/connections" className="font-semibold text-accent-text hover:underline">{t("security.ai.view_all", { count: rows.length })}</Link>
        </CardBody>
      )}
      <UnlockDialog target={target?.ids ?? null} name={target?.name} onClose={() => setTarget(null)} />
    </Card>
  );
}
