# Security overview

Stackpilot can run commands on your customers' servers, read the password vault, change firewalls and open doors.
That makes it a valuable target. This section explains how Stackpilot makes sure that **only you** can release a
dangerous action, even when someone else is talking to it through your AI.

## Why: your AI account is not proof that it's you

When Claude, ChatGPT or Copilot talks to Stackpilot, Stackpilot sees a connection with a token. If someone takes over
your AI account, or tricks your AI with hidden instructions in a ticket, a log line or a file, that connection looks
**exactly the same** as when you use it: the same app, the same token, the same network addresses. Stackpilot cannot
tell "you through Claude" apart from "an attacker through your Claude".

So Stackpilot does not try to recognise the AI better. Instead:

- **An AI connection never has enough power to do damage on its own.** Everything dangerous waits for your passkey.
- **AI connections are locked by default.** You unlock them for a few hours with your passkey, when you work with them.
- **A passkey cannot be taken over through your AI account.** It lives on your security key, phone or computer and
  needs your fingerprint or PIN.

A hijacked AI account can then ask, but not do: nothing dangerous happens without your physical key.

## The four rules

These rules are built into the code. No setting, policy, API call, AI tool or admin token can switch them off.

1. **The human decides, always.** A fixed list of protected actions (the *floor*, below) always needs a signed
   approval. A policy can block them, never allow them. Only a new Stackpilot version can change that list, and
   installing a new version needs your passkey too.
2. **An approval is a signature, not a click.** Your passkey signs a fingerprint (hash) of the exact action: the tool,
   every argument, the customers, the AI connection that asked and the time. If one character of the command changes,
   the signature is no longer valid. Stackpilot checks the signature again right before it runs the action.
3. **Stopping is easy, starting again is hard.** Anyone and anything may switch the
   [kill switch](kill-switch.md) on: you, a mail link, even the AI itself. Only you, with your passkey and after a
   waiting time, can switch it off.
4. **The place that does the work checks for itself.** Today the Stackpilot server verifies the signature from the
   stored public key before it runs an approved action; an approval without a valid signature fails. In a later
   phase the agent on the machine checks your signature itself, so that even a fully taken-over Stackpilot server
   cannot run a destructive command.

## What is protected (the floor)

These actions always need an approval signed with an approver passkey, whatever your policies say:

| Area | Actions |
| --- | --- |
| Everything destructive | Every tool with risk level **destructive** (commands, deletes, reboots, restores, ...). During a [work session](ai-connections.md#work-session-one-passkey-for-the-whole-unlock) the whole floor follows your policy. |
| Running code | `run_command`, `run_in_container` (unless a [work session](ai-connections.md#work-session-one-passkey-for-the-whole-unlock) is open), `install_community_script`, `run_scheduled_task` (for tasks with a custom command), `run_deployment` (when the deployment is not signed or changed since) |
| Automation that runs later | `save_scheduled_task`, `save_deployment`, `save_runbook`, `save_remediation_rule` |
| Data | `copy_data`, `restore_files` |
| Password vault | `reveal_credential`, `run_with_credential`, `save_credential` |
| Access to machines | `create_pairing_code`, `update_node_agent` |
| Network and firewall | `add_firewall_rule`, `set_firewall`, `delete_firewall_rule`, `set_guest_access`, `apply_network_changes`, `revert_network_changes` |
| Mail and notifications | `update_mail_settings`, `update_customer_notifications` |
| Stackpilot itself | `install_update`, `set_update_channel` |
| Microsoft 365 and doors | `m365_user_action`, `unlock_door`, `set_door_lock_rule` |
| MCP hub | Every tool of a connected MCP server with a risk level other than *read* |

A call with `dry_run` stays *read*: the AI can always show you first what it would do.

In **AI gateway → Policies & tools → Policies & guardrails** these tools have a lock icon and the label *protected*.
A rule that tries to allow them is dropped when you save.

In the app itself, the same kind of changes ask you to **Confirm with your passkey**: policies, users, tokens and
AI connections, pairing codes, mail settings, app updates, firewall changes, agent updates, scheduled tasks with a
custom command, deployments, runbooks and recovery rules. Your confirmation covers only that one action, with exactly
those details, and expires after two minutes.

!!! info "Sensitive files are refused"
    Besides the floor, the agents and the Stackpilot server refuse to read, copy or restore over sensitive locations:
    Stackpilot's own data and keys, `/etc/shadow`, SSH keys, private keys, Proxmox and agent keys, the Windows
    password databases and browser password stores. The answer is *refused: sensitive path*. No setting can widen
    that list.

## When does it start?

The protection becomes strict as soon as the first **approver key** exists (see
[Passkeys and approvers](passkeys.md)). From then on:

- every approval of a protected action must be signed;
- AI connections are locked until you unlock them;
- nothing in the app can turn that off again. Only the command line on the server can
  ([Recovery when you're locked out](recovery.md)).

Until then a red banner shows on every page: *No approver key yet: approvals are not signed yet.* Add your key right
away.

## In this section

- [Passkeys and approvers](passkeys.md): your first passkey, recovery codes, approver keys and signing in.
- [Approving with your passkey](approving.md): what you see and what you sign.
- [Unlocking AI connections](ai-connections.md): just-in-time access and automatic locking.
- [Kill switch](kill-switch.md): stop all AI at once.
- [Security settings](settings.md): networks, registration of new AI apps and limits.
- [Recovery when you're locked out](recovery.md): recovery codes and the command line on the server.
- [Signed automation](signed-automation.md): scheduled tasks, deployments, runbooks and recovery rules.
