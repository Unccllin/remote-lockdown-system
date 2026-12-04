#!/usr/bin/env node
/**
 * Publish the four serverless binaries a deployment serves, as a *set*.
 *
 * Why this exists: the enrolment chain stages four files and a mixed vintage is invisible until a
 * device silently fails to check in. On 2026-11-30 the deployment was serving an installer built
 * that morning alongside an agent, a CLI installer and a service from 2026-11-26 — and the service
 * is the file whose bad build fails at SCM start with error 1053 and *no log line* (see
 * agent/service_host.py), which presents as "the device enrolled but never checks in". Hand-picking
 * `wrangler kv key put` per file is how that happens; this refuses to do it.
 *
 * What it enforces:
 *   1. all four artefacts exist and are real PEs (MZ + PE header), not truncated downloads;
 *   2. their PE build timestamps are within `--allow-skew-hours` of each other (default 24) —
 *      the 11-30 case was a 4-day spread and would have been refused;
 *   3. after publishing, each one is fetched back from the public route and its sha256 compared
 *      with the local file, retrying while KV propagates (measured ~90 s for a 17 MB value).
 *
 * Usage:
 *   node scripts/publish-serverless-binaries.mjs --dry-run          # validate only
 *   node scripts/publish-serverless-binaries.mjs                    # publish + verify
 *   node scripts/publish-serverless-binaries.mjs --dir ../agent/dist --site https://<worker>
 *
 * The KV namespace id is read from serverless/wrangler.toml rather than repeated here, so the
 * deployment's own config stays the single source of truth.
 *
 * Deliberately NOT handled: the `agent_release` update metadata. Advertising an update needs a
 * signed file from the release pipeline (scripts/sign-release-metadata.py) and is a separate,
 * deliberate act — see docs/SERVERLESS-DEPLOY.md. This publishes what new enrolments receive.
 */

import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.dirname(path.dirname(fileURLToPath(import.meta.url)));

/** The four artefacts, their KV keys, and the download route that must serve them back. */
const ARTEFACTS = [
  { file: 'lockdown-agent.exe', key: 'binary:agent', route: 'agent' },
  { file: 'lockdown-installer.exe', key: 'binary:agent-installer', route: 'agent-installer' },
  { file: 'lockdown-service.exe', key: 'binary:service', route: 'service' },
  { file: 'lockdown-setup.exe', key: 'binary:installer', route: 'installer' },
];

function parseArgs(argv) {
  const opts = {
    dir: path.join(repoRoot, 'agent', 'dist'),
    site: 'https://lockdown-serverless.mainacollins196.workers.dev',
    allowSkewHours: 24,
    dryRun: false,
    skipVerify: false,
  };
  for (let i = 0; i < argv.length; i += 1) {
    switch (argv[i]) {
      case '--dir':
        opts.dir = path.resolve(argv[++i]);
        break;
      case '--site':
        opts.site = argv[++i].replace(/\/+$/, '');
        break;
      case '--allow-skew-hours':
        opts.allowSkewHours = Number.parseFloat(argv[++i]);
        break;
      case '--dry-run':
        opts.dryRun = true;
        break;
      case '--skip-verify':
        opts.skipVerify = true;
        break;
      case '--help':
      case '-h':
        process.stdout.write(
          'usage: publish-serverless-binaries.mjs [--dir agent/dist] [--site URL] ' +
            '[--allow-skew-hours N] [--dry-run] [--skip-verify]\n',
        );
        process.exit(0);
        break;
      default:
        fail(`unknown option: ${argv[i]}`);
    }
  }
  return opts;
}

function fail(message) {
  process.stderr.write(`error: ${message}\n`);
  process.exit(1);
}

function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

/** PE COFF timestamp = when the linker produced the image, which is the build time we care about. */
function peBuiltAt(buf) {
  if (buf.length < 0x40 || buf.readUInt16LE(0) !== 0x5a4d) return null; // 'MZ'
  const peOffset = buf.readUInt32LE(0x3c);
  if (peOffset + 12 > buf.length) return null;
  if (buf.readUInt32LE(peOffset) !== 0x00004550) return null; // 'PE\0\0'
  return new Date(buf.readUInt32LE(peOffset + 8) * 1000);
}

function namespaceId() {
  const toml = readFileSync(path.join(repoRoot, 'serverless', 'wrangler.toml'), 'utf8');
  // The LOCKDOWN_KV binding's id, wherever it sits in the file.
  const match = toml.match(/binding\s*=\s*"LOCKDOWN_KV"[\s\S]{0,200}?id\s*=\s*"([0-9a-f]{32})"/);
  if (!match) fail('could not find the LOCKDOWN_KV namespace id in serverless/wrangler.toml');
  return match[1];
}

/**
 * Cloudflare caps a KV value at 27 MiB. The Worker's readBinary() tries KV first and falls back to
 * R2 under the *same* key, because the generic installer (which embeds the agent and the CLI
 * installer) crossed the cap at 41 MB in S291. This tool wrote KV only, so publishing the set would
 * have failed on exactly that artifact — the one route the silent install path needs.
 *
 * 25 MiB is the conservative side of the documented 27 MiB ceiling: an artifact that lands between
 * the two is written to R2, which the Worker reads just as happily.
 */
const KV_MAX_BYTES = 25 * 1024 * 1024;

function bucketName() {
  const toml = readFileSync(path.join(repoRoot, 'serverless', 'wrangler.toml'), 'utf8');
  const match = toml.match(/binding\s*=\s*"BINARIES"[\s\S]{0,200}?bucket_name\s*=\s*"([^"]+)"/);
  if (!match) fail('could not find the BINARIES bucket name in serverless/wrangler.toml');
  return match[1];
}

function wrangler(args) {
  return execFileSync('npx', ['--no-install', 'wrangler', ...args], {
    cwd: path.join(repoRoot, 'serverless'),
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });
}

/**
 * Write one artifact to the store that can hold it.
 *
 * KV for anything under the ceiling, R2 above it — the Worker reads KV first and falls back to the
 * same key in R2, so one route serves both without knowing the difference. The authoritative proof
 * is the fetch-back verification in main(), which compares sha256 through the public route.
 */
function publishOne(entry, namespace, bucket) {
  if (entry.store === 'r2') {
    // `wrangler r2 object put` is remote by default, and the object name is "<bucket>/<key>".
    const out = wrangler(['r2', 'object', 'put', `${bucket}/${entry.key}`, '--file', entry.file]);
    if (/error/i.test(out)) fail(`${entry.key} reported an error: ${out.slice(0, 300)}`);
    return;
  }
  const out = wrangler([
    'kv', 'key', 'put',
    '--namespace-id', namespace,
    entry.key,
    '--path', entry.file,
    '--remote',
  ]);
  // A KV write can exit 0 while landing in the local store; the confirmation is the evidence.
  if (!/Writing|Resource location:\s*remote/i.test(out)) {
    process.stderr.write(out.slice(0, 400) + '\n');
    fail(`${entry.key} did not confirm a remote write`);
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));

  // ---------------------------------------------------------------- validate
  const entries = ARTEFACTS.map((a) => {
    const file = path.join(opts.dir, a.file);
    if (!existsSync(file)) fail(`missing ${a.file} in ${opts.dir} — publish a set, never a subset`);
    const buf = readFileSync(file);
    const built = peBuiltAt(buf);
    if (!built) fail(`${a.file} is not a PE image (no MZ/PE header) — truncated download?`);
    return {
      ...a,
      file,
      size: buf.length,
      built,
      sha: sha256(buf),
      // Above the KV ceiling the Worker serves it from R2 under the identical key.
      store: buf.length > KV_MAX_BYTES ? 'r2' : 'kv',
    };
  });

  const times = entries.map((e) => e.built.getTime());
  const spreadHours = (Math.max(...times) - Math.min(...times)) / 3_600_000;
  if (spreadHours > opts.allowSkewHours) {
    const detail = entries.map((e) => `${e.file} ${e.built.toISOString()}`).join('\n  ');
    fail(
      `artefact build times differ by ${spreadHours.toFixed(1)} h (limit ${opts.allowSkewHours} h) — ` +
        `this is the mixed-vintage chain that fails silently at the service:\n  ${detail}\n` +
        'Rebuild them together (scripts/build-windows-artifacts.ps1) or pass --allow-skew-hours.',
    );
  }

  process.stdout.write('artefacts (all from one build):\n');
  for (const e of entries) {
    process.stdout.write(
      `  ${e.file.padEnd(24)} ${String(e.size).padStart(10)} B  ${e.store.toUpperCase().padEnd(2)}  ` +
        `${e.built.toISOString()}  ${e.sha.slice(0, 16)}…\n`,
    );
  }
  process.stdout.write(`  spread: ${spreadHours.toFixed(2)} h\n`);

  if (opts.dryRun) {
    process.stdout.write('\ndry run: validations passed, nothing published\n');
    return;
  }

  // ---------------------------------------------------------------- publish
  const ns = namespaceId();
  const bucket = entries.some((e) => e.store === 'r2') ? bucketName() : null;
  for (const e of entries) {
    process.stdout.write(`publishing ${e.key} to ${e.store.toUpperCase()} … `);
    try {
      publishOne(e, ns, bucket);
      process.stdout.write('ok\n');
    } catch (err) {
      process.stdout.write('FAILED\n');
      fail(`wrangler refused ${e.key}: ${(err.stderr || err.message || '').toString().slice(0, 300)}`);
    }
  }

  if (opts.skipVerify) {
    process.stdout.write('\npublished; --skip-verify means the download routes were NOT checked\n');
    return;
  }

  // ---------------------------------------------------------------- verify
  // KV is eventually consistent: a 17 MB value took ~90 s to appear at the edge, so retry rather
  // than declaring failure on the first request.
  process.stdout.write('\nverifying through the public download routes (KV propagation):\n');
  const deadline = Date.now() + 5 * 60_000;
  for (const e of entries) {
    let ok = false;
    let last = '';
    while (Date.now() < deadline) {
      try {
        const res = await fetch(`${opts.site}/api/download/${e.route}`, { cache: 'no-store' });
        if (res.ok) {
          const body = Buffer.from(await res.arrayBuffer());
          const got = sha256(body);
          if (got === e.sha) {
            process.stdout.write(`  ${e.route.padEnd(18)} ${String(body.length).padStart(10)} B  ${got.slice(0, 16)}…  ok\n`);
            ok = true;
            break;
          }
          last = `served ${body.length} B with sha ${got.slice(0, 16)}…`;
        } else {
          last = `HTTP ${res.status}`;
        }
      } catch (err) {
        last = err.message;
      }
      await new Promise((r) => setTimeout(r, 15_000));
    }
    if (!ok) fail(`${e.route} never served the published bytes (last: ${last})`);
  }
  process.stdout.write('\nall four artefacts verified end to end\n');
}

await main();
