import { Fingerprint, ShieldAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { useAuth } from "@/lib/auth";
import { useSecurityStatus } from "@/lib/security";

/** Red banner on every page until an approver passkey exists: approvals are not signed yet. */
export function NoApproverBanner() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const status = useSecurityStatus();
  if (user?.role !== "admin" || status.data?.strict !== false) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-offline/30 bg-offline-soft px-4 py-2.5 text-sm lg:px-8">
      <ShieldAlert className="size-5 shrink-0 text-offline" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="font-bold">{t("security.banner.title")}</span>{" "}
        <span className="text-muted">{t("security.banner.text")}</span>
      </span>
      <Link to="/account#security" className="inline-flex h-[var(--d-btn-sm)] items-center gap-2 rounded-md bg-[#c23434] px-3 text-[13px] font-semibold text-white hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2">
        <Fingerprint className="size-4" aria-hidden /> {t("security.banner.button")}
      </Link>
    </div>
  );
}
