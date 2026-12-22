# P0.1 guardian recovery: deferred phase-aware work

The guardian presently uses age as a liveness heuristic. The new narrow guard rejects unreadable, malformed or future-dated marker values and does not write logs during `-DryRun`. This does **not** make the existing stale/absent marker heuristic safe. In particular, `Stop-AfterFailure` intentionally leaves the watchdog disabled after a package move, but an expired scalar marker cannot distinguish that case from a failed attempt before moving the old live package. The current marker is written after disable; a monitor can race that interval or a failed marker write. The total swap-duration assertion runs only at checkpoints and cannot interrupt a blocked call. These are known residuals, not accepted P0 evidence.

## Proposed protocol (requires Windows rehearsal before implementation/release)

- Use a shared, project-scoped interprocess exclusion mechanism between swap and guardian; acquisition and marker publication must precede disabling the guard. Deny a second swap while ownership is live. A failed preparation must leave the old package and guard untouched.
- Persist a versioned, atomically replaced state record with swap ID, owner identity, phase, old/new build identity and validated backup path. Treat unknown, corrupt or unsupported states as no-action plus an explicit diagnostic; retain evidence. Never infer successful acceptance from elapsed time.
- Persist a phase transition **before** moving the live package. For ambiguous intervals (crash before the next state write), recovery must inspect actual disk/process/build state and refuse automatic re-arm unless the candidate is proven safe. Heartbeats or age alone cannot decide that.
- Before the rename: after proving the original package and process are intact or after safely restarting it, validate the original build and read back watchdog enable. After the rename and before acceptance: preserve package/snapshot and stop for explicit recovery rather than auto-protect an unverified package. After acceptance: verify the actual expected build/marker and read back guard state before clearing durable state. A failed read must not turn into success.
- Design a bounded external supervisor or bounded operation wrapper to address a call that never returns. Avoid force-killing a possibly half-complete rename: first report durable state, then obtain proof or leave manual recovery instructions. A timeout at an in-process checkpoint is not a hard watchdog.
- Preserve legacy marker compatibility only as **unknown** during migration when the phase cannot be proven. An absent marker must not be relied on until the pre-disable ownership race has been eliminated.

## Acceptance matrix

Run against a disposable Windows environment (Windows PowerShell 5.1) and fake project roots/data only. Stubbed tests are useful but are not production rollout evidence. Verify the production task and package identities are never touched.

1. A monitor interleaves every point around pre-disable reservation, disabling, marker writes, and restore; no unsafe enable and no double starts.
2. Marker write failure, corrupt/future-dated marker, unrecognized version, or unreadable disk: no mutation, explicit state diagnostic; no deletion of marker evidence.
3. Owner still alive despite stale heartbeat: wait; crashed owner before any rename: prove old package identity, restart if needed, pass health/marker, enable/read back.
4. Crash immediately before/after rename, partial staging move, file lock, new process starts but health is wrong: preserve backups and data snapshots, no unverified package protected; manual recovery token contains safe next action.
5. New build accepted but guard-enable call silently fails, interrupted final cleanup, concurrent supervisor: no false success, only proven enabled state clears marker; retries are idempotent.
6. A deliberately blocked operation exceeds deadline in disposable environment: external supervisor reports the actual phase and leaves an ambiguous operation untouched; verify no second live process.
7. Dry-run performs no scheduled-task writes or filesystem writes, and backup/data hashes remain unchanged after rehearsal.

The existing `deploy/rehearse-watchdog-restore.ps1` exercises only pre-rename disable/restore using stubs. It is not proof of restart, post-rename recovery, or three unattended service releases. Keep P0 open until those independent criteria in `docs/任务书.md` are evidenced.
