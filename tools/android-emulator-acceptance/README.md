# v0.42 signed synthetic-emulator acceptance (not physical-phone acceptance)

Workflow branch `qa/v042-signed-emulator` automatically runs when these files change. Its only artifacts are ephemeral UI evidence. No app source, signing keys, main/tag/releases, or live servers are touched. It uses existing public/internal GitHub Actions artifacts with a repository read-only Actions token; the committed exact old/new run IDs, archive digests, package/version, APK digest/size and single original v2 certificate must all match before installation. Neither APK is rebuilt, altered or re-signed.

One disposable AOSP API30 x86_64 emulator (1080×2160, 440 dpi) starts with non-disabled animations. The rootable lab system image accepts an ephemeral CA solely for `https://10.0.2.2:8443`; the installed app's UID firewall restricts IPv4 to that address/port and denies IPv6 before first launch. Local HTTPS fixture has only synthetic identity, model and immutable two-message history; it never calls the network, performs generation, or contacts a user. A separate mock recognition service does not access the mic or return text. The old package is seeded once with synthetic legacy account prefs, must independently migrate the token into protected app storage, and must fetch/show synthetic history. The new package is installed with `adb install -r`, never cleared/reseeded, and must retain UID, original install time, selected user/session and authenticated history fetch. This proves an isolated real upgrade of these exact signed bytes, not compatibility with all actual device histories or the live service.

Additional observations: held recording panel stays low with existing conversation visible; release exits; actual upward swipe from greeting exposes a catalogue CTA; actual downward swipe collapses without tapping X or Back; IME visibly opens while title remains and collapses without a hidden send. Each uses actual accessibility state and screenshot (not a fabricated successful marker); unknown observations fail the test. No live chat requests allowed. `emulator-frames-advisory.txt` is raw emulator-only diagnostic, **not** smoothness/FPS evidence for a phone. Device-level D01–D15/P01–P09, true mic/recognition, OEM keyboard/gesture navigation, live server/backups, release/watchdog acceptance and real user data retention remain separate gates.

`result.json`, signed provenance, synthetic UI XML/screenshots, and sanitized request path/authorization booleans are the only evidence, plus emulator and crash diagnostics. Generated private CA/key, synthetic preference file, fixture JKS and APKs reside in runner temp and are not uploaded. A failure stops acceptance; do not fill in results from assumptions.


The emulator is launched with the official `-writable-system` option and uses
bounded `adb root` plus direct `adb remount` before installing the ephemeral CA.
A platform-explicit remount reboot requirement triggers a bounded reconnect
and proof of a different kernel boot ID; arbitrary remount failures stop the
fixture. A successful direct remount does **not** alone establish trust: the
CA may not overwrite another root, must read back with identical SHA-256,
root:root ownership, mode 644 and the existing system certificate SELinux
context. This happens before installing either signed app; no unnecessary
reboot is required after a verified write because each fresh app process
still must actually complete HTTPS requests to the isolated fixture.
Signed bytes, UID-based network rules and the real upgrade assertions remain
unchanged; no TLS verification bypass or user trust configuration is used.

## Separate partial OS-only fallback

The branch-only `qa/v042-install-only` workflow is independent from the
full TLS/UI acceptance. It is warranted after the API30 hosted emulator
repeatedly vanished during writable-system reboot. It uses exactly the same
pinned official artifacts and signing certificate, but does **not** remount or
reboot Android, provision a CA, install a recognizer, launch Fenver, or
authenticate. It fails closed unless the sole disposable emulator is rootable
and both IPv4 and IPv6 OUTPUT chains begin with a global non-loopback DROP.
It verifies this before either install and after both installs. It checks
stopped package state, instantaneous process list and Activity Manager start
events. A synthetic file alone is placed in the app-private sandbox with
matching UID/GID/SELinux context, then actual `adb install -r` must preserve
the UID, first-install time, file bytes and permissions while advancing code
76 to 77. This is partial OS install and file-retention evidence only; no
app migration, conversation retention, TLS, UI, performance, physical phone,
or production gate is satisfied by it. Host tests are not device evidence.
