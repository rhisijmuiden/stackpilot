/** Settings → Security (v0.34.0): approver keys, MCP networks, AI registration, rate limits and timings. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { BadgeCheck, Clock, DoorOpen, Gauge, Globe, KeyRound, Network, Plus, ShieldCheck, Sparkles, X } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Checkbox, Field, Input, Switch } from "@/components/ui/form";
import { Alert, Badge, PageHeader, Spinner } from "@/components/ui/misc";
import { get, post, put } from "@/lib/api";
import { passkeyError } from "@/lib/passkeys";
import { clockTime, countdown, useNow, useSecurityInvalidate, useSecurityStatus, SESSION_KEEP_KINDS, type SecuritySettings } from "@/lib/security";
import { cn } from "@/lib/utils";

/** Anthropic's outbound ranges (platform.claude.com/docs/en/api/ip-addresses) + private networks + localhost. */
export const MCP_PRESET = ["160.79.104.0/21", "153.61.208.0/20", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "::1/128"];

const CIDR4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(\/(\d|[12]\d|3[0-2]))?$/;
const CIDR6 = /^[0-9a-f:]+(\/(\d|[1-9]\d|1[01]\d|12[0-8]))?$/i;
export function validCidr(v: string): boolean {
  const m = v.match(CIDR4);
  if (m) return m.slice(1, 5).every((x) => Number(x) <= 255);
  return v.includes(":") && CIDR6.test(v);
}
const HOST = /^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i;

/** A small list editor: chips with a remove button, an input that adds on Enter. */
function ListEditor({ label, hint, values, onChange, placeholder, validate, invalidText, mono = true }: {
  label: string; hint?: string; values: string[]; onChange: (v: string[]) => void; placeholder: string;
  validate: (v: string) => boolean; invalidText: string; mono?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  const [draft, setDraft] = useState("");
  const value = draft.trim();
  const bad = !!value && !validate(value);
  const add = () => {
    if (!value || bad) return;
    if (!values.includes(value)) onChange([...values, value]);
    setDraft("");
  };
  return (
    <div className="space-y-2">
      <label htmlFor={id} className="block text-[13px] font-semibold">{label}</label>
      {values.length > 0 ? (
        <ul className="flex flex-wrap gap-1.5" aria-label={label}>
          {values.map((v) => (
            <li key={v} className={cn("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[12.5px]", validate(v) ? "border-line bg-sunken" : "border-offline/50 bg-offline-soft", mono && "mono")}>
              {v}
              <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={t("security.set.remove_item", { item: v })}
                className="grid size-5 cursor-pointer place-items-center rounded text-muted hover:bg-raised hover:text-ink"><X className="size-3.5" /></button>
            </li>
          ))}
        </ul>
      ) : <p className="text-xs text-muted">{t("security.set.list_empty")}</p>}
      <div className="flex gap-2">
        <Input id={id} className={cn(mono && "mono", "max-w-xs")} value={draft} placeholder={placeholder} aria-invalid={bad} aria-describedby={`${id}-hint`}
          onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        <Button type="button" size="md" disabled={!value || bad} onClick={add}><Plus /> {t("common.add")}</Button>
      </div>
      <p id={`${id}-hint`} className={cn("text-xs", bad ? "text-offline" : "text-muted")}>{bad ? invalidText : hint}</p>
    </div>
  );
}

function NumberField({ label, hint, value, onChange, min, max, unit }: { label: string; hint?: string; value: number; onChange: (v: number) => void; min: number; max: number; unit?: string }) {
  const id = useId();
  return (
    <Field label={label} hint={hint} htmlFor={id}>
      <div className="flex items-center gap-2">
        <Input id={id} type="number" inputMode="numeric" min={min} max={max} className="w-28" value={Number.isFinite(value) ? value : ""}
          onChange={(e) => onChange(e.target.value === "" ? NaN : Number(e.target.value))} />
        {unit && <span className="text-sm text-muted">{unit}</span>}
      </div>
    </Field>
  );
}

function RegistrationWindow({ openUntil }: { openUntil: string | null }) {
  const { t, i18n } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const open = !!openUntil && new Date(openUntil).getTime() > Date.now();
  const now = useNow(1000, open);
  const isOpen = !!openUntil && new Date(openUntil).getTime() > now;
  // Step-up "oauth.registration" through lib/api.ts.
  const m = useMutation({
    mutationFn: () => post<{ open_until: string }>("api/security/registration-window", {}),
    onSuccess: () => { invalidate(); toast.success(t("security.set.reg_opened")); },
    onError: (e) => toast.error(passkeyError(e, t)),
  });
  return (
    <Card>
      <CardHeader icon={<DoorOpen />} title={t("security.set.reg_title")} description={t("security.set.reg_desc")} />
      <CardBody className="space-y-3">
        {isOpen ? (
          <div role="timer" className="flex flex-wrap items-center gap-3 rounded-md bg-warning-soft px-4 py-3 text-sm">
            <Clock className="size-4 text-warning" aria-hidden />
            <span className="flex-1"><span className="font-bold">{t("security.set.reg_open", { time: countdown(openUntil!, now) })}</span> <span className="text-muted">{t("security.set.reg_until", { time: clockTime(openUntil!, i18n.language) })}</span></span>
          </div>
        ) : <Badge tone="neutral">{t("security.set.reg_closed")}</Badge>}
        <Button loading={m.isPending} onClick={() => m.mutate()}><DoorOpen /> {t("security.set.reg_button")}</Button>
      </CardBody>
    </Card>
  );
}

export function SecuritySettingsPage() {
  const { t } = useTranslation();
  const status = useSecurityStatus();
  const invalidate = useSecurityInvalidate();
  const q = useQuery({ queryKey: ["security-settings"], queryFn: () => get<SecuritySettings>("api/security/settings"), retry: false });
  const [f, setF] = useState<SecuritySettings | null>(null);
  useEffect(() => { if (q.data) setF(q.data); }, [q.data]);
  // Step-up "security.settings" with this exact body, through lib/api.ts.
  const save = useMutation({
    mutationFn: (body: SecuritySettings) => put<SecuritySettings>("api/security/settings", body),
    onSuccess: (r) => { if (r) setF(r); invalidate(); toast.success(t("common.saved")); },
  });
  const s = status.data;
  if (q.isError) return <><PageHeader title={t("security.set.title")} description={t("security.set.desc")} /><Alert tone="offline">{passkeyError(q.error, t)}</Alert></>;
  if (!f) return <Spinner />;
  const set = (p: Partial<SecuritySettings>) => setF({ ...f, ...p });
  const setLimit = (k: keyof SecuritySettings["limits"], v: number) => setF({ ...f, limits: { ...f.limits, [k]: v } });
  const nums = [f.unlock_default_hours, f.unlock_max_hours, f.resume_delay_minutes, ...Object.values(f.limits)];
  const invalid = nums.some((n) => !Number.isFinite(n) || n < 0) || f.unlock_max_hours > 24 || (f.commands_max_minutes ?? 1440) < 5 || (f.commands_max_minutes ?? 1440) > 1440 || (f.stepup_grace_minutes ?? 1440) > 1440 || f.unlock_default_hours > f.unlock_max_hours
    || f.mcp_allowed_networks.some((c) => !validCidr(c)) || f.cimd_allowed_hosts.some((h) => !HOST.test(h));
  const presetActive = MCP_PRESET.every((c) => f.mcp_allowed_networks.includes(c));

  return (
    <>
      <PageHeader title={t("security.set.title")} description={t("security.set.desc")}
        actions={<Button variant="primary" loading={save.isPending} disabled={invalid} onClick={() => save.mutate(f)}><ShieldCheck /> {t("security.set.save")}</Button>} />
      {save.isError && <Alert tone="offline" className="mb-4">{passkeyError(save.error, t)}</Alert>}
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="min-w-0 space-y-6 xl:col-span-2">
          <Card>
            <CardHeader icon={<BadgeCheck />} title={t("security.set.approvers_title")} description={t("security.set.approvers_desc")} />
            <CardBody className="space-y-4">
              {s && (
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {s.strict ? <Badge tone="online" dot>{t("security.set.strict_on")}</Badge> : <Badge tone="offline" dot>{t("security.set.strict_off")}</Badge>}
                  <span className="text-muted">{t("security.set.approver_count", { count: s.approver_count })}</span>
                  <Link to="/account#security" className="ml-auto text-sm font-semibold text-accent-text hover:underline">{t("security.set.manage_keys")}</Link>
                </div>
              )}
              <Switch checked={f.hardware_approvers_only} onCheckedChange={(v) => set({ hardware_approvers_only: v })}
                label={t("security.set.hardware_only")} description={t("security.set.hardware_only_hint")} />
            </CardBody>
          </Card>

          <Card>
            <CardHeader icon={<Network />} title={t("security.set.mcp_title")} description={t("security.set.mcp_desc")}
              action={<Button size="sm" disabled={presetActive} onClick={() => set({ mcp_allowed_networks: Array.from(new Set([...f.mcp_allowed_networks, ...MCP_PRESET])) })}><Sparkles /> {t("security.set.mcp_preset")}</Button>} />
            <CardBody className="space-y-3">
              {!f.mcp_allowed_networks.length && <Alert tone="warning">{t("security.set.mcp_off")}</Alert>}
              <ListEditor label={t("security.set.mcp_list")} hint={t("security.set.mcp_hint")} values={f.mcp_allowed_networks}
                onChange={(v) => set({ mcp_allowed_networks: v })} placeholder="203.0.113.0/24" validate={validCidr} invalidText={t("security.set.cidr_bad")} />
            </CardBody>
          </Card>

          <Card>
            <CardHeader icon={<Globe />} title={t("security.set.cimd_title")} description={t("security.set.cimd_desc")} />
            <CardBody>
              <ListEditor label={t("security.set.cimd_list")} hint={t("security.set.cimd_hint")} values={f.cimd_allowed_hosts}
                onChange={(v) => set({ cimd_allowed_hosts: v })} placeholder="claude.ai" validate={(h) => HOST.test(h)} invalidText={t("security.set.host_bad")} />
            </CardBody>
          </Card>

          <Card>
            <CardHeader icon={<Gauge />} title={t("security.set.limits_title")} description={t("security.set.limits_desc")} />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <NumberField label={t("security.set.read_per_min")} hint={t("security.set.read_per_min_hint")} value={f.limits.read_per_min} onChange={(v) => setLimit("read_per_min", v)} min={1} max={10000} unit={t("security.set.per_min")} />
              <NumberField label={t("security.set.write_per_hour")} hint={t("security.set.write_per_hour_hint")} value={f.limits.write_per_hour} onChange={(v) => setLimit("write_per_hour", v)} min={1} max={10000} unit={t("security.set.per_hour")} />
              <NumberField label={t("security.set.vault_per_hour")} hint={t("security.set.vault_per_hour_hint")} value={f.limits.vault_per_hour} onChange={(v) => setLimit("vault_per_hour", v)} min={0} max={1000} unit={t("security.set.per_hour")} />
              <NumberField label={t("security.set.rejects_per_hour")} hint={t("security.set.rejects_per_hour_hint")} value={f.limits.rejects_per_hour} onChange={(v) => setLimit("rejects_per_hour", v)} min={1} max={100} unit={t("security.set.per_hour")} />
            </CardBody>
          </Card>
        </div>

        <div className="min-w-0 space-y-6">
          <RegistrationWindow openUntil={s?.registration_open_until ?? null} />
          <Card>
            <CardHeader icon={<Clock />} title={t("security.set.timing_title")} description={t("security.set.timing_desc")} />
            <CardBody className="space-y-4">
              <NumberField label={t("security.set.resume_delay")} hint={t("security.set.resume_delay_hint")} value={f.resume_delay_minutes} onChange={(v) => set({ resume_delay_minutes: v })} min={0} max={1440} unit={t("security.set.minutes")} />
              <NumberField label={t("security.set.unlock_default")} hint={t("security.set.unlock_default_hint")} value={f.unlock_default_hours} onChange={(v) => set({ unlock_default_hours: v })} min={1} max={Math.min(f.unlock_max_hours || 24, 24)} unit={t("security.set.hours")} />
              <NumberField label={t("security.set.unlock_max")} hint={t("security.set.unlock_max_hint")} value={f.unlock_max_hours} onChange={(v) => set({ unlock_max_hours: v })} min={1} max={24} unit={t("security.set.hours")} />
              {f.unlock_default_hours > f.unlock_max_hours && <Alert tone="warning">{t("security.set.unlock_order")}</Alert>}
              <NumberField label={t("security.set.commands_max")} hint={t("security.set.commands_max_hint")} value={f.commands_max_minutes ?? 1440} onChange={(v) => set({ commands_max_minutes: v })} min={5} max={1440} unit={t("security.set.minutes")} />
              <NumberField label={t("security.set.grace")} hint={t("security.set.grace_hint")} value={f.stepup_grace_minutes ?? 1440} onChange={(v) => set({ stepup_grace_minutes: v })} min={0} max={1440} unit={t("security.set.minutes")} />
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<KeyRound />} title={t("security.set.keep_title")} description={t("security.set.keep_desc")} />
            <CardBody className="space-y-3">
              {SESSION_KEEP_KINDS.map((k) => (
                <Checkbox key={k} checked={(f.session_keep ?? []).includes(k)} label={t(`security.set.keep.${k}`)} description={t(`security.set.keep.${k}_hint`)}
                  onCheckedChange={(v) => set({ session_keep: v ? [...(f.session_keep ?? []), k] : (f.session_keep ?? []).filter((x) => x !== k) })} />
              ))}
            </CardBody>
          </Card>
          <Alert tone="info" title={t("security.set.stepup_title")}>{t("security.set.stepup_text")}</Alert>
        </div>
      </div>
    </>
  );
}
