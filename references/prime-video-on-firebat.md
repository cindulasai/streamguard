# Prime Video Lives Inside `com.amazon.firebat` on Modern Fire OS

## The bug

On Fire OS 7+ (Fire TV Stick 4K Max 2nd gen, Omni QLED series, Cube 3rd gen, and most 2022+ firmware on older devices), **Prime Video no longer ships as `com.amazon.avod`**. The Amazon Appstore and storefront entry points hand off to:

```text
com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity
```

`firebat` is Amazon's "Live TV / Prime Video / rentals / channels / Amazon Luna" shell — a single host process that renders Prime Video, Amazon Freevee, Amazon Channels add-ons, rent/buy purchases, and Amazon Live TV. Same package, same activity, just different deep-link intent payloads.

I confirmed this on a live Fire TV Stick 4K Max (AFTKM, Fire OS PVFTV-320.1023-L) by running:

```bash
adb shell pm list packages | grep -iE 'avod|firebat|prime'
# → no com.amazon.avod
# → com.amazon.firebat is present

adb shell am start -a android.intent.action.VIEW \
  -c android.intent.category.BROWSABLE \
  -d "amzn://avod?asin=B0CX5LH1GD&ref_=dv"
# foreground → com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity
```

If your guard's video-app catalog only lists `com.amazon.avod`, the guard will see `firebat` as "no streaming app foreground" and the quota never ticks. The kid can watch Prime for an hour and the guard thinks the launcher is open.

## Symptoms the user sees

- "Quota isn't ticking even though Prime is playing on tv2"
- "StreamGuard status says `Video app: not foreground` but Prime is on screen"
- "I set quota for Prime Video and the kid still watches it after the limit"
- Manual `pm path com.amazon.avod` returns "package not found"
- `dumpsys activity activities` foreground shows `com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity`

## How to verify on a specific TV

```bash
# 1. Confirm firebat is the Prime host (or not)
adb -s <TV_IP>:5555 shell pm list packages | grep -iE 'avod|firebat|prime'
# expected on modern firmware:
#   package:com.amazon.firebat
# (no com.amazon.avod)

# 2. Launch Prime Video and inspect foreground
adb -s <TV_IP>:5555 shell am start -a android.intent.action.VIEW \
  -c android.intent.category.BROWSABLE \
  -d "amzn://avod?asin=B0CX5LH1GD&ref_=dv"
adb -s <TV_IP>:5555 shell dumpsys window windows | grep mCurrentFocus
# → com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity

# 3. Confirm the recents task intent carries Prime deep-link markers
adb -s <TV_IP>:5555 shell dumpsys activity recents | grep -iE 'amzn://avod|deeplink_prime_video|com.amazon.pyrocore.livingroom.purchase'
```

If step 1 shows `com.amazon.firebat` and step 3 finds Prime markers, this applies.

## The fix (StreamGuard pattern, applies to any guard)

### 1. Catalog entries

```python
PRIME_FIREBAT_PACKAGE = "com.amazon.firebat"
PRIME_FIREBAT_ACTIVITIES = (
    "com.amazon.pyrocore.IgnitionActivity",
    "com.amazon.pyrocore.livingroom.purchase.PyroTvodPurchaseActivity",
    "com.amazon.pyrocore.livingroom.purchase.PyroSvodPurchaseActivity",
    "com.amazon.pyrocore.web.MainActivity",
    "com.amazon.firebatplatformsupport.webview.WebViewActivity",
)
PRIME_WEBVIEW_PACKAGES = (
    "org.chromium.webview_shell",
    "com.amazon.webview.chromium",
)

VIDEO_APPS = (
    ...
    VideoApp("Prime Video", "com.amazon.avod"),          # legacy, kept
    VideoApp("Prime Video", PRIME_FIREBAT_PACKAGE),      # modern Fire OS
    ...
)
```

### 2. Detection heuristic

`mResumedActivity` alone isn't enough — firebat hosts the Prime player but also hosts Live TV, settings, and storefront flows. You need to confirm Prime is actually playing, not just that firebat is foreground.

Resolution order:

1. `dumpsys activity activities | grep mResumedActivity` → exact package match in `VIDEO_APPS`. Use as authoritative.
2. If foreground is `com.amazon.firebat` AND `dumpsys activity recents` contains any of:
   - `amzn://avod`
   - `deeplink_prime_video`
   - `libraryItemId=deeplink_prime_video`
   - `com.amazon.pyrocore.livingroom.purchase.*`
   - treat as Prime Video active.
3. If firebat is foreground but no Prime markers, do **not** count it as Prime. It could be Live TV or Amazon storefront — outside the user's intended blocking scope.

Reference implementation: `streamguard/device.py::_resolve_prime_firebat` in `~/.hermes/skills/smart-home/streamguard/src/streamguard/device.py`.

### 3. Force-stop must hit all helper processes

Stopping just `com.amazon.firebat` lets Prime resume within ~2 seconds because the launcher hands off to a webview subprocess. When the matched app is firebat/Prime, also stop:

- The pyroscope/purchase activities (rentals / subscribe flows).
- `com.amazon.webview.chromium` — the embedded webview that renders the player.
- `org.chromium.webview_shell` if present (rare on production firmware).

```python
PRIME_FIREBAT_ACTIVITIES
PRIME_WEBVIEW_PACKAGES
```

Reference implementation: `streamguard/device.py::force_stop_video_app` — when `package == PRIME_FIREBAT_PACKAGE`, append both lists to the force-stop targets.

## Regression tests worth adding

- `test_prime_firebat_in_catalog` — both `com.amazon.avod` and `com.amazon.firebat` are catalog entries.
- `test_classify_prime_firebat_activity_line` — `mResumedActivity: com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity` classifies as Prime Video.
- `test_resolve_prime_firebat_when_amzn_avod_in_recents` — firebat foreground + Prime deep-link in recents → active.
- `test_resolve_prime_firebat_negative_when_only_launcher` — firebat foreground + no Prime markers → not active.
- `test_force_stop_prime_firebat_includes_helper_packages` — `force_stop_video_app(package=PRIME_FIREBAT_PACKAGE)` stops firebat + purchase activities + webview packages.

Reference implementation: `~/.hermes/skills/smart-home/streamguard/tests/test_prime_firebat.py` (5 tests, all green).

## What this likely also affects

- **TubeGuard** — only if the user watches Prime Video on YouTube (very unlikely; YouTube is a separate package). No action needed.
- **FlixGuard** — Netflix is `com.netflix.ninja`, not firebat. No action needed.
- **ClawShorts** — Shorts detection is YouTube-only. No action needed.
- **StreamGuard** — patched above.

If you add another broad generic guard (e.g. for IPTV or sideloaded players), copy the `PRIME_FIREBAT_*` constants and the `_resolve_prime_firebat` heuristic. Don't redefine it per guard.

## Do NOT do

- Don't `force-stop` arbitrary `com.amazon.firebat` without confirming a Prime deep-link marker. firebat also hosts:
  - Amazon Live TV channels
  - Freevee (ad-supported Prime)
  - Rentals / purchases (`com.amazon.pyrocore.livingroom.purchase.*`)
  - Settings overlay
  - Amazon Luna
  Aggressively killing firebat when no Prime intent is present will annoy the user — Live TV is also a video app but it's outside the scope of "block Prime".
- Don't add `com.amazon.avod` as the only Prime entry — it doesn't exist on modern firmware and will never match.
- Don't try to parse the `amzn://avod?asin=...` URI from `mResumedActivity` directly — that field doesn't include the intent payload; use `dumpsys activity recents` to get the deep-link URI from the task entry.

## When this knowledge might be stale

Amazon has been migrating Prime Video into the `firebat` shell since Fire OS 7. If a future firmware:
- Spins Prime back out into a dedicated `com.amazon.avod` package (unlikely but possible), keep both entries.
- Renames `com.amazon.firebat` to a new shell package, the catalog entry needs to update. Re-run the verification recipe above on a fresh device.
- Splits Prime / Live TV / Luna into separate packages, the recents-marker heuristic will need to match the new intent scheme.