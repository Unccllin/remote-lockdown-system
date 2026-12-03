# Session Capture — 2026-12-03 — sess-350

## Context
- Task: Apply the S376 amendments: repo truth about production, a remote-state gate, and safe production repair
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
- serverless/wrangler.toml now names the live KV 38b15b23…, D1 133c4620…, compat 2026-11-25/nodejs_compat; deploy --dry-run prints the new ids\n- scripts/worker-remote-state.sh checks KV existence, D1 user-table count from sqlite_master, and cron schedules; exit 2 is a loud SKIP when unauthenticated, wired into verify-worker.sh\n- The gate was proven with teeth BEFORE the repair (exit 1 naming 0 tables and no cron), then passed after\n- Production repaired: d1/schema.sql applied (7 tables) and cron 0 * * * * restored with wrangler triggers deploy (triggers only, code version untouched)\n- wrangler d1 list num_tables is NOT authoritative — reported 0 for a database with 7 tables (broke the new gate's first version)\n- Docs now carry measurement dates on live-state claims, so stale projections read as dated rather than current

## Mistakes / Corrections
- mistake: the new gate trusted d1 list --json num_tables and failed a repaired database; count from sqlite_master instead\n- mistake: nearly ran 'wrangler deploy' to restore the cron, which would have replaced production code with a version this host cannot test; 'wrangler triggers deploy' changes triggers only

## Open Questions
- <none recorded>

## File References
- serverless/wrangler.toml\n- scripts/worker-remote-state.sh\n- scripts/verify-worker.sh\n- docs/SERVERLESS-DEPLOY.md\n- docs/SERVERLESS-D1-CUTOVER.md\n- docs/artifacts/s377-amendments.txt\n- .devin/graph/trace.md\n- .devin/graph/current-state.md

## Optional Fields (applied to consolidated memories)
- evidence_sources: <none>
- impact: <none>
- response: <none>
