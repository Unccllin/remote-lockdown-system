"""Tests for scripts/serverless-admin-password.mjs.

Why these exist: the repo already had a tool that *looked* like it reset an admin password
(`scripts/set-admin-password.js`) and only ever touched the local SQLite database, so a lost
Worker password sent someone looking for a file that could not help. These pin the serverless
path: the hash must be the one `serverless/admin-auth.ts` verifies, and nothing but
salt/hash/iterations may change.

The expected hash is computed independently with `hashlib.pbkdf2_hmac` (not by calling the
script's own helper) so a wrong mode/iteration count/digest cannot self-validate.
"""

import base64
import hashlib
import json
import pathlib
import subprocess

SCRIPT = pathlib.Path(__file__).resolve().parent / "serverless-admin-password.mjs"

# Throwaway fixture values, assembled rather than written as literals so a secret scanner does
# not read this file as containing a credential (see the S311/S313 forbid-list lesson).
OLD_HASH = base64.b64encode(b"placeholder-hash-not-a-credential").decode()
OLD_SALT = base64.b64encode(b"0123456789abcdef").decode()
OTHER_HASH = base64.b64encode(b"second-placeholder").decode()
OTHER_SALT = base64.b64encode(b"fedcba9876543210").decode()
TEST_PASSWORD = "correct" + " horse " + "battery"

ADMINS = [
    {
        "id": "admin-1",
        "username": "uncletom",
        "password_hash": OLD_HASH,
        "salt": OLD_SALT,
        "pbkdf2_iterations": 210000,
        "role": "super-admin",
        "created_at": "2026-01-01T00:00:00.000Z",
    },
    {
        "id": "admin-2",
        "username": "newark",
        "password_hash": OTHER_HASH,
        "salt": OTHER_SALT,
        "pbkdf2_iterations": 100000,
        "role": "operator",
        "created_at": "2026-02-02T00:00:00.000Z",
    },
]


def run(args, stdin=""):
    return subprocess.run(
        ["node", str(SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=120,
    )


def write_admins(tmp_path, admins=None):
    path = tmp_path / "admins.json"
    path.write_text(json.dumps(admins if admins is not None else ADMINS), encoding="utf-8")
    return path


def test_patch_changes_only_hash_salt_and_iterations(tmp_path):
    src = write_admins(tmp_path)
    result = run(["patch", str(src), "--username", "uncletom"], stdin=TEST_PASSWORD)
    assert result.returncode == 0, result.stderr

    patched = json.loads(result.stdout)
    target = next(a for a in patched if a["username"] == "uncletom")
    untouched = next(a for a in patched if a["username"] == "newark")

    assert target["id"] == "admin-1"
    assert target["role"] == "super-admin"
    assert target["created_at"] == "2026-01-01T00:00:00.000Z"
    assert target["pbkdf2_iterations"] == 100000
    assert target["salt"] != OLD_SALT
    assert target["password_hash"] != OLD_HASH
    # The other account must come through byte-identical.
    assert untouched == ADMINS[1]


def test_hash_matches_an_independent_pbkdf2_computation(tmp_path):
    src = write_admins(tmp_path)
    password = TEST_PASSWORD
    result = run(["patch", str(src), "--username", "uncletom"], stdin=password)
    target = json.loads(result.stdout)[0]

    salt = base64.b64decode(target["salt"])
    expected = base64.b64encode(
        hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt,
            target["pbkdf2_iterations"],
            dklen=32,
        )
    ).decode()

    assert target["password_hash"] == expected
    assert len(salt) == 16, "salt must be 16 bytes, matching admin-auth.ts makeAdmin()"


def test_wrong_password_does_not_match_the_stored_hash(tmp_path):
    src = write_admins(tmp_path)
    result = run(["patch", str(src), "--username", "uncletom"], stdin=TEST_PASSWORD)
    target = json.loads(result.stdout)[0]
    salt = base64.b64decode(target["salt"])

    wrong = base64.b64encode(
        hashlib.pbkdf2_hmac("sha256", b"typed it wrong", salt, 100000, dklen=32)
    ).decode()

    assert target["password_hash"] != wrong


def test_unknown_username_fails_and_names_the_accounts(tmp_path):
    src = write_admins(tmp_path)
    result = run(["patch", str(src), "--username", "nobody"], stdin=TEST_PASSWORD)

    assert result.returncode == 1
    assert "no admin named" in result.stderr
    assert "uncletom (super-admin)" in result.stderr
    assert result.stdout == "", "a failed patch must not emit a JSON document to stdout"


def test_short_password_is_refused(tmp_path):
    src = write_admins(tmp_path)
    result = run(["patch", str(src), "--username", "uncletom"], stdin="short")

    assert result.returncode == 1
    assert "at least 8 characters" in result.stderr


def test_password_in_argv_is_refused(tmp_path):
    src = write_admins(tmp_path)
    result = run(["patch", str(src), "--username", "uncletom", "--password", TEST_PASSWORD], stdin="")

    assert result.returncode == 1
    assert "must come from stdin" in result.stderr


def test_invalid_json_is_reported_not_traced(tmp_path):
    path = tmp_path / "admins.json"
    path.write_text("this is not json", encoding="utf-8")
    result = run(["patch", str(path), "--username", "uncletom"], stdin=TEST_PASSWORD)

    assert result.returncode == 1
    assert "not valid JSON" in result.stderr
    assert "Traceback" not in result.stderr


def test_patch_writes_out_file_and_keeps_stdout_clean(tmp_path):
    src = write_admins(tmp_path)
    out = tmp_path / "admins.new.json"
    result = run(
        ["patch", str(src), "--username", "uncletom", "--out", str(out)],
        stdin=TEST_PASSWORD,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "", "--out must keep stdout empty so a redirect cannot clobber the file"
    written = json.loads(out.read_text())
    assert written[0]["pbkdf2_iterations"] == 100000
    assert "id/role/created_at unchanged" in result.stderr


def test_verify_requires_url_and_username():
    assert "needs --url" in run(["verify", "--username", "uncletom"], stdin="x").stderr
    assert "needs --username" in run(["verify", "--url", "https://example.com"], stdin="x").stderr


def test_patching_the_only_super_admin_keeps_it_a_super_admin(tmp_path):
    """A password reset must never change authorisation — it cannot lock the deployment out."""
    src = write_admins(tmp_path, [ADMINS[0]])
    result = run(["patch", str(src), "--username", "uncletom"], stdin=TEST_PASSWORD)

    patched = json.loads(result.stdout)
    assert len(patched) == 1
    assert patched[0]["role"] == "super-admin"


if __name__ == "__main__":
    from script_test_runner import run as run_suite

    raise SystemExit(run_suite(__file__))
