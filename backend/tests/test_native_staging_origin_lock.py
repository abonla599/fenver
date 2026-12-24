"""The staging APK can neither import a release identity nor go to prod by default."""
from pathlib import Path
import xml.etree.ElementTree as ET

APP = Path(__file__).resolve().parents[2] / "android-native/app"
NATIVE = APP / "src/main/java/xyz/fenever/assistant/nativeapp"
GRADLE = (APP / "build.gradle").read_text()

def source(path):
    return (NATIVE / path).read_text()

def test_package_label_no_updater_and_release_unchanged():
    assert 'applicationId "xyz.fenever.assistant.native"' in GRADLE
    assert 'buildConfigField "String", "DEFAULT_BASE_URL", "\\\"https://ai.fenever.xyz\\\""' in GRADLE
    assert 'buildConfigField "boolean", "STAGING_ONLY", "false"' in GRADLE
    assert 'providers.gradleProperty("fenverStagingOrigin").orElse("")' in GRADLE
    stage = GRADLE.split("    staging {", 1)[1].split("}", 1)[0]
    assert 'applicationIdSuffix ".staging.p" + stagingNamespace' in stage
    assert '.digest(stagingOrigin.getBytes("UTF-8")).encodeHex()' in GRADLE
    assert 'signingConfig signingConfigs.debug' in stage
    assert 'buildConfigField "boolean", "STAGING_ONLY", "true"' in stage
    assert 'buildConfigField "String", "DEFAULT_BASE_URL", "\\\"" + stagingOrigin + "\\\""' in stage
    manifest = ET.parse(APP / "src/staging/AndroidManifest.xml").getroot()
    android = "{http://schemas.android.com/apk/res/android}"
    tools = "{http://schemas.android.com/tools}"
    assert manifest.find("uses-permission").get(android + "name") == "android.permission.REQUEST_INSTALL_PACKAGES"
    assert manifest.find("uses-permission").get(tools + "node") == "remove"
    assert manifest.find("application").get(android + "usesCleartextTraffic") == "false"
    assert manifest.find("application").get(android + "label") == "Fenver 测试版"
    assert 'BuildConfig.STAGING_ONLY || BuildConfig.APPLICATION_ID.endsWith(".mvvm.preview")' in source("update/Updater.kt")
    assert 'android:allowBackup="false"' in (APP / "src/main/AndroidManifest.xml").read_text()

def test_pref_and_auth_never_switch_server_or_fallback():
    pref = source("Prefs.kt")
    assert 'if (BuildConfig.STAGING_ONLY)\n            StagingNetwork.origin?.toString()?.removeSuffix("/").orEmpty()' in pref
    assert 'check(!BuildConfig.STAGING_ONLY)' in pref
    assert 'if (BuildConfig.STAGING_ONLY) return\n        baseUrl = url' in pref
    assert 'if (!BuildConfig.STAGING_ONLY && serverFixOpen)' in source("ui/AuthUi.kt")
    assert 'if (BuildConfig.STAGING_ONLY) StagingAppRoot { AppRoot() } else AppRoot()' in source("MainActivity.kt")
    gate = source("StagingAppRoot.kt")
    assert "不要输入正式服密码" in gate and "if (origin == null)" in gate
    assert "if (connected)" in gate
    assert "connected = withContext(Dispatchers.IO) { StagingNetwork.verify() }" in gate

def test_all_clients_boundary_and_no_system_download_redirect():
    api = source("Api.kt")
    assert api.count("OkHttpClient.Builder()") == api.count(".stagingBoundary()") == 2
    assert "AvatarTransport(OkHttpClient.Builder()\n        .stagingBoundary()" in source("AvatarRepository.kt")
    assert "val downloadId = if (BuildConfig.STAGING_ONLY) null else try" in source("ui/SettingsUi.kt")
    assert "ExportTracker.savePrivateCopy" in source("ui/SettingsUi.kt")
    transport = source("StagingNetwork.kt")
    assert 'if (BuildConfig.STAGING_ONLY)' in transport
    assert 'if (!StagingNetwork.permits(chain.request().url)) throw IOException' in transport
    assert 'verified && StagingOrigin.permits(origin, url)' in transport
    assert transport.count("followRedirects(false).followSslRedirects(false)") == 2
    assert 'encodedPath("/health")' in transport
    assert 'response.isSuccessful && marked(response)' in transport
    assert 'response.headers.values("X-Fenver-Environment") == listOf("staging")' in transport
    assert 'StagingNetwork.accept(chain.proceed(chain.request()))' in transport
    assert 'if (!permits(response.request.url) || !marked(response))' in transport
    assert 'reset()\n            response.close()' in transport
    assert 'Authorization' not in transport and 'Prefs.' not in transport


def test_ci_compiles_staging_without_publishing_or_changing_release():
    workflow = APP.parents[1] / ".github/workflows/build-native-apk.yml"
    # APP = <repo>/android-native/app
    text = workflow.read_text()
    assert "if: github.ref_type == 'branch'" in text
    assert 'testDebugUnitTest' in text and 'assembleDebug' in text
    assert 'path: android-native/app/build/outputs/apk/debug/app-debug.apk' in text
    stage = text.split("      - name: Test and assemble staging-only APK", 1)[1]
    assert '-PfenverStagingOrigin=https://10.0.2.2:18000' in stage
    assert 'testStagingUnitTest assembleStaging' in stage
    assert 'upload-artifact' not in stage and 'assembleRelease' not in stage
