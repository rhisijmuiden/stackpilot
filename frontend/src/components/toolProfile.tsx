import { useQuery } from "@tanstack/react-query";
import { Layers } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Checkbox, Switch } from "@/components/ui/form";
import { Badge, Spinner } from "@/components/ui/misc";
import { get } from "@/lib/api";
import type { ToolProfile } from "@/lib/types";
import { cn } from "@/lib/utils";

export type { ToolProfile };

interface ProfilesData {
  areas: { key: string; tools: number | null; read_tools?: number; tokens: number | null; always: boolean }[];
  presets: { key: string; areas: string[] | null; tools: number; tokens: number; read_only: { tools: number; tokens: number } }[];
  total: { tools: number; tokens: number };
}

export const useToolProfiles = () => useQuery({ queryKey: ["tool-profiles"], queryFn: () => get<ProfilesData>("api/tokens/profiles"), staleTime: 600_000 });

const kTokens = (n: number) => (n >= 1000 ? `${Math.round(n / 100) / 10}k` : String(n));

/** The value the API wants: preset key, areas for "custom", read_only. */
export function profileBody(p: ToolProfile | null) {
  if (!p) return { preset: "everything", areas: null, read_only: false };
  return { preset: p.preset ?? "custom", areas: p.areas, read_only: p.read_only };
}

export function ToolProfileBadge({ profile }: { profile?: ToolProfile | null }) {
  const { t } = useTranslation();
  if (!profile) return <span className="inline-flex items-center gap-1.5 text-xs text-muted"><Layers className="size-3.5" />{t("toolp.preset_everything")}</span>;
  const name = profile.preset && profile.preset !== "custom" ? t(`toolp.preset_${profile.preset}`) : (profile.areas ?? []).map((a) => t(`toolp.area_${a}`)).join(", ") || t("toolp.preset_everything");
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5 text-xs text-muted">
      <Layers className="size-3.5" />{name}
      {profile.read_only && <Badge tone="info">{t("toolp.read_only")}</Badge>}
    </span>
  );
}

export function ToolProfilePicker({ value, onChange }: { value: ToolProfile | null; onChange: (v: ToolProfile | null) => void }) {
  const { t } = useTranslation();
  const q = useToolProfiles();
  if (!q.data) return <Spinner />;
  const current = value?.preset ?? (value ? "custom" : "everything");
  const readOnly = !!value?.read_only;
  const set = (preset: string, areas: string[] | null, ro: boolean) =>
    onChange(preset === "everything" && !ro ? null : { preset, areas, read_only: ro });
  const customAreas = value?.areas ?? [];
  const selectable = q.data.areas.filter((a) => !a.always);
  const customTokens = q.data.areas.filter((a) => a.always || customAreas.includes(a.key)).reduce((s, a) => s + (a.tokens ?? 0), 0);
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        {q.data.presets.map((p) => {
          const m = readOnly ? p.read_only : p;
          return (
            <button key={p.key} type="button" onClick={() => set(p.key, p.areas, readOnly)}
              className={cn("cursor-pointer rounded-md border p-3 text-left transition-colors", current === p.key ? "border-nacht bg-nacht/5 dark:border-lucht dark:bg-lucht/10" : "cursor-pointer border-line bg-raised hover:bg-sunken")}>
              <div className="text-[13px] font-semibold">{t(`toolp.preset_${p.key}`)}</div>
              <div className="mt-0.5 text-xs text-muted">{t(`toolp.preset_${p.key}_desc`)}</div>
              <div className="mt-1.5 text-xs font-medium text-muted">{t("toolp.size", { tools: m.tools, tokens: kTokens(m.tokens) })}</div>
            </button>
          );
        })}
        <button type="button" onClick={() => set("custom", customAreas.length ? customAreas : ["proxmox"], readOnly)}
          className={cn("cursor-pointer rounded-md border p-3 text-left transition-colors", current === "custom" ? "border-nacht bg-nacht/5 dark:border-lucht dark:bg-lucht/10" : "cursor-pointer border-line bg-raised hover:bg-sunken")}>
          <div className="text-[13px] font-semibold">{t("toolp.preset_custom")}</div>
          <div className="mt-0.5 text-xs text-muted">{t("toolp.preset_custom_desc")}</div>
        </button>
      </div>
      {current === "custom" && (
        <div className="space-y-2.5 rounded-md border border-line p-4">
          <div className="text-xs text-muted">{t("toolp.core_always")}</div>
          {selectable.map((a) => (
            <Checkbox key={a.key} checked={customAreas.includes(a.key)}
              onCheckedChange={(v) => set("custom", v ? [...customAreas, a.key] : customAreas.filter((x) => x !== a.key), readOnly)}
              label={t(`toolp.area_${a.key}`)}
              description={a.tools != null ? `${t(`toolp.area_${a.key}_desc`)} · ${t("toolp.size", { tools: a.tools, tokens: kTokens(a.tokens ?? 0) })}` : t(`toolp.area_${a.key}_desc`)} />
          ))}
          <div className="pt-1 text-xs font-medium text-muted">{t("toolp.custom_total", { tokens: kTokens(customTokens) })}</div>
        </div>
      )}
      <Switch checked={readOnly} onCheckedChange={(v) => (current === "everything" && !v ? onChange(null) : set(current, current === "custom" ? customAreas : (q.data.presets.find((p) => p.key === current)?.areas ?? null), v))}
        label={t("toolp.read_only")} description={t("toolp.read_only_desc")} />
      <p className="text-xs text-muted">{t("toolp.hint", { tokens: kTokens(q.data.total.tokens) })}</p>
    </div>
  );
}
