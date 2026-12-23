# StreamGuard

Free, open-source hobby project. No affiliation.

> A generic Fire TV streaming/video quota guard. Monitors any configured streaming app — Netflix, Prime Video, Disney+, Hulu, Plex, and more — and blocks it outside your schedule or after your daily quota is used up.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)
[![Platform: Fire TV / ADB](https://img.shields.io/badge/platform-Fire%20TV%20%2F%20ADB-orange.svg)](#requirements)

## Why StreamGuard

The YouTube/Netflix guards ([TubeGuard](../tubeguard), [FlixGuard](../flixguard)) only know one service each. StreamGuard is the *generic* version: give it a list of package names you consider "video," and it'll enforce the same per-device schedule + quota rules across all of them.

It pairs naturally with:

- **[ClawShorts](../clawshorts)** — limits YouTube Shorts only.
- **[TubeGuard](../tubeguard)** — limits all YouTube playback.
- **[FlixGuard](../flixguard)** — limits Netflix playback.
- **StreamGuard** — any configured streaming/video app package.

> **Use with care.** StreamGuard is a *broad* blocker — it can stop any app you list. By default it ships disabled; activate it only when you understand which packages are in its block list.

## Features

- **Pluggable video-app detection** — bring your own package list in YAML, no code changes needed.
- **Prime Video on Fire OS 7+** — knows about `com.amazon.firebat` (Fire OS) vs. the legacy `com.amazon.avod` package.
- **Per-device quota** — each Fire TV tracks its own daily video time in SQLite.
- **Schedule windows** — define morning/afternoon/evening slots; video apps are blocked outside them.
- **Hard-stop times** — force stop at a specific clock time (e.g. bedtime).
- **Foreground polling** — uses `dumpsys window` plus a recents-tiebreak to identify the active video surface reliably.
- **Grace + final notices** — pops the foreground app to show a 5-minute warning, then a final next-window notice.
- **No TV-side install** — 100% daemon-driven via ADB over your LAN.

## How it decides

Every poll tick, StreamGuard checks:

1. Is the device reachable over ADB?
2. What is the foreground package — is it in the configured `video_packages` list?
3. Is the current time inside an active schedule slot?
4. Is today's accumulated usage below the earned quota?
5. Has the hard-stop time been reached?

If any check fails → fire the block path (5-minute notice, then `am force-stop` on the offending package and its helper activities).

## Install

```bash
git clone https://github.com/cindulasai/streamguard
cd streamguard
pip install -e .
```

Enable ADB debugging on the Fire TV: **Settings → My Fire TV → Developer Options → ADB Debugging → ON**. Note the TV's IP address (e.g. `192.168.1.100`).

Add your first device:

```bash
./scripts/streamguard.sh add 192.168.1.100 tv1
./scripts/streamguard.sh start tv1
```

## CLI quick reference

```bash
streamguard add <ip> <name>          # register a Fire TV
streamguard remove <name>            # unregister
streamguard start <name>             # start the daemon for one device
streamguard stop <name>              # stop one device's daemon
streamguard status                   # show all devices, slots, usage, decisions
streamguard test <ip>                # dump live decision output for a device
streamguard reset <name>             # zero today's usage counter
streamguard list-apps                # show the configured video package list
```

## Configuration

Default config lives at `~/.streamguard/config.yaml`. Schedule windows, quotas, and the video-app block list are all per-device (or global default).

```yaml
defaults:
  video_packages:
    - com.amazon.firebat              # Prime Video (Fire OS 7+)
    - com.amazon.avod                 # Prime Video (older Fire OS)
    - com.netflix.ninja               # Netflix
    - com.disney.disneyplus           # Disney+
    - com.hulu.plus                   # Hulu
  morning:
    start: "06:30"
    end:   "08:00"
    minutes: 30
  evening:
    start: "17:00"
    end:   "21:00"
    minutes: 90
  hard_stop: "21:00"

devices:
  tv1:
    ip: 192.168.1.100
    name: living-room
```

## Requirements

- Python 3.11+
- `adb` on your PATH (or `~/.local/bin/adb`)
- Fire TV on the same LAN with ADB debugging enabled
- Trusted, password-protected Wi-Fi (ADB has no authentication — see [SECURITY](#security))

## Security

> ⚠️ ADB debugging on Fire TV has **no built-in authentication**. Anyone on the same network who can reach your TV's ADB port can connect without a password. Only run StreamGuard on a trusted, password-protected home network. Disable ADB debugging when the limiter isn't needed.
>
> StreamGuard is a broad blocker — misconfiguring `video_packages` could stop apps you didn't intend to limit. Review the list before starting the daemon.

StreamGuard does not store credentials, does not call home, and does not write outside `~/.streamguard/`. No Telegram IDs, tokens, or personal data are collected.

## Testing

```bash
pip install -e ".[test]"
pytest -v
```

The test suite covers Prime Video resolution (Fire OS 7+ `com.amazon.firebat` vs. legacy `com.amazon.avod`), video-app package matching, the SQLite quota engine, slot resolution, and force-stop logic with monkeypatched ADB calls — no real TV required.

## License

MIT — see [LICENSE](LICENSE).