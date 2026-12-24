"""Public-facing copy must not hide material limits of self-hosting.

These are documentation regressions, not proof of implementation security.
Runtime access-control and isolation tests remain authoritative.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_readme_distinguishes_local_storage_from_external_processing():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert '运行数据（记忆、会话、配置）保存在自部署的机器上' in readme
    assert '相关请求内容会发送给所选服务商' in readme
    assert '自部署并不代表所有数据都不出网' in readme
    assert '识别是否在本地处理取决于选用的识别服务' in readme
    assert '本地跑，不上传' not in readme
    assert '自主定时唤醒和服务端推送提醒尚未实现' in readme
    assert '已有任务记录持久化不是定时调度' in readme


def test_public_privacy_notice_names_service_access_and_external_provider_visibility():
    page = (ROOT / 'backend/app/web/site/index.html').read_text(encoding='utf-8')
    faq = page.split('谁能看到我的数据？', 1)[1].split('</details>', 1)[0]
    assert "按账号隔离" in faq and "只有你" not in faq
    assert 'href="/site/privacy.html"' in page.split("<footer", 1)[1]
    notice = (ROOT / 'backend/app/web/site/privacy.html').read_text(encoding='utf-8')
    assert '服务提供者可查看反馈正文及附图、任务目标、状态与结果' in notice
    assert '相关请求内容仍会发送给所选服务商' in notice
    assert '其他普通注册用户不能读取' in notice
    assert '应用里也没有一条把它们交给管理员的路' not in notice
