# Project Documentation Index

This is the central index for all documentation in the Remote Lockdown System.
Every document is listed below with a one-line description and a relative link.

---

## Architecture

| File | Description |
|------|-------------|
| [BACKEND-COMPLEXITY-AND-NAVIGATION.md](BACKEND-COMPLEXITY-AND-NAVIGATION.md) | Manager-facing map of the backend: what the pieces are, why it is more complex than it looks, the six structural causes, the 2026-11-30 worked example, the workaround playbook (situation → procedure → proof), where the truth lives (commands), who owns what, and the seven gaps to fund. Start here if you are not the engineer. |
| [ARCHITECTURE-V2.md](ARCHITECTURE-V2.md) | Firmware-persistent anti-theft system architecture (V2), synthesized from primary UEFI/bootkit sources. |
| [SECURITY.md](SECURITY.md) | Security architecture and threat model — assets, threats, and mitigations. |
| [RBAC_ACCESS_MATRIX.md](RBAC_ACCESS_MATRIX.md) | Role-based access control matrix mapping admin roles (viewer, operator, super-admin) to API endpoints and dashboard features. |
| [FLEETGUARD-DASHBOARD-PLAN.md](FLEETGUARD-DASHBOARD-PLAN.md) | Frontend-only dashboard improvement plan derived from the FleetGuard design reference. |
| [API.md](API.md) | Full REST API reference — every endpoint, auth requirements, request/response shapes, and rate limiting. |
| [openapi.yaml](openapi.yaml) | OpenAPI 3.0 specification covering all API endpoints with request/response schemas. |

## ADRs (Architecture Decision Records)

| File | Description |
|------|-------------|
| [adr/GRAPH-SPEC.md](adr/GRAPH-SPEC.md) | ADR for the node graph architecture — the center and heart of the project's phase/enforcement tracking. |
| [adr/DEBT-LEDGER.md](adr/DEBT-LEDGER.md) | Single source of truth for production-readiness debt items, close criteria, and status. |
| [adr/archive/REFACTOR-LOG.md](adr/archive/REFACTOR-LOG.md) | Archived refactor log listing every refactor needed to make the node graph the project center. |

## Deployment

| File | Description |
|------|-------------|
| [DEPLOYMENT.md](DEPLOYMENT.md) | Production deployment guide using Docker Compose — step-by-step from build to running stack. |
| [CODE_SIGNING.md](CODE_SIGNING.md) | Code signing guide for Windows (SmartScreen) and macOS (Gatekeeper) production distribution. |
| [BACKUP.md](BACKUP.md) | Backup and restore procedures for the database (encryption keys, device data, audit logs). |
| [WINDOWS-DEPLOYMENT.md](WINDOWS-DEPLOYMENT.md) | Installing the Windows admin console and agent at a client site, including the questions their IT will ask and the Smart App Control refusal that greets an unsigned build. |
| [SECURE-BOOT-PROVISIONING.md](SECURE-BOOT-PROVISIONING.md) | Per-machine Secure Boot owner-key enrolment for the PBL firmware — the repeatable sequence the D-130 ruling chose. |

## Testing

| File | Description |
|------|-------------|
| [E2E_TEST.md](E2E_TEST.md) | End-to-end test guide — full flow from admin install to device lockdown and recovery. |
| [LOAD_TESTING.md](LOAD_TESTING.md) | Load testing guide using k6 — verifies 1000+ device fleet polling at ~33 req/s. |
| [HARDWARE-TEST-CAPSULE.md](HARDWARE-TEST-CAPSULE.md) | Hardware test instructions for UEFI capsule updates on real target hardware. |
| [D-129-HARDWARE-RUNBOOK.md](D-129-HARDWARE-RUNBOOK.md) | The hardware window, executed once: per-path coverage truth, pre-window test work, ordered window-day commands, and the artifact rule for flipping enforcement paths to `verified-on-hardware`. |

## Operations

| File | Description |
|------|-------------|
| [DR_RUNBOOK.md](DR_RUNBOOK.md) | Disaster recovery runbook — concrete recovery procedures for likely production failure scenarios. |
| [PBA_RECOVERY_RUNBOOK.md](PBA_RECOVERY_RUNBOOK.md) | Step-by-step runbook for recovering a device with Pre-Boot Authentication (PBA) active after a reboot. |
| [AUDIT_KB.md](AUDIT_KB.md) | System audit knowledge base and remediation plan — every finding verified by running actual test suites. |
| [HANDOVER.md](HANDOVER.md) | Product handover package — the non-code half: key custody, account ownership, physical assets, named obligations, written acceptances and what each costs. Machine-readable companion: [handover-registry.json](handover-registry.json), gated by `scripts/check_handover.py`. |
| [SERVERLESS-DEPLOY.md](SERVERLESS-DEPLOY.md) | Deploy runbook for the Worker: stores, secrets and their escrow, configuration that must match the privacy notice, binary staging, smoke, first device, rollback. |
| [SERVERLESS-BACKUP.md](SERVERLESS-BACKUP.md) | Encrypted backup and restore: what a backup contains, why it refuses to write without a key, the quarterly drill and its exit condition, and the limits (RPO, merge-not-replace, no off-account copy). |
| [SERVERLESS-D1-CUTOVER.md](SERVERLESS-D1-CUTOVER.md) | Staged plan for moving state to a relational store, with the exit condition and rollback for each stage, and the migration items that are easy to lose. |
| [SERVERLESS-COST.md](SERVERLESS-COST.md) | What a fully serverless deployment costs by fleet size, in shillings, including the per-poll cost driver and the crossover against a local VM. |
| [INFRA-LOG.md](INFRA-LOG.md) | Append-only record of changes made outside the repository (Cloudflare resources, secrets, the build host) — the attribution the deployed-state check cannot give. |
| [ADMIN-APP-BRIEF.md](ADMIN-APP-BRIEF.md) | What the admin console is and does, written for management and IT decision-makers rather than for the engineer. |
| [COMPANY-SETUP-COST.md](COMPANY-SETUP-COST.md) | What a deployment costs by fleet size, in shillings with the USD source figures and the FX date beside them. |
| [EMAIL-TO-MANAGER-SETUP-COST.md](EMAIL-TO-MANAGER-SETUP-COST.md) | The one-page email version of the setup-cost figures — the form the numbers were actually sent in. |

## Research

| File | Description |
|------|-------------|
| [RESEARCH-HP-HARDWARE.md](RESEARCH-HP-HARDWARE.md) | Research on HP hardware — BIOS setting names and Sure Admin/Start/Run awareness. |
| [RESEARCH-TPM-KEY-STORAGE.md](RESEARCH-TPM-KEY-STORAGE.md) | TPM 2.0 key storage prototype — verified using swtpm + tpm2-tools on Linux. |
| [RESEARCH-UEFI-STUDY-NOTES.md](RESEARCH-UEFI-STUDY-NOTES.md) | Refined UEFI study notes (spec 2.11) cross-referenced with project enforcement paths. |
| [RESEARCH-UEFI-VARS-TPM.md](RESEARCH-UEFI-VARS-TPM.md) | Research on Windows UEFI variable access and TPM key sealing for the anti-theft system. |

## Legal & Compliance

| File | Description |
|------|-------------|
| [GDPR_LIA.md](GDPR_LIA.md) | GDPR Legitimate Interest Assessment (LIA-2026-001) for data processing activities. |
| [PRIVACY_POLICY.md](PRIVACY_POLICY.md) | Privacy policy describing data collection, usage, and retention practices. |
| [TERMS_OF_SERVICE.md](TERMS_OF_SERVICE.md) | Terms of Service governing use of the Remote Lockdown System. |

## Wayfinder (Process Hardening)

| File | Description |
|------|-------------|
| [wayfinder/harness-engineering-map.md](wayfinder/harness-engineering-map.md) | Wayfinder map for harness engineering hardening — tracking process improvements. |
| [wayfinder/tickets/Q1-goodhart-law-defense.md](wayfinder/tickets/Q1-goodhart-law-defense.md) | Ticket: Goodhart's Law defense — preventing metric gaming in the verification harness. |
| [wayfinder/tickets/T1-archive-and-trace-restructure.md](wayfinder/tickets/T1-archive-and-trace-restructure.md) | Ticket: Archive and trace restructure for compact session history. |
| [wayfinder/tickets/T2-process-hardening.md](wayfinder/tickets/T2-process-hardening.md) | Ticket: Process hardening improvements for the agent development workflow. |
| [wayfinder/tickets/T3-error-messages-fix-instructions.md](wayfinder/tickets/T3-error-messages-fix-instructions.md) | Ticket: Error message fix instructions for actionable user-facing errors. |
| [wayfinder/archive/README.md](wayfinder/archive/README.md) | README for the wayfinder archive directory. |
| [wayfinder/archive/pba-hardening-map.md](wayfinder/archive/pba-hardening-map.md) | Archived wayfinder map for PBA hardening. |
