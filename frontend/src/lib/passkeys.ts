/**
 * Passkeys (WebAuthn) for sign-in, step-up and signed approvals (security phase 1, v0.34.0).
 *
 * Everything that talks to Stackpilot over the network is untrusted: only a passkey in the admin's hand releases a
 * dangerous action, and that release covers exactly one action with exactly those parameters. The server makes the
 * challenge (for signatures: sha256 of the canonical action); the browser only signs it.
 */
import {
  startAuthentication,
  startRegistration,
  WebAuthnError,
  type AuthenticationResponseJSON,
  type PublicKeyCredentialCreationOptionsJSON,
  type PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";
import { errorMessage, getStepUpHandler, post } from "./api";

export type { AuthenticationResponseJSON, PublicKeyCredentialRequestOptionsJSON };

export interface Passkey {
  id: string;
  name: string;
  is_approver: boolean;
  /** Synced passkey (iCloud Keychain, Google Password Manager, 1Password, ...); false = bound to one device (hardware key). */
  backup_eligible: boolean;
  created_at: string;
  last_used_at: string | null;
  transports: string[] | null;
}

export interface SignChallenge {
  challenge_id: string;
  options: PublicKeyCredentialRequestOptionsJSON;
}

/** Thrown when the user closes the step-up dialog. */
export class StepUpCancelled extends Error {
  constructor() {
    super("Step-up cancelled");
    this.name = "StepUpCancelled";
  }
}

/** Add a passkey to the signed-in account. The first passkey needs the account password. */
export async function registerPasskey(name: string, opts: { approver?: boolean; password?: string } = {}): Promise<Passkey> {
  const r = await post<{ challenge_id: string; options: PublicKeyCredentialCreationOptionsJSON }>(
    "api/security/passkeys/register/options",
    opts.password ? { name, password: opts.password } : { name },
  );
  const credential = await startRegistration({ optionsJSON: r.options });
  return post<Passkey>("api/security/passkeys/register/verify", { challenge_id: r.challenge_id, credential, approver: !!opts.approver });
}

/** Let the authenticator sign a challenge the server made (login, step-up or an approval). */
export function signAction(options: PublicKeyCredentialRequestOptionsJSON): Promise<AuthenticationResponseJSON> {
  return startAuthentication({ optionsJSON: options });
}

/** The bare step-up ceremony, without any dialog: options → passkey → single-use token (120 s). */
export async function stepUpCeremony(action: string, payload: unknown): Promise<string> {
  const o = await post<SignChallenge>("api/security/stepup/options", { action, payload }, { noStepUp: true });
  const credential = await signAction(o.options);
  const v = await post<{ stepup_token: string; expires_in: number }>("api/security/stepup/verify", { challenge_id: o.challenge_id, credential }, { noStepUp: true });
  return v.stepup_token;
}

/**
 * Confirm one dangerous action with a passkey, then run it. `payload` must be exactly the JSON body `fn` sends.
 * Shows the "Confirm with your passkey" dialog when the StepUpProvider is mounted.
 *
 *   withStepUp("killswitch.off", {}, (token) => post("api/security/kill-switch/off", {}, { stepup: token }))
 */
export async function withStepUp<T>(action: string, payload: unknown, fn: (stepupToken: string) => Promise<T>): Promise<T> {
  const handler = getStepUpHandler();
  const token = handler ? await handler(action, payload) : await stepUpCeremony(action, payload);
  return fn(token);
}

/** A friendly message for passkey errors (cancelled, timed out, already registered, ...) and API errors. */
export function passkeyError(e: unknown, t: (k: string, o?: Record<string, unknown>) => string): string {
  if (e instanceof WebAuthnError) {
    if (e.code === "ERROR_AUTHENTICATOR_PREVIOUSLY_REGISTERED") return t("security.err.already_registered");
    if (e.code === "ERROR_CEREMONY_ABORTED") return t("security.err.cancelled");
    if (e.code === "ERROR_INVALID_DOMAIN" || e.code === "ERROR_INVALID_RP_ID") return t("security.err.domain");
  }
  if (e instanceof Error && (e.name === "NotAllowedError" || e.name === "AbortError")) return t("security.err.cancelled");
  if (e instanceof Error && e.name === "StepUpCancelled") return t("security.stepup.cancelled");
  return errorMessage(e, t);
}
