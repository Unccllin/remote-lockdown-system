# AGENTS.md — Remote Lockdown System

Project-specific guidance for AI agents working in this repo.

## Project Layout

- `server/` — Node.js / Express API + PostgreSQL/SQLite (CommonJS, Jest)
- `dashboard/` — React + Vite + Tailwind admin UI (ESM, Vitest)
- `agent/` — Python background agent (pytest, ruff)
- `electron/` — Electron desktop serverless shell: serves the built dashboard
  and points the UI at a Cloudflare Worker (no local database, no bundled server)
- `scripts/` — single source of truth for build/verify logic (wrapped by Makefile)
- `.devin/skills/phase-N-*` — knowledge base for the 17 production-readiness phases
- `.devin/skills/memory/` — **memory harness skill** (5-stage persistent agent memory)
- `.devin/memory/` — **memory storage** (raw/, consolidated/, decayed/, index.md)
- `.devin/graph/` — **the node graph** (center and heart of the project)
- `docs/adr/` — architecture decision records + debt ledger
- `docs/research/STUDY-INDEX.md` — master cross-reference for the nine PBL technical-study notes (UEFI, EDK II, TPM, Intel, Windows, bootkits, academic, talks, blogs/EDK II pitfalls)

## The Node Graph (mandatory read at session start)

The node graph is the center and heart of this project. Every agent session,
every phase transition, every verification gate, and every enforcement path
validation flows through the graph. The graph defines what work exists, what
order it must be done in, and what evidence is required to call something "done."

**Mandatory reads at session start, before any work:**

1. `.devin/graph/GRAPH-SPEC.yaml` — all nodes, edges, and invariants
2. `.devin/graph/current-state.md` — compact session state (latest status,
   open items, next session opening). Read this FIRST — it's a GENERATED
   artifact (~200 lines), produced by `make gen-state` from trace.md + the
   graph spec. Do NOT edit by hand. Read `.devin/graph/trace.md` on demand
   for full session history. Old sessions are archived to
   `.devin/graph/trace-archive-*.md` by `make archive-trace`.
3. `docs/adr/DEBT-LEDGER.md` — legacy debt items (D-001..D-021, all CLOSED)
4. `docs/adr/PBL-DEBT-LEDGER.md` — PBL debt items (D-100..D-211, 37 OPEN)
5. `docs/adr/GRAPH-SPEC.md` — human-readable ADR for the graph

**CRITICAL: The debt ledger can be stale.** Before treating any debt item's
"Blocker" text as ground truth, verify the actual codebase state. Multiple
sessions have "discovered" that code was already implemented when the ledger
said it wasn't. Always check: `wc -l <file>` for stub vs. real implementation,
`grep -c` for route/function existence, and `grep -c "it(" <test>` for test
coverage. Update stale ledger entries during RULE-ZERO, not after.

**Mandatory node types (a node of each type MUST exist in the graph):**

| Type | Purpose | Example nodes |
|------|---------|---------------|
| SESSION | Lifecycle nodes framing each agent session | SESSION-START, IMPLEMENT, CLOSE-DEBT |
| GATE | Mandatory checkpoints | RULE-ZERO, VERIFY |
| PHASE | Production-readiness phases (P0-P16) | 17 phase nodes |
| VERIFY | Verification gates (tests, lint, build) | V-SERVER, V-AGENT, V-DASHBOARD, ... |
| ENFORCE | Enforcement paths (the lockdown features) | E-ENCRYPT, E-BCD, E-HP-UEFI, ... |
| COMPONENT | Buildable components | C-SERVER, C-DASHBOARD, C-AGENT, C-ELECTRON |
| EVIDENCE | Run artifacts proving execution | ARTIFACT |

**Session lifecycle (the only allowed path — no shortcuts):**

```
SESSION-START → RULE-ZERO → IMPLEMENT → VERIFY → ARTIFACT → CLOSE-DEBT
                                                              │
                                                              ▼
                                                         SESSION-START (next session)
```

**Graph invariants (enforced by graph_assert.py):**

- I1: No phase runs before its dependencies are COMPLETE
- I2: No debt item CLOSED without commit_ref + artifact_ref — and both must
  *resolve*. Every cited hash is verified with `git rev-parse --verify` and every
  plain repo path in `artifact_ref` must exist on disk. A hash that cannot resolve
  is a violation unless it is listed in `.devin/graph/orphaned-commit-refs.txt`
  (the shrink-only baseline of refs orphaned by the S149 history rewrite: 43
  citations of 14 unique hashes across the then-54 closed items). Before this, I2
  only checked the fields were non-empty, so a hash written down before the commit
  existed passed — which happened in session 161.
- I3: No enforcement path marked "verified-on-hardware" without real hardware artifact
- I4: No session close without trace.md status block update
- I5: No code changes before RULE-ZERO is complete
- I6: Orchestrator must know about ALL 17 phases (resolved — D-001 CLOSED, all 17 phases present)
- I7: Every COMPLETE phase has non-empty artifact reference (resolved — D-002 CLOSED, all .complete files populated)

**Rule Zero (read before you code):**

Before writing a single line of code for any work item:
1. Read the relevant skill file(s) in `.devin/skills/`
2. Read the source code that will be changed
3. Read any ADRs in `docs/adr/` related to the work
4. Log your understanding to `.devin/graph/trace.md`
5. Only then open any source file for editing

Code written before Rule Zero is complete will be wrong in ways that are hard
to find later. This is not optional.

**Run artifacts (the only acceptable proof of completion):**

A passing test is NOT a close. A description of what code does is NOT a close.
A printed log from actual execution IS a close. "No setup detected" with
condition values printed IS an artifact. A timeout with no output is NOT.

**Session-end status block (mandatory at session close):**

Every session must end by appending a session-end block to
`.devin/graph/trace.md` (full history), then running `make gen-state` to
regenerate `.devin/graph/current-state.md` (compact summary) automatically.
The block must include:
- RULE-ZERO — Understanding logged before code changes (with `**Read**:` and `**Finding**:` lines)
- Fog cleared this session (with source citations)
- Fog remaining (genuinely not in source, with files checked listed)
- Debt items closed (commit refs + artifacts)
- Debt items still open
- Blockers named and status
- Next session opening — one sentence, specific, no ambiguity

**Two sections of that block are now machine-checked against the ledgers (S326, S327).** "Debt items
still open" must list exactly the ids the ledgers mark `OPEN` — the check fails on the symmetric
difference, because a block that restates state instead of reading it drifts (D-210 was reported open for
twenty sessions after it closed). "Debt items closed" is checked only for an explicit claim form,
`- **D-nnn — CLOSED**` followed by the commit and the artifact; prose is free, because a block that says
"None. This fixed D-119/D-120-adjacent behaviour" names ids without closing anything, and an id-scan
would flag it. A claim must have its ledger status CLOSED, its cited hash resolving (or in
`orphaned-commit-refs.txt`) and its cited path existing.

**Never paste a credential value into a session block, not even truncated.** S311 pushed 23 local
commits for the first time and the CI secret scan failed on an `assigned-secret` finding inside
commit `4c43b58` (S301): the block quoted a full token response body —
`{"token":"<8 chars>…", …}` — and the generator copies the latest block into `current-state.md`,
so the fragment reached two files at once. The token was single-use with a 900 s TTL and long dead,
but a scanner cannot tell, and neither could a reader. Quote the *shape* (`{"token":"<redacted>", …}`)
and the TTL, never the value's first characters. The forbid-list escape hatch
(`scripts/prepush_secrets.py`) exists for genuine false positives, not for this.

**And gate the push on the scan, not next to it.** S313 repeated that mistake *and* pushed anyway:
`python3 scripts/prepush_secrets.py … ; git push` chains with `;`, so a FAIL was printed and the push
ran regardless — the two files it named were already on the remote by the time anyone read the output.
Write it as `… && git push`. A verification whose failure does not stop the action is a log line, not
a check.

**Install the hook, once per clone.** `scripts/pre-push-check.sh --install` writes `.git/hooks/pre-push`,
which runs the publish-range scan and the fast-forward check on every push; a hook lives in `.git/` and
is never committed, so a fresh clone has none — which is exactly how S314's `;`-chained push got through.
S317 installed it on this clone.

`current-state.md` is a GENERATED artifact — do NOT edit it by hand. It is
derived from `trace.md` + `GRAPH-SPEC.yaml` by `scripts/graph_session.py`.

**What current-state.md contains, and why it stays short.** The generator copies
only the latest session's *state* sections — `Fog cleared`, `Fog remaining`,
`Debt items closed`, `Debt items still open`, `Blockers`, `Session artifacts`,
`Failure attribution`, `VERIFY`, `Next session opening`. RULE-ZERO reading lists
and IMPLEMENT changelogs stay in `trace.md`, because they are history: a session
block may now be as long as the work warrants without inflating this file.

If even the state sections would breach the compactness limit (260 lines of body,
300 for the file), the generator drops the optional ones first
(`Session artifacts` → `Failure attribution` → `VERIFY`), then truncates, always
leaving an explicit pointer to `trace.md` and naming what was dropped. So the I4
compactness invariant can no longer be broken by authoring — and there is no
reason to split a session block by hand to satisfy it. `scripts/test_graph_session.py`
locks this behaviour (11 tests, auto-discovered: a hand-maintained call list was
silently skipping new tests, the same failure mode as `test_memory.py` having no
runner at all).
Graph invariant I4 enforces that both files have the session-end status block,
and the compactness invariant enforces that `current-state.md` has no
"Previous session" blocks and stays under 300 lines.

**Session lifecycle tooling:**
- `make gen-state` — regenerate current-state.md from trace.md + graph spec
- `make archive-trace` — rotate old sessions from trace.md to archive files
  (when trace.md exceeds 3000 lines, keeps latest 5 sessions)
- `python3 scripts/graph_session.py close-session --block-file <file>` —
  append a session block to trace.md AND regenerate current-state.md in one step

## Memory Harness (mandatory at session start and end)

The memory harness is a 5-stage file-based persistent memory system in
`.devin/memory/`. It lets the agent remember across sessions.

**Mandatory at session start — RETRIEVE:**
```bash
python3 scripts/memory.py retrieve --query "keywords from user request"
```
Load relevant memories before taking any action. Acknowledge loaded
memories in your first response. Working without memory is working blind.

**Mandatory at session end — CAPTURE:**
```bash
python3 scripts/memory.py capture \
  --task "what was asked" \
  --learnings "- learning 1" \
  --mistakes "- mistake: correction" \
  --files "- path/to/file"
```
A session without a capture is a lost session. File references are mandatory.

**Every 5 sessions — CONSOLIDATE (automated):**
Consolidate runs automatically when `close-session` detects the raw session
count is a multiple of 5. You can also run it manually:
```bash
python3 scripts/memory.py consolidate
```

**Every 10 sessions — DECAY (automated):**
Decay runs automatically when `close-session` detects the raw session count
is a multiple of 10. You can also run it manually:
```bash
python3 scripts/memory.py decay
```

**During session — RECONCILE (opportunistic):**
```bash
python3 scripts/memory.py reconcile --id m-001 --status confirmed
python3 scripts/memory.py reconcile --id m-001 --status wrong --replacement "corrected"
```

See `.devin/skills/memory/SKILL.md` for full documentation.

## Brain — Belief Layer (mandatory at session start)

`.devin/brain/` is the project's semantic memory: atomic beliefs with evidence
levels and supersession history. Where memory records what *happened*, the
brain records what is *believed true* and why.

**Mandatory at session start — before asserting or building on any non-trivial
claim:**
```bash
python3 scripts/brain.py retrieve --query "<keywords from the task>"
```
Check for `KILLED` tags — refuted beliefs return with their corrections. A
claim not in the store is `assumed` until verified.

**During session:**
- New finding → `brain.py assert`
- Verified → `brain.py confirm` (requires evidence level + provenance)
- Found wrong → `brain.py refute` (requires a replacement; dependents auto-demote)

**At session end** — `brain.py gen-view` if beliefs changed; `brain.py check`.

Evidence ladder: `assumed < code-read < spec-checked < emulated < real-media <
hardware`. Never cite a belief above its evidence level — emulated is not
hardware-verified. `.devin/brain/BELIEFS.md` is GENERATED — do not edit by hand.

See `.devin/skills/brain/SKILL.md` for full documentation.

## Mode Discipline (guardrail — mandatory)

Two failure modes have been observed repeatedly: (a) implementing code while a
design ruling/grilling is still open, (b) interpreting "proceed"/"go"/"continue"
as an execution license during a discussion.

**The gate:** `.devin/PENDING-RULING.md` holds the user's open questions as
`- [ ]` checkboxes. While any `- [ ]` item exists, the session is in
**DISCUSSION MODE**:

- **No code edits.** Read, research, plan — do not modify source files.
- Ambiguous imperatives mean **continue the ruling** — present the next
  question or the recommended answer, never start implementing.
- Code resumes only when no `- [ ]` items remain **or** the user names a
  concrete task explicitly (e.g., "fix Mor.c", "take NG-T4").

**Run the check before any code edit:**
```bash
scripts/check-ruling.sh   # exits 1 while ruling items are open
```

**Maintaining the file:** when you open questions for the user (grillings,
rulings, multi-option decisions), add them as `- [ ]` items. When the user
answers, mark `[x]` with a one-word outcome note. Delete answered sections as
they close — the file is live state, not a log.

## Repository settings that gates depend on (owner-only, not in this repo)

Some behaviour cannot be fixed by a commit, and diagnosing it from the CLI costs an hour. These are the
ones found the hard way (S340). Verify with the commands, not by memory:

| setting | correct value | symptom when wrong |
|---|---|---|
| Settings → Actions → General → Workflow permissions | **Read and write** | Dependabot cannot push its update branch, so dependency PRs are opened once and then go stale (PRs #1/#2). Do **not** read the phrase "write access to the repository is required" as this setting: it is also GitHub's boilerplate text for the link to the private *updates* log, and it appears verbatim in runs that fail for an unrelated reason (see below) |
| Settings → General → Pull Requests → Allow auto-merge | **on** | `gh pr merge --auto` is rejected (`Auto merge is not allowed for this repository`) |
| Settings → General → Pull Requests → Automatically delete head branches | **on** | merged Dependabot branches linger as stale tracking refs |

```bash
gh api repos/Unccllin/remote-lockdown-system/actions/permissions/workflow \
  --jq '"default=\(.default_workflow_permissions)"'                       # want: write
gh api repos/Unccllin/remote-lockdown-system \
  --jq '"auto_merge=\(.allow_auto_merge) delete_branch=\(.delete_branch_on_merge)"'   # want: true true
```

The `EFFORT` branch ruleset is separate and intentional: linear history, signatures, CodeQL alert
thresholds and coverage. It blocks *PR merges* from the CLI, not the owner's direct pushes; `--admin`
bypasses it per-merge without altering it (verify afterwards with
`gh api repos/Unccllin/remote-lockdown-system/rulesets --jq '.[] | "\(.name) \(.enforcement)"'`).

### `Dependabot Updates` fails for a dependency-resolution reason, not this one (S341)

Measured 2026-11-20: workflow permissions are already `write` and the scheduled job still failed — twice,
on `npm_and_yarn in /electron for glob, minimatch`. The step log's real error is the updater refusing an
update path:

> A patched version exists for glob, but the available update path would downgrade jest from 30.5.2 to
> 29.7.0 … either 1. Update jest to versions that support the patched glob, or 2. Add an
> override/resolution to pin glob to a non-vulnerable version

`glob` is patched only at **14.0.2+** (GHSA-3g3m-2fjr-6pw4 covers `>=9.0.0 <=14.0.1`) and jest 30 pins
`glob@^13.0.6`, so no in-range patched version exists; the updater correctly refuses the major downgrade.
`minimatch` is patched at **11.0.1+** (GHSA-g3hv-75wg-m249 covers `>=7.0.0 <11.0.1`). Both live only in
dev/build tooling — the packaged app ships `files`/`extraResources` and none of jest or electron-builder.

Fixed with **version-scoped** overrides in `electron/package.json`: 23 moderate → **0**, `npm ci`
reproduces the identical tree from the lockfile, 30 tests pass with coverage unchanged from the recorded
floors, and `@electron/asar` still packs a byte-identical archive.

**They must stay scoped by version range.** `@electron/asar`'s `crawlfs` calls
`util.promisify(glob.glob)`, and glob v9+ dropped the callback form: a blanket `"glob": "^14.0.6"` (the
form `server/package.json` uses, where no such consumer exists) makes that promise never settle. Measured
on 2026-11-20 — it **hangs** the asar crawl forever instead of failing, so `electron-builder` would stall
with no error. The scoped form leaves `glob@7.2.3` and `minimatch@3.1.5/5.1.9` untouched because those
versions sit outside the vulnerable ranges.

## Environment

- Node.js must be on `PATH`. It is **not** in a fixed place across machines: the original dev box
  kept it at `~/.local/node/bin` (not on the default PATH), and this one gets it from nvm
  (`~/.nvm/versions/node/<version>/bin`). Scripts that need it look in those two locations before
  failing with the paths they tried; do not hard-code one host's home directory.
- Python 3.14 is the interpreter (`python3`). Agent dev deps live in `agent/.venv`.
- Docker: see **Docker (installed on this machine)** below. The older note here said Docker was not
  installed; both that note and the socket permission depend on the host, so read that section and
  check `docker info` rather than trusting either line.

## Verification Commands (clean sweep)

```bash
# Everything (unified runner): server Jest + agent pytest
# node must be on PATH — see Environment above; there is no single install location.
npm test

# Per-component. Counts measured 2026-12-03 (S378) by running each command; the other number
# sets further down this file are historical snapshots, labelled with their dates.
cd server   && npm test                       # 922 Jest tests (57 suites)
scripts/run-agent-tests.sh -q                 # 1009 pytest tests (uses agent/.venv)
cd dashboard && npx vitest run                # 291 Vitest tests (33 files)
cd electron  && npm test                      # 42 Jest tests
cd serverless && npm test                     # 597 Vitest tests

# Coverage gate (all 5 components; floors declared per component, dated 2026-10-27)
make test-coverage

# Dependency advisories: the CI audit gate (npm audit --audit-level=high) covers
# server + dashboard; the agent is audited with pip-audit. vitest 4 requires the
# dashboard/serverless configs to be ESM (serverless uses vitest.config.mts).
cd server && npm audit --audit-level=high      # must exit 0
cd dashboard && ../scripts/audit-with-exceptions.sh
# electron WAS outside every CI gate until S378, which is how 23 moderate findings
# accumulated there unnoticed (S341 cleared them). ci.yml now runs the exception
# wrapper for electron and serverless on every push; this line is the local equivalent.
# A critical cross-spawn advisory was live in electron's lockfile when the gate was
# added. Keep the overrides scoped — a blanket glob override hangs @electron/asar
# (see the Dependabot section above), and tar stays an accepted risk because tar@8
# is ESM-only while electron-builder is CommonJS.
cd electron && ../scripts/audit-with-exceptions.sh   # must exit 0

# Static analysis (Semgrep p/default). Every finding must be fixed or listed in
# scripts/sast-exceptions.json with a disposition + reason; ERROR is never
# exceptionable, and an entry that no longer matches the code fails the gate.
#   Measured 2026-11-19 (S312) with semgrep 1.182.1: 48 findings, 0 ERROR, all
#   dispositioned — the first local run in weeks, because `semgrep` was not on PATH and
#   the gate is a no-op without it (make sast exits 2). Install it before believing a
#   green story about this repo: python3 -m venv /tmp/sgvenv && /tmp/sgvenv/bin/pip
#   install semgrep==1.182.1, then PATH=/tmp/sgvenv/bin:$PATH make sast. CI runs it on
#   every push, which is how the 3 unclassified findings and 1 stale exception were found
#   sitting red since 2026-11-18.
make sast

# Docker: both images run as the unprivileged `node` user. SQLite mode needs a
# writable /data (an empty named volume inherits ownership from the image; a host
# bind mount must be chowned). Each build context needs its OWN .dockerignore —
# Docker only reads it from the context root, so the repo-root file does not apply
# to `context: ./server`, and the host's node_modules leaked in and broke the
# image with a glibc mismatch.

# Load harness smoke: starts a throwaway server, seeds HMAC-keyed devices and runs
# a small signed k6 scenario (needs k6 on PATH, or K6_BIN=/path/to/k6)
make load-smoke

# NOTE: pytest must run through scripts/run-agent-tests.sh, which picks
# agent/.venv/bin/python. A bare `python3 -m pytest` fails on machines whose
# system Python lacks pytest-timeout (pyproject sets --timeout=30).

# Lint
cd server    && npx eslint .                  # exit 0 = clean
cd dashboard && npx eslint src/ tests/ --ext .js,.jsx --max-warnings=0   # exit 0 = clean
# eslint v8 with .eslintrc.json lints .js only unless --ext is passed, so a directory-taking lint gate must be judged by the count of files it read, not by its exit code.
scripts/lint-agent.sh                         # ruff 0.17.5 check + format, resolved interpreter
#   NOT `python3 -m ruff`: this host has no system ruff, and that command is how
#   `make full-verify` used to abort one target in (S271). The script finds the venv,
#   then PATH, then python3, and fails with the install line when none has it.
#   The version matters too: agent/requirements-dev.txt pins 0.17.5, which is what CI
#   installs (`pip install -r requirements-dev.txt`). The old 0.5.0 pin reported 6
#   findings that 0.17.5 does not — a pin that disagrees with CI is worse than none.

# Workflow lint — must match CI. CI runs actionlint v1.7.12 through
# raven-actions/actionlint, which BUNDLES shellcheck, so CI also lints the shell
# inside every `run:` block. A box without shellcheck makes actionlint skip
# those checks and print green: that asymmetry let five SC2155 findings in
# pbl-ci.yml sit in a red "Lint Workflows" job while `actionlint` was clean
# locally (2026-10-28). `make lint-workflows` therefore fails when either tool
# is missing instead of silently linting less than CI does.
make lint-workflows                           # actionlint + shellcheck, exit 0 = clean
#   Both must be installed or the target fails by design (it will not lint less than CI):
#     curl -sSL .../actionlint_1.7.12_linux_amd64.tar.gz | tar xz actionlint  -> ~/.local/bin
#     curl -sSL .../shellcheck-v0.10.0.linux.x86_64.tar.xz | tar xJ            -> ~/.local/bin
#   Installed on this host 2026-11-17 (S271); no root needed.

### pyright / ast-grep: advisory, and there is a large baseline

These are **not** CI gates. The gates are eslint (server/dashboard), ruff +
ruff format (agent), `tsc --noEmit -p .` (serverless) and the test suites. An LSP
or agent-harness checker will report findings in this repo that are older than any
session working in it — measured 2026-11-03: **~178 diagnostics tree-wide**, almost
all of them Windows-only APIs analysed on a Linux host (`ctypes.windll`, `winreg`,
`subprocess.CREATE_NO_WINDOW`, `signal.SIGBREAK`) and firmware scripts whose
dependencies live outside the checker's interpreter.

Measured 2026-11-26 (S373): after clearing the fixable ones, what remains is concentrated in
`agent/lock_screen.py` (46 `ctypes`/`winreg` sites, left as documented baseline — see
`docs/artifacts/s373-scan-sweep.txt`) and three firmware operator scripts whose unguarded calls are
deliberate. Verify per file with `lens_diagnostics source=lsp`; a whole-workspace total is not a regression
measure, because the scan stops at a 300 s budget and covers a different subset each run (55 findings over
191 files one run, 94 over 245 the next).

Rules that keep this from costing a session (learned in S194–S196):

1. **Fix only what you touch.** A finding in a file you did not change is baseline;
   editing that file to silence it pulls it into your diff and multiplies the
   cascade. Revert such detours.
2. **Prefer source-level fixes over config claims.** `getattr(ctypes, "windll", None)`,
   `mode="r+b"` as a keyword, path-loading a module whose bare name collides with a
   repo directory — these work regardless of how the checker resolves the file. A
   `pyrightconfig.json` platform claim was added, proved to change nothing, and was
   removed.
3. **A line-level pragma with a reason beats a blanket** for genuine false
   positives, e.g. `socket.AF_UNIX,  # pyright: ignore[reportAttributeAccessIssue]`
   in the POSIX-only TPM debug scripts. For the **ast-grep** rules the suppression
   syntax is the Semgrep convention, not an ast-grep one: a *standalone*
   `# nosemgrep` (optionally `# nosemgrep: rule-id`) on the line **before** the
   finding, because the matcher anchors to end-of-line so a reason cannot share it
   — put the reason on the line above that. `# ast-grep-ignore` is silently ignored
   (S198 lost hours to it).
4. **Never let a checker rewrite behaviour to satisfy a heuristic.** A one-shot
   operator script that should fail loudly on a missing input does not need a
   try/except wrapped around every `json.loads`.
5. **Know the false-positive class.** ast-grep's `unchecked-throwing-call` fires on
   calls that ARE inside `try:` when the call sits in an assignment or a `with`
   (`sys.stdout = open(...)`, `with open(p) as f: json.load(f)`,
   `state = json.loads(p.read_text())` under a `try`). Its reported line numbers can
   also lag a file's current content after edits — check the line before believing
   the message. Verify the enclosed-ness yourself, record it, and move on; there is
   no repo-level rule config to adjust because these rules ship with the harness.

# Firmware deferrals must name their source (C1-C5 §n, REQ-n, D-nnn, STUB,
# Agent X). This gate runs in PBL CI's static-analysis job *and* locally; the
# same logic lives in scripts/check-firmware-todos.py so a red job can be
# reproduced without the Actions UI. Covered by scripts/test_check_firmware_todos.py
# (30 tests, the last of which asserts this tree is clean).
make check-firmware-todos                      # exit 0 = clean, 1 = untraceable TODO

# Build
cd dashboard && npx vite build                # outputs dashboard/dist

# PBL host-side unit tests (D-117 parsing, D-224 TPM buffers + COSE verify). The CBOR
# suite runs with any C compiler; the TPM and COSE suites need OpenSSL headers and print an
# explicit SKIPPED line without them (never a silent pass). They found the CborDecode TSTR
# cursor desync in S265, and in S266 they pin the TPM wire format byte by byte —
# mutation-checked, see firmware/PblPkg/artifacts/d224-mutation-check.txt.
make firmware-host-tests                     # 35 cases / 195 checks (CBOR 19/97, TPM 8/86, COSE 8/12)
cd electron  && node --check main.js preload.js setup-preload.js setup-wizard.js server-starter.js config.js updater.js

# Generic (fleet) agent installer: NSIS wrapper over the CLI installer. Needs
# makensis and agent/dist/{lockdown-agent,lockdown-installer}.exe (agent/build.ps1);
# the wrapper must not grow its own enrolment/persistence — see
# scripts/test_generic_installer.py, which pins that.
scripts/build-generic-installer.sh

# Syntax sweep of all .js and .cjs (not .jsx — JSX needs vite/vitest to validate)
find server/src electron -name '*.js' -o -name '*.cjs' | grep -v node_modules | xargs -I{} node --check {}

# Shell scripts
bash -n scripts/*.sh && bash -n .devin/orchestration/orchestrator.sh

# Whole-tree sweep: graph invariants + lint + all five suites + API E2E + env + artifacts.
# On this host its only red is scripts/test_tls_floor.py, which needs a readable
# /var/run/docker.sock (this login session is not in the `docker` group; `sudo -n` is
# unavailable). That test is deliberately not softened to a SKIP — a gate that cannot run
# has not passed. Measured 2026-11-20 (S339): **fully green end to end, FV_EXIT=0** —
# server 885 (52 suites), agent 990, dashboard 272 (30 files), worker 495, electron 30,
# API E2E 14, verify-env **57 PASS / 0 FAIL / 4 SKIP**, all 16 script suites green
# (tls-floor now 2 passed), lint including lint-graph. This became possible only after the
# login user joined the `docker` group; the sweep must be run so its children SEE that
# group. `usermod` alone does not help a process that already exists — this session's own
# shell keeps its old group set — so run:
#
#   printf 'cd <repo> && make -k full-verify\nexit\n' | newgrp docker      # `sg` is not packaged here
#
# `make pg-smoke` is NOT part of full-verify; run it the same way (66 PASS / 0 FAIL measured
# S339). `make -k` still matters: it reports every target instead of stopping at the first.
make full-verify

# Full environment + artifact verification (63 checks)
make verify-env
make check-structure      # non-fatal; electron/dist-electron is expected missing locally

# Graph session lifecycle (keeps trace.md and current-state.md compact)
make gen-state            # regenerate current-state.md from trace.md + graph spec
make archive-trace        # rotate old sessions to trace-archive-*.md when trace.md > 3000 lines
python3 scripts/test_graph_session.py  # test the session lifecycle tooling

# Full build (dashboard + agent + electron) — slow, needs PyInstaller + electron-builder
make build
```

## Known Local-Only Skip (not a failure)

- `installer-windows-execpolicy` — by design. The PS1 script intentionally does
  not set `ExecutionPolicy` internally; the caller invokes it with
  `-ExecutionPolicy Bypass`. Hardcoding `Set-ExecutionPolicy` inside an installer
  is bad practice. The script's PowerShell syntax is validated separately and passes.

## Docker (installed on this machine)

- Docker 29.1.3 + compose v2.40.3 installed via apt (`docker.io`, `docker-compose-v2`).
- The `docker` group was added to user `cllin`, but a new login session is needed
  for it to take effect. Until then, `sudo chmod 666 /var/run/docker.sock` grants
  socket access for the session (resets on reboot).
- The prod stack is started with `--env-file .env.prod` (required — Docker Compose
  only auto-loads `.env`, not `.env.prod`):
  ```bash
  docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
  ```

## Conventions

- Server is CommonJS (`require`/`module.exports`); dashboard is ESM (`"type": "module"`).
- **Frontend + backend are merged** — the server serves both the API (`/api/*`)
  and the built dashboard (static files + SPA fallback) from one Express process.
  CORS is only enabled when `CORS_ORIGIN` is set (dev with Vite on :5173).
- Agent Python is ruff-governed (`agent/ruff.toml`); 108 lint errors were previously
  driven to 0 — keep it that way.
- Do not duplicate build logic in the Makefile — delegate to `scripts/`.
- PS1 files are PowerShell, not bash — do not `bash -n` them (use `pwsh -NoProfile`
  if available; `verify-environment.sh` already does this).
- Caddyfile and `Dockerfile.server` are NOT YAML — do not YAML-validate them.
- `server/.sqlite-data/lockdown-dev.db` is the dev artifact (resolved via `server/src/db/dbPath.js`) — never commit it (in `.gitignore`).
- Agent Python uses inline `# D-XXX:` comments to trace code to debt ledger entries
  (see `docs/adr/DEBT-LEDGER.md`). This is an established convention (26 instances
  across 5 agent files) — matching it is expected, not a violation.
- **Failure attribution convention**: When a failure occurs during a session
  (a test fails, a build breaks, an invariant is violated), the session-end
  trace block must include a "Failure attribution" subsection that names
  which of the 5 harness layers caused the failure and what harness change
  would prevent it. The 5 layers (from the WalkingLabs Harness Engineering
  course, Lecture 01):
  1. **Task specification** — requirements were vague or ambiguous
  2. **Context provision** — implicit conventions not written down
  3. **Execution environment** — incomplete setup, missing dependencies
  4. **Verification feedback** — no tests, no lint, or verification not communicated
  5. **State management** — cross-session state loss, no progress tracking
  This is a convention (guidance), not an enforced invariant — no graph_assert.py
  check. The convention prepares for future failures without backfilling a
  failure log with no data.

## Diagnostic Sweep Results (2026-08-04, re-measured 2026-11-19 in S307)

Re-measured 2026-11-19 (every number below was produced by running the command that
owns it — the count is cheaper to re-take than to trust): 882 server tests (52
suites), 976 agent tests, 272 dashboard tests (30 files), 30 electron tests, 490
serverless tests, 14 API E2E tests, 308 script-harness pytest tests across 13 suites
plus the hand-rolled secret scanner (all checks passed), and the 5 worker-update
cases skip without a built worker. eslint clean on server + dashboard (the dashboard
now with `--ext .js,.jsx`), ruff clean + formatted on agent, `tsc --noEmit` clean on the
worker, vite build OK, all shell scripts `bash -n` OK, all YAML configs valid,
`make graph-check` all invariants pass, Playwright dashboard E2E 11/11, `make verify-env`
56 PASS / 0 FAIL / 5 SKIP.

**One gate cannot pass on this host, and it is not softened to a SKIP.**
`scripts/test_tls_floor.py` needs a readable `/var/run/docker.sock`; the socket is
`root:docker 0660`, this login session is in zero `docker` groups, and `sudo -n` needs a
password — so `make full-verify` stops at `test-scripts` with **1 failed / 1 passed** and
never reaches `test-e2e`, `verify-env` or `check-artifacts`. Those three were run by hand
in S307 and passed (14/14, 56 PASS / 0 FAIL / 5 SKIP, all artifacts present).

**Re-measured in S332:** `make sast` 48 findings / 0 ERROR, all dispositioned (semgrep 1.182.1 from a
throwaway venv) and `make firmware-host-tests` 195 checks / 35 cases, 0 failures (CBOR 97/19, TPM 86/8,
COSE 12/8). **`make test-coverage` re-measured in S333, all five components above their floors:** server
74.86/71.63/80.28/75.70 vs 66/62/70/67 · dashboard 70.62/66.59/**62.59**/71.40 vs 68/61/62/70 ·
worker 86.46/83.00/95.06/88.60 vs 82/75/86/83 · electron 39.40/47.36/**30.95**/39.30 vs 37/45/29/37 ·
agent 66.01 vs `fail_under` 59. The tightest margins are dashboard **functions** (+0.59) and electron
**functions** (+1.95) — a small deletion trips either.
**Still not re-measured:** `make pg-smoke` — this host has no PostgreSQL on :5432
(`pg_isready` → no response) and no usable docker (exit 1)
against 68 / 61 / 62 / 70.

**`make test-e2e` was intermittently fatal until 2026-11-13; it is fixed and proven.** The
suite holds 14 tests (not the 10 long claimed here) and passes on its own, but it twice died
out of ~10 full sweeps with `Error: SQLITE_MISUSE: Database handle is closed` — an uncaught
throw from the sqlite3 native error callback, exit 2, no test-level failure. Both crashes
happened while the Playwright harness ran concurrently; neither reproduced in isolation,
under `forceExit`/`detectOpenHandles` variations, or under synthetic CPU load, so the trigger
was a timing race. Mechanism: a query that had already taken the handle was still mid-flight
when `pool.end()` closed the connection underneath it — the same class
`tests/e2e/agent-helpers.js` documents at its `cleanup()` ("observed 1-in-3 full sweeps,
S196"), which fixed only the agent suites. Fixed at the pool instead of per-suite:
`server/src/db/sqlitePool.js` now tracks in-flight statements, `end()` drains them before
closing, and a query issued while closing is refused with a catchable
`Cannot use a pool after calling end on the pool` (pg.Pool's own contract) instead of
reaching a dying handle. Pinned by `server/tests/sqlitePoolEnd.test.js` (3 tests, verified to
fail with the fix reverted — it reproduces the exact `SQLITE_MISUSE` and kills the process),
and proven by 10 consecutive `make test-e2e` sweeps run *concurrently* with the full server
suite — 10/10 pass. Evidence: `docs/artifacts/s267-e2e-teardown-race.txt`.
**Playwright and Electron DO run on this host (fixed 2026-11-11).** The old note here said
"not runnable: missing libnspr4.so", which was only the first of three independent blockers.
The distro ships neither `libnspr4` nor `libnss3`; both were extracted from their Ubuntu
packages into `~/.local/lib/nspr` **without root** (`apt-get download` + `dpkg-deb -x`), and
every browser/Electron launch needs `LD_LIBRARY_PATH="$HOME/.local/lib/nspr"`. Two more
blockers only became visible afterwards:

1. `dashboard/e2e/fixtures.js` hardcoded port 3001, which on this machine holds an unrelated
   project's dev server → `EADDRINUSE`. Now `E2E_BACKEND_PORT` (default 3001, CI unchanged),
   and `vite.config.js` follows the same variable.
2. `dashboard/.env` sets `VITE_API_URL=<deployed Worker>/api`, which Vite injects into
   `import.meta.env`. The E2E suite is same-origin, so every authenticated test talked to
   **production** and got 401 — presenting as "login is broken", not as misconfiguration.
   `playwright.config.js` now forces `VITE_API_URL: ''` for the dev server it spawns (Vite
   gives existing `process.env` values precedence over `.env`), so a developer's `.env` is
   honoured for normal `npm run dev` and ignored by the test run.

Run the suite:

```bash
cd dashboard && E2E_BACKEND_PORT=3101 LD_LIBRARY_PATH="$HOME/.local/lib/nspr" npx playwright test
# 11 passed — re-measured 2026-11-19 (S307), 15-16 s
# Port 5173 must be free. `reuseExistingServer` used to be `!CI`, so a dev server left running
# by an earlier session was silently reused: the browser then drove a server whose /api proxy had
# been resolved WITHOUT this run's E2E_BACKEND_PORT, and the suite reported 7 test failures that
# read as "login is broken" (S307: S303's server, a day old, with nothing in the output naming the
# reuse). It is now opt-in only (`PLAYWRIGHT_REUSE_DEV_SERVER=1`), so a busy 5173 fails once,
# loudly, in about a second.
```

Electron runs too (`npx electron .` from `electron/`, same `LD_LIBRARY_PATH`); `electron@42`'s
`install.js` needs Node ≥22 because it `require()`s the ESM-only `@electron/get`, so use
`~/.nvm/versions/node/v24.21.0/bin/node` for the first install or `npm install` leaves
`node_modules/electron/dist/` empty. Installed launcher and desktop entry:
`~/.local/bin/remote-lockdown-admin`, `~/.local/share/applications/remote-lockdown-admin.desktop`.
**`make full-verify` now covers all five component suites** (server, agent,
dashboard, worker, electron) plus the script-level harness tests, E2E, env and
artifact checks — it previously ran only three of the five while its own comment
claimed "all 5 test suites". **Historical snapshot (2026-11-13, superseded by the
measured block under "Verification Commands"):** server 843 (51 suites),
agent 866, dashboard 272 (re-measured 2026-11-19, S305), worker 429, electron 30, API E2E 14,
script harness 255.

The script-level harness tests are **auto-discovered** (`scripts/test_*.py`, run
by `make test-scripts` and the CI `script-tests` job). Counts measured 2026-11-05
(`agent/.venv/bin/python scripts/test_*.py`, one file at a time): 6
build-windows-artifacts, 8 debt-ledger, 30 firmware-TODO, 18 ci-annotate, 14
cross-surface-contract, 18 generic-installer, 40 graph-session, 21 hw-window-preflight,
44 memory, 20 sast-gate, 18 sign-release-metadata, 2 tls-floor, 5 skipped worker-update, plus 19
checks in the hand-rolled secret-scanner suite. Earlier revisions of this
paragraph said "11 graph-session tests" for a suite that had 40 — the list is
cheaper to re-measure than to trust.

**Every `scripts/test_*.py` must have a `__main__` runner** — the Makefile
executes each file directly, so a suite without one imports its tests, runs
none, and exits 0. That silently cost 44 memory tests once, and then 13
ci-annotate tests (session 150, found in 151). The runner now lives in one place
(`scripts/script_test_runner.py`, which fails loudly when pytest is absent) and
`test_check_firmware_todos.py::test_every_script_test_suite_has_a_runner` fails
if a new suite forgets it.

Invariant coverage is now complete: I1 (phase deps), I2 (no debt closed without
commit + artifact), I4, I5, I6 (orchestrator knows every phase) and I7 all have
tests in `agent/tests/test_graph_assertions.py`; I3 gained 15 earlier. **None of them can pass vacuously (S321):** `assert_all_invariants()` asserts that the graph declares phase nodes, debt items and enforcement paths before it runs any invariant, because an empty spec satisfies all seven by examining nothing — the same defect as S318/S319/S320 at a different layer.

Two harness bugs found while completing this (both fixed):
1. `scripts/test_memory.py` had 44 pytest tests and **no `__main__` block**, so
   `python3 scripts/test_memory.py` imported them, ran none, and exited 0 — which
   is exactly how the CI `script-tests` job invoked it. That job had never run a
   single memory test. It now has a runner, and CI installs pytest (it only
   installed pyyaml, so the suite could not have run there either).
2. The server suite had no test for the boot order or for the load-test HMAC
   signing contract; both were verified by hand. Now
   `server/tests/bootOrder.test.js` spawns the real entry point against a fresh
   SQLite DB (verified to fail when the bug is reintroduced) and
   `server/tests/loadSigning.test.js` locks the signing scheme in 11 tests.

`verify-environment.sh` final: **63 PASS / 0 FAIL / 2 SKIP** (the skips are the
intentional `installer-windows-execpolicy` by-design skip).

Hardware test harness (D-003): `make hw-test-dry` runs the harness in dry-run mode.
`make hw-test` runs real enforcement path tests on Windows/HP hardware.

**`scripts/audit_test_teeth.py` fails on rows it could not run (S322).** It reintroduces one semantic
defect at a time and asks whether the suite notices. A row whose anchor no longer matches used to be
dropped from every list while the summary still counted *table rows* as kills; S280's split moved the
ACK path to `agent-routes.ts` and twelve rows had been matching nothing ever since. They now report
`UNVERIFIED` and the audit exits 1 — an unverified behaviour is unknown, not passed — and all twelve are
re-anchored to current code (55/55 killed).

The two edges the harness cannot see are covered by `scripts/hw-window-preflight.py`
(documented in `docs/D-129-HARDWARE-RUNBOOK.md` §2a):

```bash
make hw-preflight SERVER_URL=http://192.168.1.43:3001 ADMIN_TOKEN=… HOSTNAME=FRANKENSTEIN
make hw-artifact  ARTIFACT=agent/hw_test_artifact_frankenstein.json
```

`hw-preflight` fails, naming the next action, when the target is unreachable (the
Windows port-proxy does not survive a WSL restart), the device never checked in, its
check-in is older than the 300 s poll interval, or `agent_version_stale` is set.

**Destructive tests need `--allow-destructive`** (S262). `E-BCD-01`, `E-HP-UEFI-01` and
`E-INTEGRATION-01` rewrite boot configuration / set a firmware password / drive a live
lockdown, and two of them override `rollback()` with `pass` — so the name "with
rollback" was untrue and the tag alone used to be enough to run them. They now SKIP
without the flag, `--mode check` labels them `ELIGIBLE (DESTRUCTIVE — needs
--allow-destructive)`, and with the flag the harness prints the scope + recovery and
persists the before-state to `--evidence-dir` *before* the action. See runbook §2z.
`hw-artifact` prints the `hardware_artifact_ref` strings I3 will actually accept —
it calls `artifact_supports_claim()` itself, so a citation cannot be a guess — and
exits 1 when a run evidences no graph path at all (E-TPM/E-HWID/E-ENROLL are real
coverage but not graph nodes). Tests: `scripts/test_hw_window_preflight.py` (21).

### Bugs found and fixed during the sweep

1. **`verify-environment.sh` nsis-compile guard bug** — `has node` (PATH-based
   `command -v`) ran before the `~/.local/node/bin/node` fallback, making the
   fallback unreachable. Fixed: guard now accepts either PATH node or the fallback.
2. **Docker Compose `.env.prod` not loaded** — `docker-compose.prod.yml` uses
   `${POSTGRES_PASSWORD}` interpolation, but Docker Compose only auto-loads `.env`,
   not `.env.prod`. The README and `validate-docker.sh` were missing `--env-file
   .env.prod`, so `docker compose up` failed with "superuser password not specified".
   Fixed: added `--env-file .env.prod` to both `README.md` and `validate-docker.sh`.
3. **`DB_SSL_VERIFY=false` still negotiated SSL** — `server/src/db/pool.js` treated
   `DB_SSL_VERIFY=false` as "use SSL but don't verify certs", but the docker-compose
   internal network has no SSL at all. The `pg` driver still tried to negotiate SSL
   and failed with "The server does not support SSL connections". Fixed: added a
   `DB_SSL` env var (`DB_SSL=false` disables SSL entirely); updated
   `docker-compose.prod.yml` to use `DB_SSL: "false"`.
4. **`verify-environment.sh` docker-live pipe race** — the live check used
   `"$validate_script" --live 2>&1 | grep -qi "pass|ok|healthy"`, but the large
   Docker build output on stderr caused a pipe race where grep sometimes missed
   the PASS line. Fixed: capture output to a variable first, then grep.
5. **Prod stack dashboard not served** — `Dockerfile.server` built and copied
   `dashboard/dist` into the image, but `server/src/index.js` had no
   `express.static` middleware. The dashboard was inaccessible in production.
   Fixed: added static serving + SPA fallback with proper cache headers
   (immutable for hashed assets, no-cache for index.html). Also made CORS
   conditional (only when `CORS_ORIGIN` is set) and added a 404 JSON handler
   for unmatched `/api/*` routes.

## Hardware Test Harness v2.0 (implemented 2026-08-28)

Redesigned from v1.0 with 12 patterns borrowed from established HIL frameworks.
The harness is at `agent/hw_test_harness.py` (v2.0).

### Frameworks evaluated (30+)
- OpenHTF (Google) — best HIL framework, phase/measurement/plug model, Apache-2.0
- bench-vv — binds test reports to firmware SHA-256, MIT
- f0_library — EDR testing with VHD isolation for destructive tests, Apache-2.0
- FleetDM osquery-perf — MDM command lifecycle simulator (Pending→Fetched→Acked→Error), MIT
- Windows-Red-Teaming — tri-mode (dry-run/check/simulate) with cleanup, MIT
- pytest-timeout, pytest-rerunfailures — timeout + retry for flaky network tests
- Allure + JUnit XML + CTRF — reporting standards
- Prey, Computrace, Jamf, Intune — no public HIL test harnesses found
- Robot Framework, pytest-embedded, LabGrid — good but overkill for our use case

### Patterns to borrow (12)
1. Phase lifecycle (OpenHTF): precondition → action → verify → cleanup
2. Service gating (pytest-embedded): --services hp,tpm,server,defender
3. Tri-mode (Windows-Red-Teaming): dry-run → check → simulate
4. Hash binding (bench-vv): record agent binary SHA-256 in every artifact
5. VHD isolation (f0_library): destructive tests target VHD, not real disk
6. Command lifecycle (FleetDM): test Pending → Fetched → Acked → Error → Canceled
7. Timeout protection (pytest-timeout): per-test timeout, default 60s
8. Retry logic (pytest-rerunfailures): retry network tests up to N times
9. CTRF JSON format: standardized test report with summary, tests[], extra
10. Tag-based filtering: --tag E-ENCRYPT,E-DURESS
11. Evidence capture (macOSLab): before/after state snapshots
12. Rollback (GhostWall): capture prior state, restore after destructive test

### Proposed v2.0 structure
- Environment detection (existing + TPM, Defender, agent binary hash)
- TestResult v2 (CTRF-compatible + evidence + rollback state)
- Test base class with phase lifecycle
- Timeout wrapper (per-test, default 60s)
- Retry wrapper (configurable, default 2 retries for network tests)
- Tri-mode execution (dry-run → check → simulate)
- Service gating (--services hp,tpm,server,defender)
- Tag-based filtering (--tag E-ENCRYPT,E-DURESS)
- 12 enforcement path tests:
  - E-ENCRYPT (enhanced with VHD isolation)
  - E-LOCK-SCREEN (enhanced with sentinel verification)
  - E-GUARDIAN (enhanced with re-lock verification)
  - E-BCD (enhanced with VHD isolation + rollback)
  - E-HP-UEFI (enhanced with rollback)
  - E-DURESS (new — fake unlock + re-lock after 5 min)
  - E-HIDDEN-FILE (new — file trigger → lockdown)
  - E-TAMPER (new — agent binary modification detection)
  - E-TPM (new — TPM sealing of state files)
  - E-ENROLL (new — token enrollment flow)
  - E-HWID (new — hardware ID collection)
  - E-INTEGRATION (new — full cycle: enroll → flag → lockdown → recover)
- Artifact generation (CTRF JSON + JUnit XML + agent binary hash)
- Artifact upload (POST to server for dashboard display)

### Current harness gaps (v1.0 — ALL FIXED in v2.0)
- ~~Only 5 of 12+ enforcement paths tested~~ → 12 tests now
- ~~No tests for duress, hidden trigger, tamper, TPM, enrollment, hardware IDs~~ → all added
- ~~No agent↔server integration test~~ → E-INTEGRATION test added
- ~~No recovery/unlock test~~ → E-INTEGRATION covers recover
- ~~No ACK verification~~ → E-INTEGRATION covers command lifecycle
- ~~Lock-screen test is fire-and-forget~~ → sentinel verification added
- ~~Guardian test doesn't verify re-lock~~ → verify phase added
- ~~No artifact upload to server~~ → --upload flag added
- ~~Single --only flag~~ → --tag flag for multiple tests
- ~~No timeout protection~~ → per-test timeout with threading
- ~~No test for covert tracking (E-TRACK)~~ → tracked via E-INTEGRATION

### First production device — FRANKENSTEIN (enrolled 2026-11-05)

The first machine enrolled as a **service-based** install, and the reference
configuration for every later one:

| Field | Value |
|---|---|
| Hostname | `FRANKENSTEIN` |
| OS | Windows 11 Pro 10.0.26300 (AMD64) |
| Hardware UUID | `113A3A7C-FD08-4D6F-B1A7-917C60531D3B` |
| Serial | `5CG2422FJR` |
| MAC (reported) | `BD:8C:14:74:A3:51` |
| Device id | `45108abcc29625addf14b2f2ff78d0a2` |
| Install | Windows service `LockdownAgent`, `LocalSystem`, auto-start |
| Server URL | `http://192.168.1.43:3001` (lab; plain HTTP ⇒ `verify_tls: false`) |

Evidence that matters:

- The service starts the agent **at boot with nobody logged on** (verified by reboot:
  uptime 63 s, console session disconnected, service `RUNNING`, agent pids in session 0,
  server recorded `last_checkin` 43 s after boot).
- Installed in session 0 with no window: every process has an empty `MainWindowTitle`.
- The AC power policy is set to never sleep/hibernate by the installer, because the
  Balanced scheme hibernated after one hour and took the device out of reach.
- The dashboard holds **only this device**; the four stale test rows
  (`HP-ELITEBOOK-840-G7`, `REPRO-01`, `REPRO-REASSOC`, `TEST-HOST-01`) and their
  dependents were removed on 2026-11-05.

Known on this machine: no TPM (DPAPI fallback), and `tamper_protection` is skipped
because the module is not bundled. Note on process counts: a PyInstaller `--onefile`
build always shows a parent bootloader plus its child, so `tasklist` reporting two
`lockdown-agent.exe` entries is **one** agent — measured on 2026-11-05 (pid 9872 →
11332), not a duplicate-instance bug. The agent is reachable only over the LAN through a Windows port-proxy
(`0.0.0.0:3001 → <WSL address>:3001`), which must be re-created after a WSL restart.

**A Windows service install reports `source: 'ip'` by platform design, not by bug (ADR-009).**
Windows restricts the BSSID-returning calls (`WlanGetNetworkBssList`, `WlanScan`,
`WlanGetAvailableNetworkList`) to processes holding precise-location consent, and shows the consent
prompt only to processes "within the user's context and outside of `C:\Windows\System32`" — a
`LocalSystem` service in session 0 is neither, so it can never prompt. **The three-call probe was run on MOLE in S315 and all three were refused**
(`docs/artifacts/s315-bssid-probe-hardware.txt`, consent `Allow`, an active console session):
elevated admin in session 0 → `WlanGetNetworkBssList` **rc=5**; `LocalSystem` via a temporary service
→ **rc=5**; and `LocalSystem` `Geolocator` → **0x80070005**. `WlanOpenHandle` and
`WlanEnumInterfaces` return 0 in every case, so the interface is visible and the BSSIDs are not.
Microsoft's recommended replacement is therefore dead on Windows services too — do not re-propose
it. **The in-session helper was measured in S316 and is denied too** (`docs/artifacts/s316-in-session-helper-probe.txt`):
a child launched into the active console session via `CreateProcessAsUser` reported `session: 1`,
`interactive: True`, and still got **rc=5** — from PowerShell inside System32 *and* from
`C:\Python314\python.exe` outside it. The missing precondition is per-app precise-location consent,
granted only through an explicit `RequestAccessAsync` prompt that a human accepts; nothing in this
product calls it. Do not describe an interactive install as precise without that consent.
**The product does not request it (ruling A, S316)** — asking would mean a modal dialog per device for a
capability only interactive installs use, and its value depends on unverified per-executable keying. The
docs state the measured truth instead; do not re-open this without first verifying that keying.

### Hardware testing status — 2026-11-05 (window: 4 enforcement paths moved)

Ran on FRANKENSTEIN (HP EliteBook 830 G8, Windows, admin, TPM present, BitLocker off) via the
harness in `simulate` style, four tags: `E-EFFECTIVENESS`, `E-OFFLINE-QUEUE`, `E-TRACK`,
`E-AUTO-UPDATE`. **4 passed, 0 failed**; artifact `agent/hw_test_artifact_frankenstein_win.json`
(environment + agent binary hash recorded inside it).

A **second window** ran the four other stub-based tags — `E-DECRYPT`, `E-ACK`, `E-RECOVERY`,
`E-DEADMAN` — again on FRANKENSTEIN: **4 passed, 0 failed** (8/8, 17/17, 14/14, 6/6 assertions),
artifact `agent/hw_test_artifact_frankenstein_win2.json`. Graph at the time: 11/13 enforcement paths
`verified-on-hardware`; **S378 demoted two of those (E-ENCRYPT, E-GUARDIAN) to
`verified-in-sandbox`**, because their evidence is an Azure Windows 11 VM and a VM is the *emulated*
rung of the ladder below, not hardware. Today: **9 on hardware, 2 on virtual hardware, 2 at a
documented ceiling.** Each citation re-verified by I3 opening
the artifact.

**Only `E-BCD` and `E-HP-UEFI` remain `verified-in-unit-test`, and deliberately.** Both were ELIGIBLE
on FRANKENSTEIN; both change boot/firmware state that a failed run cannot undo by itself (`E-BCD`
rewrites the boot configuration and depends on rollback; `E-HP-UEFI` sets BIOS/Setup/DriveLock
passwords through HP Sure Admin, where a rejected write can need a manual BIOS visit). Running them
needs a named sacrificial machine and a recovery plan — not another tag list.

Two things the record must not blur:
- **`E-TRACK` used the IP fallback, not a `netsh` WiFi scan.** The path is hardware-verified for the
  reporting flow including the TLS-only IP lookup (S252/S256); the platform WiFi-scan branch remains
  unit-tested only, and `GRAPH-SPEC.yaml` says so.
- **`defender_exclusion` was `null` in BOTH windows — resolved (S265), and it was two bugs.**
  The harness asked only for `(Get-MpPreference).ExclusionProcess`
  (`agent/hw_test_harness.py`), while `installer.py`/`installer_gui.py` add `-ExclusionPath`
  (`deploy.ps1` adds both) — so a path-only install read as "no exclusion". And on top of that,
  `agent/installer.py` (the CLI/service path the FRANKENSTEIN install used) added **no exclusion at
  all**. The harness now reads both lists (`_mp_exclusions()`), the CLI installer adds two paths and
  two processes, and `agent/tests/test_installer.py::test_defender_exclusions_*` plus
  `test_hw_harness.py::TestMpExclusions` pin both halves. The next hardware window will say
  `Defender path: …` / `Defender process: …` instead of one opaque `null`.

How the window is run now (both edges mechanical, see `docs/D-129-HARDWARE-RUNBOOK.md` §2a):

```bash
make hw-preflight SERVER_URL=http://192.168.1.43:3001 ADMIN_TOKEN=… HOSTNAME=FRANKENSTEIN
make hw-artifact  ARTIFACT=agent/hw_test_artifact_frankenstein_win.json   # prints only I3-accepted refs
```

Transfer note: FRANKENSTEIN has **no git** and no shared filesystem with the WSL dev host. The path
that works is serving a zip on **WSL:3001**, which the existing Windows port proxy forwards to
`192.168.1.43:3001` (the lab-server address). `\\wsl.localhost\…` is unavailable there, and the
WSL box's `C:` is a *different* machine's `C:`.

### Hardware testing status (as of 2026-08-28)
- HP machine (DESKTOP-RUDJGI6) successfully enrolled via one-click installer
- Hardware UUID: B1198844-32B1-419B-B6BB-07371BE2DDD0, MAC: 74:70:FD:17:B7:67
- Lockdown command received and executed on real hardware (status: locked)
- Recovery command received and executed (screen unlocked, files decrypted)
- Agent now runs windowless (console=False) with file logging
- Windows Defender exclusion added by the installer (`-ExclusionPath` for the install dir + agent exe,
  `-ExclusionProcess` for the agent and lock screen; the hardware harness now reads both lists)
- TODO: re-test on HP with windowless agent + Defender exclusion
- TODO: test duress code, hidden file trigger, tamper protection on hardware

## Complete Harness Audit (2026-08-28)

Audited all 21 harnesses/subsystems in the project. Findings and improvement
opportunities recorded below. This is the baseline for the harness evolution
work — pick up here tomorrow.

### Harness inventory (21 total)

| # | Harness | Tests/Items | Framework | Coverage |
|---|---------|------------|-----------|----------|
| 1 | Server unit/API | 368 | Jest 30 | None |
| 2 | Agent unit/integration | ~463 | pytest 8 | None |
| 3 | Dashboard unit | 84 | Vitest 3.2 | None |
| 4 | Serverless Worker | 54 | Vitest 2 | None |
| 5 | Electron | 30 | Jest 30 | None |
| 6 | E2E (API + Playwright) | 14 | Jest + Playwright | N/A |
| 7 | Memory | 129 memories | Custom Python | None |
| 8 | Hardware (HIL) | 5 paths | Custom Python | N/A |
| 9 | CI/CD | 4 workflows | GitHub Actions | N/A |
| 10 | Load testing | 3 scenarios | k6 | N/A |
| 11 | Docker test compose | 1 stack | Docker Compose | N/A |
| 12 | Graph assertion | 7 invariants | Custom Python | None |
| 13 | PostgreSQL smoke | 1 flow | Custom Node | N/A |
| 14 | Code review skill | N/A | Agent skill | N/A |
| 15 | Firmware/UEFI | 6 test scripts | QEMU/OVMF + swtpm | N/A |
| 16 | Phase orchestrator | 17 phases | Bash + configs | N/A |
| 17 | Harness template | Template | Python | N/A |
| 18 | Wayfinder hardening | 4 tickets | Markdown | N/A |
| 19 | Manual boot lockdown | 8 commands | Python CLI | N/A |
| 20 | Electron simulation | 1 script | Node + Express | N/A |
| 21 | Clean-state checklist | 5 conditions | Markdown | N/A |

### Improvements by harness

#### 1. Server (368 tests) — 7 improvements
- ~~No coverage reporting~~ — **DONE 2026-10-27**: `npm run test:coverage` gates at 66/62/70/67
  (stmt/branch/func/line) in `jest.config.js`; CI runs it in place of `npm test`.
- No shared fixtures/factories (DEVICE, adminToken duplicated inline)
- Fragile SQL substring matching in mockPool.setResult()
- No __mocks__ directory (manual require in every file)
- No global setup/teardown (migrations + env cleanup duplicated)
- maxWorkers=1 forced due to PGlite singleton (slow CI)
- No serverless/worker integration tests

#### 2. Agent (~463 tests) — 9 improvements
- No conftest.py (cfg, tmp_folder, tmp_sentinel duplicated across 3+ files) — **largely
  addressed**: `tests/conftest.py` exists with those three fixtures.
- No pytest.ini or pyproject.toml (no markers, addopts, timeouts)
- No pytest.mark.parametrize anywhere (0 occurrences)
- No coverage reporting (no pytest-cov, .coveragerc) — **DONE 2026-10-27**:
  `fail_under = 59` in `pyproject.toml`; `make test-coverage` passes
  `--cov-fail-under=59` (pytest-cov decides on the flag, not on `fail_under`).
- test_boot_lockdown.py is 3,056 lines (split into BCD + HP UEFI)
- test_tamper_protection.py skips on Windows (backwards skip logic)
- No tests for watchdog.py, offline_recovery.py, diagnose_boot_lockdown.py
- Hardware harness only has unit tests (real paths not in CI)
- No timeout protection (hanging test hangs forever)

#### 3. Dashboard (84 tests) — 7 improvements
- ~~No coverage reporting~~ — **DONE 2026-10-27**: thresholds statements 68 /
  branches 61 / functions 62 / lines 70 in `vitest.config.js` (measured
  2026-11-13: 69.98 / 65.33 / 62.03 / 70.88 — functions and lines are the tight
  ones, so a small deletion can trip the gate); the coverage script raises
  `--testTimeout` to 60s because v8 instrumentation roughly doubles render cost.
- No renderWithRouter helper (each test redefines MemoryRouter)
- @testing-library/user-event installed but unused (all use fireEvent)
- Download buttons not tested (download-installer-btn, download-agent-btn)
- EnrollPage.jsx is the thinnest-tested page (59% statements, 58% functions); the download
  branches are the untested part. A test file does exist (EnrollPage.test.jsx) — the older claim
  here that it had none was stale (S378).
- No MSW (API mocked via vi.mock, no contract testing)
- No negative-state tests (loading, 404, network error, malformed JWT)

#### 4. Worker (54 tests) — 5 improvements
- Not tested against real Workers runtime (plain Vitest, not Miniflare)
- All 54 tests in one 1,273-line file
- Import path mismatch risk (imports ./worker.js, source is worker.ts)
- Several endpoints not tested (uninstall-auth, command-ack edge cases)
- No deployed/Wrangler integration test

#### 5. Electron (30 tests) — 6 improvements
- Main process (main.js) not tested (BrowserWindow, single-instance, lifecycle)
- IPC completely untested (preload.js, setup-preload.js contextBridge)
- Setup wizard not tested end-to-end (only validateWorkerUrl helper)
- Updater logic not tested (updater.js has no test file)
- No Electron-runtime tests (runs Jest in Node, not electron.launch)
- No E2E smoke test for built app

#### 6. E2E (14 tests) — 8 improvements
- No make test-e2e target (E2E orphaned from main workflow)
- Playwright is Chromium-only (no Firefox/WebKit)
- No E2E for enrollment, map, admins, duress flow
- Agent E2E doesn't test HMAC, offline queue, deadman, tracking, auto-update, tamper
- run-e2e.sh doesn't run Playwright (two separate harnesses)
- No screenshot/video artifacts on API/agent E2E failure
- No CI wiring for Playwright
- Agent E2E kills+relaunches agent before each command (hack, not realistic)

#### 7. Memory (129 memories) — 9 improvements
- "Every 5/10 sessions" not enforced (consolidate/decay are manual)
- No file locking or atomic writes (race conditions in ID generation)
  - **`scripts/brain.py`: found in S341, fixed in S342.** Two concurrent `assert` calls computed the same
    next id from the same max-id and both wrote it — last write wins, so one belief vanished while both
    calls printed `[OK] Asserted B-186`. `atomic_write` (tmp + rename) prevents a *torn* file, never a
    *lost update*. Fixed with `store_lock()` (flock, msvcrt on Windows) applied by a `@mutating`
    decorator to `init`/`assert`/`confirm`/`refute`, plus `scripts/test_brain.py` (7 tests, 16 checks).
    Measured: 12 concurrent writers without the lock kept **6-8 of 12** beliefs, 5/5 rounds; with it,
    12/12. Evidence: `docs/artifacts/s342-brain-store-lock.txt`.
  - **`scripts/memory.py`: found in S342, fixed in S343 — and S342's "the argument transfers
    unchanged" was too strong.** Same shape (capture takes max+1 from a directory listing, so two
    concurrent captures pick the same `sess-NNN` and the second rename discards a whole session
    record), but the *window* is microseconds instead of tens of milliseconds: capture globs a
    directory, whereas brain parses and re-serialises a 4700-line YAML store. Measured: 8 and then 12
    concurrent captures kept 8/8 and 12/12 (both were **methodology artifacts** — bash staggers
    fork/exec by ~5 ms and Popen by ~1 ms, both wider than the window); at **40** concurrent captures
    only **33** survived. With `store_lock()`: 40/40. Evidence:
    `docs/artifacts/s343-memory-store-lock.txt`.
  - **A lock copied between these two scripts must be reentrant.** `consolidate`, `reconcile`,
    `decay` and `cleanup` each call `stage_index()` **in-process**, and `flock()` is per open file
    description, so a second acquisition in the same process **blocks rather than errors** — brain.py's
    plain decorator hung `consolidate` forever (measured: `timeout 20` → exit 124). memory.py's
    `store_lock()` keeps a thread-local depth for that reason, and
    `test_consolidate_does_not_deadlock_on_its_internal_index_rebuild` fails with a named assertion if
    the reentrancy is ever removed.
  - **Lock files are per-checkout state, never committed.** `.devin/brain/.beliefs.lock` was committed
    by accident in S342 before this was written down; both paths are now in `.gitignore`. Also resolve
    the lock path from the *current* store directory at call time, not from an import-time constant,
    or every test that monkeypatches the store dir takes a lock on the real one (S343).
  - **`scripts/memory.py`'s in-process tests still cannot see a lost update** — they call stage
    functions directly in one process. The concurrency tests added in S343 spawn the real CLI against a
    copy of `memory.py` in a temp repo root, which is the only shape that exercises the lock.
  - **Both branches are now measured on their own platform (S344/S345).** The locks are pinned by a
    *primitive* test — process A holds `store_lock()`, process B must not enter until A releases —
    because outcome tests are blind at low contention: 12 concurrent captures returned 12/12 correct
    results while the race was still present (S343's own measurement). Teeth are mechanism-specific:
    `LOCK_EX → LOCK_SH` leaves a working lock that excludes nobody, which the test catches
    (0.7085 s of overlap). On **MOLE** (Windows, `msvcrt.locking`) the same protocol gives
    **+0.5568 s EXCLUDED**, and the lock-bypassed control gives **−0.5484 s NOT EXCLUDED**, so the
    positive result is the lock and not the harness; 20 concurrent `capture` runs through the real CLI
    kept 20/20. Two facts that only a run could produce: a **0-byte lock file is lockable** on Windows
    (the specific doubt), and the Windows wait is **coarse** — `LK_LOCK` retries at ~1 s, so a blocked
    writer waits up to about a second, which matters because `consolidate` holds the lock for its whole
    run. Evidence: `docs/artifacts/s344-store-lock-exclusion.txt`,
    `docs/artifacts/s345-store-lock-windows.txt`.
- Floating-point confidence artifacts (0.6000000000000001 in files)
- Deduplication brittle (first 5 words only — false positives/negatives)
- Retrieve is keyword-only (no stemming, stopwords, semantic, typo tolerance)
- reconcile creates fake session IDs (provenance chain broken)
- No corruption handling (malformed files crash stage_index)
- No size cap on raw/ (captures never deleted, grow indefinitely)
- No CLI-level tests (tests use fake argparse, never run memory.py as subprocess)

#### 8. Hardware HIL (5 paths) — 12 improvements (covered in harness redesign plan above)

#### 9. CI/CD (4 workflows) — 6 improvements
- No graph-check in release.yml (tag can release with violations)
- Duplicated lint paths (lint.yml vs release.yml inline different commands)
- No ruff format --check in lint.yml (only ruff check)
- No shellcheck for scripts/*.sh (only bash -n)
- No SLSA/SBOM/provenance in release pipeline
- No concurrency block in release.yml (multiple tags can race)

#### 10. Load testing (3 scenarios) — 5 improvements
- Not wired to CI or scheduled (manual only)
- No HMAC signing in k6 scripts (will break when REQUIRE_HMAC=true)
- No result persistence (stdout only, no regression tracking)
- No make load-test target
- No server-side metrics (CPU, memory, DB pool)

#### 11. Docker test compose — 3 improvements
- Never actually run in CI (only structural validation)
- Weak test secrets committed in file
- No integration with E2E or load testing

#### 12. Graph assertion — 4 improvements
- Doesn't verify cited files exist (RULE-ZERO refs, hardware_artifact_ref)
- No self-tests (no test_graph_assert.py with known good/bad fixtures)
- Structural checks can be gamed (any / counts as file reference)
- Failure attribution convention not enforced

#### 13. PostgreSQL smoke — 3 improvements
- Not in CI (manual only, requires real Postgres)
- 480 lines in one file with no test framework structure
- No scheduled run (should be nightly with Postgres service container)

#### 14. Code review skill — 2 improvements
- Not integrated with GitHub PR checks (manual only)
- Wrong directory (.agents/skills/ not .devin/skills/)

#### 15. Firmware/UEFI — 5 improvements
- No CI integration (QEMU/swtpm tests are manual)
- No test result artifacts (stdout only)
- No regression tracking
- DNS tunnel tests have no assertions (manual verification only)
- UEFI variable round-trip test requires real hardware (no QEMU-only path)

#### 16. Phase orchestrator — 2 improvements
- No test coverage for orchestrator.sh itself
- Task queue files not cleaned up after completion

#### 17-21. Template, Wayfinder, Manual boot lockdown, Electron sim, Clean-state
- These are documentation/convention artifacts, not test harnesses
- Wayfinder tickets T1-T3 are CLOSED but Q1 (Goodhart) should be verified
- Clean-state checklist exists but is not enforced by any tooling

### Code scanning (verified 2026-10-28, gate reworked 2026-11-05)

`codeql.yml` cannot run here: code scanning on a **private** repository requires
GitHub Code Security, and without it the SARIF upload returns
`403: GitHub Code Security or GitHub Advanced Security is not enabled`. The job is
therefore gated on the repository variable `CODE_SECURITY_ENABLED` so it skips
instead of failing every push. The equivalent coverage comes from **Semgrep**
(`sast-semgrep` job, `make sast`), plus the existing eslint-plugin-security
(server + dashboard), ruff `S` rules (agent) and cppcheck (firmware).

**How the Semgrep gate works (S251).** It used to fail on ERROR only and merely
print the other 40 findings, which meant the WARNING tier was decoration — nobody
had to read it (recorded as a Layer-4 failure in S250). Now every finding must
reach a verdict:

- **ERROR** — never exceptionable. The rule is confident the code is exploitable.
- **WARNING / MEDIUM / INFO** — either fixed, or listed in
  `scripts/sast-exceptions.json` with `disposition` (`false-positive` or
  `accepted-risk`), a `reason` a reviewer can check against the code, and
  `reviewed` (the session).
- The match key is `(rule, path, the flagged source line, occurrence)`, read from
  the file on disk — Semgrep's OSS report sets `extra.lines` and
  `extra.fingerprint` to the literal string `"requires login"`, so neither is
  usable. Editing the flagged line **invalidates** the entry on purpose, and an
  entry that matches nothing fails the gate, so a fixed finding loses its
  exception instead of leaving a decision nobody is making any more.
- `python3 scripts/sast-gate.py semgrep.json --lenient` reports without gating; CI
  and `make sast` never use it. Tests: `scripts/test_sast_gate.py` (24 cases).
- **A green gate does not mean everything was scanned.** Semgrep's C parser cannot read
  EDK II code (`EFIAPI` after the return type, typedefs it cannot resolve), so the firmware
  C files and 12 others produce *no findings* and are silently indistinguishable from clean.
  The gate now prints a `[sast] NOTE:` block naming every file that received no coverage,
  with a reason (`could not be parsed` / `partially parsed` / `timed out`) — reported, not
  gated, because a permanently-red gate is one nobody reads. Measured 2026-11-13: 19 files,
  45 findings (0 ERROR). The count grew from 17 when S266 added the TPM/COSE host tests —
  `host_tpm.c`, `host_tpm.h`, `host_crypto.c`, `test_cose_verify.c` and
  `test_tpm_command.c` are all unscanned or partially parsed, so the newest firmware code is
  exactly the code Semgrep cannot see.

Debug note: the `semgrep` on PATH may be a symlink into `/tmp` and silently gone
(that is how S251 started). `make sast` fails loudly when the binary is missing;
reinstall with `pipx install semgrep==1.182.1` (the version CI pins).

### Cross-cutting themes (apply to ALL harnesses)
1. ~~No coverage reporting anywhere~~ — **DONE 2026-10-27 for all 5 components**
   (server, dashboard, agent, electron, serverless): floors live in each
   component's config, `make test-coverage` enforces them locally, and the CI
   jobs run the same scripts in place of the plain test commands.
2. No shared fixtures (every harness duplicates setup code)
3. New features untested (download, duress, enrollment, tamper have gaps)
4. No timeout protection (agent, server, memory tests can hang)
5. No parametrize (agent has 0 parametrized tests)
6. E2E is orphaned (not in Makefile, not in CI, not in verify-env) — **stale**:
   `make test-e2e` / `make test-e2e-dashboard` exist and Playwright runs in
   `ci.yml`.
7. Large files not split (test_boot_lockdown.py 3056 lines, worker.test.ts 1273, test_agent.py 2027, memory.py 1360)
8. No concurrency protection (memory harness has race conditions)
9. Manual processes that should be automated (consolidate/decay, E2E, convergence)
10. Firmware/UEFI tests entirely outside CI

### Priority ranking for improvements

P0 (low effort, benefit all):
- ~~Add coverage reporting to all 7 test harnesses~~ — done for the 5 code
  components; the remaining harnesses (graph, memory, firmware) still have none
- Add conftest.py / shared fixtures (agent, server, dashboard)
- Add make full-verify + make test-e2e
- Automate memory consolidate/decay (hook into session close)

P1 (medium effort, high impact):
- Test new features (download, duress, enrollment, tamper)
- Add timeout protection (agent, server, memory)
- Fix memory race conditions (atomic writes, file locking)
- Split mega test files (agent, worker, memory)
- Fix backwards skip logic in test_tamper_protection.py
- Round confidence values in memory harness
- Add graph-check to release.yml
- Add ruff format --check to lint.yml

P2 (medium-high effort):
- Add pytest.mark.parametrize to agent
- Switch dashboard from fireEvent to user-event
- Add Electron runtime tests (IPC, main process)
- Add Miniflare for Worker
- Add MSW for dashboard contract testing
- Improve memory retrieve (stemming, stopwords)
- Fix memory reconcile provenance (fake session IDs)
- Add corruption handling to memory harness
- Wire firmware/UEFI tests into CI (QEMU + swtpm service)
- Add HMAC signing to k6 load tests

P3 (low effort, nice to have):
- Enable Firefox/WebKit in Playwright
- Convert test_graph_session.py to pytest
- Add convergence gate to verify-env
- Add size cap/rotation for raw/ captures
- Add shellcheck to lint.yml
- Add PostgreSQL smoke to nightly CI
- Add make load-test target
- Add graph_assert.py self-tests
