package xyz.fenever.assistant.nativeapp.ui

import org.junit.Test
import org.junit.Assert.*
import xyz.fenever.assistant.nativeapp.ReplyTarget

class CanonicalRowActionsTest {
    private val row = UiMsg("user","original", messageId="old-id", messageRef="old-ref",
        reaction="❤️", replyTo=ReplyTarget("quote","assistant","preview"),
        replyUserRef="source", createdAtMillis=42L, localId=2)
    private val other = UiMsg("user","different",messageRef="other-ref",localId=3)
    private val inserted = UiMsg("assistant","notice",messageRef="result",localId=4,taskResultId="result")

    @Test fun editKeepsLocalIdentityButClearsImmutableReceipt() {
        val edited=editedUserMessage(row,"new")
        assertEquals(row.localId,edited.localId)
        assertEquals(row.attachments,edited.attachments)
        assertEquals("new",edited.content)
        assertNull(edited.messageRef); assertNull(edited.createdAtMillis)
        assertNull(edited.replyTo); assertNull(edited.replyUserRef)
        assertNull(edited.reaction); assertNull(edited.localSend)
    }
    @Test fun reactionReceiptTracksExactMovedRow() {
        val target=captureMessageReaction(listOf(row,other),row,"👍")!!
        val rows=listOf(inserted,row,other)
        val updated=applyMessageReactionReceipt(rows,target,"old-ref","👍")!!
        assertEquals(listOf(null,"👍",null),updated.map { it.reaction })
        assertNull(applyMessageReactionReceipt(rows,target,"other-ref","👍"))
        assertNull(applyMessageReactionReceipt(rows,target,"old-ref","👎"))
        assertNull(applyMessageReactionReceipt(listOf(editedUserMessage(row,"modified"),other),target,"old-ref","👍"))
        val invalid= invalidateMessageReactionTarget(rows,target)
        assertEquals(inserted,invalid[0]); assertEquals(other,invalid[2])
        assertNull(invalid[1].messageRef); assertNull(invalid[1].createdAtMillis)
        assertNull(captureMessageReaction(listOf(row,other.copy(messageRef="old-ref")),row,"👍"))
        val undo=captureMessageReaction(listOf(row),row,"❤️")!!
        assertNull(undo.desired)
        assertNull(applyMessageReactionReceipt(listOf(row),undo,"old-ref",null)!![0].reaction)
    }
}
