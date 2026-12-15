/** Ten recovery codes, shown once: copy, download (.txt) or print, and confirm they are stored. */
import { Check, Copy, Download, Printer } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/form";
import { Alert } from "@/components/ui/misc";
import { useAuth } from "@/lib/auth";

function codesText(codes: string[], header: string) {
  return `${header}\n\n${codes.map((c, i) => `${String(i + 1).padStart(2, " ")}. ${c}`).join("\n")}\n`;
}

export function RecoveryCodes({ codes, saved, onSavedChange }: { codes: string[]; saved: boolean; onSavedChange: (v: boolean) => void }) {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const [copied, setCopied] = useState(false);
  const header = t("security.codes.file_header", {
    user: user?.username ?? "",
    host: window.location.host,
    date: new Date().toLocaleString(i18n.language === "nl" ? "nl-NL" : "en-GB"),
  });
  const text = codesText(codes, header);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      /* clipboard blocked: the user can still download or print */
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `stackpilot-recovery-codes-${user?.username ?? "account"}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const print = () => {
    const w = window.open("", "_blank", "width=640,height=720");
    if (!w) return;
    const esc = (s: string) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]!);
    w.document.write(`<!doctype html><html lang="${i18n.language}"><head><meta charset="utf-8"><title>${esc(t("security.codes.title"))}</title>
<style>body{font-family:system-ui,sans-serif;padding:32px;color:#14213d}h1{font-size:20px}p{color:#4f5b73;font-size:13px}
ol{columns:2;font:16px/2 ui-monospace,monospace;padding-left:24px}</style></head><body>
<h1>${esc(t("security.codes.title"))}</h1><p>${esc(header).replace(/\n/g, "<br>")}</p><ol>${codes.map((c) => `<li>${esc(c)}</li>`).join("")}</ol>
<p>${esc(t("security.codes.print_note"))}</p></body></html>`);
    w.document.close();
    w.focus();
    w.print();
  };

  return (
    <div className="space-y-4">
      <Alert tone="warning" title={t("security.codes.once_title")}>{t("security.codes.once")}</Alert>
      <ol className="mono grid grid-cols-1 gap-2 rounded-lg border border-line bg-sunken p-4 text-[15px] sm:grid-cols-2" aria-label={t("security.codes.title")}>
        {codes.map((c, i) => (
          <li key={c} className="flex items-center gap-3 rounded-md bg-raised px-3 py-2 shadow-card">
            <span className="w-5 text-right text-xs text-muted" aria-hidden>{i + 1}</span>
            <span className="select-all tracking-wider">{c}</span>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={copy}>{copied ? <Check /> : <Copy />} {copied ? t("common.copied") : t("common.copy")}</Button>
        <Button type="button" size="sm" onClick={download}><Download /> {t("security.codes.download")}</Button>
        <Button type="button" size="sm" onClick={print}><Printer /> {t("security.codes.print")}</Button>
      </div>
      <div className="rounded-md border border-line p-3">
        <Checkbox checked={saved} onCheckedChange={onSavedChange} label={t("security.codes.saved")} description={t("security.codes.saved_hint")} />
      </div>
    </div>
  );
}
