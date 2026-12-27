package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.HistoryRevision
import xyz.fenever.assistant.nativeapp.SessionDetail

/** One long-press lease, tied to the actual row and selected account/session.
 * Identity comparison uses this exact object to retire late eligibility reads. */
internal class AnswerReplacementMenuLease(val route: TurnScope, val localId: Long, val ref: String,
                                         val menuToken: Any, val edit: Boolean = false)
internal class AnsweredReplacementOffer(val lease: AnswerReplacementMenuLease,
                                       val grant: HistoryRevision.Replacement,
                                       val before: SessionDetail,
                                       val snapshot: List<UiMsg>)


// The menu may close while the user makes this separate policy decision.
// Keep the exact captured offer, row and draft; no transport/grant yet.
internal class CurrentChatConsentRequest(val offer: AnsweredReplacementOffer, val ref: String,
                                        val stillHere: () -> Boolean, val editedContent: String?)
