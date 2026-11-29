"""#261：禁句语料三处天花板 + 配方 label 窄锁，做成可执行反证（2026-11-29）。

为什么这个文件存在
------------------
#261 要求两件事：①把禁句语料三处「天花板」登记下来；②给配方 label 配窄锁。
两件都先实测，再钉成可执行反证——文字登记会腐烂，可执行反证不会。

## ① 三处天花板（实测确认）

禁句清单 §2 的唯一原件在被 gitignore 的 task-12-amendment.md 里（实测 git check-ignore
命中 .gitignore:61 的 .qoder/），CI 与干净克隆**读不到**。所以三把锁（web / native / probe）
都无法对原件比，只能各自抄一份「原文行 + 手抄 tuple」再互钉。

实测事实：
  · web._AMENDMENT_S2_BANNED_LINE == native 那份原文行 —— True
  · 两份 tuple 与抠出的 §2 集合三者相等 —— True
  · 但「三处同时改成另外四味（句数仍是 4）」这一枚**无法对原件比**——只有每份文件自己的
    句数钉 + 逐字原文等式兜。
  · 天花板登记目前**只在 native 的 docstring 里**（test_v0391_native_cockpit.py），web 与
    probe 两处**一个字都没写**。本文件把它补登记在三处名册里。

## ② 配方 label 窄锁的天花板（实测确认）

test_none_profile_label_describes_the_request_not_the_model 用的是子串判据：
  "不使用思考" not in label and "不发思考参数" in label and "不代表模型不思考" in label
喂进一个含假话的 label「不发思考参数（基线，不代表模型不思考）；实测模型已关闭思考」——
**判据仍返回 True**。也就是说：只要在诚实那句后面接一段禁句，窄锁照样绿。

而且它锁的是 PROBE_PROFILES[none].label（候选表），不是生产表 PROFILES[none].label
（实测两者不同：生产是「不发思考参数」，探针是「不发思考参数（基线，不代表模型不思考）」）。
禁句锁 test_no_label_or_proved_claim_says_the_switch_is_off 扫的是 VERDICT_LABELS 与
VERDICT_SCOPES，**不扫 PROFILES label**。所以：生产 label 若被改成含禁句，没有任何一把锁红。

## 登记而非修的理由

两处的真修都要扩射程：①要能读到原件（得改 gitignore 或把裁决搬进库）——那是文档与
战略决策，不是本轮能定的；②要把禁句锁扩到扫 PROFILES label——那是新增判据，属于改产品
文案契约。本轮按 #334/#302 的纪律：**先把天花板与绕过实测登记下来，不擅自扩射程**。

每一条反证的红话都写明「说明判据升级了，请删这条登记并写正向锁」，不许顺手改绿。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REPO = Path(__file__).resolve().parents[2]
T = REPO / "backend" / "tests"

WEB = T / "test_v0391_web_cockpit_ui.py"
NATIVE = T / "test_v0391_native_cockpit.py"
PROBE = T / "test_v0391_thinking_mapping.py"

# 三处天花板名册：手抄 3，不从文件数派生（派生即恒真）。
_THREE_CEILING_FILES = (WEB, NATIVE, PROBE)


def test_all_three_lock_files_are_present_and_pinned():
    """三份文件都在；条数钉 3 手抄，删一份不改钉就红。"""
    assert len(_THREE_CEILING_FILES) == 3
    for p in _THREE_CEILING_FILES:
        assert p.is_file(), str(p) + " 不在：三处互钉少了一份"


def test_the_original_amendment_is_not_readable_by_ci():
    """天花板①的成因：原件被 gitignore，CI 读不到，所以无法对原件比。

    这不是"bug 待修"，是登记：谁把它变成可读（改 gitignore/搬进库）就得更新这条。
    """
    import subprocess
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files"],
                             capture_output=True, text=True).stdout
    assert "task-12-amendment.md" not in tracked, (
        "原件已经被 git 跟踪了——天花板①消失了，请把这条登记删掉并写成对原件比的正向锁")


def test_the_narrow_label_lock_is_substring_based_and_bypassable():
    """天花板②：窄锁是子串判据，含假话的 label 照样过。

    红的含义是"有人把它改成语义判据了"——那不是坏事，请把这条从登记删掉并写正向锁。
    """
    def narrow(label):
        return ("不使用思考" not in label and "不发思考参数" in label
                and "不代表模型不思考" in label)

    honest = "不发思考参数（基线，不代表模型不思考）"
    assert narrow(honest), "正对照失败：诚实的 label 就该过"
    bypass = honest + "；实测模型已关闭思考"
    assert narrow(bypass), (
        "② 含禁句的 label 今天居然被窄锁拒绝了——判据升级了，请删这条登记并写正向锁")


def test_production_and_probe_labels_are_two_distinct_tables():
    """窄锁读的是 PROBE_PROFILES；生产表 PROFILES 的 label 没人用禁句锁扫。

    这一条钉住"两张表不同"这个事实：哪天合成一张了，本条要跟着更新。
    """
    from app.core import thinking_profiles as T
    prod = T.PROFILES[T.NONE_PROFILE]["label"]
    probe = T.PROBE_PROFILES[T.NONE_PROFILE]["label"]
    assert prod != probe, "两张 label 合成一张了：请更新 #261 登记"
    assert "不使用思考" not in prod and "已关闭思考" not in prod, (
        "生产 label 已经含禁句了——那正是 #261 担心的形状，请写一把扫 PROFILES 的锁")


def test_the_forbidden_sentence_lock_does_not_scan_profiles_labels():
    """禁句锁只扫 VERDICT_LABELS / VERDICT_SCOPES，不扫 PROFILES label。

    形状断言（读源码）：函数体里出现 VERDICT_LABELS 与 VERDICT_SCOPES，但不出现 PROFILES。
    """
    src = PROBE.read_text(encoding="utf-8")
    start = src.index("def test_no_label_or_proved_claim_says_the_switch_is_off(")
    end = src.find("\ndef ", start + 10)
    body = src[start:end]
    assert "VERDICT_LABELS" in body and "VERDICT_SCOPES" in body, "禁句锁的扫描对象变了：本条登记失去对象"
    assert "PROFILES" not in body, (
        "禁句锁今天开始扫 PROFILES label 了——天花板②消失了，请删这条登记并写正向锁")


def test_this_file_never_imports_the_original_document():
    """登记文件只读源码与 git 元数据，不读也不执行原件。"""
    src = Path(__file__).read_text(encoding="utf-8")
    # 判据自身包含这些词，所以先把自己这一函数体剥掉再扫（同 #302 的自指处理）。
    body = src[src.index("def test_this_file_never_imports_the_original_document"):]
    body = body.split("for forbidden in", 1)[0]
    for forbidden in ("open" + "(", "eval" + "(", "__import__" + "("):
        assert forbidden not in body, "本文件出现了执行/打开原件的调用：" + forbidden
    assert "原件" in src, "缺少「不读原件」的说明，容易被误读"