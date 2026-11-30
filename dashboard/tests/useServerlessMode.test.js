import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import { useServerlessMode, _resetServerlessCache } from '../src/hooks/useServerlessMode';

// Mock the health API
vi.mock('../src/api/health', () => ({
  getHealth: vi.fn(),
}));

import { getHealth } from '../src/api/health';

beforeEach(() => {
  vi.clearAllMocks();
  _resetServerlessCache();
});

afterEach(() => {
  _resetServerlessCache();
});

describe('useServerlessMode', () => {
  it('returns serverless=true when /health response includes serverless: true', async () => {
    getHealth.mockResolvedValue({ data: { status: 'ok', serverless: true } });

    const { result } = renderHook(() => useServerlessMode());

    // Initially loading with unknown state
    expect(result.current.loading).toBe(true);
    expect(result.current.serverless).toBeNull();

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.serverless).toBe(true);
  });

  it('returns serverless=false when /health response has no serverless field (Express server)', async () => {
    getHealth.mockResolvedValue({ data: { status: 'ok', uptimeSeconds: 42 } });

    const { result } = renderHook(() => useServerlessMode());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.serverless).toBe(false);
  });

  it('reports serverless=null (not false) when the health check fails, and retries', async () => {
    // S374: caching `false` here turned one failed probe into a whole session of Express-only
    // UI, whose installer buttons (/installer/:id/nsis, ZIP) the Worker answers 404 to.
    vi.useFakeTimers();
    getHealth.mockRejectedValue(new Error('Network error'));

    const { result } = renderHook(() => useServerlessMode());

    // First probe fails; the hook schedules a retry rather than concluding "Express".
    await vi.waitFor(() => expect(getHealth).toHaveBeenCalledTimes(1));
    expect(result.current.serverless).toBeNull();

    // Let the retries run out; the answer stays unknown, never "Express".
    await vi.advanceTimersByTimeAsync(10000);
    await vi.waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.serverless).toBeNull();
    expect(getHealth.mock.calls.length).toBeGreaterThan(1);

    vi.useRealTimers();
  });

  it('does not cache a failure — a later mount probes again and can resolve to serverless', async () => {
    vi.useFakeTimers();
    getHealth.mockRejectedValue(new Error('Network error'));

    const first = renderHook(() => useServerlessMode());
    await vi.advanceTimersByTimeAsync(10000); // let every retry fail
    await vi.waitFor(() => expect(first.result.current.loading).toBe(false));
    expect(first.result.current.serverless).toBeNull();
    first.unmount();

    // The failure must not have poisoned the module-scope cache: a new mount re-probes.
    getHealth.mockReset();
    getHealth.mockResolvedValue({ data: { serverless: true } });
    vi.useRealTimers();

    const { result } = renderHook(() => useServerlessMode());
    await vi.waitFor(() => expect(result.current.serverless).toBe(true));
  });

  it('caches the result — second hook instance does not re-fetch', async () => {
    getHealth.mockResolvedValue({ data: { serverless: true } });

    const { result: first } = renderHook(() => useServerlessMode());

    await waitFor(() => {
      expect(first.current.loading).toBe(false);
    });

    expect(getHealth).toHaveBeenCalledTimes(1);

    // Second hook instance — should use cache, not re-fetch
    const { result: second } = renderHook(() => useServerlessMode());

    expect(second.current.serverless).toBe(true);
    expect(second.current.loading).toBe(false);
    expect(getHealth).toHaveBeenCalledTimes(1); // still only 1 call
  });
});
