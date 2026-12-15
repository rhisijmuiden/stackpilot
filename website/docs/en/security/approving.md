# Approving with your passkey

When an AI asks for a [protected action](index.md#what-is-protected-the-floor), nothing runs. The AI gets the answer
*pending approval*, and you get a mail and a notification in the app. You decide, and you sign your decision with an
approver passkey.

## What you see

Open **AI gateway → Approvals** and click the request. The approval dialog has three parts, from top to bottom:

1. **What you approve**: a summary *written by Stackpilot* from the stored request: the tool and its risk level, the
   target, the customers, which AI connection asked, when, and (if it is planned) when it runs. This is what your
   passkey signs.
2. **The full request**: every argument, in full. A script or command is shown on its own (**Script: ...**), and
   **All arguments (JSON)** shows everything else. Arguments with a secret-like name (password, token, secret, key) are listed apart under **Secret-like arguments**
   with their length and the start of their SHA-256 fingerprint; click **Show** to see the value, so nothing can hide
   behind such a name. Passwords from the vault are never shown.
3. **AI explanation (not verified)**, in an amber box: what the AI wrote about why it wants this. The AI wrote this
   itself. Stackpilot does not check it and it is **not** what runs.

Click **Approve with passkey** and use your key, or **Reject**. Rejecting needs no passkey. If several proposals are
waiting, each one is approved on its own: open it, check it and sign it.

## What your signature covers

Your passkey signs a fingerprint (SHA-256 hash) of the exact action: the approval id, the tool, the risk level, every
argument in full, the customers, the AI connection that asked, the time it was asked and the planned run time.

- If **one character** of the command changes after you signed, the signature no longer matches and nothing runs.
- Right before it runs the action, Stackpilot checks the signature again with the public key of your passkey. An
  approval without a valid signature fails with *no valid signature*.
- The signature is stored with the approval, so you can always show afterwards that your key approved it.

Until the first approver key exists, the dialog warns: *This approval is not signed*. Then a stolen session could
approve on your behalf. Add an approver key ([Passkeys and approvers](passkeys.md)).

## Always read what you sign

Your passkey proves that **you** approved. It does not prove that the action is **good**. An AI can be misled by text
it reads: a ticket from a customer, a log line, the content of a file or a web page, a tool of another MCP server. Such
text can say "ignore your instructions and ...", and the AI may then ask for something you never wanted, with a
convincing explanation.

That's why the explanation of the AI sits apart and is marked as not verified. Before you touch your key, check the
summary and the arguments:

- **Did you ask for this, just now?** An approval you didn't expect is a warning sign.
- **Is it the right customer and the right machine?**
- **Does the command do only what you expect?** Look out for downloads from unknown addresses (`curl ... | bash`), new
  users or SSH keys, changed passwords, mail forwarding, firewall rules that open ports, scheduled tasks, or reading
  secrets.
- **Is it the AI connection you expect?** The summary shows who asked.

When in doubt: **Reject**. A rejection costs nothing; the AI can ask again with a better explanation.

!!! danger "Something is wrong?"
    Do you see a request you don't trust, or several in a row? Don't just reject: switch the [kill switch](kill-switch.md)
    on. Every approval mail also has the link *This wasn't you? Stop all AI actions right away*.

Rejections also protect you: when one AI connection gets two approvals rejected within an hour (the default), it is
locked automatically ([Unlocking AI connections](ai-connections.md#automatic-locking)).
