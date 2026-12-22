# Fenver shared business core – metadata pilot

Independent Kotlin Multiplatform source pilot; not included in the current Android Gradle root,
and not yet linked into the iOS prototype. The first actual shared behavior is message
metadata identity matching: the original Android implementation is the canonical source and the
KMP module compiles that same file (no duplicate implementation). Only an explicit source allowlist is
included. The original Android tests and eight portable bridge cases must execute.

Android currently uses Kotlin 1.9.24 and Compose Compiler 1.5.14. Do not force it to upgrade as part
of this pilot. The independent KMP build uses Kotlin 2.2.21 with Xcode 26.0 / Apple Silicon and a
compatible Gradle version (e.g. Gradle 8.10, JDK 17). If the macOS runner has a different Xcode major
or minor, explicitly review compatibility before changing the KMP pin. Do not bypass the check.

JVM phase:
```sh
gradle -p mobile-shared --no-daemon jvmTest
```

macOS Apple Silicon phase, unsigned simulator/unit tests and frameworks:
```sh
test "$(uname -s)" = Darwin && test "$(uname -m)" = arm64 && \
  xcodebuild -version | head -n1 | grep -Eq '^Xcode 26\.0(\.[0-9]+)?$' || exit 1
gradle -p mobile-shared --no-daemon iosSimulatorArm64Test \
  linkDebugFrameworkIosSimulatorArm64 linkReleaseFrameworkIosArm64 \
  assembleFenverSharedReleaseXCFramework
```

The native SwiftUI app does not link this library until those builds pass. Neither the bridge nor
the tests access accounts/credentials, persistence, or any network. No signing or production
deployment is involved.

Compatibility references:
- https://kotlinlang.org/docs/multiplatform/multiplatform-compatibility-guide.html
- https://kotlinlang.org/docs/gradle-configure-project.html

### Future local model package policy (no inference or downloads)

`LocalModelPolicy.kt` is an independent pure-common compatibility/routing
contract, **not a wired mobile model feature**. Existing Android/iOS chat
continues to use the server; no model is shipped or trained. GGUF/safetensors
are candidate data formats, not a claim that this pilot has a loader. Only a
trusted platform verifier can attest an authenticated signed descriptor and hash
the exact immutable artifact; signature/digest IO, publisher trust policy,
archive/path validation and native runtime are intentionally absent. Never
deserialize `PackageVerification` booleans from a package manifest. The
platform must reject executable/library/script entries and unsupported operators
even if signed and pin/revalidate the byte handle immediately before inference.
The format/runtime versions represent an installed compatible runtime, not
downloadable executable code.

- Cloud is preferred online; an offline request may use a compatible verified
  local model only after explicit local opt-in. Private-only never permits cloud,
  including online or unavailable local model. Choose once per user request and
  retain that decision: a runtime/network failure is not permission to reroute
  existing input. No silent cloud fallback.
- `minimumFreeStorageBytes` is runtime/storage headroom after installation;
  a future download manager must also check staging + package size + old
  package retention capacity, validate in isolation, and commit active package
  selection atomically. The pure selection reducer rejects partial, failed,
  incompatible or untrusted candidate and retains previous record; every later
  use rechecks compatibility. No disk state is changed here.
- Device/runtime capabilities and observed bytes must come from platform checks,
  not untrusted package or UI claims. Android and iOS will have separate secure
  adapters; only pure descriptor/route/rejection policy belongs in common code.
  No provider credentials, conversation payloads, URLs, tools or automatic
  actions enter the model policy.

`LocalModelPolicyCases.kt` exercises the same contract from commonTest and
a standalone JVM harness (no native toolchain required); the Gradle KMP target
or iOS device still needs its own build/runtime verification.
