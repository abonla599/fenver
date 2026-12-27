"""Published common Android release copy must not confuse permissions or data flow."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/release-apk.yml"


def release_tail():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    matches = re.findall(r"^\s*cat > tail\.md <<EOF\n(.*?)^\s*EOF\s*$",
                         workflow, flags=re.M | re.S)
    assert len(matches) == 1
    return re.sub(r"\s+", " ", matches[0])


def test_reminder_permission_copy_distinguishes_scheduling_and_delivery():
    tail = release_tail()
    assert "**本地提醒**" in tail
    assert "未授予「精准闹钟」权限时会采用非精准排期，提醒可能延迟" in tail
    assert "未授予通知权限、 关闭应用通知或对应通知渠道时，无法正常收到系统提醒" in tail
    assert "重启后会为当前身份重排未来提醒" in tail
    assert "不给也能用" not in tail
    assert "手机重启后依然生效" not in tail


def test_upgrade_and_attachment_copy_describe_existing_native_entries():
    tail = release_tail()
    assert "静默检查更新" in tail
    assert "仅在发现可安装新版时 显示「发现新版本」按钮" in tail
    assert "设置 → 检查更新" not in tail
    assert "主动拍照或选择图片、文件，随消息上传" in tail
    assert "分享文件进助手" not in tail
    assert "所有数据" not in tail and "都是手机本地实现" not in tail
    assert "服务端开放注册时" in tail
