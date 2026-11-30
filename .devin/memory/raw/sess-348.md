# Session Capture — 2026-11-30 — sess-348

## Context
- Task: Diagnose 'device enrolled but never checks in' on DESKTOP-N6OPI8B; ship the S374/S375 fixes (worker release, KV binary chain, re-key guard, token flow proof, dashboard badge)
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
- verifyAgentAuth (serverless/agent-routes.ts) returns bare null -> 401 for SIX different causes: missing headers, malformed nonce, unknown key hash, bad signature, timestamp outside signatureWindowSeconds (default 300s), replayed nonce. One code, six meanings - diagnosing needs agent.log plus a clock comparison.
- The token claim is unsigned and carries no timestamp, so a machine with a badly skewed clock ENROLS fine and then 401s on every signed check-in. Measured: clock +52,932 s (14h42m) vs a 300 s window; Set-Date -Adjust -52932 fixed it, check-in 5 s later.
- handleInstaller mints a new api_key on every GET /api/installer/:id; a second download orphans the installed agent (401 forever, no model). Now guarded with 409 unless ?force=1.
- Device record's last_checkin is null at enrolment; the authoritative value is device_checkin:<id> metadata. A guard reading the record would never fire.
- wrangler kv key defaults to the LOCAL Miniflare store without --remote; the local store had two admins (uncletom, dev) while production had one - which explained admins:1 vs a two-record KV read. 17MB KV values took ~90 s to appear at the edge.
- A module worker may only export handlers; export const at module scope made wrangler deploy publish a worker that cannot start (caught by make verify-worker, invisible to tsc --noEmit).
- D1 database lockdown existed with 0 tables; d1/schema.sql --remote must run before deploying D1-dependent code.
- A UTF-8 BOM (PowerShell 5.1 Set-Content -Encoding UTF8 writes one) makes the frozen agent exit at startup with JSONDecodeError on a stderr a service does not have - silent non-check-in. Fixed with encoding='utf-8-sig' plus a logged CONFIG ERROR.
- Task Scheduler defaults to DisallowStartIfOnBatteries, so remote launches silently queue on a laptop at 79% battery. Use -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries.
- binary:installer held a 2026-05-04 NSIS build that cannot accept --server-url/--token/--silent; the token flow exited 2 until the KV chain was refreshed to one build (all four artefacts, hash-verified through /api/download/*).
- Release metadata advertised the release tag (1.0.8) while agents report AGENT_VERSION (1.0.5), which would make update_available permanently true; the workflow now reads AGENT_VERSION. The metadata is still UNSIGNED because UPDATE_SIGNING_KEY is unset, and verify_update_signature fails closed on an empty signature.
- v1.0.9 is the first release whose SHA256SUMS covers the admin installers (4 entries); the merge job now waits for the app jobs and fails if it hashed none.

## Mistakes / Corrections
- Masked exit codes twice: 'cmd | tail' reports tail's status, so a build that died in 2 s read as 'completed, exit 0', and 'git push | tail' hid the real result.
- Swapped the installed dashboard under a RUNNING Electron app, then reported the new bundle as live while an old 11:13 process was still serving. Verify by what the actor serves (HTTP), not by files on disk.
- 'wrangler tail | grep' wrote a 0-byte file because grep block-buffers when piped; redirect to a file unfiltered, then filter.
- A shell loop used ${pair%%:*} on 'binary:agent:/path', which strips at the first colon and published under the key 'binary'. Keys need explicit literals.
- My PowerShell template used '<paste the token>', and the operator pasted the angle brackets with the token - the claim was rejected. Never use angle-bracket placeholders in copy-paste commands.
- Deleted a crash.log from a test install directory without reading it first.

## Open Questions
- <none recorded>

## File References
- serverless/agent-routes.ts
- serverless/worker.ts
- serverless/kv-store.ts
- agent/agent.py
- .github/workflows/release.yml
- scripts/publish-serverless-binaries.mjs
- docs/artifacts/s375-agent-401-diagnosis.txt
- docs/SERVERLESS-DEPLOY.md

## Optional Fields (applied to consolidated memories)
- evidence_sources: <none>
- impact: <none>
- response: <none>
