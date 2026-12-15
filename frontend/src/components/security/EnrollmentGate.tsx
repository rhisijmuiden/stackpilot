/**
 * Enrollment gate: an admin without a passkey only gets "Secure your account" (passkey → recovery codes → done)
 * until a passkey exists. Shown when /api/security/status says enrollment_only, or any API call answered
 * 403 passkey_enrollment_required.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Fingerprint, KeyRound, LifeBuoy, LogOut, ShieldCheck } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input } from "@/components/ui/form";
import { Alert } from "@/components/ui/misc";
import { post, setEnrollmentHandler } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { passkeyError, registerPasskey } from "@/lib/passkeys";
import { markEnrollmentRequired, useEnrollmentFlag, useSecurityStatus } from "@/lib/security";
import { cn } from "@/lib/utils";
import { AuthShell } from "@/pages/AuthPages";
import { defaultPasskeyName } from "./Passkeys";
import { RecoveryCodes } from "./RecoveryCodes";

type Step = "passkey" | "codes" | "done";

function Steps({ step }: { step: Step }) {
  const { t } = useTranslation();
  const steps: { id: Step; label: string; icon: ReactNode }[] = [
    { id: "passkey", label: t("security.enroll.step_passkey"), icon: <Fingerprint /> },
    { id: "codes", label: t("security.enroll.step_codes"), icon: <LifeBuoy /> },
    { id: "done", label: t("security.enroll.step_done"), icon: <CheckCircle2 /> },
  ];
  const idx = steps.findIndex((s) => s.id === step);
  return (
    <ol className="mb-6 flex items-center gap-2" aria-label={t("security.enroll.progress")}>
      {steps.map((s, i) => (
        <li key={s.id} className="flex min-w-0 flex-1 items-center gap-2" aria-current={i === idx ? "step" : undefined}>
          <span className={cn("grid size-7 shrink-0 place-items-center rounded-full text-xs font-bold [&_svg]:size-3.5",
            i < idx ? "bg-online text-white" : i === idx ? "bg-koraal text-nacht" : "bg-sunken text-muted")}>
            {i < idx ? <CheckCircle2 /> : s.icon}
          </span>
          <span className={cn("truncate text-xs font-semibold", i === idx ? "text-ink" : "text-muted")}>{s.label}</span>
          {i < steps.length - 1 && <span className="h-px min-w-3 flex-1 bg-line" aria-hidden />}
        </li>
      ))}
    </ol>
  );
}

function SecureAccount({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { user, refresh } = useAuth();
  const [step, setStep] = useState<Step>("passkey");
  const [name, setName] = useState(defaultPasskeyName);
  const [password, setPassword] = useState("");
  const [approver, setApprover] = useState(true);
  const [codes, setCodes] = useState<string[]>([]);
  const [saved, setSaved] = useState(false);

  const add = useMutation({
    mutationFn: async () => {
      await registerPasskey(name.trim(), { password, approver });
      return post<{ codes: string[] }>("api/security/recovery-codes", {});
    },
    onSuccess: (r) => {
      setPassword("");
      setCodes(r.codes);
      setStep("codes");
    },
  });
  const finish = async () => {
    markEnrollmentRequired(false);
    onDone();
    await qc.invalidateQueries();
    await refresh();
    navigate("/", { replace: true });
  };
  const logout = async () => {
    await post("api/auth/logout").catch(() => undefined);
    markEnrollmentRequired(false);
    await refresh();
    navigate("/login");
  };

  return (
    <div className="fixed inset-0 z-30 overflow-y-auto bg-surface">
      <AuthShell
        title={step === "codes" ? t("security.codes.title") : step === "done" ? t("security.enroll.done_title") : t("security.enroll.title")}
        subtitle={step === "codes" ? t("security.enroll.codes_sub") : step === "done" ? t("security.enroll.done_sub") : t("security.enroll.sub", { name: user?.full_name || user?.username || "" })}
        heading={t("security.enroll.heading")}
        tagline={t("security.enroll.tagline")}
        pill={t("security.enroll.pill")}
        wide={step === "codes"}
      >
        <Steps step={step} />
        {step === "passkey" && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <ul className="space-y-2 rounded-lg border border-line bg-raised p-4 text-sm">
              {["why_1", "why_2", "why_3"].map((k) => (
                <li key={k} className="flex gap-2.5"><ShieldCheck className="mt-0.5 size-4 shrink-0 text-online" aria-hidden /><span>{t(`security.enroll.${k}`)}</span></li>
              ))}
            </ul>
            {add.isError && <Alert tone="offline">{passkeyError(add.error, t)}</Alert>}
            <Field label={t("security.pk.name")} hint={t("security.pk.name_hint")} htmlFor="enroll-name">
              <Input id="enroll-name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} required />
            </Field>
            <Field label={t("auth.password")} hint={t("security.pk.password_hint")} htmlFor="enroll-pw">
              <Input id="enroll-pw" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus />
            </Field>
            <div className="rounded-md border border-line bg-raised p-3">
              <Checkbox checked={approver} onCheckedChange={setApprover} label={t("security.pk.as_approver")} description={t("security.enroll.approver_hint")} />
            </div>
            <Button variant="primary" size="lg" className="w-full" loading={add.isPending} disabled={!name.trim() || !password}>
              {!add.isPending && <Fingerprint />} {t("security.enroll.create")}
            </Button>
          </form>
        )}
        {step === "codes" && (
          <div className="space-y-4">
            <RecoveryCodes codes={codes} saved={saved} onSavedChange={setSaved} />
            <Button variant="primary" size="lg" className="w-full" disabled={!saved} onClick={() => setStep("done")}>{t("common.next")}</Button>
          </div>
        )}
        {step === "done" && (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg border border-line bg-online-soft p-4 text-sm">
              <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-online" aria-hidden />
              <div>
                <div className="font-semibold">{t("security.enroll.done_line1")}</div>
                <div className="text-muted">{t("security.enroll.done_line2")}</div>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-lg border border-line bg-raised p-4 text-sm">
              <KeyRound className="mt-0.5 size-5 shrink-0 text-muted" aria-hidden />
              <div className="text-muted">{t("security.enroll.done_tip")}</div>
            </div>
            <Button variant="primary" size="lg" className="w-full" onClick={finish} autoFocus>{t("security.enroll.open_app")}</Button>
          </div>
        )}
        {step !== "done" && (
          <button type="button" onClick={logout} className="mt-6 inline-flex cursor-pointer items-center gap-1.5 rounded text-sm font-semibold text-muted hover:text-ink">
            <LogOut className="size-4" /> {t("auth.logout")}
          </button>
        )}
      </AuthShell>
    </div>
  );
}

export function EnrollmentGate({ children }: { children: ReactNode }) {
  const flag = useEnrollmentFlag();
  const status = useSecurityStatus();
  const [locked, setLocked] = useState(false);
  useEffect(() => {
    setEnrollmentHandler(() => markEnrollmentRequired(true));
    return () => setEnrollmentHandler(null);
  }, []);
  // Once the flow started it stays until "Open Stackpilot", also when the status changes after the first passkey.
  useEffect(() => {
    if (flag || status.data?.enrollment_only) setLocked(true);
  }, [flag, status.data?.enrollment_only]);
  if (locked || flag) return <SecureAccount onDone={() => setLocked(false)} />;
  return <>{children}</>;
}
