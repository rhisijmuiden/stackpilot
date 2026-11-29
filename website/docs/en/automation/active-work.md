# Active work

**Today → Active work** shows in one list everything that is running, waiting or planned, per customer. Every row
reads as **[Customer] - Task**, with a status, progress where known and a link to the page where the work runs.

## What it shows

Stackpilot gathers this by itself:

- scheduled tasks (their next run in the coming 7 days) and task runs
- runbook runs, with the step they are on and whether they wait for approval or input
- data transfers between machines (Servers → Copy data, or `copy_data` from the AI)
- agent jobs such as package updates or agent updates
- deployments, AI approvals that wait for an admin, changes from the change calendar, automatic recovery,
  the nightly checks and the app's own backups

Finished and failed work stays visible for 24 hours.

## Statuses

| Status | Meaning |
| --- | --- |
| Running | Busy right now |
| Waiting | Waits for someone: an approval, input, a planned time or a person |
| Blocked | Cannot go on until something is solved |
| Planned | Starts later (next run, planned change) |
| Failed / Done | Finished in the last 24 hours |

Filter on *Open*, *Running*, *Waiting*, *Planned*, *Problems* or *All*, on the type of work, and group by
customer. The customer switcher in the top bar limits the page to one customer. The menu badge counts what is
running and what waits for someone.

## Work items

Some work runs over days and outside Stackpilot, such as replacing disks in steps or a mail migration. Add it with
**New work item**: customer, title, kind, status, progress (or steps that count it), next step, what it waits
for and a due date. Every status change and every log entry is kept with name and time.

## Through the AI

- `list_active_work`: the same overview, filtered by customer, status or type.
- `save_work_item` (scope **work**): create or update a work item, e.g. "set the Plex migration to waiting, we
  are waiting for the disk".
