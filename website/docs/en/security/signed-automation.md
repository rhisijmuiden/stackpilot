# Signed automation

Some things in Stackpilot run later, by themselves, without anyone watching: scheduled tasks, deployments, runbooks
and automatic recovery. If an AI could create or change them, it could plant a command that runs tonight. That's why
these are **signed**: a person approves the content once with a passkey, and Stackpilot only runs it while the content
is exactly what was signed.

## What is signed

| What | The signature covers |
| --- | --- |
| **Scheduled tasks** with a custom command | The kind, the targets, the command (Linux and Windows) and where it runs |
| **Deployments** | Repository, node, container, path, branches, setup and deploy commands, service and *auto deploy* |
| **Runbooks** | All steps, as written. A protected step that takes a value when the run starts (`{{params.x}}`, the customer, the result of an earlier step) still asks for an approval each time: those values were never signed |
| **Automatic recovery rules** | Trigger, match, the runbook, its parameters and the customer |

Scheduled tasks of the built-in kinds (updates, backups, checks) have no command of their own and need no signature.

## How it gets signed

- **In the app**: when you save one of these, Stackpilot asks you to **Confirm with your passkey**. With an
  **approver** passkey that signs it in your name. With another passkey (for example a synced phone passkey that is
  not an approver) the change is saved, but it stays **Not signed — an approver must save it**: it does not run
  unattended until an admin saves it with an approver passkey. Before the first approver key exists, any save signs.
- **Through the AI**: `save_scheduled_task`, `save_deployment`, `save_runbook` and `save_remediation_rule` are
  [protected actions](index.md#what-is-protected-the-floor). When you approve one with your passkey, the saved content
  is signed after it ran.

## After a change: sign again

Every change to the content makes the signature invalid. Then:

- a scheduled task or deployment does **not** run. The run is marked failed with *changed since it was signed; sign
  it again*;
- `run_deployment` and `run_scheduled_task` by the AI need a signed approval every time;
- steps of a runbook that are protected need an approval each, also when automatic recovery starts the runbook.

To sign again: open the item, check what it does, and save it. Confirm with an approver passkey.

## Run now

Starting one of these by hand runs code right away, so it needs a fresh confirmation with an **approver** passkey too:
**Run now** of a scheduled task with a custom command or Proxmox maintenance, running a deployment, and starting a
runbook. Scheduled tasks of the built-in kinds start without one.

!!! info "Deployments and GitHub"
    The signature covers the deployment settings and commands, not the code in the repository. With *auto deploy* on,
    a push to the branch still deploys the new code. Protect your GitHub account well (two-factor, passkey) and only
    switch on auto deploy for repositories you trust.

## After the update: check what exists

Scheduled tasks, deployments, runbooks and recovery rules that existed before the update were marked as signed
automatically (signed by *migration*), so nothing stopped working. But nobody has really looked at them with this
in mind. Go through them once:

1. **Automation → Scheduled tasks**: every task with a custom command.
2. **Automation → Software & rollout → Deployments**: every deployment, especially the deploy and setup commands.
3. **Automation → Runbooks**: the steps of every runbook.
4. **Automation → Automatic recovery**: every rule.

Don't recognise something, or does a command do more than you expect? Delete it. Is it right? Save it once and confirm
with your approver passkey, so it is signed in your name.
