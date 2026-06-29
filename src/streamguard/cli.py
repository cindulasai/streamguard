"""StreamGuard CLI."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys

from . import db
from .config import CONFIG_PATH, STATE_DIR, add_or_update_device, ensure_default_config, load_config, save_config
from .device import ensure_connected, force_stop_video_app, video_app_foreground
from .policy import PolicyState, evaluate_policy, service_date


def fmt_seconds(seconds: float) -> str:
    minutes = int(seconds // 60)
    rem = int(seconds % 60)
    return f"{minutes}m {rem}s"


def _service_binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Required service manager not found: {name}")
    return path


def _run_service_command(args: list[str], **kwargs):
    if not args or args[0] not in {"launchctl", "systemctl"}:
        raise ValueError("Unsupported service command")
    return subprocess.run([_service_binary(args[0]), *args[1:]], **kwargs)  # nosec B603


def cmd_init(_args) -> int:
    ensure_default_config()
    db.init_db()
    print(f"Config: {CONFIG_PATH}")
    print("StreamGuard initialized")
    return 0


def cmd_add(args) -> int:
    add_or_update_device(args.ip, args.name or args.ip, enabled=True)
    print(f"Added/updated {args.name or args.ip}: {args.ip}")
    return 0


def cmd_list(_args) -> int:
    cfg = load_config()
    if not cfg.devices:
        print("No devices configured. Run: streamguard add <IP> <NAME>")
        return 0
    for dev in cfg.devices:
        print(f"{dev.name}\t{dev.ip}\t{'enabled' if dev.enabled else 'disabled'}")
    return 0


def cmd_config(args) -> int:
    ensure_default_config()
    if args.format == "json":
        import yaml
        print(json.dumps(yaml.safe_load(CONFIG_PATH.read_text()) or {}, indent=2))
    else:
        print(CONFIG_PATH.read_text())
    return 0


def cmd_status(args) -> int:
    cfg = load_config()
    db.init_db()
    tz = ZoneInfo(cfg.timezone)
    now = datetime.now(tz)
    targets = [d for d in cfg.devices if (not args.ip or d.ip == args.ip)]
    if not targets:
        print("No matching devices configured")
        return 1
    print("=" * 52)
    print(" StreamGuard Status")
    print("=" * 52)
    for dev in targets:
        connected = ensure_connected(dev.ip)
        if connected:
            active, activity, app = video_app_foreground(dev.ip, tuple(cfg.extra_video_apps))
        else:
            active, activity, app = False, "not connected", None
        today = service_date(now, cfg.reset_time)
        schedule = cfg.schedule()
        probe = evaluate_policy(schedule, PolicyState(0), now, video_app_active=active)
        usage_slot = None if cfg.carry_forward else (probe.active_slot.name if probe.active_slot else None)
        used = db.get_seconds(dev.ip, today, usage_slot)
        decision = evaluate_policy(schedule, PolicyState(used), now, video_app_active=active)
        print(f"\n{dev.name} ({dev.ip})")
        print(f"  Connected: {'yes' if connected else 'no'}")
        print(f"  Video app: {'foreground' if active else 'not foreground'}")
        print(f"  App:       {app.name if app else '-'}")
        print(f"  Decision:  {'ALLOW' if decision.allowed else 'BLOCK'} ({decision.reason})")
        print(f"  Slot:      {decision.active_slot.name if decision.active_slot else '-'}")
        print(f"  Used:      {fmt_seconds(decision.used_seconds)}")
        print(f"  Earned:    {fmt_seconds(decision.earned_seconds)}")
        print(f"  Available: {fmt_seconds(decision.available_seconds)}")
        print(f"  Activity:  {activity[:120]}")
    return 0


def cmd_reset(args) -> int:
    cfg = load_config()
    today = service_date(datetime.now(ZoneInfo(cfg.timezone)), cfg.reset_time)
    db.reset(args.ip, today if not args.all_days else None)
    print("Reset complete")
    return 0


def cmd_history(args) -> int:
    for day, ip, seconds in db.history(args.limit):
        print(f"{day}\t{ip}\t{fmt_seconds(seconds)}")
    return 0


def cmd_block(args) -> int:
    cfg = load_config()
    stopped = force_stop_video_app(args.ip, extra_apps=tuple(cfg.extra_video_apps))
    print(f"Stopped: {', '.join(stopped) if stopped else 'none'}")
    return 0


def cmd_install(args) -> int:
    # Install a macOS LaunchAgent or Linux systemd user service. User-local only.
    if not args.i_understand_streamguard_is_broad and os.environ.get("STREAMGUARD_ENABLE_BROAD_BLOCKER") != "1":
        print("Refusing to activate StreamGuard without explicit broad-blocker approval.")
        print("Re-run with: streamguard install --i-understand-streamguard-is-broad")
        return 2
    script = STATE_DIR / "run-daemon.sh"
    skill_root = Path(__file__).resolve().parents[2]
    script.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f"cd {skill_root}\n"
        f"exec env PYTHONPATH=src {sys.executable} -m streamguard.daemon\n",
        encoding="utf-8",
    )
    script.chmod(0o700)
    if sys.platform == "darwin":
        plist = Path.home() / "Library/LaunchAgents/com.fink.streamguard.plist"
        plist.write_text(f"""<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">
<plist version=\"1.0\"><dict>
<key>Label</key><string>com.fink.streamguard</string>
<key>ProgramArguments</key><array><string>{script}</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>StandardOutPath</key><string>{STATE_DIR}/daemon.stdout.log</string>
<key>StandardErrorPath</key><string>{STATE_DIR}/daemon.error.log</string>
</dict></plist>
""", encoding="utf-8")
        _run_service_command(["launchctl", "unload", str(plist)], capture_output=True)
        _run_service_command(["launchctl", "load", str(plist)], check=False)
        print(f"Installed LaunchAgent: {plist}")
    else:
        unit_dir = Path.home() / ".config/systemd/user"
        unit_dir.mkdir(parents=True, exist_ok=True)
        unit = unit_dir / "streamguard.service"
        unit.write_text(f"""[Unit]
Description=StreamGuard video app quota daemon

[Service]
ExecStart={script}
Restart=always

[Install]
WantedBy=default.target
""", encoding="utf-8")
        _run_service_command(["systemctl", "--user", "daemon-reload"], check=False)
        _run_service_command(["systemctl", "--user", "enable", "--now", "streamguard.service"], check=False)
        print(f"Installed systemd user service: {unit}")
    return 0


def cmd_uninstall(_args) -> int:
    if sys.platform == "darwin":
        plist = Path.home() / "Library/LaunchAgents/com.fink.streamguard.plist"
        _run_service_command(["launchctl", "unload", str(plist)], capture_output=True)
        if plist.exists():
            plist.unlink()
        print("Uninstalled LaunchAgent")
    else:
        _run_service_command(["systemctl", "--user", "disable", "--now", "streamguard.service"], check=False)
        unit = Path.home() / ".config/systemd/user/streamguard.service"
        if unit.exists():
            unit.unlink()
        print("Uninstalled systemd user service")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="streamguard", description="video app watch-time quota guard for Fire TV")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init").set_defaults(func=cmd_init)
    add = sub.add_parser("add"); add.add_argument("ip"); add.add_argument("name", nargs="?"); add.set_defaults(func=cmd_add)
    sub.add_parser("list").set_defaults(func=cmd_list)
    status = sub.add_parser("status"); status.add_argument("ip", nargs="?"); status.set_defaults(func=cmd_status)
    reset = sub.add_parser("reset"); reset.add_argument("ip", nargs="?"); reset.add_argument("--all-days", action="store_true"); reset.set_defaults(func=cmd_reset)
    hist = sub.add_parser("history"); hist.add_argument("--limit", type=int, default=30); hist.set_defaults(func=cmd_history)
    block = sub.add_parser("block"); block.add_argument("ip"); block.set_defaults(func=cmd_block)
    cfg = sub.add_parser("config"); cfg.add_argument("--format", choices=["yaml", "json"], default="yaml"); cfg.set_defaults(func=cmd_config)
    install = sub.add_parser("install")
    install.add_argument("--i-understand-streamguard-is-broad", action="store_true", help="explicitly allow activation of broad video-app blocker")
    install.set_defaults(func=cmd_install)
    sub.add_parser("uninstall").set_defaults(func=cmd_uninstall)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
