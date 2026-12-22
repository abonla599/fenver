package xyz.fenever.assistant.shared

/** Future data-only package contract, not an installed model/runtime feature.
 * Platform verification must authenticate the manifest and independently hash
 * all artifact bytes. This pure policy never declares a signature or a file
 * valid by inspecting a URL/name, and never fetches or executes anything. */
enum class ModelFormat { GGUF, SAFETENSORS }
enum class ModelArtifactKind { MODEL_DATA, EXECUTABLE_CODE }
enum class ModelCapability { TEXT_GENERATION, SUMMARIZATION, EMBEDDINGS, VISION }

data class ModelPackage(
    val id: String,
    val version: String,
    val manifestSchema: Int,
    val artifactKind: ModelArtifactKind,
    val format: ModelFormat,
    val formatVersion: Int,
    val runtimeId: String,
    val minimumRuntimeVersion: Int,
    val sha256: String,
    val sizeBytes: Long,
    val minimumRamBytes: Long,
    val minimumFreeStorageBytes: Long,
    val capabilities: Set<ModelCapability>,
)

/** Result from a trusted PLATFORM verifier, never deserialize these flags from
 * a remote manifest. The signed descriptor must match exactly, including its
 * digest, format, runtime, capabilities and resource requirements.
 * The platform must bind this observation to the exact immutable artifact
 * reopened for inference (revalidate or pin the handle; no TOCTOU gap).
 * No signature implementation, file IO or verifier is supplied by this pilot. */
data class PackageVerification(
    val authenticatedDescriptor: ModelPackage,
    val manifestSignatureTrusted: Boolean,
    val observedSha256: String,
    val observedSizeBytes: Long,
    val inspectedDataOnly: Boolean,
)

data class LocalPackageCandidate(val descriptor: ModelPackage, val verification: PackageVerification)

data class RuntimeProfile(
    val id: String,
    val version: Int,
    /** Discrete model-format versions actually supported by this installed runtime. */
    val supportedFormats: Map<ModelFormat, Set<Int>>,
    val capabilities: Set<ModelCapability>,
)

data class DeviceCapacity(val availableRamBytes: Long, val freeStorageBytes: Long)

enum class LocalModelRejection {
    UNSUPPORTED_MANIFEST, INVALID_DESCRIPTOR, EXECUTABLE_ARTIFACT,
    UNTRUSTED_MANIFEST, DIGEST_OR_SIZE_MISMATCH, RUNTIME_UNAVAILABLE,
    UNSUPPORTED_FORMAT, INSUFFICIENT_CAPACITY, UNSUPPORTED_CAPABILITY,
}

object LocalModelCompatibility {
    const val SUPPORTED_MANIFEST_SCHEMA = 1
    private val sha256 = Regex("[0-9a-f]{64}")
    private val identifier = Regex("[A-Za-z0-9._-]{1,128}")

    /** null means eligible under these inputs, NOT a guarantee inference will succeed. */
    fun rejection(
        candidate: LocalPackageCandidate,
        runtime: RuntimeProfile?,
        capacity: DeviceCapacity,
        required: Set<ModelCapability>,
    ): LocalModelRejection? {
        val p = candidate.descriptor
        val proof = candidate.verification
        if (p.manifestSchema != SUPPORTED_MANIFEST_SCHEMA)
            return LocalModelRejection.UNSUPPORTED_MANIFEST
        if (!identifier.matches(p.id) || !identifier.matches(p.version) ||
            !identifier.matches(p.runtimeId) || !sha256.matches(p.sha256) ||
            p.sizeBytes <= 0 || p.minimumRamBytes <= 0 || p.minimumFreeStorageBytes < 0 ||
            p.formatVersion <= 0 || p.minimumRuntimeVersion <= 0 || p.capabilities.isEmpty())
            return LocalModelRejection.INVALID_DESCRIPTOR
        if (p.artifactKind != ModelArtifactKind.MODEL_DATA || !proof.inspectedDataOnly)
            return LocalModelRejection.EXECUTABLE_ARTIFACT
        if (!proof.manifestSignatureTrusted || proof.authenticatedDescriptor != p)
            return LocalModelRejection.UNTRUSTED_MANIFEST
        if (proof.observedSha256 != p.sha256 || proof.observedSizeBytes != p.sizeBytes)
            return LocalModelRejection.DIGEST_OR_SIZE_MISMATCH
        if (runtime == null || runtime.id != p.runtimeId ||
            runtime.version < p.minimumRuntimeVersion)
            return LocalModelRejection.RUNTIME_UNAVAILABLE
        if (p.formatVersion !in runtime.supportedFormats[p.format].orEmpty())
            return LocalModelRejection.UNSUPPORTED_FORMAT
        if (capacity.availableRamBytes < p.minimumRamBytes ||
            capacity.freeStorageBytes < p.minimumFreeStorageBytes)
            return LocalModelRejection.INSUFFICIENT_CAPACITY
        if (required.isEmpty() || !p.capabilities.containsAll(required) ||
            !runtime.capabilities.containsAll(required))
            return LocalModelRejection.UNSUPPORTED_CAPABILITY
        return null
    }
}

enum class ModelRoutePreference { CLOUD_DEFAULT, LOCAL_PRIVATE_ONLY }

data class ModelRoutePolicy(
    val preference: ModelRoutePreference = ModelRoutePreference.CLOUD_DEFAULT,
    val localOptIn: Boolean = false,
)

enum class ModelUnavailableReason { LOCAL_NOT_ENABLED, NO_VERIFIED_PACKAGE, PACKAGE_INCOMPATIBLE }

sealed interface ModelRoute {
    data object Cloud : ModelRoute
    data class Local(val packageId: String, val version: String, val sha256: String) : ModelRoute
    data class Unavailable(
        val reason: ModelUnavailableReason,
        val detail: LocalModelRejection? = null,
    ) : ModelRoute
}

object ModelRouter {
    /** Route before any data is sent. "online" is a platform signal, not a
     * permission to send private-only work. Cloud availability/capability is
     * still checked by the existing backend on the cloud path. */
    fun choose(
        policy: ModelRoutePolicy,
        online: Boolean,
        installed: LocalPackageCandidate?,
        runtime: RuntimeProfile?,
        capacity: DeviceCapacity,
        required: Set<ModelCapability>,
    ): ModelRoute {
        if (policy.preference == ModelRoutePreference.CLOUD_DEFAULT && online)
            return ModelRoute.Cloud
        if (!policy.localOptIn) return ModelRoute.Unavailable(ModelUnavailableReason.LOCAL_NOT_ENABLED)
        if (installed == null) return ModelRoute.Unavailable(ModelUnavailableReason.NO_VERIFIED_PACKAGE)
        val rejection = LocalModelCompatibility.rejection(installed, runtime, capacity, required)
        if (rejection != null)
            return ModelRoute.Unavailable(ModelUnavailableReason.PACKAGE_INCOMPATIBLE, rejection)
        return ModelRoute.Local(installed.descriptor.id, installed.descriptor.version, installed.descriptor.sha256)
    }
}

/** Candidate verification is done externally in a staging location; only a
 * completely verified compatible candidate can replace the selected record.
 * Failure/partial download/cancellation leaves the previous selection untouched
 * (it is still rechecked by ModelRouter on every use). Actual atomic file/metadata
 * switching, recovery and artifact deletion are platform repository concerns. */
data class ModelPackageSelection(val active: LocalPackageCandidate? = null) {
    fun checkedReplacement(
        candidate: LocalPackageCandidate?,
        runtime: RuntimeProfile?,
        capacity: DeviceCapacity,
        required: Set<ModelCapability>,
    ): ModelPackageSelection =
        if (candidate != null &&
            LocalModelCompatibility.rejection(candidate, runtime, capacity, required) == null)
            ModelPackageSelection(candidate)
        else this
}
