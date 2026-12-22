from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]/"android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UP = (ROOT/"update/Updater.kt").read_text()
UI = (ROOT/"ui/SettingsUi.kt").read_text()


def test_update_manifest_and_apk_same_captured_origin_without_redirect():
    assert "ReleasePlan.decide(BuildConfig.VERSION_NAME, fetchInfo(attempt), identity.server, true)" in UP
    assert "URL(infoUrl(attempt.identity.server))" in UP
    assert "ApkDownloader.download(apkUrl(identity.server)" in UP
    assert "if (url != apkUrl(attempt.identity.server))" in UP
    assert UP.count("instanceFollowRedirects = false") == 2
    assert "instanceFollowRedirects = true" not in UP
    assert "if (asking !== attempt) return@post" in UP
    assert "scopedDecision?.takeIf { it.identity == Prefs.requestIdentity() }" in UP
    assert "requestInfo(identity, now, null)" in UP
    assert "internal fun attemptDownload(app: Context, identity: RenewalIdentity" in UP


def test_download_cancellation_before_connect_and_during_read_and_before_install():
    assert "if (!attempt.attach(conn, Prefs.requestIdentity()))" in UP
    assert "override fun read(b: ByteArray, off: Int, len: Int)" in UP
    read = UP.split("override fun read(b: ByteArray, off: Int, len: Int)",1)[1].split("override fun closeQuietly",1)[0]
    assert read.index("attempt.requireCurrent") < read.index("super.read") < read.rindex("attempt.requireCurrent")
    download = UP.split("private fun startDownload(",1)[1].split("/** 下载/校验失败",1)[0]
    assert "if (activeDownload !== attempt) return@post" in download
    assert download.index("if (!attempt.current(Prefs.requestIdentity()))") < download.index("launchInstaller(app, name, d.version, attempt, onDone)")
    assert "temp.delete(); target.delete()" in download
    assert "attempt.id == id && attempt.identity == Prefs.requestIdentity()" in UP
    assert "Updater.cancelDownload(downloadId)" in UI and "Updater.attemptDownload(appCtx, accountIdentity)" in UI
