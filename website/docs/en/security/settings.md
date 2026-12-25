# Security settings

**Settings → Security** holds the settings that make the protection stronger or weaker. That's why only an admin with
an **approver** passkey can change them: click **Save with passkey** at the top and confirm. An AI or a stolen session
can't change anything here.

## Approver keys

Shows whether signatures are required (**Signatures required**, or **Not signed yet** while no approver key exists),
how many approver keys there are, and a link **Manage keys** to your passkeys.

**Only hardware keys as approver** refuses synced passkeys (iCloud, Google, password managers) for approvals. Register
two hardware keys first, then switch this on. See [Passkeys and approvers](passkeys.md#advice-two-yubikeys).

## MCP networks

The MCP endpoint (`/mcp`, where your AI connects) only answers from the networks in this list. A request from another
address gets `403` before Stackpilot even looks at its token, and is written to the audit log (`mcp.ip_refused`).
**An empty list means: from everywhere.**

Click **Anthropic + private networks** to add:

| Network | What it is |
| --- | --- |
| `160.79.104.0/21` | Outgoing addresses published by Anthropic (where Claude's calls to your server come from) |
| `153.61.208.0/20` | Outgoing addresses published by Anthropic |
| `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` | Private networks (your own LAN, VPN) |
| `127.0.0.0/8`, `::1/128` | The server itself |

Anthropic publishes its addresses at
[platform.claude.com/docs/en/api/ip-addresses](https://platform.claude.com/docs/en/api/ip-addresses). They can change:
check that page now and then and update the list.

Add your own networks too if you use Claude Code, VS Code or scripts from another place (your office's public IP
address, for example). For ChatGPT or another AI app, add the addresses that vendor publishes.

!!! danger "Never the only protection"
    Network binding only stops a **stolen token** that is used from somewhere else, such as a random server on the
    internet. It does **not** stop someone who took over your Claude account: that person comes from exactly the same
    Anthropic addresses as you, together with every other Claude user. Network binding is an extra layer on top of
    passkeys, locked connections and signed approvals, never a replacement.

When Stackpilot runs behind a reverse proxy, make sure it sees the real address of the caller: set the trusted proxy
under **Settings → Web server & proxy**. Otherwise every request seems to come from the proxy.

## Trusted AI app hosts

AI apps from these hosts may connect without you opening the registration first. By default: `claude.ai` and
`claude.com`. Only enter the host name. Connections that exist keep working when you change this list.

## New AI connection

Registering a new AI app is **closed** by default, so nobody can quietly add an AI app of their own. Connecting a new
one goes like this:

1. Click **Open registration for 10 min** and confirm with your passkey. The card counts down.
2. Add Stackpilot in the AI app within those 10 minutes (see [Connect your AI](../ai/connect.md)).
3. When the AI app asks for permission in Stackpilot, confirm that with your passkey too (*Connect an AI app*).
4. The registration closes by itself. The new connection is **locked**: unlock it when you want to use it.

## Rate limits per AI connection

A connection that goes over a limit is refused or locked, and you get an alert
([Automatic locking](ai-connections.md#automatic-locking)).

| Setting | Default | Above the limit |
| --- | --- | --- |
| **Reading** | 120 per minute | Calls are refused; 5 refusals in 10 minutes lock the connection |
| **Changes** | 30 per hour | The connection is locked |
| **Vault access** | 3 per hour | The connection is locked |
| **Rejected approvals** | 2 per hour | This many rejections locks the connection |

Approved actions don't count towards the limits.

## Timing

| Setting | Default | |
| --- | --- | --- |
| **Waiting time after resuming** | 10 minutes | After the [kill switch](kill-switch.md), AI only resumes after this time. You can cancel in between. |
| **Unlock for (default)** | 24 hours | How long *Unlock* opens an AI connection. |
| **Unlock for at most** | 24 hours | The longest an AI connection can stay unlocked (24 hours is also the upper limit). |
| **Work session lasts at most** | 1440 minutes | Limit for the [work session](ai-connections.md#work-session-one-passkey-for-the-whole-unlock); never longer than the unlock. |
| **One passkey covers your session for** | 1440 minutes | After an approver passkey, the other protected actions of that login need no new one ([more](ai-connections.md#one-passkey-in-the-app)). 0 = a passkey per action. |

## Keep a passkey per action

Kinds that still ask your passkey every time during a work session: vault, doors, Microsoft 365 accounts, lasting
automation and Stackpilot itself. Nothing is ticked by default: one passkey covers the whole unlock.

## What is not on this page

Whether admins must use a passkey is always on and can't be switched off in the app. Only the command line on the
server can (`mmn-ctl security require-passkeys`, see [Recovery](recovery.md)).
