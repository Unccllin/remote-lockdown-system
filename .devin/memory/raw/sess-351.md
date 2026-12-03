# Session Capture — 2026-12-03 — sess-351

## Context
- Task: Reset the live uncletom admin credential after proving the supplied password was not the one on record, then exercise the admin plane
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
- The owner-supplied password did not match the stored hash: 6 encoding variants and 80 writer-quirk combinations (salt base64 vs utf8, iterations 1k-600k, sha256/sha512) all returned no match, so the hand-written record was never derived from it\n- Reset via scripts/serverless-admin-password.mjs patch (preserved id/role/created_at) + wrangler kv key put --remote + the tool verify login round-trip: 200, super-admin token\n- With the session: /api/devices [] , /api/admins one record, /api/setup/status admins:1, /api/audit [] immediately after a successful login — the login-auditing gap is now proven by measurement\n- /api/download/agent-installer and /api/download/service return 404 while agent (16.4MB) and installer (41.2MB, from R2) return 200; agent/dist is empty on this host so republishing needs a Windows build host\n- First backup can only be written on the 03:00Z cron tick; none existed at 07:3xZ

## Mistakes / Corrections
- mistake: the trace block first said the password was still unknown and a blocker; it was corrected in-session after the reset, because a stale status line is the exact defect this work exists to remove\n- mistake: nearly reported binary:installer missing from KV as a defect — it lives in R2 because it exceeds the 27 MiB KV cap

## Open Questions
- <none recorded>

## File References
- docs/artifacts/s377-amendments.txt\n- .devin/graph/trace.md\n- .devin/graph/current-state.md\n- serverless/wrangler.toml\n- scripts/worker-remote-state.sh\n- scripts/verify-worker.sh\n- docs/SERVERLESS-DEPLOY.md\n- docs/SERVERLESS-D1-CUTOVER.md

## Optional Fields (applied to consolidated memories)
- evidence_sources: <none>
- impact: <none>
- response: <none>
