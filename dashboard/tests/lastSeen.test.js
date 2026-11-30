import { describe, it, expect } from 'vitest';
import { lastSeenState, LAST_SEEN_QUIET_MS, LAST_SEEN_SILENT_MS } from '../src/utils/time';

/**
 * These thresholds decide whether a device row looks healthy, so the boundaries are the test:
 * a device that checked in 9m59s ago is fine, 10m01s is quiet, and an hour is silence. They
 * follow the server-driven poll cadence (300 s healthy, 60 s locked, 30 s stolen), which is why
 * two missed polls is the first rung rather than, say, a day.
 */
const NOW = Date.parse('2026-11-30T12:00:00.000Z');
const ago = (ms) => new Date(NOW - ms).toISOString();

describe('lastSeenState', () => {
  it('treats a missing or unparseable timestamp as unknown rather than fresh', () => {
    for (const value of [null, undefined, '', 'not-a-date']) {
      expect(lastSeenState(value, NOW)).toEqual({ level: 'unknown', ageMs: null });
    }
  });

  it('is fresh inside one polling window and up to two missed polls', () => {
    expect(lastSeenState(ago(0), NOW).level).toBe('fresh');
    expect(lastSeenState(ago(5 * 60 * 1000), NOW).level).toBe('fresh');
    expect(lastSeenState(ago(LAST_SEEN_QUIET_MS - 1), NOW).level).toBe('fresh');
  });

  it('turns quiet at ten minutes exactly, and stays quiet until the hour', () => {
    expect(lastSeenState(ago(LAST_SEEN_QUIET_MS), NOW).level).toBe('quiet');
    expect(lastSeenState(ago(59 * 60 * 1000), NOW).level).toBe('quiet');
  });

  it('turns silent at one hour, and a four-day-old check-in is silent', () => {
    expect(lastSeenState(ago(LAST_SEEN_SILENT_MS), NOW).level).toBe('silent');
    expect(lastSeenState(ago(4 * 24 * 60 * 60 * 1000), NOW).level).toBe('silent');
  });

  it('reports the age it measured, so callers can explain the verdict', () => {
    const state = lastSeenState(ago(90 * 60 * 1000), NOW);
    expect(state.ageMs).toBe(90 * 60 * 1000);
  });

  it('does not call a clock-skewed future timestamp stale', () => {
    // A device whose clock runs ahead must not look silent — clamped to a non-negative age.
    const future = new Date(NOW + 60 * 1000).toISOString();
    expect(lastSeenState(future, NOW)).toEqual({ level: 'fresh', ageMs: 0 });
  });
});
