"""The live-state check must work in CI, where there is no wrangler config file (F-03 / F-27).

Why this suite exists
---------------------
`scripts/worker-remote-state.sh` is the only check that can see a rebuilt Cloudflare account: it
asks whether the KV namespace id, the D1 database's tables and the Worker's cron trigger in
`wrangler.toml` still exist. Its SKIP message said "set CLOUDFLARE_API_TOKEN to enable", but the
code only ever read the local OAuth token out of `~/.config/.wrangler/config/default.toml` — so on a
CI runner, where that file cannot exist, the check would take the SKIP path no matter what variable
was set. The message promised a capability the code did not have, which is the same class as a gate
that passes while checking nothing.

These tests drive the real script against a stub `npx` (canned account responses) and a stub `curl`
(which records the header it was given), so the assertion is about behaviour: with only
`CLOUDFLARE_API_TOKEN` present and no config file, the cron check runs and sends that token.
"""

from __future__ import annotations

import importlib
import os
import pathlib
import shutil
import subprocess
from typing import Any

pytest: Any = importlib.import_module("pytest")

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "worker-remote-state.sh"

WRANGLER_TOML = """\
name = "lockdown-serverless"
main = "worker.ts"

[[kv_namespaces]]
binding = "LOCKDOWN_KV"
id = "kv-from-config"

[[d1_databases]]
binding = "DB"
database_name = "lockdown"
database_id = "d1-from-config"
"""

NPX_STUB = """\
#!/usr/bin/env bash
case "$*" in
  *"whoami --json"*)       echo '{"accounts":[{"id":"acct-from-whoami"}]}' ;;
  *"kv namespace list"*)   echo '[{"id":"kv-from-config"},{"id":"kv-other"}]' ;;
  *"d1 list --json"*)      echo '[{"uuid":"d1-from-config","num_tables":7}]' ;;
  *"d1 execute"*)          echo '[{"results":[{"c":7}]}]' ;;
  *)                       echo '{}' ;;
esac
"""

CURL_STUB = """\
#!/usr/bin/env bash
for arg in "$@"; do
  case "$arg" in
    Authorization:*) printf '%s' "$arg" > "$STUB_AUTH_FILE" ;;
  esac
done
echo '{"success":true,"result":{"schedules":[{"cron":"0 * * * *"}]}}'
"""


def _sandbox(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """A fake checkout + fake bin dir. Returns (root, bin_dir)."""
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    (root / "serverless").mkdir()
    shutil.copy2(SCRIPT, root / "scripts" / "worker-remote-state.sh")
    (root / "serverless" / "wrangler.toml").write_text(WRANGLER_TOML, encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("npx", NPX_STUB), ("curl", CURL_STUB)):
        path = bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
    return root, bin_dir


def _run(
    tmp_path: pathlib.Path,
    env_extra: dict[str, str],
    home: pathlib.Path,
) -> subprocess.CompletedProcess[str]:
    root, bin_dir = _sandbox(tmp_path)
    auth_file = tmp_path / "auth.txt"
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "HOME": str(home),
        "STUB_AUTH_FILE": str(auth_file),
        **env_extra,
    }
    proc = subprocess.run(
        ["bash", str(root / "scripts" / "worker-remote-state.sh")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    proc.auth_file = auth_file  # type: ignore[attr-defined]
    return proc


def test_api_token_is_used_when_no_wrangler_config_exists(
    tmp_path: pathlib.Path,
) -> None:
    """The CI shape: a token in the environment, an empty HOME, no config file."""
    home = tmp_path / "empty-home"
    home.mkdir()
    proc = _run(tmp_path, {"CLOUDFLARE_API_TOKEN": "ci-api-token"}, home)

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "remote state matches" in proc.stdout
    assert "cron schedule" in proc.stdout
    auth = proc.auth_file.read_text(encoding="utf-8")  # type: ignore[attr-defined]
    assert auth == "Authorization: Bearer ci-api-token"


def test_account_id_can_be_pinned(tmp_path: pathlib.Path) -> None:
    """whoami can list several accounts, and the first one may not be ours."""
    home = tmp_path / "empty-home"
    home.mkdir()
    proc = _run(
        tmp_path,
        {"CLOUDFLARE_API_TOKEN": "t", "CLOUDFLARE_ACCOUNT_ID": "acct-pinned"},
        home,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "acct-pinned" in proc.stdout
    assert "acct-from-whoami" not in proc.stdout


def test_no_token_and_no_config_is_a_skip_not_a_pass(tmp_path: pathlib.Path) -> None:
    """The property the CI job relies on: absent credentials exit 2, never 0."""
    home = tmp_path / "empty-home"
    home.mkdir()
    proc = _run(tmp_path, {}, home)

    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "cron schedules NOT verified" in proc.stderr
    assert "remote state matches" not in proc.stdout


def test_a_local_oauth_token_still_works(tmp_path: pathlib.Path) -> None:
    """A developer machine keeps working: the config-file token is the fallback."""
    home = tmp_path / "home-with-config"
    config = home / ".config" / ".wrangler" / "config"
    config.mkdir(parents=True)
    (config / "default.toml").write_text(
        'oauth_token = "local-oauth-token"\n', encoding="utf-8"
    )

    proc = _run(tmp_path, {}, home)

    assert proc.returncode == 0, proc.stdout + proc.stderr
    auth = proc.auth_file.read_text(encoding="utf-8")  # type: ignore[attr-defined]
    assert auth == "Authorization: Bearer local-oauth-token"


if __name__ == "__main__":
    from script_test_runner import run

    raise SystemExit(run(__file__))
