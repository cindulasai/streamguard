from streamguard.device import classify_video_app, VIDEO_APPS


def test_classifies_youtube_activity_as_video_app():
    active, app = classify_video_app("mResumedActivity: com.amazon.firetv.youtube/dev.cobalt.app.MainActivity")
    assert active is True
    assert app.package == "com.amazon.firetv.youtube"
    assert app.name == "YouTube"


def test_classifies_netflix_activity_as_video_app():
    active, app = classify_video_app("mResumedActivity: com.netflix.ninja/.MainActivity")
    assert active is True
    assert app.package == "com.netflix.ninja"
    assert app.name == "Netflix"


def test_non_video_activity_is_not_classified():
    active, app = classify_video_app("mResumedActivity: com.amazon.tv.launcher/.ui.HomeActivity")
    assert active is False
    assert app is None


def test_default_video_app_catalog_contains_multiple_apps():
    packages = {app.package for app in VIDEO_APPS}
    assert "com.amazon.firetv.youtube" in packages
    assert "com.netflix.ninja" in packages
    assert "com.amazon.avod" in packages
