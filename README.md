# Remote Device Lockdown System

Anti-theft system for field devices. Lets IT admins remotely flag a stolen device, encrypt its sensitive data folder, and lock the screen — all reversible when the device is recovered.

```
remote-lockdown-system/
├── server/          # Node.js / Express API + PostgreSQL + serves dashboard
├── dashboard/       # React + Vite + Tailwind admin UI (built, served by server)
├── agent/           # Python background agent (runs on managed device)
├── electron/        # Electron desktop app (packaged admin + agent installer)
├── docs/            # Legal, security, and testing documentation
└── docker-compose.prod.yml  # Cloud deployment (Postgres + Caddy + server)
```

The server serves both the API (`/api/*`) and the built dashboard (static
files + SPA fallback) from a single Express process on one origin. This
eliminates CORS configuration and ensures the dashboard loads even when
the database is down — the React app handles API failures via error toasts.

---

## Quick Start

### Option A: Install as Desktop App (Recommended)

1. Download the installer from [GitHub Releases](https://github.com/unccllin/remote-lockdown-system/releases)
   - **Windows:** `remote-lockdown-admin-x.y.z.exe` (NSIS) or `remote-lockdown-admin-x.y.z.msi`
   - **macOS:** `remote-lockdown-admin-x.y.z.dmg`
   - **Linux:** `remote-lockdown-admin-x.y.z.AppImage`

   Asset names come from `build.artifactName: "${name}-${version}.${ext}"` in
   `electron/package.json`, so they are lowercase and carry no `Setup` segment — earlier
   revisions of this file listed `Remote-Lockdown-Admin-Setup-x.y.z.exe`, which does not
   exist. The release's `SHA256SUMS` / `SHA256SUMS-<platform>` cover the **agent** binaries
   only; no published checksum covers the admin installer itself.
2. Run the installer and launch "Remote Lockdown Admin". The Windows installer is
   `perMachine`, so it needs an admin (UAC) prompt, and it is **unsigned** — SmartScreen
   shows "Unknown Publisher" until CI signing is switched on (`docs/CODE_SIGNING.md`).

   **Smart App Control is a hard block, not a warning.** On a Windows 11 machine with Smart App
   Control enforcing (`VerifiedAndReputablePolicyState = 1`), the installer's files land fine but
   the app cannot start at all — code integrity kills the process with event Id 3077/3118 in
   `Microsoft-Windows-CodeIntegrity/Operational`, and there is **no "Run anyway"**. Only two
   answers: turn Smart App Control off (one-way — re-enabling needs a Windows reset) or sign the
   build. Measured on a real machine in `docs/artifacts/s374-windows-install-desktop-amssl3t.txt`.
3. On first run the setup wizard asks for the Worker URL. Enter it **with the `/api`
   suffix** (`https://<worker-host>/api`): the dashboard uses that value as its API
   baseURL, and the Worker serves routes under `/api`.
4. Create your admin account on first run, or log in if the deployment already has one
5. Click "Enroll New Device" to enroll a device and download the agent installer

The desktop app is a **serverless shell**: it ships the dashboard and needs a deployed
Cloudflare Worker to talk to (see `docs/SERVERLESS-DEPLOY.md`). It does not bundle the
Express admin server or a database. Auto-updates via GitHub Releases.

See [electron/README.md](electron/README.md) for build + sign instructions.

#### Managed device requirements (Windows)

Target machines are plain Windows boxes — **no WSL, no Python, no NSSM is
installed or required by the supported paths.** Everything runs from the frozen
PyInstaller binaries:

| Path | What runs on the target | Needs WSL / Python? |
|------|------------------------|---------------------|
| One-click installer (`.exe`, NSIS) | `certutil` to decode config, `sc.exe create/start` for the agent + watchdog services, registry entries for Add/Remove Programs | No — nothing else on the machine |
| ZIP + `install.ps1` | PowerShell, the bundled `nssm.exe`, same frozen exes | No — NSSM ships inside the ZIP |
| `agent/install_service.ps1` (repo dev script) | system `python` + NSSM from PATH | **Yes — Python required.** Development convenience only, not a supported target path |

WSL appears in this repository only in `scripts/verify-environment.sh` and the
verify-environment skill, which use WSL interop from a Linux dev box to
syntax-check the PowerShell installers. That is a developer convenience: no
artifact shipped to a target device depends on it.

### Option B: Cloud Deployment (Docker)

```bash
cp .env.prod.example .env.prod
# Edit .env.prod with your domain, DB password, JWT secret, etc.
# Dev/test stack (SQLite-free server, Docker secrets):
make dev-up          # generates ./secrets on first run, then starts the stack

# Production stack (Postgres + Caddy):
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
```

This starts PostgreSQL, the admin server, and Caddy (auto-HTTPS).
Navigate to `https://your-domain.com` and create your admin account.

### Option C: Development Setup

#### 1. Prerequisites
- Node.js 20+, npm
- PostgreSQL 14+ (or use SQLite for development)
- Python 3.10+

#### 2. Server

```bash
cd server
npm install

# Copy and fill in your values
cp .env.example .env

# Create the DB, then run migrations
createdb lockdown_db
node src/db/migrate.js

# Start dev server
npm run dev
```

#### 3. Dashboard

```bash
cd dashboard
npm install
npm run dev
# Open http://localhost:5173
```

Create your first admin account by POSTing to `/api/setup/create-admin`
(this endpoint only works while no admin exists — it returns 403 once the
first admin has been created, so it cannot be used to create rogue accounts):
```bash
curl -X POST http://localhost:3001/api/setup/create-admin \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"yourpassword"}'
```

#### 4. Agent (run on a VM/sandbox only)

```bash
cd agent
pip install -r requirements.txt
cp config.ini.example config.ini
# Edit config.ini with your server URL and shared key
python agent.py
```

---

## Screenshots

Captured from a live deployment: the desktop shell talking to the Cloudflare Worker, with one
real Windows machine (`FRANKENSTEIN`) enrolled and being tracked.

| | |
|---|---|
| **Sign in** | **Fleet overview** — live counts, recent agent activity |
| ![Sign in](docs/images/01-login.png) | ![Fleet overview](docs/images/02-fleet-overview.png) |
| **Devices** | **Device detail** — identity, API key, installer downloads |
| ![Devices](docs/images/03-devices.png) | ![Device detail](docs/images/04-device-detail.png) |
| **Enroll (serverless)** — points at the per-device installer | **Enroll (manual)** — the real install script |
| ![Enroll callout](docs/images/05-enroll-serverless-callout.png) | ![Enroll manual](docs/images/06-enroll-manual.png) |
| **PBL devices** — pre-boot lockdown fleet | **Audit log** |
| ![PBL devices](docs/images/07-pbl-devices.png) | ![Audit log](docs/images/08-audit-log.png) |

**Map view** — location reported by the enrolled agent:

![Map view](docs/images/09-map-view.png)

Regenerate with `node scripts/capture-docs-screenshots.mjs <url> <admin-password>` (needs the
dashboard dev server and Chromium; on this host also `LD_LIBRARY_PATH=~/.local/lib/nspr`).

## Architecture

```
Admin Dashboard (React SPA)
        │  same-origin, JWT auth
        ▼
  Express API (Node) ── also serves dashboard/dist (static + SPA fallback)
        │  Reads/writes
        ▼
  PostgreSQL
   ┌─────────────────────┐
   │ devices             │
   │ commands (queue)    │
   │ encryption_keys     │
   │ audit_log           │
   └─────────────────────┘
        ▲  Poll every 30s / x-agent-key
        │
  Python Agent (device)
```

## Lockdown Flow

1. Admin clicks **Flag as Stolen** → types hostname to confirm → server sets `status=stolen`, queues `lockdown` command
2. Agent polls → receives command → encrypts `LOCKDOWN_FOLDER` with a fresh Fernet key → escrows the key to the server before encryption (a crash must not lose it) → **disables the interactive account** → applies the lock screen (from a service in Session 0 this is `tsdiscon`; the overlay cannot be created there) → attempts the boot lockdown → ACKs
3. The ACK carries the evidence, and the dashboard shows it rather than a bare "locked":
   - `lockdown_effective` — true only when nothing was left unencrypted **and** logon was actually prevented **and** the boot layer did not roll back
   - `boot_lock_status` — `success` / `partial`, with per-layer counts in `boot_lock_detail`
   - `reason` + `next_action` — a machine-readable cause and the operator's next step when a layer cannot apply (e.g. the firmware already has a Setup password and the agent has no `uefi_password` configured, so the boot layers roll back and the machine is left encrypted and sign-in-blocked but not boot-locked)

## Recovery Flow

1. Admin clicks **Recover Device** → types hostname → server queues `unlock`, releases key to agent endpoint
2. Agent decrypts folder, removes lock screen, ACKs
3. `device.status` → `active`

## Location Reporting

A location report carries `latitude`, `longitude`, `source` (`ip` / `wifi` / `gps`),
`accuracy_meters`, `city`/`region`/`country` and `reported_at`. The dashboard shows the source and
the accuracy, and labels an IP-based fix **"Approximate — IP-based fix: resolves the ISP's
city-level location, not the device."** — so a marker is never mistaken for a position.

**What precision you get depends on the platform, not on a setting — and today it is city-level for
every install type:**

| install | `source` | precision |
|---|---|---|
| Windows **service** (LocalSystem, session 0) | `ip` | city-level, always |
| interactive agent in a signed-in user's session, no key | `ip` | city-level |
| interactive agent with `GOOGLE_API_KEY` **and** consent already granted to its own executable | `wifi` | tens of metres in a dense area |
| interactive agent with `GOOGLE_API_KEY` but no such consent (**the case this installer produces**) | `ip` | city-level |

Windows restricts the calls that return BSSIDs (`WlanGetNetworkBssList`, `WlanScan`,
`WlanGetAvailableNetworkList`, …) to processes that hold **precise-location consent**, and grants that
consent only through an explicit prompt a person accepts. Measured on lab hardware, with device-level
location switched **on** and a user logged in at the console: a service is refused
(`ERROR_ACCESS_DENIED`, rc=5), and so is a process created inside that user's session (rc=5, from both
`C:\Windows\System32` and outside it). **This product never requests that consent**, so no install type
obtains BSSIDs today, and `GOOGLE_API_KEY` alone changes nothing — without consent there are no
BSSIDs to send. The accurate statement is: the fix is the internet provider's booked location, devices
behind one egress plot at the same point, and the UI labels it approximate. See
[docs/adr/ADR-009-location-precision-by-install-type.md](docs/adr/ADR-009-location-precision-by-install-type.md)
and [docs/artifacts/s316-in-session-helper-probe.txt](docs/artifacts/s316-in-session-helper-probe.txt).

---

## Safety Rules

- **Only encrypts** `LOCKDOWN_FOLDER` (default: `~/SecureData`) — never system files or full disk
- **Key never stored locally** after locking — lives only in the server DB
- **TLS required** — set `verify_tls = true` in agent config
- **Two-step confirmation** on all destructive actions (must type device hostname)
- **Test on a VM only** — never run the agent on a production machine

---

## Environment Variables

### Server (`server/.env`)
| Variable | Description |
|---|---|
| `DB_*` | PostgreSQL connection |
| `JWT_SECRET` | Long random secret for signing tokens |
| `JWT_EXPIRES_IN` | Token lifetime (default `8h`) |
| `AGENT_SHARED_KEY` | Pre-shared key the agent uses to authenticate |
| `CORS_ORIGIN` | Optional. Dashboard origin for dev (e.g., `http://localhost:5173` for Vite). When unset, CORS is disabled (production same-origin). |

### Agent (env vars or `config.ini`)
| Variable | Description |
|---|---|
| `SERVER_URL` | Full URL of the server |
| `AGENT_SHARED_KEY` | Must match server's `AGENT_SHARED_KEY` |
| `DEVICE_HOSTNAME` | Hostname registered in the dashboard |
| `LOCKDOWN_FOLDER` | Folder to encrypt on lockdown |
| `POLL_INTERVAL` | Seconds between check-ins (default `30`) |

---

## Documentation

| Document | Description |
|----------|-------------|
| [docs/PRIVACY_POLICY.md](docs/PRIVACY_POLICY.md) | Privacy policy (GDPR/CCPA compliant) |
| [docs/TERMS_OF_SERVICE.md](docs/TERMS_OF_SERVICE.md) | Terms of service / EULA |
| [docs/GDPR_LIA.md](docs/GDPR_LIA.md) | GDPR Legitimate Interest Assessment |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model + security architecture |
| [docs/CODE_SIGNING.md](docs/CODE_SIGNING.md) | Code signing guide (Windows + macOS) |
| [docs/E2E_TEST.md](docs/E2E_TEST.md) | End-to-end test guide |
| [electron/README.md](electron/README.md) | Electron app build + sign instructions |

---

## Testing

```bash
# Agent tests (Python)
cd agent && pip install -r requirements.txt && pip install pytest && pytest tests/ -v

# Server tests (Node.js)
cd server && npm install && npm test

# Dashboard tests (React)
cd dashboard && npm install && npm test
```

Run everything with one command:

```bash
make full-verify     # graph invariants, lint, all five suites, E2E, env and artifact checks
```

Three gates need a tool that plain `npm`/`pip` install does not give you, and each one
**fails loudly** rather than linting less than CI does:

| gate | needs | how |
|------|-------|-----|
| `lint-agent` | `ruff` **0.17.5** (the version CI installs) | `agent/.venv/bin/pip install -r agent/requirements-dev.txt`; the target runs `scripts/lint-agent.sh`, which finds the venv, PATH or python3 |
| `lint-workflows` | `actionlint` 1.7.12 **and** `shellcheck` 0.10.x | both are static binaries; actionlint bundles neither, and without shellcheck CI checks shell inside `run:` blocks that a local run would skip |
| `test-scripts` → `test_tls_floor.py` | a reachable Docker socket | the user must be in the `docker` group in the current login session (or the socket must be readable); the test is not softened to a SKIP when Docker is absent |

See [docs/E2E_TEST.md](docs/E2E_TEST.md) for the full end-to-end test flow.
