"""The worker gate must never report PASSED when the live-state check could not run (S378).

Why this suite exists
---------------------
`scripts/worker-remote-state.sh` exits 2 when wrangler is not authenticated. That is the normal
state of a fresh checkout and of every machine that has not run `wrangler login` — and until S378
`verify-worker.sh` turned that code into a single `info` line and then printed

    worker verification PASSED — the bundle builds and every checked route answers

which is the 2026-11-30 defect wearing the remedy's clothes: the repository names resources that
may no longer exist, and the only check that can see it is opt-out by not being logged in.

The decision is now a function in `scripts/remote-state-verdict.sh`, so these tests exercise the
real table rather than a copy of it. The call-site assertions exist because a correct library
wired to a forgotten `case` arm would still print the wrong thing.
"""

from __future__ import annotations

import importlib
import pathlib
import re
import subprocess
from typing import Any

pytest: Any = importlib.import_module("pytest")

REPO = pathlib.Path(__file__).resolve().parent.parent
LIB = REPO / "scripts" / "remote-state-verdict.sh"
GATE = REPO / "scripts" / "verify-worker.sh"

# Every token the library can emit. Kept literal on purpose: if a verdict is added to the shell
# function and not to this set, the call-site test below still catches the missing case arm
# because the gate is parsed for its own labels.
LIB_TOKENS = {"verified", "allowed-unverified", "unverified", "mismatch"}


def _verdict(code: str, allow: str) -> tuple[str, int]:
    """Run the shipped function in a shell and return (token, gate-may-pass code)."""
    script = f'. "{LIB}"; v=$(remote_state_verdict "{code}" "{allow}"); r=$?; printf "%s|%s" "$v" "$r"'
    proc = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr
    token, rc = proc.stdout.split("|")
    return token, int(rc)


@pytest.mark.parametrize(
    ("code", "allow", "token", "rc"),
    [
        ("0", "0", "verified", 0),  # the account agrees
        ("2", "0", "unverified", 1),  # not authenticated: must FAIL
        ("2", "1", "allowed-unverified", 0),  # explicit opt-in: may pass, but says so
        ("1", "0", "mismatch", 1),  # named failures
        ("1", "1", "mismatch", 1),  # the flag covers unverified, never mismatch
        ("3", "0", "mismatch", 1),  # crash
        ("127", "0", "mismatch", 1),  # missing command
        ("", "0", "mismatch", 1),  # no code at all
    ],
)
def test_verdict_matrix(code: str, allow: str, token: str, rc: int) -> None:
    assert _verdict(code, allow) == (token, rc)


def test_unauthenticated_state_is_never_a_pass() -> None:
    """The one case the whole suite exists for."""
    assert _verdict("2", "0") == ("unverified", 1)


def test_gate_sources_the_shared_decision() -> None:
    src = GATE.read_text(encoding="utf-8")
    assert "remote-state-verdict.sh" in src, (
        "the gate no longer sources the shared verdict"
    )
    assert 'remote_state_verdict "$RS"' in src, (
        "the gate does not call the shared verdict"
    )
    assert "REMOTE_STATE_UNVERIFIED" in src, (
        "the summary cannot distinguish an unproven run"
    )


def test_gate_has_a_branch_for_every_verdict() -> None:
    """A verdict the case statement does not name would fall to `*` and be reported as a mismatch.

    That is the safe failure, but this test makes the omission explicit instead of silent.
    """
    src = GATE.read_text(encoding="utf-8")
    start = src.index('case "$VERDICT" in')
    end = src.index("esac", start)
    body = src[start:end]
    labels = set(re.findall(r"^\s*([a-z*-]+)\)", body, re.MULTILINE))
    assert labels, "could not parse the verdict case statement"
    missing = (LIB_TOKENS - {"mismatch"}) - labels
    assert missing == set(), f"verdict(s) with no branch: {sorted(missing)}"
    assert "*" in labels, "an unknown verdict must not fall through as a pass"


def test_the_skip_as_pass_line_cannot_come_back() -> None:
    src = GATE.read_text(encoding="utf-8")
    assert "remote state check SKIPPED" not in src
    assert "2) info" not in src


def test_a_missing_verdict_library_fails_before_any_check(
    tmp_path: pathlib.Path,
) -> None:
    """End-to-end: without the library the gate exits 2 and never prints PASSED.

    A copy of the script (and the one file it requires) is enough, because the missing-library
    guard runs before the bundle step. This is the 'a gate that cannot run has not passed' rule
    applied to the gate itself.
    """
    (tmp_path / "scripts").mkdir()
    (tmp_path / "serverless").mkdir()
    (tmp_path / "serverless" / "wrangler.toml").write_text(
        "name = 'x'\n", encoding="utf-8"
    )
    (tmp_path / "scripts" / "verify-worker.sh").write_text(
        GATE.read_text(encoding="utf-8"), encoding="utf-8"
    )

    proc = subprocess.run(
        ["bash", str(tmp_path / "scripts" / "verify-worker.sh")],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "cannot judge the remote-state check" in proc.stderr
    assert "PASSED" not in proc.stdout


if __name__ == "__main__":
    from script_test_runner import run

    raise SystemExit(run(__file__))
