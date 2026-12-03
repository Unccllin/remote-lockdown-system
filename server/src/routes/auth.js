const express = require('express');
const crypto = require('crypto');
const { normalizeUsername } = require('../validation/username');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const pool = require('../db/pool');
const logger = require('../logger');

const router = express.Router();
const { loginRateLimit, recordLoginFailure, clearLoginFailures } = require('../middleware/loginRateLimit');

// NOTE: Admin account creation lives at POST /api/setup/create-admin
// (see routes/setup.js). That endpoint enforces a "first-admin-only" guard
// (403 once any admin exists), input validation, and an audit_log entry.
// Do NOT re-add an open /register route here — it would reintroduce the
// unauthenticated-admin-creation vulnerability fixed in this patch.

/**
 * Record an authentication decision in audit_log (F-05).
 *
 * A successful login left no trace anywhere: after the 2026-11-30 rebuild,
 * "nobody can log in and there are no logs" was two separate faults, and the second
 * one was by design. Both outcomes are recorded now, with a reason on failure.
 *
 * Best-effort on purpose: a damaged audit table must not become a lockout — the
 * deployment where the database is unhappy is exactly when an administrator needs
 * to sign in. A miss is logged at warn, which is where an operator can see it.
 */
async function auditAuth(action, adminId, detail) {
  try {
    await pool.query(
      'INSERT INTO audit_log (id, device_id, admin_id, action, detail) VALUES ($1, $2, $3, $4, $5)',
      [crypto.randomUUID(), null, adminId ?? null, action, JSON.stringify(detail)]
    );
  } catch (err) {
    logger.warn({ action, err: err.message }, 'login audit write failed — the login itself is unaffected');
  }
}

/** A username is user input and lands in a JSONB detail field. */
function auditField(value, max = 64) {
  return String(value ?? '').replace(/[\r\n]+/g, ' ').slice(0, max);
}

router.post('/login', loginRateLimit, async (req, res) => {
  let { username } = req.body;
  const { password } = req.body;

  // Input validation
  if (!username || !password) {
    return res.status(400).json({ error: 'username and password required. Provide both fields in the request body.' });
  }
  if (typeof username !== 'string' || typeof password !== 'string') {
    return res.status(400).json({ error: 'username and password must be strings.' });
  }
  // Trimmed and charset-checked by the shared validator, so a username that was
  // accepted at creation can always sign in — and a pasted " local-admin" is the
  // same account instead of an "invalid characters" dead end.
  const normalized = normalizeUsername(username, { enforceLength: false });
  if (!normalized.ok) {
    return res.status(400).json({ error: normalized.error });
  }
  username = normalized.value;
  if (password.length < 1 || password.length > 1000) {
    return res.status(400).json({ error: 'password must be 1-1000 characters.' });
  }

  try {
    const result = await pool.query('SELECT * FROM admins WHERE username = $1', [username]);
    const admin = result.rows[0];
    if (!admin) {
      recordLoginFailure(req);
      await auditAuth('admin_login_failed', null, {
        username: auditField(username),
        ip: auditField(req.ip),
        reason: 'unknown_user',
      });
      return res.status(401).json({ error: 'Invalid credentials. Check your username and password and try again.' });
    }

    const valid = await bcrypt.compare(password, admin.password_hash);
    if (!valid) {
      recordLoginFailure(req);
      await auditAuth('admin_login_failed', admin.id, {
        username: auditField(admin.username),
        ip: auditField(req.ip),
        reason: 'bad_password',
      });
      return res.status(401).json({ error: 'Invalid credentials. Check your username and password and try again.' });
    }

    const token = jwt.sign(
      { id: admin.id, username: admin.username, role: admin.role || 'viewer' },
      process.env.JWT_SECRET,
      { expiresIn: process.env.JWT_EXPIRES_IN || '8h' }
    );
    clearLoginFailures(req);
    // The 429s from loginRateLimit are deliberately NOT audited: the failure counters already
    // show them, and every request from a locked address would otherwise write a row.
    await auditAuth('admin_login_succeeded', admin.id, {
      username: auditField(admin.username),
      role: admin.role || 'viewer',
      ip: auditField(req.ip),
    });
    res.json({ token, admin: { id: admin.id, username: admin.username, role: admin.role || 'viewer' } });
  } catch (err) {
    res.status(500).json({ error: 'Login failed. Please try again.' });
  }
});

module.exports = router;
