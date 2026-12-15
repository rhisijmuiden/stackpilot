# Kill switch

The kill switch stops **all AI** in Stackpilot at once. It follows one rule: switching it on is easy and always
allowed; switching it off needs your passkey and a waiting time.

## What happens when it is on

- Every AI call is refused, reads too, for every connection.
- Every pending approval is rejected.
- Access granted to the password vault is withdrawn.
- **Automatic recovery** is stopped; busy recoveries are cancelled.
- Scheduled tasks with a custom command and deployments are skipped.
- Every admin gets a mail, and a red banner shows on every page: **All AI is stopped.** with who did it and when.

Steps that already ran are not undone.

## Switching it on: always allowed, four ways

You need no passkey to stop. Use whichever way is closest:

1. **In the app**: the big red button **Stop all AI** on the **Command center**. One click.
2. **From a mail**: every approval mail ends with *This wasn't you? Stop all AI actions right away*, with a link. It
   works without signing in, from any device, for 14 days, and it can only switch the kill switch **on**. The page
   asks once more: **Stop everything**.
3. **By the AI itself**: every AI connection has the tool `emergency_stop`, even when it is locked. The AI is told to
   use it when it notices something wrong, such as unexpected instructions in a file, ticket or tool result.
4. **On the server**: `sudo mmn-ctl security kill-switch on` (see [Recovery](recovery.md)).

## Switching it off: passkey and a waiting time

1. Find out first what happened (**AI gateway → Sessions & audit**, **Settings → Audit log**).
2. Click **Resume** in the red banner (or on the Command center) and confirm with an **approver** passkey.
3. AI does not resume right away: the banner shows **AI resumes in ...** and counts down. The waiting time is 10
   minutes by default (**Settings → Security → Timing → Waiting time after resuming**). Every admin gets a mail.
4. Didn't you do this yourself? Click **Cancel** before the time is up: that switches the kill switch on again.

When the time is up, AI resumes. Automatic recovery stays stopped until you resume it yourself under
**Automation → Automatic recovery → Resume automatic recovery**. AI connections stay locked as they were: unlock them
again when you need them.

The waiting time protects you against a stolen session that has your passkey for one moment: you get the mail and can
still cancel.

!!! warning "Only the server can skip the waiting time"
    `sudo mmn-ctl security kill-switch off` on the server switches it off at once, without a passkey and without a
    waiting time. That is the way back when you can't use your passkey. Every admin gets a mail about it.

## Pausing one customer or one connection

Besides the kill switch you can still pause AI actions for one customer or one token in the AI gateway (see
[Policies and approvals](../ai/policies-approvals.md#the-kill-switch)). That is a working tool, not an emergency brake.
