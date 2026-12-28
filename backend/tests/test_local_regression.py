"""Standalone CLI tests using a disposable local Git repository."""

import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "backend/local_regression.py"
TOOL = runpy.run_path(str(SCRIPT))


class AdviceTests(unittest.TestCase):
    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                       capture_output=True)

    def setUp(self):
        # Keep inherited Git worktree/index settings away from fixture commits.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for files in TOOL["GROUPS"].values():
            for path in files:
                file = self.root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
        self.script = self.root / "backend/local_regression.py"
        shutil.copyfile(SCRIPT, self.script)
        self.ranking = self.root / "backend/app/memory/ranking.py"

    def init_git(self):
        self.git("init")
        self.commit()
        self.base = self.oid("HEAD")

    def oid(self, ref):
        return subprocess.check_output(["git", "rev-parse", ref], cwd=self.root,
                                       env=self.env, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                 "commit", "-m", "fixture")

    def advice(self, *args, code=0, backend=False):
        proc = subprocess.run([sys.executable, self.script, *args],
                              cwd=self.script.parent if backend else self.root,
                              env=self.env, text=True, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        if code == 2:
            self.assertIn(TOOL["FULL"], proc.stdout)
            self.assertNotIn("Partial", proc.stdout)
        return proc.stdout

    def test_mappings_exist_and_manual_modes_agree(self):
        seen = set()
        for name, files in TOOL["GROUPS"].items():
            expected = self.advice("--module", name).splitlines()[-1]
            for path in files:
                self.assertTrue((ROOT / path).is_file(), path)
                self.assertNotIn(path, seen)
                seen.add(path)
                self.assertEqual(self.advice("--paths", path).splitlines()[-1], expected)
                if path.startswith("backend/tests/"):
                    self.assertIn(path, expected)

    def test_unknown_mixed_and_missing(self):
        self.advice("--module", "unknown", code=2)
        self.advice("--paths", "backend/app/memory/ranking.py.bak", code=2)
        self.advice("--paths", "backend/app/task_router.py",
                    "backend/app/memory/ranking.py", code=2)
        self.advice("--paths", "backend/app/task_router.py", "README.md", code=2)
        (self.root / "backend/tests/test_memory_ranking.py").rename(self.root / "old")
        self.advice("--module", "memory-ranking", code=2)

    def test_git_failure(self):
        self.advice(code=2)

    def test_working_tree(self):
        self.init_git()
        self.assertIn("No local changes", self.advice())
        self.ranking.write_text("change")
        self.assertIn("test_memory_ranking.py", self.advice())
        self.git("add", ".")
        self.assertIn("test_memory_ranking.py", self.advice())
        (self.root / "unknown file").touch()
        self.advice(code=2)

    def test_rename_from_unknown(self):
        self.ranking.rename(self.root / "old.py")
        self.init_git()
        self.git("mv", "old.py", "backend/app/memory/ranking.py")
        self.advice(code=2)

    def test_rename_to_unknown(self):
        self.init_git()
        self.git("mv", "backend/app/task_router.py", "unknown.py")
        self.advice(code=2)

    def test_staged_and_unstaged_different_modules(self):
        self.init_git()
        self.ranking.write_text("change")
        self.git("add", ".")
        (self.root / "backend/app/task_router.py").write_text("change")
        self.advice(code=2)

    def test_base_and_backend_cwd(self):
        self.init_git()
        self.assertIn("No local changes", self.advice("--base", self.base))
        self.ranking.write_text("committed")
        self.commit()
        self.assertIn("No local changes", self.advice())
        output = self.advice("--base", self.base, backend=True)
        self.assertIn("test_memory_ranking.py", output)
        self.assertIn(str(self.root.resolve()), output)
        self.assertEqual(output, self.advice("--base", self.base))
        # Even undoing the committed change locally must retain the committed path.
        self.ranking.write_text("")
        self.assertIn("test_memory_ranking.py", self.advice("--base", self.base))
        (self.root / "backend/app/task_router.py").write_text("local")
        self.advice("--base", self.base, code=2)
        self.git("add", ".")
        self.advice("--base", self.base, code=2)

    def test_base_unknown_and_untracked(self):
        self.init_git()
        self.ranking.write_text("committed")
        self.commit()
        (self.root / "unknown").touch()
        self.advice("--base", self.base, code=2)
        self.commit()
        self.advice("--base", self.base, code=2)

    def test_invalid_bases(self):
        self.init_git()
        for base in ("HEAD", self.base[:8], "0" * 40, self.oid("HEAD^{tree}"),
                     self.oid("HEAD:backend/local_regression.py")):
            self.advice("--base", base, code=2)

    def test_schedule_and_shared_paths(self):
        page = "backend/app/web/static/schedule-page.js"
        self.assertIn("test_schedule_ui_contract.py", self.advice("--paths", page))
        for path in ("backend/app/web/static/app.js", "android-native/build.gradle.kts"):
            self.advice("--paths", page, path, code=2)
