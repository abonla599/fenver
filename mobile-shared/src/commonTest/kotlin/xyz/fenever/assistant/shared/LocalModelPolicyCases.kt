package xyz.fenever.assistant.shared

internal object LocalModelPolicyCases {
    private val digest = "a".repeat(64)
    private val text = setOf(ModelCapability.TEXT_GENERATION)
    private val caps = text + ModelCapability.SUMMARIZATION
    private val packageA = ModelPackage("sample-small", "1.0", 1, ModelArtifactKind.MODEL_DATA,
        ModelFormat.GGUF, 3, "builtin-runtime", 2, digest, 100, 200, 40, caps)
    private val runtime = RuntimeProfile("builtin-runtime", 2, mapOf(ModelFormat.GGUF to setOf(3)), caps)
    private val capacity = DeviceCapacity(200, 40)
    private fun verified(p: ModelPackage = packageA) = LocalPackageCandidate(p,
        PackageVerification(p, true, p.sha256, p.sizeBytes, true))
    private val installed = verified()
    private val cloud = ModelRoutePolicy()
    private val optedIn = cloud.copy(localOptIn = true)
    private val privateOnly = ModelRoutePolicy(ModelRoutePreference.LOCAL_PRIVATE_ONLY, true)
    private fun choose(policy: ModelRoutePolicy, online: Boolean,
                       candidate: LocalPackageCandidate? = installed,
                       profile: RuntimeProfile? = runtime,
                       size: DeviceCapacity = capacity,
                       required: Set<ModelCapability> = text) =
        ModelRouter.choose(policy, online, candidate, profile, size, required)
    private fun reject(candidate: LocalPackageCandidate,
                       why: LocalModelRejection,
                       profile: RuntimeProfile? = runtime,
                       size: DeviceCapacity = capacity,
                       required: Set<ModelCapability> = text) {
        check(LocalModelCompatibility.rejection(candidate, profile, size, required) == why)
        check(choose(privateOnly, true, candidate, profile, size, required) ==
            ModelRoute.Unavailable(ModelUnavailableReason.PACKAGE_INCOMPATIBLE, why))
    }

    fun prefersCloudWhenOnline() {
        check(choose(cloud, true, null) == ModelRoute.Cloud)
        check(choose(optedIn, true) == ModelRoute.Cloud)
    }

    fun offlineRequiresOptInAndVerifiedModel() {
        check(choose(cloud, false) == ModelRoute.Unavailable(ModelUnavailableReason.LOCAL_NOT_ENABLED))
        check(choose(optedIn, false, null) == ModelRoute.Unavailable(ModelUnavailableReason.NO_VERIFIED_PACKAGE))
        check(choose(optedIn, false) == ModelRoute.Local(packageA.id, packageA.version, digest))
    }

    fun privateNeverCloud() {
        check(choose(privateOnly, true) is ModelRoute.Local)
        check(choose(privateOnly, false) is ModelRoute.Local)
        check(choose(privateOnly, true, null) == ModelRoute.Unavailable(ModelUnavailableReason.NO_VERIFIED_PACKAGE))
        check(choose(privateOnly.copy(localOptIn = false), true) ==
            ModelRoute.Unavailable(ModelUnavailableReason.LOCAL_NOT_ENABLED))
    }

    fun rejectsUntrustedManifestAndAlteredMetadata() {
        reject(installed.copy(verification = installed.verification.copy(manifestSignatureTrusted = false)),
            LocalModelRejection.UNTRUSTED_MANIFEST)
        reject(installed.copy(descriptor = packageA.copy(minimumRamBytes = 100)),
            LocalModelRejection.UNTRUSTED_MANIFEST)
        reject(verified(packageA.copy(manifestSchema = 99)), LocalModelRejection.UNSUPPORTED_MANIFEST)
        reject(verified(packageA.copy(sha256 = "fake")), LocalModelRejection.INVALID_DESCRIPTOR)
    }

    fun rejectsDigestSizeAndExecutablePackage() {
        reject(installed.copy(verification = installed.verification.copy(observedSha256 = "b".repeat(64))),
            LocalModelRejection.DIGEST_OR_SIZE_MISMATCH)
        reject(installed.copy(verification = installed.verification.copy(observedSizeBytes = 99)),
            LocalModelRejection.DIGEST_OR_SIZE_MISMATCH)
        reject(verified(packageA.copy(artifactKind = ModelArtifactKind.EXECUTABLE_CODE)),
            LocalModelRejection.EXECUTABLE_ARTIFACT)
        reject(installed.copy(verification = installed.verification.copy(inspectedDataOnly = false)),
            LocalModelRejection.EXECUTABLE_ARTIFACT)
    }

    fun rejectsRuntimeFormatAndCapacity() {
        reject(installed, LocalModelRejection.RUNTIME_UNAVAILABLE, profile = null)
        reject(installed, LocalModelRejection.RUNTIME_UNAVAILABLE, profile = runtime.copy(version = 1))
        reject(installed, LocalModelRejection.RUNTIME_UNAVAILABLE, profile = runtime.copy(id = "other"))
        reject(installed, LocalModelRejection.UNSUPPORTED_FORMAT, profile = runtime.copy(supportedFormats = emptyMap()))
        reject(verified(packageA.copy(formatVersion = 4)), LocalModelRejection.UNSUPPORTED_FORMAT)
        reject(installed, LocalModelRejection.INSUFFICIENT_CAPACITY, size = capacity.copy(availableRamBytes = 199))
        reject(installed, LocalModelRejection.INSUFFICIENT_CAPACITY, size = capacity.copy(freeStorageBytes = 39))
    }

    fun rejectsMissingTaskCapabilityAndUnknownTask() {
        reject(installed, LocalModelRejection.UNSUPPORTED_CAPABILITY, required = setOf(ModelCapability.VISION))
        reject(installed, LocalModelRejection.UNSUPPORTED_CAPABILITY,
            profile = runtime.copy(capabilities = text), required = caps)
        reject(installed, LocalModelRejection.UNSUPPORTED_CAPABILITY, required = emptySet())
    }

    fun failedUpdateRetainsPreviousAndChecksAgainBeforeUse() {
        val state = ModelPackageSelection(installed)
        val next = verified(packageA.copy(version = "2.0", sha256 = "b".repeat(64)))
        val partial = next.copy(verification = next.verification.copy(observedSizeBytes = 1))
        check(state.checkedReplacement(null, runtime, capacity, text) === state)
        check(state.checkedReplacement(partial, runtime, capacity, text) === state)
        check(state.checkedReplacement(next, runtime, capacity.copy(availableRamBytes = 1), text) === state)
        val updated = state.checkedReplacement(next, runtime, capacity, text)
        check(updated.active == next && state.active == installed)
        check(choose(privateOnly, false, updated.active) == ModelRoute.Local(packageA.id, "2.0", "b".repeat(64)))
        check(choose(privateOnly, true, state.active, profile = null) ==
            ModelRoute.Unavailable(ModelUnavailableReason.PACKAGE_INCOMPATIBLE, LocalModelRejection.RUNTIME_UNAVAILABLE))
    }
}
