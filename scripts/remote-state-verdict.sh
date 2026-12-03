#!/usr/bin/env bash
# remote-state-verdict.sh — one place that decides what a worker-remote-state exit code means.
#
# Why this is a file of its own
# -----------------------------
# The remedy for the 2026-11-30 rebuild (a live-state check that asks the account whether the
# resources in wrangler.toml still exist) was itself bypassable. `worker-remote-state.sh` exits 2
# when wrangler is not authenticated — i.e. on every fresh checkout, and on any developer machine
# that has not run `wrangler login` — and `verify-worker.sh` turned that into `info …` and then
# printed "worker verification PASSED". A gate whose "I could not check" path prints PASSED is
# decoration, and it is the exact failure class this repository has recorded four times.
#
# The decision lives in one function so it can be exercised without launching workerd or reaching
# Cloudflare, and so the gate has no second place to disagree with itself.
#
# Contract
# --------
#   remote_state_verdict <exit-code> <allow-unverified: 0|1>
#
#     echoes exactly one of:  verified | allowed-unverified | unverified | mismatch
#     returns 0 when the surrounding gate may pass, 1 when it must fail.
#
# Exit codes from scripts/worker-remote-state.sh:
#   0  the account agrees with wrangler.toml
#   1  the account does NOT agree (named failures were printed)
#   2  the state was NOT verified (unauthenticated, or no token) — never a pass
#
# Anything else (a crash, a 127, an unexpected code) is a mismatch. An unknown verdict is not a
# pass either.
#
# Copyright (c) 2026 Remote Lockdown System. All rights reserved.

remote_state_verdict() {
  local code="${1:-unknown}"
  local allow="${2:-0}"

  case "$code" in
    0)
      printf 'verified\n'
      return 0
      ;;
    2)
      if [ "$allow" = "1" ]; then
        printf 'allowed-unverified\n'
        return 0
      fi
      printf 'unverified\n'
      return 1
      ;;
    *)
      printf 'mismatch\n'
      return 1
      ;;
  esac
}
