"""The npm-audit wrapper must fail closed (S378).

Why this suite exists
---------------------
`scripts/audit-with-exceptions.sh` is the dashboard's CI audit gate (`ci.yml`, the
"npm audit (high+, with documented exceptions)" step). Until S378 three different failures all
exited 0 and printed "no vulnerabilities found":

  * a registry failure, whose payload is ``{"error": {...}}`` — no ``vulnerabilities`` key, so the
    parser saw zero packages;
  * unparsable JSON — the parser threw, and the call ended in ``|| true``;
  * an empty report — the only case the old script checked.

So the gate was green precisely when the audit had not happened, which is the failure class this
repository has recorded four times. Each case below stubs `npm` on PATH and asserts the wrapper's
exit code, so the test needs no registry, no lockfile and no network.
"""

from __future__ import annotations

import importlib
import json
import os
import pathlib
import shutil
import subprocess
from typing import Any

pytest: Any = importlib.import_module("pytest")

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "audit-with-exceptions.sh"

FALSE_POSITIVE_SOURCE = 1124282  # react-router 7.18.2 — the one documented exception


def _run(
    npm_stdout: str, npm_rc: int, tmp_path: pathlib.Path
) -> subprocess.CompletedProcess[str]:
    """Run the wrapper with a stub `npm` that prints `npm_stdout` and exits `npm_rc`."""
    assert shutil.which("node"), (
        "node is required: the wrapper parses the report with it"
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "npm"
    stub.write_text(
        '#!/usr/bin/env bash\nprintf \'%s\' "${STUB_NPM_OUT}"\nexit "${STUB_NPM_RC:-0}"\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)

    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["STUB_NPM_OUT"] = npm_stdout
    env["STUB_NPM_RC"] = str(npm_rc)

    return subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _vuln_payload(source: int, name: str = "pkg") -> str:
    return json.dumps(
        {
            "auditReportVersion": 2,
            "vulnerabilities": {
                name: {
                    "name": name,
                    "severity": "high",
                    "via": [{"source": source, "title": "test advisory"}],
                }
            },
        }
    )


def test_registry_error_is_not_clean(tmp_path: pathlib.Path) -> None:
    payload = json.dumps(
        {"error": {"code": "ENETWORK", "summary": "network unreachable"}}
    )
    proc = _run(payload, 1, tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "instead of a report" in proc.stderr
    assert "no vulnerabilities found" not in proc.stdout


def test_unparsable_report_is_not_clean(tmp_path: pathlib.Path) -> None:
    proc = _run("not json at all", 1, tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "not parseable" in proc.stderr


def test_empty_report_is_not_clean(tmp_path: pathlib.Path) -> None:
    proc = _run("", 1, tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "did not run" in proc.stderr


def test_report_without_a_vulnerabilities_object_is_not_clean(
    tmp_path: pathlib.Path,
) -> None:
    proc = _run(json.dumps({"auditReportVersion": 2}), 0, tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "nothing was audited" in proc.stderr


def test_a_clean_report_passes(tmp_path: pathlib.Path) -> None:
    proc = _run(json.dumps({"vulnerabilities": {}}), 0, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no vulnerabilities found" in proc.stdout


def test_a_documented_false_positive_passes(tmp_path: pathlib.Path) -> None:
    proc = _run(_vuln_payload(FALSE_POSITIVE_SOURCE), 1, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "documented false positives" in proc.stdout


def test_a_real_vulnerability_still_fails(tmp_path: pathlib.Path) -> None:
    proc = _run(_vuln_payload(999999), 1, tmp_path)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "REAL vulnerabilities found" in proc.stderr


if __name__ == "__main__":
    from script_test_runner import run

    raise SystemExit(run(__file__))


# ---------------------------------------------------------------------------
# Package-level exceptions (S378): only for "no patched version exists in range"
# ---------------------------------------------------------------------------


def test_a_package_level_exception_suppresses_any_advisory_for_that_package(
    tmp_path: pathlib.Path,
) -> None:
    """tar: every 7.x is vulnerable and tar@8 is ESM-only, so no in-range fix exists."""
    proc = _run(_vuln_payload(424242, "tar"), 1, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "documented false positives" in proc.stdout


def test_a_package_level_exception_is_scoped_to_that_package(tmp_path: pathlib.Path) -> None:
    """The exemption must not become a blanket 'ignore source 424242'."""
    proc = _run(_vuln_payload(424242, "some-other-package"), 1, tmp_path)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "REAL vulnerabilities found" in proc.stderr
