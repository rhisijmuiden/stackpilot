/**
 * Pieces of the approval dialog for signed approvals: what the server says you sign, the full arguments, and the
 * AI's own explanation kept apart (it is not verified: a malicious agent can write anything there).
 */
import { useQuery } from "@tanstack/react-query";
import { Eye, EyeOff, FileCode2, KeyRound, MessageSquareWarning, ShieldCheck } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { CopyButton } from "@/components/CopyButton";
import { Button } from "@/components/ui/button";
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

/** A secret-like argument as the server sends it: length and sha256 prefix, and the value unless it is a vault
 * secret (security review: a command passed as "token" must still be readable before you sign). */
interface SecretView {
  length: number;
  sha256: string;
  value?: unknown;
}
const isSecret = (v: unknown): v is { $secret: SecretView } =>
  !!v && typeof v === "object" && !Array.isArray(v) && "$secret" in (v as object) && Object.keys(v as object).length === 1;

/** Replace secrets by a short marker in the JSON view, and collect them (with their path) for the list below it. */
function splitSecrets(v: unknown, path: string, out: [string, SecretView][]): unknown {
  if (isSecret(v)) {
    out.push([path, v.$secret]);
    return `<secret ${v.$secret.length} chars, sha256 ${v.$secret.sha256}…>`;
  }
  if (Array.isArray(v)) return v.map((x, i) => splitSecrets(x, `${path}[${i}]`, out));
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, splitSecrets(x, path ? `${path}.${k}` : k, out)]));
  return v;
}

function SecretRow({ path, s }: { path: string; s: SecretView }) {
  const { t } = useTranslation();
  const [shown, setShown] = useState(false);
  const canShow = "value" in s;
  const value = typeof s.value === "string" ? s.value : JSON.stringify(s.value, null, 2);
  return (
    <li className="rounded-md border border-line bg-raised p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <KeyRound className="size-4 shrink-0 text-muted" aria-hidden />
        <span className="mono text-[13px] font-semibold">{path}</span>
        <span className="text-xs text-muted">{t("security.appr.secret_meta", { length: s.length, hash: s.sha256 })}</span>
        {canShow ? (
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setShown((v) => !v)} aria-expanded={shown}>
            {shown ? <EyeOff /> : <Eye />} {shown ? t("security.appr.secret_hide") : t("security.appr.secret_show")}
          </Button>
        ) : (
          <span className="ml-auto text-xs text-muted">{t("security.appr.secret_vault")}</span>
        )}
      </div>
      {canShow && shown && <pre className="mono mt-2 max-h-60 overflow-auto rounded bg-sunken p-2 text-[12.5px] leading-5 whitespace-pre-wrap break-all">{value}</pre>}
    </li>
  );
}

/** Full arguments: scripts and commands raw on their own, then everything as JSON, then secret-like arguments. */
export function ArgsView({ args }: { args: Record<string, unknown> }) {
  const { t } = useTranslation();
  const secrets: [string, SecretView][] = [];
  const plain = splitSecrets(args, "", secrets) as Record<string, unknown>;
  const scripts = Object.entries(plain).filter(([k, v]) => typeof v === "string" && (SCRIPT_KEYS.includes(k) || (v as string).includes("\n")));
  return (
    <div className="space-y-3">
      {scripts.map(([k, v]) => <CodePanel key={k} label={t("security.appr.script", { name: k })} value={v as string} />)}
      <CodePanel label={t("security.appr.all_args")} value={JSON.stringify(plain, null, 2)} maxH="max-h-72" />
      {secrets.length > 0 && (
        <section aria-label={t("security.appr.secrets")}>
          <div className="mb-1.5 text-[13px] font-semibold">{t("security.appr.secrets")}</div>
          <ul className="space-y-2">{secrets.map(([p, s]) => <SecretRow key={p} path={p} s={s} />)}</ul>
        </section>
      )}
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
