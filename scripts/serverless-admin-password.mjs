#!/usr/bin/env node
/**
 * Reset a *serverless* (Cloudflare Worker) admin password by rewriting its PBKDF2 hash.
 *
 * Why this exists: `scripts/set-admin-password.js` writes to the local SQLite database
 * (`server/.sqlite-data/*.db`) and has no KV path at all, so it silently does nothing for a
 * Worker deployment. Worker admins are stored as one record inside the KV key `admins`
 * (`serverless/admin-auth.ts`: ADMINS_KEY = 'admins') with
 * `{ id, username, password_hash, salt, pbkdf2_iterations, role, created_at }`, where
 * `password_hash = base64(PBKDF2-SHA256(password, salt, iterations))` and `salt` is base64
 * of 16 random bytes, `iterations` = PBKDF2_ITERATIONS (100_000 — the Workers WebCrypto cap).
 *
 * Passwords are one-way: no tool can recover an existing text. The only honest answer is a
 * new one, which this sets by replacing salt + hash + iteration count and leaving
 * id/username/role/created_at byte-identical.
 *
 * Usage:
 *   # NOTE: wrangler v4 `kv key` defaults to the LOCAL Miniflare store. Without `--remote`
 *   # the backup and the write silently target a developer's local KV, the command exits 0,
 *   # and the deployment is unchanged — which reads exactly like a successful reset until
 *   # the login still fails. Always pass --remote.
 *
 *   # 1. read the current value (this is your only copy — keep it)
 *   npx wrangler kv key get --namespace-id <ns> admins --remote > admins.json
 *
 *   # 2. patch one record; password comes from stdin, never argv
 *   read -rs -p 'New password: ' PW; echo
 *   printf '%s' "$PW" | node scripts/serverless-admin-password.mjs \
 *       patch admins.json --username uncletom > admins.new.json
 *
 *   # 3. write it back (--remote again)
 *   npx wrangler kv key put --namespace-id <ns> admins --path admins.new.json --remote
 *
 *   # 4. wait, then prove it. KV is eventually consistent: expect 401 for up to ~60 s.
 *   sleep 30
 *   printf '%s' "$PW" | node scripts/serverless-admin-password.mjs \
 *       verify --url https://<worker> --username uncletom
 *   unset PW
 *
 * The password is never read from argv (argv is visible in `ps` and shell history) and is
 * never echoed, logged, or written into the output JSON.
 */

import { pbkdf2Sync, randomBytes } from 'node:crypto';

const SALT_BYTES = 16;
const PBKDF2_ITERATIONS = 100_000; // must match serverless/admin-auth.ts
const PBKDF2_KEYLEN = 32;

function die(message, code = 1) {
  process.stderr.write(`error: ${message}\n`);
  process.exit(code);
}

function parseArgs(argv) {
  const [mode, ...rest] = argv;
  const opts = { mode, positional: [], username: null, url: null, out: null, iterations: PBKDF2_ITERATIONS };
  for (let i = 0; i < rest.length; i += 1) {
    const arg = rest[i];
    switch (arg) {
      case '--username':
        opts.username = rest[++i];
        break;
      case '--url':
        opts.url = rest[++i];
        break;
      case '--out':
        opts.out = rest[++i];
        break;
      case '--iterations':
        opts.iterations = Number.parseInt(rest[++i], 10);
        break;
      case '--password':
      case '--password-stdin-is-required':
        die('the password must come from stdin, not argv (argv is visible in `ps` and shell history)');
        break;
      default:
        if (arg.startsWith('--')) die(`unknown option: ${arg}`);
        opts.positional.push(arg);
    }
  }
  return opts;
}

/** Read the whole of stdin as one line, stripping the trailing newline. */
function readPasswordFromStdin() {
  return new Promise((resolve, reject) => {
    const chunks = [];
    process.stdin.on('data', (c) => chunks.push(c));
    process.stdin.on('end', () => resolve(Buffer.concat(chunks).toString('utf8').replace(/\r?\n$/, '')));
    process.stdin.on('error', reject);
  });
}

function hashPassword(password, saltB64, iterations) {
  const salt = Buffer.from(saltB64, 'base64');
  return pbkdf2Sync(password, salt, iterations, PBKDF2_KEYLEN, 'sha256').toString('base64');
}

function patchRecord(admins, username, password, iterations) {
  const record = admins.find((a) => a && a.username === username);
  if (!record) {
    const known = admins.map((a) => `${a.username} (${a.role})`).join(', ');
    die(`no admin named "${username}"; this deployment has: ${known || '(none)'}`);
  }
  const salt = randomBytes(SALT_BYTES).toString('base64');
  // Only these three fields change. id/username/role/created_at are deliberately preserved:
  // the role is the authorisation decision, not something a password reset may alter.
  const patched = {
    ...record,
    password_hash: hashPassword(password, salt, iterations),
    salt,
    pbkdf2_iterations: iterations,
  };
  process.stderr.write(
    `patched username=${record.username} role=${record.role} id=${record.id} ` +
      `iterations=${iterations} (id/role/created_at unchanged)\n`,
  );
  return admins.map((a) => (a === record ? patched : a));
}

async function runPatch(opts) {
  const [file] = opts.positional;
  if (!file) die('patch needs the admins JSON file: patch <admins.json> --username <name>');
  if (!opts.username) die('patch needs --username');
  if (!Number.isInteger(opts.iterations) || opts.iterations < 1000) {
    die('--iterations must be an integer >= 1000');
  }

  const raw = await import('node:fs').then((fs) => fs.readFileSync(file, 'utf8'));
  let admins;
  try {
    admins = JSON.parse(raw);
  } catch (err) {
    die(`${file} is not valid JSON (${err.message}); is this the output of \`wrangler kv key get\`?`);
  }
  if (!Array.isArray(admins)) die(`${file} does not contain a JSON array of admins`);

  const password = await readPasswordFromStdin();
  if (password.length < 8) die('password must be at least 8 characters (serverless/worker.ts enforces this)');

  const updated = patchRecord(admins, opts.username, password, opts.iterations);
  const json = `${JSON.stringify(updated, null, 2)}\n`;
  if (opts.out) await import('node:fs').then((fs) => fs.writeFileSync(opts.out, json, 'utf8'));
  else process.stdout.write(json);
}

async function runVerify(opts) {
  if (!opts.url) die('verify needs --url https://<worker>');
  if (!opts.username) die('verify needs --username');
  const password = await readPasswordFromStdin();
  const base = opts.url.replace(/\/+$/, '');
  const res = await fetch(`${base}/api/auth/login`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ username: opts.username, password }),
  });
  const text = await res.text();
  let body = {};
  try {
    body = JSON.parse(text);
  } catch {
    /* non-JSON body is reported raw below */
  }
  process.stderr.write(`POST /api/auth/login → ${res.status}\n`);
  if (res.ok) {
    const hasToken = typeof body.token === 'string' && body.token.length > 0;
    process.stderr.write(
      `login OK for ${opts.username} (role=${body.user?.role ?? '?'}, token ${hasToken ? 'issued' : 'MISSING'})\n`,
    );
    process.exit(0);
  }
  // Never echo the password; the Worker's own error text is safe to show.
  process.stderr.write(`login FAILED: ${body.error ?? text.slice(0, 200)}\n`);
  process.exit(2);
}

const opts = parseArgs(process.argv.slice(2));
switch (opts.mode) {
  case 'patch':
    await runPatch(opts);
    break;
  case 'verify':
    await runVerify(opts);
    break;
  case undefined:
  case '--help':
  case '-h':
    process.stdout.write(
      'usage:\n' +
        '  patch <admins.json> --username <name> [--iterations N] [--out file]   (password on stdin)\n' +
        '  verify --url <worker-url> --username <name>                          (password on stdin)\n',
    );
    break;
  default:
    die(`unknown mode: ${opts.mode} (expected "patch" or "verify")`);
}
