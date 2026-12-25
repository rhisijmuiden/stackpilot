# Unlocking AI connections

An AI connection (Claude, ChatGPT, Copilot, a script with an API token) is **locked** by default. You unlock it with
your passkey for the hours you actually work with it. Is your AI account misused at three in the morning? Then the
connection is locked and nothing happens.

## Locked means: nothing

A locked connection can do **nothing**, not even read. It may only call four tools:

- `emergency_stop`: switch the [kill switch](kill-switch.md) on;
- `get_security_status`: see whether it is locked and until when it is unlocked;
- `get_approval` and `get_guardrails`: follow an approval and read the rules.

Every other call gets the answer *This AI connection is locked. Ask the user to unlock it in Stackpilot (passkey).
Nothing was done.* You get a notification that the connection wants access, at most once every 15 minutes per
connection.

Locking starts once an approver key exists. Until then the card shows *Locking is enforced once an approver key exists.
Until then, connections are not locked.*

## Unlocking

You find the card **AI access** under **AI gateway → Connected AI** and on the **Command center**. Every connection
shows its state:

- **Locked**;
- **Unlocked until 14:30** (for example);
- **Blocked: ...** when Stackpilot locked it automatically (see below).

Click **Unlock…** at a connection, or **Unlock all**. Choose how long: 30 minutes up to 24 hours, or **Until…** a time
of your own. Confirm with an approver passkey. After that time the connection locks again by itself. **Lock now**
locks it at once; that needs no passkey.

The period you pick first is the default under **Settings → Security → Timing** (24 hours); the longest you can pick is
the maximum there (24 hours at most).

### Work session: one passkey for the whole unlock

**Work session** is ticked in the unlock window by default. With it, every protected action on the
[floor](index.md) (commands, restores, reboots, updates, deleting, firewall, vault, doors, ...) follows your policy
for the whole unlock, without a passkey per action. One passkey covers the whole period, so work that runs at night
does not stop halfway.

- It lasts as long as the unlock (up to 24 hours); **Settings → Security → Timing** can set a shorter limit.
- Choose the customers it applies to: all customers (default) or a few.
- Under **Settings → Security → Keep a passkey per action** you can tick kinds that still ask your passkey every
  time during a work session: vault, doors, Microsoft 365 accounts, lasting automation (scheduled tasks,
  deployments, runbooks, repair rules) and Stackpilot itself (mail, notices, pairing codes, updates). Nothing is
  ticked by default.

The connection shows the badge **Work session until 15:00**. The session ends early when you lock the connection, when
Stackpilot locks it automatically (decoys, a reused refresh token, limits), or with the kill switch. Approvals that
your own policy asks (for example outside the maintenance window) still apply. Your passkey signs the whole choice
(period, customers), and the audit log keeps it.

Whoever has this AI connection during the session can do everything your policy allows on those customers. The command
line on the server can unlock all connections in an emergency (`mmn-ctl security unlock-ai`, see
[Recovery](recovery.md)).

## One passkey in the app

The same goes for what you do yourself in the app. After one approver passkey (signing in with it, or the first
protected action), the other protected actions of that login pass without a new passkey: manual updates, reboots,
restores, the console and so on. **Settings → Security → Timing → One passkey covers your session for** sets how long
(24 hours by default, 0 = a passkey per action); your login itself ends after 24 hours. The kill switch, unlocking AI,
passkeys, users, tokens, the security settings and saving automation (which your passkey has to sign) always ask a
passkey of their own.

## Reading while locked

Per connection you can switch on **Reading allowed while locked** (with an approver passkey). The connection may then
use *read* tools while locked, for example for a daily morning summary. It still can't change anything, can't use the
password vault and can't touch the decoys. Leave it off unless you need it.

## Automatic locking

Stackpilot also watches the behaviour of every connection and locks it by itself when something looks wrong. You get
a mail and a notification, and the connection shows **Blocked** with the reason:

| Reason | What happened |
| --- | --- |
| **touched a decoy** | Stackpilot keeps a few decoys (*honeytokens*): things that look valuable but that no normal task ever needs, such as a fake emergency account in the vault and fake password files. A connection that touches one is locked and its sign-ins are revoked. Anyone who uses the decoy API token switches the kill switch on for everything. |
| **too many calls** | Above the read limit (120 per minute by default) calls are refused; five refusals within 10 minutes lock the connection. More changes (30 per hour) or more vault use (3 per hour) than allowed locks it at once. |
| **too many rejected approvals** | Two rejected approvals of one connection within an hour (default). |
| **stolen sign-in suspected** | An OAuth refresh token was used twice. That happens when someone copied it: Stackpilot revokes the whole sign-in chain of that connection. A retry by the same app within 30 seconds is not counted (it is refused, but nothing is revoked); the address is not compared, because Claude refreshes from a pool of addresses. |
| **blocked by an admin** | Someone clicked **Lock now**. |

The limits are under **Settings → Security → Rate limits per AI connection** ([Security settings](settings.md)).

Short sign-ins make a stolen token less useful too: an OAuth access token is valid for 15 minutes, a refresh token for
7 days without use and 30 days at most. A personal API token is valid for 30 days at most (tokens from before
v0.34 got an end date 30 days after the update), and creating one needs an approver passkey.

## Lifting a lock

A lock is a signal. Find out what happened before you open the connection again:

1. Look in **AI gateway → Sessions & audit** at the last calls of that connection, and in **Settings → Audit log** for
   the lock itself (`security.token_locked`, `security.honeytoken`, `oauth.refresh_reuse`).
2. Was it you (a big job that hit a limit, a rejection by mistake)? Click **Unlock…** and confirm with your passkey.
   That lifts the lock.
3. Can't you explain it, or did it touch a decoy or show a suspected stolen sign-in? Don't unlock. Remove the
   connection under **AI gateway → Connected AI**, secure the account of that AI app (password, two-factor, sessions),
   and connect it again (open the registration under **Settings → Security**). If in doubt, switch the
   [kill switch](kill-switch.md) on first.
