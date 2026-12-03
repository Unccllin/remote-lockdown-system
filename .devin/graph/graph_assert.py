"""
graph_assert.py — Assertion engine for the node graph.

Enforces the graph invariants defined in GRAPH-SPEC.yaml. Every agent
session, every phase transition, and every debt closure must pass through
this engine. Violations raise GraphViolationError and halt the pipeline.

Usage:
    from graph_assert import (
        assert_phase_deps_met,
        assert_debt_close_has_evidence,
        assert_enforcement_path_status,
        assert_rule_zero_complete,
        assert_rule_zero_quality,
        assert_session_closed_with_trace,
        assert_session_end_quality,
        assert_current_state_updated,
        assert_artifact_quality,
        assert_all_invariants,
        GraphViolationError,
    )

    # Before running a phase:
    assert_phase_deps_met(graph, "P3")

    # Before closing a debt item:
    assert_debt_close_has_evidence(debt_item)

    # Before writing code:
    assert_rule_zero_complete(trace_path)

    # At session end:
    assert_session_closed_with_trace(trace_path)

    # Full sweep:
    violations = assert_all_invariants(graph)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

# Add parent to path for graph_loader import
sys.path.insert(0, str(Path(__file__).parent))
from graph_loader import (  # noqa: E402
    get_blocked_enforcement_paths,
    get_debt_items,
    get_enforcement_paths,
    get_phase,
    get_phase_nodes,
    load_graph,
)

# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------


class GraphViolationError(Exception):
    """Raised when a graph invariant is violated.

    The message includes:
    - The invariant ID (e.g., I1, I2)
    - The rule name
    - What was checked
    - What was found
    """

    def __init__(self, invariant_id: str, rule: str, description: str, detail: str):
        self.invariant_id = invariant_id
        self.rule = rule
        self.description = description
        self.detail = detail
        super().__init__(f"[{invariant_id}] {rule}: {description}\n  → {detail}")


# ---------------------------------------------------------------------------
# Individual invariant assertions
# ---------------------------------------------------------------------------


def assert_phase_deps_met(graph: dict, phase_id: str) -> None:
    """I1: No phase can run before its dependencies are COMPLETE.

    Raises GraphViolationError if any dependency is not COMPLETE.
    """
    phase = get_phase(graph, phase_id)
    if not phase:
        raise GraphViolationError(
            "I1", "phase_deps_must_be_complete",
            f"Phase {phase_id} not found in graph",
            "The phase ID does not exist in GRAPH-SPEC.yaml",
        )
    deps = phase.get("deps", [])
    for dep_id in deps:
        dep = get_phase(graph, dep_id)
        if not dep:
            raise GraphViolationError(
                "I1", "phase_deps_must_be_complete",
                f"Phase {phase_id} depends on {dep_id}, but {dep_id} not found",
                f"Dependency {dep_id} does not exist in graph",
            )
        if dep.get("status") != "COMPLETE":
            raise GraphViolationError(
                "I1", "phase_deps_must_be_complete",
                f"Phase {phase_id} depends on {dep_id}, but {dep_id} status is {dep.get('status')}",
                f"Cannot run {phase_id} until {dep_id} is COMPLETE",
            )


# A cited hash looks like a git abbreviation: lowercase hex, 7+ characters, not
# part of a longer word. Deliberately strict — "0x420D000D" and "d131-wire" must
# not be mistaken for commits.
_COMMIT_TOKEN = re.compile(r"(?<![0-9a-zA-Z])[0-9a-f]{7,40}(?![0-9a-zA-Z])")

# Repository-relative paths named by an artifact_ref. Globs and brace-expanded
# forms are skipped by _artifact_paths() because they are not single files.
_ARTIFACT_PATH = re.compile(
    r"\b((?:firmware|agent|scripts|docs|server|serverless|dashboard|electron)"
    r"/[A-Za-z0-9_./-]+)"
)

_ORPHAN_BASELINE = ".devin/graph/orphaned-commit-refs.txt"


def _repo_root() -> Path:
    """Repository root — graph_assert.py lives at .devin/graph/."""
    return Path(__file__).resolve().parents[2]


def load_orphan_baseline() -> set[str]:
    """Hashes recorded as orphaned by a history rewrite.

    S149 ran `git filter-repo` to scrub a leaked credential and rewrote every
    commit; debt refs written before that point can never resolve again. The
    baseline keeps I2 honest for *new* entries without failing on evidence that
    was real when it was written. It may only shrink.
    """
    path = _repo_root() / _ORPHAN_BASELINE
    if not path.is_file():
        return set()
    hashes: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            hashes.add(line)
    return hashes


def _commit_exists(commit_hash: str) -> bool:
    """True when the hash resolves to a commit in this repository.

    Returns True when git is unavailable: a missing tool must not be reported as
    a missing commit, the same reasoning that makes `make lint-workflows` fail
    loudly rather than silently linting less.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{commit_hash}^{{commit}}"],
            cwd=_repo_root(),
            capture_output=True,
        )
    except OSError:
        return True
    return result.returncode == 0


def _artifact_paths(artifact_ref: str) -> list[str]:
    """Repository-relative paths named in an artifact_ref, minus globs/braces."""
    out = []
    for path in _ARTIFACT_PATH.findall(artifact_ref):
        if any(ch in path for ch in "*{},?"):
            continue
        if path.endswith(("/", "-")):
            continue
        out.append(path)
    return out


def assert_debt_close_has_evidence(debt_item: dict) -> None:
    """I2: No debt item can be CLOSED without evidence that actually exists.

    Previously this only required the two fields to be non-empty, so a CLOSED
    item could cite a commit that was never created — demonstrated in session 161,
    when a predicted hash was accepted by the graph. Now every cited commit must
    resolve in git (or be recorded in the orphan baseline) and every plain
    repository path in artifact_ref must exist on disk.

    Raises GraphViolationError if a CLOSED debt item lacks or miscites evidence.
    """
    if debt_item.get("status") != "CLOSED":
        return

    commit_ref = debt_item.get("commit_ref", "")
    artifact_ref = debt_item.get("artifact_ref", "")
    if not commit_ref:
        raise GraphViolationError(
            "I2", "debt_close_requires_evidence",
            f"Debt item {debt_item['id']} is CLOSED but has no commit_ref",
            f"Description: {debt_item.get('description', '—')}",
        )
    if not artifact_ref:
        raise GraphViolationError(
            "I2", "debt_close_requires_evidence",
            f"Debt item {debt_item['id']} is CLOSED but has no artifact_ref",
            f"Description: {debt_item.get('description', '—')}",
        )

    orphans = load_orphan_baseline()
    for token in _COMMIT_TOKEN.findall(commit_ref):
        if token in orphans or _commit_exists(token):
            continue
        raise GraphViolationError(
            "I2", "debt_close_requires_evidence",
            f"Debt item {debt_item['id']} cites commit {token}, which does not "
            f"exist in this repository",
            "Either cite the real commit or record the hash in "
            f"{_ORPHAN_BASELINE} with a justification.",
        )

    root = _repo_root()
    for path in _artifact_paths(artifact_ref):
        if (root / path).exists():
            continue
        raise GraphViolationError(
            "I2", "debt_close_requires_evidence",
            f"Debt item {debt_item['id']} names artifact {path}, which does not exist",
            "Cite a path that is committed (a run artifact in /tmp is not evidence).",
        )


def assert_rule_zero_complete(trace_path: Path) -> None:
    """I5: No code changes before RULE-ZERO is complete.

    Checks that trace.md has a RULE-ZERO entry for the current session
    before any IMPLEMENT entry.

    Raises GraphViolationError if RULE-ZERO was not logged before code changes.
    """
    if not trace_path.exists():
        raise GraphViolationError(
            "I5", "rule_zero_before_code",
            "trace.md does not exist — RULE-ZERO was not completed",
            "No session trace found. Read skill files and log understanding before coding.",
        )
    content = trace_path.read_text()
    if "RULE-ZERO" not in content and "Rule Zero" not in content:
        raise GraphViolationError(
            "I5", "rule_zero_before_code",
            "trace.md has no RULE-ZERO entry — understanding was not logged before coding",
            "Read the relevant skill file(s) and source code, then log understanding to trace.md.",
        )


def assert_session_closed_with_trace(trace_path: Path) -> None:
    """I4: No session can close without updating trace.md.

    Checks that trace.md has a session-end status block.

    Raises GraphViolationError if the trace is missing the status block.
    """
    if not trace_path.exists():
        raise GraphViolationError(
            "I4", "session_close_requires_trace_update",
            "trace.md does not exist at session close",
            "Session cannot close without a trace update.",
        )
    content = trace_path.read_text()
    required_sections = [
        "Fog cleared",
        "Fog remaining",
        "Debt items closed",
        "Debt items still open",
        "Blockers",
        "Next session",
    ]
    missing = [s for s in required_sections if s not in content]
    if missing:
        raise GraphViolationError(
            "I4", "session_close_requires_trace_update",
            f"trace.md missing session-end sections: {', '.join(missing)}",
            "Session-end status block must include all required sections.",
        )


def assert_current_state_updated(current_state_path: Path) -> None:
    """I4 (extended): No session can close without updating current-state.md.

    Checks that current-state.md has a session-end status block with the
    same required sections as trace.md. This ensures the compact summary
    file stays in sync with the full trace.

    Raises GraphViolationError if current-state.md is missing the status block.
    """
    if not current_state_path.exists():
        raise GraphViolationError(
            "I4", "current_state_requires_update",
            "current-state.md does not exist at session close",
            "Session cannot close without updating current-state.md.",
        )
    content = current_state_path.read_text()
    required_sections = [
        "Fog cleared",
        "Fog remaining",
        "Debt items closed",
        "Debt items still open",
        "Blockers",
        "Next session",
    ]
    missing = [s for s in required_sections if s not in content]
    if missing:
        raise GraphViolationError(
            "I4", "current_state_requires_update",
            f"current-state.md missing session-end sections: {', '.join(missing)}",
            "current-state.md must include the same session-end status block as trace.md.",
        )


def assert_current_state_compact(current_state_path: Path) -> None:
    """I4 (compactness): current-state.md must not accumulate old session blocks.

    current-state.md is a GENERATED artifact (produced by
    `scripts/graph_session.py generate-current-state`). It should contain
    only ONE session block ("## Latest session"), not a growing list of
    "## Previous session" blocks. Old sessions live in trace.md and the
    trace archives — current-state.md is the compact view.

    This invariant prevents the bloat that occurs when agents manually
    append "Previous session" blocks without removing old ones (the file
    grew from ~70 lines to 633, causing session-start lag).

    Raises GraphViolationError if current-state.md contains
    "## Previous session" headers or exceeds 300 lines.
    """
    if not current_state_path.exists():
        raise GraphViolationError(
            "I4", "current_state_compact",
            "current-state.md does not exist",
            "Run `make gen-state` to generate it from trace.md.",
        )
    content = current_state_path.read_text()
    line_count = content.count("\n")

    # Check for accumulated "Previous session" blocks
    prev_session_count = len(re.findall(r"^##\s+Previous\s+session", content, re.MULTILINE))
    if prev_session_count > 0:
        raise GraphViolationError(
            "I4", "current_state_compact",
            f"current-state.md has {prev_session_count} 'Previous session' block(s) — "
            f"should have 0. Old sessions belong in trace.md, not current-state.md.",
            "Run `make gen-state` to regenerate current-state.md from trace.md "
            "(this removes old session blocks automatically).",
        )

    # Check line count — the file should be compact (~70-200 lines)
    if line_count > 300:
        raise GraphViolationError(
            "I4", "current_state_compact",
            f"current-state.md is {line_count} lines — exceeds 300 line compactness limit. "
            f"The file is a generated compact summary, not a full history.",
            "Run `make gen-state` to regenerate, and `make archive-trace` if "
            "trace.md itself is too large.",
        )


# ---------------------------------------------------------------------------
# Goodhart's Law defense — structural quality minimums (Q1 resolution)
# These prevent the laziest gaming of I4, I5, I7 without requiring a
# semantic evaluator. Thresholds are deliberately low.
# ---------------------------------------------------------------------------


def _extract_last_rule_zero_block(content: str) -> str:
    """Extract the content of the last RULE-ZERO entry in trace.md.

    Finds the last occurrence of a RULE-ZERO header and returns all content
    until the next '---' separator or '## ' header.
    Returns empty string if no RULE-ZERO entry found.
    """
    # Find all RULE-ZERO header positions (### RULE-ZERO or ### Rule Zero)
    pattern = r"###\s+(?:RULE-ZERO|Rule Zero)"
    matches = list(re.finditer(pattern, content))
    if not matches:
        return ""
    last_match = matches[-1]
    start = last_match.end()
    # Find the next --- separator or ## header after the RULE-ZERO header
    rest = content[start:]
    end_match = re.search(r"^---\s*$|^##\s", rest, re.MULTILINE)
    if end_match:
        return rest[: end_match.start()]
    return rest


def assert_rule_zero_quality(trace_path: Path) -> None:
    """I5 (strengthened): RULE-ZERO entry must have structural quality.

    Checks that the last RULE-ZERO entry in trace.md has:
    - At least 2 file path references (lines containing '/' or '\\')
    - At least 1 'Finding' or 'Read' line

    This prevents shallow compliance where an agent writes "RULE-ZERO done"
    without actually reading source files or synthesizing findings.

    Raises GraphViolationError if the quality minimums are not met.
    """
    if not trace_path.exists():
        raise GraphViolationError(
            "I5", "rule_zero_quality",
            "trace.md does not exist — cannot check RULE-ZERO quality",
            "Read skill files and source code, then log understanding to trace.md.",
        )
    content = trace_path.read_text()
    block = _extract_last_rule_zero_block(content)
    if not block:
        raise GraphViolationError(
            "I5", "rule_zero_quality",
            "No RULE-ZERO entry found in trace.md",
            "Add a '### RULE-ZERO — Understanding logged before code changes' section.",
        )
    # Count file path references (lines containing / or \ that look like paths)
    file_path_lines = [
        line for line in block.splitlines()
        if ("/" in line or "\\" in line) and line.strip().startswith("-")
    ]
    if len(file_path_lines) < 2:
        raise GraphViolationError(
            "I5", "rule_zero_quality",
            f"RULE-ZERO entry has only {len(file_path_lines)} file path reference(s), need >=2",
            "Cite at least 2 source files you read (lines starting with '- **Read**:').",
        )
    # Check for at least 1 Finding or Read line
    has_finding = bool(re.search(r"\*\*Finding\*\*|\*\*Read\*\*", block))
    if not has_finding:
        raise GraphViolationError(
            "I5", "rule_zero_quality",
            "RULE-ZERO entry has no 'Finding' or 'Read' line",
            "Include at least 1 '- **Read**:' or '- **Finding**:' line.",
        )


def assert_session_end_quality(trace_path: Path) -> None:
    """I4 (strengthened): Session-end block must have content under each section.

    Checks that the last session-end status block in trace.md has at least
    1 line of non-header content under each of the 6 required sections.

    This prevents shallow compliance where an agent writes the section headers
    but leaves them empty.

    Raises GraphViolationError if any section has no content.
    """
    if not trace_path.exists():
        raise GraphViolationError(
            "I4", "session_end_quality",
            "trace.md does not exist — cannot check session-end quality",
            "Session cannot close without a trace update.",
        )
    content = trace_path.read_text()
    required_sections = [
        "Fog cleared",
        "Fog remaining",
        "Debt items closed",
        "Debt items still open",
        "Blockers",
        "Next session",
    ]
    # Find the last occurrence of each section header and check content after it
    for section in required_sections:
        # Find all occurrences of the section header (### Section Name)
        pattern = rf"###\s+{re.escape(section)}"
        matches = list(re.finditer(pattern, content))
        if not matches:
            raise GraphViolationError(
                "I4", "session_end_quality",
                f"Session-end section '{section}' not found in trace.md",
                "All 6 required sections must be present.",
            )
        # Check the last occurrence (most recent session)
        last = matches[-1]
        after = content[last.end():]
        # Find content until the next ### or ## header or --- separator
        end_match = re.search(r"^###\s|^##\s|^---\s*$", after, re.MULTILINE)
        section_content = after[: end_match.start()] if end_match else after
        # Count non-empty, non-header lines
        content_lines = [
            line for line in section_content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        if len(content_lines) < 1:
            raise GraphViolationError(
                "I4", "session_end_quality",
                f"Session-end section '{section}' has no content",
                f"Add at least 1 line of content under the '{section}' header.",
            )


def assert_artifact_quality(results_dir: Path) -> None:
    """I7 (strengthened): .complete files must have commit hash + test count.

    Checks that each results/phase-N.complete file contains:
    - A commit hash pattern (7+ hexadecimal characters)
    - A test count (digits followed by 'test' or 'pass')

    This prevents shallow compliance where 'tests pass' is written without
    a commit hash, or a commit hash is written without evidence of tests.

    Raises GraphViolationError if any .complete file lacks quality.
    """
    if not results_dir.exists():
        raise GraphViolationError(
            "I7", "artifact_quality",
            f"Results directory not found: {results_dir}",
            "The results directory must exist with phase completion markers.",
        )
    no_commit = []
    no_tests = []
    for f in sorted(results_dir.glob("phase-*.complete")):
        content = f.read_text()
        # Check for commit hash: 7+ hex chars (git short hash)
        if not re.search(r"\b[0-9a-f]{7,}\b", content):
            no_commit.append(f.name)
        # Check for test count: digits + 'test' or 'pass'
        if not re.search(r"\d+.*(?:test|pass)", content, re.IGNORECASE):
            no_tests.append(f.name)
    if no_commit:
        raise GraphViolationError(
            "I7", "artifact_quality",
            f"Completion markers without commit hash: {', '.join(no_commit)}",
            "Each .complete file must contain a git commit hash (7+ hex chars).",
        )
    if no_tests:
        raise GraphViolationError(
            "I7", "artifact_quality",
            f"Completion markers without test count: {', '.join(no_tests)}",
            "Each .complete file must contain a test count (digits + 'test' or 'pass').",
        )


def assert_orchestrator_knows_all_phases(graph: dict, orchestrator_path: Path) -> None:
    """I6: Orchestrator must know about ALL phases in the graph.

    Checks that orchestrator.sh includes all phase IDs from the graph.

    Raises GraphViolationError if any phase is missing from the orchestrator.
    """
    if not orchestrator_path.exists():
        raise GraphViolationError(
            "I6", "orchestrator_knows_all_phases",
            f"Orchestrator script not found at {orchestrator_path}",
            "The orchestrator script must exist and know about all phases.",
        )
    content = orchestrator_path.read_text()
    phases = get_phase_nodes(graph)
    missing = []
    for phase in phases:
        # Check if the phase number appears in the orchestrator
        phase_num = phase["id"].replace("P", "")
        # Look for the phase number in PHASE_DEPS or PHASE_NAMES
        if (
            f"[{phase_num}]=" not in content
            and f'"{phase_num}"' not in content
            # Also check if it appears in the case statement or run_all
            and f" {phase_num})" not in content
            and f" {phase_num} " not in content
        ):
            missing.append(phase["id"])
    if missing:
        raise GraphViolationError(
            "I6", "orchestrator_knows_all_phases",
            f"Orchestrator is missing phases: {', '.join(missing)}",
            f"Update orchestrator.sh to include all {len(phases)} phases (0-16).",
        )


def assert_complete_phases_have_artifacts(results_dir: Path) -> None:
    """I7: Every phase marked COMPLETE must have a non-empty artifact reference.

    Checks that each results/phase-N.complete file is non-empty and contains
    a commit hash reference.

    Raises GraphViolationError if any .complete file is empty or lacks a commit ref.
    """
    if not results_dir.exists():
        raise GraphViolationError(
            "I7", "complete_phases_have_artifacts",
            f"Results directory not found: {results_dir}",
            "The results directory must exist with phase completion markers.",
        )
    empty_files = []
    no_commit = []
    for f in sorted(results_dir.glob("phase-*.complete")):
        content = f.read_text().strip()
        if not content:
            empty_files.append(f.name)
        elif "commit" not in content.lower() and "hash" not in content.lower():
            no_commit.append(f.name)
    if empty_files:
        raise GraphViolationError(
            "I7", "complete_phases_have_artifacts",
            f"Empty completion markers: {', '.join(empty_files)}",
            "Each .complete file must contain a commit hash + artifact reference.",
        )
    if no_commit:
        raise GraphViolationError(
            "I7", "complete_phases_have_artifacts",
            f"Completion markers without commit ref: {', '.join(no_commit)}",
            "Each .complete file must reference a commit hash.",
        )


# ---------------------------------------------------------------------------
# I3: Enforcement path status tracking
# ---------------------------------------------------------------------------

VALID_ENFORCEMENT_STATUSES = {
    "verified-on-hardware",
    # S378: a run on a cloud VM. The AGENTS.md evidence ladder puts emulated below real-media and
    # hardware, so a VM run is NOT hardware verification — it was labelled that way for E-ENCRYPT
    # and E-GUARDIAN until the claim was demoted, and redefining "hardware" to include a VM would
    # have contradicted the ladder to keep a number.
    "verified-in-sandbox",
    "verified-in-unit-test",
    "verified-in-ci",
    "unverified",
}


def assert_enforcement_path_status(graph: dict) -> None:
    """Assert that enforcement path statuses are valid and consistent.

    Checks:
    1. Every enforcement path has a valid status from the enum
    2. No path marked 'verified-on-hardware' without a hardware_artifact_ref
    3. The referenced artifact must actually support the claim: the file must
       exist and record a passing result for *this* path's test id
       (D-129 runbook §2 — the fragment `path.json#E-RECOVERY-01` names the
       result inside the file)
    4. No blocked path (from open debt items) marked as 'verified-on-hardware'

    Raises GraphViolationError on any violation.
    """
    paths = get_enforcement_paths(graph)
    blocked = get_blocked_enforcement_paths(graph)
    blocked_ids = {p["id"] for p in blocked}
    project_root = Path(__file__).parent.parent.parent

    for path in paths:
        path_id = path["id"]
        status = path.get("status", "")

        # Check 1: status must be from the valid enum
        if status not in VALID_ENFORCEMENT_STATUSES:
            raise GraphViolationError(
                "I3", "enforcement_path_status_valid",
                f"Enforcement path {path_id} has invalid status '{status}'",
                f"Status must be one of: {', '.join(sorted(VALID_ENFORCEMENT_STATUSES))}",
            )

        # Check 2: verified-on-hardware requires hardware_artifact_ref
        if status == "verified-on-hardware":
            artifact_ref = path.get("hardware_artifact_ref", "")
            if not artifact_ref:
                raise GraphViolationError(
                    "I3", "hardware_verification_requires_real_artifact",
                    f"Enforcement path {path_id} marked 'verified-on-hardware' "
                    f"without hardware_artifact_ref",
                    "Add a hardware_artifact_ref field with a description of "
                    "the real hardware test that verified this path.",
                )

            # Check 3: the artifact must contain the claim, not just be named.
            # A non-empty string is not evidence. E-BCD was marked
            # verified-on-hardware while citing an artifact that recorded
            # "E-BCD-01 FAIL", because this check only tested for a string.
            ok, reason = artifact_supports_claim(path_id, artifact_ref, project_root)
            if not ok:
                raise GraphViolationError(
                    "I3", "hardware_artifact_must_support_claim",
                    f"Enforcement path {path_id} marked 'verified-on-hardware' "
                    f"but {reason}",
                    "Cite an artifact that records a PASS for this path's own "
                    "test id (optionally as 'file.json#TEST-ID'), re-run the "
                    "path on hardware, or demote the status to "
                    "'verified-in-unit-test'.",
                )

        # Check 4: blocked paths cannot be verified-on-hardware
        if path_id in blocked_ids and status == "verified-on-hardware":
            raise GraphViolationError(
                "I3", "blocked_path_cannot_be_hardware_verified",
                f"Enforcement path {path_id} is blocked by open debt items "
                f"but marked 'verified-on-hardware'",
                "Resolve the blocking debt items before marking this path "
                "as verified-on-hardware.",
            )


def _artifact_result_map(artifact: dict) -> dict[str, str]:
    """Extract {test_id: status} from any artifact schema we have produced.

    Three schemas exist in this repo and all three must be readable:
      - harness v1.0 legacy:  {"results": [{"test_id", "status"}]}
      - harness v2.0 CTRF:    {"results": {"tests": [{"name", "status"}]}}
      - live-agent test:      {"enforcement_paths": {ID: {"status", ...}}}
    """
    results: dict[str, str] = {}

    entries = artifact.get("results")
    if isinstance(entries, dict):
        entries = entries.get("tests")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            test_id = entry.get("test_id") or entry.get("name")
            if test_id:
                results[str(test_id)] = str(entry.get("status", ""))

    paths = artifact.get("enforcement_paths")
    if isinstance(paths, dict):
        for path_id, value in paths.items():
            if isinstance(value, dict):
                results[str(path_id)] = str(value.get("status", ""))
            else:
                results[str(path_id)] = str(value)

    return results


def artifact_supports_claim(
    path_id: str, artifact_ref: str, project_root: Path | None = None
) -> tuple[bool, str]:
    """Does the referenced artifact actually record a PASS for this path?

    Returns (True, "") when the claim is supported, else (False, reason).
    `artifact_ref` may carry a `#TEST-ID` fragment naming the exact result;
    without a fragment, any passing entry whose id is the path id or starts
    with `<path-id>-` counts.
    """
    root = project_root or Path(__file__).parent.parent.parent
    file_part, _, fragment = artifact_ref.partition("#")
    file_part = file_part.strip()
    fragment = fragment.strip()

    artifact_path = Path(file_part)
    if not artifact_path.is_absolute():
        artifact_path = root / artifact_path
    if not artifact_path.exists():
        return False, f"the referenced artifact does not exist ({file_part})"

    if artifact_path.suffix.lower() != ".json":
        # Non-JSON evidence (e.g. a firmware serial log): require the fragment
        # to appear, or at minimum a non-empty file.
        try:
            text = artifact_path.read_text(errors="replace")
        except OSError as exc:
            return False, f"the referenced artifact is unreadable ({exc})"
        if fragment:
            if fragment not in text:
                return False, f"the referenced artifact has no '{fragment}' entry"
            return True, ""
        if not text.strip():
            return False, "the referenced artifact is empty"
        return True, ""

    try:
        artifact = json.loads(artifact_path.read_text())
    except (OSError, ValueError) as exc:
        return False, f"the referenced artifact is not readable JSON ({exc})"
    if not isinstance(artifact, dict):
        return False, "the referenced artifact is not a JSON object"

    results = _artifact_result_map(artifact)
    passing = {tid for tid, st in results.items() if st.strip().lower() in {"pass", "passed"}}

    if fragment:
        if fragment in passing:
            return True, ""
        if fragment in results:
            return False, (
                f"the referenced artifact records {fragment} as "
                f"'{results[fragment]}', not PASS"
            )
        return False, f"the referenced artifact has no '{fragment}' result"

    matching = {tid for tid in results if tid == path_id or tid.startswith(f"{path_id}-")}
    if not matching:
        return False, (
            f"the referenced artifact has no result for {path_id} "
            f"(found: {', '.join(sorted(results)) or 'nothing'})"
        )
    if matching & passing:
        return True, ""
    statuses = ", ".join(f"{tid}={results[tid]}" for tid in sorted(matching))
    return False, f"the referenced artifact does not record a PASS ({statuses})"


# ---------------------------------------------------------------------------
# Full invariant sweep
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# I2 (extended, S326): the block's open-debt list must be derived, not retyped
# ---------------------------------------------------------------------------

_DEBT_HEADING_RE = re.compile(r"^### (D-\d+)\b")
_BLOCK_DEBT_ID_RE = re.compile(r"\bD-(\d+)\b")


def _ledger_open_ids(project_root: Path) -> set[str]:
    """Ids whose FIRST '- **Status**:' line after their heading says OPEN.

    Both ledgers are read: DEBT-LEDGER.md for the legacy D-001..D-021 range and
    PBL-DEBT-LEDGER.md for D-100.., because a block's list covers whatever is open,
    regardless of which file records it.
    The first status line decides, since later ones are dated updates (D-130 has one).
    """
    open_ids: set[str] = set()
    for rel in ("docs/adr/DEBT-LEDGER.md", "docs/adr/PBL-DEBT-LEDGER.md"):
        path = project_root / rel
        if not path.exists():
            continue
        current = None
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            heading = _DEBT_HEADING_RE.match(line)
            if heading:
                current = heading.group(1)
                continue
            if current and line.startswith("- **Status**:"):
                if "OPEN" in line.upper():
                    open_ids.add(current)
                current = None
    return open_ids


def _latest_block_open_ids(trace_path: Path) -> set[str] | None:
    """The ids listed under the newest session block's 'Debt items still open' heading."""
    text = trace_path.read_text(encoding="utf-8", errors="replace")
    starts = [m.start() for m in re.finditer(r"^## Session", text, re.MULTILINE)]
    if not starts:
        return None
    block = text[starts[-1]:]
    section = re.search(
        r"^### Debt items still open[ \t]*$(.*?)(?=^### |\Z)",
        block, re.MULTILINE | re.DOTALL,
    )
    if not section:
        return None
    return {f"D-{n}" for n in _BLOCK_DEBT_ID_RE.findall(section.group(1))}


def assert_open_debt_list_matches_ledger(
    trace_path: Path, project_root: Path | None = None
) -> None:
    """S326: the newest block's open-debt list must match the ledgers, not be retyped.

    S324 found `D-210 (PBL route integration)` listed as open in every block since S303, while
    PBL-DEBT-LEDGER.md had it **CLOSED** with a commit grandfathered by the S149 orphan baseline.
    Nothing objected: the block format accepts any string under "Debt items still open", so a stale
    line propagated for twenty sessions. This compares the list against the ledger and names the
    symmetric difference, which is the same "derive it, don't restate it" rule the code invariants
    follow.

    Silent when the newest block has no such section (older blocks predate it) — the session-end
    quality invariant already covers a missing section.
    """
    if not trace_path.exists():
        return
    listed = _latest_block_open_ids(trace_path)
    if listed is None:
        return
    if project_root is None:
        project_root = Path(__file__).parent.parent.parent
    actual = _ledger_open_ids(project_root)
    phantom = sorted(listed - actual)
    missing = sorted(actual - listed)
    if phantom or missing:
        raise GraphViolationError(
            "I2",
            "open_debt_list",
            "the newest session block's open-debt list disagrees with the ledgers — "
            f"listed but CLOSED: {', '.join(phantom) if phantom else 'none'}; "
            f"OPEN but unlisted: {', '.join(missing) if missing else 'none'}",
            "Read the open set out of the ledgers rather than retyping it; D-210 was reported open "
            "for twenty sessions after it had been closed.",
        )



# ---------------------------------------------------------------------------
# I2 (extended, S327): a claimed closure must be a real one
# ---------------------------------------------------------------------------

# A block claims a closure in ONE explicit form: `- **D-132 — CLOSED** (commit_ref ...)`.
# Prose is deliberately not scanned: S119's block says "None. This session fixed live defects
# (D-119/D-120-adjacent behaviour)", which names two ids and closes neither. Requiring a form keeps
# prose free and still makes claims checkable.
_DEBT_CLOSED_CLAIM_RE = re.compile(
    r"^\s*[-*]\s*\*\*(D-\d+)\s*[—:-]\s*CLOSED", re.MULTILINE | re.IGNORECASE
)
_HEX_REF_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
_PATH_REF_RE = re.compile(
    r"\b((?:docs|agent|scripts|server|serverless|electron|firmware|\.devin)/[\w./-]+)"
)


def _latest_block_closed_claims(trace_path: Path) -> list[tuple[str, str]]:
    """(id, the claiming line) for each explicit CLOSED claim in the newest block."""
    text = trace_path.read_text(encoding="utf-8", errors="replace")
    starts = [m.start() for m in re.finditer(r"^## Session", text, re.MULTILINE)]
    if not starts:
        return []
    block = text[starts[-1]:]
    section = re.search(
        r"^### Debt items closed[ \t]*$(.*?)(?=^### |\Z)", block, re.MULTILINE | re.DOTALL
    )
    if not section:
        return []
    # The LINE, not the match: the regex stops at "CLOSED", while the commit and artifact a claim
    # must justify are cited after it. Returning group(0) made the evidence invisible — the guard
    # silently had nothing to verify, which its own test caught.
    claims: list[tuple[str, str]] = []
    for line in section.group(1).splitlines():
        m = _DEBT_CLOSED_CLAIM_RE.match(line)
        if m:
            claims.append((m.group(1), line.strip()))
    return claims


def _orphan_baseline(project_root: Path) -> set[str]:
    path = project_root / ".devin" / "graph" / "orphaned-commit-refs.txt"
    if not path.exists():
        return set()
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip() and not line.startswith("#")
    }


def assert_claimed_closures_are_real(trace_path: Path, project_root: Path | None = None) -> None:
    """S327: every closure a block CLAIMS must be CLOSED in the ledger, with resolving evidence.

    The block's "Debt items closed" section used to accept anything, so a session could record a
    closure the ledger never made — the mirror of S326's stale-open problem. The ledger
    already demands commit_ref + artifact_ref of itself (I2); this demands the same of the
    block that reports it.
    """
    if not trace_path.exists():
        return
    claims = _latest_block_closed_claims(trace_path)
    if not claims:
        return
    if project_root is None:
        project_root = Path(__file__).parent.parent.parent
    closed = _ledger_open_ids(project_root)  # cheap parse; subtract below for the CLOSED side
    ledger_closed: set[str] = set()
    for rel in ("docs/adr/DEBT-LEDGER.md", "docs/adr/PBL-DEBT-LEDGER.md"):
        path = project_root / rel
        if not path.exists():
            continue
        current = None
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            heading = _DEBT_HEADING_RE.match(line)
            if heading:
                current = heading.group(1)
                continue
            if current and line.startswith("- **Status**:"):
                if "CLOSED" in line.upper():
                    ledger_closed.add(current)
                current = None
    orphans = _orphan_baseline(project_root)
    problems: list[str] = []
    for debt_id, line in claims:
        if debt_id not in ledger_closed:
            state = "OPEN" if debt_id in closed else "absent from both ledgers"
            problems.append(f"{debt_id} is claimed CLOSED in the block but is {state}")
        for hexref in _HEX_REF_RE.findall(line):
            if hexref in orphans:
                continue
            resolved = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", f"{hexref}^{{commit}}"],
                cwd=str(project_root), capture_output=True, text=True,
            )
            if resolved.returncode != 0:
                problems.append(
                    f"{debt_id}: cited commit {hexref} does not resolve and is not in the "
                    "orphaned-refs baseline"
                )
        for rel_path in _PATH_REF_RE.findall(line):
            # A sentence ends "artifact docs/adr/x.md." - the full stop is punctuation,
            # not part of the path.
            stripped = rel_path.rstrip(".,;:)")
            if stripped and not (project_root / stripped).exists():
                problems.append(f"{debt_id}: cited artifact {stripped} does not exist")
    if problems:
        raise GraphViolationError(
            "I2", "claimed_closures", "; ".join(problems),
            "A closure the ledger does not record is a claim, not a close. Cite the commit and the "
            "artifact, and only after the ledger records them.",
        )


def assert_all_invariants(graph: dict | None = None) -> list[str]:
    """Run all invariant checks and return a list of violation messages.

    Does NOT raise — collects all violations and returns them.
    Useful for a pre-flight check before starting work.
    """
    if graph is None:
        graph = load_graph()

    violations = []
    project_root = Path(__file__).parent.parent.parent

    # S321 — vacuity guard. Every invariant below is satisfied by an EMPTY graph: I1 and I2 iterate
    # over node lists, and I3-I7 only run when the files they read exist. A spec with no nodes would
    # therefore print "All invariants pass" without examining anything. That is the same defect as
    # S318 (empty scan range), S319 (zero discovered tests) and S320 (empty gate scope):
    # a check must
    # report on what it EXAMINED, not only on what it found. So the counts are asserted first, and
    # they are asserted here rather than in each invariant so no future invariant can forget.
    phases = get_phase_nodes(graph)
    debt_items = get_debt_items(graph)
    try:
        enforcement_paths = get_enforcement_paths(graph)
    except Exception:  # a malformed spec is I3's business, not the vacuity guard's
        enforcement_paths = None
    for label, items in (
        ("phase nodes (I1)", phases),
        ("debt items (I2)", debt_items),
    ):
        if not items:
            violations.append(
                f"{label}: the graph declares none, so every invariant over them is satisfied "
                f"vacuously — an empty graph is not a passing graph"
            )
    if enforcement_paths is not None and not enforcement_paths:
        violations.append(
            "enforcement paths (I3): the graph declares none, so the status check examines nothing"
        )

    # I1: Check all phase dependencies
    for phase in phases:
        try:
            assert_phase_deps_met(graph, phase["id"])
        except GraphViolationError as e:
            violations.append(str(e))

    # I2: Check all closed debt items have evidence
    for debt in debt_items:
        try:
            assert_debt_close_has_evidence(debt)
        except GraphViolationError as e:
            violations.append(str(e))

    # I2 (extended): the block's open-debt list must match the ledgers (S326)
    trace_path = project_root / ".devin" / "graph" / "trace.md"
    try:
        assert_open_debt_list_matches_ledger(trace_path)
    except GraphViolationError as e:
        violations.append(str(e))

    # I2 (extended): every closure the block CLAIMS must be real (S327)
    try:
        assert_claimed_closures_are_real(trace_path, project_root)
    except GraphViolationError as e:
        violations.append(str(e))

    # I3: Check enforcement path statuses are valid and consistent
    try:
        assert_enforcement_path_status(graph)
    except GraphViolationError as e:
        violations.append(str(e))

    # I4: Check session trace (non-fatal if no session in progress)
    trace_path = project_root / ".devin" / "graph" / "trace.md"
    if trace_path.exists():
        try:
            assert_session_closed_with_trace(trace_path)
        except GraphViolationError as e:
            violations.append(str(e))

    # I4 (extended): Check current-state.md is also updated
    current_state_path = project_root / ".devin" / "graph" / "current-state.md"
    if current_state_path.exists():
        try:
            assert_current_state_updated(current_state_path)
        except GraphViolationError as e:
            violations.append(str(e))

    # I4 (compactness): Check current-state.md hasn't bloated with old sessions
    if current_state_path.exists():
        try:
            assert_current_state_compact(current_state_path)
        except GraphViolationError as e:
            violations.append(str(e))

    # I4 (strengthened): Check session-end block has content under each section
    if trace_path.exists():
        try:
            assert_session_end_quality(trace_path)
        except GraphViolationError as e:
            violations.append(str(e))

    # I5 (strengthened): Check RULE-ZERO entry has file paths + findings
    if trace_path.exists():
        try:
            assert_rule_zero_quality(trace_path)
        except GraphViolationError as e:
            violations.append(str(e))

    # I6: Check orchestrator knows all phases
    orchestrator_path = project_root / ".devin" / "orchestration" / "orchestrator.sh"
    try:
        assert_orchestrator_knows_all_phases(graph, orchestrator_path)
    except GraphViolationError as e:
        violations.append(str(e))

    # I7: Check completion markers have artifacts
    results_dir = project_root / ".devin" / "orchestration" / "results"
    try:
        assert_complete_phases_have_artifacts(results_dir)
    except GraphViolationError as e:
        violations.append(str(e))

    # I7 (strengthened): Check .complete files have commit hash + test count
    try:
        assert_artifact_quality(results_dir)
    except GraphViolationError as e:
        violations.append(str(e))

    return violations


# ---------------------------------------------------------------------------
# Convergence report (Path A: surface the real gaps, don't just assert state)
# ---------------------------------------------------------------------------


def report_convergence(graph: dict | None = None) -> dict:
    """Compute the project's convergence state — what's done vs. what's left.

    This is NOT an assertion (it never raises). It's a reporting function that
    surfaces the real remaining work, which the declared status ("all phases
    COMPLETE, all debt CLOSED") can obscure.

    The three convergence dimensions:
      1. Phases:       all 17 must be COMPLETE
      2. Debt:         all debt items must be CLOSED
      3. Enforcement:  all 13 paths must be verified-on-hardware (a sandbox/VM run is not that)

    The project is "converged" only when all three reach 100%. Right now
    enforcement paths are the gap — most are verified-in-unit-test only.
    """
    if graph is None:
        graph = load_graph()

    phases = get_phase_nodes(graph)
    debts = get_debt_items(graph)
    enforcement = get_enforcement_paths(graph)

    phases_complete = sum(1 for p in phases if p.get("status") == "COMPLETE")
    debts_closed = sum(1 for d in debts if d.get("status") == "CLOSED")
    enforce_on_hw = sum(1 for e in enforcement if e.get("status") == "verified-on-hardware")
    enforce_in_sandbox = sum(1 for e in enforcement if e.get("status") == "verified-in-sandbox")
    enforce_in_unit = sum(1 for e in enforcement if e.get("status") == "verified-in-unit-test")
    enforce_unverified = sum(1 for e in enforcement if e.get("status") == "unverified")
    # S264: a path can be short of hardware verification *by decision* rather than by pending work.
    # Reporting the two together let "11/13" read as "two more runs to go", which is false for the
    # pair that would need a sacrificial machine and vendor recovery.
    enforce_by_design = [e for e in enforcement if e.get("verification_ceiling")]

    # The enforcement paths that still need hardware verification
    enforce_gap = [
        {
            "id": e["id"],
            "name": e.get("name", ""),
            "status": e.get("status", "?"),
            "risk_notes": e.get("risk_notes", ""),
            "verification_ceiling": e.get("verification_ceiling", ""),
        }
        for e in enforcement
        if e.get("status") != "verified-on-hardware"
    ]

    converged = (
        phases_complete == len(phases)
        and debts_closed == len(debts)
        and enforce_on_hw == len(enforcement)
    )

    return {
        "phases": {"complete": phases_complete, "total": len(phases)},
        "debt": {"closed": debts_closed, "total": len(debts)},
        "enforcement": {
            "on_hardware": enforce_on_hw,
            "in_sandbox": enforce_in_sandbox,
            "in_unit_test": enforce_in_unit,
            "unverified": enforce_unverified,
            "by_design": len(enforce_by_design),
            "total": len(enforcement),
        },
        "enforcement_gap": enforce_gap,
        "converged": converged,
    }


def print_convergence_report() -> None:
    """Print a human-readable convergence report to stdout."""
    report = report_convergence()

    print("=== Graph Convergence Report ===")
    print()
    print(f"  Phases:       {report['phases']['complete']}/{report['phases']['total']} COMPLETE")
    print(f"  Debt:         {report['debt']['closed']}/{report['debt']['total']} CLOSED")
    print(
        f"  Enforcement:  {report['enforcement']['on_hardware']}/{report['enforcement']['total']} "
        f"verified-on-hardware"
    )
    by_design = report["enforcement"]["by_design"]
    print(
        f"                {report['enforcement']['in_unit_test']} verified-in-unit-test, "
        f"{report['enforcement']['unverified']} unverified"
        + (f" ({by_design} of the unit-tested ones are NOT hardware-verifiable by decision)"
           if by_design else "")
    )
    print()

    if report["converged"]:
        print("  ✓ Project CONVERGED — all dimensions at 100%.")
    else:
        print("  ✗ Project NOT CONVERGED — remaining gaps:")
        print()
        if report["phases"]["complete"] < report["phases"]["total"]:
            pending = report["phases"]["total"] - report["phases"]["complete"]
            print(f"     • {pending} phase(s) not COMPLETE")
        if report["debt"]["closed"] < report["debt"]["total"]:
            open_debt = report["debt"]["total"] - report["debt"]["closed"]
            print(f"     • {open_debt} debt item(s) not CLOSED")
        if report["enforcement"]["on_hardware"] < report["enforcement"]["total"]:
            gap = report["enforcement"]["total"] - report["enforcement"]["on_hardware"]
            print(f"     • {gap} enforcement path(s) need hardware verification:")
            for e in report["enforcement_gap"]:
                print(f"         - {e['id']:12} {e['name']:30} status={e['status']}")
                if e["risk_notes"]:
                    print(f"           notes: {e['risk_notes'][:80]}")
    print()
    print(f"Timestamp: {datetime.now(UTC).isoformat()}")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Graph invariant assertion engine")
    parser.add_argument(
        "--assert-phase-deps",
        metavar="PHASE_ID",
        help=(
            "Assert that a single phase's dependencies are met (e.g., P3). "
            "Exits 0 if OK, 1 if violated."
        ),
    )
    parser.add_argument(
        "--full-sweep",
        action="store_true",
        help="Run all invariant checks (default if no other flag given).",
    )
    parser.add_argument(
        "--convergence",
        action="store_true",
        help="Print convergence report (phases, debt, enforcement gaps). Never raises.",
    )
    args = parser.parse_args()

    if args.convergence:
        print_convergence_report()
        sys.exit(0)
    elif args.assert_phase_deps:
        # Single-phase dependency check
        phase_id = args.assert_phase_deps
        graph = load_graph()
        try:
            assert_phase_deps_met(graph, phase_id)
            print(f"  ✓ {phase_id}: dependencies met.")
            sys.exit(0)
        except GraphViolationError as e:
            print(f"  ✗ {phase_id}: {e}")
            sys.exit(1)
    else:
        # Full sweep (default)
        print("=== Graph Invariant Sweep ===")
        print()

        violations = assert_all_invariants()

        if not violations:
            print("  ✓ All invariants pass.")
        else:
            print(f"  ✗ {len(violations)} violation(s) found:")
            print()
            for v in violations:
                print("  ---")
                print(f"  {v}")
                print()

        print()
        print(f"Timestamp: {datetime.now(UTC).isoformat()}")
        sys.exit(0 if not violations else 1)
