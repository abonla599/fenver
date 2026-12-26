"""An accepted local queue claim can be restored only with proof no HTTP exchange started."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
HOST = (NATIVE / "ui/ChatUi.kt").read_text()
SLOT = (NATIVE / "ui/RelayDispatchSlot.kt").read_text()
VIEW = (NATIVE / "ui/RelayQueueViewModel.kt").read_text()
WIRE = (NATIVE / "ScopedStreamTransport.kt").read_text()
API = (NATIVE / "Api.kt").read_text()


def test_exact_claim_owns_sealable_wire_boundary():
    assert "val requestAttempt = StreamRequestAttempt()" in SLOT
    assert "active !== dispatch || !accepted || !dispatch.requestAttempt.sealUnsent()" in SLOT
    assert "if (!dispatch.restoreAcceptedBeforeNetwork(claim)) return false" in VIEW
    assert "queue.retain(claim.origin.key, claim.item)" in VIEW
    assert ".tag(StreamRequestAttempt::class.java, attempt)" in WIRE
    assert ".addNetworkInterceptor" in WIRE
    assert WIRE.index("!attempt.enterNetwork()") < WIRE.index("chain.proceed(chain.request())")
    assert "retryOnConnectionFailure(false)" in WIRE
    assert "streamTransport.open(payload, lastEventId, scope.server, scope.token, requestAttempt, scope::current)" in API


def test_recover_only_known_unsent_after_stream_collection_ends():
    stream = HOST.split("fun streamInto(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "requestAttempt = queuedDispatch?.requestAttempt" in stream
    assert stream.index("sawServerFrame = true") > stream.index(").collect { ev ->")
    assert "needHistory && !sawServerFrame && queuedDispatch != null &&" in stream
    assert "sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)" in stream
    assert "if (retainedBeforeNetwork && mine())" in stream
    assert "row.localId == localUserRowId || row.localId == transientFailureRowId" in stream
    assert "needHistory && !retainedBeforeNetwork && mine()" in stream
    assert stream.index("relayQueueVm.restoreBeforeNetwork(queuedDispatch)") < stream.index("outgoingPreflight.releaseAfterLegacyReconciliation(operation)")
    assert "normal = suggestionHistoryReady && thisTurnInHistory" in stream
    assert "relayDispatch.finish(queuedDispatch)" in stream
