package xyz.fenever.assistant.shared

import kotlin.test.Test

class LocalModelPolicyTest {
    @Test fun prefersCloudWhenOnline() = LocalModelPolicyCases.prefersCloudWhenOnline()
    @Test fun offlineRequiresOptInAndVerifiedModel() = LocalModelPolicyCases.offlineRequiresOptInAndVerifiedModel()
    @Test fun privateNeverCloud() = LocalModelPolicyCases.privateNeverCloud()
    @Test fun rejectsUntrustedManifestAndAlteredMetadata() = LocalModelPolicyCases.rejectsUntrustedManifestAndAlteredMetadata()
    @Test fun rejectsDigestSizeAndExecutablePackage() = LocalModelPolicyCases.rejectsDigestSizeAndExecutablePackage()
    @Test fun rejectsRuntimeFormatAndCapacity() = LocalModelPolicyCases.rejectsRuntimeFormatAndCapacity()
    @Test fun rejectsMissingTaskCapabilityAndUnknownTask() = LocalModelPolicyCases.rejectsMissingTaskCapabilityAndUnknownTask()
    @Test fun failedUpdateRetainsPreviousAndChecksAgainBeforeUse() = LocalModelPolicyCases.failedUpdateRetainsPreviousAndChecksAgainBeforeUse()
}
