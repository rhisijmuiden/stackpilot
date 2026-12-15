/**
 * The global "Confirm with your passkey" dialog. lib/api.ts calls it when a request answers 403 stepup_required;
 * withStepUp() (lib/passkeys.ts) calls it directly. One request at a time; others wait in line.
 */
import { Fingerprint, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/misc";
import { setStepUpHandler, type StepUpTarget } from "@/lib/api";
import { passkeyError, stepUpCeremony, StepUpCancelled } from "@/lib/passkeys";

interface Pending {
  action: string;
  target: StepUpTarget;
  resolve: (token: string) => void;
  reject: (e: unknown) => void;
}

/** Readable name of a step-up action, e.g. "killswitch.off" → "Resume AI". */
export function useActionLabel() {
  const { t } = useTranslation();
  return (action: string) => t(`security.action.${action.replace(/\./g, "_")}`, { defaultValue: t("security.action.other", { action }) });
}

export function StepUpProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const label = useActionLabel();
  const [queue, setQueue] = useState<Pending[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const current = queue[0];
  const queueRef = useRef(queue);
  queueRef.current = queue;

  useEffect(() => {
    setStepUpHandler((action, target) => new Promise<string>((resolve, reject) => setQueue((q) => [...q, { action, target, resolve, reject }])));
    return () => setStepUpHandler(null);
  }, []);

  const finish = useCallback((fn: (p: Pending) => void) => {
    const head = queueRef.current[0];
    if (!head) return;
    fn(head);
    setError(null);
    setQueue((q) => q.slice(1));
  }, []);

  const confirm = async () => {
    if (!current) return;
    setBusy(true);
    setError(null);
    try {
      const token = await stepUpCeremony(current.action, current.target);
      finish((p) => p.resolve(token));
    } catch (e) {
      setError(passkeyError(e, t));
    } finally {
      setBusy(false);
    }
  };
  const cancel = () => finish((p) => p.reject(new StepUpCancelled()));

  return (
    <>
      {children}
      <Dialog
        open={!!current}
        onOpenChange={(v) => !v && !busy && cancel()}
        title={t("security.stepup.title")}
        description={t("security.stepup.desc")}
        footer={
          <>
            <Button onClick={cancel} disabled={busy}>{t("common.cancel")}</Button>
            <Button variant="primary" loading={busy} onClick={confirm} autoFocus>
              {!busy && <Fingerprint />} {error ? t("security.stepup.retry") : t("security.stepup.confirm")}
            </Button>
          </>
        }
      >
        {current && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center gap-4 rounded-lg border border-line bg-sunken/60 p-4">
              <span className="grid size-12 shrink-0 place-items-center rounded-lg bg-nacht text-koraal dark:bg-lucht/15 dark:text-lucht" aria-hidden>
                <Fingerprint className="size-6" />
              </span>
              <div className="min-w-0">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-muted">{t("security.stepup.action")}</div>
                <div className="text-base font-bold">{label(current.action)}</div>
                <div className="mono truncate text-xs text-muted" title={`${current.target.method} ${current.target.path}`}>{current.action} · {current.target.method} {current.target.path}</div>
              </div>
            </div>
            <p className="flex gap-2 text-muted"><ShieldCheck className="mt-0.5 size-4 shrink-0 text-online" />{t("security.stepup.bound")}</p>
            {current.target.body !== null && typeof current.target.body === "object" && Object.keys(current.target.body as object).length > 0 && (
              <details className="rounded-md border border-line">
                <summary className="cursor-pointer px-3 py-2 text-[13px] font-semibold focus-visible:outline-2">{t("security.stepup.details")}</summary>
                <pre className="mono max-h-60 overflow-auto border-t border-line bg-sunken p-3 text-[12px] leading-5 whitespace-pre-wrap break-all">{JSON.stringify(current.target.body, null, 2)}</pre>
              </details>
            )}
            {error && <Alert tone="offline" title={t("security.stepup.failed")}>{error}</Alert>}
            {queue.length > 1 && <p className="text-xs text-muted">{t("security.stepup.queued", { count: queue.length - 1 })}</p>}
          </div>
        )}
      </Dialog>
    </>
  );
}
