from streamguard.device import (
    PRIME_FIREBAT_ACTIVITIES,
    PRIME_FIREBAT_PACKAGE,
    PRIME_WEBVIEW_PACKAGES,
    classify_video_app,
    force_stop_video_app,
    _resolve_prime_firebat,
    VIDEO_APPS,
)


def test_prime_firebat_in_catalog():
    packages = {app.package for app in VIDEO_APPS}
    assert PRIME_FIREBAT_PACKAGE in packages
    assert "com.amazon.avod" in packages


def test_classify_prime_firebat_activity_line():
    active, app = classify_video_app(
        "mResumedActivity: com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity"
    )
    assert active is True
    assert app is not None
    assert app.package == PRIME_FIREBAT_PACKAGE
    assert app.name == "Prime Video"


def test_resolve_prime_firebat_when_amzn_avod_in_recents(monkeypatch):
    calls = []

    def fake_shell(ip, command, timeout=8):
        calls.append(command)
        if "mResumedActivity" in command:
            return "mResumedActivity: com.amazon.firebat/com.amazon.pyrocore.IgnitionActivity"
        if "dumpsys activity recents" in command:
            return "Task{... A=com.amazon.firebat intent=... amzn://avod?asin=... ...}"
        return ""

    monkeypatch.setattr("streamguard.device.shell", fake_shell)
    active, line = _resolve_prime_firebat("192.168.1.100")
    assert active is True
    assert PRIME_FIREBAT_PACKAGE in line


def test_resolve_prime_firebat_negative_when_only_launcher(monkeypatch):
    def fake_shell(ip, command, timeout=8):
        if "mResumedActivity" in command:
            return "mResumedActivity: com.amazon.tv.launcher/.ui.HomeActivity_vNext"
        if "dumpsys activity recents" in command:
            return "Task{... A=com.amazon.tv.launcher ...}"
        return ""

    monkeypatch.setattr("streamguard.device.shell", fake_shell)
    active, _ = _resolve_prime_firebat("192.168.1.100")
    assert active is False


def test_force_stop_prime_firebat_includes_helper_packages(monkeypatch):
    captured = []

    def fake_force_stop_package(ip, package):
        captured.append(package)
        return True

    monkeypatch.setattr(
        "streamguard.device.force_stop_package", fake_force_stop_package
    )
    monkeypatch.setattr(
        "streamguard.device.installed_video_app_packages", lambda ip, extras: []
    )

    stopped = force_stop_video_app("192.168.1.100", package=PRIME_FIREBAT_PACKAGE)
    assert PRIME_FIREBAT_PACKAGE in stopped
    for activity in PRIME_FIREBAT_ACTIVITIES:
        assert activity in stopped, activity
    for web in PRIME_WEBVIEW_PACKAGES:
        assert web in stopped, web
