package xyz.fenever.assistant.nativeapp.ui
import org.junit.Assert.*
import org.junit.Test
class RecoveredModelProviderAuthorityTest {
    private val origin=ProviderScopeKey("owner", "https://one.invalid", 2, true)
    @Test fun exactRoleLatestAndInvalidation() {
        val a=ModelRecordAuthority(origin)
        val old=a.begin(origin)!!; val latest=a.begin(origin)!!
        assertFalse(a.publish(old,origin)); assertTrue(a.publish(latest,origin)); assertTrue(a.provenFor(origin))
        val role=origin.copy(admin=false); assertFalse(a.provenFor(role))
        assertNull(a.begin(origin.copy(generation=3))); assertNull(a.begin(origin.copy(server="other")))
        val t=a.begin(role)!!; a.invalidate(); assertFalse(a.publish(t,role))
        val fresh=a.begin(role)!!; assertTrue(a.publish(fresh,role)); a.dispose(); assertFalse(a.provenFor(role))
    }
    @Test fun formRevisionAndSaveReservation() {
        val f=ProviderFormIntents(); val a=f.beginTest()!!; val b=f.beginTest()!!
        assertFalse(f.currentResult(a)); assertTrue(f.currentResult(b)); f.changed(); assertFalse(f.currentResult(b))
        val s=f.beginSave()!!; assertNull(f.beginSave()); f.changed(); assertFalse(f.currentSave(s)); assertNull(f.beginSave())
        f.finishSave(s); val next=f.beginSave()!!; assertTrue(f.currentSave(next)); f.dispose(); assertFalse(f.currentSave(next))
    }
}
