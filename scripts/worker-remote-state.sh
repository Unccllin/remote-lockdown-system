#!/usr/bin/env bash
#
# worker-remote-state.sh — does the DEPLOYED Worker match the ids in wrangler.toml?
#
# Why this exists (S376): `wrangler deploy --dry-run` does not resolve a KV namespace id or a D1
# database id against the account. It bundles the code and prints the bindings it *intends* to use,
# so a config naming a namespace that was deleted three days earlier still exits 0. `verify-worker.sh`
# relied on that dry-run, and on a `wrangler dev` whose KV is a local Miniflare store, so it could not
# see remote state at all. Measured 2026-12-03: production had been re-created with a new namespace
# and database, `wrangler.toml` still named the dead ones, and every gate was green.
#
# This script is the missing half: it asks the account, read-only, whether the ids resolve and
# whether the things that should be running are running.
#
# Checks:
#   1. the configured KV namespace id exists in this account
#   2. the configured D1 database exists AND has tables (num_tables > 0)
#   3. the deployed Worker has at least one cron trigger
#
# Exit codes: 0 = all checks passed · 1 = a check FAILED (named) · 2 = a check could not run
# (unauthenticated, or no API token available) — a SKIP is never reported as a pass.
#
# Usage:
#   scripts/worker-remote-state.sh              # check the live account
#   scripts/worker-remote-state.sh --selftest   # no network: exercise the parsers on fixtures
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="$ROOT/serverless/wrangler.toml"
SCRIPT_NAME="lockdown-serverless"

RED=$'\033[31m'; GRN=$'\033[32m'; YEL=$'\033[33m'; RST=$'\033[0m'
FAILED=0; SKIPPED=0
pass() { printf '%s[PASS]%s %s\n' "$GRN" "$RST" "$*"; }
fail() { printf '%s[FAIL]%s %s\n' "$RED" "$RST" "$*" >&2; FAILED=1; }
skip() { printf '%s[SKIP]%s %s\n' "$YEL" "$RST" "$*" >&2; SKIPPED=1; }
info() { printf '[info] %s\n' "$*"; }

# --- config ids (the whole point is that these are read from the file under test) -------------
config_value() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"\([^\"]*\)\".*/\1/p" "$CONFIG" | head -1; }

# --- parsers, split out so --selftest can drive them with fixtures -----------------------------
# kv_namespace_ids: stdin = `wrangler kv namespace list` JSON; prints one id per line.
kv_namespace_ids() {
  python3 -c '
import json,sys
try: data=json.load(sys.stdin)
except Exception: sys.exit(3)
for ns in data if isinstance(data,list) else []:
    print(ns.get("id",""))
'
}

# d1_row: stdin = `wrangler d1 list --json`; args = uuid. prints "<found> <num_tables>".
# NOTE: `num_tables` from the listing API is NOT authoritative — measured 2026-12-03 (S376): it still
# reported 0 for a database that `select count(*) from sqlite_master` showed to have 7 tables. Use it
# only to prove the database EXISTS; count tables with table_count below.
d1_row() {
  python3 -c '
import json,sys
uuid=sys.argv[1]
try: data=json.load(sys.stdin)
except Exception: sys.exit(3)
for db in data if isinstance(data,list) else []:
    if db.get("uuid")==uuid:
        print("found", db.get("num_tables"))
        sys.exit(0)
print("absent", 0)
' "$1"
}

# table_count: stdin = `wrangler d1 execute … --json`; prints the number of user tables.
# Excludes SQLite internals (sqlite_*) and D1's own _cf_KV.
table_count() {
  python3 -c '
import json,sys
try: data=json.load(sys.stdin)
except Exception: sys.exit(3)
if isinstance(data,list) and data and isinstance(data[0],dict): data=data[0]
rows=(data.get("results") or []) if isinstance(data,dict) else []
if not rows: print(0); sys.exit(0)
print(int(list(rows[0].values())[0]))
'
}

# schedule_count: stdin = CF API /schedules response; prints the number of schedules, or exits 3.
schedule_count() {
  python3 -c '
import json,sys
try: j=json.load(sys.stdin)
except Exception: sys.exit(3)
if not j.get("success"): sys.exit(4)
print(len((j.get("result") or {}).get("schedules") or []))
'
}

selftest() {
  local ok=1
  local ids row n

  ids=$(printf '%s' '[{"id":"aaa"},{"id":"bbb"}]' | kv_namespace_ids) || ok=0
  if [ "$ids" = $'aaa\nbbb' ]; then
    pass "selftest: kv namespace list parser"
  else
    fail "selftest: kv namespace parser returned '$ids'"; ok=0
  fi

  row=$(printf '%s' '[{"uuid":"u1","num_tables":0},{"uuid":"u2","num_tables":7}]' | d1_row u2) || ok=0
  if [ "$row" = "found 7" ]; then
    pass "selftest: d1 row parser (found, 7 tables)"
  else
    fail "selftest: d1 parser returned '$row'"; ok=0
  fi

  row=$(printf '%s' '[{"uuid":"u1","num_tables":0}]' | d1_row u9) || ok=0
  if [ "$row" = "absent 0" ]; then
    pass "selftest: d1 row parser (absent)"
  else
    fail "selftest: d1 absent returned '$row'"; ok=0
  fi

  n=$(printf '%s' '{"success":true,"result":{"schedules":[{"cron":"0 * * * *"}]}}' | schedule_count) || ok=0
  if [ "$n" = "1" ]; then
    pass "selftest: schedules parser (1)"
  else
    fail "selftest: schedules parser returned '$n'"; ok=0
  fi

  n=$(printf '%s' '{"success":true,"result":{"schedules":[]}}' | schedule_count) || ok=0
  if [ "$n" = "0" ]; then
    pass "selftest: schedules parser (empty)"
  else
    fail "selftest: empty schedules returned '$n'"; ok=0
  fi

  n=$(printf '%s' '[{"results":[{"c":7}],"success":true}]' | table_count) || ok=0
  if [ "$n" = "7" ]; then
    pass "selftest: table count parser (7)"
  else
    fail "selftest: table count returned '$n'"; ok=0
  fi

  n=$(printf '%s' '[{"results":[{"c":0}],"success":true}]' | table_count) || ok=0
  if [ "$n" = "0" ]; then
    pass "selftest: table count parser (0)"
  else
    fail "selftest: table count zero returned '$n'"; ok=0
  fi

  if [ "$ok" != "1" ]; then
    return 1
  fi
  echo
  info "selftest complete — parsers only, no network"
  return 0
}

if [ "${1:-}" = "--selftest" ]; then
  selftest || exit 1
  exit 0
fi

# Fixed /tmp names collided badly enough to be noticed in S378: a unit test driving this script
# overwrote the whoami JSON an operator run had just written, and the run then verified the wrong
# account. One directory per invocation, removed on exit.
WORK="$(mktemp -d)" || { skip "could not create a working directory"; exit 2; }
trap 'rm -rf "$WORK"' EXIT

command -v npx >/dev/null || { skip "npx not found; cannot query the account"; exit 2; }
[ -f "$CONFIG" ] || { fail "$CONFIG missing"; exit 1; }

# Strip ANSI for parsing; wrangler colours its output when it thinks it is on a tty.
clean() { sed -e 's/\x1b\[[0-9;]*m//g'; }

if ! ( cd "$ROOT/serverless" && npx --no-install wrangler whoami --json >$WORK/wrs-whoami.json 2>/dev/null ); then
  if ! ( cd "$ROOT/serverless" && npx wrangler whoami --json >$WORK/wrs-whoami.json 2>/dev/null ); then
    skip "wrangler is not authenticated (run 'npx wrangler login'); remote state NOT verified"
    exit 2
  fi
fi
ACCOUNT_ID=$(python3 -c 'import json,sys;print((json.load(open(sys.argv[1])).get("accounts") or [{}])[0].get("id",""))' "$WORK/wrs-whoami.json" 2>/dev/null)
# In CI the account is pinned by a secret: `whoami` can list several accounts, and taking the first
# would silently verify the wrong one.
ACCOUNT_ID="${CLOUDFLARE_ACCOUNT_ID:-$ACCOUNT_ID}"
[ -n "$ACCOUNT_ID" ] || { skip "could not read an account id from 'wrangler whoami --json'"; exit 2; }

# --- 1. KV namespace resolves ------------------------------------------------------------------
KV_ID=$(config_value id)
if [ -z "$KV_ID" ]; then
  fail "no KV namespace id found in $CONFIG"
else
  if ! ( cd "$ROOT/serverless" && npx wrangler kv namespace list 2>/dev/null | clean >$WORK/wrs-kv.json ); then
    fail "could not list KV namespaces (account $ACCOUNT_ID)"
  elif grep -q '^\[$' "$WORK/wrs-kv.json" || grep -q '^\[' "$WORK/wrs-kv.json"; then
    if kv_namespace_ids <"$WORK/wrs-kv.json" | grep -qx "$KV_ID"; then
      pass "KV namespace $KV_ID exists in account $ACCOUNT_ID"
    else
      fail "KV namespace $KV_ID from wrangler.toml DOES NOT EXIST in account $ACCOUNT_ID — a deploy would bind nothing and every KV call would throw (10013). Known ids: $(kv_namespace_ids <"$WORK/wrs-kv.json" | tr '\n' ' ')"
    fi
  else
    fail "unexpected 'wrangler kv namespace list' output (not JSON)"
  fi
fi

# --- 2. D1 database exists and is usable -------------------------------------------------------
D1_ID=$(config_value database_id)
D1_NAME=$(config_value database_name)
if [ -z "$D1_ID" ]; then
  fail "no D1 database_id found in $CONFIG"
else
  if ! ( cd "$ROOT/serverless" && npx wrangler d1 list --json 2>/dev/null | clean >$WORK/wrs-d1.json ); then
    fail "could not list D1 databases (account $ACCOUNT_ID)"
  else
    ROW=$(d1_row "$D1_ID" <$WORK/wrs-d1.json)
    case "$ROW" in
      found*)
        # Existence proved by the listing; table count proved by asking the database itself.
        if ( cd "$ROOT/serverless" && npx wrangler d1 execute "$D1_NAME" --remote --json \
              --command "select count(*) as c from sqlite_master where type='table' and name not like 'sqlite_%' and name not like '\\_cf\\_%' escape '\\'" 2>/dev/null | clean >$WORK/wrs-d1-count.json ); then
          T=$(table_count <$WORK/wrs-d1-count.json)
          case "$T" in
            0) fail "D1 $D1_NAME ($D1_ID) exists but has 0 tables — apply serverless/d1/schema.sql --remote (nonce insert and enrolment claims throw until you do)" ;;
            ''|*[!0-9]*) fail "could not parse the table count from D1 $D1_NAME" ;;
            *) pass "D1 $D1_NAME ($D1_ID) exists with $T user tables" ;;
          esac
        else
          fail "could not query D1 $D1_NAME (database may exist but be unreachable)"
        fi ;;
      absent*)
        fail "D1 database $D1_ID from wrangler.toml DOES NOT EXIST in account $ACCOUNT_ID (7404) — enrolment and replay protection would throw" ;;
      *)
        fail "could not parse 'wrangler d1 list --json' output" ;;
    esac
  fi
fi

# --- 3. The deployed Worker has a cron trigger -------------------------------------------------
# No wrangler subcommand exposes schedules, so this asks the API. The token is the CI-shaped one
# (CLOUDFLARE_API_TOKEN) when it exists, because a workflow has no wrangler config file; otherwise
# the local OAuth token from `wrangler login`. S378: this block's SKIP message promised
# CLOUDFLARE_API_TOKEN support that the code did not have — it only ever read the config file, so a
# CI runner would always have taken the SKIP path while the message told the operator to set a
# variable that would have been ignored.
TOKEN_FILE="$HOME/.config/.wrangler/config/default.toml"
TOKEN="${CLOUDFLARE_API_TOKEN:-}"
[ -n "$TOKEN" ] || { [ -f "$TOKEN_FILE" ] && TOKEN=$(grep -m1 '^oauth_token' "$TOKEN_FILE" | sed 's/^[^=]*=[[:space:]]*"//; s/"$//'); }
if [ -z "$TOKEN" ]; then
  skip "no CLOUDFLARE_API_TOKEN and no wrangler OAuth token at $TOKEN_FILE — cron schedules NOT verified"
else
  if curl -sS -m 30 "https://api.cloudflare.com/client/v4/accounts/$ACCOUNT_ID/workers/scripts/$SCRIPT_NAME/schedules" \
        -H "Authorization: Bearer $TOKEN" >$WORK/wrs-sched.json 2>/dev/null; then
    N=$(schedule_count <$WORK/wrs-sched.json)
    case "$N" in
      0) fail "the deployed Worker $SCRIPT_NAME has NO cron trigger — no retention, no alerts, no backups. Restore it with 'npx wrangler triggers deploy' (or a deploy from a config that declares [triggers])" ;;
      [1-9]*) pass "the deployed Worker $SCRIPT_NAME has $N cron schedule(s)" ;;
      *) fail "could not parse the schedules response for $SCRIPT_NAME" ;;
    esac
  else
    fail "could not query the schedules endpoint for $SCRIPT_NAME"
  fi
fi

echo
if [ "$FAILED" = "1" ]; then
  printf '%sremote state does NOT match wrangler.toml — a deploy from this checkout would diverge from production%s\n' "$RED" "$RST" >&2
  exit 1
fi
if [ "$SKIPPED" = "1" ]; then
  printf '%sremote state only partially verified — see SKIP above%s\n' "$YEL" "$RST" >&2
  exit 2
fi
printf '%sremote state matches wrangler.toml%s\n' "$GRN" "$RST"
exit 0
