# Infrastructure change log

Append-only, one line per change made **outside the repository** — Cloudflare resources, secrets,
DNS, the Windows build host, anything `git log` cannot show.

## Why this file exists

The repository is the record for everything that is in it. Infrastructure is not in it. When the two
disagree, the repository looks correct, production is wrong, and every gate stays green — which is
what happened on 2026-11-30: the whole backend was rebuilt with a new KV namespace, a new D1 database
with no tables, and no cron trigger, and nobody wrote it down anywhere. It was found three days later
by symptom ("nobody can log in and there are no logs"), and a day of diagnosis went into deciding
whether the problem was credentials or infrastructure. See
[BACKEND-COMPLEXITY-AND-NAVIGATION.md](BACKEND-COMPLEXITY-AND-NAVIGATION.md) §4.

A change that exists only in a dashboard, a terminal history, or someone's memory is not recorded.

## Rules

1. **Append; never rewrite.** A correction is a new line that says what it corrects.
2. **Say what changed, who did it, and how you read the state back.** `wrangler` printing success is
   not verification; `scripts/worker-remote-state.sh` reading the account is.
3. **No secret values.** Name the secret, never its contents — not even truncated.
4. **Name the resource id** when one is created or replaced (KV namespace, D1 database, R2 bucket).
   Those ids live only inside the account, which is exactly why an unrecorded rebuild is invisible.

## Log

| Date (UTC) | Who | Change | Verified by |
|---|---|---|---|
| 2026-11-30T14:40Z | **unknown** | Cloudflare backend re-created outside this repository: new KV namespace, new D1 database with **no tables applied**, Worker deployed from outside the checkout, **no cron trigger**. Device records and the audit log were lost with the old namespace. | Nothing at the time. Found 2026-12-03 by symptom (S376/S377); this row was written from that diagnosis, not from a record. |
| 2026-12-01T11:53Z | **unknown** | One administrator record (`uncletom`, super-admin) written directly into the new KV namespace, outside the repository. | Same — reconstructed from the S377 investigation. The value was held by the owner and is not recorded anywhere. |
| 2026-12-03T07:18Z | S377 | Applied the D1 schema (7 tables) and restored the hourly cron trigger; pointed `serverless/wrangler.toml` at the **live** resource ids (KV `38b15b23…`, D1 `133c4620…`). | `worker-remote-state.sh` 3 PASS; `select count(*) from sqlite_master` → 7; schedules endpoint → 1 (`0 * * * *`). |
| 2026-12-03T10:52Z | S378 (this session) | **No live change.** The deployed state was re-verified from the CI shape (credential in the environment only, no wrangler config file) while wiring `worker-state.yml`. | `docs/artifacts/s378-deployed-state-ci.txt` — 3 PASS, exit 0. Recorded so the next session knows the account was true as of that timestamp, and by which command. |

## What this log does not replace

`worker-state.yml` (added S378) checks the deployed state on every push to master and nightly, and
fails by name when the KV id, the D1 tables or the cron trigger are missing. That is detection.
This log is attribution: it says **who changed what and when**, which a check cannot.
