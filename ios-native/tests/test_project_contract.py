"""Test the offline iOS source/build contract, not Swift compilation or behavior."""
from pathlib import Path
import plistlib
import re
import xml.etree.ElementTree as ET

IOS = Path(__file__).resolve().parents[1]
PROJ = IOS / "FenverApp.xcodeproj"
APP = IOS / "FenverApp"
EXPECTED = {"FenverApp.swift", "ChatDomain.swift", "FenverTheme.swift", "ChatShellView.swift", "HomeDeckView.swift"}


def test_source_and_offline_boundary():
    sources = {p.name: p.read_text() for p in (APP / "Sources").glob("*.swift")}
    assert set(sources) == EXPECTED
    assert "@main" in sources["FenverApp.swift"]
    assert "ChatViewModel" in sources["ChatDomain.swift"]
    assert "OfflineFixture" in sources["ChatDomain.swift"]
    assert "offline-prototype" in sources["ChatShellView.swift"]
    assert "发送（未接入）" in sources["ChatShellView.swift"]
    for name in ("附件", "语音", "发送"):
        assert re.search(r'label:\s*"' + name + r'（未接入）",\s*enabled:\s*false', sources["ChatShellView.swift"])
    assert not any(token in "\n".join(sources.values()) for token in ("URLSession", "URLRequest", "http://", "https://", "Keychain", "UserDefaults"))
    assert "@GestureState" in sources["HomeDeckView.swift"] and "@State private var expanded" in sources["HomeDeckView.swift"]


def test_project_and_scheme():
    project = (PROJ / "project.pbxproj").read_text()
    for name in EXPECTED:
        assert re.search(r'"path"\s*=\s*"' + re.escape(name) + r'";', project)
    assert '"isa" = "PBXSourcesBuildPhase";' in project
    assert '"PRODUCT_BUNDLE_IDENTIFIER" = "xyz.fenever.assistant.ios";' in project
    assert '"IPHONEOS_DEPLOYMENT_TARGET" = "17.0";' in project
    assert '"SWIFT_VERSION" = "5.0";' in project
    assert "DEVELOPMENT_TEAM" not in project and "PROVISIONING_PROFILE" not in project
    plist = plistlib.loads((APP / "Info.plist").read_bytes())
    assert plist["CFBundleIdentifier"] == "$(PRODUCT_BUNDLE_IDENTIFIER)"
    assert plist["CFBundleExecutable"] == "$(EXECUTABLE_NAME)"
    assert "NSAppTransportSecurity" not in plist
    assert "NSMicrophoneUsageDescription" not in plist
    scheme = ET.parse(PROJ / "xcshareddata/xcschemes/FenverApp.xcscheme")
    refs = scheme.findall(".//BuildableReference")
    assert refs and all(x.get("BlueprintIdentifier") == "000000000000000000000002" for x in refs)
    assert scheme.find(".//BuildActionEntry").get("buildForArchiving") == "NO"


def test_workflow_is_unsigned_and_isolated():
    workflow = (IOS.parent / ".github/workflows/build-ios-simulator.yml").read_text()
    assert "branches:\n      - 'feat/ios-native-preview'" in workflow and "- 'ios-native/**'" in workflow
    assert "contents: read" in workflow and "contents: write" not in workflow
    assert "macos-15" in workflow and "-destination 'generic/platform=iOS Simulator'" in workflow
    assert "CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO" in workflow
    assert "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1" in workflow
    assert "persist-credentials: false" in workflow
    assert not any(t in workflow for t in ("secrets.", "workflow_dispatch:", "pull_request:", "tags:", "self-hosted", "exportArchive", "upload-artifact"))


if __name__ == "__main__":
    test_source_and_offline_boundary()
    test_project_and_scheme()
    test_workflow_is_unsigned_and_isolated()
    print("3 static source/project/plist/scheme/workflow contracts passed (not a compile)")
