# Fenver shared business core – metadata pilot

Independent Kotlin Multiplatform source pilot; not included in the current Android Gradle root,
and not yet linked into the iOS prototype. The first actual shared behavior is message
metadata identity matching: the original Android implementation is the canonical source and the
KMP module compiles that same file (no duplicate implementation). Only a two-file allowlist is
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
