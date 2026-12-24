package xyz.fenever.assistant.core;

import java.security.SecureRandom;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** First privacy boundary for a caller-supplied, one-shot, read-only context
 * preview. This class does not obtain screen data, start a service, persist
 * a snapshot or send a request. A redacted serialized preview is immutable;
 * the separate client consent authority must confirm that exact preview before
 * sending it. Raw values are evaluated before truncation, and never logged. */
public final class DeviceContextPayload {
    private DeviceContextPayload() { }

    public static final int MAX_PAYLOAD_BYTES = 128 * 1024;
    public static final int MAX_NODES = 400;
    public static final int MAX_DEPTH = 30;
    public static final int MAX_TEXT_CHARS = 500;
    public static final int MIN_DEVICE_ID_CHARS = 16;
    public static final int MAX_DEVICE_ID_CHARS = 64;
    public static final int TTL_SECONDS = 300;
    public static final int MAX_PACKAGE_CHARS = 200;
    public static final String REDACTED = "[已脱敏]";
    public static final String NO_PERMISSION = "none";
    public static final Set<String> VALID_PERMISSIONS = Collections.unmodifiableSet(
            new LinkedHashSet<>(Arrays.asList("accessibility")));

    // Preserve the random opaque ID exactly. Do not redact or derive it from
    // hardware identifiers, user names, passwords, or other screen values.
    private static final Pattern DEVICE_ID_SHAPE = Pattern.compile("^[A-Za-z0-9_-]{16,64}$");
    private static final Pattern SENSITIVE = Pattern.compile(
            "(?i)(密码|口令|验证码|动态码|卡号|身份证|授权码|password|passwd|passcode|otp|cvv|card.?no|card.?number|id.?card|verification.?code|one.?time.?code|\\bpin\\b|access.?token|secret)",
            Pattern.UNICODE_CASE);
    // Android does not support the desktop UNICODE_CHARACTER_CLASS flag.
    // Explicit decimal digits keep the same Unicode coverage on both runtimes.
    // The terminal word class uses portable general categories + join controls;
    // as a negative lookahead it may redact more, never less.
    private static final Pattern NUMERIC_SENSITIVE = Pattern.compile(
            "(?<!\\p{Nd})\\p{Nd}{4,8}(?!\\p{Nd})|(?<!\\p{Nd})(?:\\p{Nd}[ -]?){12,18}\\p{Nd}(?!\\p{Nd})|(?<!\\p{Nd})\\p{Nd}{17}[\\p{Nd}Xx](?![\\p{L}\\p{M}\\p{Nl}\\p{Nd}\\p{Pc}\\u200C\\u200D])");
    private static final Pattern CONTROL = Pattern.compile("[\\p{Cc}\\p{Cf}&&[^\\t\\n\\r]]");
    private static final Pattern PACKAGE_SHAPE = Pattern.compile(
            "^[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+$");
    private static final Pattern LABEL_EDGE = Pattern.compile("^[ :：\\-－*•·]+|[ :：\\-－*•·]+$");
    private static final Pattern LABEL_PREFIX = Pattern.compile(
            "(?i)^(?:(?:请输入|请填写|您的|你的|登录|登入|账号|账户|支付|交易|银行卡|手机|短信|动态|确认|重复|再次|输入|新|旧|原|login|log[-_ ]?in|account|payment|transaction|bank|card|sms|mobile|confirm|current|new|old)[ _-]*)+", Pattern.UNICODE_CASE);
    private static final Pattern LABEL_SUFFIX = Pattern.compile(
            "(?i)(?:[ _-]*(?:label|title|hint|caption|field|name|提示|标签|标题))+$", Pattern.UNICODE_CASE);
    private static final Pattern DETECTION_CONTROL = Pattern.compile("[\\p{Cc}\\p{Cf}]");

    public static boolean validDeviceId(String id) {
        return id != null && DEVICE_ID_SHAPE.matcher(id).matches();
    }

    public static boolean validRouteField(String raw) {
        return raw != null && !raw.trim().isEmpty() && raw.codePointCount(0, raw.length()) <= 512;
    }

    private static boolean validBindingRef(String raw) {
        return raw != null && raw.length() == 43 && DEVICE_ID_SHAPE.matcher(raw).matches();
    }

    /** 192 random bits, ASCII hex is URL-safe on all supported Android versions. */
    public static String newDeviceId() {
        byte[] random = new byte[24];
        new SecureRandom().nextBytes(random);
        char[] chars = new char[48];
        final String hex = "0123456789abcdef";
        for (int i = 0; i < random.length; i++) {
            chars[2 * i] = hex.charAt((random[i] & 0xff) >>> 4);
            chars[2 * i + 1] = hex.charAt(random[i] & 0x0f);
        }
        return new String(chars);
    }

    private static String normalized(String raw) {
        return DETECTION_CONTROL.matcher(Normalizer.normalize(raw == null ? "" : raw, Normalizer.Form.NFKC)).replaceAll("");
    }

    /** Output uses original ordinary text, but drops format/bidi and C0/C1 controls. */
    public static String cleanText(String raw) {
        String s = CONTROL.matcher(raw == null ? "" : raw).replaceAll("");
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
        return limitCodePoints(s, MAX_TEXT_CHARS);
    }

    private static boolean sensitiveText(String raw) {
        String full = normalized(raw);
        return SENSITIVE.matcher(full).find() || NUMERIC_SENSITIVE.matcher(full).find();
    }

    private static boolean sensitiveLabelOnly(String raw) {
        String full = LABEL_EDGE.matcher(normalized(raw).trim()).replaceAll("");
        if (SENSITIVE.matcher(full).matches()) return true;
        String stripped = LABEL_PREFIX.matcher(full).replaceFirst("");
        stripped = LABEL_SUFFIX.matcher(stripped).replaceFirst("");
        return SENSITIVE.matcher(stripped).matches();
    }

    private static boolean sensitiveResourceLabelOnly(String raw) {
        String value = raw == null ? "" : raw;
        return sensitiveLabelOnly(value.substring(value.lastIndexOf('/') + 1));
    }

    /** Full raw input (not the already truncated output) drives all predicates. */
    public static boolean isSensitive(String resourceId, String rawText, boolean password) {
        return password || sensitiveText(resourceId) || sensitiveText(rawText);
    }

    public static String fieldText(String raw) {
        return sensitiveText(raw) ? REDACTED : cleanText(raw);
    }

    public static String packageText(String raw) {
        String pkg = raw == null ? "" : raw;
        return pkg.isEmpty() || (pkg.length() <= MAX_PACKAGE_CHARS && PACKAGE_SHAPE.matcher(pkg).matches())
                ? pkg : REDACTED;
    }

    private static String limitCodePoints(String s, int limit) {
        if (s.codePointCount(0, s.length()) <= limit) return s;
        return s.substring(0, s.offsetByCodePoints(0, limit));
    }

    /** Caller-supplied preview node; no Android accessibility access here. */
    public static final class Node {
        public String text = "";
        public int[] bounds = new int[0];
        public boolean clickable;
        public boolean editable;
        public boolean scrollable;
        public boolean password;
        public int depth;
        public String resourceId = "";
    }

    /** Immutable already-redacted preview bytes; not itself consent to transmit. */
    public static final class Built {
        public final boolean ok;
        public final String json;
        public final String reason;
        private Built(boolean ok, String json, String reason) {
            this.ok = ok;
            this.json = json;
            this.reason = reason;
        }
    }

    private static Built refuse(String reason) { return new Built(false, "", reason); }

    /** Legacy callers without explicit share intent cannot build an upload. */
    @Deprecated
    public static Built build(String deviceId, long capturedAt, String pkg, String windowTitle,
                              String permission, List<Node> nodes) {
        return refuse("本次分享意图未确认，不上传");
    }

    /** The boolean is the wire intent only. Actual user confirmation must be
     * obtained by the consent authority for the exact immutable preview bytes. */
    public static Built build(String deviceId, long capturedAt, String pkg, String windowTitle,
                              String permission, List<Node> nodes, boolean shareIntent) {
        return build(deviceId, capturedAt, pkg, windowTitle, permission, nodes, shareIntent, null, null, null);
    }

    /** Private mode attaches the exact metadata-only route binding to the immutable
     * preview body. Unbound legacy C3.1 metadata grants still build, but cannot
     * dispatch a private model question. The binding triple is all-or-none. */
    public static Built build(String deviceId, long capturedAt, String pkg, String windowTitle,
                              String permission, List<Node> nodes, boolean shareIntent,
                              String provider, String model, String bindingRef) {
        boolean bound = provider != null || model != null || bindingRef != null;
        if (bound && (!validRouteField(provider) || !validRouteField(model) || !validBindingRef(bindingRef)))
            return refuse("模型分享绑定无效");
        if (!shareIntent) return refuse("本次分享意图未确认，不上传");
        if (!validDeviceId(deviceId)) return refuse("设备标识无效");
        String id = deviceId;
        String perm = permission == null ? NO_PERMISSION : permission;
        if (!VALID_PERMISSIONS.contains(perm)) return refuse("设备侧未授予有效权限，这次不上传");
        List<Node> list = nodes == null ? Collections.<Node>emptyList() : nodes;
        if (list.size() > MAX_NODES) return refuse("节点数超过上限");
        // Raw limits also prevent adversarial normalization/regex of huge data.
        long rawBytes = (long) utf8Length(id) + utf8Length(pkg) + utf8Length(windowTitle)
                + utf8Length(provider) + utf8Length(model) + utf8Length(bindingRef);
        for (Node n : list) {
            if (n == null || n.depth < 0 || n.depth > MAX_DEPTH) return refuse("节点深度或形状无效");
            rawBytes += (long) utf8Length(n.text) + utf8Length(n.resourceId);
            if (rawBytes > MAX_PAYLOAD_BYTES) return refuse("单次负载超过上限");
        }
        if (rawBytes > MAX_PAYLOAD_BYTES) return refuse("单次负载超过上限");
        List<Object> outNodes = new ArrayList<>(list.size());
        boolean redactNext = false;
        for (Node n : list) {
            outNodes.add(nodeMap(n, redactNext));
            redactNext = sensitiveLabelOnly(n.text) || sensitiveResourceLabelOnly(n.resourceId);
        }
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("device_id", id);
        payload.put("captured_at", capturedAt);
        payload.put("package", packageText(pkg));
        payload.put("window_title", fieldText(windowTitle));
        payload.put("permission", perm);
        payload.put("nodes", outNodes);
        payload.put("share_intent", true);
        if (bound) {
            payload.put("provider", provider);
            payload.put("model", model);
            payload.put("binding_ref", bindingRef);
        }
        String json = MiniJson.encode(payload);
        if (utf8Length(json) > MAX_PAYLOAD_BYTES) return refuse("单次负载超过上限");
        return new Built(true, json, "");
    }

    private static Map<String, Object> nodeMap(Node n, boolean adjacentSensitiveLabel) {
        boolean sensitive = adjacentSensitiveLabel || n.editable || isSensitive(n.resourceId, n.text, n.password);
        String text = sensitive ? REDACTED : cleanText(n.text);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("text", text);
        List<Object> b = new ArrayList<>(4);
        if (n.bounds != null) for (int i = 0; i < n.bounds.length && i < 4; i++) b.add(n.bounds[i]);
        m.put("bounds", b);
        m.put("clickable", n.clickable);
        m.put("editable", n.editable);
        m.put("scrollable", n.scrollable);
        m.put("password", n.password);
        m.put("depth", n.depth);
        m.put("redacted", sensitive);
        return m;
    }

    private static int utf8Length(String value) {
        if (value == null) return 0;
        // Saturate at the cap rather than overflow on very large strings.
        int bytes = 0;
        for (int i = 0; i < value.length();) {
            int cp = value.codePointAt(i);
            bytes += cp < 0x80 ? 1 : cp < 0x800 ? 2 : cp < 0x10000 ? 3 : 4;
            if (bytes > MAX_PAYLOAD_BYTES) return MAX_PAYLOAD_BYTES + 1;
            i += Character.charCount(cp);
        }
        return bytes;
    }
}
