"""Tests for scripts/publish-serverless-binaries.mjs.

Why these exist: the tool's whole purpose is to refuse a mixed-vintage publish, and that refusal is
the only thing standing between an operator and the failure mode it was written for — an installer
from today beside a service from last week, which presents as "the device enrolled and never checked
in" with no log line on the device. A validator nobody tests is a validator that silently passes.

Every case runs `--dry-run`, so no network, no wrangler, no KV writes.
"""

import datetime
import pathlib
import struct
import subprocess

SCRIPT = pathlib.Path(__file__).resolve().parent / "publish-serverless-binaries.mjs"

ARTEFACTS = [
    "lockdown-agent.exe",
    "lockdown-installer.exe",
    "lockdown-service.exe",
    "lockdown-setup.exe",
]


def make_pe(path: pathlib.Path, built_at: datetime.datetime, size: int = 4096) -> None:
    """Minimal PE image: MZ at 0, e_lfanew at 0x3c -> 'PE\\0\\0' + COFF timestamp."""
    buf = bytearray(size)
    buf[0:2] = b"MZ"
    pe_offset = 0x80
    struct.pack_into("<I", buf, 0x3C, pe_offset)
    buf[pe_offset : pe_offset + 4] = b"PE\x00\x00"
    struct.pack_into("<I", buf, pe_offset + 8, int(built_at.timestamp()))
    path.write_bytes(bytes(buf))


def write_set(directory: pathlib.Path, *, stamp: datetime.datetime, skew_for=None) -> None:
    for name in ARTEFACTS:
        when = stamp
        if skew_for and name in skew_for:
            when = skew_for[name]
        make_pe(directory / name, when)


def run(directory: pathlib.Path, *extra: str):
    return subprocess.run(
        ["node", str(SCRIPT), "--dry-run", "--dir", str(directory), *extra],
        capture_output=True,
        text=True,
        timeout=120,
    )


NOW = datetime.datetime(2026, 11, 30, 7, 30, tzinfo=datetime.UTC)


def test_a_consistent_set_passes(tmp_path):
    write_set(tmp_path, stamp=NOW)
    result = run(tmp_path)

    assert result.returncode == 0, result.stderr
    assert "dry run: validations passed" in result.stdout
    for name in ARTEFACTS:
        assert name in result.stdout


def test_it_does_not_publish_in_dry_run(tmp_path):
    write_set(tmp_path, stamp=NOW)
    result = run(tmp_path)

    # The only thing worse than a validator that passes is one that writes while validating.
    assert "publishing" not in result.stdout
    assert "artifact" not in result.stderr.lower()


def test_a_missing_artefact_is_refused(tmp_path):
    write_set(tmp_path, stamp=NOW)
    (tmp_path / "lockdown-service.exe").unlink()
    result = run(tmp_path)

    assert result.returncode == 1
    assert "missing lockdown-service.exe" in result.stderr
    assert "never a subset" in result.stderr


def test_a_mixed_vintage_set_is_refused(tmp_path):
    # The exact shape of the 2026-11-30 incident: installer from today, everything else a week old.
    write_set(
        tmp_path,
        stamp=NOW,
        skew_for={
            "lockdown-agent.exe": NOW - datetime.timedelta(days=4),
            "lockdown-installer.exe": NOW - datetime.timedelta(days=4),
            "lockdown-service.exe": NOW - datetime.timedelta(days=4),
        },
    )
    result = run(tmp_path)

    assert result.returncode == 1
    assert "differ by" in result.stderr
    assert "mixed-vintage" in result.stderr
    # Each file's build time is named, so the operator can see which one is the odd one out.
    for name in ARTEFACTS:
        assert name in result.stderr


def test_the_skew_limit_can_be_raised_deliberately(tmp_path):
    write_set(
        tmp_path,
        stamp=NOW,
        skew_for={"lockdown-service.exe": NOW - datetime.timedelta(days=4)},
    )
    assert run(tmp_path).returncode == 1

    result = run(tmp_path, "--allow-skew-hours", "200")
    assert result.returncode == 0, result.stderr
    assert "dry run: validations passed" in result.stdout


def test_a_non_pe_file_is_refused(tmp_path):
    write_set(tmp_path, stamp=NOW)
    (tmp_path / "lockdown-agent.exe").write_text("this is not an executable")
    result = run(tmp_path)

    assert result.returncode == 1
    assert "not a PE image" in result.stderr


def test_an_unknown_option_fails_rather_than_being_ignored(tmp_path):
    write_set(tmp_path, stamp=NOW)
    result = run(tmp_path, "--allow-mixed-vintages")

    assert result.returncode == 1
    assert "unknown option" in result.stderr


def test_it_reads_the_namespace_from_wrangler_toml():
    # The id must not be duplicated in the script: a deployment that changes its binding should not
    # be able to leave a stale id behind in a publish tool.
    source = SCRIPT.read_text()
    assert "84b24c0c1b9e4896b6c6fa41548ac636" not in source
    assert "wrangler.toml" in source


# ---------------------------------------------------------------------------
# Where each artefact is stored (S378 follow-up)
# ---------------------------------------------------------------------------
# Cloudflare caps a KV value at 27 MiB. The generic installer embeds the agent and the CLI
# installer and crossed it at 41 MB (S291), which is why the Worker's readBinary() tries KV first
# and falls back to R2 under the identical key. This tool used to write KV only, so publishing the
# set failed on precisely the artifact the silent install path downloads first.


def test_an_artefact_over_the_kv_ceiling_is_planned_for_r2(tmp_path):
    write_set(tmp_path, stamp=NOW)
    make_pe(tmp_path / "lockdown-setup.exe", NOW, size=26 * 1024 * 1024)

    result = run(tmp_path)

    assert result.returncode == 0, result.stderr
    lines = {
        name: next(line for line in result.stdout.splitlines() if name in line)
        for name in ARTEFACTS
    }
    assert " R2 " in lines["lockdown-setup.exe"]
    for small in ("lockdown-agent.exe", "lockdown-installer.exe", "lockdown-service.exe"):
        assert " KV " in lines[small], f"{small} should stay in KV: {lines[small]}"


def test_the_kv_ceiling_stays_below_cloudflares_limit():
    source = SCRIPT.read_text()
    assert "KV_MAX_BYTES" in source
    # 25 MiB — the conservative side of the documented 27 MiB ceiling.
    assert "25 * 1024 * 1024" in source


def test_the_bucket_name_comes_from_wrangler_toml():
    # Same single-source-of-truth rule as the namespace id: a redeployment must not leave a stale
    # bucket name behind in a publish tool.
    source = SCRIPT.read_text()
    assert "bucket_name" in source
    assert "lockdown-binaries" not in source


if __name__ == "__main__":
    from script_test_runner import run as run_suite

    raise SystemExit(run_suite(__file__))
