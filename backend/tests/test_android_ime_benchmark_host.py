"""Synthetic host tests only. No SDK or device needed."""
import re
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "android-native/tests/ime-capture/run-hosted.sh"
FLOW = ROOT / ".github/workflows/android-ime-benchmark-hosted.yml"


@pytest.fixture
def host(monkeypatch):
    monkeypatch.chdir(ROOT)
    body = SCRIPT.read_text().split("<<'PYTHON'\n")[1].split("\nPYTHON")[0]
    ns = {"__name__": "host_test"}
    exec(compile(body, str(SCRIPT), "exec"), ns)
    return ns


def test_boundary():
    branch = "dev/v052-hosted-ime-smoke-20261228"
    raw = FLOW.read_text()
    spec = yaml.load(raw, Loader=yaml.BaseLoader)
    assert spec["on"] == {"push": {"branches": [branch]}}
    assert spec["permissions"] == {"contents": "read"}
    job, = spec["jobs"].values()
    assert job["runs-on"] == "ubuntu-24.04"
    assert "github.event.repository.private == false" in job["if"]
    assert f"github.ref == 'refs/heads/{branch}'" in job["if"]
    assert job["steps"][0]["with"]["persist-credentials"] == "false"
    for step in job["steps"]:
        if "uses" in step:
            assert re.fullmatch(r"(actions/checkout|actions/setup-java|gradle/actions/setup-gradle)@[\da-f]{40}", step["uses"])
        else:
            subprocess.run(["bash", "-n"], input=step["run"], text=True, check=True)
    for token in ("sudo unshare --net", "ip link set lo up", 'runuser -u "$1" -- env -i',
                  "system-images;android-34;default;x86_64", "test -c /dev/kvm"):
        assert token in raw
    for token in ("suppressErrors", "assembleRelease", "connectedImeBenchmark", "am instrument",
                  "setenforce", "disable-verity", "secrets.", "upload-artifact", "adb root"):
        assert token not in raw + SCRIPT.read_text()


def test_entry_refuses_local():
    result = subprocess.run(["bash", str(SCRIPT), "run"], env={"PATH": "/usr/bin:/bin"},
                            capture_output=True, text=True, timeout=5)
    assert result.returncode and "hosted only" in result.stderr


@pytest.mark.parametrize("links,v4,v6", [
    ("1: lo: <UP>\n2: eth0: <UP>", "", ""), ("1: lo: <DOWN>", "", ""),
    ("1: lo: <UP>", "default", ""), ("1: lo: <UP>", "", "default"),
])
def test_network(host, links, v4, v6):
    host["cmd"] = Mock(side_effect=[links, v4, v6])
    with pytest.raises(ValueError):
        host["network"]()


def test_failed_query(host):
    host["cmd"] = Mock(side_effect=["1: lo: <UP>", "", subprocess.CalledProcessError(1, "ip")])
    with pytest.raises(subprocess.CalledProcessError):
        host["network"]()


@pytest.mark.parametrize("devices,qemu,api,avd,accounts,packages", [
    ("usb\tdevice", "1", "34", "fenver_ci_api34", "Accounts: 0", "package:android"),
    ("emulator-5554\tdevice\nusb\tdevice", "1", "34", "fenver_ci_api34", "Accounts: 0", "package:android"),
    ("emulator-5554\tdevice", "0", "34", "fenver_ci_api34", "Accounts: 0", "package:android"),
    ("emulator-5554\tdevice", "1", "33", "fenver_ci_api34", "Accounts: 0", "package:android"),
    ("emulator-5554\tdevice", "1", "34", "other", "Accounts: 0", "package:android"),
    ("emulator-5554\tdevice", "1", "34", "fenver_ci_api34", "Accounts: 1", "package:android"),
    ("emulator-5554\tdevice", "1", "34", "fenver_ci_api34", "Accounts: 0", "package:xyz.fenever.assistant.native"),
])
def test_device(host, devices, qemu, api, avd, accounts, packages):
    with pytest.raises(ValueError):
        host["device"](devices, qemu, api, avd, accounts, packages)


def test_identity(host):
    cert = "a" * 64
    signer = f"Signer #1 certificate SHA-256 digest: {cert}"
    target = host["TARGET"]
    validate = host["identity"]
    validate(target, target, signer, cert, host["fixture"](), set())
    for actual, sig, data, permissions in [
        ("xyz.fenever.assistant.native", signer, host["fixture"](), set()),
        (target, signer.replace(cert, "b"*64), host["fixture"](), set()),
        (target, signer+"\n"+signer, host["fixture"](), set()),
        (target, signer, b"", set()),
        (target, signer, host["fixture"](), {"android.permission.INTERNET"}),
    ]:
        with pytest.raises(ValueError):
            validate(target, actual, sig, cert, data, permissions)


def xml(host, state, text="", session="deadbeef", package=None, draft_probe=False):
    desc = host["HASH"] + "/" + session + "-1234-4123-abcd-0123456789ab/composer:" + state
    if draft_probe:
        desc += "/draft:" + str(len(text)) + ":" + host["digest"](text.encode())
    return (f'<hierarchy><node package="{package or host["TARGET"]}" content-desc="{desc}" '
            f'class="android.widget.EditText" text="{text}" enabled="true" focused="true" '
            'bounds="[10,20][30,60]"/></hierarchy>')


@pytest.mark.parametrize("fault", [
    None, "missing", "duplicate", "changed", "wrong_package", "wrong_fixture",
    "not_shown", "lost_draft", "wrong_draft", "wrong_hash", "not_hidden", "replay",
])
def test_journey(host, fault):
    draft = "610250"
    frames = [xml(host, "hidden", draft_probe=True), xml(host, "visible", draft_probe=True),
              xml(host, "visible", draft, draft_probe=True), xml(host, "hidden", draft, draft_probe=True)]
    if fault == "missing":
        frames[-1] = "<hierarchy/>"
    elif fault == "duplicate":
        frames[1] = "<root>" + frames[1] * 2 + "</root>"
    elif fault == "changed":
        frames[-1] = xml(host, "hidden", draft, "beefbeef", draft_probe=True)
    elif fault == "wrong_package":
        frames[1] = xml(host, "visible", package="other", draft_probe=True)
    elif fault == "wrong_fixture":
        frames[1] = frames[1].replace(host["HASH"], "0"*64)
    elif fault == "not_shown":
        frames[1] = frames[0]
    elif fault == "lost_draft":
        frames[-1] = frames[0]
    elif fault == "wrong_draft":
        frames[-1] = xml(host, "hidden", "610251", draft_probe=True)
    elif fault == "wrong_hash":
        frames[-1] = frames[-1].replace(host["digest"](draft.encode()), "0"*64)
    elif fault == "not_hidden":
        frames[-1] = frames[2]
    used = {"deadbeef-1234-4123-abcd-0123456789ab"} if fault == "replay" else set()
    stream = iter(frames)

    def shell(*args):
        if args[0] == "cat":
            return next(stream, "<hierarchy/>")

    host["shell"] = Mock(side_effect=shell)
    host["time"] = Mock()
    host["time"].monotonic.side_effect = iter(range(100))
    if fault:
        with pytest.raises(ValueError):
            host["journey"](used, draft)
    else:
        row = host["journey"](used, draft)
        assert row["states"] == ["composer:hidden", "composer:visible", "composer:visible", "composer:hidden"]
        assert row["text_lengths"] == [0, 0, 6, 6]
        calls = [c.args for c in host["shell"].call_args_list if c.args[0] == "input"]
        assert calls == [("input", "tap", "20", "40"), ("input", "text", draft),
                         ("input", "keyevent", "KEYCODE_BACK")]


def test_preexisting_device_never_boots(host, tmp_path):
    host["cmd"] = Mock(side_effect=["1: lo: <LOOPBACK,UP,LOWER_UP>", "", "", "",
                                    "List of devices attached\nemulator-5554\tdevice"])
    host["subprocess"] = Mock()
    with pytest.raises(ValueError, match="pre-existing"):
        host["run"](tmp_path, {})
    host["subprocess"].Popen.assert_not_called()


@pytest.mark.parametrize("fault", ["unknown", "product", "extra_account", "ok"])
def test_installed_inventory(host, fault):
    accounts = "Accounts: 0"
    packages = "package:android\npackage:" + host["TARGET"]
    if fault == "unknown":
        accounts = ""
    if fault == "extra_account":
        accounts += "\nAccounts: 1"
    if fault == "product":
        packages += "\npackage:xyz.fenever.assistant"
    args = ("emulator-5554\tdevice", "1", "34", "fenver_ci_api34", accounts, packages, True)
    if fault == "ok":
        host["device"](*args)
    else:
        with pytest.raises(ValueError):
            host["device"](*args)


def test_mismatched_installed_apk_prevents_ui(host, tmp_path):
    host["guard"] = Mock()
    host["adb"] = Mock(return_value="Success")
    host["shell"] = Mock(side_effect=["package:/data/app/~~id/pkg/base.apk", "a"*64 + "  base.apk"])
    host["journey"] = Mock()
    with pytest.raises(ValueError, match="installed APK"):
        host["smoke"](Mock(), tmp_path, {"target": "b"*64})
    host["journey"].assert_not_called()


@pytest.mark.parametrize("attribute,replacement,expected", [
    ('class="android.widget.EditText"', 'class="android.widget.TextView"', "class=android.widget.TextView"),
    ('class="android.widget.EditText"', 'class="unknown.private.class"', "class=other"),
    ('enabled="true"', 'enabled="false"', "enabled=false"),
    ('package="xyz.fenever.assistant.offline"', 'package="unknown.private.app"', "package_match=false"),
])
def test_wrong_composer_diagnostic_preserves_refusal(host, attribute, replacement, expected):
    raw = xml(host, "hidden", text="SENSITIVE_SENTINEL")
    if attribute.startswith("package="):
        attribute = f'package="{host["TARGET"]}"'
    assert attribute in raw
    raw = raw.replace(attribute, replacement)
    host["shell"] = Mock(return_value=raw)
    with pytest.raises(ValueError, match="wrong composer") as err:
        host["observe"]("hidden", "")
    assert expected in str(err.value)
    assert "SENSITIVE_SENTINEL" not in str(err.value) and "unknown.private.app" not in str(err.value)
    assert "unknown.private.class" not in str(err.value)


def test_compose_view_probe_with_exact_marker_and_draft(host):
    # The actual Android 14 run reported the exact target's marker under
    # android.view.View (no editable descendants) before the initial tap.
    draft = "610250"
    frames = [xml(host, "hidden", draft_probe=True), xml(host, "visible", draft_probe=True),
              xml(host, "visible", draft, draft_probe=True), xml(host, "hidden", draft, draft_probe=True)]
    frames = iter(frame.replace("android.widget.EditText", "android.view.View") for frame in frames)

    def shell(*args):
        if args[0] == "cat":
            return next(frames, "<hierarchy/>")

    host["shell"] = Mock(side_effect=shell)
    host["time"] = Mock()
    host["time"].monotonic.side_effect = iter(range(100))
    row = host["journey"](set(), draft)
    assert row["states"] == ["composer:hidden", "composer:visible", "composer:visible", "composer:hidden"]
    assert row["text_lengths"] == [0, 0, 6, 6]


@pytest.mark.parametrize("clazz,accept", [("android.view.View", True), ("android.widget.EditText", False)])
def test_focus_from_compose_gated_marker_not_unfocused_editable(host, clazz, accept):
    raw = xml(host, "visible").replace("android.widget.EditText", clazz).replace('focused="true"', 'focused="false"')
    host["shell"] = Mock(return_value=raw)
    session = "deadbeef-1234-4123-abcd-0123456789ab"
    if accept:
        assert host["observe"]("visible", "", session)[1] == "composer:visible"
    else:
        with pytest.raises(ValueError, match="lost focus"):
            host["observe"]("visible", "", session)


@pytest.mark.parametrize("mutation", [
    ('focused = it.isFocused', 'focused = true'),
    ('if (focused) started = true', 'if (focused) started = false'),
    ('if (atEnd && (focused || (!started && probe.state == "hidden")))', 'if (true)'),
])
def test_probe_focus_contract_rejects_fixture_drift(host, mutation):
    raw = host["PROBE_SOURCE"].read_text()
    assert host["probe_focus_contract"](raw)
    assert mutation[0] in raw
    with pytest.raises(ValueError, match="focus probe source changed"):
        host["probe_focus_contract"](raw.replace(*mutation))


def test_draft_view_attests_actual_state_when_xml_text_is_empty(host):
    import hashlib
    session = "deadbeef-1234-4123-abcd-0123456789ab"
    state = "610250"
    marker = "/draft:6:" + hashlib.sha256(state.encode()).hexdigest()
    raw = xml(host, "visible").replace("/composer:visible", "/composer:visible" + marker)
    raw = raw.replace("android.widget.EditText", "android.view.View")
    host["shell"] = Mock(return_value=raw)
    assert host["observe"]("visible", state, session, draft_probe=True)[4] == 6


def test_real_temporary_draft_patch_binds_textfield_value(host, tmp_path, monkeypatch):
    import sys
    source = tmp_path / "OfflineActivity.kt"
    original = host["PROBE_SOURCE"].read_text()
    source.write_text(original)
    patcher = SCRIPT.read_text().split("<<'DRAFT'\n")[1].split("\nDRAFT")[0]
    monkeypatch.setattr(sys, "argv", ["draft", str(source)])
    exec(compile(patcher, str(SCRIPT), "exec"), {"__name__": "__main__"})
    draft = source.read_text()
    assert host["probe_focus_contract"](draft, draft_source=True) == host["probe_focus_contract"](original)
    with pytest.raises(ValueError, match="draft state probe source changed"):
        host["probe_focus_contract"](draft.replace("draft.text.toByteArray(Charsets.UTF_8)", '"610250".toByteArray(Charsets.UTF_8)'), draft_source=True)
