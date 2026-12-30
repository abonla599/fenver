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

def test_readme_matches_natural_conversation_and_paired_release():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert '**0.43.0**' in readme and '**0.44.0**' in readme
    assert '0.43.0（当前正式版）' not in readme
    # Official website distribution is independent of GitHub release archival.
    # Keep the source of installable packages and the preview warning explicit.
    assert '正式安装包以 [Fenver 官网下载](https://ai.fenever.xyz/site/download/android.apk) 为准' in readme
    assert 'GitHub Releases 为独立归档' in readme
    assert '独立测试包不作正式升级使用' in readme
    assert '正式安装包及已发布功能以 [Releases]' not in readme
    assert '取消独立排队面板' in readme and '普通对话气泡' in readme
    assert '用户可主动选择任务补充要求' in readme
    assert '待发送消息排序' not in readme and '接力与返回输入框编辑' not in readme
    assert '不等同于系统推送' in readme
    note = (ROOT / 'docs/releases/v0.44.0.md').read_text(encoding='utf-8')
    # Candidate notes and the README must agree. Do not let an unpublished
    # version present itself as installed, or retain a draft label at release.
    if '<!-- publication: draft -->' in note:
        assert '**0.44.0**（候选，尚未正式发布）拟优化' in readme
        assert '[0.44 候选更新说明]' in readme
        assert '候选草稿（未发布、不可安装）' in note
        assert '安装状态以正式发布清单为准' in note
    else:
        assert '**0.44.0**（候选' not in readme
        assert '[0.44 候选更新说明]' not in readme
        assert '候选草稿（未发布、不可安装）' not in note
    assert '候选说明（尚未发布）' not in note
    assert '已准入或在途的请求不能保证撤回' in note
    assert '移除本机账号需确认具体账号' in note and '不删除服务器账号' in note
