# P0.1 guardian recovery: conservative reservation and deferred phase-aware restoration

Wave 2 makes the guardian diagnostic-only for a disabled watchdog whose package acceptance cannot be proven. A stale legacy timestamp, absent/corrupt marker, or a current pending reservation does **not** authorize recovery. The original automatic re-arm criterion is deliberately suspended until safe recovery can be rehearsed on Windows. Availability after an interrupted swap may therefore require manual intervention; this change is not evidence that P0 passed.

The swap owner claims a uniquely identified pending reservation at `data/swap-in-progress.marker` using exclusive file creation **before** disabling the scheduled task. A concurrent swap or any unresolved marker blocks new attempts. Failed reservation means no disable, stop or rename. The normal swap still enables after build and marker acceptance; the reservation is removed only after successful enable read-back and reservation-owner check. All aborted or unproven paths retain the reservation, even when synchronous pre-rename recovery restores the original guard. A partial marker write is intentionally retained. The pending state is conservative across all pre/post-rename phases; it is not a full phase-specific restart protocol.

Deploy the paired updated scripts together only after isolated Windows rehearsal; older guardian builds may interpret a marker differently. The guardian's normal dry-run does not create/write logs or mutate the scheduler. A successful script run with an enable-readback failure still reports the existing post-acceptance tokens, but now retains the pending reservation instead of silently clearing evidence.

## Manual recovery for stale, absent, corrupt or pending markers

Do not retry or clear evidence merely because age exceeds a threshold. An absent marker and down watchdog may be legacy or unexpected state; it does not prove that the live executable is accepted.

1. Verify no swap/rollback is active; identify the precise intended project and scheduled-task identity by its actual action. Inspect swap output, process full executable paths, staged/live/backup directory identities and the latest runtime-data snapshot. If the state cannot be determined, keep the guard down, preserve all evidence and escalate.
2. When the live package was never moved, verify the original intended build and health before restoring the original guard. If the package was moved or new build did not pass acceptance, follow the swap's documented rollback instructions; preserve backup directories and data snapshots. Confirm the intended build and served release marker, not merely that a port or process exists. Do not automatically reverse a partially completed rename.
3. Only after verifying the selected package is accepted, restore the exact scheduled task by its known action and confirm `Settings.Enabled` by an independent read-back. Do not use a guessed task name or restart blindly. Keep the guard down if verification fails.
4. After proving that no swap is active, the selected build is healthy, and the guard is enabled, archive any unresolved marker as recovery evidence (rather than overwriting/deleting it) before starting another authorized swap. Leave it in place if any check is unproven. If no marker exists, record that fact along with the recovery decision.

This is authorized operator recovery only, not a new automatic path. Never perform it as a test on production.

## Proposed full recovery protocol (requires Windows rehearsal before implementation/release)

- Use a shared project-scoped interprocess exclusion mechanism for both swap and any future mutating guardian; acquire and publish state before disabling the guard. A failed preparation must leave the old package and guard untouched.
- Persist a versioned, atomically replaced state record with swap ID, owner identity, phase, old/new build identity and validated backup path. Treat unknown, corrupt or unsupported states as no-action plus explicit diagnostics; retain evidence. Never infer successful acceptance from elapsed time.
- Persist a phase transition **before** moving the live package. For ambiguous intervals, recovery must inspect actual disk/process/build state and refuse automatic re-arm unless the candidate is proven safe. Heartbeats or age alone cannot decide that.
- Before rename: prove original package and process intact or safely restart it, validate build and read back enable. After rename and before acceptance: preserve package/snapshot and stop for explicit recovery. After acceptance: prove intended build/marker and read back guard state before clearing durable state.
- Design a bounded external supervisor or bounded operation wrapper to address a call that never returns. Avoid force-killing a possibly half-complete rename; report durable state, obtain proof or leave manual recovery instructions. A checkpoint timeout is not a hard watchdog.

## Acceptance matrix

Run against a disposable Windows environment (Windows PowerShell 5.1) and fake project roots/data only. Stubbed tests are useful but are not production rollout evidence. Verify the production task and package identities are never touched.

1. Monitor interleaves each point around pre-disable reservation, disabling, marker writes and restore; no unsafe enable, no double starts. Second swap cannot claim an existing marker.
2. Marker write failure, corrupt/future-dated marker, unknown version, absent marker with guard down or unreadable disk: no unsafe mutation, explicit diagnostic; no deletion of evidence.
3. Owner still alive despite stale heartbeat: wait; crashed owner before rename: the future automatic protocol must prove old package identity, restart if needed, pass health/marker, then enable/read back.
4. Crash immediately before/after rename, partial staging move, file lock, new process starts but health is wrong: preserve backups and data snapshots, no unverified package protected; manual recovery token contains safe next action.
5. New build accepted but guard-enable call silently fails, interrupted final cleanup, concurrent supervisor: no false marker cleanup, only proven enabled state and original ownership clears marker; retries are safe.
6. A deliberately blocked operation exceeds deadline in disposable environment: external supervisor reports actual phase and leaves ambiguous operation untouched; verify no second live process.
7. Dry-run performs no scheduled-task writes or filesystem writes, and backup/data hashes remain unchanged after rehearsal.

The existing `deploy/rehearse-watchdog-restore.ps1` exercises only pre-rename disable/restore using stubs. It is not proof of restart, post-rename recovery, or three unattended service releases. Keep P0 open until those independent criteria in `docs/任务书.md` are evidenced.

## Reproduce the phase rehearsal

Use a fresh/disposable checkout; do not execute the full swap or registration scripts as acceptance tests. With the project's test dependencies installed and Windows PowerShell 5.1 (Windows) or `pwsh` (Linux/macOS) installed:

```
python -m pytest backend/tests/test_v041_guardian_phase_rehearsal.py backend/tests/test_v041_guardian_unknown_marker.py backend/tests/test_v041_guardian_contract.py -q -rs
```

The phase test extracts the actual reservation, failure/rollback, watchdog read/restore, positive build/marker acceptance and marker-clear regions from the checked-out swap script, never its full main flow. Each case supplies a newly created pytest directory with a required fixture sentinel, mock old/new executable identities and build/marker files, backup and snapshot fixtures, and a scheduler/process/HTTP stub. Start-Process validates the fixture exe identity and records an event instead of launching anything; the HTTP stub reads the fixture app.js file. The mock scheduler never accesses a real task. Old/new package and snapshot digests are checked before and after each case.

Rehearsal cases:

- Before rename, with simulated original process running or stopped: owner restoration is observed; any mock restart is of the original package only; reservation remains for operator review.
- After rename, wrong served build, missing forward marker, or retiring marker still present during rollback: manual rollback recipe and retained reservation are observed; no mock enable occurs. The actual guardian diagnostic runs in a separate process against that same retained marker with a fake disabled task and dry-run; no marker or package change is permitted.
- Accepted forward and rollback package: correct build and marker tokens precede enabled read-back and reservation removal.
- Total swap budget exhausted before/after the health read or after the marker fetch (forward and rollback): the actual acceptance checkpoint emits TIMEOUT and the post-rename abort, keeps the backup, snapshot and pending reservation intact, and never enables the guard. A zero total budget retains the explicitly disabled-ceiling behavior. The checkpoints can only run when a blocking operation returns; they do not interrupt it. A deadline exceeded after the accepted package is given back to the guard is not a reason to print unsafe rollback instructions.
- Silent enable failure, thrown/missing read-back, or changed reservation identity: marker remains, diagnostic is emitted; no package or snapshot is overwritten.

The existing unknown-marker suite independently exercises exclusive creation and missing/legacy/corrupt marker rejection. A missing PowerShell executable produces explicit skips, **not** a behavior-test pass. The source-contract test still runs in that environment.

This is region-level behavioral evidence, not a real Scheduler/NTFS/Windows deployment, actual process restart, live HTTP acceptance, crash interleaving, or watchdog recovery proof. It cannot prove the three unattended releases or close P0. Record the actual test command, checked-out SHA, PowerShell version, pass/skip counts and any failures alongside later Windows rehearsal results. The remaining acceptance matrix above still requires separate, isolated machine evidence; never run fault injection against production.

### Hosted Windows mock gate

The dedicated **Windows Guardian Rehearsal** workflow runs on the GitHub-hosted `windows-2022` image, never on a self-hosted or production computer. Relevant deploy/test/dependency/workflow changes trigger it on push and pull request, including candidate pushes. It verifies Windows PowerShell **5.1 Desktop**, installs only the pytest dependencies extracted with hashes from the primary lock, and runs the same three disposable test modules with `--noconftest` and a fresh fixture directory under `RUNNER_TEMP`. JUnit output is checked so zero tests, skipped cases or failures cannot count as a successful gate. The checkout has read-only permissions and does not persist credentials.

The real hosted PowerShell run is separate from local PowerShell Core test results. Even a green hosted job demonstrates only the isolated mock cases on Windows 5.1; it does not certify a real scheduler, process, blocked operation, rollback, deployed service, or the three unattended releases.
