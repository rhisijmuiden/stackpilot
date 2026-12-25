/** Security state shared by the app: status, kill switch, AI connection locks and the enrollment flag. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";
import { ApiError, errorCode, get } from "./api";
import { useAuth } from "./auth";

export interface KillSwitchState {
  on: boolean;
  by: string | null;
  at: string | null;
  note: string | null;
  /** Set after "Resume": AI runs again at this time unless someone turns the kill switch on again. */
  resume_at: string | null;
}

export interface SecurityStatus {
  /** At least one approver passkey exists: approvals must be signed, and nothing can turn that off. */
  strict: boolean;
  has_passkey: boolean;
  enrollment_only: boolean;
  approver_count: number;
  hardware_approvers_only: boolean;
  kill_switch: KillSwitchState;
  registration_open_until: string | null;
  recovery_codes_left: number;
}

export interface SecurityLimits {
  read_per_min: number;
  write_per_hour: number;
  vault_per_hour: number;
  rejects_per_hour: number;
}

export interface SecuritySettings {
  hardware_approvers_only: boolean;
  mcp_allowed_networks: string[];
  cimd_allowed_hosts: string[];
  limits: SecurityLimits;
  unlock_default_hours: number;
  unlock_max_hours: number;
  commands_max_minutes?: number;
  /** Kinds of protected actions that keep a passkey per action during a work session (empty: none). */
  session_keep?: SessionKeepKind[];
  /** After an approver passkey, the session's next step-ups pass for this long (0 = off). */
  stepup_grace_minutes?: number;
  resume_delay_minutes: number;
}

export const SESSION_KEEP_KINDS = ["vault", "doors", "m365", "automation", "stackpilot"] as const;
export type SessionKeepKind = (typeof SESSION_KEEP_KINDS)[number];

/** One AI connection (personal token or OAuth app) with its just-in-time lock. */
export interface AiConnectionLock {
  token_id: string;
  name: string;
  kind: string;
  client: string | null;
  username: string | null;
  last_used_at: string | null;
  unlocked_until: string | null;
  read_while_locked: boolean;
  locked_reason: string | null;
  locked_at: string | null;
  /** "Allow commands" window of the current unlock (null = commands need a passkey per call). */
  commands_until?: string | null;
  commands_customers?: string[] | null;
}

export const SECURITY_KEYS = ["security-status", "security-settings", "ai-locks", "passkeys", "gateway-status", "gateway-overview", "tokens", "connections"];

const isEnrollmentError = (e: unknown) => e instanceof ApiError && e.status === 403 && errorCode(e.detail) === "passkey_enrollment_required";

export function useSecurityStatus() {
  const { user } = useAuth();
  return useQuery({
    queryKey: ["security-status"],
    queryFn: async () => {
      try {
        return await get<SecurityStatus>("api/security/status");
      } catch (e) {
        if (isEnrollmentError(e)) markEnrollmentRequired();
        throw e;
      }
    },
    enabled: !!user,
    retry: false,
    refetchInterval: 30_000,
  });
}

export function useSecurityInvalidate() {
  const qc = useQueryClient();
  return () => {
    for (const k of SECURITY_KEYS) qc.invalidateQueries({ queryKey: [k] });
  };
}

/* ------------------------------------------------------------------ enrollment flag (set by any 403) */
let enrollmentRequired = false;
const listeners = new Set<() => void>();
export function markEnrollmentRequired(v = true) {
  if (enrollmentRequired === v) return;
  enrollmentRequired = v;
  listeners.forEach((l) => l());
}
export function useEnrollmentFlag(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => enrollmentRequired,
  );
}

/* ------------------------------------------------------------------ time */
/** The current time, updated every `ms` milliseconds (for countdowns). */
export function useNow(ms = 1000, active = true): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNow(Date.now()), ms);
    return () => window.clearInterval(id);
  }, [ms, active]);
  return now;
}

/** mm:ss (or h:mm:ss) until `iso`; "0:00" once passed. */
export function countdown(iso: string, now: number): string {
  const s = Math.max(0, Math.round((new Date(iso).getTime() - now) / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

/** HH:MM in the user's language, with the date when it is not today. */
export function clockTime(iso: string, lang: string): string {
  const d = new Date(iso);
  const locale = lang === "nl" ? "nl-NL" : "en-GB";
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleString(locale, { weekday: "short", hour: "2-digit", minute: "2-digit" });
}
