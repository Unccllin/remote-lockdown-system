# Session Capture — 2026-11-30 — sess-347

## Context
- Task: Fix the Electron admin-app setup drift found while writing the company-machine install guide (Windows, prebuilt installer, existing Worker)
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
- The Electron app is a serverless shell: main.js starts only a static file server and injects ELECTRON_API_BASE_URL into preload; config.worker_url becomes the dashboard axios baseURL, and the dashboard requests bare paths (/devices) while the Worker serves them under /api, so the stored URL must end in /api (measured: /health 404, /api/health 200 serverless:true, /devices 404, /api/devices 401).
- setup.html confirm() already appended /api before this session, so the pre-filled bare-host Worker URL was cosmetic; the only real defect was endsWith('/api') turning a pasted '.../api/' into '.../api/api'.
- Release asset names come from build.artifactName "${name}-${version}.${ext}": remote-lockdown-admin-1.0.5.exe/.msi/.dmg/.AppImage. README.md and docs/E2E_TEST.md claimed Remote-Lockdown-Admin-Setup-x.y.z.exe, which has never existed.
- No published checksum covers the admin installer: SHA256SUMS and SHA256SUMS-<platform> contain only agent/watchdog/recovery binaries.
- The Windows installer is perMachine (UAC) and unsigned - release.yml:452-454 still has AZURE_TRUSTED_SIGNING_* commented out and build.win.verifyUpdateCodeSignature is false, so SmartScreen says Unknown Publisher.

## Mistakes / Corrections
- Claimed the wizard pre-fill was a trap before reading setup.html's confirm() handler; it already normalized. Corrected in the same session. Read the handler body before asserting what a UI path does.

## Open Questions
- <none recorded>

## File References
- electron/setup-wizard.js
- electron/setup.html
- electron/tests/validateWorkerUrl.test.js
- README.md
- docs/E2E_TEST.md
- docs/artifacts/s374-electron-url-normalization.txt

## Optional Fields (applied to consolidated memories)
- evidence_sources: <none>
- impact: <none>
- response: <none>
