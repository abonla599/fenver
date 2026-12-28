"""Source-only CA preparation, no emulator, no Android trust mutation."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import prepare_avd_trust_source as plan
import trusted_fixture
import check_avd_build_resources as resources


class SourcePreparation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="fenver-source-prep-tests-")
        cls.bundle = Path(cls.temp.name) / "bundle"
        trusted_fixture.prepare(cls.bundle)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix="fenver-source-plan-")
        self.addCleanup(self.work.cleanup)
        self.base = Path(self.work.name)
        self.root = self.base / "conscrypt"
        self.root.mkdir()
        self.run_git("init", "-q")
        (self.root / plan.CERT_DIR).mkdir(parents=True)
        (self.root / plan.CERT_DIR / "existing.0").write_text("fixture only\n")
        (self.root / plan.APEX_BP).write_text(
            'apex {\n    name: "com.android.conscrypt",\n' + plan.ANCHOR +
            '    ],\n}\n')
        (self.root / plan.CERT_BP).write_text(
            'ca_certificates_apex {\n    src_dir: "files",\n'
            '    module_name_prefix: "target-cacert-apex-",\n}\n')
        self.commit()
        self.pins = patch.multiple(plan, SOURCE_HEAD=self.head(), SOURCE_DIGESTS={
            name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            for name in (plan.APEX_BP, plan.CERT_BP)})
        self.pins.start()
        self.addCleanup(self.pins.stop)
        self.output = self.base / "overlay"

    def run_git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.PIPE)

    def commit(self):
        self.run_git("add", ".")
        self.run_git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "commit", "-q", "-m", "synthetic source")

    def head(self):
        return self.run_git("rev-parse", "HEAD").decode().strip()

    def prepare(self, cert=None, output=None):
        return plan.source_patch(self.root, cert or self.bundle / "ca.pem", output or self.output)

    def test_only_public_cert_and_apex_list_in_patch_source_unchanged(self):
        original = (self.root / plan.APEX_BP).read_bytes()
        result = self.prepare()
        self.assertEqual(result["state"], "SOURCE_PATCH_CHECKED_ONLY_NOT_BUILT_OR_BOOTED")
        self.assertEqual(self.run_git("status", "--porcelain"), b"")
        self.assertEqual(original, (self.root / plan.APEX_BP).read_bytes())
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {"source-evidence.json", "public-ca-source.patch"})
        patch_file = self.output / "public-ca-source.patch"
        raw = patch_file.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), result["source_patch_sha256"])
        self.assertNotIn(b"PRIVATE KEY", raw)
        self.assertNotIn(b"server.key", raw)
        self.assertEqual(json.loads((self.output / "source-evidence.json").read_text()), result)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        self.run_git("apply", "--check", str(patch_file))
        # Apply only in this synthetic disposable source fixture (not an image).
        self.run_git("apply", str(patch_file))
        cert = self.root / result["public_ca_source_path"]
        self.assertEqual(cert.read_bytes(), (self.bundle / "ca.pem").read_bytes())
        self.assertEqual(hashlib.sha256(cert.read_bytes()).hexdigest(), result["ca_pem_sha256"])
        filename = cert.name
        self.assertEqual(result["expected_runtime_ca_path"], "/apex/com.android.conscrypt/cacerts/" + filename)
        self.assertIn(f'"target-cacert-apex-{filename}",'.encode(), (self.root / plan.APEX_BP).read_bytes())
        self.assertEqual(hashlib.sha256((self.root / plan.APEX_BP).read_bytes()).hexdigest(),
                         result["patched_apex_bp_sha256"])

    def test_dirty_source_never_produces_patch(self):
        (self.root / plan.APEX_BP).write_text("unexpected\n")
        with self.assertRaisesRegex(ValueError, "not clean"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_untracked_source_never_produces_patch(self):
        (self.root / "untracked").write_text("fixture")
        with self.assertRaisesRegex(ValueError, "not clean"):
            self.prepare()

    def test_wrong_source_commit_never_produces_patch(self):
        (self.root / "tracked").write_text("fixture")
        self.commit()
        with self.assertRaisesRegex(ValueError, "revision"):
            self.prepare()

    def test_mismatched_pinned_apex_input_never_produces_patch(self):
        plan.SOURCE_DIGESTS = dict(plan.SOURCE_DIGESTS, **{plan.APEX_BP: "0"*64})
        with self.assertRaisesRegex(ValueError, "unexpected Conscrypt source file"):
            self.prepare()

    def test_collision_does_not_replace_existing_root(self):
        _, name, _ = plan.fixture_public_ca(self.bundle / "ca.pem")
        original = self.root / plan.CERT_DIR / (name.split(".")[0] + ".1")
        original.write_text("other root")
        self.commit()
        with patch.object(plan, "SOURCE_HEAD", self.head()):
            with self.assertRaisesRegex(ValueError, "collision"):
                self.prepare()
        self.assertEqual(original.read_text(), "other root")
        self.assertFalse(self.output.exists())

    def test_missing_profile_module_never_produces_patch(self):
        cert_bp = self.root / plan.CERT_BP
        cert_bp.write_text("unrecognized module")
        self.commit()
        altered = dict(plan.SOURCE_DIGESTS, **{plan.CERT_BP: hashlib.sha256(cert_bp.read_bytes()).hexdigest()})
        with patch.multiple(plan, SOURCE_HEAD=self.head(), SOURCE_DIGESTS=altered):
            with self.assertRaisesRegex(ValueError, "module shape"):
                self.prepare()

    def test_duplicate_module_never_produces_patch(self):
        _, name, _ = plan.fixture_public_ca(self.bundle / "ca.pem")
        apex_bp = self.root / plan.APEX_BP
        apex_bp.write_text(apex_bp.read_text().replace("    ],", f'        "target-cacert-apex-{name}",\n    ],'))
        self.commit()
        altered = dict(plan.SOURCE_DIGESTS, **{plan.APEX_BP: hashlib.sha256(apex_bp.read_bytes()).hexdigest()})
        with patch.multiple(plan, SOURCE_HEAD=self.head(), SOURCE_DIGESTS=altered):
            with self.assertRaisesRegex(ValueError, "already present"):
                self.prepare()

    def other_ca(self, data):
        p = self.base / "ca.pem"
        p.write_bytes(data)
        return p

    def test_leaf_and_private_key_never_enter_overlay(self):
        with self.assertRaises(ValueError):
            self.prepare(self.other_ca((self.bundle / "server.key").read_bytes()))
        with self.assertRaises(ValueError):
            self.prepare(self.other_ca((self.bundle / "server.pem").read_bytes()))
        self.assertFalse(self.output.exists())

    def test_extra_pem_rejected(self):
        raw = (self.bundle / "ca.pem").read_bytes()
        with self.assertRaises(ValueError):
            self.prepare(self.other_ca(raw + raw))
        self.assertFalse(self.output.exists())

    def test_symlink_public_cert_rejected(self):
        link = self.base / "ca.pem"
        link.symlink_to(self.bundle / "ca.pem")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.prepare(link)
        self.assertFalse(self.output.exists())

    def test_expired_or_nearly_expired_root_rejected(self):
        cert = self.bundle / "ca.pem"
        raw = plan.openssl(cert.parent, "x509", "-in", "ca.pem", "-noout", "-enddate").decode().strip()
        end = plan.ssl.cert_time_to_seconds(raw.split("=", 1)[1])
        for now in (end - 1, end + 1):
            with patch.object(plan.time, "time", return_value=now):
                with self.assertRaisesRegex(ValueError, "expired"):
                    self.prepare(cert)
        self.assertFalse(self.output.exists())

    def test_only_fresh_output_outside_source(self):
        self.output.mkdir()
        sentinel = self.output / "sentinel"
        sentinel.write_text("do not touch")
        with self.assertRaisesRegex(ValueError, "fresh output"):
            self.prepare()
        with self.assertRaisesRegex(ValueError, "fresh output"):
            self.prepare(output=self.root / "overlay")
        self.assertEqual(sentinel.read_text(), "do not touch")

    def test_failed_output_write_cleans_only_new_output(self):
        actual = Path.open
        def open_path(path, *args, **kwargs):
            if path == self.output / "source-evidence.json":
                raise OSError("synthetic write failure")
            return actual(path, *args, **kwargs)
        with patch.object(Path, "open", open_path):
            with self.assertRaisesRegex(OSError, "synthetic write failure"):
                self.prepare()
        self.assertFalse(self.output.exists())

    def test_failed_git_apply_check_leaves_no_output(self):
        actual = plan.git
        def run(root, *args, **kwargs):
            if args[:2] == ("apply", "--check"):
                raise ValueError("git check refused")
            return actual(root, *args, **kwargs)
        with patch.object(plan, "git", run):
            with self.assertRaisesRegex(ValueError, "check refused"):
                self.prepare()
        self.assertFalse(self.output.exists())


class BuildResourceScreen(unittest.TestCase):
    def test_standard_hosted_runner_reference_stays_blocked(self):
        result = resources.resource_screen(14 * 10**9, 16 * 10**9, True)
        self.assertEqual(result["status"], "BLOCKED_RESOURCE_SCREEN")
        self.assertEqual(result["blockers"], ["FULL_AOSP_REFERENCE_DISK_NOT_MET",
                                             "FULL_AOSP_REFERENCE_RAM_NOT_MET"])
        self.assertFalse(result["image_built"])
        self.assertFalse(result["app_tls_verified"])
        self.assertFalse(result["physical_device_verified"])

    def test_resources_alone_never_prove_image_or_boot(self):
        result = resources.resource_screen(resources.REFERENCE_DISK_BYTES,
                                           resources.REFERENCE_RAM_BYTES, True)
        self.assertEqual(result["status"], "RESOURCE_SCREEN_ONLY_NOT_BUILT_OR_BOOTED")
        self.assertEqual(result["blockers"], [])
        for key in ("image_built", "image_booted", "app_tls_verified", "physical_device_verified"):
            self.assertFalse(result[key])

    def test_missing_kvm_blocks_combined_build_and_boot_screen(self):
        result = resources.resource_screen(resources.REFERENCE_DISK_BYTES,
                                           resources.REFERENCE_RAM_BYTES, False)
        self.assertEqual(result["blockers"], ["KVM_NOT_ACCESSIBLE_FOR_AVD_BOOT"])

    def test_visible_available_memory_must_be_reported_unambiguously(self):
        self.assertEqual(resources.available_ram("MemTotal: 6000 kB\nMemAvailable: 1234 kB\n"), 1234 * 1024)
        for invalid in ("", "MemTotal: 100 kB", "MemAvailable: 1 kB\nMemAvailable: 2 kB", "MemAvailable: unknown"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                resources.available_ram(invalid)

    def test_invalid_capacity_rejected(self):
        for inputs in ((-1, 10, True), (10, -1, True), (10, 10, 1), (True, 10, True)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                resources.resource_screen(*inputs)

    def test_real_screen_on_existing_path_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            sentinel = directory / "sentinel"
            sentinel.write_text("keep")
            result = resources.check(directory)
            self.assertIsInstance(result["free_disk_bytes"], int)
            self.assertIsInstance(result["visible_available_ram_bytes"], int)
            self.assertEqual(list(directory.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
