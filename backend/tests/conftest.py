# backend/tests/conftest.py
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Pytest discovers this package as backend.tests.conftest from the repository
# root; historical fixtures import tests.conftest using the backend path.
# A second import previously reset DATA_ROOT and AUTH_COOKIE_SECURE mid-test
# and constructed another cleanup state. Share the exact module in both names
# before any environment or test data root side effects. Never widen the
# existing production/test separation or alter auth assertions.
for _alias_name in ("backend.tests.conftest", "tests.conftest"):
    _alias_module = sys.modules.setdefault(_alias_name, sys.modules[__name__])
    if _alias_module is not sys.modules[__name__]:
        raise RuntimeError("duplicate test conftest initialization refused")

# 把 backend 目录加进 sys.path（和 test_memory.py 一样的做法）
backend_path = Path(__file__).resolve().parent.parent
if str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

# 会话已持久化到磁盘，必须让测试写临时文件，否则会污染应用真实的会话列表。
# SessionStore 在导入 app.main 时即构造，因此这些设置必须早于下面的 import。
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="ai-assistant-tests-")
# **数据根本身**也要隔离，不只是它下面那十几份文件的路径。
# 完整应用测试会获取数据根独占锁，因此测试必须使用独立临时数据根，不能接触实际服务数据。
os.environ["DATA_ROOT"] = _TEST_DATA_DIR
os.environ["SESSION_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "sessions.json")

# 测试统一以"本机管理员"运行：既无需真凭据，也保持既有断言不变。
# 鉴权本身的分支（401/403/503/enabled）由 test_authz_failclosed.py 与
# enforced 覆盖。
os.environ["AUTH_MODE"] = "disabled"
os.environ["ACCESS_TOKEN"] = ""
# 会话 Cookie 安全默认值为 Secure；TestClient 走 http://testserver，
# 不显式降级则 Cookie 根本回不来，cookie 鉴权在测试里等于没测。生产忘配不会
# fail-open——降级必须是这里的主动行为（判据见 tests/test_cookie_auth.py）。
os.environ["AUTH_COOKIE_SECURE"] = "0"
# 特权操作的二次验证默认开启；绝大多数既有用例直接打 /v1/admin/* 写接口，
# 统一在测试里关掉，需要演它的用例自己 monkeypatch 回 "1"。
os.environ["ADMIN_REAUTH_REQUIRED"] = "0"

# 身份库也是进程级单例。不指到临时目录，测试就会写进用户真实的
# data/users.json —— 那是越出本次改动范围的外部副作用。
os.environ["USERS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "users.json")

# 测试不得真调付费模型：预置一个假 provider，并把附件目录指向临时路径。
os.environ["PROVIDERS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "providers.json")
os.environ["UPLOAD_DIR"] = os.path.join(_TEST_DATA_DIR, "uploads")

# 长期记忆向量库同样是指不走的进程级单例：`memory_router` 导入时就构造
# `MemoryManager()`，它只认 CHROMA_DB_PATH。必须隔离实际记忆存储。
# 判据由 tests/test_test_isolation.py 守着，新增可重定向的存储时那里会红。
os.environ["CHROMA_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "chroma_db")

# 发版数据也必须使用测试隔离目录。不指走时
# `releases.runtime_manifest_path()` 解析到仓库 data/version.json——那是"告诉所有
# 手机有新版本"的公开宣告；`apk_cache.cache_dir()` 解析到 data/apk——那是线上正在
# 代管的字节。两者都由测试里随手构造的发布信息/假包写到。隔离判据从
# paths.DATA_PATH_ENV_VARS 派生（见 test_test_isolation.py），漏掉哪一只都在那里红。
os.environ["RELEASE_MANIFEST_PATH"] = os.path.join(_TEST_DATA_DIR, "version.json")
os.environ["APK_CACHE_DIR"] = os.path.join(_TEST_DATA_DIR, "apk")

# 任务账本同理：不指走的话，测试会把真 data/tasks.json 盖上戳。
os.environ["TASKS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "tasks.json")
# 偏好摘要与反馈原文也是导入期算成的模块常量，而且线上那个 300 秒定时器可能在
# 测试会话中途真的跑起来。只在 per-test monkeypatch 里改模块属性不够：CI 的仓库根
# 没有 data/preference.txt 时，data_file() 会回退到仓库根，定时器就会删根级
# preference-u_*.txt（由写入隔离测试检测）。必须在 import app 之前把
# 环境变量也指到测试临时根，让模块级默认值从一开始就不在仓库根；reload 后也仍读它。
os.environ["PREFERENCE_FILE"] = os.path.join(_TEST_DATA_DIR, "preference.txt")
os.environ["FEEDBACK_FILE"] = os.path.join(_TEST_DATA_DIR, "feedback.json")
# 一次性审批票据表现在也落盘（data/approvals.json）。指走之外还有一层要紧：
# 测试里每确认一次票据都会往这里写一次，而里面装着工具参数与执行结果。
# 覆盖判据在 test_test_isolation.py（清单从 paths.DATA_PATH_ENV_VARS 派生）。
os.environ["APPROVALS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "approvals.json")
os.environ["USAGE_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "usage.json")
os.environ["SCHEDULE_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "schedule.json")
os.environ["SCHEDULED_ACTIONS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "scheduled_actions.json")
os.environ["FENVER_SCHEDULED_SEARCH_ENABLED"] = "0"
# 意见反馈（user_feedback.json）同样是导入期算成模块常量的进程级单例：
# 必须在 import app.main 之前用环境变量指走，截图目录会跟着数据文件走（见
# user_feedback_storage._image_dir），所以指一条就够。
os.environ["USER_FEEDBACK_FILE"] = os.path.join(_TEST_DATA_DIR, "user_feedback.json")

# 审计账本也是进程级单例：不指走，测试里的每一次管理端动作都会盖上真实的
# data/audit.jsonl。隔离判据在 test_test_isolation.py，新增可重定向的存储时那里会红。
os.environ["AUDIT_LOG_PATH"] = os.path.join(_TEST_DATA_DIR, "audit.jsonl")

# 安全日志：与审计流水同一段。不指走时任何一次 401/429/登录失败都会写进
# 实际 data/security_log.jsonl——违反测试写入隔离（判据同 test_test_isolation）。
os.environ["SECURITY_LOG_PATH"] = os.path.join(_TEST_DATA_DIR, "security_log.jsonl")

# 搜索源密钥（博查/Tavily）同样是可指走的进程级存储。指到临时目录**且不写文件**：
# 缺文件 = 所有 API 源判「未启用」，降级链在测试里恒等于纯 Bing——这既是产品无 key
# 形态的镜像，也让既有那些改 `web_search.search` 的桩继续有效
# （若本机 data/search_keys.json 真配了 key，bocha 会抢在 Bing 前面答掉，那些桩就
# 全绿得没有意义了）。隔离判据同样在 test_test_isolation.py 的派生清单里。
os.environ["SEARCH_KEYS_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "search_keys.json")

# 搜索用量账本同样是进程级 JSON：指走之后**不建文件**，缺文件 = 空账，
# 于是任何一次 web_search 记账都只落进这个临时目录，碰不到用户真实的 data/。
os.environ["SEARCH_USAGE_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "search_usage.json")

# 运行时配置同样是指不走的进程级单例。指到临时目录之外，还要显式
# 把注册打开——产品默认注册是关的，而既有的注册/登录
# 用例全部从"注册可用"出发；注册关闭本身由契约测试单独判（test_v024_foundation_contract）。
os.environ["CONFIG_DB_PATH"] = os.path.join(_TEST_DATA_DIR, "config.json")
os.environ["REGISTRATION_OPEN"] = "1"
# 更新仓库在测试里钉回旧仓：候选只剩一个，出站假对象才数得准（test_release_probe
# 的"20 次问只出网 1 次"与失败重试那条都按每轮一趟算）。新仓在前、旧仓兜底的
# 回落序列由 test_v024_foundation_contract 里的  用例单独判。
with open(os.environ["CONFIG_DB_PATH"], "w", encoding="utf-8") as _f:
    json.dump({"registration_open": True, "update_repo": "abonla599/ai-assistant"}, _f)

with open(os.environ["PROVIDERS_DB_PATH"], "w", encoding="utf-8") as _f:
    json.dump([{
        "id": "fake-model", "label": "测试模型", "base_url": "https://example.invalid/v1",
        "api_key": "sk-test-000111222333", "model": "fake-chat",
        "supports_vision": False, "is_default": True,
    }], _f)

# 上面那份 providers.json 只挡住了"库已存在"这条路，挡不住**播种**那条：
# `ProviderStore._load()` 在一个它没见过文件的空路径上会走 `_seed_from_env()`，
# 而 `load_project_env()` 已经把项目根 `.env` 里的真 DEEPSEEK_API_KEY 灌进了
# os.environ（`override=False`，所以这里预先置空才算数——置空后 dotenv 不会覆盖）。
# 后果是**同一份代码在两种机器上给出相反的结果**：带着真 .env 的开发机上，
# 播种出的 deepseek-chat 抢走站级默认，凡是断言"私有记录不越权、回落默认"的用例
# 受环境影响而无法稳定验证。
# 只清这一颗变量，不碰别的——播种判据守的是密钥占位，与真凭据无关。
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["DEEPSEEK_BASE_URL"] = ""

# 嵌入密钥单源：`EMBEDDINGS_PROVIDER_ID` 是 provider 单源的指针。运行环境可能配置该变量，测试若不摘走，导入期构造的 MemoryManager 会去查那份 provider 库，
# "未设 id 走旧 api_key 路径"与"设了 id"两条分支就分不清是谁在跑。置空 = 指针未设，
# 测试从"旧部署形状"出发；要演单源分支的用例自己 setenv（见 test_embed_key_source.py）。
os.environ["EMBEDDINGS_PROVIDER_ID"] = ""

import pytest
from fastapi.testclient import TestClient
from app.main import app


class _FakeMessage:
    def __init__(self, content):
        self.content = content
        self.tool_calls = None

    def model_dump(self):
        return {"role": "assistant", "content": self.content}


class _FakeChoice:
    def __init__(self, content):
        self.message = _FakeMessage(content)
        self.delta = type("D", (), {"content": content})()


class _FakeCompletions:
    def create(self, **kwargs):
        content = "（测试回复）"
        return type("R", (), {"choices": [_FakeChoice(content)]})()


class _FakeChat:
    completions = _FakeCompletions()


class _FakeClient:
    chat = _FakeChat()


def text_as_events(text_fn):
    """把一个"逐块产出 str"的 stream_chat 桩包成同签名的 stream_chat_events 桩。

    聊天端点抽干的是 stream_chat_events，不是 stream_chat：过程帧必须在产生
    的那一刻进 run 缓冲，不能再等正文把它带出来（判据与来龙去脉见
    tests/test_live_trace_relay_v0292.py）。既有的端点用例一律以 stream_chat 为切面，
    不必重写：把同一个 spy 交给这里，两条切面就钉在一起，改一条漏一条会当场红。

    桩自己直接产出帧 dict 时也照收（原样透传），这样"要发 error 帧"那类用例可以复用
    同一个包装器。
    """
    from app.core import stream_events as se

    def events(model, messages, provider_id=None, temperature=0.7, max_tokens=4096,
               tools=None, max_tool_turns=5, user_id=None,
               cancel_event=None, on_upstream_start=None, before_round=None,
               usage_out=None, thinking_index=None):
        # usage_out 与真签名同步：端点的 producer 会传它，这里收下并忽略——
        # 纯文本桩不结 usage，done 帧自然不带（判据见 test_v0391_done_usage.py）。
        # thinking_index 同理：这一格是"发不发思考参数"的坐标，而文本桩根本不组装 kwargs，
        # 那条边界一律在真引擎上验（test_v0391_thinking_mapping.py §13 的抓包用例）。
        # 桩**必须收得下**它：真签名加了形参而桩没加，端点会当场 TypeError，
        # 红出来的信息看着像产品坏了——这正是 B4 与 `test_stream_tools.py:254` 的同一条纪律。
        for piece in text_fn(model, messages, provider_id=provider_id,
                             temperature=temperature, max_tokens=max_tokens,
                             tools=tools, max_tool_turns=max_tool_turns,
                             user_id=user_id, cancel_event=cancel_event,
                             on_upstream_start=on_upstream_start,
                             before_round=before_round):
            yield piece if isinstance(piece, dict) else se.content_frame(piece)

    return events


@pytest.fixture(autouse=True)
def _stub_llm_calls(monkeypatch):
    """把所有真实模型调用打桩：测试不应消耗额度，也不应因上游故障变红。"""
    import app.core.streaming as streaming
    import app.core.llm_client as llm_client
    import app.pipeline as pipeline
    import app.feedback_storage as feedback_storage
    import app.preference_analyzer as preference_analyzer

    # 反馈/偏好是相对路径常量，不重定向会写进仓库真实数据文件
    monkeypatch.setattr(feedback_storage, "FEEDBACK_FILE",
                        os.path.join(_TEST_DATA_DIR, "feedback.json"))
    monkeypatch.setattr(preference_analyzer, "FEEDBACK_FILE",
                        os.path.join(_TEST_DATA_DIR, "feedback.json"))
    monkeypatch.setattr(preference_analyzer, "PREFERENCE_FILE",
                        os.path.join(_TEST_DATA_DIR, "preference.txt"))

    monkeypatch.setattr(pipeline, "build_client", lambda provider: _FakeClient())
    monkeypatch.setattr(llm_client, "build_client", lambda provider: _FakeClient())

    # 与 app.core.streaming.stream_chat 同形状：同步生成器。写成 async 会让端点里的
    # `for chunk in ...` 当场 TypeError，而不是静默放过一次回归。
    def fake_stream(model, messages, provider_id=None, temperature=0.7, max_tokens=4096,
                    tools=None, max_tool_turns=5, user_id=None,
                    cancel_event=None, on_upstream_start=None, before_round=None,
                    thinking_index=None):
        # 形参要跟真函数一致：这个桩以前少两个参数，真签名一加参数，
        # 所有走流式端点的测试就一起 TypeError——而红出来的信息看着像产品坏了。
        # thinking_index 是 新加的那一格，本桩同样只收不用（理由见
        # `text_as_events` 里那段）；双向签名锁在 test_v0391_thinking_mapping.py §13。
        for piece in ("（", "测试", "回复）"):
            yield piece

    monkeypatch.setattr(streaming, "stream_chat", fake_stream)
    # 端点自 抽干 stream_chat_events：两条切面必须一起钉住，否则这个 autouse
    # 桩只挡住一半，剩下的用例会去碰真上游（然后以 TypeError 或网络超时收场）。
    monkeypatch.setattr(streaming, "stream_chat_events", text_as_events(fake_stream))

    # 第五本限流账是进程内的单调时钟状态：不清的话，整套跑下来前面的测试把
    # (127.0.0.1, default_user) 那 20 次额度用光，后面每一个 /v1/chat 都吃 429。
    # 那不是产品坏了，是账本在测试之间串味——它自己的判据在 test_chat_throttle.py。
    from app.core import auth_router as _auth_router
    _auth_router._CHATS.clear()
    yield


@pytest.fixture(autouse=True)
def _stub_dns_resolution(monkeypatch):
    """把 base_url 闸门里的 DNS 解析打桩：测试一律不许真去查 DNS。

    `providers._base_url_reject_reason` 对**域名**会先解析一次再判地址
    形状（此前缺口是"一个好名字 + 一条指着 127.0.0.1 的 A 记录"能过关）。不打桩
    有两个硬伤：

    1. 全套有 30 多处 `store.upsert(base_url="https://a.invalid/v1")` 这种假域名写法，
       而 `.invalid` 按 RFC 2606 恒 NXDOMAIN。闸门是 fail closed 的，于是这些用例
       会因为"解析不出来"被判拒——红的地方离产品坏没坏八丈远。
    2. 解析成不成随本机网络与 hosts 变，同一份代码在有网/断网的机器上给出相反结论。
       这个坑 conftest 顶部已经为 `.env` 记过一次（"同一份代码在两种机器上给出
       相反的结果"），DNS 是同一类外部状态，只是更不稳。

    这里给的是公网答案，等价于维持既有断言在 的可见行为。闸门自身的
    判据不在这里钉，在 `tests/test_v0342_ssrf_resolve_guards.py`：那里每条用例把
    答案换成它要演的那个地址，"解析到内网必须拒""解析不出必须拒""解析到公网必须放"
    三类各有用例——把解析闸门从 `_base_url_reject_reason` 里删掉，红的是那个文件。
    """
    from app.core import providers

    monkeypatch.setattr(providers, "_resolve_addresses", lambda host: ["93.184.216.34"])


@pytest.fixture(autouse=True)
def _isolated_throttle():
    """限流账本是模块级全局状态，每条用例都必须从空表开始。

    不清的话，任何多打几次坏码的用例（注册端点、以及会话/附件归属这类要猜
    令牌的用例）留下的计数会一路累到阈值上，把一个毫不相干的 assert 200 变成
    429——那时绿就只是算术运气。放在 conftest 而不是某个测试文件里，是因为它
    保护的是整个套件。

    每一本都要清，一本都不能少：两本记失败（登录/撞名、猜找回答案），两本记**成功**
    （注册数、改密数）。记成功那两本尤其经不起带出用例——"这条用例明明什么都没做错、
    只是正常工作了几次"就开始攒账，攒满之后后面随便一条断言 200 的用例会拿到 429；
    而 24 小时窗口那两本当天根本不会自己松开。

    清单从产品模块的 _LEDGERS 现取，不在这里手抄一遍账本名字：上一轮这里就是抄了四本，
    auth_router 新加一本时这份清单不会跟着长——漏掉的那本变成只胀不收，红还会红到离
    真凶很远的用例上。_LEDGERS 本身就是"有哪几本账"的唯一清单（_prune 用的也是它）。
    判据：把下面那行改成只清 list(_LEDGERS)[:3]（正好漏掉 _RESET_FAILS），
    tests/test_auth_endpoints.py 立刻红四条——猜错预算那条与数答案条数那条的两个参数各一
    条，而红的地方离真凶隔着好几条用例。

    只清"进用例"这一次。进出各清一遍等于两处互为备份，于是"漏清一处"这种错误永远测不
    出来（另一处会替它擦干净），而它恰恰是这条 fixture 存在的理由。出去不清也没有代价：
    下一条用例进来时还要再清。
    """
    from app.core.auth_router import _LEDGERS

    for ledger, _window in _LEDGERS:
        ledger.clear()
    # APK 代取那本不在 _LEDGERS 里（它在 web_router，窗口/上限都不同），但它同样是
    # 跨用例的进程内状态：不清的话，任何多点几次下载的用例会把 127.0.0.1 这一个
    # 来源攒到 429，饿死后面真点按钮的用例。加新闸门时这里跟着长。
    # 同版接力缓存：上一条用例成功取回的字节会替
    # 下一条把代取整个跳过——于是一条钉"取不到字节必须退发布页"的用例会拿着接力
    # 里的 200 红得莫名其妙。走 reset_apk_gates_for_tests()，让新增的闸门自动跟着清。
    from app.web import web_router
    web_router.reset_apk_gates_for_tests()
    # 工具频控账本同一性质（tools/executor 的滑动窗口，进程内、10 分钟不自动松）：
    # 任何多用了几次 execute_code 的用例会把 "anon" 攒到闸门阈值，后面断言"代码跑
    # 出来了"的用例会拿到一句"调用过于频繁"。
    from app.tools import executor as _tools_executor
    _tools_executor._FREQ_LEDGER.clear()
    # 管理员凭据失败账同样是按来源、窗口内不自动松的进程内状态：不清的话，
    # 前一条用例的坏令牌会把 127.0.0.1 攒到上限，后一条正常的 401 变成 429。
    from app.core import authz as _authz
    _authz.reset_admin_throttle_for_tests()
    yield


@pytest.fixture(scope="session", autouse=True)
def _cleanup_test_data():
    yield
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def _egress_gate():
    """会话级出网闸：整套测试不许真出网（含 DNS 查询本身）。

    复审在出网闸下跑全量时拦下了套件既有的若干次出站尝试（搜索降级打 cn.bing.com、
    假解析返回公网 IP 后真连）——「跑测试不出网」此前不成立。次数不写死：那个数随套件
    演化腐烂；预期数量基于实际生成的报告。
    逐处补桩挡不住这一类：触发它们的是全量顺序/时序（后台探测线程、跨用例状态），
    单文件跑不出来——所以装在会话级覆盖整套。只拦非环回：
    环回真服务器（uvicorn / ThreadingHTTPServer）与本地解析照常放行，bind/listen/accept
    不拦。形状与拦截清单见 tests/_egress_gate.py；自证（先证会拦、再证不误伤环回）见
    tests/test_egress_gate.py。
    """
    from pytest import MonkeyPatch
    from tests import _egress_gate as gate
    mp = MonkeyPatch()
    gate.install(mp)
    yield
    mp.undo()


# 上面那轮 CI 红换来的守卫：一次没还原成功的 monkeypatch 会把
# AUTH_MODE=enforced + ACCESS_TOKEN=boot-token 留满整场，于是三十条与故障毫不
# 相干的用例集体 401，红的地方离真凶隔了六个文件。
_PRISTINE_AUTH_ENV = {k: os.environ.get(k)
                      for k in ("AUTH_MODE", "ACCESS_TOKEN", "AUTH_COOKIE_SECURE",
                                "ADMIN_REAUTH_REQUIRED")}
_PREV_TEST = {"nodeid": None}


@pytest.fixture(autouse=True)
def _auth_env_pristine(request):
    """每条用例开跑前，全局鉴权 env 必须还是 conftest 设的那一份。

    换模式请走 enforced / wired / _memory_app 那类 fixture——它们用 monkeypatch，
    会自己还原。这里钉的不是业务行为而是"状态不许带出用例"：还原一旦中途抛，
    泄漏的是整个进程，而第一个撞上它的用例往往离真凶很远。让它红在这里，并且
    把上一个跑过的用例名字说出来——漏还原该只红一条，且当场报出嫌疑人。
    """
    prev = _PREV_TEST["nodeid"]
    _PREV_TEST["nodeid"] = request.node.nodeid
    drifted = {k: os.environ.get(k)
               for k, v in _PRISTINE_AUTH_ENV.items() if os.environ.get(k) != v}
    assert not drifted, (
        f"鉴权 env 带着上一条用例的状态进了这条用例：{drifted}"
        f"（期望 {_PRISTINE_AUTH_ENV}）。嫌疑人是上一条 {prev}——"
        "它的 monkeypatch 收尾多半被异常打断（pytest 的 undo 先回滚 setattr，"
        "再回滚 environ，前者一抛后者就不做了）。")
    yield


def peer_client(peer, **kwargs):
    """一个 TestClient，但每个 http 请求的 `scope["client"]` 被写成指定对端。

    为什么不直接传 `TestClient(app, client=(ip, port))`：那个关键字是 starlette 0.46
    才有的，而 `backend/requirements.txt` 钉的是 `starlette<0.41`——CI 装的就是那一份，
    用它写会 `TypeError`，凡是用例碰到这个夹具的全场报错（会使这一类测试
    弄红的：本地跑的是另一套解释器上的 starlette 1.0，两边结论不一样）。包一层 ASGI
    在哪个版本上都是同一件事：限流账看到的对端就是我们要演的那个。
    """
    class _SetPeer:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            # 透明转发：`client.app.routes` 这类自省（test_route_auth_contract 在用）
            # 不该因为中间包了一层就看不见真 app。
            return getattr(self._inner, name)

        async def __call__(self, scope, receive, send):
            if scope["type"] == "http":
                scope = {**scope, "client": peer}
            await self._inner(scope, receive, send)

    return TestClient(_SetPeer(app), **kwargs)


@pytest.fixture
def client():
    # 使用回环对端构造可信代理来源测试：
    # 公网流量一律由 cloudflared 从回环转进来。auth_router._client_ip 因此只在
    # "对端是回环"时才认 CF-Connecting-IP——夹具若用 TestClient 默认的
    # client="testclient"，那条判据会把每个请求都当成直连源站，五本限流账的
    # 按来源计费在测试里就全落回同一个桶（这次改判据时三条预算测试就是这么红的）。
    return peer_client(("127.0.0.1", 54321))

@pytest.fixture
def sample_messages():
    return [{"role": "user", "content": "你好"}]


# 注册请求体现在是三格齐全：用户名、密码、三条固定问题的答案（顺序与
# auth.RECOVERY_QUESTIONS 对齐）。每个测试文件各抄一份迟早会有一份抄漏，
# 于是"少一格也算过"的假绿就回来了。
RECOVERY_FIELDS = {"security_answers": ["新市场小学", "hehai2024", "李建国"]}


@pytest.fixture
def enforced(monkeypatch, tmp_path):
    """真实鉴权路径。

    全局 client 是 disabled 模式，人人都是本机管理员，在那里断言"普通用户
    拿到 403"等于什么都没测。模式已改为请求期读 env，所以只需换 env 与身份库。
    """
    from app.core.auth import AuthStore
    import app.core.authz as authz

    store = AuthStore(path=str(tmp_path / "users.json"))
    monkeypatch.setattr(authz, "auth_store", store)
    monkeypatch.setenv("AUTH_MODE", "enforced")
    monkeypatch.setenv("ACCESS_TOKEN", "boot-token")

    def as_user(username):
        """建一个普通用户，返回携带其令牌的请求头。

        走存储层而不是 HTTP：注册端点按来源限成功数，夹具若从那儿过，
        同一条用例里第 4 个用户就会莫名其妙拿到 429。
        """
        _, token = store.register(username=username, password="correct-horse-battery")
        return {"Authorization": "Bearer " + token}

    return as_user

# 沙箱可用性判断原先抄了三份（test_sandbox_concurrency 一处、test_tools 一处、
# 三个 backend/ 根下的手工脚本各自裸跑）。它决定的是"这条用例到底跑没跑"，
# 抄多了迟早有一份偷偷把 skip 写成通过。
_SANDBOX_IMAGE_BUILD_CMD = (
    "docker build -t ai-sandbox:latest -f docker/sandbox/Dockerfile docker/sandbox")


@pytest.fixture
def sandbox_language():
    """要真容器时先问一句能不能跑：缺什么就说清什么，缺就 skip。

    缺 Docker 不是产品的错，但把"没跑"记成"跑过了"是假的绿；一律 failure 又
    会让每台没装 Docker Desktop 的开发机长红。CI 显式构建 python 镜像
    （见 .github/workflows/tests.yml），所以在 CI 上这些用例是真在跑。
    返回一个 `sandbox_language("python") -> "python"` 形式的函数。
    """
    from app.sandbox.sandbox_manager import SandboxManager

    def _require(language):
        sm = SandboxManager()
        if sm.client is None:
            pytest.skip(f"Docker 守护进程不可用：{sm.unavailable_reason}")
        image = SandboxManager.LANGUAGE_IMAGES[language]
        try:
            sm.client.images.get(image)
        except Exception as e:
            pytest.skip(f"缺少沙箱镜像 {image}（{e}）；构建一次：{_SANDBOX_IMAGE_BUILD_CMD}")
        return language

    return _require


@pytest.fixture
def isolated_schedule(tmp_path, monkeypatch):
    """把日程文件挪进临时目录，并连进程内那份字典一起还原。

    `app.core.schedule` 是模块级全局（与 usage 同形），只设 env 不还原的话，一条用例
    写的安排会留给后面别人的断言。放这里而不是放某个测试文件：流式那条路
    （test_stream_tools）也要验它，两处各自 fixture 就是两份口径。
    """
    from app.core import schedule

    prev_plans, prev_path = schedule._plans, schedule._PATH
    path = tmp_path / "schedule.json"
    monkeypatch.setenv("SCHEDULE_DB_PATH", str(path))
    schedule.restore(path=str(path))
    try:
        yield path
    finally:
        schedule._plans, schedule._PATH = prev_plans, prev_path


# ---------- 测试数据写入隔离 ----------
# 放在文件末尾而不是顶部：共享夹具保留现有声明顺序。
# app.main 的导入发生在这段之前，但那条路只读不写：四条敏感路径在本文件顶部
# 就已用 env 指到临时目录（APPROVALS_DB_PATH 在 app.core.approval 导入时即生效），
# 所以不存在"导入期写盘"的窗口。
_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

import _prod_data_guard as _prod_guard  # noqa: E402 - 必须在 sys.path 补齐之后

_PROD_GUARD = _prod_guard.activate(_prod_guard.ProductionWriteGuard(
    repo_root=Path(__file__).resolve().parents[2],
    # 允许根两条：本文件的 _TEST_DATA_DIR（DATA_ROOT 的落点）与系统临时根
    # （pytest 的 tmp_path 在后者之下）。仓库目录本身永远不算，见 violations()。
    allowed_roots=[_TEST_DATA_DIR, tempfile.gettempdir()],
).install())


@pytest.fixture(scope="session", autouse=True)
def _production_data_write_guard():
    """整个 pytest 会话期间，测试进程不许写实际数据目录。

    三件事一起判（细节在 `_prod_data_guard` 的模块 docstring）：
    1. 写者归因——会话一开始就挂 `sys.addaudithook`，本进程任何写 `<repo>/data/**`
       的调用当场抛 `ProductionDataWriteError`；
    2. 会话对账——严格档（approvals / 两份 feedback）前后 `(mtime_ns, size)` 必须
       一致，`data/preference*.txt` 是线上 300 秒定时器的产物，只记录不判；
    3. fail-closed——会话前后都要求四条生效路径落在测试临时根内且不在仓库下。
    反例与"硬编码生产路径必须被报红"的自证在
    `tests/test_v0350_77_prod_data_write_guard.py`。
    """
    _PROD_GUARD.check_effective_paths("会话开始")
    yield
    _PROD_GUARD.finish()


@pytest.fixture(autouse=True)
def _prod_paths_stay_inside_the_test_tmp_root(_stub_llm_calls):
    """每条用例进出各查一次四条生效路径。

    依赖 `_stub_llm_calls` 是为了拿到"它已经 patch、但还没还原"的那一刻：用例若把
    `FEEDBACK_FILE` / `PREFERENCE_FILE` / `USER_FEEDBACK_FILE` 指到仓库 data/，
    收尾这一查会看见指向还没被 monkeypatch 撤回，于是当场红——而不是等下一次
    写盘时才发现。指到 `tmp_path` 的用例照常通过（系统临时根在允许根里）。
    """
    _PROD_GUARD.check_effective_paths("用例开始")
    yield
    _PROD_GUARD.check_effective_paths("用例结束")
