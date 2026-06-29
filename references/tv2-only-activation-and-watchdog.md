# tv2-Only Activation and Watchdog Behavior

## tv2-only activation

StreamGuard is broad by design — it blocks any configured streaming/video app, not just one. User preference: **keep tv1 disabled for StreamGuard, only tv2 enabled**.

To switch a single TV on without enabling the other:

1. Edit `~/.streamguard/config.yaml`. Set `enabled: false` for the device(s) you do NOT want StreamGuard to watch.
2. Re-install the daemon with the explicit broad-blocker acknowledgement:
   ```bash
   ~/.hermes/skills/smart-home/streamguard/scripts/streamguard.sh install --i-understand-streamguard-is-broad
   ```
3. Verify the daemon log only contains the intended device IPs after the next tick:
   ```bash
   tail -n 50 ~/.streamguard/daemon.log
   ```

Pitfall: `streamguard list` shows enabled/disabled per device but the daemon itself reads from config.yaml at startup. If you edit config and don't reinstall, the running daemon still uses the old config.

## Watchdog behavior (current)

The cron watchdog at `~/.hermes/scripts/fire_tv_guard_watchdog.py` runs every 5 min in `no_agent` mode. Prints nothing when quiet.

Per-TV ADB state tracking:

- Immediate alert on transition to `unauthorized` or `offline`. 10-minute cooldown — won't repeat-fire every tick while stuck.
- Escalation alert when a TV has been unauthorized for 10+ minutes. Copy explicitly suggests someone toggled Developer Options / "Revoke USB debugging authorizations" on the TV.
- Recovery alert when the TV comes back online, with duration. Suppressed if the unauthorized blip was under 2 min (covers normal reboots).

Quiet-but-spammy fallbacks suppressed on purpose:

- Per-guard log lines saying "Netflix inactive" or "YouTube not foreground" are NOT alerts — they're normal operational noise when a TV isn't watching that app.
- Routine quota BLOCK events are NOT alerts — those are the guards doing their job.
- Connection-log spam under the 6-hour connection-failure threshold is NOT an alert.

## Reproduction recipe: "tv2 unauthorized → suspect house tampering"

When the user reports suspicious recurring unauthorized state on one TV and is concerned a household member is toggling developer options:

1. Confirm with `adb devices -l` which TV is unauthorized and which is online.
2. Kill+restart adb server and reconnect to the unauthorized TV:
   ```bash
   adb disconnect <unauthorized_IP>
   adb kill-server && adb start-server
   adb connect <unauthorized_IP>:5555
   adb devices -l
   ```
   If still `unauthorized` after a clean restart with the same `~/.android/adbkey` pair, the TV itself rejected the key. Almost always: TV rebooted, OS updated, or someone hit "Revoke USB debugging authorizations" in Developer Options.
3. If the watchdog was patched to track unauthorized_since, the next cron tick will fire the immediate alert; the tick after 10 min will fire the escalation alert naming developer-options toggling as the likely cause.
4. Re-pair on the TV: Settings → My Fire TV → Developer Options → ADB debugging = ON, App Debugging = ON, "Revoke USB debugging authorizations" → Revoke, then `adb connect` from this Mac and accept the "Always allow from this computer" prompt with the box checked.
5. After re-pair, watchdog fires the recovery alert with duration.

## Foreground-detection pitfall (preserved from earlier)

StreamGuard / TubeGuard / FlixGuard all identify the active video app via `dumpsys activity activities | grep mResumedActivity`. If the TV is on the home screen, the foreground is `com.amazon.tv.launcher` — none of the guards will classify that as a video app, and the quota will NOT tick down. This is intentional (no false-positive minutes while the user is just navigating), but it also means a user can leave a TV on the home screen for hours without burning their quota.

If the user reports "quota isn't ticking even though the kids have been on the TV all afternoon", check whether the TV has been on the launcher the whole time vs. an actual video app foreground.

## Per-device quota database (preserved from earlier)

All three guards share one per-device streaming quota database: `~/.firetv_streaming_quota/streaming_quota.db`. That is the source of truth for "30 minutes across YouTube + Netflix + any other streaming app per watch window". Resetting one guard's usage does NOT reset the shared quota — use the per-guard `reset` command only when you mean to clear the shared quota, and use `~/.firetv_streaming_quota/` tools directly when you want partial edits.

## Watchdog-tuning pitfall: manual runs poison the cooldown map

The watchdog uses `~/.hermes/state/fire_tv_guard_watchdog.json` for rate-limit cooldowns (`last_alert_at` per alert key). When you patch the script and run it by hand to verify the new logic fires, those runs stamp `last_alert_at` for the test alert keys. On the next real cron tick, those keys are inside their cooldown window and the real alert gets silently swallowed — looks like the watchdog is broken.

Fix while testing:

1. Before a manual run, snapshot the state file (e.g. via `write_file` to a sibling `.bak`).
2. Run the script, observe stdout.
3. To force a real alert during testing, clear only the relevant keys in `last_alert_at` (e.g. anything matching `adb_state:<IP>` or `unauthorized_escalation:<IP>`) plus `unauthorized_escalation_alerted` for that IP. Do NOT nuke the whole `last_alert_at` map — that disables genuine rate limits until they age out (hours).
4. After verifying, restore the backup if you don't want to perturb real cooldowns; otherwise let the new state stand.

Same pitfall applies to any other no_agent Hermes cron watchdog — the state files under `~/.hermes/state/` are shared between manual test runs and the real cron.
