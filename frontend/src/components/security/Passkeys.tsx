/** Account → Security: your passkeys, adding and removing them, and recovery codes. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Cloud, Fingerprint, KeyRound, LifeBuoy, Plus, RefreshCw, Trash2, Usb } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input } from "@/components/ui/form";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/misc";
import { del, get, post } from "@/lib/api";
import { passkeyError, registerPasskey, type Passkey } from "@/lib/passkeys";
import { useSecurityInvalidate, useSecurityStatus } from "@/lib/security";
import { timeAgo } from "@/lib/utils";
import { RecoveryCodes } from "./RecoveryCodes";

/** A sensible default name: the platform the passkey is made on. */
export function defaultPasskeyName(): string {
  const ua = navigator.userAgent;
  if (/iPhone|iPad/.test(ua)) return "iPhone / iPad";
  if (/Mac OS X/.test(ua)) return "Mac";
  if (/Android/.test(ua)) return "Android";
  if (/Windows/.test(ua)) return "Windows Hello";
  if (/Linux/.test(ua)) return "Linux";
  return "Passkey";
}

export function PasskeyKindBadge({ synced }: { synced: boolean }) {
  const { t } = useTranslation();
  return synced
    ? <Badge tone="info"><Cloud className="size-3" aria-hidden /> {t("security.pk.synced")}</Badge>
    : <Badge tone="online"><Usb className="size-3" aria-hidden /> {t("security.pk.hardware")}</Badge>;
}

export function ApproverBadge() {
  const { t } = useTranslation();
  return <Badge tone="accent"><BadgeCheck className="size-3" aria-hidden /> {t("security.pk.approver")}</Badge>;
}

export function AddPasskeyDialog({ open, onOpenChange, needsPassword, suggestApprover }: {
  open: boolean; onOpenChange: (v: boolean) => void; needsPassword: boolean; suggestApprover: boolean;
}) {
  const { t } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [approver, setApprover] = useState(false);
  useEffect(() => {
    if (open) {
      setName(defaultPasskeyName());
      setPassword("");
      setApprover(suggestApprover);
    }
  }, [open, suggestApprover]);
  const add = useMutation({
    mutationFn: () => registerPasskey(name.trim(), { approver, password: needsPassword ? password : undefined }),
    onSuccess: () => {
      invalidate();
      toast.success(t("security.pk.added"));
      onOpenChange(false);
    },
  });
  return (
    <Dialog open={open} onOpenChange={(v) => !add.isPending && onOpenChange(v)} title={t("security.pk.add_title")} description={t("security.pk.add_desc")}
      footer={<><Button onClick={() => onOpenChange(false)} disabled={add.isPending}>{t("common.cancel")}</Button>
        <Button variant="primary" type="submit" form="add-passkey" loading={add.isPending} disabled={!name.trim() || (needsPassword && !password)}>{!add.isPending && <Fingerprint />} {t("security.pk.create")}</Button></>}>
      <form id="add-passkey" className="space-y-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        {add.isError && <Alert tone="offline">{passkeyError(add.error, t)}</Alert>}
        <Field label={t("security.pk.name")} hint={t("security.pk.name_hint")} htmlFor="pk-name">
          <Input id="pk-name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} required autoFocus />
        </Field>
        {needsPassword && (
          <Field label={t("auth.password")} hint={t("security.pk.password_hint")} htmlFor="pk-pw">
            <Input id="pk-pw" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </Field>
        )}
        <div className="rounded-md border border-line p-3">
          <Checkbox checked={approver} onCheckedChange={setApprover} label={t("security.pk.as_approver")} description={t("security.pk.as_approver_hint")} />
        </div>
      </form>
    </Dialog>
  );
}

function RegenerateCodesDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const { t } = useTranslation();
  const invalidate = useSecurityInvalidate();
  const [codes, setCodes] = useState<string[] | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (open) {
      setCodes(null);
      setSaved(false);
    }
  }, [open]);
  const gen = useMutation({
    mutationFn: () => post<{ codes: string[] }>("api/security/recovery-codes", {}),
    onSuccess: (r) => { setCodes(r.codes); invalidate(); },
  });
  return (
    <Dialog open={open} onOpenChange={(v) => (!codes || saved || !v) && !gen.isPending && onOpenChange(v)} wide
      title={codes ? t("security.codes.title") : t("security.codes.regen_title")} description={codes ? undefined : t("security.codes.regen_desc")}
      footer={codes
        ? <Button variant="primary" disabled={!saved} onClick={() => onOpenChange(false)}>{t("common.done")}</Button>
        : <><Button onClick={() => onOpenChange(false)}>{t("common.cancel")}</Button><Button variant="primary" loading={gen.isPending} onClick={() => gen.mutate()}><RefreshCw /> {t("security.codes.regen")}</Button></>}>
      {codes ? <RecoveryCodes codes={codes} saved={saved} onSavedChange={setSaved} /> : (
        <div className="space-y-3 text-sm">
          {gen.isError && <Alert tone="offline">{passkeyError(gen.error, t)}</Alert>}
          <Alert tone="warning">{t("security.codes.regen_warn")}</Alert>
        </div>
      )}
    </Dialog>
  );
}

export function PasskeysCard() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const status = useSecurityStatus();
  const invalidate = useSecurityInvalidate();
  const list = useQuery({ queryKey: ["passkeys"], queryFn: () => get<Passkey[]>("api/security/passkeys") });
  const [adding, setAdding] = useState(false);
  const [regen, setRegen] = useState(false);
  const remove = useMutation({
    mutationFn: (id: string) => del(`api/security/passkeys/${id}`),
    onSuccess: () => { invalidate(); toast.success(t("security.pk.removed")); },
    onError: (e) => toast.error(passkeyError(e, t)),
  });
  const s = status.data;
  const keys = list.data ?? [];
  const noApprover = s ? s.approver_count === 0 : !keys.some((k) => k.is_approver);
  const left = s?.recovery_codes_left;

  return (
    <Card id="security" className="scroll-mt-20 lg:col-span-2">
      <CardHeader icon={<Fingerprint />} title={t("security.pk.title")} description={t("security.pk.desc")}
        action={<Button size="sm" variant="primary" onClick={() => setAdding(true)}><Plus /> {t("security.pk.add")}</Button>} />
      <CardBody className="space-y-4">
        {s && !s.strict && <Alert tone="offline" title={t("security.banner.title")}>{t("security.pk.no_approver_hint")}</Alert>}
        {list.isLoading ? <Spinner /> : list.isError ? <Alert tone="offline">{passkeyError(list.error, t)}</Alert> : !keys.length ? (
          <EmptyState icon={<KeyRound />} title={t("security.pk.none")}>{t("security.pk.none_hint")}</EmptyState>
        ) : (
          <ul className="divide-y divide-line rounded-md border border-line">
            {keys.map((k) => (
              <li key={k.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-md bg-sunken text-ink" aria-hidden>{k.backup_eligible ? <Cloud className="size-5" /> : <Usb className="size-5" />}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{k.name}</span>
                    {k.is_approver && <ApproverBadge />}
                    <PasskeyKindBadge synced={k.backup_eligible} />
                  </div>
                  <div className="text-xs text-muted">
                    {t("security.pk.added_ago", { when: timeAgo(k.created_at, i18n.language) })} · {k.last_used_at ? t("security.pk.used_ago", { when: timeAgo(k.last_used_at, i18n.language) }) : t("security.pk.never_used")}
                  </div>
                </div>
                <Button size="sm" variant="ghost" aria-label={t("security.pk.remove_named", { name: k.name })}
                  loading={remove.isPending && remove.variables === k.id}
                  onClick={() => { if (window.confirm(t("security.pk.remove_confirm", { name: k.name }))) remove.mutate(k.id); }}>
                  <Trash2 className="text-offline" /> <span className="sr-only sm:not-sr-only">{t("common.delete")}</span>
                </Button>
              </li>
            ))}
          </ul>
        )}
        {s?.hardware_approvers_only && <p className="text-xs text-muted">{t("security.pk.hardware_only_note")}</p>}

        <div className="flex flex-wrap items-center gap-3 rounded-md border border-line bg-sunken/50 px-4 py-3">
          <LifeBuoy className="size-5 shrink-0 text-muted" aria-hidden />
          <div className="min-w-0 flex-1 text-sm">
            <div className="font-semibold">{t("security.codes.title")}</div>
            <div className="text-xs text-muted">
              {left === undefined ? t("security.codes.hint") : t("security.codes.left", { count: left })}
            </div>
          </div>
          {left !== undefined && left <= 3 && <Badge tone={left === 0 ? "offline" : "warning"}>{t("security.codes.low")}</Badge>}
          <Button size="sm" disabled={!keys.length} onClick={() => setRegen(true)}><RefreshCw /> {t("security.codes.regen")}</Button>
        </div>
      </CardBody>
      <AddPasskeyDialog open={adding} onOpenChange={(v) => { setAdding(v); if (!v) qc.invalidateQueries({ queryKey: ["passkeys"] }); }}
        needsPassword={s ? !s.has_passkey : !keys.length} suggestApprover={noApprover} />
      <RegenerateCodesDialog open={regen} onOpenChange={setRegen} />
    </Card>
  );
}
