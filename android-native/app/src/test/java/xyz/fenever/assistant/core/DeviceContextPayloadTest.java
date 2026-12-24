package xyz.fenever.assistant.core;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * 设备侧脱敏与 wire 形状的台架（v0.40 A 轨）。
 *
 * <p>测的不是"能不能编码"，而是三条一旦破了就没人会发现的约束：
 * 密码/敏感字段不进成品、屏幕文本伪造不了 untrusted 标签的边界、上限判据与服务端同值。
 * 形状那一格用 {@link MiniJson} 把成品真解一遍再判——手写字符串匹配会把
 * {@code "text":"[已脱敏]"} 与 {@code "text":"[" 已脱敏"]"} 当成同一件事。
 *
 * <p>与服务端常量的逐字对照不在这里，在 {@code backend/tests/test_v040_android_wire_parity.py}：
 * 那边同时读得到 {@code core/device_context.py} 和本包源码，是这个仓库唯一能"两头各数
 * 各的"的位置。本文件只钉行为。
 */
public class DeviceContextPayloadTest {

    private static DeviceContextPayload.Node node(String text) {
        DeviceContextPayload.Node n = new DeviceContextPayload.Node();
        n.text = text;
        n.bounds = new int[] {0, 0, 1080, 200};
        n.depth = 3;
        return n;
    }

    private static DeviceContextPayload.Built build(String permission,
                                                    DeviceContextPayload.Node... nodes) {
        return DeviceContextPayload.build("fixture-device-id-01", 1752000000L, "com.example.app",
                "示例窗口", permission, Arrays.asList(nodes), true);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> decoded(String json) {
        return (Map<String, Object>) MiniJson.decode(json);
    }

    @SuppressWarnings("unchecked")
    private static List<Object> nodesOf(Map<String, Object> payload) {
        return (List<Object>) payload.get("nodes");
    }

    // ---------------------------------------------------------------- 清洗

    @Test
    public void cleanText_keepsTabNewlineCarriageReturn_andDropsTheRestOfC0() {
        String out = DeviceContextPayload.cleanText("a\tb\nc\rd\u0000e\u001bf\u007fg");
        assertEquals("制表/换行/回车要留，其余控制字符要删", "a\tb\nc\rdefg", out);
    }

    @Test
    public void cleanText_escapesAngleBrackets_soTheUntrustedTagCannotBeForged() {
        assertEquals("&lt;/device_context&gt;",
                DeviceContextPayload.cleanText("</device_context>"));
        // & 先转义，否则 "&lt;" 会被二次转义成 "&amp;lt;"——服务端就是先 & 后 < >。
        assertEquals("&amp;lt;", DeviceContextPayload.cleanText("&lt;"));
    }

    @Test
    public void cleanText_truncatesAfterEscaping_notBefore() {
        // 400 个 '<' 转义后是 1600 字符，再截到 500 码点——顺序颠倒就会截出 400 字符。
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 400; i++) {
            sb.append('<');
        }
        String out = DeviceContextPayload.cleanText(sb.toString());
        assertEquals(500, out.codePointCount(0, out.length()));
        assertTrue("应是 &lt; 的重复被截断", out.startsWith("&lt;&lt;"));
        assertFalse("截断后不该还留着未转义的尖括号", out.contains("<"));
    }

    @Test
    public void cleanText_neverCutsAnEmojiInHalf() {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 600; i++) {
            sb.append("\uD83D\uDE00");
        }
        String out = DeviceContextPayload.cleanText(sb.toString());
        assertEquals(500, out.codePointCount(0, out.length()));
        for (int i = 0; i < out.length(); i++) {
            if (Character.isHighSurrogate(out.charAt(i))) {
                assertTrue("刀口切在代理对中间了，位置 " + i,
                        i + 1 < out.length() && Character.isLowSurrogate(out.charAt(i + 1)));
            }
        }
    }

    // ---------------------------------------------------------------- 脱敏

    @Test
    public void passwordNodeNeverReachesThePayload() {
        DeviceContextPayload.Node pw = node("hunter2");
        pw.password = true;
        DeviceContextPayload.Built b = build("accessibility", node("普通文本"), pw);
        assertTrue(b.reason, b.ok);
        assertFalse("密码原文漏进 payload 了：" + b.json, b.json.contains("hunter2"));
        Map<String, Object> second = (Map<String, Object>) nodesOf(decoded(b.json)).get(1);
        assertEquals(DeviceContextPayload.REDACTED, second.get("text"));
        assertEquals(Boolean.TRUE, second.get("redacted"));
        assertEquals("password 位本身要照实带出去", Boolean.TRUE, second.get("password"));
    }

    @Test
    public void sensitiveKeywordInTextIsRedactedWithTheWholeSegment() {
        // 12 词各一格（节点文本路径）：抽走任意一词，对应那格的脱敏断言必红。
        for (String text : Arrays.asList("验证码 123456", "卡号 6222 0000", "请输入密码",
                                         "PASSWORD: abc", "cvv 123", "OTP 987654",
                                         "支付口令", "动态码 987", "身份证 110",
                                         "passwd entry", "card no 6222", "id card 110")) {
            DeviceContextPayload.Built b = build("accessibility", node(text));
            assertTrue(b.reason, b.ok);
            Map<String, Object> first = (Map<String, Object>) nodesOf(decoded(b.json)).get(0);
            assertEquals("这段没被整段换掉：" + text,
                    DeviceContextPayload.REDACTED, first.get("text"));
            assertEquals(Boolean.TRUE, first.get("redacted"));
        }
    }

    @Test
    public void sensitiveKeywordInResourceIdIsRedactedEvenWhenTextLooksInnocent() {
        DeviceContextPayload.Node n = node("123456");
        n.resourceId = "com.example:id/password_input";
        DeviceContextPayload.Built b = build("accessibility", n);
        Map<String, Object> first = (Map<String, Object>) nodesOf(decoded(b.json)).get(0);
        assertEquals(DeviceContextPayload.REDACTED, first.get("text"));
        assertFalse("resource_id 本身不该出现在成品里", b.json.contains("password_input"));
    }

    @Test
    public void ordinaryTextPassesThroughUnchangedAndUnflagged() {
        DeviceContextPayload.Built b = build("accessibility", node("设置 / 电池 / 显示"));
        Map<String, Object> first = (Map<String, Object>) nodesOf(decoded(b.json)).get(0);
        assertEquals("设置 / 电池 / 显示", first.get("text"));
        assertEquals(Boolean.FALSE, first.get("redacted"));
    }

    // ---------------------------------------------------------------- 三字段谓词

    @Test
    public void packageWithValidShapePassesEvenWhenItContainsSensitiveWords() {
        // 形状闸不吃敏感词：密码管理器/银行 app 的合法包名含 password/otp，零误伤。
        for (String pkg : Arrays.asList("com.example.app", "com.passwordvault.app",
                                        "com.otpbank.app")) {
            DeviceContextPayload.Built b = DeviceContextPayload.build(
                    "fixture-device-id-01", 1L, pkg, "t", "accessibility",
                    Collections.<DeviceContextPayload.Node>emptyList(), true);
            assertTrue(b.reason, b.ok);
            assertEquals("合法包名被误脱敏：" + pkg, pkg, decoded(b.json).get("package"));
        }
    }

    @Test
    public void packageWithInvalidShapeIsRedactedWhole() {
        // 非空不合形状仍必须替换：空串豁免（见下格）不许顺手放宽形状闸。
        for (String pkg : Arrays.asList("not-a-package", "com.example.app;rm", "验证码",
                                        "com.example.app ", "a/b", "single", "1abc.def")) {
            DeviceContextPayload.Built b = DeviceContextPayload.build(
                    "fixture-device-id-01", 1L, pkg, "t", "accessibility",
                    Collections.<DeviceContextPayload.Node>emptyList(), true);
            assertTrue(b.reason, b.ok);
            assertEquals("不合形状的包名没被整段换掉：" + pkg,
                    DeviceContextPayload.REDACTED, decoded(b.json).get("package"));
        }
    }

    @Test
    public void emptyPackageRendersEmptyNotRedacted() {
        // 空串没有包名可脱敏：渲染为空，不是 [已脱敏]（那是对模型说假话）。
        DeviceContextPayload.Built b = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "", "t", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertTrue(b.reason, b.ok);
        assertEquals("空包名应渲染为空", "", decoded(b.json).get("package"));
    }

    @Test
    public void sensitiveWindowTitleIsRedactedButOrdinaryOnePasses() {
        DeviceContextPayload.Built secret = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "com.example.app", "验证码 123456", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertTrue(secret.reason, secret.ok);
        assertEquals(DeviceContextPayload.REDACTED, decoded(secret.json).get("window_title"));
        assertFalse("验证码原文漏进成品", secret.json.contains("123456"));
        DeviceContextPayload.Built plain = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "com.example.app", "首页", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertEquals("首页", decoded(plain.json).get("window_title"));
    }

    @Test
    public void invalidDeviceIdIsRefusedAndOpaqueOnePreservedExactly() {
        assertFalse(DeviceContextPayload.build("验证码设备A", 1L, "com.example.app", "t", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), true).ok);
        String candidate = "password_abcdef0123456789";
        DeviceContextPayload.Built opaque = DeviceContextPayload.build(candidate, 1L,
                "com.example.app", "t", "accessibility", Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertTrue(opaque.ok);
        assertEquals(candidate, decoded(opaque.json).get("device_id"));
        String a = DeviceContextPayload.newDeviceId(), b = DeviceContextPayload.newDeviceId();
        assertTrue(DeviceContextPayload.validDeviceId(a));
        assertTrue(DeviceContextPayload.validDeviceId(b));
        assertFalse(a.equals(b));
    }

    @Test
    public void everySensitiveKeywordIsRedactedInFreeTextFields() {
        // 12 词各一格（device_id / window_title 路径）：抽走任意一词，对应那格必红。
        // 每条触发文本只含它自己那一味，避免被词表里别的词掩盖（脱敏断言才咬得住真表）。
        for (String trigger : Arrays.asList(
                "请输入密码", "支付口令", "验证码 123456", "动态码 987", "卡号 6222",
                "身份证 110", "PASSWORD: abc", "passwd entry", "OTP 987654", "cvv 123",
                "card no 6222", "id card 110")) {
            DeviceContextPayload.Built win = DeviceContextPayload.build(
                    "fixture-device-id-01", 1L, "com.example.app", trigger, "accessibility",
                    Collections.<DeviceContextPayload.Node>emptyList(), true);
            assertTrue(win.reason, win.ok);
            assertEquals("window_title 没整段脱敏：" + trigger,
                    DeviceContextPayload.REDACTED, decoded(win.json).get("window_title"));
            DeviceContextPayload.Built dev = DeviceContextPayload.build(
                    trigger, 1L, "com.example.app", "t", "accessibility",
                    Collections.<DeviceContextPayload.Node>emptyList(), true);
            assertFalse(dev.ok);
            assertEquals("", dev.json);
        }
    }

    // ---------------------------------------------------------------- 上限与拒收

    @Test
    public void permissionNoneIsRefusedBeforeAnythingIsBuilt() {
        DeviceContextPayload.Built b = build(DeviceContextPayload.NO_PERMISSION, node("x"));
        assertFalse(b.ok);
        assertEquals("拒收时不许留半份 JSON", "", b.json);
        assertFalse("拒收必须给得出理由", b.reason.isEmpty());
    }

    @Test
    public void unknownPermissionIsRefused() {
        assertFalse(build("screenshot_and_more", node("x")).ok);
    }

    @Test
    public void tooManyNodesIsRefused() {
        List<DeviceContextPayload.Node> many = new ArrayList<>();
        for (int i = 0; i <= DeviceContextPayload.MAX_NODES; i++) {
            many.add(node("n" + i));
        }
        DeviceContextPayload.Built b = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "p", "t", "accessibility", many, true);
        assertFalse("第 401 枚就该被拦", b.ok);
    }

    @Test
    public void depthOutOfRangeIsRefusedOnBothEnds() {
        DeviceContextPayload.Node deep = node("x");
        deep.depth = DeviceContextPayload.MAX_DEPTH + 1;
        assertFalse(build("accessibility", deep).ok);
        DeviceContextPayload.Node negative = node("x");
        negative.depth = -1;
        assertFalse(build("accessibility", negative).ok);
        DeviceContextPayload.Node edge = node("x");
        edge.depth = DeviceContextPayload.MAX_DEPTH;
        assertTrue("上界本身是合法值", build("accessibility", edge).ok);
    }

    @Test
    public void deviceIdMustBePresentAndWithinTheCap() {
        StringBuilder longId = new StringBuilder();
        for (int i = 0; i <= DeviceContextPayload.MAX_DEVICE_ID_CHARS; i++) {
            longId.append('a');
        }
        assertFalse(DeviceContextPayload.build(longId.toString(), 1L, "p", "t",
                "accessibility", Collections.<DeviceContextPayload.Node>emptyList(), true).ok);
        assertFalse(DeviceContextPayload.build("   ", 1L, "p", "t",
                "accessibility", Collections.<DeviceContextPayload.Node>emptyList(), true).ok);
        assertTrue(DeviceContextPayload.build("   ", 1L, "p", "t",
                "accessibility", Collections.<DeviceContextPayload.Node>emptyList(), true)
                .reason.contains("设备标识"));
    }

    @Test
    public void payloadOverTheByteCapIsRefused() {
        // 400 枚 × 500 个汉字（转义不动汉字）≈ 600KB 以上的 UTF-8，远超 128KB。
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < DeviceContextPayload.MAX_TEXT_CHARS; i++) {
            text.append('字');
        }
        List<DeviceContextPayload.Node> full = new ArrayList<>();
        for (int i = 0; i < DeviceContextPayload.MAX_NODES; i++) {
            full.add(node(text.toString()));
        }
        DeviceContextPayload.Built b = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "p", "t", "accessibility", full, true);
        assertFalse("超 128KB 还让它发出去，服务端只会回 413", b.ok);
        assertTrue(b.reason, b.reason.contains("负载"));
    }

    // ---------------------------------------------------------------- wire 形状

    @Test
    @SuppressWarnings("unchecked")
    public void payloadShapeMatchesTheFrozenSchema() {
        DeviceContextPayload.Node n = node("可见文本");
        n.bounds = new int[] {1, 2, 3, 4, 5, 6};
        n.clickable = true;
        n.scrollable = true;
        DeviceContextPayload.Built b = build("accessibility", n);
        assertTrue(b.reason, b.ok);

        Map<String, Object> payload = decoded(b.json);
        // 键与顺序都钉：docs/设备上下文接口-v0.40.md 那张表就是这份顺序。
        assertEquals(Arrays.asList("device_id", "captured_at", "package",
                        "window_title", "permission", "nodes", "share_intent"),
                new ArrayList<>(payload.keySet()));
        assertEquals("fixture-device-id-01", payload.get("device_id"));
        assertEquals(Long.valueOf(1752000000L), payload.get("captured_at"));
        assertEquals("com.example.app", payload.get("package"));
        assertEquals("示例窗口", payload.get("window_title"));
        assertEquals("accessibility", payload.get("permission"));
        assertEquals(Boolean.TRUE, payload.get("share_intent"));

        Map<String, Object> first = (Map<String, Object>) nodesOf(payload).get(0);
        assertEquals(Arrays.asList("text", "bounds", "clickable", "editable",
                        "scrollable", "password", "depth", "redacted"),
                new ArrayList<>(first.keySet()));
        assertEquals("多给的 bounds 要截到前四个", Arrays.asList(1L, 2L, 3L, 4L), first.get("bounds"));
        assertEquals(Boolean.TRUE, first.get("clickable"));
        assertEquals(Boolean.FALSE, first.get("editable"));
        assertEquals(Boolean.TRUE, first.get("scrollable"));
        assertEquals(Long.valueOf(3L), first.get("depth"));
        assertNotNull(first.get("redacted"));
    }

    @Test
    public void emptyNodeListStillProducesAValidPayload() {
        DeviceContextPayload.Built b = DeviceContextPayload.build(
                "fixture-device-id-01", 1L, "p", "t", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertTrue(b.reason, b.ok);
        assertEquals(0, nodesOf(decoded(b.json)).size());
    }

    @Test
    public void oldPermissionAndUnconfirmedCallsFailClosed() {
        for (String permission : Arrays.asList("notification", "clipboard", "screenshot", "none")) {
            assertFalse(build(permission, node("not shared")).ok);
        }
        assertFalse(DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList(), false).ok);
        assertFalse(DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t", "accessibility",
                Collections.<DeviceContextPayload.Node>emptyList()).ok);
    }

    @Test
    public void fullInputBeforeTruncationEditableNumericObfuscationAndAdjacentLabelAreRedacted() {
        String prefix = new String(new char[600]).replace('\0', '文');
        DeviceContextPayload.Node edit = node("private arbitrary typed value");
        edit.editable = true;
        DeviceContextPayload.Built b = build("accessibility", node(prefix + " password"), edit,
                node("１２３４５６"), node("pa\u202Essword"), node("1234 5678 9012 3456"),
                node("11010519491231002X"), node("验证码："), node("arbitrary code value"), node("普通标签"));
        assertTrue(b.reason, b.ok);
        List<Object> out = nodesOf(decoded(b.json));
        for (int i = 0; i < 8; i++) assertEquals(REDACTED(), ((Map<?, ?>)out.get(i)).get("text"));
        assertEquals("普通标签", ((Map<?, ?>)out.get(8)).get("text"));
        assertFalse(b.json.contains("private arbitrary typed value"));
        assertFalse(b.json.contains("arbitrary code value"));
        assertFalse(b.json.contains("\u202E"));
        assertEquals("abc", DeviceContextPayload.cleanText("a\u200Db\u0085c"));
        DeviceContextPayload.Built title = DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b",
                prefix + " secret", "accessibility", Collections.<DeviceContextPayload.Node>emptyList(), true);
        assertEquals(REDACTED(), decoded(title.json).get("window_title"));
    }

    @Test
    public void unicodeDecimalDigitsSpacesAndBoundariesKeepSecretsRedacted() {
        String osmanyaDigits = new String(new int[] {0x104A1, 0x104A2, 0x104A3, 0x104A4}, 0, 4);
        for (String secret : Arrays.asList(
                "\u0661\u0662\u0663\u0664", // Arabic-Indic, not NFKC ASCII
                "\u0967\u0968\u0969\u096A", // Devanagari
                "\uFF11\uFF12\uFF13\uFF14", // fullwidth, NFKC ASCII
                osmanyaDigits,
                "caption\u0661\u0662\u0663\u0664caption",
                "1234\u00A05678\u20079012\u202F3456", // Unicode spaces, NFKC ASCII
                "11010519491231002X",
                "A11010519491231002X\u4E2D",
                "pin\u3000fixture")) {
            assertEquals("Unicode secret must remain redacted", REDACTED(),
                    DeviceContextPayload.fieldText(secret));
        }
        assertEquals("label \u0661\u0662\u0663", DeviceContextPayload.fieldText("label \u0661\u0662\u0663"));
        assertEquals("123456789", DeviceContextPayload.fieldText("123456789"));
        assertEquals("spinning", DeviceContextPayload.fieldText("spinning"));
        assertEquals("ordinary caption", DeviceContextPayload.fieldText("ordinary caption"));
    }

    private static String REDACTED() { return DeviceContextPayload.REDACTED; }


    @Test
    public void compositeLabelAndResourceTailProtectNextValueButNotFollowingCaption() {
        DeviceContextPayload.Node resource = node("输入字段");
        resource.resourceId = "com.example:id/login_password_label";
        DeviceContextPayload.Built b = build("accessibility", node("登录密码："), node("arbitrary one"),
                node("账户密码"), node("arbitrary two"), resource, node("arbitrary three"),
                node("密码 hunter2"), node("普通说明"));
        assertTrue(b.reason, b.ok);
        List<Object> out = nodesOf(decoded(b.json));
        for (int i = 0; i < 7; i++) assertEquals(REDACTED(), ((Map<?, ?>)out.get(i)).get("text"));
        assertEquals("普通说明", ((Map<?, ?>)out.get(7)).get("text"));
        assertFalse(b.json.contains("arbitrary"));
    }


    @Test
    public void privateBindingTripleIsStrictAllOrNoneAndPreserved() {
        List<DeviceContextPayload.Node> nodes = Collections.singletonList(node("visible synthetic text"));
        String ref = new String(new char[43]).replace('\0', 'B');
        DeviceContextPayload.Built b = DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t",
                "accessibility", nodes, true, "provider-exact", "model/exact", ref);
        assertTrue(b.reason, b.ok);
        Map<String, Object> payload = decoded(b.json);
        assertEquals("provider-exact", payload.get("provider"));
        assertEquals("model/exact", payload.get("model"));
        assertEquals(ref, payload.get("binding_ref"));
        assertFalse(DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t", "accessibility", nodes, true,
                "provider-exact", null, ref).ok);
        assertFalse(DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t", "accessibility", nodes, true,
                "provider-exact", "model/exact", ref.substring(1)).ok);
        assertFalse(DeviceContextPayload.build("fixture-device-id-01", 1L, "a.b", "t", "accessibility", nodes, true,
                "provider-exact", new String(new char[513]).replace('\0', 'm'), ref).ok);
    }

}
