/**
 * Just-in-time access of AI connections: locked by default, unlocked for a few hours with a passkey
 * (step-up "ai.unlock", approver), locked again with one click, optionally allowed to read while locked.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Ban, Bot, Lock, LockOpen, ShieldOff, Unlock } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Switch } from "@/components/ui/form";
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

function useUnlockHours() {
  const q = useQuery({ queryKey: ["security-settings"], queryFn: () => get<SecuritySettings>("api/security/settings"), retry: false, staleTime: 60_000 });
  return q.data?.unlock_default_hours ?? 4;
}

export function useAiLockActions() {
  const { t } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const onError = (e: unknown) => toast.error(passkeyError(e, t));
  // Step-up "ai.unlock" with payload {token_ids, hours} = this body, through lib/api.ts.
  const unlock = useMutation({
    mutationFn: (v: { token_ids: string[] | "all"; hours: number }) =>
      post<{ unlocked_until: string; count: number; still_locked?: { token_id: string }[] }>("api/security/ai-connections/unlock", v),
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

function LockRow({ c, hours }: { c: AiConnectionLock; hours: number }) {
  const { t, i18n } = useTranslation();
  const { unlock, lock, reads, clearLock } = useAiLockActions();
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
          <Button size="sm" loading={unlock.isPending} onClick={() => unlock.mutate({ token_ids: [c.token_id], hours })} aria-label={t("security.ai.unlock_named", { name, hours })}>
            <Unlock /> {t("security.ai.unlock_hours", { hours })}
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
  const hours = useUnlockHours();
  const { unlock } = useAiLockActions();
  const rows = q.data ?? [];
  const shown = limit ? rows.slice(0, limit) : rows;
  const anyLocked = rows.some((c) => lockState(c) !== "unlocked");
  return (
    <Card>
      <CardHeader icon={<Lock />} title={t("security.ai.title")} description={t("security.ai.desc")}
        action={rows.length > 0 && anyLocked ? (
          <Button size="sm" variant="dark" loading={unlock.isPending} onClick={() => unlock.mutate({ token_ids: "all", hours })}><Unlock /> {t("security.ai.unlock_all")}</Button>
        ) : undefined} />
      {status.data && !status.data.strict && <CardBody className="border-b border-line"><Alert tone="info">{t("security.ai.not_enforced")}</Alert></CardBody>}
      {q.isLoading ? <CardBody><Spinner /></CardBody> : q.isError ? <CardBody><Alert tone="offline">{passkeyError(q.error, t)}</Alert></CardBody> : !rows.length ? (
        <EmptyState icon={<Bot />} title={t("security.ai.none")}>{t("security.ai.none_hint")}</EmptyState>
      ) : (
        <ul className="divide-y divide-line">{shown.map((c) => <LockRow key={c.token_id} c={c} hours={hours} />)}</ul>
      )}
      {limit && rows.length > limit && (
        <CardBody className="border-t border-line py-2.5 text-sm">
          <Link to="/ai/connections" className="font-semibold text-accent-text hover:underline">{t("security.ai.view_all", { count: rows.length })}</Link>
        </CardBody>
      )}
    </Card>
  );
}
