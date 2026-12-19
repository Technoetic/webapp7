// Import from a stable, revalidated module worker URL. Do not force activation.
// Only pass public, immutable resources from a trusted build manifest.
export function installCacheWorker(scope, { build, cachePrefix, assets, screens = [] }) {
  if (![build, cachePrefix].every(s => typeof s === 'string' && /^[\w.-]{1,96}$/.test(s))) {
    throw new TypeError('Invalid cache namespace');
  }
  const base = 'webapp7:public:' + cachePrefix + ':';
  const name = base + build;
  const origin = scope.location.origin;
  const allowed = new Map();
  for (const [path, digest] of Object.entries(assets)) {
    const url = new URL(path, origin);
    if (url.origin !== origin || url.pathname !== path || !/\.(?:m?js|css)$/.test(path) ||
        !/^[a-f0-9]{64}$/.test(digest)) throw new TypeError('Invalid public asset');
    allowed.set(url.href, digest);
  }
  if (!allowed.size) throw new TypeError('Missing public asset list');
  const routes = new Set(screens);
  async function storePublicAssets() {
    const cache = await scope.caches.open(name);
    for (const [url, expected] of allowed) {
      const response = await scope.fetch(url, { credentials: 'omit', redirect: 'error', cache: 'no-store' });
      const cc = (response.headers.get('cache-control') || '').toLowerCase().split(',').map(x => x.trim());
      const lifetimes = cc.filter(x => x.startsWith('max-age='));
      if (response.status !== 200 || !cc.includes('public') || !cc.includes('immutable') ||
          lifetimes.length !== 1 || !/^max-age=0*[1-9][0-9]*$/.test(lifetimes[0]) ||
          cc.some(x => /^(?:private|no-store|no-cache)\b/.test(x))) {
        throw new Error('Public immutable response required');
      }
      const bytes = await response.clone().arrayBuffer();
      const hash = await scope.crypto.subtle.digest('SHA-256', bytes);
      const digest = Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, '0')).join('');
      if (digest !== expected) throw new Error('Unexpected public asset bytes');
      await cache.put(url, response);
    }
  }
  scope.addEventListener('install', event => event.waitUntil((async () => {
    const existed = await scope.caches.has(name);
    try {
      await storePublicAssets();
    } catch (error) {
      if (!existed) await scope.caches.delete(name);
      throw error;
    }
  })()));
  scope.addEventListener('activate', event => {
    // The normal waiting phase keeps the old cache available to old clients.
    event.waitUntil(scope.caches.keys().then(names => Promise.all(
      names.filter(k => k.startsWith(base) && k !== name).map(k => scope.caches.delete(k)),
    )));
  });
  scope.addEventListener('fetch', event => {
    const r = event.request;
    if (r.method !== 'GET' || r.headers.has('authorization') || r.headers.has('range')) return;
    const url = new URL(r.url);
    if (url.origin !== origin) return;
    if (allowed.has(r.url)) {
      event.respondWith(scope.caches.open(name).then(async cache =>
        (await cache.match(r)) || scope.fetch(r)));
    } else if (r.mode === 'navigate' && routes.has(url.pathname + url.search)) {
      // Preserve HTTP errors. A generic shell is safe only on transport failure.
      event.respondWith(scope.fetch(r).catch(() => new Response(
        '<!doctype html><meta charset="utf-8"><title>Offline</title><p>Offline. Reconnect to resume.</p>',
        { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } },
      )));
    }
    // New assets, version checks and APIs always follow the network path.
  });
}
