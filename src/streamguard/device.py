"""ADB helpers and video-app classification for StreamGuard."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess

ADB_PORT = 5555
ADB_TIMEOUT = 8
ADB_BIN = shutil.which("adb") or str(Path.home() / ".local" / "bin" / "adb") or "adb"


@dataclass(frozen=True)
class VideoApp:
    name: str
    package: str


# Conservative default catalog: known streaming/video apps only.
# Users can add more later via config; do not classify launchers/settings as video.
# com.amazon.firebat = "Amazon Live TV" on Fire OS 7+; it is the actual Prime
# Video player and many other Amazon streaming surfaces (rentals, channels,
# Amazon Luna, X-Ray). Prime Video no longer ships as a separate
# "com.amazon.avod" app on current Fire TV firmware — it is rendered inside
# firebat. Treat firebat as Prime Video (or a firebat-spawned webview process
# showing Prime content) so StreamGuard actually enforces the quota.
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

VIDEO_APPS: tuple[VideoApp, ...] = (
    VideoApp("YouTube", "com.amazon.firetv.youtube"),
    VideoApp("YouTube TV", "com.google.android.youtube.tv"),
    VideoApp("YouTube", "com.google.android.youtube"),
    VideoApp("Netflix", "com.netflix.ninja"),
    VideoApp("Netflix", "com.netflix.mediaclient"),
    VideoApp("Prime Video", "com.amazon.avod"),
    VideoApp("Prime Video", PRIME_FIREBAT_PACKAGE),
    VideoApp("Disney+", "com.disney.disneyplus"),
    VideoApp("Hulu", "com.hulu.plus"),
    VideoApp("Max", "com.wbd.stream"),
    VideoApp("Plex", "com.plexapp.android"),
    VideoApp("Tubi", "com.tubitv"),
    VideoApp("Peacock", "com.peacocktv.peacockandroid"),
    VideoApp("Paramount+", "com.cbs.app"),
)


def device_addr(ip: str) -> str:
    return f"{ip}:{ADB_PORT}"


def run_adb(args: list[str], timeout: int = ADB_TIMEOUT) -> subprocess.CompletedProcess[str]:
    return subprocess.run([ADB_BIN, *args], capture_output=True, text=True, timeout=timeout)


def ensure_connected(ip: str) -> bool:
    try:
        result = run_adb(["devices"], timeout=ADB_TIMEOUT)
        if f"{device_addr(ip)}\tdevice" in result.stdout:
            return True
        result = run_adb(["connect", device_addr(ip)], timeout=15)
        text = (result.stdout + result.stderr).lower()
        return "connected" in text or "already connected" in text
    except (subprocess.TimeoutExpired, OSError):
        return False


def shell(ip: str, command: str, timeout: int = ADB_TIMEOUT) -> str:
    try:
        result = run_adb(["-s", device_addr(ip), "shell", command], timeout=timeout)
        return result.stdout or ""
    except (subprocess.TimeoutExpired, OSError):
        return ""


def _resolve_prime_firebat(ip: str) -> tuple[bool, str]:
    """Prime Video now ships inside com.amazon.firebat on modern Fire OS.

    The launcher hands off to firebat whenever you tap Prime Video, Live TV,
    rentals, or Amazon channels. Without this resolution, StreamGuard sees
    firebat as a non-streaming shell and never enforces the quota even
    though Prime Video is plainly foreground.

    Detection strategy:
      1. Foreground activity is one of the Prime/firebat entry points.
      2. firebat is foreground and a Prime/avod deep link is the current
         task intent.
      3. firebat is foreground AND the top recents task for firebat carries
         an amzn://avod or deeplink_prime_video URI.
    """
    out_resumed = shell(
        ip,
        "dumpsys activity activities | grep -m1 'mResumedActivity'",
        timeout=10,
    )
    if PRIME_FIREBAT_PACKAGE not in out_resumed:
        return False, out_resumed.strip()

    out_recents = shell(ip, "dumpsys activity recents", timeout=10)
    prime_markers = (
        "amzn://avod",
        "deeplink_prime_video",
        "libraryItemId=deeplink_prime_video",
        "com.amazon.avod",
        "com.amazon.pyrocore.livingroom.purchase.",
    )
    if any(marker in out_recents for marker in prime_markers):
        return True, out_resumed.strip()

    firebat_window = shell(
        ip,
        "dumpsys window windows | grep -m1 'mCurrentFocus'",
        timeout=10,
    )
    if PRIME_FIREBAT_PACKAGE not in firebat_window:
        return False, out_resumed.strip()

    return True, out_resumed.strip()


def classify_video_app(activity_line: str, extra_apps: tuple[VideoApp, ...] = ()) -> tuple[bool, VideoApp | None]:
    """Classify a resumed-activity line as a configured video app."""
    catalog = (*VIDEO_APPS, *extra_apps)
    for app in catalog:
        if app.package in activity_line:
            return True, app
    return False, None


def video_app_foreground(ip: str, extra_apps: tuple[VideoApp, ...] = ()) -> tuple[bool, str, VideoApp | None]:
    """Return whether a known video app is foreground plus raw activity/app."""
    out = shell(ip, "dumpsys activity activities | grep -m1 'mResumedActivity'", timeout=10)
    active, app = classify_video_app(out, extra_apps)
    if active:
        return True, out.strip(), app
    prime_active, prime_line = _resolve_prime_firebat(ip)
    if prime_active:
        return True, prime_line, VideoApp("Prime Video", PRIME_FIREBAT_PACKAGE)
    return False, out.strip(), None


def installed_video_app_packages(ip: str, extra_apps: tuple[VideoApp, ...] = ()) -> list[str]:
    out = shell(ip, "pm list packages", timeout=10)
    return [app.package for app in (*VIDEO_APPS, *extra_apps) if f"package:{app.package}" in out]


def force_stop_package(ip: str, package: str) -> bool:
    try:
        run_adb(["-s", device_addr(ip), "shell", "am", "force-stop", package], timeout=8)
        return True
    except (subprocess.TimeoutExpired, OSError):
        return False


def force_stop_video_app(ip: str, package: str | None = None, extra_apps: tuple[VideoApp, ...] = ()) -> list[str]:
    """Force-stop the active package, or every installed configured video app.

    When Prime/firebat is the matched package, also stop the supporting Prime
    purchase/webview activities and any foreground webview rendering Prime
    content, otherwise Prime resumes within seconds after a single
    force-stop.
    """
    candidates = [package] if package else installed_video_app_packages(ip, extra_apps)
    prime_extra: list[str] = []
    if package == PRIME_FIREBAT_PACKAGE or (not package and PRIME_FIREBAT_PACKAGE in candidates):
        prime_extra.extend(PRIME_FIREBAT_ACTIVITIES)
        prime_extra.extend(PRIME_WEBVIEW_PACKAGES)
    targets = [c for c in candidates if c]
    targets.extend(prime_extra)
    stopped: list[str] = []
    for pkg in targets:
        if pkg and force_stop_package(ip, pkg) and pkg not in stopped:
            stopped.append(pkg)
    return stopped
