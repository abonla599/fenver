# backend/tests/test_cookie_auth.py
"""方案 C 的行为契约：会话凭据是 httpOnly Cookie，凭据明文不进 JS。

这份文件钉的是"换了传送带之后，哪些语义必须原样成立、哪些新缝必须焊死"：
1. 签发收口：全服务端只有 /v1/auth/adopt 会种**会话** Cookie。登录/注册/改密的
   响应一个字都不许多带会话 Cookie——那既是响应契约（token 字段原样），也是会话
   固定的防线：跨站的 login 响应若能直接种会话 Cookie，攻击者就能拿自己的账号把
   受害者的浏览器钉在自己的会话上。（v0.35.0 #143② 的续命凭据 Cookie 是另一类
   凭据，签在 register/login/reauth 上，生命周期与 Path 都不同，判据在
   test_v0350_device_cookie.py；这里只盯 session 这个名字。）
2. 只认请求头：adopt 只收编"这次请求头里出示的"凭据。只剩 Cookie 的会话没有
   新东西可收编，400 打发——顺带让这条路由对 CSRF 天然免疫（跨站带不出
   Authorization 头）。
3. Cookie 的传送属性逐个钉死：HttpOnly（JS 读不到）、SameSite=Lax（跨站 POST
   带不出去，第一道 CSRF）、Path=/v1（静态页与文档面收不到它）、会话级
   （没有 Max-Age/Expires，进程退出即蒸发）。Secure 反过来钉"默认开"：
   忘配 env 不许 fail-open。
4. CSRF 第二道闸：不安全方法 + 凭据出自 Cookie + 没有 X-CSRF 头 = 403。
   带请求头凭据的客户端不受检查（它本来就不是 CSRF 的攻击面）。
5. 撤销对称：logout 不带任何请求头也能作废 Cookie 里那枚并刮掉 Cookie——
   否则"退出"在 Cookie 时代会变成假动作。

模式说明：全局 client 是 AUTH_MODE=disabled，中间件在 Cookie 分支之前就短路，
这里几乎所有用例都要 enforced（它同时换掉身份库与 ACCESS_TOKEN）。
"""
from app.core import authz


def _set_cookie_headers(res):
    return [v for k, v in res.headers.multi_items() if k.lower() == "set-cookie"]


def _session_set_cookie_headers(res):
    """只看会话 Cookie 那一枚：续命凭据 Cookie 另有自己的签发判据。"""
    return [v for v in _set_cookie_headers(res)
            if v.startswith(f"{authz.SESSION_COOKIE}=")]


def _register(client, username="cookie-user", password="correct-horse-battery"):
    res = client.post("/v1/auth/register",
                      json={"username": username, "password": password,
                            "security_answers": ["新市场小学", "hehai2024", "李建国"]})
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _adopt(client, token, **kwargs):
    return client.post("/v1/auth/adopt",
                       headers={"Authorization": "Bearer " + token}, **kwargs)


# ---------- 签发收口 ----------


def test_only_adopt_issues_the_session_cookie(enforced, client):
    """登录、注册、改密的响应都不许带**会话** Cookie：发 session 的门只有 adopt 一扇。

    v0.35.0 #143② 之后这几个响应会带 device_secret Cookie——那是另一类凭据
    （Path=/v1/auth/reauth、400 天），不构成本条要挡的会话固定面；这里只看
    session 这个名字。
    """
    token = _register(client)
    reg_res = client.post("/v1/auth/register",
                          json={"username": "second-one", "password": "correct-horse-battery",
                                "security_answers": ["新市场小学", "hehai2024", "李建国"]})
    assert _session_set_cookie_headers(reg_res) == [], "注册响应种了会话 Cookie：固定会话的缝回来了"
    login_res = client.post("/v1/auth/login",
                            json={"username": "cookie-user", "password": "correct-horse-battery"})
    assert login_res.status_code == 200
    assert _session_set_cookie_headers(login_res) == [], "登录响应种了会话 Cookie：同上"
    # 登录的响应体契约原样：token 字段还在，老 API 客户端一根手指头都不用改
    assert "token" in login_res.json()
    reset_res = client.post("/v1/auth/reset",
                            json={"username": "cookie-user",
                                  "answers": ["新市场小学", "hehai2024", "李建国"],
                                  "new_password": "another-correct-horse"})
    assert reset_res.status_code == 200
    assert _session_set_cookie_headers(reset_res) == [], "改密响应种了会话 Cookie：同上"
    # 作废了全部令牌之后再 adopt 旧明文：门后没有身份，Cookie 一枚都不许出去
    stale = _adopt(client, token)
    assert stale.status_code == 401
    assert _set_cookie_headers(stale) == [], "凭据没认下来却发了 Cookie"


def test_adopt_sets_exactly_one_session_cookie_with_locked_attributes(enforced, client):
    token = _register(client)
    res = _adopt(client, token)
    assert res.status_code == 200
    cookies = _set_cookie_headers(res)
    assert len(cookies) == 1 and cookies[0].startswith(f"{authz.SESSION_COOKIE}={token};"), \
        f"Cookie 的形状不对：{cookies}"
    low = cookies[0].lower()
    assert "httponly" in low, "没有 HttpOnly：document.cookie 就能读到会话，方案 C 白做"
    assert "samesite=lax" in low, "SameSite 不是 Lax：跨站 POST 能带出 Cookie"
    assert "path=/v1" in low, "Path 不收口到 /v1：静态面与文档面也会收到凭据"
    assert "max-age" not in low and "expires" not in low, \
        "会话 Cookie 不该有生命周期：浏览器进程退出就该蒸发"
    # 响应体是 me 同形的答案：adopt 成功的第一个用处就是当场确认身份
    assert res.json()["username"] == "cookie-user"


def test_secure_is_the_default_and_downgrade_must_be_explicit(enforced, client, monkeypatch):
    """忘配 env 的默认方向必须是 Secure=on：降级只能是主动行为。"""
    token = _register(client)
    monkeypatch.delenv("AUTH_COOKIE_SECURE", raising=False)
    res = _adopt(client, token)
    assert "secure" in (_set_cookie_headers(res)[0].lower()), \
        "默认没开 Secure：现网忘配 env 就成了明文信道上的 Cookie"
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "0")
    assert "secure" not in (_set_cookie_headers(_adopt(client, token))[0].lower()), \
        "降级开关没生效：测试与本机 http 直连会被 Secure Cookie 卡死"


# ---------- adopt 只认请求头 ----------


def test_adopt_rejects_a_cookie_only_session(enforced, client):
    """只剩 Cookie 的人再来 adopt：没有新凭据可收编，400，Cookie 也不许重写。"""
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    again = client.post("/v1/auth/adopt", headers={"X-CSRF": "1"})
    assert again.status_code == 400, "cookie-only adopt 放过了：每请求多一次静默续期面"
    assert _set_cookie_headers(again) == []


def test_adopt_is_protected_and_not_public(enforced, client):
    """adopt 不在任何公开名单里：没出示凭据就连 400 都轮不到，直接 401。"""
    res = client.post("/v1/auth/adopt")
    assert res.status_code == 401
    assert authz.is_public_path("/v1/auth/adopt") is False


# ---------- Cookie 会话真的能办事 ----------


def test_cookie_alone_authenticates_reads_on_protected_paths(enforced, client):
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    me = client.get("/v1/auth/me")            # 不带任何凭据头，全靠 Cookie jar
    assert me.status_code == 200 and me.json()["username"] == "cookie-user"
    assert client.get("/v1/sessions").status_code == 200


def test_csrf_gate_blocks_unsafe_cookie_requests_and_passes_declared_ones(enforced, client):
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    blocked = client.post("/v1/memory/add", json={"content": "跨站没声明", "summarize": False})
    assert blocked.status_code == 403, \
        "不安全方法带 Cookie 无 X-CSRF 竟然放行：CSRF 第二道闸没关门"
    assert authz.CSRF_DETAIL in blocked.text
    owner = client.get("/v1/auth/me").json()["user_id"]
    # CSRF declaration alone no longer proves which account the old Web form
    # belongs to. Keep both guards independently tested.
    stale = client.post("/v1/memory/add", json={"content":"旧视图"}, headers={"X-CSRF":"1"})
    assert stale.status_code == 409
    ok = client.post("/v1/memory/add", json={"content": "同源声明过了", "summarize": False},
                     headers={"X-CSRF": "1", "X-Fenver-Expected-Owner": owner})
    assert ok.status_code == 200, f"带声明的同源写被挡了：{ok.text}"
    # GET 不收 CSRF 检查，但记忆视图仍需确认所属账号。
    assert client.get("/v1/memory/list?limit=5", headers={"X-Fenver-Expected-Owner":owner}).status_code == 200


def test_header_authenticated_clients_are_exempt_from_the_csrf_gate(enforced, client):
    """没换 Cookie 的老客户端（壳脚本、curl）不许被新闸门波及：带凭据头、不带声明，照旧通。"""
    header = enforced("legacy-script")
    res = client.post("/v1/memory/add", json={"content": "头认证不需要声明", "summarize": False},
                      headers=header)
    assert res.status_code == 200, res.text


def test_the_csrf_gate_fires_before_identity_housekeeping(enforced, client, monkeypatch):
    """坏 Cookie + 无声明的跨站 POST 先吃 403：不许替攻击者免费试探服务器的身份配置。"""
    client.cookies.set(authz.SESSION_COOKIE, "garbage-not-a-token", path="/v1")
    monkeypatch.setattr(authz, "auth_store", type("Empty", (), {
        "has_role": lambda self, role: False, "resolve": lambda self, c: None})())
    monkeypatch.delenv("ACCESS_TOKEN", raising=False)
    res = client.post("/v1/memory/add", json={"content": "x", "summarize": False})
    assert res.status_code == 403, "本该先被 CSRF 挡下，而不是 503（没配身份的探测信道）"


# ---------- 撤销对称 ----------


def test_logout_without_headers_revokes_the_cookie_credential_and_clears_it(enforced, client):
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    out = client.post("/v1/auth/logout", headers={"X-CSRF": "1"})   # 零凭据头
    assert out.status_code == 200
    cleared = _session_set_cookie_headers(out)
    assert cleared and authz.SESSION_COOKIE in cleared[0] and "expires" in cleared[0].lower(), \
        f"退出没刮掉会话 Cookie：{cleared}"
    # 服务端那枚真作废了：拿明文回头再认，认不出
    assert client.get("/v1/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401


def test_a_rotated_or_admin_revoked_token_kills_the_cookie_session_too(enforced, client):
    """Cookie 只是同一枚令牌的传送带：撤销/轮换之后 Cookie 一起变废，不存在第二生命。"""
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    store = authz.auth_store
    assert store.revoke(token) is not False
    assert client.get("/v1/auth/me").status_code == 401


def test_bootstrap_token_can_be_adopted_for_an_admin_cookie_session(enforced, client):
    """管理页粘贴 .env 口令走的就是这条：bootstrap 也能收编成 Cookie，角色原样。"""
    res = _adopt(client, "boot-token")
    assert res.status_code == 200 and res.json()["role"] == "admin"
    assert client.get("/v1/admin/users").status_code == 200


def test_renew_works_on_the_cookie_alone_and_never_sets_a_cookie_itself(enforced, client):
    """Web 阶梯成立的前提有两条，各钉一条：renew **认 Cookie**，且它自己**不种 Cookie**。

    - 认 Cookie：页面不持有任何凭据明文（方案 C），如果 renew 只认请求头，浏览器到点
      就续不上——PRD 第四节那句"剩余 < 7 天才发一次 renew"每次都是 401，用户反而更早掉线。
    - 不种 Cookie：这条路由一旦顺手 Set-Cookie，adopt 就不再是全服务端唯一的签发门，
      会话固定那道缝等于从背面被打开。
    """
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    _age_to_renewable(authz.auth_store, token)

    out = client.post("/v1/auth/renew", headers={"X-CSRF": "1"})    # 零凭据头，只靠 Cookie
    assert out.status_code == 200, out.text
    new_token = out.json()["token"]
    assert new_token and new_token != token, "renew 没换值：Cookie 时代它等于什么都没做"
    assert _set_cookie_headers(out) == [], "renew 自己种了 Cookie：签发门变成两扇"
    # 老的那一枚还在 60 秒排水窗里：这一刻用户面前的页面仍然可用
    assert client.get("/v1/auth/me").status_code == 200
    # 新明文交给 adopt 收编，Cookie 换到新的一枚上——门还是那一扇门
    assert _adopt(client, new_token).status_code == 200
    assert client.get("/v1/auth/me").status_code == 200


def test_renew_needs_the_csrf_header_when_the_credential_comes_from_the_cookie(enforced, client):
    """不安全方法 + 凭据出自 Cookie + 没有 X-CSRF = 403，新端点一处都不许例外。

    少这道闸，"到点自动续期"就成了一条跨站表单能敲的门：它不泄露什么，但它把 CSRF 的
    攻击面从"会改数据的动作"扩到了会话的生命周期本身。
    """
    token = _register(client)
    assert _adopt(client, token).status_code == 200
    _age_to_renewable(authz.auth_store, token)
    res = client.post("/v1/auth/renew")
    assert res.status_code == 403, "Cookie 会话下的 renew 没走 CSRF 第二道闸"


def _age_to_renewable(store, token, seconds_left=60):
    """把这枚会话令牌的**滑动**剩余推到续约阈值以内（模拟"用了 29 天又 23 小时"）。

    沿用 test_v0340_session_renew 的同一招：改表里的时间戳，不 patch time。
    """
    import time as _time

    from app.core.auth import SESSION_TOKEN_TTL_SECONDS, hash_token

    principal = store.resolve(token)
    assert principal is not None
    record = store._users[principal.user_id]
    record["token_issued_at"][hash_token(token)] = _time.time() - (
        SESSION_TOKEN_TTL_SECONDS - seconds_left)
