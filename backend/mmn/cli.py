"""Command line tool: ``mmn <command>``."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import secrets
import sys
from pathlib import Path


def _alembic_cfg():
    from alembic.config import Config

    here = Path(__file__).resolve().parent
    cfg = Config()
    cfg.set_main_option("script_location", str(here / "migrations"))
    return cfg


def migrate(_: argparse.Namespace) -> int:
    from alembic import command

    command.upgrade(_alembic_cfg(), "head")
    return 0


def agent_tls(_: argparse.Namespace) -> int:
    """Write the certificates of the agent endpoint, so Nginx can be configured right away."""
    from mmn.db import dispose_engine, sessionmaker
    from mmn.services.agent_ca import ensure_tls_files

    async def run() -> bool:
        async with sessionmaker()() as db:
            changed = await ensure_tls_files(db)
            await db.commit()
        await dispose_engine()
        return changed

    print("written" if asyncio.run(run()) else "unchanged")
    return 0


def setup_token(args: argparse.Namespace) -> int:
    from mmn.config import get_settings

    f = get_settings().data_dir / "setup-token"
    if f.exists() and not args.new:
        print(f.read_text().strip())
        return 0
    f.parent.mkdir(parents=True, exist_ok=True)
    tok = "-".join(secrets.token_hex(3) for _ in range(4))
    f.write_text(tok + "\n")
    f.chmod(0o600)
    print(tok)
    return 0


def create_admin(args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from mmn.db import dispose_engine, sessionmaker
    from mmn.models import Role, User
    from mmn.security import MIN_PASSWORD_LENGTH, hash_password

    password = args.password or getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"password must be at least {MIN_PASSWORD_LENGTH} characters", file=sys.stderr)
        return 1

    async def run() -> int:
        async with sessionmaker()() as db:
            existing = (await db.execute(select(User).where(User.username == args.username.lower()))).scalar_one_or_none()
            if existing:
                existing.password_hash = hash_password(password)
                existing.role = Role.admin
                existing.is_active = True
                print(f"updated {existing.username}")
            else:
                db.add(User(username=args.username.lower(), email=args.email, role=Role.admin,
                            password_hash=hash_password(password)))
                print(f"created {args.username.lower()}")
            await db.commit()
        await dispose_engine()
        return 0

    return asyncio.run(run())


def backup(args: argparse.Namespace) -> int:
    from mmn.db import dispose_engine, sessionmaker
    from mmn.models import BackupRun
    from mmn.services.backup.engine import run_backup

    async def run() -> int:
        run_id = await run_backup(args.target, args.kind, trigger="cli")
        async with sessionmaker()() as db:
            r = await db.get(BackupRun, run_id)
            print(f"{r.kind} backup {r.status}: {r.backup_id or ''} {r.error or ''}".strip())
            ok = r.status == "success"
        await dispose_engine()
        return 0 if ok else 1

    return asyncio.run(run())


def restore(args: argparse.Namespace) -> int:
    from mmn.db import dispose_engine
    from mmn.services.backup.engine import restore_backup

    async def run() -> int:
        res = await restore_backup(args.target, args.backup_id, username="cli", source="cli")
        print(f"restored {res['restored']} (chain: {', '.join(res['chain'])})")
        await dispose_engine()
        return 0

    return asyncio.run(run())


def security(args: argparse.Namespace) -> int:
    """``mmn security ...``: the way back for the owner, as root on the server (security phase 1)."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from mmn.db import dispose_engine, sessionmaker
    from mmn.models import ApiToken, User
    from mmn.services import passkeys
    from mmn.services.audit import audit
    from mmn.services.settings_store import get_setting, set_setting

    async def user_of(db, name: str) -> User | None:
        u = (await db.execute(select(User).where(User.username == name.lower()))).scalar_one_or_none()
        if u is None:
            print(f"no user {name}", file=sys.stderr)
        return u

    async def run() -> int:
        from mmn.services.floor import kill_switch_on, strict_mode

        async with sessionmaker()() as db:
            act = args.action
            if act == "status":
                cfg = await get_setting(db, "security")
                ks = passkeys.kill_switch_out(cfg)
                print(f"strict mode:        {'yes' if await strict_mode(db) else 'no'}")
                print(f"approver passkeys:  {await passkeys.approver_count(db)}")
                print(f"passkeys required:  {'yes' if cfg.get('passkeys_required_for_admins') else 'no'} (admins)")
                print(f"hardware approvers: {'only' if cfg.get('hardware_approvers_only') else 'any passkey'}")
                print(f"kill switch:        {'ON' if ks['on'] else 'off'}"
                      + (f" by {ks['by']} at {ks['at']}" if ks["on"] else "")
                      + (f", goes off at {ks['resume_at']}" if ks["resume_at"] else ""))
                print(f"registration open:  {cfg.get('registration_open_until') or 'no'}")
            elif act == "list-passkeys":
                u = await user_of(db, args.arg)
                if u is None:
                    return 1
                for c in await passkeys.credentials_of(db, u.id):
                    used = f"{c.last_used_at:%Y-%m-%d %H:%M}" if c.last_used_at else "never"
                    print(f"{c.id}  {c.name:<30} {'approver' if c.is_approver else '-':<9} "
                          f"{'synced' if c.backup_eligible else 'device-bound':<13} "
                          f"created {c.created_at:%Y-%m-%d}  last used {used}")
                print(f"recovery codes left: {await passkeys.recovery_codes_left(db, u.id)}")
            elif act == "reset-passkeys":
                u = await user_of(db, args.arg)
                if u is None:
                    return 1
                n = await passkeys.reset_user(db, u.id)
                await audit(db, "security.passkeys_reset", source="cli", target=u.username, passkeys=n)
                await passkeys.alert(db, "passkeys_reset", username=u.username)
                print(f"deleted {n} passkey(s) and the recovery codes of {u.username}; signed out everywhere. "
                      "They enroll a new passkey at the next sign-in.")
            elif act == "recovery-codes":
                u = await user_of(db, args.arg)
                if u is None:
                    return 1
                for c in await passkeys.generate_recovery_codes(db, u.id):
                    print(c)
                await audit(db, "security.recovery_codes", source="cli", target=u.username)
            elif act == "kill-switch":
                if args.arg == "on":
                    await kill_switch_on(db, "cli", "turned on on the server")
                    await set_setting(db, "security", {"kill_switch_resume_at": None})
                    await set_setting(db, "ai_gateway", {"paused": True, "pause_reads": True,
                                                         "pause_note": "kill switch (server)", "paused_by": "cli",
                                                         "paused_at": datetime.now(UTC).isoformat()})
                elif args.arg == "off":
                    await passkeys.switch_off(db)
                else:
                    print("kill-switch on|off", file=sys.stderr)
                    return 2
                await audit(db, f"security.kill_switch.{args.arg}", source="cli")
                await passkeys.alert(db, f"killswitch.cli_{args.arg}")
                print(f"kill switch {args.arg}")
            elif act == "unlock-ai":
                hours = int(args.arg or 4)
                until = datetime.now(UTC) + timedelta(hours=max(1, min(hours, 24)))
                toks = list((await db.execute(select(ApiToken).where(ApiToken.revoked.is_(False)))).scalars())
                for t in toks:
                    t.unlocked_until, t.locked_reason, t.locked_at = until, None, None
                await audit(db, "security.ai.unlock", source="cli", hours=hours, count=len(toks))
                await passkeys.alert(db, "ai_unlocked_cli", hours=hours)
                print(f"{len(toks)} AI connection(s) unlocked until {until:%Y-%m-%d %H:%M} UTC")
            elif act == "open-registration":
                minutes = max(1, min(int(args.arg or 10), 24 * 60))
                until = datetime.now(UTC) + timedelta(minutes=minutes)
                await set_setting(db, "security", {"registration_open_until": until.isoformat()})
                await audit(db, "security.registration_window", source="cli", minutes=minutes)
                print(f"client registration open until {until:%Y-%m-%d %H:%M} UTC")
            elif act == "require-passkeys":
                if args.arg not in ("on", "off"):
                    print("require-passkeys on|off", file=sys.stderr)
                    return 2
                await set_setting(db, "security", {"passkeys_required_for_admins": args.arg == "on"})
                await audit(db, "security.passkeys_required", source="cli", on=args.arg == "on")
                print(f"passkeys required for admins: {args.arg}")
            await db.commit()
        await dispose_engine()
        return 0

    if args.action in ("list-passkeys", "reset-passkeys", "recovery-codes", "kill-switch", "require-passkeys") \
            and not args.arg:
        print(f"mmn security {args.action} needs an argument", file=sys.stderr)
        return 2
    return asyncio.run(run())


def serve(_: argparse.Namespace) -> int:
    import uvicorn

    from mmn.config import get_settings

    s = get_settings()
    uvicorn.run("mmn.main:app", host=s.listen_host, port=s.listen_port, proxy_headers=True,
                forwarded_allow_ips="127.0.0.1,::1", log_level=s.log_level, ws="websockets-sansio")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="mmn", description="Stackpilot")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="upgrade the database schema").set_defaults(fn=migrate)
    sub.add_parser("serve", help="run the web app").set_defaults(fn=serve)
    sub.add_parser("agent-tls", help="write the agent endpoint certificates for Nginx").set_defaults(fn=agent_tls)
    st = sub.add_parser("setup-token", help="show (or create) the one-time setup token")
    st.add_argument("--new", action="store_true")
    st.set_defaults(fn=setup_token)
    ca = sub.add_parser("create-admin", help="create an admin or reset its password")
    ca.add_argument("username")
    ca.add_argument("--email")
    ca.add_argument("--password")
    ca.set_defaults(fn=create_admin)
    b = sub.add_parser("backup", help="run a backup now")
    b.add_argument("target", help="target id")
    b.add_argument("--kind", default="auto", choices=["auto", "full", "incremental"])
    b.set_defaults(fn=backup)
    r = sub.add_parser("restore", help="restore a backup from a remote target")
    r.add_argument("target")
    r.add_argument("backup_id")
    r.set_defaults(fn=restore)
    sec = sub.add_parser("security", help="passkeys and the kill switch (the way back, as root on the server)")
    sec.add_argument("action", choices=["status", "list-passkeys", "reset-passkeys", "recovery-codes", "kill-switch",
                                        "unlock-ai", "open-registration", "require-passkeys"])
    sec.add_argument("arg", nargs="?", help="user name, on|off, hours or minutes")
    sec.set_defaults(fn=security)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
