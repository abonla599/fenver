package xyz.fenever.assistant.nativeapp

/** Noncredential mount scope for reminder settings; storage remains the existing
 * user-owned on-device file. No implicit account selection. */
internal class ReminderPageAuthority(private val identity: RenewalIdentity) {
    private var mounted = true
    fun current(active: RenewalIdentity, storedOwner: String?): Boolean =
        mounted && identity.owner.isNotBlank() && identity.server.isNotBlank() && identity == active && storedOwner == identity.owner
    fun dispose() { mounted = false }
}

/** Exact permission can disappear between the check and the actual scheduling call.
 * Only a permission race falls back to the ordinary inexact alarm. */
internal fun scheduleReminderAlarm(exact: Boolean, setExact: () -> Unit,
                                   setInexact: () -> Unit): Boolean {
    if (exact) {
        try {
            setExact()
            return true
        } catch (_: SecurityException) {
            // Exact authorization changed; inexact remains user-authorized.
        } catch (_: Exception) {
            return false
        }
    }
    return try { setInexact(); true } catch (_: Exception) { false }
}

internal fun reminderNotificationAllowed(runtimeGranted: Boolean, managerEnabled: Boolean,
                                         channelEnabled: Boolean): Boolean =
    runtimeGranted && managerEnabled && channelEnabled
