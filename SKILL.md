---
name: streamguard
description: Use when asked to manage, configure, test, start, stop, or troubleshoot StreamGuard, a generic Fire TV streaming/video app quota guard that can block configured video apps outside schedule slots or after daily quota is exhausted.
version: 0.1.0
author: Hermes Agent + community
license: MIT
metadata:
  hermes:
    tags: [fire-tv, adb, streaming, video, parental-controls, smart-home, quotas]
    related_skills: [tubeguard, flixguard, clawshorts, hermes-agent]
---

# StreamGuard

## Overview

StreamGuard is a generic Fire TV streaming/video quota guard. It monitors configured Fire TV devices over ADB, checks the current foreground package, classifies known video apps, counts watch time, and blocks the active video app when the schedule window is closed, quota is exhausted, or hard stop time is reached.

It is separate from:

- **ClawShorts** — YouTube Shorts only.
- **TubeGuard** — all YouTube playback.
- **FlixGuard** — Netflix playback.
- **StreamGuard** — any configured streaming/video app package.

## Current Operational State

StreamGuard is a broad generic blocker and should remain inactive unless the user explicitly asks to activate it. When activation is requested for only one TV, first disable all non-requested devices in `~/.streamguard/config.yaml`, then install with the explicit broad-blocker flag:

```bash
~/.hermes/skills/smart-home/streamguard/scripts/streamguard.sh install --i-understand-streamguard-is-broad
```

Current user preference from live operations: StreamGuard may be active for `tv2` only; keep `tv1` disabled for StreamGuard unless explicitly asked.

## Commands

Primary entry point:

```bash
~/.hermes/skills/smart-home/streamguard/scripts/streamguard.sh <command>
```

Common commands:

| Command | Purpose |
|---|---|
| `init` | Create default config and database |
| `add <IP> <NAME>` | Add or update a Fire TV device |
| `list` | List configured devices |
| `status [IP]` | Show connection, video-app foreground state, app, quota, and allow/block decision |
| `reset [IP]` | Reset today's usage for all devices or one device |
| `history` | Show usage history |
| `block <IP>` | Force-stop configured video apps immediately on one TV |
| `config` | Print YAML config |
| `install` | Install user daemon — requires explicit broad-blocker approval flag (`--i-understand-streamguard-is-broad`) |
| `uninstall` | Remove user daemon |

Activation verification pattern:

```bash
~/.hermes/skills/smart-home/streamguard/scripts/streamguard.sh list
launchctl list | grep -i streamguard || true
pgrep -af 'streamguard.daemon' || true
~/.hermes/skills/smart-home/streamguard/scripts/streamguard.sh status
```

Confirm the daemon log shows only the intended enabled device(s), especially when activating StreamGuard for tv2 but leaving tv1 disabled.

## Default Policy

- Service day resets at `06:00`.
- Hard stop at `22:00`.
- Default slots:
  - `06:00–10:00`, 30 minutes
  - `14:00–16:00`, 30 minutes
  - `19:00–22:00`, 30 minutes
- StreamGuard shares one global per-device streaming quota database with TubeGuard and FlixGuard: `~/.firetv_streaming_quota/streaming_quota.db`.
- `carry_forward: false` is the strict production policy: each window has its own 30-minute quota across all streaming/video apps combined.
- Watching 20 minutes of Netflix plus 10 minutes of YouTube exhausts the current window.
- Unused time does not carry to later windows.
- Next day starts fresh.
- The daemon sends a 5-minute warning, then a polished final message with the exact next watch window before force-stopping the active streaming app.

Config file:

```text
~/.streamguard/config.yaml
```

## Video App Catalog

Built-in catalog includes common streaming/video packages such as YouTube, Netflix, Prime Video, Disney+, Hulu, Max, Plex, Tubi, Peacock, and Paramount+.

Custom packages can be added in config:

```yaml
extra_video_apps:
  - name: Example Video App
    package: com.example.video
```

**Modern Fire OS Prime Video pitfall.** Prime Video no longer ships as `com.amazon.avod` on Fire OS 7+ — it lives inside `com.amazon.firebat` (Amazon's "Live TV / Prime / rentals / channels / Luna" shell). A catalog that only lists `com.amazon.avod` will never match Prime Video on current firmware and quota will not tick. StreamGuard detects firebat as Prime Video only when the recents task carries Prime deep-link markers (`amzn://avod`, `deeplink_prime_video`, pyroscope purchase activity). See `references/prime-video-on-firebat.md` for the full catalog/detection/force-stop pattern, verification recipe, and regression tests.



## Fire TV Guard Security Watchdog

A Hermes cron watchdog monitors guard logs and ADB state every 5 minutes and notifies the user only when suspicious activity appears. Script-only (`no_agent=true`), prints nothing when everything is quiet.

Watchdog script:

```text
~/.hermes/scripts/fire_tv_guard_watchdog.py
```

Cron job:

```text
fire-tv-guard-security-watchdog
```

What it actually alerts on:

- **Per-TV ADB state transitions** (`authorized` ↔ `unauthorized`/`offline`). Cooldown 10 min for the immediate alert so recurring unauthorized states don't spam.
- **Escalation alert** when a TV has been ADB-unauthorized for 10+ minutes: copy explicitly names "Developer Options / 'Revoke USB debugging authorizations'" as the likely cause and tells the user how to re-pair. This is the alert that catches house-member tampering.
- **Recovery alert** when the TV comes back online, with how long it was down (suppressed for blips under 2 min to avoid noise on normal reboots).
- Per-guard connection-failure log pattern (TubeGuard/FlixGuard/StreamGuard spamming `not connected`/`unauthorized`/`offline` for 6+ hours).
- Guard daemon errors (Traceback / `error`).
- Device-identity changes (ro.serialno+model+device digest) for any configured LAN IP — catches someone swapping a different Fire TV onto a configured IP via DHCP.

## Safety Notes

- Only private LAN IPs are accepted.
- ADB must be enabled only on a trusted private network.
- StreamGuard blocks only packages in the built-in or configured video-app catalog.
- Do not publish real device IPs, runtime logs, DBs, Telegram IDs, local usernames, or credentials.
- Keep schedule/quota/app-list changes in config so future changes do not require code changes.

## Status Query Style (Caveman-lite)

User asks short factual questions about Fire TV / guard state ("status of tv1 and tv2", "why is tv2 unauthorized again"). Do NOT dump every tool's raw output. Do NOT block on a clarifying question for a status query — just answer.

Preferred response shape (≤ ~20 lines):

1. ADB line: which TVs are `device`, which are `unauthorized`/`offline`. One line each.
2. Per-guard summary table or bullet list: which guards are enabled/disabled per TV, current foreground app, ALLOW/BLOCK decision, slot, used/earned.
3. Caveats only if real (e.g. "tv2 ADB unauthorized → guards cannot enforce on tv2 until RSA prompt re-accepted"). No caveats for normal quiet state.
4. Skip disclaimers, explanations of how the guards work, or memory of past sessions unless the user asks.

If a status query reveals unauthorized ADB or a real fault, lead with that line — it is what the user wants to see first.

## Verification Checklist

Before saying StreamGuard is reliable:

1. Unit tests pass: `PYTHONPATH=src pytest -q tests`.
2. Syntax compile passes: `python -m compileall -q src tests`.
3. `streamguard status` correctly identifies active video app foreground state.
4. Daemon is not active unless user explicitly requested activation.
5. Publish package passes Hermes safety scan.

Additional operational references:

- `references/tv2-only-activation-and-watchdog.md` — tv2-only activation, watchdog quieting after intentional activation, and foreground-detection fallback pitfall.
- `references/prime-video-on-firebat.md` — modern Fire OS Prime Video lives inside `com.amazon.firebat`; catalog, detection, force-stop, verification recipe, regression tests.
