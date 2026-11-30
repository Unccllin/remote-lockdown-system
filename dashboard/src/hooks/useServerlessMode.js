import { useEffect, useState } from 'react';
import { getHealth } from '../api/health';

/**
 * Detects whether the dashboard is talking to the Cloudflare Worker
 * (serverless mode) or the full Express server.
 *
 * The Worker's /health response includes `serverless: true`; the Express
 * server's does not. A definitive answer is cached at module scope so multiple
 * components can call this hook without re-fetching.
 *
 * A FAILED probe is deliberately NOT cached (changed after S374). It used to
 * cache `false` — "assume Express" — and that turned one failed health request
 * at startup (a cold start, a proxy hiccup, an offline moment) into a whole
 * session of wrong UI: the installer cards then offered `/installer/:id/nsis`
 * and the ZIP route, and the Worker answers both with `{"error":"Not found"}`.
 * The symptom was "download the install script returns 404", which looks like a
 * backend bug and is actually a cached guess about the backend.
 *
 * So: failures are retried a couple of times, and an unresolved probe reports
 * `serverless: null` rather than `false`. Consumers must treat null as "unknown",
 * not as Express — the `.ps1` path works against both backends, so rendering it
 * while unknown is safe; the Express-only buttons are not.
 *
 * @returns {{ serverless: boolean|null, loading: boolean }}
 *   - serverless: null while unknown (including "probe failed"), true/false once resolved
 *   - loading: true until the first probe answers
 */

/** Backoff between probe attempts, in ms. After these, the state stays unknown. */
const RETRY_DELAYS_MS = [1500, 4000];

/** Probes that came back with a real HTTP answer (cached). Failures are not cached. */
let cachedServerless = null;

export function useServerlessMode() {
  const [serverless, setServerless] = useState(cachedServerless);
  const [loading, setLoading] = useState(cachedServerless === null);

  useEffect(() => {
    if (cachedServerless !== null) {
      setServerless(cachedServerless);
      setLoading(false);
      return;
    }

    let cancelled = false;
    let timer = null;

    const probe = (attempt) => {
      getHealth()
        .then((res) => {
          if (cancelled) return;
          const val = !!res.data?.serverless;
          cachedServerless = val;
          setServerless(val);
          setLoading(false);
        })
        .catch(() => {
          if (cancelled) return;
          if (attempt < RETRY_DELAYS_MS.length) {
            timer = setTimeout(() => probe(attempt + 1), RETRY_DELAYS_MS[attempt]);
            return;
          }
          // Unknown, not "Express", and not cached: the next mount probes again.
          setServerless(null);
          setLoading(false);
        });
    };

    probe(0);

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  return { serverless, loading };
}

/** Reset the cache — used by tests. */
export function _resetServerlessCache() {
  cachedServerless = null;
}
