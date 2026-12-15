/**
 * The kill switch: one click stops all AI ("Stop all AI", no passkey). Resuming needs a passkey and then waits
 * `resume_delay_minutes` (countdown) so a stolen session cannot quietly switch the AI back on; "Cancel" turns the
 * kill switch on again.
 */
import { useMutation } from "@tanstack/react-query";
import { OctagonX, Play, TimerReset, Undo2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { passkeyError } from "@/lib/passkeys";
import { clockTime, countdown, useNow, useSecurityInvalidate, useSecurityStatus, type KillSwitchState } from "@/lib/security";
import { cn, formatDate } from "@/lib/utils";

export function useKillSwitch() {
  const { t } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const on = useMutation({
    mutationFn: (note?: string) => post<unknown>("api/security/kill-switch/on", { note: note ?? "" }),
    onSuccess: () => { invalidate(); toast.success(t("security.ks.on_toast")); },
    onError: (e) => toast.error(passkeyError(e, t)),
  });
  // Step-up "killswitch.off" runs through lib/api.ts (403 stepup_required → passkey dialog → retry).
  const off = useMutation({
    mutationFn: () => post<{ resume_at: string }>("api/security/kill-switch/off", {}),
    onSuccess: () => { invalidate(); toast.success(t("security.ks.off_toast")); },
    onError: (e) => toast.error(passkeyError(e, t)),
  });
  return { on, off };
}

/** Pending resume: an approver signed "Resume"; the kill switch stays on (AI stopped) until resume_at, when the
 * server's scheduler switches it off (the countdown stays at 0:00 until the status says so). */
export const isResuming = (k: KillSwitchState | undefined) => !!k && k.on && !!k.resume_at;

/** The big red button for the command center. Shows "Resume" or the countdown when the kill switch is on. */
export function StopAllAiButton({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  const status = useSecurityStatus();
  const { on, off } = useKillSwitch();
  const k = status.data?.kill_switch;
  const now = useNow(1000, isResuming(k));
  if (k?.on && !isResuming(k)) {
    return (
      <Button size="lg" variant="dark" className={className} loading={off.isPending} onClick={() => off.mutate()}>
        {!off.isPending && <Play />} {t("security.ks.resume")}
      </Button>
    );
  }
  if (isResuming(k)) {
    return (
      <div className={cn("flex flex-wrap items-center gap-2", className)}>
        <span className="inline-flex h-11 items-center gap-2 rounded-md bg-warning-soft px-4 text-sm font-semibold" role="timer" aria-live="off">
          <TimerReset className="size-4 text-warning" aria-hidden /> {t("security.ks.resumes_in", { time: countdown(k!.resume_at!, now) })}
          <span className="sr-only">{t("security.ks.resumes_at", { time: clockTime(k!.resume_at!, i18n.language) })}</span>
        </span>
        <Button size="lg" variant="danger" loading={on.isPending} onClick={() => on.mutate(undefined)}><Undo2 /> {t("security.ks.cancel_resume")}</Button>
      </div>
    );
  }
  return (
    <Button size="lg" variant="danger" className={cn("font-bold shadow-sm ring-offset-2 focus-visible:ring-2 focus-visible:ring-offline", className)}
      loading={on.isPending} onClick={() => on.mutate(undefined)} aria-describedby="ks-hint">
      {!on.isPending && <OctagonX className="!size-5" />} {t("security.ks.stop_all")}
      <span id="ks-hint" className="sr-only">{t("security.ks.stop_hint")}</span>
    </Button>
  );
}

/** App-wide banner while the kill switch is on, or while the resume countdown runs. */
export function KillSwitchBanner() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const admin = user?.role === "admin";
  const status = useSecurityStatus();
  const { on, off } = useKillSwitch();
  const k = status.data?.kill_switch;
  const now = useNow(1000, isResuming(k));
  if (k?.on && !isResuming(k)) {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-black/20 bg-[#c23434] px-4 py-2.5 text-sm text-white lg:px-8">
        <OctagonX className="size-5 shrink-0" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="font-bold">{t("security.ks.banner")}</span>{" "}
          <span className="text-white/85">
            {[k.by && t("security.ks.banner_by", { name: k.by }), k.at && formatDate(k.at, i18n.language), k.note].filter(Boolean).join(" · ")}
          </span>
        </span>
        {admin && (
          <Button size="sm" className="border-white/40 bg-white text-nacht hover:bg-white/90" loading={off.isPending} onClick={() => off.mutate()}>
            {!off.isPending && <Play />} {t("security.ks.resume")}
          </Button>
        )}
      </div>
    );
  }
  if (isResuming(k)) {
    return (
      <div role="status" className="flex flex-wrap items-center gap-3 border-b border-warning/40 bg-warning-soft px-4 py-2.5 text-sm lg:px-8">
        <TimerReset className="size-5 shrink-0 text-warning" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="font-bold">{t("security.ks.resuming_banner", { time: countdown(k!.resume_at!, now) })}</span>{" "}
          <span className="text-muted">{t("security.ks.resumes_at", { time: clockTime(k!.resume_at!, i18n.language) })}</span>
        </span>
        {admin && <Button size="sm" variant="danger" loading={on.isPending} onClick={() => on.mutate(undefined)}><Undo2 /> {t("security.ks.cancel_resume")}</Button>}
      </div>
    );
  }
  return null;
}
