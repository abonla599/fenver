# v0.43 actual synthetic Kotlin ↔ ASGI integration

**Not phone/OS acceptance.** No accessibility service/permission or actual screen acquisition is registered or used. User accounts, nodes, private question, provider route and response are synthetic only. `fixture_server.py` starts the project's real ASGI app/lifespan and actual authentication, device-context and `/v1/chat` handlers against a fresh temporary data root. A fake SDK provider is injected at `build_client`; it cannot use an external model. Existing egress gate denies all non-loopback networking and is self-tested. Access logging is off; canaries are checked on disk and server logs. All fixture auth tokens are ephemeral and never printed, saved as evidence or committed.

The Kotlin driver compiles the **unchanged production** `DeviceContextPayload`, `MiniJson`, `DeviceContextConsent`, `DeviceContextApi`, `PrivateDeviceQuestionApi`, `DeviceContextPrivateFlow`, `TaskWriteTransport` and `RenewalCoordinator`. The exact `MessageScope` class is extracted verbatim from production `Api.kt`, with a fail-on-access test-only `Prefs` stub (no Android runtime). Test supplies explicit synthetic scope predicates. The actual network request is sent by production OkHttp transport with expected-owner header, nonredirect/nonretry and response-boundary guards. The narrow harness glue mirrors the production private `Api.kt` adapters; that Android facade and persistent preferences still require normal Android CI/device verification.

Run against the current 0.43 candidate on the v0.42.0 formal base. The earlier prototype had a synthetic loopback result, but it is not evidence for this integration. `run_all.py` checks every compiled Android source file against the explicit clean Git tree of the backend source. Both processes use the same localhost namespace, bounded timeouts and temporary cleanup. No provider secrets or signing materials are required.

Prerequisites: Python environment with the ordinary repository backend CI dependencies, installed Java compiler (or JDK compiler module), and local trusted Maven jars at the exact versions listed in `run_kotlin.py`: Kotlin compiler/stdlib 1.9.24, coroutines 1.8.1, serialization 1.6.3, OkHttp 4.12.0, Okio 3.6.0, their compiler dependencies. No dependency downloads by the runner. Use the project's CI-compatible Python environment; `PYTHONPATH` may point at test dependency directory. Do not run with optimized Python (`-O`).

```sh
CI=true PYTHONPATH=/path/to/backend-test-dependencies \
  python tools/v043-private-context-loopback/run_all.py \
    --backend-repo /path/to/clean-candidate-checkout \
    --tree <exact-candidate-git-tree> \
    --kotlin-deps /path/to/pinned-kotlin-jars \
    --result /tmp/fenver-synthetic-evidence.json
```

The actual test checks default-off, no raw read for unsupported/secure/unknown window or missing binding, exactly one explicit metadata-only provider bind (selected id/model only) before a one-shot synthetic button can create a redacted immutable preview, explicit confirmation and one bound upload, then one separate explicit text question via private sync. The fake provider sees the permitted synthetic screen canary and not the password/editable canaries, no tools/history, exact selected route with zero retries. The ordinary session before and after is equal, model/build/usage counters each exactly one, history/tool counters zero, local re-send blocked; one deliberately adversarial test-only remote replay of the exact ref returns 404 and does not invoke the model again. The egress guard block count of one is the explicit self-test, not external traffic. Optional output evidence outside the repository contains only verified synthetic counters, provenance and booleans—no raw window contents, tokens, context refs, or answer text.

Provider configuration-change/replacement/foreign-owner/malformed/disabled/expired negatives are tested separately against the backend ASGI suite. This fixture's positive path and actual consumed-ref negative complement those tests; it is not a second implementation of production endpoint logic. Physical OS capture, secure-window trust, Android actual UI, installs, signing and production deployment remain outside this test and are not established by its pass.
