"""Tests for graph_assert.py quality assertions (Goodhart's Law defense).

Tests the strengthened I4, I5, I7 assertions that check for structural
quality minimums, not just presence. Each test has a pass case and a fail
case to verify the assertion catches shallow compliance.

Debt items covered:
- D-006: Graph spec + assertion engine — these tests verify the
  strengthened assertions (Q1 Goodhart's Law defense) that were added
  on top of the original I4/I5/I7 invariant checks.
"""

import importlib.util
import json
from pathlib import Path

import pytest

_GRAPH_DIR = Path(__file__).resolve().parent.parent.parent / ".devin" / "graph"
spec = importlib.util.spec_from_file_location("graph_assert", _GRAPH_DIR / "graph_assert.py")
assert spec is not None and spec.loader is not None
_graph_assert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_graph_assert)
GraphViolationError = _graph_assert.GraphViolationError
artifact_supports_claim = _graph_assert.artifact_supports_claim
assert_all_invariants = _graph_assert.assert_all_invariants
assert_artifact_quality = _graph_assert.assert_artifact_quality
assert_claimed_closures_are_real = _graph_assert.assert_claimed_closures_are_real
assert_debt_close_has_evidence = _graph_assert.assert_debt_close_has_evidence
assert_enforcement_path_status = _graph_assert.assert_enforcement_path_status
assert_open_debt_list_matches_ledger = _graph_assert.assert_open_debt_list_matches_ledger
assert_orchestrator_knows_all_phases = _graph_assert.assert_orchestrator_knows_all_phases
assert_phase_deps_met = _graph_assert.assert_phase_deps_met
assert_rule_zero_quality = _graph_assert.assert_rule_zero_quality
assert_session_end_quality = _graph_assert.assert_session_end_quality


class TestI5RuleZeroQuality:
    """I5 strengthened: RULE-ZERO must have >=2 file paths + >=1 Finding/Read line."""

    def test_passes_with_good_rule_zero(self, tmp_path):
        """Good RULE-ZERO: 2+ file paths + Finding line."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "## Session\n"
            "### RULE-ZERO — Understanding logged before code changes\n"
            "- **Read**: `src/main.py` (100 lines)\n"
            "- **Read**: `src/utils.py` (50 lines)\n"
            "- **Finding**: The code uses pattern X\n"
        )
        assert_rule_zero_quality(trace)  # should not raise

    def test_fails_with_no_file_paths(self, tmp_path):
        """Shallow RULE-ZERO: no file path references."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "## Session\n"
            "### RULE-ZERO — Understanding logged before code changes\n"
            "I read the code and understood it.\n"
        )
        try:
            assert_rule_zero_quality(trace)
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I5" in str(e)
            assert "file path" in str(e).lower()

    def test_fails_with_only_one_file_path(self, tmp_path):
        """Insufficient RULE-ZERO: only 1 file path."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "## Session\n"
            "### RULE-ZERO — Understanding logged before code changes\n"
            "- **Read**: `src/main.py` (100 lines)\n"
        )
        try:
            assert_rule_zero_quality(trace)
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I5" in str(e)
            assert "1" in str(e)

    def test_fails_with_no_finding_line(self, tmp_path):
        """RULE-ZERO with file paths but no Finding/Read line."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "## Session\n"
            "### RULE-ZERO — Understanding logged before code changes\n"
            "- `src/main.py`\n"
            "- `src/utils.py`\n"
        )
        try:
            assert_rule_zero_quality(trace)
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I5" in str(e)
            assert "Finding" in str(e) or "Read" in str(e)

    def test_uses_last_rule_zero_entry(self, tmp_path):
        """When multiple RULE-ZERO entries exist, check the last one."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "### RULE-ZERO — Old session\n"
            "- **Read**: `src/old.py`\n"
            "- **Read**: `src/old2.py`\n"
            "- **Finding**: old finding\n"
            "\n---\n\n"
            "### RULE-ZERO — New session\n"
            "- **Read**: `src/new.py`\n"
        )
        try:
            assert_rule_zero_quality(trace)
            raise AssertionError("Should have raised — last entry has only 1 file path")
        except GraphViolationError as e:
            assert "I5" in str(e)
            assert "1" in str(e)


class TestI4SessionEndQuality:
    """I4 strengthened: each session-end section must have >=1 line of content."""

    def test_passes_with_all_sections_populated(self, tmp_path):
        """Good session-end block: all 6 sections have content."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "### Fog cleared\n"
            "- Found the bug in line 42\n"
            "### Fog remaining\n"
            "- Unsure about edge case X\n"
            "### Debt items closed\n"
            "None\n"
            "### Debt items still open\n"
            "None\n"
            "### Blockers\n"
            "None\n"
            "### Next session\n"
            "Fix the bug in line 42\n"
        )
        assert_session_end_quality(trace)  # should not raise

    def test_fails_with_empty_section(self, tmp_path):
        """Shallow session-end: one section has no content."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "### Fog cleared\n"
            "- Found the bug\n"
            "### Fog remaining\n"
            "- Unsure about X\n"
            "### Debt items closed\n"
            "None\n"
            "### Debt items still open\n"
            "None\n"
            "### Blockers\n"
            "\n"
            "### Next session\n"
            "Fix the bug\n"
        )
        try:
            assert_session_end_quality(trace)
            raise AssertionError("Should have raised — Blockers section is empty")
        except GraphViolationError as e:
            assert "I4" in str(e)
            assert "Blockers" in str(e)

    def test_fails_with_missing_section(self, tmp_path):
        """Session-end block missing a required section entirely."""
        trace = tmp_path / "trace.md"
        trace.write_text("### Fog cleared\n- Found the bug\n### Fog remaining\n- Unsure about X\n")
        try:
            assert_session_end_quality(trace)
            raise AssertionError("Should have raised — missing sections")
        except GraphViolationError as e:
            assert "I4" in str(e)

    def test_uses_last_session_block(self, tmp_path):
        """When multiple session-end blocks exist, check the last one."""
        trace = tmp_path / "trace.md"
        trace.write_text(
            "### Fog cleared\n"
            "- Old session found bug\n"
            "### Fog remaining\n"
            "- Old fog\n"
            "### Debt items closed\n"
            "D-001\n"
            "### Debt items still open\n"
            "D-002\n"
            "### Blockers\n"
            "None\n"
            "### Next session\n"
            "Continue work\n"
            "\n---\n\n"
            "### Fog cleared\n"
            "- New session\n"
            "### Fog remaining\n"
            "- New fog\n"
            "### Debt items closed\n"
            "None\n"
            "### Debt items still open\n"
            "None\n"
            "### Blockers\n"
            "\n"
            "### Next session\n"
            "Done\n"
        )
        try:
            assert_session_end_quality(trace)
            raise AssertionError("Should have raised — last Blockers section is empty")
        except GraphViolationError as e:
            assert "I4" in str(e)
            assert "Blockers" in str(e)


class TestI7ArtifactQuality:
    """I7 strengthened: .complete files must have commit hash + test count."""

    def test_passes_with_commit_and_test_count(self, tmp_path):
        """Good .complete file: has commit hash + test count."""
        results = tmp_path / "results"
        results.mkdir()
        (results / "phase-0.complete").write_text(
            "commit: c8b0db1\nartifact: Build verified\ntest_count: 564 tests passing\n"
        )
        assert_artifact_quality(results)  # should not raise

    def test_fails_without_commit_hash(self, tmp_path):
        """Shallow .complete: no commit hash."""
        results = tmp_path / "results"
        results.mkdir()
        (results / "phase-0.complete").write_text("artifact: Build verified\ntests: all pass\n")
        try:
            assert_artifact_quality(results)
            raise AssertionError("Should have raised — no commit hash")
        except GraphViolationError as e:
            assert "I7" in str(e)
            assert "commit hash" in str(e).lower()

    def test_fails_without_test_count(self, tmp_path):
        """Shallow .complete: commit hash but no test count."""
        results = tmp_path / "results"
        results.mkdir()
        (results / "phase-0.complete").write_text("commit: c8b0db1\nartifact: Build verified\n")
        try:
            assert_artifact_quality(results)
            raise AssertionError("Should have raised — no test count")
        except GraphViolationError as e:
            assert "I7" in str(e)
            assert "test count" in str(e).lower()

    def test_fails_with_only_qualitative_tests(self, tmp_path):
        """.complete with 'tests pass' but no digit count — should fail."""
        results = tmp_path / "results"
        results.mkdir()
        (results / "phase-0.complete").write_text("commit: c8b0db1\ntests: all tests pass\n")
        try:
            assert_artifact_quality(results)
            raise AssertionError("Should have raised — no digit-based test count")
        except GraphViolationError as e:
            assert "I7" in str(e)
            assert "test count" in str(e).lower()

    def test_passes_with_multiple_files(self, tmp_path):
        """Multiple .complete files, all with commit + test count."""
        results = tmp_path / "results"
        results.mkdir()
        for i in range(3):
            (results / f"phase-{i}.complete").write_text(
                f"commit: abcdef{i}\ntest_count: 100 tests pass\n"
            )
        assert_artifact_quality(results)  # should not raise

    def test_fails_if_one_file_lacks_quality(self, tmp_path):
        """One file out of many lacks test count — should fail."""
        results = tmp_path / "results"
        results.mkdir()
        (results / "phase-0.complete").write_text("commit: c8b0db1\ntest_count: 100 tests pass\n")
        (results / "phase-1.complete").write_text("commit: bf4bde8\nartifact: No tests run\n")
        try:
            assert_artifact_quality(results)
            raise AssertionError("Should have raised — phase-1 lacks test count")
        except GraphViolationError as e:
            assert "I7" in str(e)
            assert "phase-1" in str(e)


class TestI3ArtifactClaim:
    """I3 strengthened: an artifact reference must contain the claim.

    Before this check existed, `hardware_artifact_ref` only had to be a
    non-empty string. E-BCD was marked `verified-on-hardware` while citing an
    artifact that recorded `E-BCD-01 FAIL` — the graph asserted a hardware
    verification that the cited evidence contradicted.
    """

    def _write(self, tmp_path, name, payload):
        path = tmp_path / name
        path.write_text(json.dumps(payload) if not isinstance(payload, str) else payload)
        return path

    def _legacy(self, status):
        return {"harness_version": "1.0", "results": [{"test_id": "E-BCD-01", "status": status}]}

    def test_pass_in_legacy_schema_supports_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("PASS"))
        ok, reason = artifact_supports_claim("E-BCD", str(art), tmp_path)
        assert ok, reason

    def test_fail_in_legacy_schema_refutes_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("FAIL"))
        ok, reason = artifact_supports_claim("E-BCD", str(art), tmp_path)
        assert not ok
        assert "does not record a PASS" in reason
        assert "FAIL" in reason

    def test_skip_does_not_support_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("SKIP"))
        ok, _ = artifact_supports_claim("E-BCD", str(art), tmp_path)
        assert not ok

    def test_missing_artifact_refutes_claim(self, tmp_path):
        ok, reason = artifact_supports_claim("E-BCD", str(tmp_path / "nope.json"), tmp_path)
        assert not ok
        assert "does not exist" in reason

    def test_ctrf_schema_supports_claim(self, tmp_path):
        art = self._write(
            tmp_path,
            "ctrf.json",
            {"results": {"tests": [{"name": "E-RECOVERY-01", "status": "passed"}]}},
        )
        ok, reason = artifact_supports_claim("E-RECOVERY", str(art), tmp_path)
        assert ok, reason

    def test_ctrf_failed_status_refutes_claim(self, tmp_path):
        art = self._write(
            tmp_path,
            "ctrf.json",
            {"results": {"tests": [{"name": "E-RECOVERY-01", "status": "failed"}]}},
        )
        ok, _ = artifact_supports_claim("E-RECOVERY", str(art), tmp_path)
        assert not ok

    def test_live_agent_schema_supports_claim(self, tmp_path):
        art = self._write(
            tmp_path,
            "live.json",
            {"harness_version": "live-agent-test", "enforcement_paths": {"E-ENCRYPT": "PASS"}},
        )
        ok, reason = artifact_supports_claim("E-ENCRYPT", str(art), tmp_path)
        assert ok, reason

    def test_fragment_names_the_result_inside_the_file(self, tmp_path):
        art = self._write(
            tmp_path,
            "multi.json",
            {
                "results": [
                    {"test_id": "E-ENCRYPT-01", "status": "PASS"},
                    {"test_id": "E-BCD-01", "status": "FAIL"},
                ]
            },
        )
        ok, _ = artifact_supports_claim("E-BCD", f"{art}#E-BCD-01", tmp_path)
        assert not ok
        ok, reason = artifact_supports_claim("E-BCD", f"{art}#E-ENCRYPT-01", tmp_path)
        assert ok, reason

    def test_fragment_absent_from_artifact_refutes_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("PASS"))
        ok, reason = artifact_supports_claim("E-BCD", f"{art}#E-DEADMAN-01", tmp_path)
        assert not ok
        assert "no 'E-DEADMAN-01' result" in reason

    def test_artifact_with_no_result_for_this_path_refutes_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("PASS"))
        ok, reason = artifact_supports_claim("E-DEADMAN", str(art), tmp_path)
        assert not ok
        assert "no result for E-DEADMAN" in reason

    def test_non_json_evidence_requires_the_fragment(self, tmp_path):
        log = tmp_path / "serial.log"
        log.write_text("[OK] Verdict signature verified (ES256)\n")
        ok, reason = artifact_supports_claim("E-ENCRYPT", f"{log}#E-ENCRYPT-01", tmp_path)
        assert not ok
        assert "no 'E-ENCRYPT-01' entry" in reason
        ok, reason = artifact_supports_claim("E-ENCRYPT", str(log), tmp_path)
        assert ok, reason

    def test_unreadable_json_refutes_claim(self, tmp_path):
        art = tmp_path / "broken.json"
        art.write_text("{not json")
        ok, reason = artifact_supports_claim("E-BCD", str(art), tmp_path)
        assert not ok
        assert "not readable JSON" in reason

    def test_assert_enforcement_path_status_raises_on_contradicted_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("FAIL"))
        graph = {
            "enforcement_paths": [
                {
                    "id": "E-BCD",
                    "status": "verified-on-hardware",
                    "hardware_artifact_ref": str(art),
                }
            ],
            "debt_items": [],
        }
        try:
            assert_enforcement_path_status(graph)
        except GraphViolationError as exc:
            assert "hardware_artifact_must_support_claim" in str(exc)
            assert "E-BCD" in str(exc)
        else:  # pragma: no cover — the assertion must fire
            raise AssertionError("contradicted hardware claim was accepted")

    def test_assert_enforcement_path_status_accepts_supported_claim(self, tmp_path):
        art = self._write(tmp_path, "hw.json", self._legacy("PASS"))
        graph = {
            "enforcement_paths": [
                {
                    "id": "E-BCD",
                    "status": "verified-on-hardware",
                    "hardware_artifact_ref": str(art),
                }
            ],
            "debt_items": [],
        }
        assert_enforcement_path_status(graph)  # must not raise

    def test_demoted_path_may_still_cite_its_failed_attempt(self, tmp_path):
        """A demoted path keeps the ref as evidence-of-attempt; no PASS required."""
        art = self._write(tmp_path, "hw.json", self._legacy("FAIL"))
        graph = {
            "enforcement_paths": [
                {
                    "id": "E-BCD",
                    "status": "verified-in-unit-test",
                    "hardware_artifact_ref": str(art),
                }
            ],
            "debt_items": [],
        }
        assert_enforcement_path_status(graph)  # must not raise


class TestI1PhaseDeps:
    """I1: no phase runs before its dependencies are COMPLETE.

    I1 gates the whole phase pipeline — a phase marked IN_PROGRESS whose
    dependency is still PENDING means work started in the wrong order. It had no
    test at all, while I3/I4/I5/I7 did.
    """

    def _graph(self, *phases):
        return {"phase_nodes": list(phases)}

    def test_passes_when_all_deps_complete(self):
        graph = self._graph(
            {"id": "P0", "status": "COMPLETE", "deps": []},
            {"id": "P1", "status": "COMPLETE", "deps": ["P0"]},
            {"id": "P2", "status": "IN_PROGRESS", "deps": ["P1"]},
        )
        assert_phase_deps_met(graph, "P2")  # must not raise

    def test_passes_for_a_phase_with_no_deps(self):
        assert_phase_deps_met(self._graph({"id": "P0", "status": "PENDING", "deps": []}), "P0")

    def test_fails_when_a_dependency_is_not_complete(self):
        graph = self._graph(
            {"id": "P0", "status": "IN_PROGRESS", "deps": []},
            {"id": "P1", "status": "PENDING", "deps": ["P0"]},
        )
        try:
            assert_phase_deps_met(graph, "P1")
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I1" in str(e)
            assert "P0" in str(e)
            assert "IN_PROGRESS" in str(e)

    def test_fails_for_an_unknown_phase(self):
        try:
            graph = self._graph({"id": "P0", "status": "COMPLETE", "deps": []})
            assert_phase_deps_met(graph, "P99")
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I1" in str(e)
            assert "P99" in str(e)

    def test_fails_when_a_dependency_does_not_exist(self):
        graph = self._graph({"id": "P1", "status": "PENDING", "deps": ["P404"]})
        try:
            assert_phase_deps_met(graph, "P1")
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I1" in str(e)
            assert "P404" in str(e)


class TestI2DebtCloseEvidence:
    """I2: a CLOSED debt item must carry evidence that actually exists.

    This is the rule that keeps the debt ledger from lying — "we fixed it" is not
    a close; a commit and an artifact are. Session 161 showed why "non-empty" was
    not enough: a hash was written down before the commit existed, and the graph
    accepted it because nothing ever resolved the string.
    """

    @staticmethod
    def _real_commit() -> str:
        import subprocess

        return subprocess.run(
            ["git", "rev-list", "-1", "HEAD"],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    @staticmethod
    def _baselined_orphan() -> str:
        load_orphan_baseline = _graph_assert.load_orphan_baseline

        orphans = load_orphan_baseline()
        assert orphans, "the orphan baseline should not be empty while history is rewritten"
        return sorted(orphans)[0]

    def test_closed_with_real_commit_and_artifact_passes(self):
        assert_debt_close_has_evidence(
            {
                "id": "D-1",
                "status": "CLOSED",
                "commit_ref": f"{self._real_commit()} — real",
                "artifact_ref": "firmware/PblPkg/artifacts/d200-roundtrip-results.txt",
            }
        )

    def test_nonexistent_commit_is_rejected(self):
        """The exact shape of the session-161 mistake: a plausible hash that is not a commit."""
        try:
            assert_debt_close_has_evidence(
                {
                    "id": "D-1b",
                    "status": "CLOSED",
                    "commit_ref": "1fa4a5b — invented before committing",
                    "artifact_ref": "firmware/PblPkg/artifacts/d200-roundtrip-results.txt",
                }
            )
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "1fa4a5b" in str(e)
            assert "does not exist" in str(e)

    def test_prose_that_is_not_a_commit_is_ignored(self):
        """Hex literals and filenames must not be mistaken for commit hashes."""
        assert_debt_close_has_evidence(
            {
                "id": "D-1c",
                "status": "CLOSED",
                "commit_ref": f"{self._real_commit()} — attr 0x420D000D, d131-wire-capture.py",
                "artifact_ref": "firmware/PblPkg/artifacts/d200-roundtrip-results.txt",
            }
        )

    def test_pre_rewrite_orphan_in_baseline_passes(self):
        """Evidence cited before the history rewrite stays valid; it just cannot resolve."""
        assert_debt_close_has_evidence(
            {
                "id": "D-1d",
                "status": "CLOSED",
                "commit_ref": f"{self._baselined_orphan()} — pre-rewrite",
                "artifact_ref": "firmware/PblPkg/artifacts/d200-roundtrip-results.txt",
            }
        )

    def test_nonexistent_artifact_path_is_rejected(self):
        try:
            assert_debt_close_has_evidence(
                {
                    "id": "D-1e",
                    "status": "CLOSED",
                    "commit_ref": f"{self._real_commit()}",
                    "artifact_ref": "firmware/PblPkg/artifacts/never-written.txt",
                }
            )
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "never-written.txt" in str(e)
            assert "does not exist" in str(e)

    def test_glob_and_brace_artifact_refs_are_skipped(self):
        """A brace-expanded or glob path names a family of files, not one file."""
        assert_debt_close_has_evidence(
            {
                "id": "D-1f",
                "status": "CLOSED",
                "commit_ref": f"{self._real_commit()}",
                "artifact_ref": "firmware/PblPkg/artifacts/d131-{enrolled,unprovisioned}-*.log",
            }
        )

    def test_closed_without_commit_ref_fails(self):
        try:
            assert_debt_close_has_evidence(
                {"id": "D-2", "status": "CLOSED", "commit_ref": "", "artifact_ref": "docs/x.md"}
            )
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I2" in str(e)
            assert "D-2" in str(e)
            assert "commit_ref" in str(e)

    def test_closed_without_artifact_ref_fails(self):
        try:
            assert_debt_close_has_evidence(
                {"id": "D-3", "status": "CLOSED", "commit_ref": "abc1234", "artifact_ref": ""}
            )
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I2" in str(e)
            assert "D-3" in str(e)
            assert "artifact_ref" in str(e)

    def test_closed_with_neither_ref_fails_on_commit_first(self):
        try:
            assert_debt_close_has_evidence({"id": "D-4", "status": "CLOSED"})
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "commit_ref" in str(e)

    def test_open_item_needs_no_evidence(self):
        """Evidence is required at close time, not while work is outstanding."""
        assert_debt_close_has_evidence({"id": "D-5", "status": "OPEN"})
        assert_debt_close_has_evidence(
            {"id": "D-6", "status": "OPEN", "commit_ref": "", "artifact_ref": ""}
        )


class TestI6OrchestratorPhases:
    """I6: the orchestrator must know every phase the graph defines.

    D-001 was exactly this bug (the orchestrator knew phases 0-7 while the graph
    had 17), so the check matters and had no test.
    """

    def _graph(self, *ids):
        return {"phase_nodes": [{"id": i, "status": "PENDING", "deps": []} for i in ids]}

    def test_passes_when_every_phase_is_known(self, tmp_path):
        orch = tmp_path / "orchestrator.sh"
        orch.write_text(
            'PHASE_NAMES=([0]="setup" [1]="db")\ncase "$1" in\n  0) run;;\n  1) run;;\nesac\n'
        )
        assert_orchestrator_knows_all_phases(self._graph("P0", "P1"), orch)

    def test_fails_when_a_phase_is_missing(self, tmp_path):
        orch = tmp_path / "orchestrator.sh"
        orch.write_text('PHASE_NAMES=([0]="setup")\n')
        try:
            assert_orchestrator_knows_all_phases(self._graph("P0", "P7"), orch)
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I6" in str(e)
            assert "P7" in str(e)
            assert "all 2 phases" in str(e)

    def test_fails_when_the_orchestrator_is_absent(self, tmp_path):
        try:
            assert_orchestrator_knows_all_phases(self._graph("P0"), tmp_path / "nope.sh")
            raise AssertionError("Should have raised")
        except GraphViolationError as e:
            assert "I6" in str(e)
            assert "not found" in str(e)


class TestVacuityGuard:
    """S321: an empty graph satisfies every invariant by examining nothing.

    The guard exists because the same defect appeared three times in one arc — S318's empty
    scan range, S319's zero discovered tests, S320's empty gate scope. Each gate reported on
    what it found and never on what it examined; this one asserts the counts first.
    """

    def test_an_empty_graph_is_reported_not_passed(self):
        violations = assert_all_invariants({"nodes": [], "enforcement_paths": []})
        vacuity = [v for v in violations if "vacuous" in v or "examines nothing" in v]
        assert len(vacuity) == 3, f"expected three vacuity violations, got: {violations}"
        assert any("phase nodes" in v for v in vacuity)
        assert any("debt items" in v for v in vacuity)
        assert any("enforcement paths" in v for v in vacuity)

    def test_the_real_graph_is_not_vacuous(self):
        """The guard must not fire on the repository's own spec — it has phases, debt and paths."""
        violations = assert_all_invariants()
        vacuity = [v for v in violations if "vacuous" in v or "examines nothing" in v]
        assert vacuity == [], f"the real graph reported vacuity: {vacuity}"


class TestOpenDebtListMatchesLedger:
    """S326: the block's open-debt list must be derived from the ledgers.

    S324 found D-210 listed as open in every block since S303 while the ledger had it CLOSED.
    Nothing objected, because any string satisfies "Debt items still open".
    """

    @staticmethod
    def _project(tmp_path, block_body):
        (tmp_path / "docs" / "adr").mkdir(parents=True, exist_ok=True)
        (tmp_path / ".devin" / "graph").mkdir(parents=True, exist_ok=True)
        (tmp_path / "docs/adr/PBL-DEBT-LEDGER.md").write_text(
            "### D-120 — BitLocker\n- **Status**: OPEN\n\n"
            "### D-210 — route integration\n- **Status**: CLOSED (commit 9612fbb)\n"
        )
        trace = tmp_path / ".devin/graph/trace.md"
        trace.write_text(
            "## Session 999 — synthetic\n\n"
            "### Debt items still open\n\n" + block_body + "\n\n"
            "### Next session opening\n\nx\n"
        )
        return trace

    def test_a_closed_item_listed_as_open_is_a_violation(self, tmp_path):
        listed = "D-120 (BitLocker), D-210 (PBL route integration)."
        trace = self._project(tmp_path, listed)
        with pytest.raises(GraphViolationError) as exc:
            assert_open_debt_list_matches_ledger(trace, tmp_path)
        assert "D-210" in str(exc.value)

    def test_the_derived_list_passes(self, tmp_path):
        trace = self._project(tmp_path, "D-120 (BitLocker real media).")
        assert_open_debt_list_matches_ledger(trace, tmp_path)


class TestClaimedClosuresAreReal:
    """S327: a closure the block claims must be one the ledger records.

    Prose is deliberately not scanned — S119's block says "None. This session fixed live defects
    (D-119/D-120-adjacent behaviour)", naming two ids and closing neither. Only the explicit form
    `- **D-nnn — CLOSED**` is a claim.
    """

    @staticmethod
    def _project(tmp_path, closed_body, ledger_status="OPEN", orphans=""):
        (tmp_path / "docs" / "adr").mkdir(parents=True, exist_ok=True)
        (tmp_path / ".devin" / "graph").mkdir(parents=True, exist_ok=True)
        (tmp_path / "docs/adr/PBL-DEBT-LEDGER.md").write_text(
            f"### D-120 — BitLocker\n- **Status**: {ledger_status}\n"
        )
        (tmp_path / ".devin/graph/orphaned-commit-refs.txt").write_text(orphans)
        (tmp_path / "docs/adr/x.md").write_text("evidence\n")  # the claim cites it
        trace = tmp_path / ".devin/graph/trace.md"
        trace.write_text(
            "## Session 999 — synthetic\n\n### Debt items closed\n\n"
            + closed_body
            + "\n\n### Next session opening\n\nx\n"
        )
        return trace

    def test_a_closure_the_ledger_does_not_record_is_a_violation(self, tmp_path):
        trace = self._project(tmp_path, "- **D-120 — CLOSED.** criteria met, honest.")
        with pytest.raises(GraphViolationError) as exc:
            assert_claimed_closures_are_real(trace, tmp_path)
        assert "D-120" in str(exc.value)

    def test_prose_that_merely_names_ids_is_not_a_claim(self, tmp_path):
        trace = self._project(
            tmp_path,
            "None. Fixed live defects (D-119/D-120-adjacent behaviour) but closed none.",
        )
        assert_claimed_closures_are_real(trace, tmp_path)

    def test_a_cited_commit_must_resolve_or_be_a_known_orphan(self, tmp_path):
        claim = "- **D-120 — CLOSED** (`commit_ref deadbeefcafe`), artifact docs/adr/x.md."
        trace = self._project(tmp_path, claim, ledger_status="CLOSED")
        with pytest.raises(GraphViolationError) as exc:
            assert_claimed_closures_are_real(trace, tmp_path)
        message = str(exc.value)
        assert "deadbeefcafe" in message or "does not exist" in message

        # the same claim passes once the hash is a known orphan (S149 rewrite baseline)
        trace = self._project(tmp_path, claim, ledger_status="CLOSED", orphans="deadbeefcafe\n")
        assert_claimed_closures_are_real(trace, tmp_path)


class TestSandboxVerificationIsNotHardware:
    """S378/F-04: a cloud-VM run is the emulated rung, not hardware verification.

    The two paths verified on an Azure Windows 11 VM were labelled `verified-on-hardware`, and the
    generated current-state.md then reported "11 of 13 verified on hardware". The evidence ladder in
    AGENTS.md puts emulated below real-media and hardware, so the label was one rung too high. The
    fix demoted them to `verified-in-sandbox`; these tests make that status valid and make it
    impossible to count a sandbox path as hardware again.
    """

    def _graph(self, statuses):
        return {
            "enforcement_paths": [
                {"id": f"E-T{i}", "name": f"path-{i}", "status": s} for i, s in enumerate(statuses)
            ],
            "debt_items": [],
        }

    def test_sandbox_status_is_valid_and_needs_no_hardware_artifact(self):
        # No hardware_artifact_ref: a sandbox claim must not be held to the hardware evidence rule.
        assert_enforcement_path_status(self._graph(["verified-in-sandbox"]))

    def test_sandbox_status_does_not_count_as_hardware(self):
        statuses = ["verified-on-hardware", "verified-in-sandbox", "verified-in-unit-test"]
        report = _graph_assert.report_convergence(
            {**self._graph(statuses), "phase_nodes": [{"id": "P0", "status": "COMPLETE"}]}
        )
        assert report["enforcement"]["on_hardware"] == 1
        assert report["enforcement"]["in_sandbox"] == 1
        assert report["enforcement"]["in_unit_test"] == 1

    def test_an_unknown_status_is_still_rejected(self):
        """Widening the enum must not have made it permissive."""
        with pytest.raises(GraphViolationError) as exc:
            assert_enforcement_path_status(self._graph(["verified-on-a-vm"]))
        assert "verified-on-a-vm" in str(exc.value)
