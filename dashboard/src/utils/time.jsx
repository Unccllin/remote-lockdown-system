import { formatDistanceToNow, format } from 'date-fns';

/**
 * Safe wrappers around date-fns functions that guard against
 * undefined/null/invalid date values. Returns a fallback string
 * instead of throwing "Invalid time value".
 */

function isValidDate(d) {
  return d instanceof Date && !isNaN(d.getTime());
}

/**
 * How stale a device's last check-in is, as a scannable level rather than a timestamp.
 *
 * The console already prints "4 days ago", but the status badge next to it says `active` in the
 * same green as a device that checked in 40 seconds ago — so the row reads as healthy to anyone
 * scanning colours instead of reading numbers. After a branch rollout that is how a dead laptop
 * stays invisible (measured: FRANKENSTEIN showed `active` with a four-day-old check-in).
 *
 * Thresholds follow the server-driven poll cadence: 300 s while a device is healthy, 60 s locked,
 * 30 s stolen/tracking. Two missed healthy polls is suspicious, twelve is silence. A locked or
 * stolen device polls faster, so these numbers never falsely accuse it.
 *
 * Levels: 'fresh' (it is talking to us), 'quiet' (2+ polls missed), 'silent' (12+), 'unknown'
 * (never checked in, or an unparseable timestamp — the UI already renders "Never"/"—").
 */
export const LAST_SEEN_QUIET_MS = 10 * 60 * 1000;
export const LAST_SEEN_SILENT_MS = 60 * 60 * 1000;

export function lastSeenState(value, now = Date.now()) {
  if (!value) return { level: 'unknown', ageMs: null };
  const t = new Date(value).getTime();
  if (!Number.isFinite(t)) return { level: 'unknown', ageMs: null };
  const ageMs = Math.max(0, now - t);
  if (ageMs >= LAST_SEEN_SILENT_MS) return { level: 'silent', ageMs };
  if (ageMs >= LAST_SEEN_QUIET_MS) return { level: 'quiet', ageMs };
  return { level: 'fresh', ageMs };
}

export function safeFromNow(value, fallback = '—') {
  if (!value) return fallback;
  const d = new Date(value);
  if (!isValidDate(d)) return fallback;
  try {
    return formatDistanceToNow(d, { addSuffix: true });
  } catch {
    return fallback;
  }
}

export function safeFormat(value, pattern, fallback = '—') {
  if (!value) return fallback;
  const d = new Date(value);
  if (!isValidDate(d)) return fallback;
  try {
    return format(d, pattern);
  } catch {
    return fallback;
  }
}
