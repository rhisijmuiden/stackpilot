/** Small fetch wrapper: relative to <base href>, sends the CSRF header, turns errors into ApiError. */

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)mmn_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

export function apiUrl(path: string): string {
  return new URL(path.replace(/^\//, ""), document.baseURI).toString();
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

/* The customer picked in the switcher: the backend then limits every query to that customer. */
let currentCustomer = "";
export function setCurrentCustomer(id: string) {
  currentCustomer = id;
}
export const getCurrentCustomer = () => currentCustomer;

/* Security (v0.34.0): a dangerous request can answer 403 {"detail":{"code":"stepup_required","action","method",
 * "path","payload"}}. Then the step-up handler (the passkey dialog, see lib/passkeys.ts) runs once and the request
 * is sent again with the single-use step-up token in X-Stackpilot-Stepup. The token is bound to the action, the
 * HTTP method, the path (as the server saw it, query included) and exactly the JSON body ({} without a body); the
 * server hashes that canonically itself and checks it against the real request. */
export const STEPUP_HEADER = "X-Stackpilot-Stepup";
/** The one request a step-up is for. */
export interface StepUpTarget {
  method: string;
  path: string;
  body: unknown;
}
export type StepUpHandler = (action: string, target: StepUpTarget) => Promise<string>;
let onStepUp: StepUpHandler | null = null;
export function setStepUpHandler(fn: StepUpHandler | null) {
  onStepUp = fn;
}
export const getStepUpHandler = () => onStepUp;

/* An admin without a passkey gets 403 passkey_enrollment_required on everything until one is added. */
let onEnrollment: (() => void) | null = null;
export function setEnrollmentHandler(fn: (() => void) | null) {
  onEnrollment = fn;
}

/** The machine-readable code of an error detail: a plain string or {code}. */
export function errorCode(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && typeof (detail as { code?: unknown }).code === "string") return (detail as { code: string }).code;
  return null;
}

export interface ReqOpts {
  /** A step-up token from withStepUp(): sent as X-Stackpilot-Stepup. */
  stepup?: string;
  headers?: Record<string, string>;
  /** Do not run the step-up dialog on 403 stepup_required (the caller handles it). */
  noStepUp?: boolean;
}

type Init = RequestInit & { json?: unknown; allCustomers?: boolean } & ReqOpts;

export async function api<T = unknown>(path: string, init: Init = {}): Promise<T> {
  const { stepup, noStepUp, allCustomers, json, ...rest } = init;
  const headers = new Headers(rest.headers);
  headers.set("Accept", "application/json");
  if (currentCustomer && !allCustomers) headers.set("X-Stackpilot-Customer", currentCustomer);
  if (json !== undefined) headers.set("Content-Type", "application/json");
  if (stepup) headers.set(STEPUP_HEADER, stepup);
  const method = (rest.method || "GET").toUpperCase();
  if (!["GET", "HEAD"].includes(method)) headers.set("X-CSRF-Token", csrfToken());
  const res = await fetch(apiUrl(path), {
    ...rest,
    method,
    headers,
    credentials: "same-origin",
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = text;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    /* plain text */
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown })?.detail ?? data;
    const code = errorCode(detail);
    if (res.status === 401 && detail === "not_authenticated" && onUnauthorized) onUnauthorized();
    if (res.status === 403 && code === "passkey_enrollment_required" && onEnrollment) onEnrollment();
    if (res.status === 403 && code === "stepup_required" && onStepUp && !stepup && !noStepUp) {
      const d = detail as { action?: unknown; method?: unknown; path?: unknown };
      const target: StepUpTarget = {
        method: String(d?.method ?? method),
        path: String(d?.path ?? new URL(apiUrl(path)).pathname),
        body: json ?? {},
      };
      const token = await onStepUp(String(d?.action ?? ""), target);
      return api<T>(path, { ...init, stepup: token });
    }
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export const get = <T,>(p: string, o?: ReqOpts) => api<T>(p, { ...o });
/** GET that ignores the customer switcher (e.g. the list of all customers). */
export const getAll = <T,>(p: string) => api<T>(p, { allCustomers: true });
export const post = <T,>(p: string, json?: unknown, o?: ReqOpts) => api<T>(p, { ...o, method: "POST", json: json ?? {} });
export const put = <T,>(p: string, json?: unknown, o?: ReqOpts) => api<T>(p, { ...o, method: "PUT", json: json ?? {} });
export const patch = <T,>(p: string, json?: unknown, o?: ReqOpts) => api<T>(p, { ...o, method: "PATCH", json: json ?? {} });
export const del = <T,>(p: string, o?: ReqOpts) => api<T>(p, { ...o, method: "DELETE" });

export function errorMessage(e: unknown, t: (k: string, o?: Record<string, unknown>) => string): string {
  if (e instanceof ApiError) {
    const d = e.detail as unknown;
    if (typeof d === "string") {
      const key = `errors.${d}`;
      const translated = t(key);
      return translated === key ? d : translated;
    }
    if (d && typeof d === "object" && typeof (d as { code?: unknown }).code === "string") {
      const code = (d as { code: string }).code;
      const key = `errors.${code}`;
      const translated = t(key);
      return translated === key ? code : translated;
    }
    if (d && typeof d === "object" && "errors" in d) {
      const errs = (d as { errors: { field: string; msg: string }[] }).errors;
      return errs.map((x) => `${x.field}: ${x.msg}`).join("\n");
    }
    return `HTTP ${e.status}`;
  }
  if (e && typeof e === "object" && "name" in e && (e as Error).name === "StepUpCancelled") return t("security.stepup.cancelled");
  return e instanceof Error ? e.message : String(e);
}
