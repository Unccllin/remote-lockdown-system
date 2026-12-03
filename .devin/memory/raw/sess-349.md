# Session Capture — 2026-12-03 — sess-349

## Context
- Task: Diagnose why nobody can log into the Remote Lockdown System, with owner-granted read-only Cloudflare access
- Environment: <not specified>
- Duration: <not specified>

## Decisions Made
- <none recorded>

## Actions Taken
- <none recorded>

## Outcomes
- What worked: <not recorded>
- What failed: <not recorded>
- What was unexpected: <not recorded>

## Learnings
- Production was re-created out of band on 2026-11-30T14:40Z: KV 38b15b23…, D1 133c4620… (num_tables 0), no cron schedules, compat 2026-11-25; repo wrangler.toml still names the dead KV 84b24c0c… and D1 979c503f…\n- The live Worker has schedules: [] so no retention, alerts or 03:00 backups run; absent backup objects are a consequence, not a naming mismatch\n- The only admin uncletom was written out of band on 2026-12-01T11:53:36Z (id 7949fab86, 9 hex) with a password 300 repo-derived PBKDF2 candidates do not match\n- Login endpoint is healthy: 401 for wrong creds, 404 for /api/api and /auth/login, OPTIONS 200 with ACAO *, no lockout active\n- Field devices are orphaned: 6x POST /api/agent/checkin 401 from two Nairobi IPs in 5 minutes, because the devices key does not exist\n- Neither backend audits authentication, and the audit store lives in KV, so 'no admin logs' is both a wipe and a design gap\n- wrangler deploy --dry-run exits 0 while binding a deleted KV namespace; verify-worker.sh uses dry-run + local Miniflare, so no gate can see remote state

## Mistakes / Corrections
- mistake: first inferred a deploy from this repo would fail loudly on the dead namespace — the dry-run proved it succeeds and binds the dead id; measure, do not extrapolate\n- mistake: asserted 'nobody else holds that admin password' before testing it — replaced with a measured 300-variant PBKDF2 negative\n- mistake: treated schedules:[] as implied by missing backups instead of querying the schedules endpoint directly

## Open Questions
- <none recorded>

## File References
- docs/artifacts/s376-login-outage-diagnosis.txt\n- .devin/graph/trace.md\n- .devin/graph/current-state.md\n- serverless/wrangler.toml\n- serverless/worker.ts\n- serverless/admin-auth.ts\n- serverless/kv-store.ts\n- serverless/backup.ts\n- server/src/routes/auth.js\n- docs/SERVERLESS-DEPLOY.md\n- docs/SERVERLESS-D1-CUTOVER.md\n- scripts/verify-worker.sh

## Optional Fields (applied to consolidated memories)
- evidence_sources: <none>
- impact: <none>
- response: <none>
