package xyz.fenever.assistant.core;

import java.nio.charset.StandardCharsets;

/** Immutable local single-answer payload. Ownership, current session/navigation,
 * and explicit platform destination selection are verified by the caller.
 * No filesystem path, network operation, or ticket is produced here. */
public final class AnswerMarkdownPayload {
    public static final String FILE_NAME = "Fenver-回答.md";
    public static final int MAX_TEXT = 200_000;
    private final String ref, id, text;
    private final long localId;

    private AnswerMarkdownPayload(String ref, String id, long localId, String text) {
        this.ref = ref; this.id = id; this.localId = localId; this.text = text;
    }

    private static boolean nonblank(String value) {
        if (value == null || value.isEmpty()) return false;
        for (int i=0; i<value.length();) {
            int cp=value.codePointAt(i);
            if (!Character.isWhitespace(cp) && !Character.isSpaceChar(cp) && cp != 0xFEFF) return true;
            i += Character.charCount(cp);
        }
        return false;
    }

    private static boolean valid(String value) {
        if (value == null || value.length() > MAX_TEXT || !nonblank(value)) return false;
        for (int i=0; i<value.length(); i++) {
            char c=value.charAt(i);
            if (Character.isHighSurrogate(c)) {
                if (++i >= value.length() || !Character.isLowSurrogate(value.charAt(i))) return false;
            } else if (Character.isLowSurrogate(c)) return false;
        }
        return true;
    }

    public static AnswerMarkdownPayload capture(String role, boolean transientRow,
            boolean serverEvent, boolean localPending, String ref, String id, long localId, String text) {
        if (!"assistant".equals(role) || transientRow || serverEvent || localPending ||
                !nonblank(ref) || !nonblank(id) || localId <= 0 || !valid(text)) return null;
        return new AnswerMarkdownPayload(ref,id,localId,text);
    }

    public boolean matches(String role, boolean transientRow, boolean serverEvent,
            boolean localPending, String ref, String id, long localId, String text) {
        return "assistant".equals(role) && !transientRow && !serverEvent && !localPending &&
                this.localId == localId && this.ref.equals(ref) && this.id.equals(id) && this.text.equals(text);
    }

    public byte[] bytes() { return text.getBytes(StandardCharsets.UTF_8); }
}
