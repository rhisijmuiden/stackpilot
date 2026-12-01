# Finding your way

## The top bar

The dark bar at the top is always there:

- **Customer switcher.** Pick a customer and the whole app shows only that customer: every list, page and count. The
  switcher and the menu take the customer's colour, so you always see which customer you are working in. Each customer
  in the list shows its machines, whether UniFi is linked and what needs attention.
- **Search** (++ctrl+k++ or ++cmd+k++). Type part of a page, customer or machine name and jump straight there.
- **Action needed.** Everything that waits for you in one list: AI actions waiting for approval, tickets without a
  reply, runbooks waiting for input, uptime checks that are down, certificates that expire, VPN tunnels that are down,
  firewall changes to review, Microsoft 365 risks, warnings in the change calendar and contracts that need attention.
  Click a line to go straight there. When nothing waits, the button says **All quiet**.
- **View as customer** (admins). Opens the customer portal of the picked customer exactly as the customer sees it,
  read-only.
- **Version number.** Opens **Info & updates**.
- **Account menu.** Language, light or dark mode, **Layout** (Compact or Comfortable) and sign out.

## The menu on the left

The menu has two parts: a narrow rail with the **areas**, and next to it a panel with the **pages** of the area you are
in. You always see where you are, also on a small screen.

| Area | Pages |
| --- | --- |
| **Today** | Command center, Active work, Morning summary, Tickets |
| **Customers** | The picked customer (customer overview), All customers |
| **Infra** (Infrastructure) | Proxmox, Servers, Workstations, Network (UniFi), Microsoft 365 |
| **Ops** (Operations) | Backups, Updates & patches, Monitoring (with Uptime & SLA), Security (certificates, firewall, VPN), Changes |
| **Auto** (Automation) | Runbooks, Scheduled tasks, Automatic recovery, Software & rollout (Repositories, Deployments) |
| **AI** (AI gateway) | Approvals, Connected AI (connections, API tokens, MCP hub), Policies & tools, Sessions & audit |
| **Knowledge** | Documentation, Password vault, Costs & licences |
| **Settings** (bottom) | General, Users, Integrations, Mail server, Notifications, App backups, Customer portal, Web server & proxy, Audit log, My account |
| **Help** (bottom) | The in-app help |

- A page with parts (such as Proxmox or Servers) shows those parts underneath as soon as you are on it.
- Clicking an area takes you back to the page you last used there.
- Collapse the panel with the **«** button or the <kbd>[</kbd> key. Only the rail stays and the content gets more
  room. Click an area or press <kbd>[</kbd> again to bring it back. Stackpilot remembers the choice.
- Numbers on the rail add up what waits for you in that area.
- Every page has a **breadcrumb** at the top (for example *Infrastructure › Servers › Log search*).

### Per customer, only what is set up

When you work in a customer, the menu hides the pages that would show nothing there: Proxmox, Servers, Workstations,
Network (UniFi), Microsoft 365, Updates & patches and Software & rollout only appear once the customer has something
of it. The bottom of the panel then shows a link such as **Connect Workstations**, which opens the customer overview.
Under **Not connected yet** it has one button per part to set it up. Pick **All customers** to see everything again.

### Compact or Comfortable

The default layout is **Compact**: smaller headings, less white space and lower table rows, so much more fits on a
laptop screen. If you prefer more room, pick **Comfortable** under **Layout** in the account menu. The choice applies
to the browser you make it in.

## The command center

![Command center](../assets/images/command-center.png)

The start page shows what waits for you, what the AI did in the last 24 hours, the live AI activity, the MCP address
with a copy button, the current guardrails and the health of every customer. The red button **Pause all AI
actions** is the kill switch.

## The in-app help

**Help & guides** has:

- **Connect Claude, ChatGPT or Copilot**: the steps per AI app, with the MCP address of *your* install filled in.
- **What the MCP can do**: every tool group, with the scope it needs.
- **Connect a Proxmox node**: the agent install in a few steps.
- Short explanations of backups, updates, Zoraxy and security.

This site goes deeper and covers every part of the app.
