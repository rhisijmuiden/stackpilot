/**
 * Pieces of the approval dialog for signed approvals: what the server says you sign, the full arguments, and the
 * AI's own explanation kept apart (it is not verified: a malicious agent can write anything there).
 */
import { useQuery } from "@tanstack/react-query";
import { FileCode2, MessageSquareWarning, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { CopyButton } from "@/components/CopyButton";
import { post } from "@/lib/api";
import type { PublicKeyCredentialRequestOptionsJSON } from "@/lib/passkeys";

export type ApprovalSummary = string | { text?: string; title?: string; lines?: string[]; args?: Record<string, unknown> } | null | undefined;

export interface ApprovalOptions {
  challenge_id: string;
  options: PublicKeyCredentialRequestOptionsJSON;
  summary: ApprovalSummary;
}

/** Arguments that hold a script or command: shown raw, as the machine will run them. */
const SCRIPT_KEYS = ["command", "script", "cmd", "deploy_cmd", "custom_command", "content", "body", "code"];

export function summaryText(s: ApprovalSummary): string | null {
  if (!s) return null;
  if (typeof s === "string") return s;
  return [s.title, s.text, ...(s.lines ?? [])].filter(Boolean).join("\n") || null;
}

/** Fetch the signing challenge for one pending approval (challenge = hash of the approval). Single use, 5 min. */
export function useApprovalOptions(id: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["approval-options", id],
    queryFn: () => post<ApprovalOptions>(`api/security/approvals/${id}/options`, {}),
    enabled: !!id && enabled,
    staleTime: 4 * 60_000,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchInterval: 4 * 60_000,
  });
}

export function CodePanel({ label, value, maxH = "max-h-80" }: { label: ReactNode; value: string; maxH?: string }) {
  return (
    <figure className="overflow-hidden rounded-md border border-line">
      <figcaption className="flex items-center justify-between gap-2 border-b border-line bg-sunken px-3 py-1.5">
        <span className="flex min-w-0 items-center gap-1.5 truncate text-[12px] font-semibold text-muted"><FileCode2 className="size-3.5 shrink-0" aria-hidden />{label}</span>
        <CopyButton value={value} />
      </figcaption>
      <pre tabIndex={0} className={`mono ${maxH} overflow-auto bg-raised p-3 text-[12.5px] leading-5 whitespace-pre focus-visible:outline-2 focus-visible:-outline-offset-2`}>{value}</pre>
    </figure>
  );
}

/** Full arguments: scripts and commands raw on their own, then everything as JSON. */
export function ArgsView({ args }: { args: Record<string, unknown> }) {
  const { t } = useTranslation();
  const scripts = Object.entries(args).filter(([k, v]) => typeof v === "string" && (SCRIPT_KEYS.includes(k) || (v as string).includes("\n")));
  return (
    <div className="space-y-3">
      {scripts.map(([k, v]) => <CodePanel key={k} label={t("security.appr.script", { name: k })} value={v as string} />)}
      <CodePanel label={t("security.appr.all_args")} value={JSON.stringify(args, null, 2)} maxH="max-h-72" />
    </div>
  );
}

export function ServerSummary({ summary }: { summary: ApprovalSummary }) {
  const { t } = useTranslation();
  const text = summaryText(summary);
  if (!text) return null;
  return (
    <section aria-labelledby="appr-summary" className="rounded-lg border-2 border-nacht/80 bg-raised p-4 dark:border-lucht/60">
      <h3 id="appr-summary" className="flex items-center gap-2 text-[12px] font-bold uppercase tracking-wider text-ink">
        <ShieldCheck className="size-4 text-online" aria-hidden /> {t("security.appr.summary")}
      </h3>
      <p className="mt-2 text-[15px] font-semibold leading-6 whitespace-pre-wrap">{text}</p>
      <p className="mt-1 text-xs text-muted">{t("security.appr.summary_hint")}</p>
    </section>
  );
}

export function AiReasonBox({ reason }: { reason: string }) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="appr-ai-reason" className="rounded-lg border-2 border-dashed border-warning bg-warning-soft p-4">
      <h3 id="appr-ai-reason" className="flex items-center gap-2 text-[12px] font-bold uppercase tracking-wider text-ink">
        <MessageSquareWarning className="size-4 text-warning" aria-hidden /> {t("security.appr.ai_reason")}
      </h3>
      <blockquote className="mt-2 border-l-2 border-warning/50 pl-3 text-ink italic whitespace-pre-wrap break-words">{reason}</blockquote>
      <p className="mt-2 text-xs text-muted">{t("security.appr.ai_reason_hint")}</p>
    </section>
  );
}
