package xyz.fenever.assistant.nativeapp.ui

import org.junit.Test
import org.junit.Assert.*
import xyz.fenever.assistant.nativeapp.ModelFeedbackReceipt
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class ModelFeedbackPolicyTest {
    private val identity = RenewalIdentity("owner","server",1L)
    private val ticket = SessionReadTicket("session", 2, "owner", "server", Any())
    private val target = UiMsg("assistant", "same", messageId="model", messageRef="ref", localId=3)
    private val other = UiMsg("assistant", "same", messageId="other", messageRef="other-ref", localId=4)
    private val event = UiMsg("assistant", "event", messageId="event", messageRef="event-ref", taskResultId="event",localId=5)
    private val receipt = ModelFeedbackReceipt("session","ref","model",1,false)

    @Test fun insertedEventCannotMoveAcknowledgementToWrongRow() {
        val captured = captureModelFeedback(listOf(target, other), target, identity, ticket, 1)!!
        val rows = listOf(event, target, other)
        val updated = applyModelFeedbackReceipt(rows, captured, receipt, identity,ticket)!!
        assertEquals(listOf(null, 1, null), updated.map { it.feedback })
        assertNull(captureModelFeedback(updated, updated[1], identity,ticket,1))
        assertNotNull(captureModelFeedback(updated, updated[1], identity,ticket,-1))
    }

    @Test fun staleIdentityAndMutationFailClosed() {
        val rows = listOf(target,other)
        val captured = captureModelFeedback(rows,target,identity,ticket,1)!!
        for (edited in listOf(target.copy(content="changed"),target.copy(messageRef="new"),
                target.copy(messageId="new"),target.copy(role="user"), target.copy(transient=true),
                target.copy(automationId="auto"))) {
            assertNull(applyModelFeedbackReceipt(listOf(edited,other),captured,receipt,identity,ticket))
        }
        assertNull(applyModelFeedbackReceipt(rows,captured,receipt,identity.copy(generation=2),ticket))
        assertNull(applyModelFeedbackReceipt(rows,captured,receipt,identity,ticket.copy(epoch=3)))
        assertNull(applyModelFeedbackReceipt(rows,captured,receipt.copy(messageRef="other-ref"),identity,ticket))
        assertNull(applyModelFeedbackReceipt(rows,captured,receipt.copy(rating=-1),identity,ticket))
        assertNull(captureModelFeedback(listOf(target,other.copy(messageId="model")),target,identity,ticket,1))
        assertNull(captureModelFeedback(listOf(target,other.copy(messageRef="ref")),target,identity,ticket,1))
        assertNull(captureModelFeedback(listOf(event),event,identity,ticket,1))
    }
}
