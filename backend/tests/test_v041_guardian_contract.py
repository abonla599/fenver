"""守护的守护（watchdog-guardian）契约锁（2026-11-28，#P0.1）。

为什么要有这个文件：崩溃守护是一个计划任务。`swap-package.ps1` 在停服务之前把它
禁掉（第 3 步），在健康与标记验收**之后**才重新启用（第 8 步）——这个顺序是对的，
一个没验证过的包不该被「保护」。第 8 步也确实会恢复它。

**洞在那两步之间**：换包卡住或被杀掉，就永远走不到第 8 步，守护停在 Disabled——
而一个被禁用的任务没法发现自己被禁用了。

  · 2026-11-13：等价路径挂住，守护停了 16 小时，没有任何东西在看着。
  · 2026-11-27：v0.40.1 换包卡在 Start-Process（没输出重定向），守护停在 Disabled，
    靠人手重新启用。

所以恢复必须住在守护**外面**。`deploy/watchdog-guardian.ps1` 就是那个第二个任务。

这条锁钉三件事：
① 脚本在、纯 ASCII/CRLF（PS 5.1 会把非 ASCII 字节错解码成语法错误——我先写的中文
   注释就是这么被自己的锁抓出来的）；
② 判据形状对：它必须按 **action** 认守护（不是按名字）、必须先读回 Settings.Enabled
   再动手、读不到时**不许动**（fail-closed 方向是「判不出就不碰」，不是「判不出就当它
   没开」）；
③ swap 在停用前以独占方式写入未验收标记；仅在验收、启用回读及归属检查后清理。
   监护人对不明状态只诊断，不自行启用。
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GUARDIAN = REPO_ROOT / "deploy" / "watchdog-guardian.ps1"
REGISTER = REPO_ROOT / "deploy" / "register-guardian.ps1"
SWAP = REPO_ROOT / "deploy" / "swap-package.ps1"
WRAPPER = REPO_ROOT / "deploy" / "guardian-hidden.vbs"


def _read(p: Path) -> str:
    return p.read_text(encoding="ascii")


def test_the_guardian_and_its_register_and_wrapper_exist():
    for p in (GUARDIAN, REGISTER, WRAPPER):
        assert p.is_file(), f"{p.name} 不在：守护的守护没有载体"


def test_they_are_pure_ascii_and_crlf():
    """PS 5.1 会把非 ASCII 字节错解码成语法错误，这条差点被自己的锁抓两次。"""
    for p in (GUARDIAN, REGISTER):
        raw = p.read_bytes()
        bad = [b for b in raw if b > 127]
        assert not bad, f"{p.name} 出现非 ASCII 字节（前 3 处 {bad[:3]}）：PS 5.1 会整脚本错解码"
        assert raw.count(b"\r\n") == raw.count(b"\n"), f"{p.name} 必须是 CRLF"


def test_the_guard_is_identified_by_action_not_name():
    """按名字认会在改名/换语言时静默失效；action 才是身份（三份脚本同一条规矩）。"""
    text = _read(GUARDIAN)
    assert "wscript.exe" in text and "watchdog-hidden.vbs" in text, \
        "监护人没有按 action 认守护：换掉名字它就找不到要看的东西了"
    assert "$_.Actions.Execute" in text and "$_.Actions.Arguments" in text


def test_enabled_is_read_from_settings_and_unreadable_means_hands_off():
    """Enabled 在 Settings 关联上；读不到必须**不动**，方向不许反。"""
    text = _read(GUARDIAN)
    assert "Settings.Enabled" in text, \
        "读的不是 Settings.Enabled：裸 task.Enabled 在这台机器上静默答 $null"
    assert "settings-enabled-absent" in text, "没有登记「这一格读不到」的那种形状"
    # 读不到时必须是拒绝动手，不是「当成没开去开它」
    assert "readable=no" in text and "not touched" in text, \
        "读不到时的口径不是「不碰」——把「我不知道」当「它没开」= fail-open"


def test_guardian_cannot_enable_or_delete_unproven_reservation():
    """Until phase-aware recovery is rehearsed, the monitor is diagnostic-only."""
    code = "\n".join(line for line in _read(GUARDIAN).splitlines()
                     if not line.lstrip().startswith("#"))
    assert not re.search(r"(?m)^\s*Enable-ScheduledTask\b", code)
    assert "[System.IO.File]::Delete" not in code
    assert "action=manual-recovery" in code


def test_swap_reserves_exclusively_before_disable():
    text = _read(SWAP)
    reserve = text.index("$reservation = [System.IO.File]::Open(")
    disable = text.index("    Disable-ScheduledTask -TaskPath")
    assert reserve < disable
    assert "[System.IO.FileMode]::CreateNew" in text[reserve:disable]
    assert "pending-v1:" in text[:reserve]
    assert "$reservation.Flush($true)" in text[reserve:disable]
    assert "SWAP-MARKER-FAILED before-disable=yes" in text[reserve:disable]
    assert "throw 'swap reservation could not be established" in text[reserve:disable]


def test_marker_clear_requires_owner_check_and_enabled_readback_after_acceptance():
    text = _read(SWAP)
    accept = text.rindex("Write-Output ('ACCEPT marker-lines=")
    readback = text.index("$finalProbe = Get-WatchdogTaskState -TaskToRead $task")
    clear = text.index("[System.IO.File]::Delete($markerPath)")
    assert accept < readback < clear
    gate = text[readback:clear]
    assert "-not $finalProbe.ReadError" in gate
    assert "$finalProbe.EnabledSource -eq 'settings-enabled'" in gate
    assert "-and $finalProbe.Enabled" in gate
    assert "$ownerOnDisk -cne $markerOwner" in gate
    assert "SWAP-MARKER-RETAINED reason=enable-unproven" in text[clear:]


def test_stale_or_absent_marker_never_licenses_enable():
    text = _read(GUARDIAN)
    tail = text[text.index("$markerNote = 'absent'"):]
    assert "stale:" in tail
    assert "action=manual-recovery" in tail
    assert "guard not touched" in tail
    assert "exit 2" in tail
    assert "Enable-ScheduledTask" not in tail


def test_the_register_refuses_without_a_real_guard():
    """找不到守护时它必须拒绝注册，而不是装一个永远报错的空转任务。"""
    text = _read(REGISTER)
    assert "REFUSED" in text, "找不到守护时不拒绝：会注册一个永远空转的任务"
