"""Host-only journey checks. No measurements are generated here."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "android-native/tests/ime-capture/capture.py"


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


capture = module(SCRIPT)


def cli(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                          capture_output=True, timeout=10)


@pytest.fixture
def inputs(tmp_path):
    apk = tmp_path / "synthetic.bin"
    apk.write_bytes(b"synthetic bytes only")
    receipt = dict(capture_kind="synthetic", device_label="fixture", ime_package="synthetic.ime",
                   ime_version="1", refresh_hz=60, measurement_conditions="synthetic only",
                   app_version="fixture", app_commit="a" * 40,
                   apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest(),
                   fixture_sha256=hashlib.sha256(capture.fixture()).hexdigest(),
                   benchmark_version="1.3.4", target_package=capture.TARGET,
                   rounds=[dict(phase=phase, index=i, states=["composer:hidden",
                           "composer:visible", "composer:hidden"])
                           for phase in ("warmup", "measure") for i in range(1, 6)])
    return receipt, apk


def test_prepare(tmp_path):
    out = tmp_path / "fixture.json"
    assert cli("prepare", out).returncode == 0
    data = out.read_bytes()
    assert data == capture.fixture()
    assert hashlib.sha256(data).hexdigest() == "5d7b2683fb29ee9c6603382a7196ee2b42ee9388741c27e23ef103f53ec3f9c0"
    plan = json.loads(data)
    assert len(plan["messages"]) == 120
    origin = hashlib.sha256(b"https://127.0.0.1:18443").hexdigest()[:24]
    assert plan["target_package"] == f"xyz.fenever.assistant.native.staging.p{origin}.imebench"
    assert cli("prepare", out).returncode == 2 and out.read_bytes() == data


@pytest.mark.parametrize("field,value", [
    ("target_package", "xyz.fenever.assistant.native"), ("fixture_sha256", "1" * 64),
    ("apk_sha256", "b" * 64), ("benchmark_version", "latest"), ("rounds", []),
    ("capture_kind", "unknown"), ("benchmark_name", "other"), ("serial", "unknown"),
])
def test_scope(inputs, field, value):
    receipt, apk = inputs
    with pytest.raises(ValueError):
        capture.metadata(dict(receipt, **{field: value}), apk, b"synthetic")


def test_keyboard_cycle(inputs):
    receipt, apk = inputs
    meta = capture.metadata(receipt, apk, b"synthetic")
    assert meta["benchmark_json_sha256"] == hashlib.sha256(b"synthetic").hexdigest()
    assert meta["capture_kind"] == "synthetic"
    receipt["rounds"][5]["states"][1] = "composer:hidden"
    with pytest.raises(ValueError):
        capture.metadata(receipt, apk, b"synthetic")


def test_pack(tmp_path, inputs):
    receipt, apk = inputs
    out = tmp_path / "bundle.zip"
    comparator = ROOT / "tools/compare_android_frame_evidence.py"
    if not comparator.exists():
        run = cli("pack", apk, apk, apk, out)
        assert run.returncode == 2 and b"requires" in run.stderr and not out.exists()
        return

    # Reuse the separately delivered comparator's synthetic sample, never a device report.
    samples = module(Path(__file__).with_name("test_android_frame_evidence.py"))

    def configure(doc):
        doc["benchmarks"][0].update(className=capture.CLASS, name=capture.METHOD,
                                    params={}, warmupIterations=5)

    report, _ = samples.write_pair(tmp_path, "baseline", change=configure)
    original = report.read_bytes()
    log = tmp_path / "receipt.json"
    log.write_bytes(capture.encode(receipt))
    assert cli("pack", report, log, apk, out).returncode == 0
    assert cli("pack", report, log, apk, out).returncode == 2
    with zipfile.ZipFile(out) as archive:
        assert archive.read("report.json") == original == report.read_bytes()
        meta = tmp_path / "sidecar.json"
        meta.write_bytes(archive.read("report.meta.json"))
        assert archive.read("fixture.json") == capture.fixture()
    result = module(comparator).compare(report, meta, report, meta)
    assert result["status"] == "comparable" and result["evidence_kind"] == "synthetic"
    assert not result["physical_acceptance_verified"]
    for key, value in (("warmupIterations", 0), ("thermalThrottleSleepSeconds", 1),
                       ("name", "wrong"), ("sampledMetrics", {})):
        bad = json.loads(original)
        bad["benchmarks"][0][key] = value
        report.write_bytes(capture.encode(bad))
        target = tmp_path / "invalid.zip"
        assert cli("pack", report, log, apk, target).returncode == 2 and not target.exists()
