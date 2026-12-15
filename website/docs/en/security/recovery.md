# Recovery when you're locked out

Lost your passkey? Broken phone, YubiKey gone? There are three ways back, from easy to last resort.

## 1. Use your spare key

This is why you register two approver keys. Sign in with the spare, then under **My account → Passkeys** remove the lost
key and add a new one (**Add passkey**, tick **Also use as approver**).

## 2. Sign in with a recovery code

1. On the sign-in page click **Use a recovery code**.
2. Enter your user name, your password and one of your recovery codes, and click **Sign in with recovery code**.
3. You land on **Secure your account**: add a new passkey first. Nothing else works until you have.
4. Afterwards, under **My account → Passkeys**, remove the lost key and make new recovery codes.

Each code works once. Every admin gets a mail that a recovery code was used, with the address it came from. Wasn't it
you? Switch the [kill switch](kill-switch.md) on and reset the passkeys on the server (below).

!!! note "Lost every approver key?"
    A recovery code gets you in, but a new key can only become an approver when an approver key you have confirms it.
    If you lost all your approver keys, use `reset-passkeys` on the server (below). After that your next passkey becomes
    an approver again. Until you add it, approvals are not signed: do it right away.

## 3. The command line on the server

Whoever has root on the Stackpilot server can always get back in. That is on purpose: the server is the one place an
AI can't reach. Sign in to the server (SSH or the Proxmox console of the container) and run the commands with `sudo`:

```bash
sudo mmn-ctl security <command> [argument]
```

`mmn-ctl` runs the `mmn` program as the Stackpilot user with the right settings. Every command is written to the audit
log, and most also send a mail to the admins.

| Command | What it does |
| --- | --- |
| `status` | Shows whether strict mode is on, the number of approver keys, whether passkeys are required, the hardware-only setting, the kill switch and the registration window. |
| `list-passkeys <user>` | Lists the passkeys of a user (approver or not, synced or device-bound, created, last used) and the recovery codes left. |
| `reset-passkeys <user>` | Deletes **all** passkeys and recovery codes of a user and signs that user out everywhere. At the next sign-in they enroll a new passkey. |
| `recovery-codes <user>` | Prints 10 new recovery codes for a user. The old ones stop working. |
| `kill-switch on` | Switches the kill switch on. |
| `kill-switch off` | Switches the kill switch off **at once**, without a passkey or waiting time. |
| `unlock-ai [hours]` | Unlocks **every** AI connection and lifts their locks, for 4 hours by default (1 to 24). For emergencies only. |
| `open-registration [minutes]` | Opens the registration of new AI apps, for 10 minutes by default. |
| `require-passkeys on\|off` | Whether admins must have a passkey. Leave it **on**. |

Examples:

```bash
# What is the state?
sudo mmn-ctl security status

# Which passkeys does the user admin have?
sudo mmn-ctl security list-passkeys admin

# All keys lost: start again with a new passkey
sudo mmn-ctl security reset-passkeys admin

# New recovery codes (store them right away)
sudo mmn-ctl security recovery-codes admin

# Stop all AI from the server, and later switch it off again
sudo mmn-ctl security kill-switch on
sudo mmn-ctl security kill-switch off

# Unlock all AI connections for 2 hours
sudo mmn-ctl security unlock-ai 2

# Open the registration of a new AI app for 15 minutes
sudo mmn-ctl security open-registration 15
```

!!! warning "Protect the server itself"
    Because root on the server can reset everything, guard that access well: SSH with keys only, no password login,
    and access to the Proxmox host and its console only for you.
