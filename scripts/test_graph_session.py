#!/usr/bin/env python3
"""
test_graph_session.py — Unit tests for scripts/graph_session.py

Tests the session lifecycle tool that makes current-state.md a generated
artifact and rotates old trace.md sessions to archives.

Run: python3 scripts/test_graph_session.py
"""

import contextlib
import importlib
import io
import sys
import tempfile
import textwrap
from pathlib import Path

# pyyaml is installed in agent/.venv, not on this interpreter's path, so a top-level import
# is unresolvable to a static analyser; the repo resolves it dynamically (same as pytest in
# scripts/test_cross_surface_contract.py).
yaml = importlib.import_module("yaml")

# Add scripts dir to path
_SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS_DIR))

# Deliberately after the sys.path insert above: graph_session lives in this directory.
from graph_session import (
    _MAX_LINES,
    _maybe_auto_consolidate_decay,
    archive_trace,
    close_session,
    extract_latest_session,
    extract_state_sections,
    fit_to_cap,
    generate_convergence_status,
    generate_current_state,
    parse_trace_sessions,
)

# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

SAMPLE_TRACE = textwrap.dedent("""\
# trace.md — Cross-Session Context Trace

> This file persists context across agent sessions.

---

## Session 2026-08-01 — First session

### Fog cleared
- Something was learned.

### Fog remaining
- Something is still unknown.

### Debt items closed
None.

### Debt items still open
None.

### Blockers
- None.

### Next session opening
Do the next thing.

---

## Session 2026-08-02 — Second session

### RULE-ZERO — Understanding logged before code changes
- **Read**: `src/main.py` — the main entry point
- **Read**: `src/utils.py` — utility functions
- **Finding**: The code works.

### Fog cleared
- More was learned.

### Fog remaining
- Less is unknown.

### Debt items closed
None.

### Debt items still open
None.

### Blockers
- None.

### Next session opening
Do the final thing.

---
""")

SAMPLE_GRAPH_SPEC = textwrap.dedent("""\
# GRAPH-SPEC.yaml

phase_nodes:
  - id: P0
    status: COMPLETE
  - id: P1
    status: COMPLETE

enforcement_paths:
  - id: E-ENCRYPT
    name: file-encryption
    status: verified-on-hardware
    hardware_artifact_ref: "agent/test.json"
    risk_notes: "Verified"
  - id: E-DECRYPT
    name: file-decryption
    status: verified-in-unit-test
    risk_notes: "Needs hardware"

debt_items:
  - id: D-001
    status: CLOSED
    description: "First debt"
  - id: D-002
    status: CLOSED
    description: "Second debt"
""")


def _make_test_env():
    """Create a temp directory with trace.md and GRAPH-SPEC.yaml."""
    tmp = tempfile.mkdtemp(prefix="graph-session-test-")
    graph_dir = Path(tmp) / ".devin" / "graph"
    graph_dir.mkdir(parents=True)
    trace_path = graph_dir / "trace.md"
    graph_spec_path = graph_dir / "GRAPH-SPEC.yaml"
    current_state_path = graph_dir / "current-state.md"
    trace_path.write_text(SAMPLE_TRACE)
    graph_spec_path.write_text(SAMPLE_GRAPH_SPEC)
    return tmp, trace_path, graph_spec_path, current_state_path, graph_dir


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

_passed = 0
_failed = 0


def check(name: str, condition: bool, detail: str = ""):
    """Custom assert helper — prints progress and raises on failure.

    Using ``check`` (not ``test``) so pytest doesn't mis-collect this as a
    test function. Raises ``AssertionError`` on failure so pytest-collected
    ``test_*`` functions actually fail when conditions are false.
    """
    global _passed, _failed
    if condition:
        _passed += 1
        print(f"  ✓ {name}")
    else:
        _failed += 1
        print(f"  ✗ {name} {detail}")
        raise AssertionError(f"{name} {detail}")


def test_parse_trace_sessions():
    """parse_trace_sessions should find all session blocks."""
    sessions = parse_trace_sessions(SAMPLE_TRACE)
    check(
        "parse_trace_sessions finds 2 sessions",
        len(sessions) == 2,
        f"got {len(sessions)}",
    )
    check(
        "first session header correct",
        "First session" in sessions[0]["header"],
        f"got '{sessions[0]['header']}'",
    )
    check(
        "second session header correct",
        "Second session" in sessions[1]["header"],
        f"got '{sessions[1]['header']}'",
    )
    check(
        "session bodies are non-empty",
        len(sessions[0]["body"]) > 0 and len(sessions[1]["body"]) > 0,
    )


def test_extract_latest_session():
    """extract_latest_session should return the last session block."""
    latest = extract_latest_session(SAMPLE_TRACE)
    check(
        "extract_latest_session returns second session",
        "Second session" in latest,
        f"got: {latest[:50]}",
    )
    check("extract_latest_session includes Fog cleared", "Fog cleared" in latest)
    check(
        "extract_latest_session includes Next session opening",
        "Next session opening" in latest,
    )


def test_generate_current_state():
    """generate_current_state should produce a compact file with no Previous session blocks."""
    _tmp, trace_path, graph_spec_path, current_state_path, _ = _make_test_env()
    lines = generate_current_state(trace_path, graph_spec_path, current_state_path)
    content = current_state_path.read_text()

    check(
        "generate_current_state returns positive line count", lines > 0, f"got {lines}"
    )
    check("generated file has Latest session header", "## Latest session" in content)
    check(
        "generated file has NO Previous session blocks",
        "## Previous session" not in content,
    )
    check("generated file has convergence status", "## Convergence status" in content)
    check("generated file has enforcement path table", "E-DECRYPT" in content)
    check("generated file has open debt items section", "## Open debt items" in content)
    check("generated file has quick reference", "## Quick reference" in content)
    check("generated file is compact (< 200 lines)", lines < 200, f"got {lines} lines")
    check("generated file mentions it is generated", "GENERATED" in content)


def _write_trace(trace_path, body):
    trace_path.write_text(
        "# trace.md\n\n---\n\n## Session 2026-08-02 — Only session\n\n" + body + "\n"
    )


def test_generate_current_state_excludes_transcript_sections():
    """Implementation logs and RULE-ZERO reading lists must not reach current-state.

    Regression: the generator copied the whole latest block, so every addendum
    inflated the file until it broke the 300-line compactness invariant (twice in
    one session). The file carries state, not a transcript.
    """
    _tmp, trace_path, graph_spec_path, current_state_path, _ = _make_test_env()
    _write_trace(
        trace_path,
        textwrap.dedent("""        ### RULE-ZERO
        - **Read**: `a.py`, `b.py` (a very long reading list that belongs in trace.md)
        - **Finding**: something long.

        ### IMPLEMENT
        - Changed twelve files; this paragraph is deliberately verbose because it is
          the kind of text that used to be copied into current-state.md verbatim.

        ### Fog cleared
        - Short and useful.

        ### Next session opening
        Do the next thing.
        """),
    )
    generate_current_state(trace_path, graph_spec_path, current_state_path)
    content = current_state_path.read_text()

    # Assert on the sections, not the words: the file's own preamble explains
    # that RULE-ZERO/IMPLEMENT stay in trace.md, so the bare words do appear.
    check("RULE-ZERO section is excluded", "### RULE-ZERO" not in content)
    check("IMPLEMENT section is excluded", "### IMPLEMENT" not in content)
    check("state sections are kept", "Fog cleared" in content)
    check("next session opening is kept", "Next session opening" in content)
    check(
        "file stays small",
        len(content.splitlines()) < 150,
        f"got {len(content.splitlines())} lines",
    )


def test_extract_state_sections_whitelist():
    """Only whitelisted headings are returned, in written order."""
    body = textwrap.dedent("""        ### RULE-ZERO
        x

        ### Fog remaining
        a

        ### IMPLEMENT
        y

        ### Blockers
        b
        """)
    sections = extract_state_sections(body)
    headings = [h for h, _ in sections]
    check(
        "whitelist keeps only state headings",
        headings == ["Fog remaining", "Blockers"],
        f"got {headings}",
    )


def test_fit_to_cap_drops_optional_sections_before_required():
    """Session artifacts / failure attribution / verify go first under pressure."""
    sections = [
        ("Failure attribution", "### Failure attribution\n" + "x\n" * 40),
        ("Verify", "### VERIFY\n" + "y\n" * 40),
        ("Fog remaining", "### Fog remaining\n- short"),
        ("Next session opening", "### Next session opening\n- next"),
    ]
    out = fit_to_cap(sections, budget=20)
    # The marker names the dropped sections, so assert the sections themselves are
    # gone rather than the words (which legitimately appear in the disclosure).
    check(
        "optional sections dropped first",
        "### VERIFY" not in out and "### Failure attribution" not in out,
        out[:120],
    )
    check(
        "required sections survive",
        "Fog remaining" in out and "Next session opening" in out,
    )
    check("a marker explains the drop", "trace.md" in out)


def test_generate_current_state_never_breaches_the_compactness_cap():
    """Even a pathological block cannot push the file past the invariant limit."""
    _tmp, trace_path, graph_spec_path, current_state_path, _ = _make_test_env()
    huge = "\n".join(f"- bullet {i} with some words to take space" for i in range(400))
    _write_trace(
        trace_path, "### Fog remaining\n" + huge + "\n\n### Next session opening\n- x\n"
    )
    lines = generate_current_state(trace_path, graph_spec_path, current_state_path)
    content = current_state_path.read_text()

    check(
        "authoring cannot breach the 300-line invariant", lines <= 300, f"got {lines}"
    )
    check(
        "stays within the generator's own budget",
        lines <= _MAX_LINES + 40,
        f"got {lines}",
    )
    check("truncation is disclosed", "trace.md" in content)
    check("the required sections still hold", "Fog remaining" in content)


def test_archive_trace():
    """archive_trace should move old sessions to archive files."""
    _tmp, trace_path, _graph_spec_path, _current_state_path, graph_dir = (
        _make_test_env()
    )

    # Add more sessions to trigger archival (need > keep sessions)
    content = trace_path.read_text()
    for i in range(3, 8):
        content += f"\n## Session 2026-08-{i:02d} — Session {i}\n\n"
        content += "### Fog cleared\n- Done.\n\n"
        content += "### Fog remaining\n- Unknown.\n\n"
        content += "### Debt items closed\nNone.\n\n"
        content += "### Debt items still open\nNone.\n\n"
        content += "### Blockers\n- None.\n\n"
        content += "### Next session opening\nNext.\n\n---\n\n"
    trace_path.write_text(content)

    original_lines = content.count("\n")
    archive_name = archive_trace(trace_path, graph_dir, threshold=50, keep=3)

    check(
        "archive_trace returns archive filename",
        archive_name is not None,
        f"got {archive_name}",
    )
    check(
        "archive file was created",
        (graph_dir / archive_name).exists() if archive_name else False,
    )

    new_content = trace_path.read_text()
    new_lines = new_content.count("\n")
    check(
        "trace.md shrunk after archival",
        new_lines < original_lines,
        f"was {original_lines}, now {new_lines}",
    )

    remaining_sessions = parse_trace_sessions(new_content)
    check(
        "trace.md has exactly `keep` sessions after archival",
        len(remaining_sessions) == 3,
        f"got {len(remaining_sessions)}",
    )

    assert archive_name is not None, "archive_trace returned no archive name"
    archive_content = (graph_dir / archive_name).read_text()
    archived_sessions = parse_trace_sessions(archive_content)
    check(
        "archive file has the archived sessions",
        len(archived_sessions) >= 4,
        f"got {len(archived_sessions)}",
    )


def test_archive_trace_no_archival_needed():
    """archive_trace should return None when trace is under threshold."""
    _tmp, trace_path, _graph_spec_path, _current_state_path, graph_dir = (
        _make_test_env()
    )
    result = archive_trace(trace_path, graph_dir, threshold=10000, keep=5)
    check("archive_trace returns None when under threshold", result is None)


def test_close_session():
    """close_session should append to trace and regenerate current-state."""
    _tmp, trace_path, graph_spec_path, current_state_path, _ = _make_test_env()

    new_block = textwrap.dedent("""\
    ## Session: 2026-08-03 — New session

    ### RULE-ZERO — Understanding logged before code changes
    - **Read**: `src/new.py` — new file
    - **Finding**: New finding.

    ### Fog cleared
- New thing learned.

    ### Fog remaining
- Still unknown.

    ### Debt items closed
None.

    ### Debt items still open
None.

    ### Blockers
- None.

    ### Next session opening
Do more.
    """)

    original_content = trace_path.read_text()
    original_session_count = len(parse_trace_sessions(original_content))

    success = close_session(new_block, trace_path, current_state_path, graph_spec_path)

    check("close_session returns True", success)
    new_content = trace_path.read_text()
    new_session_count = len(parse_trace_sessions(new_content))
    check(
        "trace.md has one more session after close_session",
        new_session_count == original_session_count + 1,
        f"was {original_session_count}, now {new_session_count}",
    )

    state_content = current_state_path.read_text()
    check(
        "current-state.md regenerated with new latest session",
        "New session" in state_content,
    )
    check(
        "current-state.md has no Previous session blocks",
        "## Previous session" not in state_content,
    )


def test_generate_current_state_missing_trace():
    """generate_current_state should return 1 (error) when trace.md missing."""
    result = generate_current_state(
        trace_path=Path("/nonexistent/trace.md"),
        graph_spec_path=Path("/nonexistent/spec.yaml"),
        output_path=Path(tempfile.mkdtemp(prefix="graph-out-")) / "out.md",
    )
    check("generate_current_state returns 1 on missing trace", result == 1)


# ---------------------------------------------------------------------------
# S264: a path that cannot be hardware-verified must not read as pending work
# ---------------------------------------------------------------------------


def test_a_path_with_a_verification_ceiling_is_not_reported_as_pending():
    """A ceiling is a decision; the generated convergence text must say so.

    Before S264 the generator pooled every non-hardware path into one list headed "still need
    hardware verification", so two paths that would each need a sacrificial machine read as a
    queue of two more runs. This pins the split: by-design paths get their own table, and are
    excluded from the "still need" list.
    """
    spec = textwrap.dedent("""\
        phase_nodes:
          - id: P0
            status: COMPLETE
        enforcement_paths:
          - id: E-ENCRYPT
            name: file-encryption
            status: verified-on-hardware
            hardware_artifact_ref: "agent/test.json"
            risk_notes: "Verified"
          - id: E-BCD
            name: bcd-lockdown
            status: verified-in-unit-test
            risk_notes: "Rewrites boot config"
            verification_ceiling: >-
              NOT hardware-verified by decision: a failed run disables the recovery path
          - id: E-DECRYPT
            name: file-decryption
            status: verified-in-unit-test
            risk_notes: "Needs hardware"
        debt_items:
          - id: D-001
            status: CLOSED
            description: "First debt"
        """)
    graph = yaml.safe_load(spec)

    text = generate_convergence_status(graph)

    assert "documented verification ceiling" in text
    assert "E-BCD" in text
    # The ceiling reason is carried through, not just the id.
    assert "disables the recovery path" in text
    # And the genuinely-pending path keeps the old heading.
    assert "still need hardware verification" in text
    pending_section = text.split("still need hardware verification")[1]
    assert "E-DECRYPT" in pending_section
    assert "E-BCD" not in pending_section


def test_all_by_design_paths_are_not_claimed_as_hardware_verified():
    """The real spec must not carry a ceiling on something it also calls hardware-verified."""
    spec_path = (
        Path(__file__).resolve().parent.parent / ".devin" / "graph" / "GRAPH-SPEC.yaml"
    )
    graph = yaml.safe_load(spec_path.read_text())
    contradictory = [
        p["id"]
        for p in graph["enforcement_paths"]
        if p.get("verification_ceiling") and p.get("status") == "verified-on-hardware"
    ]
    assert contradictory == [], (
        f"paths claiming both a ceiling and hardware verification: {contradictory}"
    )


# ---------------------------------------------------------------------------
# S378: a session closed against another tree must not rewrite this checkout's memory store
# ---------------------------------------------------------------------------


def _memory_store_snapshot() -> list[tuple[str, int, int]]:
    """Every file under .devin/memory with size and mtime — the "nothing was rewritten" proof."""
    root = Path(__file__).resolve().parent.parent / ".devin" / "memory"
    if not root.exists():
        return []
    return sorted(
        (str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns)
        for p in root.rglob("*")
        if p.is_file()
    )


def test_auto_consolidate_refuses_a_foreign_trace():
    """A trace under a temp tree must not trigger consolidate/decay on the real store.

    The failure this pins: `close_session` was called six times per suite run with temp paths,
    read the REAL `.devin/memory/raw` (350 captures — a multiple of 5 and 10), and ran the real
    `memory.py`, rewriting 32 tracked paths. A `git add -A` after a test run would have committed
    them, which is how `.devin/brain/.beliefs.lock` got committed once already.
    """
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        raw = tmp / ".devin" / "memory" / "raw"
        raw.mkdir(parents=True)
        for i in range(5):
            (raw / f"sess-{i:03d}.md").write_text("x", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            _maybe_auto_consolidate_decay(tmp / ".devin" / "graph" / "trace.md")
        output = buf.getvalue()
    check(
        "a foreign trace triggers no consolidate/decay",
        "[memory]" not in output,
        output,
    )


def test_close_session_leaves_the_real_memory_store_untouched():
    """The regression itself: six close_session calls per run left tracked files modified."""
    before = _memory_store_snapshot()
    _tmp, trace_path, graph_spec_path, current_state_path, _ = _make_test_env()
    block = textwrap.dedent("""\
    ## Session: 2026-08-04 — Memory isolation

    ### RULE-ZERO — Understanding logged before code changes
    - **Read**: `scripts/graph_session.py` — the memory hook
    - **Finding**: a temp trace still ran the real store's jobs.

    ### Fog cleared
- Nothing.

    ### Fog remaining
- Nothing.

    ### Debt items closed
None.

    ### Debt items still open
None.

    ### Blockers
- None.

    ### Next session opening
Continue.
    """)
    check(
        "close_session succeeds on a foreign trace",
        close_session(block, trace_path, current_state_path, graph_spec_path),
    )
    after = _memory_store_snapshot()
    check(
        "the real memory store is byte- and mtime-identical",
        before == after,
        f"{len(before)} files before, {len(after)} after; "
        f"changed: {sorted({p for p, *_ in before} ^ {p for p, *_ in after})[:5]}",
    )


# ---------------------------------------------------------------------------
# Runner — must stay at the END of this file
# ---------------------------------------------------------------------------
# S378: this block used to sit in the middle and call sys.exit(), so every test defined after it
# was collected by pytest and never run by `make test-scripts` (which executes the file directly):
# 11 discovered versus 13 collected. The discovery is kept hand-rolled rather than delegating to
# script_test_runner because test_gate_guards.py asserts the NO TESTS DISCOVERED line below — a
# suite that runs nothing must not be able to report success, whatever runner it uses.
if __name__ == "__main__":
    _tests = [
        (name, fn)
        for name, fn in sorted(globals().items())
        if name.startswith("test_") and callable(fn)
    ]
    print("=== test_graph_session.py ===")
    print(f"    {len(_tests)} tests discovered")
    if not _tests:
        print("  NO TESTS DISCOVERED — discovery is broken; refusing to report success")
        sys.exit(1)
    print()
    for _name, _fn in _tests:
        _fn()
    print()
    print(f"  {_passed} passed, {_failed} failed")
    sys.exit(0 if _failed == 0 else 1)
