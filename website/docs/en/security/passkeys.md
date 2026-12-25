# Passkeys and approvers

A **passkey** is a key pair that lives on a device you hold: a security key such as a YubiKey, your phone or your
computer. To use it you touch the key or give your fingerprint, face or PIN. A passkey only works on Stackpilot's own
address, so it cannot be phished, guessed or copied out of your AI account.

Stackpilot uses passkeys for three things:

- **signing in** (instead of, or after, your password);
- **confirming protected changes** in the app (the dialog *Confirm with your passkey*);
- **signing approvals** of AI actions. Only **approver** passkeys can do this.

## Your first passkey

After the update to the version with passkeys, every admin signs in again once. An admin without a passkey then sees
the full-screen page **Secure your account** and cannot do anything else until it's done. It takes three steps:

1. **Passkey**: give the key a name you recognise later (for example *YubiKey keychain*), enter your password once
   and tick **Also use as approver**. Click **Create passkey** and follow your browser: it asks which device to use
   (this computer, your phone or a security key).
2. **Recovery codes**: Stackpilot shows 10 recovery codes, **only once**. Click **Download (.txt)** or **Print**,
   store them somewhere safe away from this computer, and tick **I have stored these codes safely**.
3. **Done**: click **Open Stackpilot**.

The very first approver key of the whole app switches on the strict protection (see the
[overview](index.md#when-does-it-start)).

!!! warning "Passkeys need the right address"
    Passkeys only work on the address Stackpilot is set up for (**Settings → General**, public address, and
    **Settings → Web server & proxy**). Open Stackpilot on that address, not on an IP address, when you add or use a
    passkey. Changing the public address needs an approver passkey, and once an approver key exists it can't be
    left empty.

## Approver keys

An **approver** key can do more than sign in. With it you:

- sign approvals of AI actions;
- unlock AI connections;
- resume AI after the kill switch;
- add another approver key;
- change **Settings → Security** and the *read while locked* option of a connection;
- sign scheduled tasks, deployments, runbooks and recovery rules (see [Signed automation](signed-automation.md));
- change the AI guardrails, create users and API tokens, and change the public address;
- do what can run code or overwrite machines and data: open a console or node shell, run a command on a machine,
  destroy a VM or container, roll back a snapshot, restore a backup (guests, files, backup targets, network
  configuration), copy data between machines, run now (tasks with a command, deployments, runbooks), install a
  community script, and log off or refresh group policy on a workstation.

The other passkeys still sign you in and confirm the remaining protected changes.

Your first key becomes an approver when you tick **Also use as approver**. A later key becomes an approver only when you
confirm that with an approver key you already have. Stackpilot never lets you remove the last approver key.

## Advice: two YubiKeys

We recommend two hardware security keys (for example YubiKeys) as approvers:

- **one for every day**, on your keychain;
- **one as a spare**, in a safe place (a safe or a locked drawer at another address).

Register both under **My account → Passkeys → Add passkey**, each with **Also use as approver** ticked. Then switch on
**Only hardware keys as approver** under **Settings → Security**.

That switch refuses *synced* passkeys (iCloud Keychain, Google Password Manager, password managers) for approvals.
Synced passkeys are convenient, but they are copied to the cloud: whoever takes over that cloud account takes your
passkey too. A hardware key cannot be copied. Synced passkeys still work for signing in.

Stackpilot won't let you switch it on while every approver key you have is synced, because then nobody could approve
anything any more. In the list of passkeys each key has a badge **Hardware** or **Synced**, and approvers have the
badge **Approver**.

A phone passkey is fine to start with. Switch to two hardware keys as soon as you can.

## Managing your passkeys

Under **My account → Passkeys** you see every passkey with its name, badges, when it was added and when it was last
used.

- **Add passkey**: asks you to confirm with a passkey you already have.
- **Remove**: also asks for your passkey. You can't sign in with the removed key afterwards.

Every admin gets a mail when a passkey is added or removed, also for someone's very first passkey (and it says
when the new key is an approver). Didn't you do it? Switch the
[kill switch](kill-switch.md) on.

## Recovery codes

Recovery codes are for when you lose your passkeys. You get 10; each code works once.

Under **My account → Passkeys → Recovery codes** you see how many are left (*Almost used up* when you're low).
**Make new codes** gives you 10 new ones after you confirm with your passkey; the old ones stop working right away.
Store them like a spare house key: in your password manager or on paper in a safe place. Stackpilot only keeps a
fingerprint of them and can't show them again.

How to sign in with one: see [Recovery when you're locked out](recovery.md).

## Signing in with a passkey

On the sign-in page you have two ways:

- Click **Sign in with a passkey** and use your key. No password needed.
- Or enter your user name and password. If you have a passkey, you then see **One more step**: click **Confirm with
  passkey**.

Admin sessions last at most 24 hours and *Keep me signed in* is ignored for admins: you sign in with your key at
least once a day. Signing in with an approver passkey also counts as the [one passkey](ai-connections.md#one-passkey-in-the-app)
for the protected actions of that login.

## Confirming a protected change

When you change something protected in the app, Stackpilot shows **Confirm with your passkey** with what you are about
to confirm. Click **Show the details being signed** to see the exact data, then **Confirm with passkey**. Your
confirmation covers only this one action with exactly these details, and expires after two minutes. If you cancel,
nothing is changed.
