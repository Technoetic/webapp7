// A small router adapter. The loaded ID must come from this document's bundle.
const valid = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/.test(value);

export function createUpdateGuard({
  build, versionURL, isDirty, isSaving, notify, timeout = 4000,
  host = globalThis.window, clock = Date.now,
}) {
  if (!valid(build) || typeof versionURL !== 'string' || !versionURL.startsWith('/') ||
      !Number.isFinite(timeout) || timeout <= 0 ||
      ![isDirty, isSaving, notify].every(fn => typeof fn === 'function')) {
    throw new TypeError('Invalid update guard configuration');
  }
  const url = new URL(versionURL, host.location.href);
  const local = value => ['https:', 'http:'].includes(value.protocol) &&
    value.origin === host.location.origin && !value.username && !value.password;
  if (!local(url) || url.hash || url.search || url.pathname !== versionURL) {
    throw new TypeError('Use a root-relative version endpoint');
  }
  const key = 'webapp7:transition:' + url.pathname;
  let navigation = 0, background = 0, leaving = false, stopped = false;
  const inflight = new Set();

  // sessionStorage survives document replacement in this tab. Store only IDs
  // and a timestamp. A stale HTML response must not cause a reload loop.
  function marker() {
    const raw = host.sessionStorage.getItem(key);
    if (!raw) return null;
    let last;
    try { last = JSON.parse(raw); } catch { /* Drop our malformed marker. */ }
    if (last && last.to !== build && valid(last.to) && Number.isFinite(last.at) &&
        clock() >= last.at && clock() - last.at < 30000) return last;
    host.sessionStorage.removeItem(key);
    return null;
  }
  try { marker(); } catch { /* Check storage availability again when needed. */ }

  async function latest() {
    const controller = new AbortController();
    inflight.add(controller);
    let timer;
    try {
      const response = await Promise.race([
        (async () => {
          const r = await host.fetch(url.href, {
            cache: 'no-store', redirect: 'error', credentials: 'same-origin', signal: controller.signal,
          });
          if (r.status !== 200 || !/^application\/json(?:\s*;|$)/i.test(r.headers.get('content-type') || '')) {
            return null;
          }
          const data = await r.json();
          return valid(data?.buildId) ? data.buildId : null;
        })(),
        new Promise(resolve => {
          timer = setTimeout(() => { controller.abort(); resolve(null); }, timeout);
        }),
      ]);
      return response;
    } catch {
      return null;
    } finally {
      clearTimeout(timer);
      inflight.delete(controller);
    }
  }

  async function check() {
    if (leaving || stopped) return 'cancelled';
    const ticket = ++background;
    const next = await latest();
    if (ticket !== background || leaving || stopped) return 'cancelled';
    const result = next === null ? 'unavailable' : next === build ? 'current' : 'pending';
    notify(result);
    return result;
  }

  async function navigate(target, { replace = false } = {}) {
    if (typeof target !== 'string' || !target.trim()) throw new TypeError('Expected a navigation URL');
    const destination = new URL(target, host.location.href);
    if (!local(destination)) throw new TypeError('Use a same-origin target');
    if (leaving || stopped) return 'cancelled';
    const ticket = ++navigation;
    ++background;
    const next = await latest();
    if (ticket !== navigation || stopped || leaving) return 'cancelled';
    if (!next) {
      notify('unavailable');
      return 'unavailable';
    }
    if (next === build) return 'client'; // The application's normal guards still apply.
    let clean = false;
    try { clean = isDirty() === false && isSaving() === false; } catch { /* Unknown is unsafe. */ }
    if (!clean) {
      notify('protected');
      return 'protected';
    }
    try {
      if (marker()?.to === next) {
        notify('stale-entry');
        return 'stale-entry';
      }
      host.sessionStorage.setItem(key, JSON.stringify({ to: next, at: clock() }));
    } catch {
      notify('storage-unavailable');
      return 'storage-unavailable';
    }
    // Nothing asynchronous may run between the last state check and navigation.
    leaving = true;
    ++background;
    try {
      const current = new URL(host.location.href);
      if (current.pathname === destination.pathname && current.search === destination.search) {
        // Hash-only URL assignments stay in the old document. Preserve the intended
        // history entry first, then perform a real document reload at that URL.
        if (current.href !== destination.href) {
          const method = replace ? 'replaceState' : 'pushState';
          host.history[method](host.history.state, '', destination.href);
        }
        host.location.reload();
      } else if (replace) host.location.replace(destination.href);
      else host.location.assign(destination.href);
      return 'document';
    } catch {
      leaving = false;
      try { host.sessionStorage.removeItem(key); } catch { /* Keep protection if unavailable. */ }
      notify('unavailable');
      return 'unavailable';
    }
  }

  function visible() {
    if (host.document.visibilityState === 'visible') void check();
  }
  function restore(event) {
    if (event.persisted) {
      leaving = false;
      ++navigation;
    }
    void check();
  }
  function freeze() {
    ++navigation;
    ++background;
    for (const c of inflight) c.abort();
  }
  host.addEventListener('focus', visible);
  host.addEventListener('pageshow', restore);
  host.addEventListener('pagehide', freeze);
  host.document.addEventListener('visibilitychange', visible);
  return {
    check, navigate,
    dispose() {
      stopped = true;
      freeze();
      host.removeEventListener('focus', visible);
      host.removeEventListener('pageshow', restore);
      host.removeEventListener('pagehide', freeze);
      host.document.removeEventListener('visibilitychange', visible);
    },
  };
}
