"""运行时数据落盘位置测试。

守护两条不变量：
1. EXE 放在 dist/run_backend/ 下（PyInstaller 每次重建都会整体删除该目录）时，
   可变数据仍必须写到项目根，否则一次构建就抹光长期记忆与会话。
2. 每一份可变数据都要能被环境变量指走，且默认落在 `data/` 那棵树下——写在项目根
   的裸文件名靠 `.gitignore` 里逐个记名兜底，改个名字（preference-<uid>.txt）就会
   被提交进公开仓库。规则收在 paths.data_file，这里按优先级逐档钉住。
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app.core.paths import data_root

# 本文件位于 backend/tests/，向上两层即仓库根
REPO_ROOT = Path(__file__).resolve().parents[2]


def _as_frozen(monkeypatch, exe_path: str):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", exe_path, raising=False)


def _no_data_root_override(monkeypatch):
    """让这几条"项目根怎么认"的判据回到没有 `DATA_ROOT` 覆写的世界。

    测试会话里 conftest 会把 DATA_ROOT 指到临时目录（为了不去抢生产的数据根锁，
    见 paths.data_root 的注释），而本文件这几条测的正是**没有覆写时**的推断规则。
    """
    monkeypatch.delenv("DATA_ROOT", raising=False)


def test_source_run_points_at_repo_root(monkeypatch):
    _no_data_root_override(monkeypatch)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert Path(data_root()).resolve() == REPO_ROOT


def test_frozen_exe_inside_dist_resolves_to_project_root(monkeypatch):
    _no_data_root_override(monkeypatch)
    _as_frozen(monkeypatch, str(REPO_ROOT / "dist" / "run_backend" / "run_backend.exe"))
    assert Path(data_root()).resolve() == REPO_ROOT


def test_frozen_exe_with_no_project_falls_back_to_its_own_dir(tmp_path, monkeypatch):
    """真正独立分发（整个目录拷到别处）时不能找不到根就崩，退回 exe 同级保持可携带。"""
    _no_data_root_override(monkeypatch)
    exe = tmp_path / "run_backend.exe"
    _as_frozen(monkeypatch, str(exe))
    assert Path(data_root()).resolve() == tmp_path.resolve()


def test_data_root_env_override_wins_and_moves_the_lock(tmp_path, monkeypatch):
    """`DATA_ROOT` 是最高优先级，而且**独占锁跟着它走**——这两件事必须同时成立。

    只让存储路径改、锁仍钉在项目根，等于测试继续抢线上那份 `.data-root.lock`：
    现象是"uvicorn 没起来"，而真凶在另一个进程里，查起来要命。
    """
    holder = tmp_path / "serving"
    holder.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(holder))
    assert Path(data_root()).resolve() == holder.resolve()

    from app.core.data_root import LOCK_NAME, acquire_data_root_lock, release_data_root_lock
    path = acquire_data_root_lock(data_root())
    assert Path(path).parent == holder.resolve(), "锁没跟着数据根走：它还会去抢别人的根"
    assert os.path.basename(path) == LOCK_NAME
    # 同一个根第二次申请必须被拒（独占就是独占，哪怕来自同一个进程）
    from app.core.data_root import DataRootBusyError
    with pytest.raises(DataRootBusyError):
        acquire_data_root_lock(data_root())
    release_data_root_lock(path)


def test_test_session_never_borrows_the_production_data_root():
    """负向锁：测试会话**必须**跑在隔离数据根上，谁把 conftest 那行删掉谁红。

    测试数据根必须与实际服务数据根隔离，防止并发进程误写同一份持久化文件。
    """
    from app.core.data_root import LOCK_NAME
    root = Path(data_root()).resolve()
    assert root != REPO_ROOT.resolve(), (
        "测试进程的数据根指回了仓库根：这里正是本机线上服务在跑的那一份")
    assert os.sep + "ai-assistant-tests-" in str(root), f"数据根不像临时目录：{root}"
    # 仓库根那把锁如果存在，必须仍属于线上进程，测试不许把它删了或接管了
    prod_lock = REPO_ROOT / LOCK_NAME
    if prod_lock.exists():
        import json as _json
        payload = _json.loads(prod_lock.read_text(encoding="utf-8") or "{}")
        assert payload.get("pid") != os.getpid(), "测试进程占住了生产数据根的锁"


def test_all_stores_share_one_root(monkeypatch):
    """每一份可变存储都必须同源，否则桌面版看到的记忆和手机版不是同一份。

    这张表是"少列一个存储 = 少一层保护"的那种清单，所以身份库（users.json）尤其
    不能缺席：它是本分支最新、也最敏感的一份数据——密码摘要、令牌摘要、用户名全
    在里面。它一旦跟着 exe 落在 dist/run_backend/ 下，一次 PyInstaller 重建就不
    只是"丢了几个人的账号"，而是把已发令牌整批清零（所有人立刻 401，只能逐个
    重发），而那台机器的历史 users.json 同时被抹掉、无从恢复。
    """
    from app.core.auth import _default_users_path
    from app.core.providers import _default_path as providers_path
    from app.core.search_keys import path as search_keys_path
    from app.core.uploads import _default_dir as uploads_dir
    from app.memory.memory_manager import _default_persist_dir as chroma_dir
    from app.session.session_store import _default_path as sessions_path

    # (环境变量, 默认路径提供者)：两列一起加，才不会又漏掉一个"能被指走"的存储
    stores = [
        ("UPLOAD_DIR", uploads_dir),
        ("PROVIDERS_DB_PATH", providers_path),
        ("SESSION_DB_PATH", sessions_path),
        ("CHROMA_DB_PATH", chroma_dir),
        ("USERS_DB_PATH", _default_users_path),
        ("SEARCH_KEYS_DB_PATH", search_keys_path),
    ]
    for var, _ in stores:
        monkeypatch.delenv(var, raising=False)
    _no_data_root_override(monkeypatch)
    _as_frozen(monkeypatch, str(REPO_ROOT / "dist" / "run_backend" / "run_backend.exe"))

    root = Path(data_root()).resolve()
    assert root == REPO_ROOT, "项目根都认错了，下面这些断言就全成了空话"
    for var, resolve in stores:
        resolved = Path(resolve()).resolve()
        assert resolved.is_relative_to(root), \
            f"{var} 解析到了 {resolved}，不在项目根 {root} 之下：一次重建就会抹光它"


# ---------- 反馈与偏好摘要的落点（feedback.json / preference.txt） ----------
# 这两份曾经只有 `os.path.join(data_root(), "<裸文件名>")` 一句话：既没有别的存储
# 都有的环境变量口子，也不在 data/ 那棵树下，于是 .gitignore 里那两个精确文件名
# 一遇到改名（按人分账后的 preference-<uid>.txt）就漏。规则本身收在 paths.data_file，
# 下面按三条优先级各钉一次。


@pytest.fixture
def fake_root(tmp_path, monkeypatch):
    """把项目根换成空目录：这三档优先级只有"两处都还没有文件"时才分得清。"""
    from app.core import paths

    # conftest 为了隔离线上 300 秒定时器，在导入期把这两个环境变量指到测试临时根；
    # 本组用例要验证 data_file 的回退优先级，必须先把它们摘掉，否则显式 env 永远赢。
    monkeypatch.delenv("FEEDBACK_FILE", raising=False)
    monkeypatch.delenv("PREFERENCE_FILE", raising=False)
    root = tmp_path / "root"
    (root / "backend" / "app").mkdir(parents=True)
    (root / "backend" / "app" / "main.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(paths, "data_root", lambda: str(root))
    return root


def test_data_file_env_override_wins(fake_root, monkeypatch):
    """$FEEDBACK_FILE 必须能指走：测试隔离、把数据放到别的盘、CI 都靠它。"""
    from app.core.paths import data_file

    elsewhere = str(fake_root / "elsewhere" / "feedback.json")
    monkeypatch.setenv("FEEDBACK_FILE", elsewhere)
    # 两处候选文件都造出来，证明"存在"敌不过显式指定的路径
    (fake_root / "data").mkdir()
    (fake_root / "data" / "feedback.json").write_text("[]", encoding="utf-8")
    (fake_root / "feedback.json").write_text("[]", encoding="utf-8")
    assert data_file("FEEDBACK_FILE", "feedback.json") == elsewhere


def test_data_file_defaults_into_the_data_tree(fake_root):
    """全新部署（两处都还没有文件）必须落在 data/ 下，与别的运行时数据同一棵树。"""
    from app.core.paths import data_file

    assert data_file("FEEDBACK_FILE", "feedback.json") == str(fake_root / "data" / "feedback.json")
    assert data_file("PREFERENCE_FILE", "preference.txt") == str(fake_root / "data" / "preference.txt")


def test_data_file_still_reads_the_legacy_root_file(fake_root):
    """项目根那一份是历史数据，data/ 下还没有时必须继续读它，否则多年反馈凭空蒸发。"""
    from app.core.paths import data_file

    legacy = fake_root / "feedback.json"
    legacy.write_text("[]", encoding="utf-8")
    assert data_file("FEEDBACK_FILE", "feedback.json") == str(legacy)


def test_data_file_prefers_data_tree_once_moved(fake_root):
    """两处并存时以 data/ 为准：一次进程"读老写新"会把反馈分裂成两半，谁都不全。"""
    from app.core.paths import data_file

    (fake_root / "feedback.json").write_text("[]", encoding="utf-8")
    (fake_root / "data").mkdir()
    fresh = fake_root / "data" / "feedback.json"
    fresh.write_text("[]", encoding="utf-8")
    assert data_file("FEEDBACK_FILE", "feedback.json") == str(fresh)


def test_ensure_parent_creates_the_missing_directory(tmp_path):
    """data/ 在全新检出时不存在，而第一次写它的人就是 feedback/preference。"""
    from app.core.paths import ensure_parent

    target = str(tmp_path / "data" / "preference.txt")
    assert ensure_parent(target) == target        # 返回值就是入参，能直接串进调用点
    assert (tmp_path / "data").is_dir()
    ensure_parent("bare-name.txt")                # 没有父目录的裸名不该炸


# ---------- 启动时把"可变数据到底在哪"打出来（散文换成可观测） ----------
# 一份数据是不是在 data/ 底下，取决于本机有没有一份同名的历史文件（见 data_file
# 的第三档），这件事光读文档猜不准，所以把它打印出来。下面两条钉的是：这张表
# 必须**全**（漏一份就等于那份永远不出现在日志里），以及它必须说真话。

def test_resolve_all_data_paths_covers_every_store(monkeypatch, tmp_path):
    from app.core.paths import DATA_PATH_ENV_VARS, resolve_all_data_paths

    # 每份存储的默认文件名。以前这一处、上面那张表、还有断言里的标签映射各抄了一份，
    # 加一份存储要改三处，漏一处就是这条锁自己过时。现在只有两份：环境变量名来自
    # DATA_PATH_ENV_VARS（产品代码里的那一份），文件名来自下面这一份，两边必须一一对齐。
    FILENAMES = {"会话": "sessions.json", "身份库": "users.json",
                 "模型服务配置": "providers.json", "附件": "uploads",
                 "长期记忆向量库": "chroma_db", "任务清单": "tasks.json",
                 "用量账本": "usage.json", "日程": "schedule.json",
                 "定时计划": "scheduled_actions.json",
                 "运行时配置": "config.json", "审计流水": "audit.jsonl",
                 # 安全监控：有界安全事件日志（脱敏、自动压缩）
                 "安全日志": "security_log.jsonl",
                 "搜索源密钥": "search_keys.json", "搜索用量账本": "search_usage.json",
                 # 审批票据表落盘，这份清单跟着长——这条锁的意义就是
                 # "加一份存储而忘了补这里，红的是这一条"（判据原文见上面那段注释）。
                 "审批票据": "approvals.json",
                 # 发布清单与安装包缓存也必须通过环境变量隔离。
                 "发布清单": "version.json",
                 "安装包缓存": "apk"}
    # 反馈、意见反馈与偏好是导入期算好的模块常量，指不走运行时环境变量（conftest 在
    # import 前把它指到临时目录），所以不在 FILENAMES 里
    assert set(FILENAMES) | {"反馈原文", "意见反馈", "偏好摘要"} == set(DATA_PATH_ENV_VARS), \
        f"存储清单与文件名表对不上：{set(FILENAMES) ^ (set(DATA_PATH_ENV_VARS) - {'反馈原文', '意见反馈', '偏好摘要'})}"

    redirected = {label: tmp_path / "x" / name for label, name in FILENAMES.items()}
    for label, value in redirected.items():
        monkeypatch.setenv(DATA_PATH_ENV_VARS[label], str(value))

    got = dict(resolve_all_data_paths())
    assert set(got) == set(DATA_PATH_ENV_VARS), \
        f"这张表漏了存储：{set(DATA_PATH_ENV_VARS) ^ set(got)}"
    for label, value in redirected.items():
        assert got[label] == os.path.abspath(str(value)), f"{label} 没跟着 {DATA_PATH_ENV_VARS[label]} 走"
    # 反馈与偏好的常量在 conftest 里被指到临时目录，这里只要求它们出现在表里并且
    # 是绝对路径——它们进的是同一份日志。
    for label in ("反馈原文", "意见反馈", "偏好摘要"):
        assert os.path.isabs(str(got[label])), f"{label} 不是绝对路径"


def test_both_hand_written_lists_name_every_store():
    """`.env.example` 与对应部署文档的存储清单必须覆盖全部运行时存储。

    清单的**唯一来源**是 DATA_PATH_ENV_VARS（启动日志按它打），那两份是抄给人看的。
    抄的东西会腐烂：这一轮加日程时，两处都已经缺了 任务清单 与 用量账本 两项——
    没人会去查一份"看起来挺全"的清单缺了哪几行。
    """
    from app.core.paths import DATA_PATH_ENV_VARS

    root = Path(__file__).resolve().parents[2]
    variables = set(DATA_PATH_ENV_VARS.values())
    scheduled_vars = {"SCHEDULED_ACTIONS_DB_PATH"}
    assert scheduled_vars <= variables
    sources = (
        (root / ".env.example", variables),
        (root / "docs" / "安装部署指南.md", variables - scheduled_vars),
        (root / "docs" / "scheduled-actions.md", scheduled_vars),
    )
    for path, expected in sources:
        text = path.read_text(encoding="utf-8")
        missing = sorted(var for var in expected if var not in text)
        assert not missing, f"{path.name} 里没有这些存储的环境变量：{missing}"


def test_guide_manual_swap_recipe_clears_the_same_six_names_as_the_scripts():
    """指南里手抄的那行 `Remove-Item env:` 必须与脚本同一份名单：代理四枚 + TLS 两枚。

    与上一条同一个腐烂形状——抄给人看的清单没人查，漏一枚名字，照抄的人就把那枚
    带进旧包。判据借 test_launch_env_hygiene 那把（一把尺子只有一份：名字带右边界，
    `env:SSL_CERT_FILE_BAK` 这类超串不算在场），它同时量脚本打印的回滚指引与这份
    手动换包配方。反例 = 只写四枚代理名。
    """
    from tests.test_launch_env_hygiene import PROXY_VARS, _rollback_scrub_instruction_line

    text = (REPO_ROOT / "docs" / "安装部署指南.md").read_text(encoding="utf-8")
    assert _rollback_scrub_instruction_line(text) is not None, (
        "指南的手动换包配方里没有一行把六枚名字清齐：照抄的人会带着毒代理/信任锚起旧包")
    four = ("Remove-Item " + ", ".join("env:" + v for v in PROXY_VARS)
            + " -ErrorAction SilentlyContinue\n")
    assert _rollback_scrub_instruction_line(four) is None, \
        "只写四枚代理名时判据竟认了这一行——TLS 两枚被摘掉它不会红"


def test_log_data_locations_tells_the_two_reasons_apart(capsys, tmp_path, monkeypatch):
    """这条日志的价值全在"说清为什么"：被指走 ≠ 读的是历史数据。

    两者对运维的意思完全相反——前者是"我故意的"，后者是"你以为在 data/ 底下，
    其实这台机器上还躺着一份项目根的老文件"。混成一句 ⚠️ 就等于没说。
    """
    from app.core.paths import DATA_PATH_ENV_VARS, log_data_locations

    log_data_locations()
    out = capsys.readouterr().out
    for label in DATA_PATH_ENV_VARS:
        assert label in out, f"启动日志里没有 {label}"
    assert "只允许一个服务进程" in out, "单写者规则必须跟日志一起说，否则没人知道它在防什么"
    assert "项目根" in out
    # conftest 把会话库用 SESSION_DB_PATH 指到了临时目录：必须说是"被指走"
    assert "由环境变量 SESSION_DB_PATH 指走" in out, "被环境变量指走的存储不该被报成历史兼容位"

    # 没有任何 env 变量、却又落在 data/ 之外——这才是历史兼容位那种情况
    import app.feedback_storage as fs
    import app.preference_analyzer as pa
    was_fs, was_pa = fs.FEEDBACK_FILE, pa.FEEDBACK_FILE
    monkeypatch.delenv("FEEDBACK_FILE", raising=False)
    elsewhere = str(tmp_path / "legacy" / "feedback.json")
    fs.FEEDBACK_FILE = pa.FEEDBACK_FILE = elsewhere
    try:
        log_data_locations()
        out = capsys.readouterr().out
        lines = [l for l in out.splitlines() if "反馈原文" in l]
        assert len(lines) == 1
        assert elsewhere in lines[0]
        assert "不在 data/ 之下" in lines[0], "读历史兼容位必须点名"
        assert "FEEDBACK_FILE" in lines[0], "还要说出用哪个变量能把它收进 data/"
        assert "由环境变量 FEEDBACK_FILE 指走" not in lines[0]
    finally:
        fs.FEEDBACK_FILE, pa.FEEDBACK_FILE = was_fs, was_pa

# 刻意**没有**"再断言 feedback_storage.FEEDBACK_FILE / preference_analyzer.PREFERENCE_FILE
# 必须等于上面这条规则"的那一条：conftest 的 autouse 夹具会把这两个常量 patch 到临时
# 目录，那种断言区分不了真实值与 patch 值，永远绿（写过，已删过一次）。规则本身由上面
# 几条钉住，两个模块各用一行 data_file(...) 接上，接线点就在模块开头第三行。


# ---------- 日志落点：项目根 logs/，不是 data/，且不许回落到 data_file ----------
# B1 的动机：data/ 里是运行时数据（会被 ACL 收紧、被挂载/快照），日志只是会滚动的
# 旁证，另放一棵树便于单独排除与归档。而 data_file() 的第一档是"data/ 下已有同名
# 文件就以它为准"——直接复用它，旧的 data/backend.log 会让新日志永远写回 data/。
# 规则收在 paths.log_file，这里按"默认 / 覆盖 / 不回退"各钉一次。


def test_log_dir_is_the_project_root_logs_and_creates_nothing(fake_root):
    from app.core.paths import log_dir

    assert log_dir() == str(fake_root / "logs")
    assert not (fake_root / "logs").exists(), "log_dir 只算路径：建目录是写盘人的事"


def test_log_file_defaults_into_logs_not_data(fake_root, monkeypatch):
    from app.core.paths import log_file

    monkeypatch.delenv("BACKEND_LOG_PATH", raising=False)
    assert log_file("BACKEND_LOG_PATH", "backend.log") == str(fake_root / "logs" / "backend.log")


def test_log_file_ignores_the_old_data_log_and_never_creates_dirs(fake_root, monkeypatch):
    """data/backend.log 是迁出前的旧文件；它在不在都不许把新日志拽回 data/。"""
    from app.core.paths import log_file

    monkeypatch.delenv("BACKEND_LOG_PATH", raising=False)
    (fake_root / "data").mkdir()
    (fake_root / "data" / "backend.log").write_text("old", encoding="utf-8")
    assert log_file("BACKEND_LOG_PATH", "backend.log") == str(fake_root / "logs" / "backend.log")
    assert not (fake_root / "logs").exists(), "算路径不许顺手建目录"


def test_log_file_env_override_wins(fake_root, monkeypatch):
    from app.core.paths import log_file

    elsewhere = str(fake_root / "elsewhere" / "backend.log")
    monkeypatch.setenv("BACKEND_LOG_PATH", elsewhere)
    assert log_file("BACKEND_LOG_PATH", "backend.log") == elsewhere


def test_gitignore_ignores_the_logs_directory():
    """.gitignore 的 `/logs/` 必须真把日志挡在版本库外，判据不许用带尾斜杠的问法。

    带尾斜杠的 `git check-ignore -- 'logs/'` 在本仓是**恒真的假阳性**：`.gitignore`
    里的裸 CR 空行被 git 读成一枚空模式，任何 `路径/` 都回"被排除"（见
    test_machine_read_pointers.py 里 `_SENTINEL` 那段）。所以这里问目录里的一个
    具体文件（不带尾斜杠），并核对 `-v` 报出的规则就是 `/logs/` 那一行本身——
    只看 rc 不够，被别的规则或空模式命中也会是 0。git 答不上来就判红：判不了
    不许当作通过。
    """
    probe = "logs/backend.log"
    res = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-v", "--", probe],
                         capture_output=True, timeout=60)
    report = (res.stdout or b"").decode("utf-8", "replace").strip()
    assert res.returncode == 0 and report, (
        f"git 没说 {probe} 被忽略（rc={res.returncode}）：logs/ 一进版本库，"
        "运行期日志与滚动份就会被提交")
    rule_part, _, path_part = report.partition(chr(9))
    assert path_part == probe, f"报告行认不出被问的是哪条路径：{report!r}"
    assert rule_part.endswith(":/logs/"), (
        f"{probe} 命中的不是 /logs/ 那条规则，而是 {rule_part!r}——"
        "空模式（一枚裸 CR 的空行）也会命中，而那正是这条锁要挡的假阳性")


def test_gitignore_ignores_a_root_call_ledger_by_a_rule_that_actually_exists():
    """.gitignore 的 `/call-ledger-*.jsonl` 必须真把根级账本挡在版本库外。

    形状照上面那条 `/logs/` 的锁：问**具体文件**（不带尾斜杠），再核 `-v` 报出的规则
    就是新加的那一行——两处都不许省。
    * 只看 rc 会被空模式假绿：本仓 `.gitignore` 的 CRLF 检出里那枚裸 CR 空模式对任何
      `路径/` 都回"被排除"（枚数与行号的唯一来源是 backend/tests/_corpus_exemption.py）。
      把新规则摘掉再问同一枚探针：带尾斜杠的 `call-ledger-g9.jsonl/` 回 rc=0、报的正是
      那枚空模式，而不带斜杠回 rc=1。所以"问目录 + 只看 rc"那种写法摘掉规则照样绿，
      不合格；这里问的是根级那一个具体文件名。
    * 只核"报告行里含规则串"也不够：报告右半边本来就带着被问的路径，会被路径那一半
      蒙过去，所以按 tab 切开后只比左半边的规则。
    git 答不上来一律判红，判不了不许当作通过。探针名 `call-ledger-g9.jsonl` 不在任何一份
    授权名单里，不会和真账本撞名，也不需要那个文件真的存在。
    """
    probe = "call-ledger-g9.jsonl"
    res = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-v", "--", probe],
                         capture_output=True, timeout=60)
    report = (res.stdout or b"").decode("utf-8", "replace").strip()
    assert res.returncode == 0 and report, (
        f"git 没说 {probe} 被忽略（rc={res.returncode}）：仓库根那个形状的账本又回到 "
        "`git add -A` 的射程里，思考探针 stdout 重定向出来的密钥摘要会被提交进公开仓库")
    rule_part, _, path_part = report.partition(chr(9))
    assert path_part == probe, f"报告行认不出被问的是哪条路径：{report!r}"
    assert rule_part.endswith(":/call-ledger-*.jsonl"), (
        f"{probe} 命中的不是 /call-ledger-*.jsonl 那条规则，而是 {rule_part!r}——"
        "空模式（一枚裸 CR 的空行）也会命中，而那正是这条锁要挡的假阳性")


def test_gitignore_call_ledger_rule_anchors_the_root_only():
    """反向用例：前导斜杠只锚仓库根，子目录里的同名文件不许被这条规则盖住。

    谁把规则改宽成无斜杠的 `call-ledger-*.jsonl`（任意深度）这一条就红：那会连子目录里
    有意留档的样本一起吞掉，而"根级兜底"要的从来不是这个形状。rc 只认 0/1，128 之类
    一律判红——不许把"问不出"当成"没被忽略"。
    """
    probe = "sub/call-ledger-x.jsonl"
    res = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-v", "--", probe],
                         capture_output=True, timeout=60)
    report = (res.stdout or b"").decode("utf-8", "replace").strip()
    assert res.returncode in (0, 1), f"git 答不上来（rc={res.returncode}）：判不了不许当作通过"
    assert res.returncode == 1 and not report, (
        f"{probe} 本该不被忽略，git 却回了 rc={res.returncode}／{report!r}："
        "规则被改宽成任意深度了，前导斜杠那一格丢了")


def _calls_named(node, names):
    """AST 里按被调名收 Call：Name 与 Attribute 两种写法都认（锁的是调用，不是文本）。"""
    return [n for n in ast.walk(node)
            if isinstance(n, ast.Call)
            and ((isinstance(n.func, ast.Name) and n.func.id in names)
                 or (isinstance(n.func, ast.Attribute) and n.func.attr in names))]


def test_run_backend_routes_the_log_through_log_file_only():
    """静态锁：入口只能用 log_file("BACKEND_LOG_PATH", …)。

    改回 data_file 时这条红——那正是 B1 要拆掉的形状：旧 data/backend.log 存在时，
    data_file 会让新日志继续写旧位置，换包后看起来"迁了"，实际一个字节没动。
    """
    source = (REPO_ROOT / "run_backend.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    log_calls = [c for c in _calls_named(tree, {"log_file"})
                 if c.args and isinstance(c.args[0], ast.Constant)
                 and c.args[0].value == "BACKEND_LOG_PATH"]
    assert log_calls, 'run_backend.py 没有 log_file("BACKEND_LOG_PATH", …)'
    assert not _calls_named(tree, {"data_file"}), \
        "run_backend.py 又走 data_file 了：旧 data/backend.log 存在时日志永远迁不出 data/"


def test_paths_log_file_does_not_call_data_file():
    """防回落：log_file 的实现里不许出现 data_file 调用（含 paths.data_file）。"""
    import inspect
    import textwrap

    from app.core.paths import log_file

    tree = ast.parse(textwrap.dedent(inspect.getsource(log_file)))
    assert not _calls_named(tree, {"data_file"}), \
        "log_file 调用了 data_file：它的 data/ 回落会把旧 data/backend.log 变成新落点"
