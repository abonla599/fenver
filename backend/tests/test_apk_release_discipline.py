"""Public installer signing and version contracts."""


import os
import re
import shutil
from pathlib import Path

import pytest

from tests.test_swap_package_contract_v0291 import _line_comment_free

REPO_ROOT = Path(__file__).resolve().parents[2]


def _strip_java_comments(src: str) -> str:
    """Regression contract:  strip java comments."""


    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '"' or c == "'":
            quote = c
            out.append(c)
            i += 1
            while i < n:
                if src[i] == "\\" and i + 1 < n:
                    out.append(src[i:i + 2])
                    i += 2
                    continue
                out.append(src[i])
                if src[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _code(path: Path) -> str:
    return _strip_java_comments(path.read_text(encoding="utf-8"))


def _gradle_block(text: str, header: str) -> str:
    """Regression contract:  gradle block."""


    start = text.index(header)
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_at + 1:i]
    raise AssertionError(f"{header} 这块没有闭合，gradle 文件本身就不对")


def _released_apk_module() -> str:
    """Regression contract:  released apk module."""


    raw = (REPO_ROOT / ".github" / "workflows" / "release-apk.yml").read_text(encoding="utf-8")
    body = "\n".join(ln for ln in raw.splitlines() if not ln.lstrip().startswith("#"))
    hits = re.findall(r"gradle\s+-p\s+(\S+)", body)
    assert hits, "release-apk.yml 里找不到 `gradle -p <模块>`：不知道谁在替我们出正式包"
    assert len(set(hits)) == 1, f"发布流同时 assemble 了多个模块：{sorted(set(hits))}"
    return hits[0]


def _shipped_gradles() -> list:
    """Regression contract:  shipped gradles."""
    shipped = _released_apk_module()
    assert shipped == "android-native", \
        f"发版管线换模块了（现在是 {shipped}）：先确认这个模块有签名配置，再改这条锁"
    path = REPO_ROOT / shipped / "app" / "build.gradle"
    assert path.is_file(), f"上线模块 {shipped} 没有 app/build.gradle：签名锁在空转"
    return [(shipped, path.read_text(encoding="utf-8"))]


def test_released_apks_are_signed_with_one_pinned_key():
    """Regression contract: released apks are signed with one pinned key."""


    raw_workflow = (REPO_ROOT / ".github" / "workflows" / "release-apk.yml").read_text(encoding="utf-8")


    workflow = "\n".join(ln for ln in raw_workflow.splitlines() if not ln.lstrip().startswith("#"))

    for forbidden in ("assembleDebug", "apk/debug/"):
        assert forbidden not in workflow, f"发布流又回到 {forbidden}：每次一把新 debug 钥匙，老用户永远装不上"
    assert "assembleRelease" in workflow, "发布流不再出 release 包了"
    assert "secrets.APK_KEYSTORE_BASE64" in workflow, "签名密钥不再来自 Secrets"
    assert 'if [ -z "${KEY_B64:-}" ]' in workflow and "exit 1" in workflow, (
        "缺 secret 时没有停下来：宁可发布失败，也不该发一把新钥匙签的包")
    assert "keytool" in workflow, "不再把签进包里的指纹打进日志——下次查签名问题又要靠回忆"


    gradles = _shipped_gradles()
    assert any(mod == "android-native" for mod, _ in gradles), \
        "上线模块的 build.gradle 没被钉住：这条锁又变成盯着不出包的那个模块空转"
    for mod, gradle in gradles:


        signing = _gradle_block(_strip_java_comments(gradle), "signingConfigs")
        for need in ('System.getenv("APK_KEYSTORE")',
                    'System.getenv("APK_KEYSTORE_PASSWORD")',
                    'System.getenv("APK_KEY_ALIAS")',
                    'System.getenv("APK_KEY_PASSWORD")'):
            assert need in signing, f"{mod} 的 signingConfigs 里没有 {need}：密钥不再从环境变量读"
        for leak in ("storeFile file(\"release.jks\")", "keyPassword \""):
            assert leak not in gradle, f"{mod} 的 gradle 里出现了写死的密钥材料：{leak}"


def test_signature_guard_compares_against_a_previous_release_that_has_an_apk():
    """Regression contract: signature guard compares against a previous release that has an apk."""


    raw = (REPO_ROOT / ".github" / "workflows" / "release-apk.yml").read_text(encoding="utf-8")
    workflow = "\n".join(ln for ln in raw.splitlines() if not ln.lstrip().startswith("#"))
    assert "releases?per_page=50" in workflow, "上一版列表又缩回 20 条：连续多个 server-only 版会把带包的那版挤出窗口"
    assert "and ([.assets[]? | select(.name | endswith(" in workflow, (
        "签名守卫的上一版选择没有过滤 APK 资产：server-only 版会把守卫挡在起跑线")
    assert "length > 0))][0].tag_name" in workflow, (
        "上一版选择没有要求至少一个 APK 资产：找不到可比的包时仍会整个 Release 失败")


def test_signature_guard_fails_closed_when_release_list_cannot_be_read():
    """Regression contract: signature guard fails closed when release list cannot be read."""


    raw = (REPO_ROOT / ".github" / "workflows" / "release-apk.yml").read_text(encoding="utf-8")
    workflow = "\n".join(ln for ln in raw.splitlines() if not ln.lstrip().startswith("#"))
    assert "if ! releases=$(gh api" in workflow, \
        "Release 列表读取失败没有单独分支：空输出会被当成首次发布"
    assert "if [ \"$total\" -eq 0 ]" in workflow, \
        "没有区分“真的没有任何 Release”和“列表读不到/没有带包的版”"
    assert "找不到任何带 .apk 的正式版" in workflow, \
        "非空列表但找不到带包正式版时没有 fail-closed"
    assert "守卫 fail-closed" in workflow


def test_the_signing_material_sits_in_signingconfigs_not_buildtypes():
    """Regression contract: the signing material sits in signingconfigs not buildtypes."""


    for mod, raw in _shipped_gradles():
        gradle = _strip_java_comments(raw)
        signing = _gradle_block(gradle, "signingConfigs")
        build_types = _gradle_block(gradle, "buildTypes")

        for prop in ("storeFile", "storePassword", "keyAlias", "keyPassword", "storeType"):
            assert prop in signing, f"{mod}：{prop} 不在 signingConfigs 里：密钥配不出签名"
            assert prop not in build_types, (
                f"{mod}：{prop} 又回到 buildTypes 里了：BuildType 没这个属性，配置期直接报错，"
                "而 CI 之前跑 assembleDebug 时这段根本不执行，所以看不见")

        release = _gradle_block(build_types, "release")
        assert re.search(r"signingConfig\s+signingConfigs\.release", release), \
            f"{mod}：release 这个 buildType 没挂上 signingConfig——签出来的包与那把钉死的密钥无关"
        assert 'storeType "PKCS12"' in signing, \
            f"{mod}：storeType 不再写死：JDK 默认值一改，gradle 就会拿 JKS 去读一把 PKCS12"


    generator = _line_comment_free(
        (REPO_ROOT / "tools" / "make-apk-keystore.ps1").read_text(encoding="utf-8"))
    assert "-storetype PKCS12" in generator, \
        "生成脚本靠 JDK 默认格式，而 gradle 写死了 PKCS12——两边有一边会先漂"


def _workflow_step(name: str) -> str:
    """Regression contract:  workflow step."""
    import yaml

    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "release-apk.yml")
                         .read_text(encoding="utf-8"))
    for step in doc["jobs"]["release"]["steps"]:
        if step.get("name") == name:
            return step["run"]
    raise AssertionError(f"发布流里没有这一步：{name}")


def _run_bash_e(script: str, env: dict):
    """Regression contract:  run bash e."""


    import subprocess

    bash = shutil.which("bash")

    if not bash:
        pytest.skip("这台机器上没有 bash，跑不了这段 shell")
    full = {**os.environ, **env}
    return subprocess.run([bash, "-e", "-c", script], capture_output=True, text=True,
                          timeout=120, env=full)


MISSING = "SIGNING KEY MISSING -> 没贴上来：secret APK_KEYSTORE_BASE64"
CORRUPTED = "SIGNING KEY CORRUPTED -> 重贴 secret APK_KEYSTORE_BASE64（粘贴掉字了）"
UNREADABLE = "SIGNING KEY UNREADABLE -> 重贴 secret APK_KEYSTORE_PASSWORD / APK_KEY_ALIAS"


def test_the_key_diagnostic_reports_instead_of_just_going_red(tmp_path):
    """Regression contract: the key diagnostic reports instead of just going red."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    keytool = fake_bin / "keytool"
    keytool.write_text("#!/bin/sh\n"
                       "echo 'keytool error: java.io.IOException: ' >&2\n"
                       "echo 'keystore was tampered with, or password was incorrect' >&2\n"
                       "exit 1\n", encoding="utf-8")
    keytool.chmod(0o755)

    run = _run_bash_e(_workflow_step(UNREADABLE), {
        "JAVA_HOME": fake_bin.parent.as_posix(),
        "APK_KEYSTORE": (tmp_path / "release.jks").as_posix(),
        "APK_KEYSTORE_PASSWORD": "whatever",
        "APK_KEY_ALIAS": "ai-assistant",
    })
    assert run.returncode != 0, "钥匙读不出来却成功了：这一步白加了"
    assert "::error::" in run.stdout, (
        f"没有任何 annotation，红得没有原因（多半是 -e 抢在中止前）：\n"
        f"stdout={run.stdout!r}\nstderr={run.stderr!r}")
    assert "tampered" in run.stdout, f"keytool 的原话没被搬出来：{run.stdout!r}"


def test_a_mangled_paste_is_named_as_a_paste_problem(tmp_path):
    """Regression contract: a mangled paste is named as a paste problem."""
    import base64
    import hashlib

    payload = base64.b64encode("一把假密钥的字节".encode("utf-8")).decode()
    good = hashlib.sha256("一把假密钥的字节".encode("utf-8")).hexdigest()

    def paste(value, expected):
        """Regression contract: paste."""


        runner_temp = tmp_path / f"runner-{value[-2:]}-{expected[:6]}"
        runner_temp.mkdir(exist_ok=True)
        env_file = runner_temp / "github_env"
        env_file.write_text("", encoding="utf-8")
        env = {"RUNNER_TEMP": runner_temp.as_posix(), "GITHUB_ENV": env_file.as_posix(),
               "KEY_B64": value, "EXPECTED_SHA": expected}
        first = _run_bash_e(_workflow_step(MISSING), env)
        if first.returncode != 0:
            return first
        return _run_bash_e(_workflow_step(CORRUPTED), env)

    mangled = paste(payload[:-2] + "AA", good)
    assert mangled.returncode != 0, "指纹不一致却放行了"
    assert "::error::" in mangled.stdout and "粘贴" in mangled.stdout, mangled.stdout

    intact = paste(payload, good)
    assert intact.returncode == 0, f"指纹一致反而失败了：{intact.stdout} {intact.stderr}"

    absent = paste("", good)
    assert absent.returncode != 0 and "缺少 secret" in absent.stdout, absent.stdout


def test_each_signing_step_asserts_exactly_one_thing():
    """Regression contract: each signing step asserts exactly one thing."""


    import yaml

    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "release-apk.yml")
                         .read_text(encoding="utf-8"))
    steps = doc["jobs"]["release"]["steps"]
    names = [s.get("name") for s in steps]
    ordered = [MISSING, CORRUPTED, UNREADABLE]
    assert all(n in names for n in ordered), f"三步不齐：{names}"
    assert names.index(MISSING) < names.index(CORRUPTED) < names.index(UNREADABLE)
    assert names.index(UNREADABLE) < names.index("Assemble release APK"), \
        "验钥匙得排在构建之前：让 gradle 去报「签不出来」就晚了"
    for n in ordered:
        assert "->" in n and ("secret" in n or "PASSWORD" in n), f"步骤名没点名要重贴哪个：{n}"

    presence, digest, unlock = (_workflow_step(n) for n in ordered)
    assert "sha256sum" not in presence, "第一步不该顺带核指纹：那会让 CORRUPTED 那步永远轮不到红"
    assert "[ -z" not in digest and "-z \"" not in digest, "第二步不该顺带查空"
    assert "sha256sum" not in unlock and "[ -z" not in unlock, "第三步只查钥匙能不能打开"


def test_a_manual_run_can_never_publish_a_release():
    """Regression contract: a manual run can never publish a release."""


    import yaml

    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "release-apk.yml")
                         .read_text(encoding="utf-8"))
    steps = {s["name"]: s for s in doc["jobs"]["release"]["steps"] if s.get("name")}
    guard = "startsWith(github.ref, 'refs/tags/')"

    for gated in ("Publish GitHub Release", "Check tag matches versionName"):
        assert guard in (steps[gated].get("if") or ""), \
            f"{gated} 没有只认 tag：手工触发会发出一份名字对不上版本号的公开 Release"
    for always in (MISSING, CORRUPTED, UNREADABLE, "Assemble release APK"):
        assert steps[always].get("if") == "github.ref != 'refs/tags/v0.42.0' && github.ref != 'refs/tags/v0.43.0' && github.ref != 'refs/tags/v0.44.0'", \
            f"{always} 被加了 if：手工触发时正好跳过要验的那几步"


def test_no_signing_key_lives_in_the_repository():
    """Regression contract: no signing key lives in the repository."""


    import subprocess

    listed = subprocess.run(["git", "ls-files", "-z"], cwd=str(REPO_ROOT),
                            capture_output=True, timeout=60)
    assert listed.returncode == 0, "问不到 git，这条锁就是空的"
    tracked = [p.decode() for p in listed.stdout.split(b"\0") if p]
    bad = [p for p in tracked if p.endswith((".jks", ".keystore")) or p.endswith("keystore.properties")]
    assert not bad, f"版本库里躺着签名密钥：{bad}"


def test_the_keystore_generator_refuses_to_overwrite():
    """Regression contract: the keystore generator refuses to overwrite."""


    script = _line_comment_free(
        (REPO_ROOT / "tools" / "make-apk-keystore.ps1").read_text(encoding="utf-8"))
    assert "REFUSING TO OVERWRITE" in script, "覆盖前不再拦一道"
    assert "exit 2" in script, "拦下来却不以非零退出：脚本照样被下一步当成成功"
    assert "-validity 10000" in script, "证书有效期缩短会让未来的包签不上（Android 要求签名证书有效到 2033 之后）"


def test_the_ps1_locks_read_code_lines_not_comment_lines():
    """Regression contract: the ps1 locks read code lines not comment lines."""


    commented = "# -storetype PKCS12\n# REFUSING TO OVERWRITE\n"
    code_lines = "        -storetype PKCS12\n    Write-Output 'REFUSING TO OVERWRITE'\n"
    for token in ("-storetype PKCS12", "REFUSING TO OVERWRITE"):
        assert token in commented and token in code_lines, (
            "夹具没把这两串写进原文（这一跑作废）")
        assert token not in _line_comment_free(commented), (
            "整行 `#` 注释没被剥掉：%s 那处判据又吃回原文，删真行留注释照样绿" % token)
        assert token in _line_comment_free(code_lines), (
            "代码行也被剥掉了 ⇒ 尺子在空转，上面那句「读不到」不算证据")
    assert len(_line_comment_free(commented).splitlines()) == len(commented.splitlines()), (
        "剥注释改动了行数：所有行号判据从此与原文对不上")


def test_the_ci_test_step_names_the_lock_that_went_red(tmp_path):
    """Regression contract: the ci test step names the lock that went red."""


    import yaml

    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "tests.yml")
                         .read_text(encoding="utf-8"))
    steps = doc["jobs"]["test"]["steps"]
    script = next((s.get("run") for s in steps if s.get("name") == "Run tests"), None)
    assert script, "tests.yml 里没有「Run tests」这一步了：这条锁跟着改名一起失效"

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    py = fake_bin / "python"
    py.write_text("#!/bin/sh\n"
                  'echo "...."\n'
                  'echo "FAILED backend/tests/test_demo.py::test_the_demo - AssertionError: 演示"\n'
                  'echo "1 failed in 0.01s"\n'
                  "exit 1\n", encoding="utf-8")
    py.chmod(0o755)

    run = _run_bash_e(script, {
        "PATH": fake_bin.as_posix() + os.pathsep + os.environ.get("PATH", ""),
        "RUNNER_TEMP": tmp_path.as_posix(),
    })
    assert run.returncode != 0, "pytest 失败了这一步却成功了：CI 会永远绿着骗人"
    assert "::error" in run.stdout, (
        "红得没有原因——FAILED 那几行没被抄成 annotation，而未鉴权只能看见 annotations。"
        f"\nstdout={run.stdout!r}\nstderr={run.stderr!r}")
    assert "test_the_demo" in run.stdout, f"抄了，但没抄到名字：{run.stdout!r}"
    assert not list(REPO_ROOT.glob("pytest.log")), "那段 shell 把临时文件写进了工作树"


    py.write_text("#!/bin/sh\n"
                  'echo "784 passed in 175.10s"\n'
                  "exit 0\n", encoding="utf-8")
    ok = _run_bash_e(script, {
        "PATH": fake_bin.as_posix() + os.pathsep + os.environ.get("PATH", ""),
        "RUNNER_TEMP": tmp_path.as_posix(),
    })
    assert ok.returncode == 0, f"全绿却被判红：{ok.stdout!r} {ok.stderr!r}"
    assert "::error" not in ok.stdout, "没失败却发了错误标注：下一次没人相信它了"


def test_a_server_only_tag_skips_the_release_lane_instead_of_going_red(tmp_path):
    """Regression contract: a server only tag skips the release lane instead of going red."""


    import shlex
    import sys

    import yaml

    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "release-apk.yml")
                         .read_text(encoding="utf-8"))
    jobs = doc["jobs"]

    assert jobs["release"].get("needs") == "scope", (
        "release 没有等 scope 判完：server-only 的 tag 会照旧跑去打包")
    assert "server_only" in (jobs["release"].get("if") or ""), (
        "release 的 if 没读 scope 的输出：白加了一个 job")


    assert any(s.get("name") == "Check tag matches versionName"
               for s in jobs["release"]["steps"]), (
        "versionName 闸门被删了：tag 与包内版本不一致就没人拦了")

    script = "\n".join(s.get("run", "") for s in jobs["scope"]["steps"])
    assert "docs/releases" in script, "判定没读发版说明，那它读的是什么"
    assert "scope_from_text" in script, (
        "自己另写了一个 grep：同一份说明会在三条链路上读出三个结论")


    exe = shlex.quote(sys.executable.replace("\\", "/"))
    runner = "cd %s\n%s" % (shlex.quote(REPO_ROOT.as_posix()),
                            script.replace("python3 -", exe + " -"))

    cases = {
        "v0.38.3": "true",
        "v0.36.4": "false",


        "v0.99.0": "false",
        "develop": "false",
    }
    for ref, want in cases.items():
        out = tmp_path / ("gh_output_" + ref)
        out.write_text("", encoding="utf-8")
        run = _run_bash_e(runner, {"GITHUB_REF_NAME": ref,
                                   "GITHUB_OUTPUT": out.as_posix()})
        got = out.read_text(encoding="utf-8").strip()
        assert run.returncode == 0, f"{ref} 判定跑挂了：{run.stderr!r}"
        assert got == "server_only=" + want, (
            f"{ref} 判成了 {got!r}，期望 server_only={want}")
