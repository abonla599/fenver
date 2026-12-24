"""设备上下文的两面对照锁：服务端（Python）与设备侧（Java）必须是同一份口径。

规划书 §9.7 把 A/B 两轨并行，前提是 wire schema 冻结。冻结不等于"写在文档里"——
设备侧要把同一件事再判一遍（哪些文本算敏感、截到多长、节点数/深度/字节数的上限、
JSON 的键叫什么），两份实现漂移时**没有任何行为测试会红**：服务端只会收到一份它以为
客户端已经脱敏过的文本。

这条锁是仓库里唯一同时读得到两边的位置：

- 服务端一侧全部用**运行时内省**（{@code model_fields}、模块常量、{@code _redact_node}
  真跑一遍取键序），不拿正则去啃 Python 源码——那样改个排版就假红；
- Java 一侧只能读源码（本机不跑 Gradle）：常量、关键词表、{@code put("...")} 的键序
  都从 `core/DeviceContextPayload.java` 现扫，扫不到就报 MISSING，不许自我派生。

射程要写准：这条锁判"名字与数字对不对得上"，判不了"两边语义是否真的等价"——
后者归 Java 台架（`app/src/test/.../DeviceContextPayloadTest.java`，CI 的
`testDebugUnitTest` 会跑）与 `test_v040_device_context.py` 的行为断言各管一半。
"""
import re
from pathlib import Path

import pytest

from app.core import device_context
from tests.test_apk_release_discipline import _strip_java_comments

REPO_ROOT = Path(__file__).resolve().parents[2]
JAVA_SRC = (REPO_ROOT / "android-native" / "app" / "src" / "main" / "java"
            / "xyz" / "fenever" / "assistant" / "core" / "DeviceContextPayload.java")

# 数值常量在 Java 里可能写成表达式（128 * 1024），两边都按表达式求值后再比。
_INT_CONST = re.compile(r"public\s+static\s+final\s+int\s+(\w+)\s*=\s*([0-9*\s]+);")
_STR_CONST = re.compile(r'public\s+static\s+final\s+String\s+(\w+)\s*=\s*"([^"]*)";')


def _java_text() -> str:
    assert JAVA_SRC.is_file(), f"设备侧类不见了：{JAVA_SRC}"
    return JAVA_SRC.read_text(encoding="utf-8")


def _java_ints(src: str) -> dict:
    out = {}
    for name, expr in _INT_CONST.findall(src):
        try:
            out[name] = eval(expr)  # noqa: S307 - 只吃 [0-9*\s]，没有可执行的成分
        except SyntaxError:  # pragma: no cover - 表达式形状变了就报出来
            pytest.fail(f"Java 常量 {name} 的取值 {expr!r} 不是纯算术表达式")
    return out


def _java_sensitive_pattern(src: str) -> str:
    # 锚定 SENSITIVE 常量名，不取「第一枚 (?i)」：一枚字面量完全正确的诱饵
    # SENSITIVE_LOCK_DECOY 排在真表之前时，first-match 会读到诱饵、放过真表被抽词。
    # 匹配前先剥注释（复用全仓那把 Java/Kotlin 尺子，不另抄第二份）：在真声明前插一段
    # 「全表注释」（注释里写一份字面量正确的词表）同样能骗过锚常量名的判据——注释不是
    # 声明，剥掉之后正则才读得到真表。对真源码零假阳性：真声明在代码里、不在注释里。
    code = _strip_java_comments(src)
    m = re.search(r"\bSENSITIVE\b\s*=\s*Pattern\.compile\(\s*\"(\(\?i\)\([^\"]+\))\"", code)
    assert m, "Java 侧没找到敏感词表：SENSITIVE = Pattern.compile(\"(?i)(...)\"...)"
    return m.group(1).replace("\\\\", "\\")


def _keywords(pattern: str) -> list:
    """剥掉 `(?i)(` 与尾括号，按 | 切。两侧都走这一个函数，切法不会各说各话。"""
    assert pattern.startswith("(?i)(") and pattern.endswith(")"), \
        f"敏感词表的形状变了，本锁的切法要跟着改：{pattern!r}"
    return pattern[len("(?i)("):-1].split("|")


def _java_put_keys(src: str, receiver: str) -> list:
    return re.findall(re.escape(receiver) + r'\.put\(\s*"([^"]+)"', src)


# ---------------------------------------------------------------- A3.1 exact opaque ID and field predicates
_FIELD_PREDICATE = {"package": "shape", "window_title": "sensitive"}
_PROBE_SHAPE_OK_SENSITIVE = "com.passwordvault.app"
_PROBE_SHAPE_BAD_PLAIN = "not-a-package"
_PROBE_SENSITIVE_TEXT = "验证码 123456"
_PROBES = (_PROBE_SHAPE_OK_SENSITIVE, _PROBE_SHAPE_BAD_PLAIN, _PROBE_SENSITIVE_TEXT)
_SERVER_EXPECTED = {
    "shape": {_PROBE_SHAPE_OK_SENSITIVE: _PROBE_SHAPE_OK_SENSITIVE,
              _PROBE_SHAPE_BAD_PLAIN: device_context.REDACTED,
              _PROBE_SENSITIVE_TEXT: device_context.REDACTED},
    "sensitive": {_PROBE_SHAPE_OK_SENSITIVE: device_context.REDACTED,
                  _PROBE_SHAPE_BAD_PLAIN: _PROBE_SHAPE_BAD_PLAIN,
                  _PROBE_SENSITIVE_TEXT: device_context.REDACTED},
}


def _server_field_outcomes(monkeypatch):
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED", "1")
    store = device_context.DeviceContextStore()
    out = {}
    for field in _FIELD_PREDICATE:
        out[field] = {}
        for probe in _PROBES:
            kw = {"device_id": "opaque-probe-device-001", "permission": "accessibility",
                  "share_intent": True, field: probe}
            payload = device_context.DeviceContextPayload(**kw)
            result = store.ingest(payload, "probe-owner")
            assert result.ok, result.reason
            snap = store.consume("probe-owner", result.context_ref)
            assert "device_id" not in snap and "context_ref" not in snap
            out[field][probe] = snap[field]
    return out


def _java_put_exprs(src: str, receiver: str) -> dict:
    return dict(re.findall(re.escape(receiver) + r'\.put\(\s*"([^"]+)"\s*,\s*(.+?)\)\s*;', src))


def _java_method_body(src: str, name: str) -> str:
    code = _strip_java_comments(src)
    m = re.search(r"static\s+(?:String|boolean)\s+" + re.escape(name)
                  + r"\(\s*String\s+\w+\s*\)\s*\{([\s\S]*?)\n    \}", code)
    return m.group(1) if m else ""


def _java_pattern(src, name):
    code = _strip_java_comments(src)
    m = re.search(r"\b" + re.escape(name) + r'\s*=\s*Pattern\.compile\(\s*"([^"]+)"', code)
    assert m, f"missing Java pattern {name}"
    return m.group(1).replace("\\\\", "\\")


# Decoy mutation still starts from the server-authoritative table, not from
# the Java source under test (a malicious decoy cannot become its own oracle).
_SENSITIVE_DECL = "private static final Pattern SENSITIVE = Pattern.compile("
_FULL_TABLE = '"' + device_context._SENSITIVE_RE.pattern.replace("\\", "\\\\") + '"'


def _decoy_then_drop(src: str, word: str) -> str:
    dropped = _FULL_TABLE.replace("|" + word, "", 1)
    assert dropped != _FULL_TABLE
    s = src.replace(_FULL_TABLE, dropped, 1)
    decoy = ("private static final Pattern SENSITIVE_LOCK_DECOY = Pattern.compile(\n"
             "            " + _FULL_TABLE + ",\n"
             "            Pattern.UNICODE_CASE);\n    ")
    return s.replace(_SENSITIVE_DECL, decoy + _SENSITIVE_DECL, 1)


def _comment_decoy_then_drop(src: str, word: str) -> str:
    dropped = _FULL_TABLE.replace("|" + word, "", 1)
    assert dropped != _FULL_TABLE
    s = src.replace(_FULL_TABLE, dropped, 1)
    comment = "// SENSITIVE = Pattern.compile(" + _FULL_TABLE + ");\n    "
    return s.replace(_SENSITIVE_DECL, comment + _SENSITIVE_DECL, 1)


def _java_field_predicate_problems(src: str):
    problems = []
    code = _strip_java_comments(src)
    exprs = _java_put_exprs(code, "payload")
    expected = {"device_id": "id", "package": "packageText(pkg)",
                "window_title": "fieldText(windowTitle)", "share_intent": "true"}
    for field, expression in expected.items():
        if exprs.get(field, "").strip() != expression:
            problems.append(f"{field} put must be {expression}")
    for marker in ("validDeviceId(deviceId)", "String id = deviceId"):
        if marker not in code:
            problems.append("opaque device ID validation/pass-through missing")
    if _java_pattern(code, "DEVICE_ID_SHAPE") != device_context._DEVICE_ID_RE.pattern:
        problems.append("opaque device ID shape differs")
    for helper, predicate, other in (
            ("fieldText", "sensitiveText(raw)", "PACKAGE_SHAPE"),
            ("packageText", "PACKAGE_SHAPE.matcher(pkg)", "SENSITIVE.matcher")):
        body = _java_method_body(code, helper)
        if predicate not in body or "REDACTED" not in body or other in body:
            problems.append(f"{helper} missing or mixed predicate")
        if re.search(r"\b(if|else|switch|for|while|do)\b", body):
            problems.append(f"{helper} contains hidden branch")
        rets = re.findall(r"\breturn\b([^;]*);", body)
        if not (len(rets) == 1 and "?" in rets[0] and predicate in rets[0] and "REDACTED" in rets[0]):
            problems.append(f"{helper} not a direct conditional projection")
    sensitive = _java_method_body(code, "sensitiveText")
    if not all(marker in sensitive for marker in ("normalized(raw)", "SENSITIVE.matcher(full)", "NUMERIC_SENSITIVE.matcher(full)")):
        problems.append("sensitiveText does not scan full normalized raw value")
    if _java_pattern(code, "PACKAGE_SHAPE") != device_context._PACKAGE_RE.pattern:
        problems.append("package shape differs")
    # Android cannot compile Pattern.UNICODE_CHARACTER_CLASS. Derive the
    # portable decimal/word classes from the same server-authoritative table.
    # The explicit word class appears solely in a negative lookahead.
    numeric = "|".join(p.pattern for p in device_context._NUMERIC_RE)
    numeric = numeric.replace(r"\d", r"\p{Nd}").replace(
        r"\w", r"[\p{L}\p{M}\p{Nl}\p{Nd}\p{Pc}\u200C\u200D]")
    if _java_pattern(code, "NUMERIC_SENSITIVE") != numeric:
        problems.append("numeric sensitive-pattern mismatch")
    if "Pattern.UNICODE_CHARACTER_CLASS" in code:
        problems.append("Android unsupported Unicode regex flag")
    if not all(marker in code for marker in ("adjacentSensitiveLabel || n.editable", "sensitiveLabelOnly(n.text)", "sensitiveResourceLabelOnly(n.resourceId)")):
        problems.append("editable/adjacent-label redaction missing")
    if _java_pattern(code, "LABEL_PREFIX") != device_context._LABEL_PREFIX_RE.pattern:
        problems.append("sensitive label prefix mismatch")
    if _java_pattern(code, "LABEL_SUFFIX") != device_context._LABEL_SUFFIX_RE.pattern:
        problems.append("sensitive label suffix mismatch")
    label_body = _java_method_body(code, "sensitiveLabelOnly")
    if not all(marker in label_body for marker in ("normalized(raw)", "LABEL_PREFIX.matcher(full)",
                                                     "LABEL_SUFFIX.matcher(stripped)",
                                                     "SENSITIVE.matcher(stripped).matches()")):
        problems.append("compound label classifier missing")
    resource_body = _java_method_body(code, "sensitiveResourceLabelOnly")
    if not all(marker in resource_body for marker in ("sensitiveLabelOnly", "lastIndexOf('/')")):
        problems.append("resource label suffix path handling missing")
    return problems


# 服务端那一侧：全部内省，不去啃源码排版。
SERVER_INTS = {
    "MAX_PAYLOAD_BYTES": device_context.MAX_PAYLOAD_BYTES,
    "MAX_NODES": device_context.MAX_NODES,
    "MAX_DEPTH": device_context.MAX_DEPTH,
    "MAX_TEXT_CHARS": device_context.MAX_TEXT_CHARS,
    "MAX_DEVICE_ID_CHARS": device_context.MAX_DEVICE_ID_CHARS,
    "MIN_DEVICE_ID_CHARS": device_context.MIN_DEVICE_ID_CHARS,
    "MAX_PACKAGE_CHARS": device_context.MAX_PACKAGE_CHARS,
    "TTL_SECONDS": int(device_context.DEVICE_CONTEXT_TTL_SECONDS),
}
SERVER_STRS = {
    "REDACTED": device_context.REDACTED,
    "NO_PERMISSION": device_context.NO_PERMISSION,
}


def test_numeric_limits_match_on_both_sides():
    """六个上限/时长逐个对。任何一侧改了数字，这里当场红。"""
    java = _java_ints(_java_text())
    missing = sorted(set(SERVER_INTS) - set(java))
    assert not missing, f"设备侧缺这些常量（名字必须与服务端同名同义）：{missing}"
    drift = {k: (SERVER_INTS[k], java[k]) for k in SERVER_INTS if java[k] != SERVER_INTS[k]}
    assert not drift, (
        "设备侧上限与服务端不一致（服务端, 设备侧）：%s\n"
        "这类漂移不会让任何行为测试变红——客户端会照旧把超限的快照发出去，"
        "服务端只会回一句 413，用户看到的是「这次没成功」" % drift)


def test_string_constants_match_on_both_sides():
    """`[已脱敏]` 与 `none` 必须逐字同值：它们会出现在 wire 上，不是内部常量。"""
    java = dict(_STR_CONST.findall(_java_text()))
    for name, value in SERVER_STRS.items():
        assert name in java, f"设备侧缺 {name}"
        assert java[name] == value, f"{name} 两侧不同值：服务端 {value!r} / 设备侧 {java[name]!r}"


def test_sensitive_keyword_table_is_the_same_ordered_list():
    """敏感词是一条条列的，不是"意思差不多"。少一条就少一类明文往外送。"""
    server = _keywords(device_context._SENSITIVE_RE.pattern)
    device = _keywords(_java_sensitive_pattern(_java_text()))
    assert device == server, (
        "敏感词表两侧不一致：\n  服务端 %s\n  设备侧 %s\n"
        "顺序与条目都要同——设备侧少一条，那类字段就以明文上传，"
        "服务端第二道虽然还会拦，但设备侧那道已经名存实亡" % (server, device))


def _java_binding_problems(src: str) -> list[str]:
    """Private triple must be conditional, exact and complete, not legacy defaulting."""
    code = _strip_java_comments(src)
    problems = []
    shape = re.search(r"if \(bound\) \{([^}]+)\}", code)
    if not shape or _java_put_exprs(shape.group(1), "payload") != {
            "provider": "provider", "model": "model", "binding_ref": "bindingRef"}:
        problems.append("绑定字段没有同一条件下完整传递")
    if ("boolean bound = provider != null || model != null || bindingRef != null;" not in code
            or not re.search(r"if \(bound && \(!validRouteField\(provider\) \|\| "
                             r"!validRouteField\(model\) \|\| !validBindingRef\(bindingRef\)\)\)\s+return refuse", code)):
        problems.append("绑定字段部分缺失没有拒绝")
    route = _java_method_body(code, "validRouteField")
    if (f"raw.codePointCount(0, raw.length()) <= {device_context.MAX_PROVIDER_CHARS}" not in route
            or "raw != null && !raw.trim().isEmpty()" not in route):
        problems.append("模型字段长度或空值闸漂移")
    ref = _java_method_body(code, "validBindingRef")
    if ("raw.length() == 43" not in ref or "DEVICE_ID_SHAPE.matcher(raw).matches()" not in ref
            or _java_pattern(code, "DEVICE_ID_SHAPE") != device_context._DEVICE_ID_RE.pattern):
        problems.append("绑定令牌格式闸漂移")
    return problems


def test_wire_key_names_and_order_match_the_server_models():
    """payload 与节点的键名、键序都要对得上：键序也是这份 schema 的一部分。"""
    src = _java_text()
    server_payload = list(device_context.DeviceContextPayload.model_fields.keys())
    server_node = list(device_context._redact_node(device_context.DeviceNode()).keys())
    assert _java_put_keys(src, "payload") == server_payload
    assert _java_put_keys(src, "m") == server_node
    assert server_payload[-3:] == ["provider", "model", "binding_ref"]
    assert all(not device_context.DeviceContextPayload.model_fields[key].is_required()
               for key in server_payload[-3:])
    assert _java_binding_problems(src) == []


def test_field_predicates_match_on_both_sides(monkeypatch):
    """三字段两端谓词逐字对应：package=形状闸、device_id/window_title=敏感词。

    服务端用行为探针（真 ingest 一遍看快照值），Java 侧扫 put 值表达式与助手本体：
    put 值逐字段判助手名**与参数名**（id/pkg/windowTitle），助手本体不许分支/循环、
    返回必须是唯一一条直接三元脱敏（子串判据会被死代码掏空喂饱）。
    任一端把某字段的谓词换掉（哪怕键名键序都没动），这里当场红。
    """
    server = _server_field_outcomes(monkeypatch)
    for field, pred in _FIELD_PREDICATE.items():
        assert server[field] == _SERVER_EXPECTED[pred], (field, server[field])
    assert _java_field_predicate_problems(_java_text()) == []


def test_permission_vocabulary_matches():
    """设备侧认的权限取值不许比服务端多：多一个就是"客户端以为能发、服务端 403"。"""
    src = _java_text()
    m = re.search(r"Arrays\.asList\(([^)]*)\)", src)
    assert m, "Java 侧没找到权限取值表：Arrays.asList(...)"
    device = set(re.findall(r'"([^"]+)"', m.group(1)))
    assert device == set(device_context.VALID_PERMISSIONS), (
        "权限取值两侧不一致：服务端 %s / 设备侧 %s"
        % (sorted(device_context.VALID_PERMISSIONS), sorted(device)))


def test_device_side_class_stays_free_of_android_imports():
    """core 包必须是纯 JVM：一旦 import android.*，CI 的 testDebugUnitTest 就跑不了，
    这条对照锁也就失去了"在 JVM 上真跑一遍"的前提。"""
    src = _java_text()
    assert "import android." not in src
    assert "import androidx." not in src
    # 正控：同包的老类确实满足这条（证明判据不是"看谁都是空的"）
    for name in ("MiniJson.java", "ExportName.java"):
        neighbor = JAVA_SRC.parent / name
        assert "import android." not in neighbor.read_text(encoding="utf-8"), name


@pytest.mark.parametrize("mutate, detector, hint", [
    (lambda s: s.replace("MAX_NODES = 400;", "MAX_NODES = 300;"), "int", "MAX_NODES"),
    (lambda s: s.replace("|card.?no", ""), "kw", "card"),
    (lambda s: s.replace('payload.put("window_title"', 'payload.put("window"'), "key", "window"),
    (lambda s: s.replace('Arrays.asList("accessibility")', 'Arrays.asList("clipboard")'), "perm", "clipboard"),
    (lambda s: s.replace("public final class DeviceContextPayload {",
                         "import android.os.Build;\npublic final class DeviceContextPayload {"),
     "android", "android."),
    (lambda s: s.replace('payload.put("package", packageText(pkg))',
                         'payload.put("package", cleanText(pkg))'), "pred", "package"),
    (lambda s: s.replace('payload.put("device_id", id)',
                         'payload.put("device_id", packageText(id))'), "pred", "device_id"),
    (lambda s: s.replace('payload.put("window_title", fieldText(windowTitle))',
                         'payload.put("window_title", cleanText(windowTitle))'), "pred", "window_title"),
    (lambda s: s.replace("return sensitiveText(raw) ? REDACTED : cleanText(raw);",
                         "return cleanText(raw);"), "pred", "fieldText-body"),
    (lambda s: s.replace("PACKAGE_SHAPE.matcher(pkg).matches()",
                         "SENSITIVE.matcher(pkg).find()"), "pred", "packageText-body"),
    (lambda s: s.replace(
        "return sensitiveText(raw) ? REDACTED : cleanText(raw);",
        'if (Boolean.parseBoolean("false")) { return sensitiveText(raw) ? REDACTED : cleanText(raw); } return cleanText(raw);'),
     "pred", "dead-code"),
    (lambda s: s.replace('payload.put("device_id", id)', 'payload.put("device_id", windowTitle)'),
     "pred", "param-swap"),
    (lambda s: s.replace('payload.put("share_intent", true)', 'payload.put("share_intent", false)'),
     "pred", "consent"),
    (lambda s: s.replace("adjacentSensitiveLabel || n.editable", "adjacentSensitiveLabel"),
     "pred", "editable"),
    (lambda s: s.replace("SENSITIVE.matcher(full).find() || NUMERIC_SENSITIVE.matcher(full).find()",
                         "SENSITIVE.matcher(full).find()"), "pred", "numeric"),
    (lambda s: s.replace("LABEL_PREFIX.matcher(full).replaceFirst", "LABEL_SUFFIX.matcher(full).replaceFirst"),
     "pred", "qualified-prefix"),
    (lambda s: s.replace("LABEL_SUFFIX.matcher(stripped).replaceFirst", "LABEL_PREFIX.matcher(stripped).replaceFirst"),
     "pred", "qualified-suffix"),
    (lambda s: s.replace("sensitiveResourceLabelOnly(n.resourceId)", "sensitiveLabelOnly(n.resourceId)"),
     "pred", "resource-label"),
    (lambda s: s.replace("if (bound) {", "if (true) {"), "binding", "unconditional-triple"),
    (lambda s: s.replace("!validRouteField(model) || ", ""), "binding", "partial-triple"),
    (lambda s: s.replace('payload.put("binding_ref", bindingRef)', 'payload.put("binding_ref", provider)'),
     "binding", "swapped-token"),
    (lambda s: s.replace("raw.length() == 43", "raw.length() == 42"), "binding", "token-length"),
    (lambda s: s.replace("raw.codePointCount(0, raw.length()) <= 512",
                         "raw.codePointCount(0, raw.length()) <= 513"), "binding", "provider-length"),
    # G3：干净诱饵 + 真表抽走「口令」——键表锁锚定常量名才读得到被抽词的真表。
    (lambda s: _decoy_then_drop(s, "口令"), "kw", "decoy-drop"),
    # 注释诱饵 + 真表抽走「口令」——匹配前先剥注释才读得到被抽词的真表（剥注释前会绿）。
    (lambda s: _comment_decoy_then_drop(s, "口令"), "kw", "comment-decoy-drop"),
])
def test_parity_checks_can_go_red(mutate, detector, hint):
    """变异自证：把设备侧改坏一处，对应的那条对照必须报得出来。

    没有这一格，上面五条可以靠"永远读不到东西"一起绿——那种绿比红贵得多。
    """
    good = _java_text()
    bad = mutate(good)
    assert bad != good, "变异没生效，这一格等于空转"
    if detector == "int":
        assert _java_ints(bad)["MAX_NODES"] != SERVER_INTS["MAX_NODES"]
    elif detector == "kw":
        assert _keywords(_java_sensitive_pattern(bad)) != _keywords(
            device_context._SENSITIVE_RE.pattern)
    elif detector == "key":
        assert _java_put_keys(bad, "payload") != list(
            device_context.DeviceContextPayload.model_fields.keys())
    elif detector == "perm":
        m = re.search(r"Arrays\.asList\(([^)]*)\)", bad)
        assert set(re.findall(r'"([^"]+)"', m.group(1))) != set(
            device_context.VALID_PERMISSIONS)
    elif detector == "pred":
        assert _java_field_predicate_problems(bad), "谓词漂移没被报出来"
    elif detector == "binding":
        assert _java_binding_problems(bad), "绑定漂移没被报出来"
    else:
        assert hint in bad, "变异没落进源码里"
        assert "import android." in bad
