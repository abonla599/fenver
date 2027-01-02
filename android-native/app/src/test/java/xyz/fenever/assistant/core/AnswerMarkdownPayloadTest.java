package xyz.fenever.assistant.core;

import org.junit.Test;
import static org.junit.Assert.*;
import java.nio.charset.StandardCharsets;

public class AnswerMarkdownPayloadTest {
    @Test public void exactUtf8AndConfirmedAssistantOnly() {
        String text = "# 合成🙂\n\n正文\t& <字>";
        AnswerMarkdownPayload p = AnswerMarkdownPayload.capture("assistant", false, false, false,
                "ref", "id", 42L, text);
        assertNotNull(p);
        assertArrayEquals(text.getBytes(StandardCharsets.UTF_8), p.bytes());
        assertTrue(p.matches("assistant",false,false,false,"ref","id",42L,text));
        assertFalse(p.matches("assistant",false,false,false,"ref","id",42L,text+"!"));
        assertFalse(p.matches("assistant",false,false,false,"ref","other",42L,text));
        assertFalse(p.matches("assistant",false,false,false,"ref","id",43L,text));
        assertFalse(p.matches("assistant",true,false,false,"ref","id",42L,text));
        assertFalse(p.matches("assistant",false,true,false,"ref","id",42L,text));
        assertFalse(p.matches("assistant",false,false,true,"ref","id",42L,text));
        assertNull(AnswerMarkdownPayload.capture("user",false,false,false,"ref","id",42L,text));
    }
    @Test public void absentPendingOrInvalidTextNeverProducesBytes() {
        assertNull(AnswerMarkdownPayload.capture("assistant",false,false,false,null,"id",42L,"text"));
        assertNull(AnswerMarkdownPayload.capture("assistant",false,false,false,"ref","",42L,"text"));
        assertNull(AnswerMarkdownPayload.capture("assistant",true,false,false,"ref","id",42L,"text"));
        assertNull(AnswerMarkdownPayload.capture("assistant",false,true,false,"ref","id",42L,"text"));
        assertNull(AnswerMarkdownPayload.capture("assistant",false,false,true,"ref","id",42L,"text"));
        for (String text : new String[]{null," ","\ud800","\udc00","x".repeat(200001)})
            assertNull(AnswerMarkdownPayload.capture("assistant",false,false,false,"ref","id",42L,text));
    }
    @Test public void byteCopiesAndLargeUtf16Bound() {
        String text = "文".repeat(200000);
        AnswerMarkdownPayload p = AnswerMarkdownPayload.capture("assistant",false,false,false,"ref","id",42L,text);
        assertNotNull(p);
        byte[] first=p.bytes();first[0]=0;
        assertArrayEquals(text.getBytes(StandardCharsets.UTF_8),p.bytes());
        assertEquals("Fenver-回答.md",AnswerMarkdownPayload.FILE_NAME);
    }
}
