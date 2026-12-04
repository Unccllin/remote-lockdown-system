#!/usr/bin/env bash
#
# npm audit wrapper that allows documented false positives.
#
# Runs `npm audit --audit-level=high` and exits 0 if the only findings are
# advisories listed in the KNOWN_FALSE_POSITIVES set below. Each entry must
# have a justification comment explaining why it is a false positive.
#
# Usage:
#   scripts/audit-with-exceptions.sh           # run in current dir
#   scripts/audit-with-exceptions.sh --json    # json output
#
# Exit codes:
#   0  no vulnerabilities, or only documented false positives
#   1  real vulnerabilities found (not in the exception list)
#   2  the audit could not be evaluated — npm missing, registry unreachable, a failure payload,
#      unparsable JSON, or a parser crash. An unknown answer is never reported as clean.
#
set -euo pipefail

# ---------------------------------------------------------------------------
# Known false positives — each MUST have a justification.
# Format: advisory source ID (the number in the npm audit JSON "source" field)
# ---------------------------------------------------------------------------
# GHSA-qwww-vcr4-c8h2 (source: 1124282):
#   react-router RSC Mode CSRF Bypass. The official GitHub advisory lists
#   7.18.2 as patched (affected: >= 7.12.0, < 7.18.2). However, npm's advisory
#   database merged the 7.x and 8.x ranges into one (>= 7.12.0, < 8.3.0),
#   incorrectly flagging 7.18.2. This dashboard uses BrowserRouter (client-side
#   only) and does NOT use the unstable RSC APIs that the advisory targets.
#   Upgrading to react-router 8.x requires React 19, which is a major framework
#   upgrade outside the scope of this audit.
#   See: https://github.com/remix-run/react-router/security/advisories/GHSA-qwww-vcr4-c8h2
#
#   S378 (2026-12-03): the dashboard now resolves react-router 7.18.7 (lockfile refresh) and this
#   advisory no longer fires — the audit reports 0 vulnerabilities. The entry is kept because
#   npm's merged 7.x/8.x range would flag any 7.x again, and the reasoning below is a property of
#   this codebase (BrowserRouter only, no RSC APIs) rather than of the version. It should be
#   deleted when react-router 8 is adopted, which is when the reason stops being true.
KNOWN_FALSE_POSITIVES="1124282"

# ---------------------------------------------------------------------------
# Accepted-risk packages (S378). Use these only when NO patched version exists inside the range every
# parent pins, and the package is not on the shipped code path. The whole package is exempted, so
# every entry needs a removal condition — not just a reason.
# ---------------------------------------------------------------------------
# tar — INSTALL/BUILD tooling in three components, never a runtime code path.
#   electron: `electron-builder` → `tar@^7.5.7`, `node-gyp` → `tar@^7.5.4`; the packaged app ships
#     `files`/`extraResources`, never node_modules.
#   server:   `sqlite3@6.0.1` depends on `tar@^7.5.10` DIRECTLY (its prebuild-install path
#     unpacks the prebuilt binary at install time), and `node-gyp` adds `^7.5.4` for source
#     builds. sqlite3 is a production dependency, so tar IS in the shipped tree — the exemption
#     is therefore not "not shipped" but "no runtime code path extracts an archive": nothing in
#     server/src calls tar, and every advisory here is about extracting hostile input.
#   npm reports `tar <=8.0.1` as vulnerable (20 advisories), so every 7.x is affected. The patched
#   releases are 8.0.2+, and `tar@8` is ESM-only (`"type": "module"`, node >=22) while
#   electron-builder, node-gyp and node-pre-gyp are CommonJS — a blanket override would fail at
#   `require('tar')`, the same trap electron's glob override documents (S341).
#   REMOVE when those consumers depend on tar >=8.0.2; that is when the reason stops being true.
KNOWN_FALSE_POSITIVE_PACKAGES="tar"

# ---------------------------------------------------------------------------
# Run npm audit and parse the JSON output.
# ---------------------------------------------------------------------------
# `npm audit` exits 1 when it finds vulnerabilities, so its status is read but not trusted. What
# matters is whether the report can be read at all: a registry failure prints `{"error": ...}`,
# which has no `vulnerabilities` key. Before S378 that payload parsed as an empty fleet and the
# wrapper printed "no vulnerabilities found", exit 0 — a gate that was green whenever it was broken.
NPM_RC=0
AUDIT_JSON=$(npm audit --audit-level=high --json 2>/dev/null) || NPM_RC=$?

if [ -z "$AUDIT_JSON" ]; then
  echo "ERROR: npm audit produced no output (exit ${NPM_RC}) — the audit did not run" >&2
  exit 2
fi

# Parse with node (always available in npm projects). Parser exit codes:
#   0 = clean, 3 = real vulnerabilities found (JSON on stdout), anything else = could not read.
PARSE_RC=0
PARSED=$(printf '%s' "$AUDIT_JSON" | node -e '
const fs = require("fs");
const known = new Set(process.argv[1].split(/\s+/).filter(Boolean));
const knownPkgs = new Set(process.argv[2].split(/\s+/).filter(Boolean));
let data;
try {
  data = JSON.parse(fs.readFileSync(0, "utf8"));
} catch (e) {
  console.error("npm audit JSON is not parseable: " + e.message);
  process.exit(2);
}
if (data && data.error) {
  console.error("npm audit reported an error instead of a report: " + JSON.stringify(data.error));
  process.exit(2);
}
if (!data || typeof data !== "object" || typeof data.vulnerabilities !== "object" || data.vulnerabilities === null) {
  console.error("npm audit JSON has no vulnerabilities object — nothing was audited");
  process.exit(2);
}
const vulns = data.vulnerabilities;

// Build a set of package names whose vulnerabilities are false positives.
// A package is a false positive if ALL its via entries are either:
//  - advisory objects with a source in the known set, OR
//  - string references to another package that is itself a false positive.
const falsePositiveNames = new Set();
for (const name of Object.keys(vulns)) {
  if (knownPkgs.has(name)) falsePositiveNames.add(name);
}
let changed = true;
while (changed) {
  changed = false;
  for (const [name, info] of Object.entries(vulns)) {
    if (falsePositiveNames.has(name)) continue;
    const via = info.via || [];
    const allFP = via.length > 0 && via.every(v => {
      if (typeof v === "string") return falsePositiveNames.has(v);
      const source = v.source ? String(v.source) : "";
      return known.has(source);
    });
    if (allFP) {
      falsePositiveNames.add(name);
      changed = true;
    }
  }
}

const real = {};
for (const [name, info] of Object.entries(vulns)) {
  if (!falsePositiveNames.has(name)) real[name] = info;
}
if (Object.keys(real).length > 0) {
  console.log(JSON.stringify(real, null, 2));
  process.exit(3);
}
' "$KNOWN_FALSE_POSITIVES" "$KNOWN_FALSE_POSITIVE_PACKAGES") || PARSE_RC=$?

case "$PARSE_RC" in
  0) : ;;
  3)
    echo "REAL vulnerabilities found (not in false-positive list):" >&2
    printf '%s\n' "$PARSED" >&2
    exit 1
    ;;
  *)
    echo "ERROR: could not evaluate the audit report (parser exit ${PARSE_RC}) — treating the audit as not run" >&2
    exit 2
    ;;
esac

# Summary line: name how many findings were suppressed, so a reader can see the exceptions are real.
TOTAL_RC=0
TOTAL_VULNS=$(printf '%s' "$AUDIT_JSON" | node -e '
const fs = require("fs");
const data = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(Object.keys(data.vulnerabilities || {}).length);
') || TOTAL_RC=$?

if [ "$TOTAL_RC" -ne 0 ] || [ -z "$TOTAL_VULNS" ]; then
  echo "npm audit: no real vulnerabilities found (finding count unavailable)"
elif [ "$TOTAL_VULNS" -gt 0 ]; then
  echo "npm audit: $TOTAL_VULNS finding(s) — all are documented false positives (see scripts/audit-with-exceptions.sh)"
else
  echo "npm audit: no vulnerabilities found"
fi
exit 0
