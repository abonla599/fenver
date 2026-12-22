"""#302: source-only direct destructive operations; never execute these scripts.

Keep the original env-only Remove-Item contract and independently pin every
known direct deletion/move form, including the two printed rollback moves,
snapshot retention and marker deletion. Unknown direct destinations fail.
This is a finite text contract, NOT arbitrary PowerShell AST/dataflow proof:
dynamic execution, reflection, variable aliases/rebinding, path reparse points
and external programs remain outside the proof. The production rollback gates
and machine-isolated rehearsal must still be maintained. 所有样本不会被真的执行。
"""
from collections import Counter
import re

from tests.test_swap_package_contract_v0291 import (
    PS1, _remove_item_violations, _strip_comments,
)

# Direct operations and helper invocations that can change a rollback location.
# Literal instructions are allowed only at the two present Show-Rollback sites.
_DIRECT_NAMES = re.compile(
    r"(?i)\b(?:Clear-Content|Move-Item|Rename-Item|Invoke-PackageMove|"
    r"Invoke-SnapshotRetention|clc|mi|mv|ren|rni)\b|"
    r"\]\s*::\s*(?:Delete|Move|MoveTo)\b|"
    r"\[(?:System\.)?IO\.(?:File|Directory)\]\s*::\s*(?:Replace|Truncate)\b|"
    r"\.\s*(?:Delete|MoveTo)\s*\(")

_ALLOWED_LINES = {
    "function Invoke-PackageMove {": ("move-def", "Invoke-PackageMove"),
    "[System.IO.Directory]::Move($From, $To)": ("move-body", "Invoke-PackageMove"),
    "Invoke-PackageMove -From $Live -To $Backup": ("move-live-aside", None),
    "Invoke-PackageMove -From $StageDir -To $Live": ("move-stage-in", None),
    "function Invoke-SnapshotRetention {": ("retention-def", "Invoke-SnapshotRetention"),
    "Invoke-SnapshotRetention -Root $DataSnapshotRoot -CurrentDir $DataSnapshotDir -Keep $SnapshotKeep":
        ("retention-call", None),
    "[System.IO.Directory]::Delete($full, $true)": ("retention-delete", "Invoke-SnapshotRetention"),
    "[System.IO.File]::Delete($markerPath)": ("marker-delete", None),
    """Write-Output ("    [System.IO.Directory]::Move('$Live', '$Live-failed-$stamp')")""":
        ("print-rollback-aside", "Show-Rollback"),
    """Write-Output ("    [System.IO.Directory]::Move('$Backup', '$Live')")""":
        ("print-rollback-back", "Show-Rollback"),
    "Write-Output '    exists - that refusal is the point: a plain Move-Item would bury the backup one level'":
        ("print-rollback-explanation", "Show-Rollback"),
}


def _known_scope(lines, i, name):
    """Top-level function format in this script; not a general PS parser."""
    starts = [n for n, line in enumerate(lines)
              if re.fullmatch(r"function\s+" + re.escape(name) + r"\s*\{", line, re.I)]
    if len(starts) != 1:
        return False
    start = starts[0]
    end = next((n for n in range(start + 1, len(lines)) if lines[n] == "}"), -1)
    return start <= i < end


def _direct_destructive_violations(text):
    """Check exact supported live command forms and nearby binding/guard shape."""
    raw = _strip_comments(text).splitlines()
    rows = [line.strip() for line in raw]
    problems = []
    observed = Counter()
    indices = {}
    for i, line in enumerate(rows):
        if not _DIRECT_NAMES.search(line):
            continue
        item = _ALLOWED_LINES.get(line)
        if item is None:
            problems.append("unexpected destructive operation: " + line)
            continue
        label, scope = item
        if scope is not None and not _known_scope(raw, i, scope):
            problems.append(label + " occurs outside " + scope)
        if scope is None:
            scopes = re.findall(r"(?m)^function\s+([\w-]+)\s*\{", "\n".join(raw[:i]))
            if scopes and _known_scope(raw, i, scopes[-1]):
                problems.append(label + " unexpectedly inside a helper")
        observed[label] += 1
        indices[label] = i

    expected = Counter(label for label, _ in _ALLOWED_LINES.values())
    if observed != expected:
        problems.append("destructive operation roster differs: " + repr(observed))

    # Exact directly assigned variables: changes to these bindings must be
    # reviewed with the operation. This is deliberately limited to direct assignments.
    bindings = {
        "Live": r"Join-Path \$ProjectRoot 'dist\\run_backend'",
        "Backup": r"Join-Path \$ProjectRoot \('dist\\run_backend_old-' \+ \$stamp\)",
        "DataSnapshotRoot": r"Join-Path \$ProjectRoot 'data\\swap-snapshots'",
        "DataSnapshotDir": r"Join-Path \$DataSnapshotRoot \$stamp",
        "markerPath": r"Join-Path \$ProjectRoot 'data\\swap-in-progress\.marker'",
        "full": r"\[System\.IO\.Path\]::GetFullPath\(\$d\.FullName\)\.TrimEnd\('\\'\)",
    }
    for var, value in bindings.items():
        assigned = [line for line in rows if re.match(r"^\$" + var + r"\s*=", line, re.I)]
        if len(assigned) != 1 or not re.fullmatch(r"\$" + var + r"\s*=\s*" + value,
                                                   assigned[0], re.I):
            problems.append("unexpected direct binding: $" + var)

    def require_before(label, guards):
        if label not in indices:
            return
        end = indices[label]
        pos = -1
        for guard in guards:
            hits = [j for j in range(pos + 1, end) if rows[j] == guard]
            if len(hits) != 1:
                problems.append(label + " missing/ambiguous preceding guard: " + guard)
                return
            pos = hits[0]

    require_before("retention-delete", (
        "$full = [System.IO.Path]::GetFullPath($d.FullName).TrimEnd('\\')",
        "if ($keepFull.ContainsKey($full)) { continue }",
        "if ($currentFull -and ($full -ieq $currentFull)) { continue }",
        "if ((($d.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)) { continue }",
        "$parent = [System.IO.Path]::GetFullPath($d.Parent.FullName).TrimEnd('\\')",
        "if (-not ($parent -ieq $rootFull)) { continue }",
    ))
    require_before("marker-delete", (
        "if (-not $finalProbe.ReadError -and $finalProbe.EnabledSource -eq 'settings-enabled' -and $finalProbe.Enabled) {",
        "$ownerOnDisk = [System.IO.File]::ReadAllText($markerPath)",
        "if ($ownerOnDisk -cne $markerOwner) { throw 'reservation identity changed' }",
    ))
    return problems


def test_the_whitelist_still_catches_what_it_was_built_for():
    assert _remove_item_violations("Remove-Item -Recurse -Force $RollbackDir")
    assert _remove_item_violations('rd /s /q "$Live"')
    assert not _remove_item_violations('Remove-Item ("env:" + $n)')


def test_current_direct_operations_have_exact_allowed_shapes_and_destinations():
    assert not _direct_destructive_violations(PS1), _direct_destructive_violations(PS1)


# These four former false-green cases are now independent positive regression locks.
_FAKE_ROLLBACK = "C:\\nonexistent-302-probe\\run_backend_old-20260101-000000"
_FORMER_BYPASSES = (
    '[System.IO.Directory]::Delete("' + _FAKE_ROLLBACK + '", $true)',
    '[System.IO.File]::Delete("' + _FAKE_ROLLBACK + '\\run_backend.exe")',
    '[System.IO.Directory]::Move("' + _FAKE_ROLLBACK + '", "' + _FAKE_ROLLBACK + '-gone")',
    'Clear-Content "' + _FAKE_ROLLBACK + '\\run_backend.exe"',
)


def test_previously_registered_direct_bypasses_now_fail_the_new_roster():
    assert len(_FORMER_BYPASSES) == 4
    for snippet in _FORMER_BYPASSES:
        assert not _remove_item_violations(snippet), "original lock remains env-only"
        problem = _direct_destructive_violations(PS1 + "\n" + snippet)
        assert any("unexpected destructive operation" in p for p in problem), problem


def test_direct_path_or_guard_mutations_are_rejected():
    mutations = (
        ("[System.IO.File]::Delete($markerPath)", "[System.IO.File]::Delete($Backup)"),
        ("$markerPath = Join-Path $ProjectRoot 'data\\swap-in-progress.marker'",
         "$markerPath = $Backup"),
        ("if ($ownerOnDisk -cne $markerOwner) { throw 'reservation identity changed' }",
         "# if ($ownerOnDisk -cne $markerOwner) { throw 'reservation identity changed' }"),
        ("[System.IO.Directory]::Delete($full, $true)", "[System.IO.Directory]::Delete($Live, $true)"),
        ("$DataSnapshotRoot = Join-Path $ProjectRoot 'data\\swap-snapshots'",
         "$DataSnapshotRoot = $Backup"),
        ("if (-not ($parent -ieq $rootFull)) { continue }",
         "# if (-not ($parent -ieq $rootFull)) { continue }"),
        ("Invoke-PackageMove -From $Live -To $Backup", "Invoke-PackageMove -From $Backup -To $StageDir"),
        ("[System.IO.Directory]::Move($From, $To)", "[System.IO.Directory]::Move($Backup, $To)"),
    )
    for old, new in mutations:
        assert PS1.count(old) == 1, old
        assert _direct_destructive_violations(PS1.replace(old, new)), old


def test_guard_rejects_extra_direct_move_and_duplicate_marker_deletion():
    for snippet in (
        "Move-Item -LiteralPath $Backup -Destination $StageDir",
        "Rename-Item -LiteralPath $Backup -NewName 'gone'",
        "[System.IO.File]::Delete($markerPath)",
        "Invoke-PackageMove -From $StageDir -To $Live",
    ):
        assert _direct_destructive_violations(PS1 + "\n" + snippet), snippet



def test_this_file_keeps_probe_samples_as_text_only():
    import ast
    from pathlib import Path

    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    forbidden_modules = {"subprocess", "os", "ctypes"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any(name.name.split(".")[0] in forbidden_modules for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"exec", "eval", "__import__"}
