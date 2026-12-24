"""官网（`/`）的契约。

它和 PWA 同源、同一个 StaticFiles 类,所以缓存与 CSP 的行为必须和 /app 一致——
Cloudflare 已设「尊重现有标题」,源站一不表态,改版在朋友那边就是"改了没生效"
（2026-09-17 那次线上界面改版就是这么消失 80 分钟的）。
"""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.web.web_router import IMMUTABLE, asset_token

client = TestClient(app)


# ---------- 1. 挂载与不回归 ----------

def test_root_serves_the_site_with_the_same_cache_policy_as_app():
    """官网首页与 /app、/admin 是同一套页面口径——包括"允许晚 30 秒"这一笔。

    判据是拿 /app/ 的头来比，不是抄一份字面量：三处页面各自的价钱必须一起动，
    动一处就是第二份真相。窗口本身的大小钉在 tests/test_asset_versioning.py。
    """
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers["cache-control"] == client.get("/app/").headers["cache-control"], \
        "官网首页的缓存口径和 PWA 走岔了"
    assert "frame-src 'none'" in res.headers["content-security-policy"]


# 静态资源的整串 CSP。这一份是**故意**在测试里保留的字面量：拿
# `content_security_policy()` 跟响应比，是生成器跟它自己比——生成器被改坏时两边一起
# 变，这条锁谁也抓不住。资源没有内联脚本，所以这里就是不带 sha256 的底子；HTML 每页
# 多出来的哈希、探测页单独放开的 connect-src，由 tests/test_v0350_csp_hash.py 钉。
STATIC_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-src 'none'; "
    "frame-ancestors 'none'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


def test_site_assets_are_public_and_uncached():
    """`/site/...` 是官网资源。公开是刻意的(css 和截图不含任何用户数据)。

    不带水印的那一个地址必须回 no-cache —— Cloudflare 已设「尊重现有标题」,
    源站不表态就等于让别人的缓存策略替我们决定。带当下水印的那一个才允许长缓存,
    两条一起写是因为它们是一对：省掉回源的收益,不能拿"把人钉在旧文件上"去换。
    """
    res = client.get("/site/site.css")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-cache"
    fresh = client.get("/site/site.css", params={"v": asset_token()})
    assert fresh.headers["cache-control"] == IMMUTABLE, "官网资源拿不到长缓存：首屏还是每趟回源"
    # 整串相等而不是 in：这一条是"生成器被改坏"的独立证据（判据见 STATIC_CSP 那段）。
    # 资源没有内联脚本，所以两条取的都不带哈希；带水印与不带水印的 CSP 必须同一串。
    assert res.headers["content-security-policy"] == STATIC_CSP, \
        f"静态资源的 CSP 被改了：{res.headers['content-security-policy']!r}"
    assert fresh.headers["content-security-policy"] == STATIC_CSP


# ---------- 1b. 安全响应头：点击劫持 / 嗅探 / Referrer / HSTS ----------

def test_the_landing_page_csp_forbids_framing():
    """页面那条 CSP 自己也得有 frame-ancestors：XFO 被老浏览器忽略时它兜底。"""
    res = client.get("/")
    assert res.status_code == 200
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"], \
        "CSP 里没有 frame-ancestors：别的站可以把官网嵌进自己的 iframe"


@pytest.mark.parametrize("path,expected", [
    ("/", 200),
    ("/admin/", 200),
    ("/app/", 200),
    ("/v1/sessions", 200),        # JSON 接口：没有 CSP 的那一档，三枚常驻头照旧
    ("/no-such-page-anywhere", 404),  # 框架 404：中间件不许只认已挂载的路由
])
def test_every_response_shape_carries_the_three_standing_headers(path, expected):
    """XFO / nosniff / Referrer 挂在全局中间件上，就不许按路径挑形状。

    只测 `/` 时，中间件被误改窄成"只对页面生效"也一样绿——而 /v1/* 的 JSON 与框架
    404 恰好是最容易被嵌进 iframe 拿去做界面伪装的一档。HSTS 是有条件的那枚，
    它的正负控在下面单独判。
    """
    res = client.get(path)
    assert res.status_code == expected, res.text
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["referrer-policy"] == "no-referrer"


def test_health_is_covered_by_the_global_header_middleware():
    """/health 没有 CSP，点击劫持防护全靠 main.py 那层全局中间件。"""
    res = client.get("/health")
    assert res.status_code == 200
    assert "content-security-policy" not in res.headers  # 前提：它不是页面那条路
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["referrer-policy"] == "no-referrer"


def test_hsts_follows_self_origin_not_the_inbound_scheme(monkeypatch):
    """cloudflared 回源是 http，所以 HSTS 只能按 `_self_origin` 判，不能看 scheme。"""
    import app.main as main_module

    # 默认夹具的 Host 是 testserver，不是我们的域名 → 一枚 HSTS 都不许发
    assert "strict-transport-security" not in client.get("/").headers

    monkeypatch.setattr(main_module, "_self_origin",
                        lambda request: "https://ai.fenever.xyz")
    res = client.get("/")
    assert res.headers["strict-transport-security"] == \
        "max-age=31536000; includeSubDomains"

    # 空串 = 不是我们的 https 源（含本机 localhost）→ 不许发，否则开发时被钉死在 https
    monkeypatch.setattr(main_module, "_self_origin", lambda request: "")
    assert "strict-transport-security" not in client.get("/health").headers


def test_unknown_paths_still_get_the_framework_json_404():
    """没被认领的路径仍是框架那副 JSON 404,没被静态兜底吞掉。

    但别把这条当成 R7 的防线:它抓不住 `app.mount("/")` 本身 —— StaticFiles
    找不到文件时抛的是 HTTPException(404),FastAPI 同样把它序列化成
    application/json,换上根 Mount 这条照样绿(本轮 RED 就是这么露馅的)。
    真正抓得住根 Mount 的是另外两条:test_trailing_slash_semantics_are_untouched
    (`/health/` 只有 redirect_slashes 还活着才回 200;同一条语义的安全侧由
    `test_auth_endpoints.py` 的 `test_trailing_slash_cannot_dodge_the_throttle` 钉)与
    test_site_assets_are_public_and_uncached
    (`/site/site.css` 得真有这么个前缀,根 Mount 只会拿它去找 SITE_DIR 下的
    site/site.css)。
    """
    res = client.get("/no-such-page-anywhere")
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")


def test_the_json_status_page_is_gone():
    """旧接口回的是 {"status":"running","service":...,"version":"1.0.0"}。

    原来这里扫的是子串 `"status"`，2026-09-19 它误伤了自己：复制链接的提示用了
    `role="status"`（那是给读屏用户的实时区域，该留）。改成扫那段 JSON 独有的字段，
    钉的还是同一件事——根路径不该再回机器话。
    """
    page = client.get("/").text
    for marker in ('"service"', '"default_model"', '"version": "1.0.0"'):
        assert marker not in page, f"根路径还在回那段机器话：{marker}"


def test_app_admin_health_and_docs_still_work():
    """第一轮变异检验证明:真正抓得住"挂载位置放错"的是这一条,不是别的。"""
    assert client.get("/app/").status_code == 200
    assert client.get("/admin/").status_code == 200
    health = client.get("/health")
    # 判据是"答得出那张 checks 表"，不是某个具体的 status 值：CI 里没有真密钥，
    # 钉死 ok 会让这条锁随配置漂移。
    assert health.status_code == 200 and health.json()["checks"]
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_trailing_slash_semantics_are_untouched():
    """官网上线不许动 redirect_slashes:`/health/` 仍应被引导回 /health。"""
    assert client.get("/health/").status_code == 200


# ---------- 2. 文案红线（诚实账）----------
# 每条都对应 spec §4 的一行证据。页面写谎比不写更糟：来的人照着做完发现对不上,
# 就再没有第二次机会。

def _page() -> str:
    return client.get("/").text


def test_no_admin_entry_on_the_official_page():
    assert "/admin" not in _page(), "把管理面地址印到官网上,等于白送攻击面"


def test_no_desktop_installer_claims():
    page = _page()
    for banned in ("Flutter", "Setup.exe", "AI智能助手_Setup", "Program Files"):
        assert banned not in page, f"{banned} 是 2026-09 之前的桌面版文案,已经不成立"


def test_invite_code_is_stated_as_not_needed():
    page = _page()
    assert "不需要邀请码" in page
    assert "向作者要" not in page, "v0.11 起自助注册,这句会把人挡在门外"


def test_what_stays_unavailable_and_what_became_real():
    """代码执行与扫描版 PDF 仍留在「当前未开启」；联网搜索 2026-09-22 起是现成能力。

    两半都要钉：
    - 还开不了的东西不许被写成现成的（"沙箱"仍禁在正文）；
    - 已经开得了的东西不许继续装作开不了——官网低估自己也是不诚实，而且这条一旦
      反向钉住，将来谁把搜索源改回坏的那条路，正文与代码就当场对不上。
    节的边界按 `<section id="not-now">` 这个标签算，不按「当前未开启」这四个字算：
    正文里一句指引会把锚点提前，那样 head 就悄悄漏掉真那一节（Task 3 实拍轮露过馅）。
    """
    page = _page()
    anchor = page.find('<section id="not-now">')
    assert anchor != -1, "没有「当前未开启」这一节"
    end = page.find("</section>", anchor)
    assert end != -1, "「当前未开启」那一节没闭合"
    body = page[anchor:end]
    for term in ("代码执行", "扫描版 PDF"):
        assert term in body, f"「{term}」仍应在该节里说明"
    assert "联网搜索" not in body and "能查实时信息" not in body,         "搜索已经能用了，还挂在「当前未开启」里就是低估"
    head = page[:anchor] + page[end:]
    assert "沙箱" not in head, "「沙箱」被当成现成能力写进了正文"
    can = head.find('<section id="can-do">')
    can_end = head.find("</section>", can)
    assert can != -1 and can_end != -1, "找不到「已有功能」那一节"
    assert "能查实时信息" in head[can:can_end], "搜索没被写进「已有功能」"
    assert "来源" in head[can:can_end] and "查不到" in head[can:can_end],         "那条卡片必须自带限定：结果附来源、查不到就说查不到"


def test_the_alarm_permission_claim_matches_the_manifest():
    """官网那句关于「精准闹钟」的话必须与清单里真正声明的那条权限是同一件事。

    2026-09-22 之前两处都写着"不申请"。这类分裂不需要想象力：改清单的人不会想起去改官网，
    而官网谎了对外一声不响——没人会在决定装不装的时候去翻 AndroidManifest。所以这条从清单
    反向推页面（页面那句话只是它的投影），同时要求页面必须提这件事一次：否则"把那句谎删掉"
    也能让这条锁悄悄绿掉。
    """
    manifest = (Path(__file__).resolve().parents[2]
                / "android-native" / "app" / "src" / "main" / "AndroidManifest.xml")
    declared = "SCHEDULE_EXACT_ALARM" in manifest.read_text(encoding="utf-8")
    page = _page()
    denial = re.search(r"不(获取|申请)(精确|精准)闹钟", page)
    assert "精准闹钟" in page, "官网对这件事一个字不提了：那句承诺悄悄消失也是谎"
    assert bool(denial) is (not declared), (
        f"清单声明了精准闹钟权限={declared}，官网却在说"
        f"「{denial.group(0) if denial else '（没有否认）'}」：两处得说同一件事")


# ---------- 2c. 隐私断言 ↔ 反馈路由同源（安全单 S2）----------
# 官网 FAQ 那句「谁能看到我的数据？」和反馈管理面真实的返回形状是同一件事的两面。
# 今天反馈正文确实出那道门（`_user_feedback_public` 带着它，列表与导出都走这份形状），
# 文案就不许写「只有你」；反过来，哪天它从那道门摘掉而文案不动，那句"读得到"就成了
# 新的谎。两个方向各自当场红——这半枚顺序就是"锁不是为已有结果写的"的证据。
# 字段名单**从响应现取**，测试里不留第三份抄本（本仓反复付钱的那一族）。

ADMIN_READS_FEEDBACK_CLAIM = "服务提供者可查看反馈正文"
SOLE_VIEWER_CLAIM = "只有你"
# 只用于自检"派生被换成手抄"：这几枚键名一旦以字面量出现在下面两枚锁的源码里，
# 就说明名单被抄了第三份。`text` 与 `id` 不在其列——那是这把锁真正要判的两枚键名。
_ROSTER_NAMES = ("user_id", "email", "image_count", "created_at", "read_at")


def _privacy_faq_answer() -> str:
    """首页的简短隐私入口必须指向同源、可公开读取的完整数据处理说明。

    实际反馈路由值仍由下方用例即时取证；不能因首页删减文案而隐藏可见范围。
    """
    page = _page()
    at = page.find("谁能看到我的数据")
    assert at != -1
    faq = page[at:page.find("</details>", at)]
    assert 'href="/site/privacy.html"' in faq, "首页没有链接完整的数据与隐私说明"
    res = client.get("/site/privacy.html")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert "其他普通注册用户不能读取" in res.text
    answer = re.search(r"<h2>服务处理范围</h2>\s*<p>(.*?)</p>", res.text, re.S)
    assert answer, "缺少服务处理范围的实质说明"
    return answer.group(1)


def _feedback_route_fields(monkeypatch, tmp_path) -> set:
    """反馈管理面**此刻真实的**返回字段：先落一条探针，再读列表里的第一条。

    存储指进本用例的临时目录（与 `test_user_feedback.uf_file` 同一做法），探针那条
    不落任何人案头；名单从响应现取，不在测试里抄第二份。
    """
    from app import user_feedback_storage
    monkeypatch.setattr(user_feedback_storage, "USER_FEEDBACK_FILE",
                        str(tmp_path / "user_feedback.json"))
    posted = client.post("/v1/user-feedback", json={"text": "同源锁探针"})
    assert posted.status_code == 200, \
        f"探针反馈没被收下，同源锁无从派生：{posted.status_code} {posted.text}"
    listed = client.get("/v1/admin/user-feedback")
    assert listed.status_code == 200, f"反馈列表没答 200：{listed.status_code} {listed.text}"
    items = listed.json().get("items") or []
    assert len(items) == 1, f"列表里拿到的不是那一条探针（{len(items)} 条）：同源锁在空转"
    return set(items[0])


def test_the_privacy_faq_and_the_feedback_route_stay_the_same_story(monkeypatch, tmp_path):
    """文案 ↔ 路由同源：正文还出那道门，FAQ 就不许宣称「只有你」。

    判的是可见性这件事，不是某个具体措辞：
      · 反馈响应仍带正文 → 文案必须如实写明管理员处理反馈时读得到，且不许出现「只有你」；
      · 正文从那道门摘掉而文案不动 → 「读得到」变成新的谎，同样红。
    会话、记忆、附件那三样今天是严格按属主的（`_require_session_owner`、记忆的身份只
    来自凭据、附件读取带 owner 闸），所以"别的注册用户碰不到"这句留着；今天成立、
    明天不成立的写法是"管理员读了也留痕"那一句——反馈的列表与导出并没有记那一笔。
    """
    fields = _feedback_route_fields(monkeypatch, tmp_path)
    assert "id" in fields, f"列表返回的不是反馈记录那一形状：{sorted(fields)}"
    answer = _privacy_faq_answer()
    if "text" in fields:
        assert SOLE_VIEWER_CLAIM not in answer, (
            f"反馈正文还从管理面这道门出去（响应字段 {sorted(fields)}），"
            f"FAQ 却还写着「{SOLE_VIEWER_CLAIM}」：{answer}")
        assert ADMIN_READS_FEEDBACK_CLAIM in answer, (
            f"反馈响应今天仍带正文，文案却不再如实说管理员读得到——把谎删掉不等于说了实话：{answer}")
    else:
        assert ADMIN_READS_FEEDBACK_CLAIM not in answer, (
            f"反馈响应里已经没有正文这个字段（{sorted(fields)}），"
            f"文案还宣称「{ADMIN_READS_FEEDBACK_CLAIM}」：这句今天不成立：{answer}")


def test_the_feedback_field_list_is_derived_from_the_route_not_copied_by_hand():
    """第四枚牙：把现取的名单手抄成常量，这把锁必须红。

    `inspect.getsource` 拿到的是文件里此刻那份源码，所以两种改法都跑不掉：
      · 同源锁不再调用现取那一步（改读别处给的名单）→ 红；
      · 派生那一步不再打真实响应（改成字面量）→ 红；
      · 任意一处冒出 ≥2 枚只有抄本才需要的键名字面量 → 红。
    """
    import inspect
    helper = inspect.getsource(_feedback_route_fields)
    lock = inspect.getsource(
        test_the_privacy_faq_and_the_feedback_route_stay_the_same_story)
    assert "_feedback_route_fields(" in lock, \
        "同源锁不再现取字段：它守的是别人抄给它的那份名单"
    assert "/v1/admin/user-feedback" in helper, \
        "派生不再打反馈管理面的真实响应：这把锁没有来源了"
    for name, part in (("派生函数", helper), ("同源锁", lock)):
        copied = sorted(n for n in _ROSTER_NAMES if '"%s"' % n in part)
        assert len(copied) < 2, (
            f"{name} 的源码里冒出 {len(copied)} 枚手抄的反馈字段名 {copied}："
            "名单只许从响应现取，测试里不许有第三份")


def test_the_android_button_downloads_through_our_own_endpoint():
    """点「安卓版」要直接落盘，而不是把人丢到 GitHub 页面上自己找那颗按钮。

    页面里不许留任何带版本号的资产名：下一次发版它就腐烂（这条判据从原来那条
    "指向 releases/latest" 的锁继承下来，换了方向但换了理由——现在指向的是我们自己的
    代理端点，版本号那件事全部留在服务端那份快照缓存里判断，今天 30 秒一换）。
    """
    page = _page()
    button = re.search(r'<a[^>]*class="btn[^"]*"[^>]*href="([^"]+)"[^>]*>\s*安卓版', page)
    assert button, f"找不到安卓版那颗按钮：{page[:200]}"
    assert button.group(1) == "/site/android.apk", f"按钮指向 {button.group(1)}，不是我们自己的下载端点"
    assert not re.search(r"ai-assistant-[0-9][\d.]*\.apk", page), "页面里出现了带版本号的资产名"
    assert "github.com/abonla599/fenver" in page, "源码入口还在，别顺手把它也删了"


def test_the_brand_says_fenver():
    """v0.24 定名落地：品牌位都得是 Fenver，描述性词「AI 智能助手」留在 title 里——
    test_api 与 test_integration 还在拿它钉根路径，两处说的必须是同一件事。

    2026-11-01 首屏 h1 从品牌名换成标语（「自己的服务器，数据不出门。」）：导航栏
    已经有品牌名，首屏再拿 96px 写一遍，等于用最贵的一行说读者已经知道的事；页面
    真正要讲的是"数据不出门"，那句才该是 h1。判据因此从「h1 里必须是 Fenver」
    换成「品牌位（title / 导航）必须是 Fenver，且首屏主标题确实存在」——真正要防的
    一直是"品牌被改成别的名字"，不是"h1 这一格必须叫 Fenver"。
    """
    page = _page()
    title = re.search(r"<title>([^<]+)</title>", page)
    assert title and title.group(1).startswith("Fenver"), \
        f"页面标题的品牌位变了：{title.group(1) if title else '（没有 title）'}"
    assert 'class="brand">Fenver<' in page, "导航品牌位还没换名"
    assert '<h1 class="hero-title">' in page, "首屏主标题不见了"
    assert "AI 智能助手" in page, "描述词不该被品牌名顶掉——它还是这个产品是什么的答案"


def test_open_source_section_states_license_build_path_and_registration():
    """开源区块的三句实话：协议、自建文档指针、注册口径。

    每一条都对着仓库里的真实状态：LICENSE 是 Apache-2.0；docs/INSTALL.md 存在
    （T2.6 交付物）；config_store 默认 registration_open=False、管理员建号。
    页面写了但后端不是——那是本文件从第一天就防的谎形。
    """
    page = _page()
    anchor = page.find('<section id="open-source">')
    assert anchor != -1, "站已开源，官网却不提：开源区块不见了"
    body = page[anchor:page.find("</section>", anchor)]
    assert "Apache-2.0" in body
    assert "INSTALL.md" in body
    assert "默认关闭自助注册" in body, "开源版注册口径不许写反：默认是关"
    assert "github.com/abonla599/fenver" in body


def test_the_page_never_states_a_version_number():
    """页脚原先写着「当前版本 v0.13」,而 v0.14 已经在昨天发出去了——那句话现在就是谎。

    和上一条同一个形状:凡是能从别处实时读到、且会自己变的事实,不抄进静态页面。
    版本号在 GitHub Releases 那一页,那个链接不会腐烂。
    """
    import re
    hits = re.findall(r"v\d+\.\d+", _page())
    assert not hits, f"页面硬编码了版本号，下一次发版它就变成谎：{hits}"


def test_domain_spelling():
    """域名只差一个字母,错一个就是别人的站(或一个不存在的站)。

    `feverner` 是 2026-09-20 真写进过发布说明的那一种（两个字母换了位置），
    当时的清单里没有它，所以这条锁放过了它——清单要跟着栽过的跟头长。
    """
    page = _page()
    assert "ai.fenever.xyz" in page
    for wrong in ("feverver", "fenerver", "fenevrr", "feverless", "feverner", "feniwer"):
        assert wrong not in page, f"域名拼错：{wrong}"


# ---------- 3. 零外部请求 ----------

def test_no_third_party_subresources():
    """样式和图片必须都在站内。第三方 src 既是外部请求、也是别人挂了我们不知道的
    东西(它今天还在,明天不一定)。"""
    import re
    page = _page()
    for src in re.findall(r'<(?:img|link|script)[^>]*\b(?:src|href)="([^"]+)"', page):
        assert not src.startswith("http"), f"外部子资源:{src}"
        assert not src.startswith("//"), f"协议相对的外部子资源:{src}"


def test_absolute_links_only_to_the_two_hosts_we_own():
    import re
    page = _page()
    allowed = ("https://ai.fenever.xyz", "https://github.com/abonla599/fenver")
    for href in re.findall(r'href="(https?://[^"]+)"', page):
        assert href.startswith(allowed), f"链到了别人的地方:{href}"


def test_scripts_are_same_origin_only():
    """2026-09-19 改口：原来这条叫"零 JavaScript"，轮播和滚动渐显把它作废了。

    留下来的红线是**零外部依赖**：脚本只许从 /site 下自己拿，不许出现任何
    第三方 src、内联事件处理器或 import()。CDN 上"今天还在、明天不一定"的东西
    不该出现在一个自己托管的官网上。
    """
    page = _page()
    # 水印后缀见 tests/test_asset_versioning.py；这条只管"脚本从哪来"，把 ?v= 剥掉再看。
    srcs = [s.split("?")[0] for s in re.findall(r'src="([^"]+)"', page)]
    assert "/site/site.js" in srcs, "交互脚本要走自己的 /site 前缀"
    for bad in ("<script src=\"http", "<script src='http", "import(", "onclick=",
                "onload=", "addEventListener(\"click\",window."):
        assert bad not in page, f"外部依赖或内联事件处理器：{bad}"


def test_landing_page_has_the_six_sections():
    page = _page()
    for sid in ("can-do", "shell-only", "start", "not-now", "shots", "faq"):
        assert f'id="{sid}"' in page, f"缺这一节:{sid}"


# ---------- 4. 实拍图：存在、被引用、不许把页面压垮 ----------

def test_approved_real_screenshots_are_present_and_small():
    """Keep all four historical assets; display only the two safe historical
    pages. Registration/settings show outdated operator wording and are not
    suitable marketing evidence. The current-preview illustration is native HTML.
    """
    import os
    from app.web.web_router import SITE_DIR
    historical = ("img/register.jpg", "img/chat.jpg", "img/memory.jpg", "img/settings.jpg")
    for name in historical:
        assert os.path.isfile(os.path.join(SITE_DIR, name.replace("/", os.sep)))
    page = _page()
    approved = ("img/chat.jpg", "img/memory.jpg")
    total = sum(os.path.getsize(os.path.join(SITE_DIR, name.replace("/", os.sep))) for name in approved)
    for name in approved:
        assert page.count(f'src="/site/{name}') == 1, f"{name} 没被引用或重复渲染"
    assert "img/register.jpg" not in page and "img/settings.jpg" not in page
    budget = 600 * 1024
    assert total < budget, f"实拍合计 {total} 字节，超了 {budget}"


def test_the_site_uses_no_gradients():
    """官网这次明确定的是实色 + 硬边；渐变会把“编辑式粗野主义”稀释回普通落地页。"""
    assert "gradient" not in _css().lower(), "site.css 里又出现了渐变"


def test_only_the_first_screenshot_loads_eagerly():
    """Only the first of the two approved historical screenshots is eager."""
    import re
    imgs = re.findall(r"<img\b[^>]*>", _page())
    assert len(imgs) == 2, f"仅允许两张已核验历史图：{len(imgs)}"
    assert 'fetchpriority="high"' in imgs[0], \
        f"首屏那张没有提到高优先：{imgs[0][:70]}"
    for tag in imgs[1:]:
        assert 'loading="lazy"' in tag, f"后面那张在抢首屏带宽：{tag[:70]}"


def test_no_placeholder_left_in_shots():
    """占位块留着就是"页面还在施工"。Step 3-5 必须把它们换成真 img。"""
    assert "实拍位" not in _page()


def test_image_claim_always_carries_the_vision_qualifier():
    """提到"能看图"的那一行，必须带视觉限定。

    读图取决于当前模型有没有视觉，不是产品开关：一旦页面上出现一句光秃秃的
    "发图片它就能读"，来的人就会照着做然后发现读不出来。上一轮是靠人眼盯住的，
    这条把它变成断言——把那句限定删掉，这里立刻红。
    触发词在 2026-09-22 跟着文案扩了一次：措辞从"图片"改成"截图/识图"，要求没变，
    但守卫盯的词得跟着换，否则它检查的是一个页面上已经不存在的词。
    扫描版 PDF 那条在「当前未开启」节里，它自己就是否定句，不算数。
    """
    page = _page()
    cut = page.find('<section id="not-now">')
    assert cut != -1, "没有「当前未开启」那一节"
    for lineno, line in enumerate(page[:cut].splitlines(), 1):
        if any(w in line for w in ("图片", "拍照", "截图")):
            assert "视觉" in line, (
                f"页面第 {lineno} 行提到看图却没有视觉限定,"
                f"这句会被读成无条件能读图：{line.strip()[:90]}"
            )
    assert any(w in page[:cut] for w in ("图片", "截图", "识图")), \
        "整页不再提任何「能看图」的说法——那这条守卫该跟着改,不是默默放行"


# ---------- 5. 打包：spec 里没列目录,冻结版就没有这一页 ----------

def test_pyinstaller_spec_ships_the_site_dir():
    """这条存在,是因为 `run_backend.spec` 自己的注释写着"这条不会让任何测试变红",
    而同一形状的 static 缺失崩过一次 EXE 启动。CI 不跑 PyInstaller,所以断言落在
    spec 文本上：它是构建的真相源,漏了它就该在这里红,而不是等线上 404。"""
    import os
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(root, "run_backend.spec"), encoding="utf-8") as f:
        spec = f.read()
    assert "backend/app/web/site" in spec, "datas 里没带 site/,冻结版 EXE 的 / 会找不到页面"
    assert "'app/web/site'" in spec or '"app/web/site"' in spec, \
        "datas 的目标解包路径必须是 app/web/site,和 _site_dir() 的 frozen 分支一致"



# ---------- 6. 计算器：实测通过才许上架 ----------

def test_calculator_card_states_it_uses_a_tool():
    """2026-09-19 真机验过才算数：让线上模型算 math.factorial(50)，日志里出现
    `[Stream] 调用工具: calculator(...)`，回灌后答出与本地 math.factorial(50)
    逐位相同的 65 位数。

    断言的是"走工具"而不是"会算数"——上一版卡片写的就是"会算数"，而模型当时
    是心算的（第一次答 420 对，第二次要求用工具时它答"我无法调用外部计算器工具"）。
    """
    page = _page()
    cut = page.find('<section id="can-do">')
    assert cut != -1
    card = page[cut:page.find("</section>", cut)]
    assert "计算工具" in card, "计算器实测通过了，这张卡片还没回来"
    assert "计算器" in card, "只说会算数不说怎么走：读者会以为是模型心算"
    assert "心算" in card or "不是" in card, "要把它和'模型自己算'区分开"


# ---------- 7. 轮播与主题切换：交互也得有红线 ----------

def test_all_approved_shots_are_visible_at_once():
    """Both approved historical shots remain on the page, not in a carousel.
    They can open as same-origin full-resolution images; no automatic motion.
    """
    page = _page()
    cut = page.find('<section id="shots"')
    assert cut != -1
    block = page[cut:page.find("</section>", cut)]
    for name in ("chat", "memory"):
        assert f'src="/site/img/{name}.jpg' in block
        assert f'href="/site/img/{name}.jpg' in block
    assert "img/register.jpg" not in page and "img/settings.jpg" not in page
    assert "历史版本实拍" in block
    assert "data-carousel" not in block and 'aria-label="暂停轮播"' not in block
    assert "setInterval" not in _js()
    assert ".landing .shot-grid { grid-template-columns: repeat(2,minmax(0,1fr));" in _css()


def test_the_site_ships_one_fixed_dark_palette_with_no_toggle():
    """官网只有一套深色，没有日间/夜间切换，也不跟随系统。

    2026-11-01 按用户要求定死配色：手机上系统深色会把页面翻成黑底荧光绿，再叠一个
    "能切回去"的开关，等于把配色的决定权交给访客的浏览器。定死之后判据不是"默认哪
    一套"，而是"页面里根本不该有第二套"——没有主题属性、没有切换键、没有随系统走的
    媒体查询、没有把偏好写进站点存储。

    扫的是 SITE_DIR 下**所有**引用 site.css 的页面，不只是首页。首页定死了、更新日志
    还留着旧开关的话，从首页点进去就是一次颜色跳变，等于白定一遍（第一版只查首页，
    changelog.html 就是这么漏下去的）。probe.html 自带内联样式、不引 site.css，
    不在管内——它本来就是深色。
    """
    import glob as _glob
    import os
    from app.web.web_router import SITE_DIR

    pages = {}
    for path in sorted(_glob.glob(os.path.join(SITE_DIR, "*.html"))):
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if "/site/site.css" in src:
            pages[os.path.basename(path)] = src
    # 正向对照：这两页都得扫到，否则下面是空转。
    assert {"index.html", "changelog.html"} <= set(pages), \
        f"没扫到该管的页面，这条锁在空转：{sorted(pages)}"

    for name, page in pages.items():
        assert "data-theme" not in page, f"{name} 又按主题属性分套了"
        assert "themeBtn" not in page, f"{name} 的主题切换键又回来了"
        assert "切换到深色" not in page and "切换到浅色" not in page, \
            f"{name} 上还留着切换键的无障碍文案"
        assert "site-theme" not in page, f"{name} 还在首屏脚本里恢复主题偏好"
        assert 'name="color-scheme" content="dark"' in page, \
            f"{name} 没有向浏览器声明自己是深色"
        assert "#f7f8fa" not in page, f"{name} 的 theme-color 还是原来的浅色底"

    css = _css()
    assert "prefers-color-scheme" not in css, "又在跟随系统明暗：那等于第二套配色"
    assert "color-scheme: dark" in css, "样式表没有向浏览器声明自己是深色"
    assert "site-theme" not in _js(), "主题偏好又被记下来了"


def test_the_site_chrome_icons_follow_the_fenver_icon_language():
    """v0.36.1 图标批（官网侧）：UI 图标与 PWA、原生同一套语言。

    雪碧图不跨文档——官网与 PWA 是两份 HTML，跨文件 `<use>` 要引外链，而外链图标
    正是这批改版要消灭的东西，所以官网的图标直接按语言内联重画。这条锁钉的是
    口径而不是复制几何：24 格画板、描边 1.8、圆头圆角、不填充。
    品牌 logo/插画（若有）不在这条管内。
    2026-11-01 定死深色后，太阳/月亮随切换键一起退场，只剩回顶这一枚。

    负控：旧的那枚**填充**月亮路径不许回来；画板被改成非 24 格时判据当场红。
    """
    page = _page()
    grids = re.findall(r'<svg viewBox="0 0 (\d+) (\d+)"', page)
    assert grids, "官网找不到任何内联 svg 图标：回顶那枚被搬去哪了"
    assert all(g == ("24", "24") for g in grids), f"官网图标画板不再是 24 格网：{grids}"
    assert 'M21 12.8A9' not in page, "旧填充月亮回来了：语言里除状态点外不填充"
    css = _css()
    for sel in (".totop svg",):
        rule = re.search(re.escape(sel) + r" \{([^}]*)\}", css)
        assert rule, f"{sel} 的描边规则丢了：语言口径没人守了"
        for tooth in ("stroke-width: 1.8", "stroke-linecap: round",
                      "stroke-linejoin: round", "fill: none", "stroke: currentColor"):
            assert tooth in rule.group(1), f"{sel} 少了语言口径的一牙：{tooth}"
    # 回顶箭头带翎口折角（签名二）：两翼末端各有一个 2 单位钩。
    arrows = re.findall(r'<svg viewBox="0 0 24 24"[^>]*><path d="([^"]+)"/></svg>', page)
    up = [d for d in arrows if d.startswith("M12 19.4V5.6")]
    assert up and "7.9 12.4" in up[0] and "16.1 12.4" in up[0], \
        "回顶箭头丢了折角签名：它得是这套语言里的人"


def _css() -> str:
    import os
    from app.web.web_router import SITE_DIR
    with open(os.path.join(SITE_DIR, "site.css"), encoding="utf-8") as f:
        return f.read()


def _js() -> str:
    import os
    from app.web.web_router import SITE_DIR
    path = os.path.join(SITE_DIR, "site.js")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_nothing_is_fetched_from_the_outside_at_runtime():
    """脚本里也不许偷偷连外网：一个 fetch 到别人域名，就等于把可用性押在别人的 uptime 上。"""
    js = _js()
    for bad in ("http://", "https://"):
        assert bad not in js, f"脚本里出现了外部地址：{bad}"


# ---------- 直连探测页（/site/probe.html） ----------

def _probe_code():
    """探测页去掉 HTML 与 JS 注释之后的正文。

    必须剥注释再判：这个文件的注释里写着"不发 /v1/*、不读 localStorage"，
    拿原文去 grep 这些字符串，锁会因为它自己说的话而变红。
    """
    import os
    from app.web.web_router import SITE_DIR
    from tests.test_web_pwa import _strip_html_comments, _strip_js_comments
    with open(os.path.join(SITE_DIR, "probe.html"), encoding="utf-8") as f:
        src = _strip_html_comments(f.read())
    return _strip_js_comments(src)


def test_the_probe_page_is_anonymous_and_only_talks_to_the_vendor():
    """这页存在的唯一理由是"key 不出浏览器"，所以它对本站的反向承诺要钉住。

    它是**匿名可访问**的（不是 /v1/ 前缀，中间件不管它），这没错——它不碰任何数据。
    但也正因为匿名，任何一次"顺手加个 /v1/ 调用"都会把一个装着用户 key 的页面
    接到我们自己的鉴权面上，那是形状 A 整条路线的反面。
    """
    code = _probe_code()
    # 正向对照：文件空了/改名了也不许"通过"
    assert "CHECKS" in code and code.count('["') >= 6, "探测页没读到内容或六项检查不见了：这条锁在空转"

    # v0.32 W2 之后第 7 项会写死两个第三方源站地址，其中博查恰好以 /v1/ 开头——
    # 这条锁要钉的一直是"别调**本站**接口"，所以只把后端注册表里那两个源站 URL
    # （逐字取自 search_api_sources，另有 test_web_search_direct_contract 钉住）
    # 从正文里摘掉再判：本站的 /v1 一旦出现，仍然当场变红。
    from app.tools.search_api_sources import BochaSource, TavilySource
    code = code.replace(BochaSource.URL, "").replace(TavilySource.URL, "")
    assert "/v1/" not in code, "探测页不许调本站接口：它一旦能碰 /v1，key 就进了我们的鉴权面"
    assert "XMLHttpRequest" not in code
    for storage in ("localStorage", "sessionStorage", "document.cookie", "indexedDB"):
        assert storage not in code, f"探测页不落盘任何东西，出现了 {storage}"
    # 每一次 fetch 都必须打到 endpoint()（用户在页面上填的供应商地址），不是相对路径
    fetches = [ln for ln in code.splitlines() if "fetch(" in ln]
    assert fetches, "一个 fetch 都没有：这页什么都不测"
    assert all("endpoint()" in ln for ln in fetches), \
        "有 fetch 没走 endpoint()，等于偷偷换目标：" + "；".join(fetches)


def test_the_report_never_carries_the_key():
    """报告是设计成"直接贴给工程师"的，所以它连 key 的长度与首尾片段都不许有。

    `$("key").value` 在报告拼装区里只许出现在一个判空的三元里；写成
    `+ $("key").value` 那种"顺手带上好排查"的方便，在这里就是泄露本身。
    """
    code = _probe_code()
    start = code.index("const head = ")
    end = code.index('$("report").textContent')
    region = code[start:end]
    assert '$("key").value ?' in region, "判空那个三元不在了：报告头的形状被改过，这条锁要看住的东西也变了"
    assert region.count('$("key").value') == 1, "报告拼装区里第二次读了 key 的值——它会被带进可复制的文本"


def test_no_probe_check_can_hang_forever():
    """2026-09-21 他在手机上跑到第 4 项"半天没反应"，界面上它和"没跑"长得一模一样。

    上游其实 0.2 秒就回了 401（实测），所以卡住的是这一页自己：`callStream` 没有任何
    时间上限，而 `[DONE]` 那行写的是 continue——服务商发完 [DONE] 不马上关连接的话，
    循环就永远等在 reader.read() 上。三条一起钉：

    ① 每次等待都有上限（超时要变成一个结论，不是一次沉默）；
    ② 正在跑的那一项要显示出来，否则"卡在哪"这条唯一有用的信息就丢了；
    ③ 收尾放 finally——以前它写在函数最后一行，任何一项在 try 外面抛了，
      两个按钮就永远灰着，而这页全部的作用就是让人再跑一遍。
    """
    code = _probe_code()
    limit = re.search(r"IDLE_LIMIT_MS\s*=\s*(\d+)", code)
    assert limit and int(limit.group(1)) >= 5000, (
        "等待上限不在了（或被写成 0）：任何一项都可能永远不落地，"
        "而 0 会让每一项当场失败——两种都不是「跑一遍看看」")
    assert "withDeadline(" in code, "期限没挂在 await 上：只靠 abort，打不断这个内核的请求就等于没有期限"
    body = code[code.index("async function callStream"):code.index("async function runAll")]
    # 真正的坑在这里：上一版在 `if (!res.ok)` 分支里先 stopArm() 再 await res.text()，
    # 于是六项里唯一读错误响应体的第 4 项，卡在了唯一一个没有看门狗的 await 上。
    assert "res.text()" not in body, "供应商错误正文不得读取，以防回显 Authorization；不读取也避免了原来的卡死点"
    assert "await withDeadline(reader.read())" in body, "流式读取没有过期限"
    assert "await withDeadline(fetch(" in body, "第一个 fetch 没有过期限"
    assert "stopArm" not in body, "撤表机制又回来了：撤掉的那一刻正是最容易卡住的那一刻"
    assert "timeout: true" in code, "超时没有变成一句报告，只是被吞掉"
    # 判那一行本身，不判变量在不在：把 break 换成 continue 时 broke_on_done 依然
    # 声明着、依然被 if 用着，只查存在性的锁会照样绿（这条锁刚才就是这么漏的）。
    done_line = [ln for ln in code.splitlines() if '"[DONE]"' in ln]
    assert done_line and all("break" in ln for ln in done_line), (
        "[DONE] 又变回 continue：发完不关连接的服务商会把这一项挂死：" + str(done_line))
    assert code.count("running(") >= 5, "有步骤没有进行中标记，卡住时看不出来卡在哪一步"
    assert "} finally {" in code, "按钮的复原不再放在 finally 里"


def test_the_site_screenshots_stay_opaque():
    """官网那四张实拍不许被压成半透明。

    轮播时代给非当前张压到 .28 + scale(.93)，手机上轨道窄、相邻两张会露边，四张里
    三张是 ghost，整块读起来像没加载。他第一次看这块的反馈就是"完全看不到"。
    图片是内容不是装饰层。轮播删掉后 `.slide` 那组选择器跟着没了，所以这里改成扫
    任何提到 `.shot` 或 `.phone` 的规则——下一条 `html.js .slide` 那种写法以后换个
    名字也照样能被抓住。
    """
    css = _strip_css_comments(_css())
    checked = 0
    for rule in re.finditer(r"(?m)^([^{}\n][^{}]*)\{([^}]*)\}", css):
        sel = rule.group(1)
        if ".shot" not in sel and ".phone" not in sel:
            continue
        checked += 1
        m = re.search(r"opacity:\s*([0-9.]+)", rule.group(2))
        assert not m or float(m.group(1)) >= 1, f"实拍图又被压透明度了：{rule.group(0).strip()}"
    assert checked >= 2, f"选择器改名了，这条抓不到任何规则（只扫到 {checked} 条）——跟着改，别让它空转"


def _strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_health_reports_the_build_stamp(client):
    """「设置 → 关于」那一行要知道服务端这份是第几版——判据来自 /health。

    取不到戳时宁可给空字符串（前端会退回"网页版"那句），不许猜一个号：
    写死的版本号是这仓最眼熟的那种错。
    """
    body = client.get("/health").json()
    assert "build" in body, "/health 不再报构建戳：关于那一行就没有来源了"
    assert isinstance(body["build"], str)
    assert body["status"] in ("ok", "degraded", "broken")


def test_the_build_stamp_comes_from_a_file_we_generate_at_build_time(tmp_path, monkeypatch):
    """version.txt 是构建时生成的，不进版本库；这条钉住"唯一来源是 git tag"这个安排。

    正向对照：文件不存在时必须是空串——宁缺毋错。写进源码/前端的那一份才是问题，
    所以另一头由 test_关于_reports_a_version_instead_of_a_number_we_wrote_by_hand 看着。
    """
    import os
    from app.core import buildinfo

    monkeypatch.setattr(buildinfo, "data_root", lambda: str(tmp_path))
    monkeypatch.setattr(buildinfo, "candidates_for_test", None, raising=False)
    buildinfo.build_version.cache_clear()
    assert buildinfo.build_version() == "", "没有 version.txt 时它凭空造出了一个版本号"

    (tmp_path / "version.txt").write_text("v0.16\n", encoding="utf-8")
    buildinfo.build_version.cache_clear()
    assert buildinfo.build_version() == "v0.16"
    buildinfo.build_version.cache_clear()

    assert not os.path.exists(os.path.join(os.path.dirname(buildinfo.__file__), "version.txt"))


def test_a_frozen_package_trusts_its_own_stamp_over_a_stale_root_one(tmp_path, monkeypatch):
    """换包时根上那份 version.txt 可能是上一版构建留下的，冻结版不许认它。

    这是 v0.24.1 换包当天真撞过的形状：包在 `_internal\\` 里带的是 v0.24.1，
    运行根上留着 v0.24.0，于是 `/health` 与「设置 → 关于」齐声报错——而代码确实是
    新代码，人看到的却是"换包没换成功"。判据只有一条：**跟代码同源的那份优先**，
    包内没有戳才轮到项目根那份补充。
    """
    import sys as _sys
    from app.core import buildinfo

    bundle = tmp_path / "internal"
    bundle.mkdir()
    (bundle / "version.txt").write_text("v0.24.1\n", encoding="utf-8")
    root = tmp_path / "runtime"
    root.mkdir()
    (root / "version.txt").write_text("v0.24.0\n", encoding="utf-8")

    monkeypatch.setattr(buildinfo, "data_root", lambda: str(root))
    monkeypatch.setattr(_sys, "frozen", True, raising=False)
    monkeypatch.setattr(_sys, "_MEIPASS", str(bundle), raising=False)
    buildinfo.build_version.cache_clear()
    assert buildinfo.build_version() == "v0.24.1", "冻结版读了根上那份陈旧的戳：版本号成了第二个事实来源"

    # 包里没带戳（应急构建忘了生成）时，退回项目根那份，不许直接空白
    (bundle / "version.txt").unlink()
    buildinfo.build_version.cache_clear()
    assert buildinfo.build_version() == "v0.24.0", "包内无戳时项目根那份兜底也断了"

    # 源码跑（未冻结）时顺序一字未动：只认项目根那份
    monkeypatch.setattr(_sys, "frozen", False, raising=False)
    monkeypatch.delattr(_sys, "_MEIPASS", raising=False)
    (bundle / "version.txt").write_text("v9.99\n", encoding="utf-8")
    buildinfo.build_version.cache_clear()
    assert buildinfo.build_version() == "v0.24.0", "源码跑被包内路径抢了顺序"
    buildinfo.build_version.cache_clear()


def test_the_packaging_spec_lists_the_version_file(tmp_path):
    """spec 漏列 version.txt，冻结版就读不到构建戳，而这不会让任何测试变红。

    所以这里直接读 spec 的写法判：条件列项（文件不在就不列）要保住——
    构建失败的时候人是会慌的，而少一个显示用的版本号不该换来一次失败构建。
    """
    root = Path(__file__).resolve().parents[2]
    spec = (root / "run_backend.spec").read_text(encoding="utf-8")
    assert "'version.txt'" in spec, "spec 不再把构建戳打进包里：冻结版将永远显示不出服务端版本"
    assert "os.path.isfile('version.txt')" in spec, "变成了无条件列项：没有该文件时 PyInstaller 会直接报错"


# ---------- 2b. 服务端代取 APK ----------

def _fake_plan(monkeypatch, plan=(None, "模拟：没有快照")):
    from app.core import releases

    monkeypatch.setattr(releases, "download_plan", lambda: plan)
    return releases


def test_the_apk_route_hands_over_bytes_with_a_save_header(monkeypatch):
    """一次点击 = 直接落盘。类型与 Content-Disposition 就是"别在浏览器里打开它"。"""
    releases = _fake_plan(monkeypatch, ({
        "url": "https://github.com/o/r/releases/download/v0.17/ai-assistant-native-0.17.apk",
        "name": "ai-assistant-native-0.17.apk", "size": 5, "version": "0.17"}, ""))
    monkeypatch.setattr(releases, "fetch_asset", lambda url: (b"12345", ""))

    res = client.get("/site/android.apk")          # 不带任何凭据：朋友没登录也要能下
    assert res.status_code == 200, res.status_code
    assert res.headers["content-type"].startswith("application/vnd.android.package-archive")
    assert res.headers["content-disposition"] == 'attachment; filename="ai-assistant-native-0.17.apk"'
    assert res.content == b"12345"
    # 2026-11-13 改口径：**这条断言原来钉的是 "no-cache"**，钉它的理由是"缓存住了就等于
    # 让人下到上一版"。理由一个字没变，变的是"缓存住"这件事的实现方式：
    # 公网实测（三次整包 8.2s/9.1s/12.1s，全部 cache-control: no-cache + cf-cache-status:
    # EXPIRED）说明 no-cache 换来的不是"永远最新"，而是**每个访问者都让 Cloudflare 边缘
    # 经隧道把 7.9MB 再传一遍**——边缘能存但不敢用，因为源站从不肯答 304。
    # 现在的形状是 public, max-age=0, must-revalidate + 一枚**按版本钉死**的 ETag：
    # 边缘可以存，但每次使用前必须回来核对这枚校验值；版本一换校验值就换，于是
    # "把上一版发给下一个人"这件事仍然不可能发生（它要么核对失败、要么回 200 新包）。
    # 真正守着这条红线的是下面的 test_the_apk_route_pins_its_validator_to_the_version。
    assert res.headers["cache-control"] == "public, max-age=0, must-revalidate", \
        "缓存口径退回不可协商：边缘又得每趟整包回源"
    assert "no-cache" not in res.headers["cache-control"], \
        "no-cache 会让边缘每趟都重新下单整包（实测 8~12s），且它同样允许存——不是更安全，只是更慢"
    assert res.headers["etag"], "没有校验值就没有 304：边缘每趟都得把整包再拉一遍"


def _apk_plan(version="0.17", sha="", name=None):
    return {"url": "https://github.com/o/r/releases/download/v%s/x.apk" % version,
            "name": name or f"ai-assistant-native-{version}.apk", "size": 5,
            "version": version, "sha256": sha}


def test_the_apk_route_answers_conditional_requests_instead_of_resending(monkeypatch):
    """**这是那条"下载太慢"的回归锁**：校验值对得上时必须回 304，不许再发一整包。

    2026-11-13 之前这条端点只会回 200 + 整包。于是 Cloudflare 边缘每次都只能整包回源
    ——公网实测 7.9MB 走 8.2s / 9.1s / 12.1s，而同一份字节在源站上只要 10~30ms
    （cf-cache-status 一直是 EXPIRED：对象就在边缘、只是过期，而源站答不上"还是不是
    那一份"）。把它改回"只回 200"这条锁当场红。
    """
    releases = _fake_plan(monkeypatch, (_apk_plan(), ""))
    monkeypatch.setattr(releases, "fetch_asset", lambda url: (b"12345", ""))

    first = client.get("/site/android.apk")
    assert first.status_code == 200
    etag = first.headers["etag"]
    again = client.get("/site/android.apk", headers={"If-None-Match": etag})
    assert again.status_code == 304, f"校验值对上了仍在重发整包：{again.status_code}"
    assert again.content == b"", "304 带了正文"

    # 另一种形状：只有日期的那种老代理（If-Modified-Since）。它也得能省下整包。
    last_modified = first.headers.get("last-modified")
    if last_modified:
        dated = client.get("/site/android.apk", headers={"If-Modified-Since": last_modified})
        assert dated.status_code == 304, "If-Modified-Since 对上了却仍重发整包"


def test_the_apk_route_pins_its_validator_to_the_version(monkeypatch):
    """缓存键必须**跟着版本号走**：换了版本，校验值必须换，旧的那枚当场失效。

    这是"可缓存"与"永远给人最新那一版"两条要求的接缝。按"最新那一版"当键（或者干脆
    不换键）的话，边缘上那份旧字节会在下一次版本切换后继续被当成新的发出去——那正是
    _relay_put / apk_cache 一直在防的形状，只是换到了 HTTP 这一层。
    这条锁同时会拦住"顺手把 ETag 写成常量"这种改法。
    """
    releases = _fake_plan(monkeypatch, (_apk_plan("0.17"), ""))
    monkeypatch.setattr(releases, "fetch_asset", lambda url: (b"12345", ""))
    stale = client.get("/site/android.apk").headers["etag"]

    _fake_plan(monkeypatch, (_apk_plan("0.18"), ""))
    fresh = client.get("/site/android.apk")
    assert fresh.status_code == 200, "换了版本却回了 304：把上一版当成这一版发出去"
    assert fresh.headers["etag"] != stale, \
        "两个版本的校验值一样：边缘会一直认定手里那份还是新的"
    # 拿着旧校验值回来问，必须拿不到 304——否则边缘凭旧键就能把旧包发出去。
    assert client.get("/site/android.apk",
                      headers={"If-None-Match": stale}).status_code == 200
    # 摘要变了、版本号没变（有人原地换了包）：同样要换校验值。
    _fake_plan(monkeypatch, (_apk_plan("0.18", sha="b" * 64), ""))
    assert client.get("/site/android.apk").headers["etag"] != fresh.headers["etag"], \
        "版本号没变、字节换了，校验值却没变：边缘会继续端旧字节"


def test_the_apk_route_supports_range_so_a_broken_download_can_resume(monkeypatch):
    """断点续传：手机上下一半断网，重来时只补剩下的那一段，不是从头再来 7.9MB。

    修复前实测 `curl -r 0-1023` 回的是 200 + 整包（整包进内存的 Response 不认识 Range）。
    """
    releases = _fake_plan(monkeypatch, (_apk_plan(), ""))
    monkeypatch.setattr(releases, "fetch_asset", lambda url: (b"0123456789", ""))
    res = client.get("/site/android.apk", headers={"Range": "bytes=2-5"})
    assert res.status_code == 206, f"Range 被忽略了：{res.status_code}"
    assert res.content == b"2345"
    assert res.headers["content-range"] == "bytes 2-5/10"
    assert res.headers["accept-ranges"] == "bytes"
    # 越界要回 416 而不是悄悄给整包：后者会让下载器把残包当完整包装上去。
    assert client.get("/site/android.apk",
                      headers={"Range": "bytes=99-200"}).status_code == 416


def test_the_apk_route_falls_back_to_the_release_page(monkeypatch):
    """拿不到包（没快照、或取字节失败）时退回发布页，而不是回一个 404。

    退这一步不是把用户丢回去自生自灭：按钮原来就在那儿，所以最坏情况等于改动之前。
    但绝不允许"回 200 空文件"——那是手机上"下载已完成，打开无反应"的形状。
    """
    releases = _fake_plan(monkeypatch)
    res = client.get("/site/android.apk", follow_redirects=False)
    assert res.status_code in (302, 307), res.status_code
    # v0.24 T1.4：发布页从常量变成"跟着配置与最近一次成功读取走"的函数，断言跟着改。
    assert res.headers["location"] == releases.releases_page()

    _fake_plan(monkeypatch, ({"url": "https://github.com/o/a.apk", "name": "ai-assistant-native-0.17.apk",
                             "size": 5, "version": "0.17"}, ""))
    monkeypatch.setattr(releases, "fetch_asset", lambda url: (None, "上游回 404"))
    res = client.get("/site/android.apk", follow_redirects=False)
    assert res.status_code in (302, 307), f"取不到字节却没退回发布页：{res.status_code}"
    assert res.headers["location"] == releases.releases_page()


def test_the_apk_route_says_which_layer_failed(monkeypatch, capsys):
    """失败原因要落在服务日志里，不然线上永远只能猜。

    这台机器的 EXE 是隐藏窗口启动的，stdout 平时没人看得见——所以这条只保证
    那句 reason 真被打出来了（打印而不是吞进返回值，是这里唯一能被抓到的形状）。
    """
    import io
    import contextlib

    releases = _fake_plan(monkeypatch, (None, "模拟：白名单外的主机"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        client.get("/site/android.apk", follow_redirects=False)
    out = buf.getvalue() + capsys.readouterr().out
    assert "白名单外的主机" in out, f"没把失败原因说出来，只看见一次跳转：{out!r}"
