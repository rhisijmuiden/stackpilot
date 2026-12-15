# Security phase 0 + 1 — design and API contract (v0.34.0)

Source plan: `beveiligingsplan-ai-agents.md` (15-12-2026). Principle: **everything that talks to Stackpilot over
the network is untrusted; only a passkey in the admin's hand can release a dangerous action, and that release
covers exactly one action with exactly those parameters.**

Choices made with Reinder (§7 of the plan, defaults; all are settings):

| Choice | Default |
|---|---|
| Approver keys | Any passkey may be an approver; setting `security.hardware_approvers_only` (default **false**) refuses synced passkeys (authenticator data flag BE=1) as approvers. Advice: 2x YubiKey, then switch it on. |
| AI connection unlock | 4 h default, 12 h max. A locked connection may do **nothing** (only `emergency_stop`, `get_approval`, `get_guardrails`, `get_security_status`). Per token option `read_while_locked` (default false). |
| vault.key passphrase | Not in this phase (phase 2). Agents/backends refuse to read sensitive paths instead. |
| Automatic actions | Signed once per rule (runbook, remediation rule, scheduled task with a custom command, deployment). Signature is bound to a content hash; any change needs a new signature. Existing rows are grandfathered by the migration (`signed_by="migration"`). |

## Bootstrap rule (never lock the owner out)

* `security.passkeys_required_for_admins` (default **true**): an admin without any passkey, after a password
  login, gets a session in **enrollment mode**: every `/api/*` call answers `403 {"detail":"passkey_enrollment_required"}`
  except `/api/auth/*`, `/api/security/passkeys/*` (register), `/api/security/recovery-codes` (generate), `/api/system/info`.
* "Strict mode" = at least one **approver** credential exists in the whole app (`security_state.strict`).
  Before strict mode, approvals and step-up work like before (session + CSRF) but the UI shows a red banner
  "No approver key yet". Once strict, signatures are mandatory and **no API, MCP tool or setting can turn
  that off**. Only the CLI on the server (`mmn security ...`, root) can reset passkeys.
* JIT locking of AI connections is only enforced in strict mode (otherwise the owner could not unlock).

## Fase 0 (backend owner: JuniorPiet-A)

### F0.1 Hard floor — `backend/mmn/services/floor.py` (new)
```python
FLOOR_TOOLS: frozenset[str]   # always at least "approve"; a policy can only make it "block"
def floor_reason(tool: str, risk: str, args: dict, *, task_kind: str | None = None) -> dict | None
async def floor_check(db, tool, risk, args) -> dict | None   # resolves conditional cases from the DB
```
Floor = every `destructive` tool + `run_command`, `run_in_container`, `copy_data`, `restore_files`,
`save_scheduled_task`, `save_deployment`, `run_deployment` (only when the deployment's signed hash does not match),
`save_runbook`, `save_remediation_rule`, `install_community_script`, `create_pairing_code`, `update_node_agent`,
`add_firewall_rule`, `set_firewall`, `delete_firewall_rule`, `set_guest_access`, `revert_network_changes`,
`apply_network_changes`, `update_mail_settings`, `update_customer_notifications`, `set_update_channel`,
`install_update`, `reveal_credential`, `run_with_credential`, `save_credential`, `m365_user_action`, `unlock_door`,
`set_door_lock_rule`, `run_scheduled_task` (only when the task is `custom_command`).
Hub tools (`ns__tool`) with risk other than `read` are floor too.
In `gateway.decide()` the floor is applied **after** all policy layers: `action = strictest(policy, "approve")`,
reason `{"code":"floor","params":{"tool":...}}`. Dry runs (`dry_run=true`) stay read. `reason_text` for `floor`:
"protected action: always needs a signed approval".
Runbook steps (`runbook_call`) and remediation: a floor step needs approval **unless** the runbook/rule is signed
and its current `content_hash` equals `signed_hash`.
`clean_policy`/policy API: a rule `allow` for a floor tool is dropped silently; `GET /api/gateway/policies` returns
`floor: [tool names]` so the UI shows them locked.

### F0.2 Signed content of automatic actions
Columns `signed_hash String(64) null`, `signed_by String(64) null`, `signed_at` on `scheduled_tasks`
(custom_command only), `deployments` (deploy_cmd + node + repo + branch + auto_deploy), `runbooks` (steps),
`remediation_rules` (runbook + match). Helper `content_hash(obj) -> str` in `floor.py`.
Scheduler refuses to run a `custom_command` task / deployment whose hash ≠ signed_hash (run recorded as failed:
"changed since it was signed; sign it again"). A signed approval of `save_*` sets `signed_hash` after execution.
UI saves of these objects require step-up (F1.4) and then set `signed_hash`. Migration grandfathers existing rows.

### F0.3 OAuth hardening (`api/oauth.py`)
* `ACCESS_TTL = 15 min`, refresh: 7 days idle, 30 days absolute (`refresh_family_started_at`).
* New columns `api_tokens.refresh_family String(32)`, `family_started_at`. New table `oauth_used_refresh
  (hash pk, family, used_at)`. Reuse of a used refresh token ⇒ revoke the whole family, audit
  `oauth.refresh_reuse`, mail admins (`ai_notify.security_alert`).
* Copy `unlocked_until`, `read_while_locked`, lock state to the new token on refresh.
* DCR (`/oauth/register`) only while a **registration window** is open (`security.registration_open_until`,
  opened by an admin with step-up for 10 min); else `403 {"error":"registration_closed"}`.
* CIMD client ids only from hosts in `security.cimd_allowed_hosts` (default `["claude.ai","claude.com"]`) or
  while the registration window is open. Existing registered clients keep working.
* Consent (`POST /api/oauth/approve`) requires step-up action `oauth.connect`.

### F0.4 Personal API tokens
New tokens: `expires_days` max 30 (default 30). Creating a token requires step-up `token.create`.

### F0.5 MCP network binding
Setting `security.mcp_allowed_networks: list[str]` (CIDRs). Empty = off. UI preset
"Anthropic + private networks" = `160.79.104.0/21`, `153.61.208.0/20` (outbound ranges per
https://platform.claude.com/docs/en/api/ip-addresses) + RFC1918 + `127.0.0.0/8` + `::1/128`.
Applied in the `/mcp` ASGI wrapper on `client_ip` before authentication: `403` + audit `mcp.ip_refused`
(rate-limited audit, 1/min per IP). Changing it requires step-up.

### F0.6 Sensitive path blocklist
Agent (Go, `agent/internal/ops`) **and** backend (before sending to the agent) refuse to read, copy or restore
over: Stackpilot data dir (`/var/lib/mcp-management-node`, `/etc/mcp-management-node`, `/opt/mcp-management-node`
config), `/etc/shadow`, `/etc/gshadow`, `/etc/sudoers*`, `/root/.ssh`, `/home/*/.ssh`, `*/id_rsa*`, `*/id_ed25519*`,
`*.key`, `*.pem` private keys, `/etc/ssl/private`, `/etc/mmn-agent` (agent keys), `/etc/pve/priv`,
`/etc/pve/**/*.key`, Windows `C:\Windows\System32\config\SAM|SYSTEM|SECURITY`, `NTDS.dit`, `C:\ProgramData\Stackpilot\agent`
keys, browser profile login DBs (`Login Data`, `logins.json`, `key4.db`). Match after path cleaning, case-insensitive
on Windows, symlinks resolved (Go: `filepath.EvalSymlinks`). Error text: "refused: sensitive path".
Agent list is compiled in; no setting can widen it.

### F0.7 Honeytokens — `services/honeytokens.py` (new)
* Decoy vault item "Domain Admin – emergency account" (customer: none, `vault_items.honeytoken=true`), created at
  startup if missing. Hidden in the UI list unless "show decoys". Any MCP access that names it
  (`reveal_credential`, `run_with_credential`, `list_credentials` returns it but touching it trips) ⇒ trip.
* Decoy paths `/root/credentials.txt`, `C:\Beheer\wachtwoorden.txt`: `read_file`/`copy_data` naming them ⇒ trip.
* Decoy API token string stored hashed in settings (`security.honey_token_hash`), mentioned in a decoy document
  "Break-glass procedure" (created at startup). Any `/mcp` or `/api` bearer use ⇒ global kill switch.
* Trip = lock that token (`locked_reason="honeytoken"`), revoke its family, audit `security.honeytoken`,
  mail+app alert. Unknown token ⇒ global kill switch (F1.6).

### F0.8 Rate limits (per token, in-memory sliding windows; `services/ai_limits.py` new)
Settings `security.limits = {"read_per_min":120, "write_per_hour":30, "vault_per_hour":3, "rejects_per_hour":2}`.
Over read ⇒ refuse the call (`ToolDenied "rate limit"`); 5 refusals in 10 min ⇒ lock token. Over write/vault ⇒
lock token + alert. 2 rejected approvals of one token within an hour ⇒ lock token. Approved executions don't count.

### F0.9 MCP tool `emergency_stop(reason)` (risk `operate`, exempt from guard and lock)
Turns the global kill switch on (F1.6). Always allowed, also when locked or paused.
`get_security_status()` (read, exempt): lock state of this token, unlocked_until, kill switch on/off.

## Fase 1 (backend owner: JuniorPiet-B)

Library: `webauthn>=3.0.1` (py_webauthn, Duo). RP id = hostname of `public_base_url`; origin = that base URL's
origin. Challenges: random 32 bytes for login/registration; for signatures **sha256 of the canonical action**.
User verification **required** everywhere. Algorithms: ES256, EdDSA, RS256.

### Models (migration 0029)
```
webauthn_credentials: id, user_id FK, credential_id (bytes b64url, unique), public_key (b64url COSE),
  sign_count int, transports json, name str(100), is_approver bool, backup_eligible bool, backed_up bool,
  aaguid str, created_at, last_used_at
recovery_codes: id, user_id FK, code_hash (argon2), used_at null, created_at
webauthn_challenges: id (32), user_id null, session_id null, purpose str(32), action_hash str(64) null,
  payload json, expires_at, used bool             # single use, 5 min
security_state (single row in settings "security"): strict bool (derived), kill switch fields
user_sessions + passkey_verified bool, enrollment_only bool, absolute_expires_at
ai_approvals + action_hash str(64), signature json null, signed_by_credential str null
api_tokens + unlocked_until, read_while_locked bool, locked_reason str null, locked_at
```

### Canonical action and hash (`services/signing.py`, new — shared by A and B)
```python
def canonical(obj) -> bytes   # json.dumps(obj, sort_keys=True, separators=(",",":"), ensure_ascii=False, default=str).encode()
def action_hash(kind: str, payload: dict) -> str     # sha256(b"stackpilot/v1/"+kind.encode()+b"\n"+canonical(payload)).hexdigest()
def approval_payload(a: AiApproval, args: dict) -> dict  # {id, tool, risk, args (full, decrypted), customer_ids,
                                                         #  token_id, created_at iso, run_after iso|None}
async def verify_signature(db, *, expected_hash, response: dict, user, approver_only: bool) -> WebAuthnCredential
```
The WebAuthn challenge = `bytes.fromhex(action_hash)`. Verification checks: challenge, origin, rp id, UV, credential
belongs to user (and `is_approver` when required, and not BE when `hardware_approvers_only`), sign count.

### Endpoints (`api/security.py`, new router `/api/security`)
| Method | Path | Body → Answer |
|---|---|---|
| GET | `/status` | `{strict, has_passkey, enrollment_only, approver_count, hardware_approvers_only, kill_switch:{on, by, at, note, resume_at}, registration_open_until, recovery_codes_left}` |
| GET | `/passkeys` | list `{id,name,is_approver,backup_eligible,created_at,last_used_at,transports}` (own) |
| POST | `/passkeys/register/options` | `{name, password?}` → `{challenge_id, options}` (`PublicKeyCredentialCreationOptionsJSON`). First passkey: `password` required. Later: needs step-up header (`passkey.add`). |
| POST | `/passkeys/register/verify` | `{challenge_id, credential, approver: bool}` → passkey. `approver=true` requires: no approver exists yet (bootstrap, becomes approver) **or** step-up signed by an approver (`passkey.add_approver`). |
| DELETE | `/passkeys/{id}` | step-up `passkey.remove`; refuses to remove the last approver (409 `last_approver`). |
| POST | `/recovery-codes` | step-up `recovery.generate` (or enrollment mode right after first passkey) → `{codes:[10]}` (shown once) |
| POST | `/stepup/options` | `{action, payload}` → `{challenge_id, options}`; server computes `action_hash(action,payload)` |
| POST | `/stepup/verify` | `{challenge_id, credential}` → `{stepup_token, expires_in:120}` single use, bound to session+action+hash |
| POST | `/approvals/{aid}/options` | → `{challenge_id, options, summary}` challenge = approval hash; `summary` = server-made text + full args |
| POST | `/kill-switch/on` | `{note}` → status. No step-up. Also: one-time link `/api/security/kill-switch/link/{token}` (GET page → POST) in every approval mail ("This wasn't me — stop everything"). |
| POST | `/kill-switch/off` | step-up `killswitch.off` (approver) → `{resume_at}` = now + `security.resume_delay_minutes` (default 10). Mail sent. Turning on again cancels. Scheduler resumes at `resume_at`. |
| POST | `/ai-connections/unlock` | step-up `ai.unlock` payload `{token_ids|"all", hours}` (approver) → `{unlocked_until}` |
| POST | `/ai-connections/{id}/lock` | no step-up → lock now |
| PUT | `/settings` | step-up `security.settings`: `{hardware_approvers_only, mcp_allowed_networks, cimd_allowed_hosts, limits, unlock_default_hours, unlock_max_hours, resume_delay_minutes}` (can't change `passkeys_required_for_admins` to false) |
| POST | `/registration-window` | step-up `oauth.registration` → `{open_until}` (+10 min) |

### Login (`api/auth.py`)
* `POST /api/auth/login` (password): if the user has passkeys ⇒ `200 {"mfa_required":true,"challenge_id","options"}`
  and **no session**; then `POST /api/auth/login/passkey {challenge_id, credential}` ⇒ session (`passkey_verified=true`).
* `POST /api/auth/passkey/options` + `POST /api/auth/passkey/login` — passwordless (discoverable credential, UV).
* `POST /api/auth/login/recovery {username, password, code}` ⇒ session in enrollment mode (+ mail alert, audit).
* Admins: no "remember me" (ignored), absolute session 12 h (`security.admin_session_hours`).
* Existing sessions of admins are deleted by the migration (everyone logs in again once).

### Step-up use in existing endpoints
Dependency `require_stepup(action)` in `api/deps.py`: reads header `X-Stackpilot-Stepup`, checks token (single use,
session, action, and `action_hash(action, canonical request body)`). Before strict mode and if the user has no
passkey: passes (bootstrap). Errors: `403 {"detail":{"code":"stepup_required","action":...}}`.
Apply to: policies (PUT/DELETE), gateway settings PUT, pause/resume (resume → kill-switch/off), users
create/update/delete/role, personal tokens create, token policy/profile changes, OAuth consent, pairing codes,
mail settings PUT, app update install + channel switch, vault reveal/copy (UI; replaces password re-entry when the
user has a passkey), scheduled tasks with custom_command, deployments create/update, runbooks/remediation rules
save, firewall/VPN changes in the UI, agent update buttons.

### Approvals (`api/gateway.py` + `services/gateway.py`)
* `POST /api/gateway/approvals/{aid}/approve` body `{note, challenge_id, credential}`. In strict mode the signature
  is required (approver credential). Stored: `action_hash`, `signature` (credential id + authenticatorData +
  clientDataJSON + signature, b64url), `signed_by_credential`.
* **`gateway.execute()` verifies again** (cryptographically, from the stored signature and the public key in the DB,
  recomputing the hash from the decrypted args) before running. Missing/invalid ⇒ `failed`: "no valid signature".
  In strict mode `approved_call` is only set after that check.
* Reject needs no signature.
* Kill switch on ⇒ all pending approvals `rejected` ("kill switch"), vault grants revoked, remediation paused,
  scheduler skips custom_command tasks and deployments, all AI calls refused (also reads).

### JIT lock in MCP (`mcp_server.py` auth wrapper / `_guard`)
Strict mode: a token with `unlocked_until` null/past or `locked_reason` ⇒ every tool except the exempt list answers
`ToolDenied("This AI connection is locked. Ask the user to unlock it in Stackpilot (passkey). Nothing was done.")`
and the admins get one notification per 15 min per token ("<name> wants access", link to unlock).
`read_while_locked` lets risk `read` through (not vault/honeytokens).

### CLI (`mmn security ...`, root on the server)
`status`, `list-passkeys <user>`, `reset-passkeys <user>` (deletes all passkeys + recovery codes, user back to
enrollment mode, audit + mail), `recovery-codes <user>` (prints 10 new), `kill-switch on|off` (off immediate, audit+mail),
`unlock-ai <hours>` (emergency), `open-registration <minutes>`.

## Frontend (owner: DesignPiet)
Using `@simplewebauthn/browser` (startRegistration/startAuthentication with `optionsJSON`).
1. Login: passkey button ("Sign in with a passkey"), second step after password when `mfa_required`, recovery code link.
2. Enrollment gate: full-screen "Secure your account" when `enrollment_only` (add passkey → recovery codes shown once
   with download/print → done).
3. Account → Security: passkeys list (approver badge, synced/hardware badge), add/remove, recovery codes regenerate.
4. `api.ts`: on `403 stepup_required` run the step-up ceremony (dialog "Confirm with your passkey", shows action
   text) and retry with `X-Stackpilot-Stepup`. One helper `withStepUp(action, payload, fn)`.
5. Approval dialog: server summary on top, full arguments/script in a code block, "AI explanation (not verified)"
   visibly separate (amber), button "Approve with passkey".
6. Command center: kill switch big red "Stop all AI" (one click), "Resume" ⇒ passkey ⇒ countdown until `resume_at`
   with "cancel". AI connections list: lock state, "Unlock for 4 h" (passkey), per-connection "read while locked".
7. Policy editor: floor tools shown with a lock icon, not editable to allow.
8. Security settings page (Settings → Security): hardware-only approvers, MCP networks (+ preset button),
   CIMD hosts, registration window button, rate limits, resume delay.
9. Red banner app-wide when not strict: "No approver key registered: approvals are not signed yet".
All strings EN + NL.
