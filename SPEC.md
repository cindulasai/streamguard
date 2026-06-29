# StreamGuard Specification

## Goal

StreamGuard is a generic Fire TV streaming/video app quota guard. It monitors configured Fire TV devices over ADB, classifies the current foreground package as a known video app, counts watch time, and blocks the active video app when the schedule window is closed, quota is exhausted, or hard stop time is reached.

StreamGuard is intentionally separate from app-specific guards:

- ClawShorts: YouTube Shorts only.
- TubeGuard: YouTube app only.
- FlixGuard: Netflix app only.
- StreamGuard: any configured video/streaming app package.

## Default Policy

- Service day resets at `06:00` local time.
- Hard stop at `22:00`: video apps are blocked regardless of unused quota.
- Default timezone: `America/New_York`.
- Default slots:
  1. `morning` — `06:00` to `10:00`, 30 minutes
  2. `afternoon` — `14:00` to `16:00`, 30 minutes
  3. `evening` — `19:00` to `22:00`, 30 minutes
- Carry-forward is enabled within the same service day.
- No quota carries into the next service day.

## Default Video App Catalog

The default catalog is conservative and package-based:

- YouTube / YouTube TV
- Netflix
- Prime Video
- Disney+
- Hulu
- Max
- Plex
- Tubi
- Peacock
- Paramount+

Additional packages can be added in `~/.streamguard/config.yaml` under `extra_video_apps`.

## Detection Strategy

StreamGuard does **not** attempt risky pixel/video analysis. It uses ADB foreground activity detection:

```text
dumpsys activity activities | grep -m1 'mResumedActivity'
```

Then it matches the foreground package against a configured video-app catalog. This is safer, deterministic, easier to audit, and less likely to block non-video apps accidentally.

## Blocking Rules

StreamGuard blocks only the active matched video package when all are true:

1. Device is configured and enabled.
2. ADB is connected/authorized.
3. A known or configured video package is foreground.
4. Current time is outside an allowed slot, at/after hard stop, or quota is exhausted.

StreamGuard does not block launchers, settings, Netflix/YouTube-specific sibling daemons, or non-video apps unless their package is explicitly configured as a video app.

## Runtime State

- Config: `~/.streamguard/config.yaml`
- Database: `~/.streamguard/streamguard.db`
- Logs: `~/.streamguard/daemon.log`
- LaunchAgent if activated later: `~/Library/LaunchAgents/com.fink.streamguard.plist`

## Activation State

As requested, StreamGuard should be built and packaged but **not activated** right now. Do not run `streamguard install` until the user explicitly asks to enable it.

## Reliability Requirements

- Unit tests cover quota policy and video app classification.
- `status` must report connection, foreground video app state, app name, decision, slot, used, earned, and available quota.
- Daemon must reload config each loop.
- Daemon must cap elapsed-time deltas to prevent sleep/resume overcounting.
- Publication package must exclude runtime config, DBs, logs, real device IPs, usernames, tokens, and chat identifiers.
