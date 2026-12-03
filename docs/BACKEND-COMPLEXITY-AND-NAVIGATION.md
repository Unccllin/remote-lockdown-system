# Backend complexity, and how to navigate it

**Audience**: managers and owners who need to understand what the backend is, why it behaves the way it
does, and what to do when something breaks — without reading the source.
**Written**: 2026-12-03, after a production incident. **Every claim here was measured**; where a fact is
live state (a resource id, a count), the command that re-checks it is given next to it.

This is not a feature description. It is an operator's map: what the pieces are, why the system is more
complicated than it looks, the workarounds we actually use, and the decisions that are yours.

---

## 1. Summary for the manager

The product is a remote device-lockdown system. A small **agent** runs on each Windows machine; an
**admin app** (desktop) lets an administrator see the fleet and issue lockdown / recovery commands; a
**backend** sits between them, holding device records, credentials, commands and binaries.

The backend runs on **Cloudflare Workers** (the deployed system), with a second, older
**self-hosted server** kept for customers who must not use a cloud provider. That second path is the
main source of complexity: two ways to do everything, two stores, two auth implementations.

**What "workaround" means here.** Several operational needs have no first-class feature, so there is a
procedure instead: resetting an admin password, recovering from a deleted backend, re-enrolling a device
after its record was lost, replacing a stale binary. Those procedures are documented and tested, but
they are manual, and each has a trap that once cost real time. Section 5 is the list.

**The honest risk position.** On 2026-11-30 the whole backend was rebuilt outside the repository — new
database, new credential store, no scheduled jobs — and every automated check stayed green for three
days, because the checks only ever looked at a *local* copy. That gap is now closed (a live-state check
runs as part of deployment verification), but it is the clearest example of the structural weakness:
**the code and the deployed resources can drift apart silently.**

**Decisions this document asks for** are in §8: fund authenticated deployment checks in CI, fund login
auditing, fund signed releases, and decide who owns the Cloudflare account and the Windows build host.

---

## 2. The backend in plain terms

```
  each Windows PC                       Cloudflare (the deployed backend)
 ┌─────────────────┐                ┌──────────────────────────────────────────┐
 │ lockdown-agent  │  signed HTTPS  │  Worker "lockdown-serverless"            │
 │ (Windows svc)   │ ─────────────► │   · device check-in / commands           │
 └─────────────────┘                │   · admin login + permissions            │
                                    │   · binary downloads, enrolment          │
 ┌─────────────────┐                │                                          │
 │ Admin desktop   │  HTTPS +       │  stores:                                 │
 │ app (Electron)  │ ─────────────► │   KV    device + admin records (fast)    │
 └─────────────────┘  bearer token  │   D1    relational: replay protection    │
                                    │   R2    installers + encrypted backups   │
                                    │  scheduled job: hourly upkeep, 03:00 backup│
                                    └──────────────────────────────────────────┘

  alternative, self-hosted (not the deployed system):
 ┌─────────────────┐
 │ Express server  │  serves the API and the web dashboard; PostgreSQL or SQLite
 └─────────────────┘
```

| Piece | What it is | Where the truth lives |
|---|---|---|
| Agent | Windows service on each managed PC; checks in, receives commands | `agent/` |
| Admin app | Electron desktop app; talks to the Worker | `electron/`, `dashboard/` |
| Worker | The deployed backend (Cloudflare) | `serverless/` |
| Express server | The self-hosted alternative backend | `server/` |
| KV | Fast key-value store: devices, admins, audit, small binaries | Cloudflare account |
| D1 | Relational database: replay protection, enrolment claims | Cloudflare account |
| R2 | Object storage: large installers, encrypted backups | Cloudflare account |

**Numbers, as measured on 2026-12-03** (each re-checkable with the command in §6):

| Fact | Value |
|---|---|
| Admins on the live system | **1** (`uncletom`, role super-admin) |
| Devices enrolled | **0** — the fleet's records were lost in the 2026-11-30 rebuild |
| D1 tables | **7** (applied that morning; it had **0** before) |
| Hourly scheduled job | **1** trigger (`0 * * * *`), restored that morning |
| Backups available | **none yet** — the first possible one is the next 03:00 UTC run |
| Downloadable agent binary | **present** (16.4 MB) |
| Downloadable service / installer payloads | **missing** (404) — needs a Windows build host |

---

## 3. Why it is more complex than it should be

Six causes, each with what it means for you.

**1. Two backends.** The Worker (cloud) and the Express server (self-hosted) implement the same ideas
separately. Their admin passwords are stored differently (KV with PBKDF2 in the cloud; bcrypt
server-side), their feature sets differ (device token enrolment exists only in the cloud), and a fix in
one does not fix the other. *For you: "it works on our system" never automatically means "it works on a
customer's".*

**2. Configuration is live state, not code.** `serverless/wrangler.toml` names the storage resources by
id. Those ids exist only inside the Cloudflare account. A deployment check that bundles the code
therefore proves the code compiles, **not** that the resources still exist. *For you: a green build is
not a green deployment.*

**3. Three stores with different consistency.** KV is fast but eventually consistent (a write can take
up to ~60 s to be visible everywhere); D1 is relational and immediate but only used for replay
protection; R2 holds large files. A password change is not instant, and a device can be "created" a
minute before it can check in. *For you: "I changed it and it still fails" is often a timing statement,
not a bug.*

**4. The browser client has its own rules.** The admin app must send its requests to a base address that
ends in exactly `/api`. Typing it with a trailing slash once produced `…/api/api`, which passes the
setup check and then 404s every request. *For you: a login that fails instantly, with no server-side
record, is usually this — not a password.*

**5. Five secrets, five different consequences.** A missing session secret refuses logins outright; a
missing signing key makes auto-updates silently refused by devices; a missing backup key means backups
are skipped by design; a missing agent-key pepper affects enrolment; the break-glass token can mint a
super-admin. *For you: "which secret" determines "which symptom", and they are not interchangeable.*

**6. Brute-force protection looks like a wrong password.** Five wrong attempts on a username lock it for
15 minutes; twenty from one address lock that address. The user sees a refusal. *For you: password
support calls must first ask "what exactly does the message say" — a cooldown message is different from
a rejection.*

---

## 4. Worked example: the 2026-11-30 incident

This is the best way to show what the complexity costs, because it happened.

- The cloud backend was **rebuilt outside the repository**: a new credential store, a new database with
  **no tables**, the new code uploaded, and **no scheduled jobs**.
- The repository still named the **old** resources, which had been deleted. A deployment check bundles
  code without asking the account whether the ids exist, so it stayed green.
- The only administrator record was written into the new store a day later, outside the repository, with
  a password nobody else held.
- Every device's record was gone with the old store: enrolled machines were refused, silently, every
  few seconds.
- The audit log was gone too, and — separately — **logins were never audited by design**, so "no admin
  logs" was both a loss and a gap.

**What it looked like to users**: "nobody can log in, and there are no logs."
**What it was**: a replaced backend, one orphaned account, an empty database, and no scheduled jobs.
**Cost**: a day of diagnosis, because the symptom pointed at credentials and the cause was
infrastructure.

**What changed as a result** (done, verified): the repository now names the live resources; a
read-only check asks the account whether those resources exist, have tables, and have a schedule, and
**fails by name** when they do not (it also refuses to report "skipped" as "passed"); the database
schema and the hourly job were restored.

**What is still missing** (see §8): the check runs from a developer machine, not from CI, and nothing
reports a drift to anyone automatically.

---

## 5. The workaround playbook

Each row is a real procedure. "Proof" is how you know it worked — never trust the command's exit code
alone, read the state back.

| Situation | What to do | Proof it worked |
|---|---|---|
| **Last admin password is lost** | Log in as **any unregistered username** with the deployment's break-glass `ADMIN_TOKEN` as the password, or send it as a token. Then set a known password on the real account by rewriting its stored hash. Note: a *registered* username with the token as its password is refused on purpose. | A login returns success and a role. Then sign in with the new password. |
| **Password "refused" on one machine** | Check whether it is a **cooldown**: five wrong attempts lock the username for 15 minutes. Compare the record on the server to what you set; ask the user to type the value rather than paste it (a trailing space or newline fails). | The server's failure counter for that username and its lock expiry. |
| **"Which store is live?"** | Ask the account, not the repository: list the credential stores and databases, and compare with the ids in `serverless/wrangler.toml`. A wrong id produces "namespace not found" (KV) or "database could not be found" (D1). | The ids printed by the account match the file. |
| **Reset command "worked" but nothing changed** | The tool defaults to a **local** store unless `--remote` is passed; it then exits 0 and writes nothing in production. Always pass it, and read back. | The write prints "location: remote", and a read from the account shows the change. |
| **Devices fail to check in** | Three causes, in order: the device record does not exist (was it ever enrolled after a rebuild?); the device clock is more than 5 minutes out (signatures carry a timestamp); the agent's config file has a byte-order mark and won't parse. Re-enrol if the record is gone. | The device appears in the admin device list and its last check-in advances. |
| **Enrolment fails** | The enrolment-claims table must exist in the relational store; without it the claim write throws. | A claim returns success and the device appears. |
| **No backups / no alerts** | The hourly schedule must be registered on the deployment. Re-apply the triggers from the config (this updates routes and schedules only, not the running code). | The account reports the schedule, and a backup object appears after the next 03:00 UTC run. |
| **A download is 404** | The binary is published as a set; if any piece is missing, the set is refused. Rebuild on a Windows build host and publish from that directory. Large installers live in object storage because they exceed the key-value size cap. | Each download path returns a size, and the advertised checksum matches. |
| **Device rejects an update** | Auto-updates are signed; without the signing key the release metadata is unsigned and a pinned agent must refuse it. | The published metadata carries a signature. |
| **"Device already exists" (409)** | A duplicate hostname is refused. Confirm it is genuinely the same machine before forcing, because forcing re-keys a device that may be live. | The device reappears with a new key. |

---

## 6. Where the truth lives

The rule that came out of the incident: **read back the state the system sees — not the exit code of a
command that was supposed to change it.**

| Question | Command (from `serverless/`) | What it proves |
|---|---|---|
| Is the deployment alive? | `curl <worker>/api/health` | The service answers |
| How many admins? | `curl <worker>/api/setup/status` | `admins: N` |
| Which storage does it actually use? | `npx wrangler versions view <id>` | The bound ids |
| Do those ids exist? | `npx wrangler kv namespace list` · `npx wrangler d1 list` | Existence |
| Does the database have its tables? | `npx wrangler d1 execute lockdown --remote --command "select count(*) from sqlite_master"` | The count |
| Is the hourly job registered? | `curl` the account's schedules endpoint | The schedule list |
| What is the deployment doing *now*? | `npx wrangler tail lockdown-serverless` | Live requests |
| All of the above, in one gate | `scripts/worker-remote-state.sh` | Pass / named failure / loud skip |

Two habits worth institutionalising:

1. **Never omit `--remote`.** A local write exits 0 and changes nothing in production.
2. **Distrust a check that cannot fail.** If a verification step passes when the thing it checks is
   absent, it is decoration. The new live-state check was proven by running it against the broken
   system first (it failed by name) and only then against the repaired one.

---

## 7. How to navigate: who does what

| Decision / task | Owner | Where it is done |
|---|---|---|
| Cloudflare account, billing, secrets | Account owner | Cloudflare dashboard / `wrangler secret put` |
| Deploying a new version | Engineer with the account | `wrangler deploy` from `serverless/` |
| Rebuilding Windows binaries | Engineer with a Windows build host | `agent/build.ps1`, then the publish script |
| Creating admins / roles | Administrator | Admin app (needs a working account) |
| Enrolling a device | Field technician | Installer with a one-time token |
| Restoring data | Account owner | Encrypted backup in object storage (merge restore) |
| Repository truth | Engineering | `.devin/` (session history), `docs/artifacts/` (evidence) |

**A simple decision tree for "something is broken":**

1. Does `/api/health` answer? No → the deployment or the network; escalate to whoever holds the account.
2. Does the admin app fail *before* any request reaches the server? (The server records nothing.) → the
   app's stored base address; it must end in exactly `/api`.
3. Does a login return a **cooldown** message? → wait, or have the owner clear the counter; it is not a
   password problem.
4. Does a login return "invalid credentials" with the right password? → compare the stored record, then
   reset it; do not retry in a loop.
5. Do devices fail to check in while the admin app works? → the device record or the device clock, not
   the backend.
6. Is the database empty or the schedule missing after an infrastructure change? → the deployment was
   rebuilt without applying the schema/triggers; apply them, then re-check.

---

## 8. What to fund, and the decisions to make

| # | Gap | Consequence today | Recommendation |
|---|---|---|---|
| 1 | The live-state check runs locally, not in CI | A rebuild can go unnoticed for days | Run it on every deployment with a scoped, read-only credential |
| 2 | Logins are not audited (both backends) | No record of who signed in, when, or from where | Add an audit entry on success **and** failure |
| 3 | Releases are not signed | Devices refuse updates; Smart App Control blocks the admin app | Provision the update-signing key and a code-signing certificate |
| 4 | Backups are unverified | Nobody knows whether a restore would work | Assert a backup object exists daily, and rehearse one restore |
| 5 | Windows binaries must be built on a Windows host | A missing publish blocks service installs and updates | Pin a build host, or move the build into CI |
| 6 | Two backends, one team | Every feature is implemented twice or drifts | Decide whether the self-hosted path is a supported product or a reference implementation |
| 7 | No owner of record for infrastructure changes | An out-of-band rebuild has no trace | Require infrastructure changes to be logged, even when done in the dashboard |

**Three questions that need an answer, not an engineer:**

1. Is the self-hosted (non-Cloudflare) backend a supported product, or best-effort? The answer sets how
   much parity work is justified.
2. Who is the named owner of the Cloudflare account and the Windows build host? Today, an
   infrastructure change can happen with no record.
3. Do we require signed releases before any further fleet rollout? Without the signing key, update
   delivery cannot be trusted by a pinned agent.

---

## 9. Known gaps (as of 2026-12-03)

- **Login auditing** — absent in the cloud and self-hosted backends. A successful login leaves no trace.
- **Backups** — none exists yet; the schedule was restored on 2026-12-03, so the first one is the next
  03:00 UTC run. Treat the fleet as unrecoverable until one is verified.
- **Fleet** — zero devices enrolled; previously enrolled machines must be re-enrolled.
- **Two binaries** (`agent-installer`, `service`) return 404; they need a Windows build.
- **Update signing** — metadata is unsigned, so a pinned agent refuses updates.
- **Firmware** — two boot/firmware enforcement paths are deliberately not validated on live hardware
  (a failed run can leave a machine needing a physical visit).

---

## 10. Glossary

| Term | Meaning |
|---|---|
| **Worker** | Cloudflare's serverless runtime; our deployed backend |
| **KV** | Cloudflare's key-value store; fast, eventually consistent |
| **D1** | Cloudflare's relational database (SQLite-compatible) |
| **R2** | Cloudflare's object storage; large files and backups |
| **Cron trigger** | A scheduled job on the Worker; ours runs hourly and backs up at 03:00 UTC |
| **PBKDF2 / bcrypt** | Password-hashing functions; admin passwords are never stored in readable form |
| **Break-glass token** | A pre-shared secret that can mint a super-admin session for recovery |
| **Enrolment** | Registering a new device, by one-time token or by an admin |
| **Replay protection** | Rejecting a repeated signed request; needs the relational store's unique constraint |
| **Eventual consistency** | A write that becomes visible everywhere only after a short delay |
| **`--remote`** | The flag that makes a storage command act on the deployed store rather than a local copy |

---

*This document describes the system as measured on 2026-12-03. Live-state facts (counts, ids) change;
use §6 to re-check rather than quoting §2 from memory.*
