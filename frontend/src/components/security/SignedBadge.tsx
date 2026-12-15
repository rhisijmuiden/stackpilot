/**
 * Whether an automatic action (scheduled task with a custom command or Proxmox maintenance, deployment, runbook,
 * recovery rule) is signed with its current content. Only signed content runs unattended; any change needs a new
 * signature, which saving it in the app (with a passkey step-up) gives.
 */
import { FileSignature, FileWarning } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/misc";
import { formatDate } from "@/lib/utils";

export interface SignedState {
  /** The current content hash equals the signed one. */
  signed?: boolean;
  signed_by?: string | null;
  signed_at?: string | null;
}

export function SignedBadge({ s }: { s: SignedState }) {
  const { t, i18n } = useTranslation();
  if (s.signed === undefined) return null;
  if (!s.signed) {
    return (
      <Badge tone="warning" className="whitespace-nowrap">
        <FileWarning className="size-3" aria-hidden /> <span title={t("security.signed.not_hint")}>{t("security.signed.not")}</span>
      </Badge>
    );
  }
  const by = s.signed_by === "migration" ? t("security.signed.migration") : s.signed_by ?? "–";
  return (
    <Badge tone="online" className="whitespace-nowrap">
      <FileSignature className="size-3" aria-hidden /> {t("security.signed.by", { name: by, when: formatDate(s.signed_at, i18n.language) })}
    </Badge>
  );
}
