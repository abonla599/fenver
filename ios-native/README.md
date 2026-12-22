# Fenver iOS

Status: independent source prototype, not a released or signed iOS app.

## Scope and relationship to Android

This client is a parallel development track. Android Kotlin/Jetpack Compose remains the existing
client; the Android MVVM migration is a separate branch. Both clients will keep the same backend
protocols and account boundaries. The iOS prototype uses SwiftUI with view state and a presentation
model, so native navigation, keyboard, gestures, VoiceOver, and lifecycle can follow platform
conventions.

The first prototype is intentionally offline. It uses sample conversations and recommendations
rather than real account, model, microphone, or upload requests. Unimplemented integrations must be
labelled; sample replies are not actual AI output.

## Shared business core (planned, not yet integrated)

- Define portable session scope, message metadata, event contracts, and pure state transitions.
- Move verified portable Kotlin business logic into a Kotlin Multiplatform common module gradually,
  with Android JVM and iOS simulator/device targets.
- Keep platform APIs in adapters: secure storage (Android Keystore / iOS Keychain), network and
  streaming transport, notifications, permissions, file selection, media recognition, lifecycle.
- Preserve current Android/server contracts, account isolation, retry/cancel and approval safety.
  Do not migrate live credentials or duplicate production history into a new database.
- Integrate the shared module with each app only after deterministic tests and native builds pass.
  Choose Kotlin/Gradle/Xcode compatibility deliberately instead of upgrading the Android toolchain
  together with the first iOS prototype.

## Development milestones

1. Offline iOS shell: native home/chat presentation, local deck motion, composer, conversation list,
   model selector, clear offline state. Unsigned simulator build and accessibility smoke tests.
2. Session history read and authentication adapters against an isolated fake backend with matching
   protocol, Keychain ownership, cancellation, delayed response and account-switch tests.
3. Real streaming semantics in a mock, then user-authorized service integration; history, stop,
   resume, quote/reaction, and paid-request controls.
4. Feature parity: attachments, voice, notifications, memory, tasks/approval, calendar and settings,
   accounting for differences in iOS capabilities and platform policies.
5. Signed hardware testing and distribution only after approval and provisioning.

## Build and verify

Use macOS and Xcode with an installed iOS Simulator SDK. The isolated simulator workflow builds
without code signing. A simulator app is not an installable iPhone IPA. Installing on a physical
iPhone or publishing requires the appropriate Apple signing/provisioning and explicit authorization.
Windows or Linux can edit and review source, but cannot run Apple's iOS Simulator.

The offline prototype does not contact the production backend. Any later integration must use
mock fixtures first and retain the backend's authorization checks.

Documentation:
- [Kotlin Multiplatform: share code with native UI](https://kotlinlang.org/docs/multiplatform/kmp-overview.html)
- [Apple: running apps on simulator or device](https://developer.apple.com/documentation/Xcode/running-your-app-on-simulated-or-physical-devices)
