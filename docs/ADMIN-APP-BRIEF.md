# Remote Lockdown Admin — what it is, and what it does for the company

**Audience**: management and IT decision-makers · **Status date**: 2026-11-30 ·
**Companion documents**: `docs/COMPANY-SETUP-COST.md` (what it costs), `docs/SECURITY.md`,
`docs/GDPR_LIA.md`

---

## In one paragraph

Remote Lockdown Admin is a desktop console for protecting company laptops. IT enrols each
laptop once; from then on the console can **remotely lock the machine and encrypt its sensitive
folder** when the laptop is reported stolen, **unlock and decrypt it** when it comes back, and
keep a record of who did what. The device does the work — it holds no inbound connection, needs
no VPN, and works from any branch or home connection. The company runs its own instance: there
is no licence fee and no per-seat charge, only the cloud bill.

---

## 1. What the person rolling it out actually does

| Step | Who | Time |
|---|---|---|
| Install the console on one IT laptop (Windows) | IT, once | ~20 minutes |
| Enrol a laptop: name it in the console, download its install script, run it once | IT, per laptop | 10–15 minutes |
| Confirm the laptop checked in (appears "active" in the console) | IT, per laptop | under 5 minutes |

Everything after that is the console and the device talking to each other. **No ports are opened
on the device, no VPN, no inbound firewall rule** — the device polls outwards over HTTPS, so a
branch behind a locked-down router behaves exactly like head office.

---

## 2. What IT can do from the console

1. **See every enrolled laptop** with its status (`active`, `stolen`, `locked`, `recovering`) and
   when it last checked in.
2. **Flag a laptop stolen** — the device locks its screen and encrypts the sensitive folder.
3. **Recover it** — screen unlocks, files decrypt.
4. **Release with a duress code** — an unlock that looks normal but re-locks after a short delay,
   for the case where the person recovering the machine is not safe.
5. **Track a flagged device** — check-in times, network location where available (see §5 for the
   current limit on that).
6. **See what happened** — an audit trail of logins, enrolments, lockdowns and recoveries.
7. **Separate duties** — `viewer`, `operator` and `super-admin` roles, so the branch technician
   can flag and recover devices without being able to create or delete administrators.

**Dead-man switch**: if a laptop is **flagged stolen** and then cannot reach the console for 24
hours (the default), it locks itself. A thief who takes the machine offline therefore buys at
most a day, rather than indefinite use of an unprotected laptop. The switch deliberately does
**not** fire on mere silence: a laptop that sleeps, or is simply off, or is flagged by mistake and
comes back online, is never locked by it — the condition is *stolen and offline*, not *offline*.
That distinction is the difference between a safety feature and a fleet that locks itself.

---

## 3. How it helps the company

| Concern | What this changes |
|---|---|
| **Loss from theft** | Data on the laptop is encrypted and the screen is locked within minutes of the report, not when someone next visits the site. Recovery is reversible, so a false alarm costs a click, not a reimage. |
| **Data-protection exposure** | A stolen laptop reported and locked is a materially smaller breach than one left running. The audit trail documents what was done and when, which is what an incident review or a regulator asks for. |
| **IT time** | No site visit, no remote-desktop session, no "bring it to the office". One console, one click, from anywhere. Recruiting or redeploying a laptop is an enrol, not a rebuild. |
| **Branch offices** | Outbound-only design means no per-site firewall or VPN work. The same procedure works at head office and at the smallest branch. |
| **Asset records** | The console is the register: which devices exist, who owns them, when each was last seen. |

---

## 4. What it does **not** do

Being explicit here is part of the value — these are not marketing caveats, they are the
conditions under which the product is honest.

- **It is not a spy tool.** It reports check-ins and, where configured, approximate location. It
  does not read files, keystrokes or screens.
- **Location is currently unavailable on this deployment.** The geolocation key is a placeholder,
  so no device enrolled today can produce a map location. It needs a Google Maps key (usage-based)
  before tracking is meaningful — see `docs/COMPANY-SETUP-COST.md`.
- **The installers are unsigned.** Windows shows "Unknown Publisher", and on a machine with
  **Smart App Control** enabled the agent is *blocked outright with no override* (measured on a
  real Windows 11 machine on 2026-11-30). Code signing — Azure Trusted Signing or an OV
  certificate — is the fix, and it is optional-but-recommended in the cost document.
- **Two boot-level protections are engineered but not hardware-proven.** The boot configuration
  lock and the HP firmware password path are unit-tested only; running them for real needs a
  sacrificial machine. The screen lock, encryption, recovery, duress, tracking and integration
  paths have been exercised on real hardware.
- **It protects data, not the physical machine.** A stolen laptop can still be wiped; the point is
  that the data is not readable in the meantime.

---

## 5. Where it stands today (measured, not estimated)

| Item | State |
|---|---|
| Console installed and running on a company Windows 11 machine | **yes** — v1.0.6 at the time of writing, v1.0.7 available |
| Backend deployed (Cloudflare Worker + storage) | **yes**, live and answering health checks |
| Devices enrolled | **3**, all `active` (FRANKENSTEIN, MOLE, DESKTOP-VKRMBR2) |
| Enrolment backend proven end to end | **yes** — token claim created a device, installer download verified by file hash |
| Install script per device | **200 OK** for every enrolled device |
| Token one-liner enrolment (`iex (irm …/api/enroll/setup.ps1)`) | installer binary was stale (built May 2026); **replaced and verified on 2026-11-30** — end-to-end run still to be observed on a real machine |
| Map/tracking | **blocked** on the geolocation key (§4) |
| Windows SmartScreen / Smart App Control | **unsigned** — SAC machines will block the agent until signed or SAC is turned off |

Nothing above is a promise; each row is a thing that was run or checked on 2026-11-30.

---

## 6. What it costs

Headline figures from `docs/COMPANY-SETUP-COST.md`, which carries the full breakdown and the FX
date (1 USD = KES 130.06 on 2026-11-26):

- **No licence fee, no per-seat charge.** The company runs its own instance.
- Cloudflare: **~KES 2,100/month up to 25 devices**, ~KES 3,600/month at 50, ~KES 6,600 at 100.
- Optional code-signing certificate: **KES 26,000–52,000/year** (removes the "Unknown Publisher"
  warning and is the only way to run on Smart App Control machines).
- Optional domain: ~KES 1,600/year. Decide **before** enrolling devices — it is baked into each
  device's server address.
- Labour: **1–2 days** to stand up the platform, **10–15 minutes per laptop** thereafter.

Capacity, for planning: a healthy device costs about **288 requests a day** (one every 5 minutes;
locked devices poll faster, stolen ones faster still). That puts roughly **340 devices** inside
Cloudflare's free daily allowance, and a four-figure device count inside the paid tier. The lever
is the poll interval, not the device count.

---

## 7. What is needed before a branch rollout

1. **Decide the code-signing question.** Without it, every install shows a security warning and
   any Smart App Control machine will refuse to run the agent. This is the single largest rollout
   risk and it is a purchase decision, not a technical one.
2. **Check Smart App Control on each target machine** before going on site —
   `(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name
   VerifiedAndReputablePolicyState').VerifiedAndReputablePolicyState` — `0` or absent is fine,
   `1` means the agent will not run until §1 is settled.
3. **Decide the geolocation key**, if map location is part of what was promised.
4. **Enrol one branch machine as a pilot** and watch it check in before booking a site visit.
5. **Keep the admin password in a password manager.** There is no self-service password reset;
   recovery is a support action.

---

## Appendix A — how it works, for the technical reviewer

- **Console**: an Electron desktop application. It ships the admin UI and serves it locally; every
  data call goes to the backend over HTTPS. It holds no local database.
- **Backend**: a Cloudflare Worker (serverless). Storage is Cloudflare KV (devices, administrators,
  commands, small binaries), R2 (large installers, encrypted backups) and D1 (relational
  integrity for replay protection and token claims). An hourly scheduled job handles retention,
  nonce purging, alerting and daily backups.
- **Agent**: a Windows service on each managed device. Polls the backend over outbound HTTPS only,
  uses an adaptive interval (5 minutes when healthy, 1 minute when locked, 30 seconds when stolen
  or tracking, 10 seconds while a command is pending), queues commands while offline, and enforces
  the lockdown locally even when the backend is unreachable.
- **Trust boundary**: each device authenticates with its own key; administrators authenticate with
  a username and password and receive a signed session token. A break-glass token exists for
  recovery from a lost administrator password, and is deliberately root-equivalent.
- **Self-hosting alternative**: the same codebase also ships an Express + PostgreSQL deployment
  behind Caddy for organisations that cannot use Cloudflare. The desktop console can point at
  either.

## Appendix B — roles

| Role | Can do |
|---|---|
| `viewer` | read devices, alerts, audit log |
| `operator` | everything above, plus enrol, flag stolen, recover, download installers |
| `super-admin` | everything above, plus manage administrators, approve re-arms, retrieve EFS certificates |

Every action that changes a device's state is written to the audit log with the acting
administrator's identity.

## Appendix C — security and privacy posture

- Device data at rest in Cloudflare storage; backups encrypted with a key that only the operator
  holds (escrow it — lose it and backups are unreadable by design).
- Login attempts are rate-limited and lock out; sessions are signed tokens with an expiry.
- A data-protection assessment already exists in this repository (`docs/GDPR_LIA.md`), together
  with a privacy policy (`docs/PRIVACY_POLICY.md`) and terms (`docs/TERMS_OF_SERVICE.md`).
- The product does not collect file contents, keystrokes or screen contents. What it collects is
  listed in the privacy policy and is limited to device identity, check-in times, and — once a key
  is configured — approximate network location.

---

*This document describes a system whose status was measured on 2026-11-30. Where something is not
yet true — location, code signing, two boot-level paths — it says so plainly rather than leaving
the reader to discover it during a rollout.*
