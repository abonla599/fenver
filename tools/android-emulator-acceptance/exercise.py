"""Signed upgrade and visual interaction smoke on one disposable AOSP emulator.

Not physical-device acceptance or a frame-rate benchmark. Fails closed if an
observable assertion is unavailable. Screenshots/XML are synthetic only.
"""
import argparse
import json
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from fixture_server import USER, TOKEN, TITLE, USER_TEXT, ASSISTANT_TEXT, SID

PACKAGE = "xyz.fenever.assistant.native"
ACTIVITY = "xyz.fenever.assistant.nativeapp.MainActivity"
PREF = f"/data/user/0/{PACKAGE}/shared_prefs/ai_native_prefs.xml"
HOST = "https://10.0.2.2:8443"
HEADING = "今天，想推进哪件事？"
VOICE = "松手发送，上移取消"
SOURCE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/HomeRecommendationCatalog.kt"


def adb(*args, timeout=40):
    return subprocess.check_output(["adb", *args], timeout=timeout, stderr=subprocess.STDOUT).decode(errors="replace").strip()


def shell(*args, timeout=40):
    return adb("shell", *args, timeout=timeout)


def install(apk, replace=False):
    command = ["install"] + (["-r"] if replace else []) + [str(apk)]
    assert "Success" in adb(*command, timeout=180), "APK installation failed"


def uid():
    out = shell("stat", "-c", "%u", f"/data/user/0/{PACKAGE}")
    assert out.isdecimal() and int(out) >= 10000, "expected a disposable app UID"
    return out


def restrict_app_network():
    # Prevent any outbound production traffic EVEN if preference seeding or TLS fails.
    u = uid()
    shell("iptables", "-I", "OUTPUT", "1", "-m", "owner", "--uid-owner", u, "-j", "REJECT")
    shell("iptables", "-I", "OUTPUT", "1", "-p", "tcp", "-d", "10.0.2.2", "--dport", "8443",
          "-m", "owner", "--uid-owner", u, "-j", "ACCEPT")
    shell("ip6tables", "-I", "OUTPUT", "1", "-m", "owner", "--uid-owner", u, "-j", "REJECT")
    shell("iptables", "-C", "OUTPUT", "-p", "tcp", "-d", "10.0.2.2", "--dport", "8443", "-m", "owner", "--uid-owner", u, "-j", "ACCEPT")
    shell("ip6tables", "-C", "OUTPUT", "-m", "owner", "--uid-owner", u, "-j", "REJECT")
    return u


def seed_old_identity():
    # Only the clean old installation is seeded. No seed after upgrade.
    ident = dict(userId=USER, username="QA fixture", role="user", token=TOKEN,
                 lastSessionId="", providerId="qa-model", addedAt="0000000000001")
    doc = ET.Element("map")
    for k, v in {"base_url": HOST, "current_id": USER, "identities": json.dumps([ident]),
                 "voice_engine_pkg": "xyz.fenever.qa.recognizer",
                 "voice_engine_cls": "xyz.fenever.qa.recognizer.FixtureRecognitionService"}.items():
        ET.SubElement(doc, "string", name=k).text = v
    u = uid()
    parent = str(Path(PREF).parent)
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "prefs.xml"
        ET.ElementTree(doc).write(file, encoding="utf-8", xml_declaration=True)
        adb("push", str(file), "/data/local/tmp/fenver-fixture-preferences.xml")
        shell("mkdir", "-p", parent)
        shell("cp", "/data/local/tmp/fenver-fixture-preferences.xml", PREF)
        shell("chown", f"{u}:{u}", parent, PREF)
        shell("chmod", "771", parent)
        shell("chmod", "600", PREF)
        shell("restorecon", "-RF", parent)
        shell("rm", "/data/local/tmp/fenver-fixture-preferences.xml")
    assert prefs()["base_url"] == HOST and prefs()["current_id"] == USER


def prefs():
    return {el.get("name"): el.text or "" for el in ET.fromstring(shell("cat", PREF)) if el.tag == "string"}


def installed_code(code):
    info = shell("dumpsys", "package", PACKAGE)
    assert re.search(rf"\bversionCode={code}\b", info), f"expected versionCode {code}"
    assert not re.search(r"flags=\[[^\]]*\bDEBUGGABLE\b", info), "signed app must be non-debug"
    return re.search(r"firstInstallTime=(.+)", info).group(1)


def start_app():
    shell("am", "start", "-W", "-n", f"{PACKAGE}/{ACTIVITY}")


def texts(node):
    return " ".join((node.get("text", ""), node.get("content-desc", ""))).strip()


def bounds(node):
    values = tuple(map(int, re.findall(r"\d+", node.get("bounds", ""))))
    assert len(values) == 4
    return values


def matches(root, marker, clickable=False):
    return [n for n in root.iter("node") if marker in texts(n) and
            (not clickable or n.get("clickable") == "true") and bounds(n)[2] > bounds(n)[0] and bounds(n)[3] > bounds(n)[1]]


class Observer:
    def __init__(self, out):
        self.out = out
        self.steps = []

    def snapshot(self, name=None):
        shell("uiautomator", "dump", "/sdcard/fenver-qa-window.xml", timeout=25)
        xml = shell("cat", "/sdcard/fenver-qa-window.xml")
        if name:
            (self.out / f"{name}.xml").write_text(xml, encoding="utf-8")
            (self.out / f"{name}.png").write_bytes(subprocess.check_output(["adb", "exec-out", "screencap", "-p"], timeout=15))
        return ET.fromstring(xml)

    def wait(self, name, predicate, timeout=40):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            try:
                root = self.snapshot()
                if predicate(root):
                    final = self.snapshot(name)
                    if predicate(final):
                        self.steps.append(name)
                        return final
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ET.ParseError):
                pass
            time.sleep(.5)
        # A failing observation stays a failure; retain screenshot for diagnosis.
        self.snapshot(name + "-failure")
        raise AssertionError(f"not observed: {name}")

    def tap(self, node):
        x1, y1, x2, y2 = bounds(node)
        shell("input", "tap", str((x1+x2)//2), str((y1+y2)//2))

    def tap_named(self, marker):
        root = self.snapshot()
        nodes = matches(root, marker, clickable=True) or matches(root, marker)
        assert nodes, f"no visible target {marker}"
        # Min-area match prefers a button over a merged parent semantics node.
        self.tap(min(nodes, key=lambda n: (bounds(n)[2]-bounds(n)[0])*(bounds(n)[3]-bounds(n)[1])))

    def history(self, name, old=False):
        if old:
            # The actual code76 menu icon has no content description; use the
            # left-most clickable top-bar node, not a fabricated semantics tag.
            root = self.snapshot()
            candidates = [n for n in root.iter("node") if n.get("clickable") == "true" and
                          0 <= bounds(n)[0] < 220 and 0 < bounds(n)[1] < 300 and bounds(n)[2] > bounds(n)[0]]
            assert candidates, "old menu action not observable"
            self.tap(min(candidates, key=lambda n: bounds(n)[0]))
        else:
            self.tap_named("打开会话列表")
        self.wait(name + "-drawer", lambda r: bool(matches(r, TITLE)))
        self.tap_named(TITLE)
        return self.wait(name, lambda r: bool(matches(r, USER_TEXT) and matches(r, ASSISTANT_TEXT)))


def seen_history_count(log):
    return sum(1 for line in log.read_text().splitlines() if (row := json.loads(line))["path"] == f"/v1/sessions/{SID}" and row["method"] == "GET" and row["authorized"])


def ime_visible():
    s = shell("dumpsys", "input_method")
    return "mInputShown=true" in s or "mIsInputViewShown=true" in s


def run(old, new, out):
    obs = Observer(out)
    assert f"package:{PACKAGE}" not in shell("pm", "list", "packages", PACKAGE).splitlines(), "only a fresh emulator is accepted"
    assert shell("getprop", "ro.kernel.qemu") == "1"
    install(old)
    first_install = installed_code(76)
    before_uid = restrict_app_network()
    seed_old_identity()
    shell("pm", "grant", PACKAGE, "android.permission.RECORD_AUDIO")
    start_app()
    obs.wait("old-home", lambda r: bool(matches(r, HEADING)))
    obs.history("old-history", old=True)
    log = out / "fixture-requests.jsonl"
    before_reads = seen_history_count(log)
    assert before_reads >= 1
    shell("am", "force-stop", PACKAGE)
    original = prefs()
    assert original["base_url"] == HOST and original["current_id"] == USER
    old_identity = json.loads(original["identities"])[0]
    assert old_identity["lastSessionId"] == SID
    assert not old_identity.get("token"), "legacy synthetic token was not migrated out of plain preferences"

    # Genuine same-package upgrade: no uninstall, clear, reseed or data restoration.
    install(new, replace=True)
    assert installed_code(77) == first_install and uid() == before_uid
    after_install = prefs()
    assert after_install["base_url"] == HOST and after_install["current_id"] == USER
    assert json.loads(after_install["identities"])[0]["lastSessionId"] == SID
    shell("iptables", "-C", "OUTPUT", "-m", "owner", "--uid-owner", before_uid, "-j", "REJECT")
    start_app()
    obs.wait("new-startup", lambda r: bool(matches(r, "打开会话列表")))
    obs.history("new-history")
    assert seen_history_count(log) > before_reads, "new app never loaded history using retained synthetic credentials"
    obs.steps.append("signed-upgrade-retained-identity-and-server-history")

    # A real long press over an existing conversation while the synthetic recognition
    # service holds open. No spoken data/network or artificial app-state injection.
    root = obs.snapshot()
    input_node = matches(root, "问问 Fenver，点击输入文字，长按语音")[0]
    x1, y1, x2, y2 = bounds(input_node)
    x, y = (x1+x2)//2, (y1+y2)//2
    holding = subprocess.Popen(["adb", "shell", "input", "swipe", str(x), str(y), str(x), str(y), "16000"])
    try:
        live = obs.wait("new-voice-hold", lambda r: bool(matches(r, VOICE)) and bool(matches(r, ASSISTANT_TEXT)), timeout=12)
        voice_node = matches(live, VOICE)[0]
        assert bounds(voice_node)[1] >= int(2160 * .60), "recording controls not at bottom"
    finally:
        holding.wait(timeout=25)
    obs.wait("new-voice-release", lambda r: not matches(r, VOICE) and bool(matches(r, ASSISTANT_TEXT)))

    obs.tap_named("打开会话列表")
    obs.wait("new-drawer", lambda r: bool(matches(r, "新对话")))
    obs.tap_named("新对话")
    collapsed = obs.wait("home-collapsed", lambda r: bool(matches(r, HEADING)))
    # Discover concrete CTA strings from the exact source catalogue, rather than
    # assuming a particular randomized set of visible recommendations.
    actions = re.findall(r'"[^"\n]+", "([^"\n]+)",\n\s*"[^"\n]+",\n\s*HomeRecommendationKind\.', SOURCE.read_text())
    assert len(actions) >= 10, "catalogue parser did not identify task CTAs"
    def visible_actions(r):
        return {a for a in actions if matches(r, a, clickable=True)}
    assert not visible_actions(collapsed), "compact deck exposes expanded CTA"
    # Start from the greeting region, not only a card, then reverse without X or Back.
    h = matches(collapsed, HEADING)[0]
    x1, y1, x2, y2 = bounds(h)
    x = (x1+x2)//2
    y = max(300, (y1+y2)//2)
    shell("input", "swipe", str(x), str(y), str(x), str(max(y-280, 120)), "280")
    expanded = obs.wait("home-expanded-up", lambda r: bool(visible_actions(r)))
    # Ensure some CTA really entered the accessibility tree, not just a text overlay.
    assert visible_actions(expanded)
    heading = matches(expanded, HEADING)[0]
    x1, y1, x2, y2 = bounds(heading)
    x, y = (x1+x2)//2, (y1+y2)//2
    shell("input", "swipe", str(x), str(y), str(x), str(min(y+280, 1740)), "280")
    obs.wait("home-collapsed-down", lambda r: bool(matches(r, HEADING)) and not visible_actions(r))
    obs.tap_named("问问 Fenver，点击输入文字，长按语音")
    keyboard = obs.wait("home-ime-title-visible", lambda r: ime_visible() and bool(matches(r, HEADING)))
    assert not visible_actions(keyboard)
    shell("input", "keyevent", "KEYCODE_BACK")
    obs.wait("home-ime-dismissed", lambda r: not ime_visible() and bool(matches(r, HEADING)))
    log_rows = [json.loads(row) for row in log.read_text().splitlines()]
    assert not any(row["method"] != "GET" and row["path"] != "/v1/sessions" for row in log_rows), "unexpected synthetic write occurred"
    assert not any(row["path"].startswith("/v1/chat") for row in log_rows), "gesture unexpectedly sent a chat"
    return obs.steps


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--new", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    try:
        steps = run(a.old, a.new, a.out)
        (a.out / "result.json").write_text(json.dumps(dict(status="passed", steps=steps, device="API30 disposable AOSP emulator", physical=False), indent=2))
    except Exception as e:
        (a.out / "result.json").write_text(json.dumps(dict(status="failed", error=str(e), physical=False), indent=2))
        raise


if __name__ == "__main__":
    main()
