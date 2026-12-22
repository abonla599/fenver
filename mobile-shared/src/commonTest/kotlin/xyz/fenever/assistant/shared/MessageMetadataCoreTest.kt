package xyz.fenever.assistant.shared

import kotlin.test.Test

class MessageMetadataCoreTest {
    @Test fun uniqueAndKnownRefs() = MetadataContractCases.uniqueAndKnownRefs()
    @Test fun unknownTwinsStayUnavailable() = MetadataContractCases.unknownTwinsStayUnavailable()
    @Test fun oneConfirmedTwinDisambiguatesRemaining() = MetadataContractCases.oneConfirmedTwinDisambiguatesRemaining()
    @Test fun legacyIdsDisambiguate() = MetadataContractCases.legacyIdsDisambiguate()
    @Test fun rejectReorderedOrDuplicateOrMissingConfirmed() = MetadataContractCases.rejectReorderedOrDuplicateOrMissingConfirmed()
    @Test fun legacyServerWithoutRefs() = MetadataContractCases.legacyServerWithoutRefs()
    @Test fun mismatchRejectsAllActions() = MetadataContractCases.mismatchRejectsAllActions()
    @Test fun emptySnapshotIsAcceptedButHasNoActions() = MetadataContractCases.emptySnapshotIsAcceptedButHasNoActions()
}
