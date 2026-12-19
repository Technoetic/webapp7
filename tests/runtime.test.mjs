import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto, createHash } from 'node:crypto';
import { createUpdateGuard } from '../cachekit/runtime/update.mjs';
import { localRecord, openRecords } from '../cachekit/runtime/storage.mjs';
import { installCacheWorker } from '../cachekit/runtime/worker.mjs';

function store() {
  const data = new Map();
  return { data, getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value), removeItem: key => data.delete(key) };
}

const origin = 'https://preview.invalid';
const reply = buildId => Response.json({ buildId });
const tick = () => new Promise(resolve => setImmediate(resolve));
function fixture(args = {}) {
  const calls = [], events = [], moves = [];
  const host = Object.assign(new EventTarget(), {
    location: { origin, href: origin + '/a', assign: u => moves.push(['assign', u]),
      replace: u => moves.push(['replace', u]) },
    sessionStorage: store(),
    document: Object.assign(new EventTarget(), { visibilityState: 'visible' }),
    fetch: async (url, opts) => { calls.push([url, opts]); return reply('B'); },
  });
  const options = { host, build: 'A', versionURL: '/version.json', isDirty: () => false,
    isSaving: () => false, notify: value => events.push(value), ...args };
  const guard = createUpdateGuard(options);
  return { options, guard, host, calls, events, moves };
}

test('loaded build is local, checks never force a background reload', async () => {
  const { host, calls, events, moves, guard } = fixture();
  assert.equal(calls.length, 0);
  host.dispatchEvent(new Event('focus'));
  await tick();
  assert.deepEqual(events, ['pending']);
  assert.deepEqual(moves, []);
  assert.equal(calls[0][0], origin + '/version.json');
  assert.equal(calls[0][1].cache, 'no-store');
  assert.equal(calls[0][1].redirect, 'error');
  assert.equal(await guard.navigate('/orders?id=7#detail'), 'document');
  assert.deepEqual(moves, [['assign', origin + '/orders?id=7#detail']]);
  assert.equal(await guard.navigate('/orders'), 'cancelled');
});

test('same build hands control back to router, rollback uses replacement when requested', async () => {
  const { host, moves, guard } = fixture({ build: 'B' });
  assert.equal(await guard.navigate('/current'), 'client');
  host.fetch = async () => reply('A');
  assert.equal(await guard.navigate('/old', { replace: true }), 'document');
  assert.deepEqual(moves, [['replace', origin + '/old']]);
});

test('foreign destinations, credentials and ambiguous version paths never navigate', async () => {
  const { guard, options, calls } = fixture();
  for (const value of ['https://elsewhere.invalid', '//foreign.invalid', null, '']) {
    await assert.rejects(guard.navigate(value), TypeError);
  }
  for (const versionURL of ['a', undefined, '//foreign.invalid', '/a?q=1', '/x/../a']) {
    assert.throws(() => createUpdateGuard({ ...options, versionURL }), TypeError);
  }
  assert.equal(calls.length, 0);
});

test('unknown, dirty and saving states all protect work after the await', async () => {
  for (const name of ['isDirty', 'isSaving']) {
    for (const changed of [() => true, () => undefined, () => { throw new Error(); }]) {
      let fn = () => false;
      const { moves, guard } = fixture({ [name]: () => fn() });
      const pending = guard.navigate('/late');
      fn = changed;
      assert.equal(await pending, 'protected');
      assert.deepEqual(moves, []);
    }
  }
});

test('HTTP errors, bad response shape, network failure and timeout recover on retry', async () => {
  const { host, moves, guard } = fixture({ timeout: 25 });
  for (const request of [
    () => new Response('{}', { status: 503 }), () => new Response('{"buildId":"B"}'),
    () => Response.json({ buildId: null }), () => Response.json({ buildId: 'bad build' }),
    () => new Response('{', { headers: { 'content-type': 'application/json' } }),
    () => { throw new Error('offline'); }, () => new Promise(() => {}),
  ]) {
    host.fetch = request;
    assert.equal(await guard.navigate('/orders'), 'unavailable');
  }
  assert.equal(moves.length, 0);
  host.fetch = async () => reply('B');
  assert.equal(await guard.navigate('/orders'), 'document');
});

test('late navigation result cannot override a newer navigation', async () => {
  const { host, moves, guard } = fixture();
  let finish;
  host.fetch = () => new Promise(resolve => { finish = resolve; });
  const slow = guard.navigate('/slow');
  host.fetch = () => reply('B');
  assert.equal(await guard.navigate('/fast'), 'document');
  finish(reply('C'));
  assert.equal(await slow, 'cancelled');
  assert.deepEqual(moves, [['assign', origin + '/fast']]);
});

test('pagehide cancels work, restored document checks freshness, dispose unbinds events', async () => {
  const { host, events, moves, guard } = fixture();
  const pending = guard.navigate('/orders');
  host.dispatchEvent(new Event('pagehide'));
  assert.equal(await pending, 'cancelled');
  host.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }));
  await tick();
  assert.deepEqual(events, ['pending']);
  guard.dispose();
  host.dispatchEvent(new Event('focus'));
  host.document.dispatchEvent(new Event('visibilitychange'));
  await tick();
  assert.equal(await guard.check(), 'cancelled');
  assert.deepEqual(events, ['pending']);
  assert.equal(moves.length, 0);
});

test('a stale document stops a repeat transition, then permits a later retry', async () => {
  let now = 0;
  const { guard, moves, options } = fixture({ clock: () => now });
  assert.equal(await guard.navigate('/orders'), 'document');
  guard.dispose();
  const stale = createUpdateGuard(options);
  assert.equal(await stale.navigate('/orders'), 'stale-entry');
  assert.equal(moves.length, 1);
  now += 31000;
  assert.equal(await stale.navigate('/orders'), 'document');
  assert.equal(moves.length, 2);
  stale.dispose();
  createUpdateGuard({ ...options, build: 'B' }).dispose();
  assert.equal(options.host.sessionStorage.data.size, 0);
});

test('blocked session storage and rejected navigation keep the existing document', async () => {
  const { guard, host, moves } = fixture();
  host.sessionStorage.setItem = () => { throw new Error('disabled'); };
  assert.equal(await guard.navigate('/orders'), 'storage-unavailable');
  host.sessionStorage = store();
  host.location.assign = () => { throw new Error('denied'); };
  assert.equal(await guard.navigate('/orders'), 'unavailable');
  assert.equal(host.sessionStorage.data.size, 0);
  assert.deepEqual(moves, []);
});

function records() {
  const storage = store();
  const locks = { request: (_, callback) => callback() };
  return { storage, locks, app: 'demo', key: 'prefs', version: 1, account: 'A', active: () => 'A',
    initial: { label: 'original' } };
}

test('local migrations run in order under a scoped lock, never reverse on rollback', async () => {
  const base = records();
  await localRecord(base);
  const value = await localRecord({ ...base, version: 3, migrations: {
    2: row => ({ ...row, extra: 2 }), 3: row => ({ ...row, extra: row.extra + 1 }),
  } });
  assert.deepEqual(value, { label: 'original', extra: 3 });
  const saved = [...base.storage.data];
  await assert.rejects(localRecord(base), /Newer data/);
  assert.deepEqual([...base.storage.data], saved);
});

test('failed migrations and account changes never overwrite the prior value', async () => {
  const base = records();
  await localRecord(base);
  const old = [...base.storage.data];
  for (const step of [async () => 2, () => undefined, () => { throw new Error(); }, undefined]) {
    await assert.rejects(localRecord({ ...base, version: 2, migrations: { 2: step } }));
  }
  let account = 'A';
  await assert.rejects(localRecord({ ...base, active: () => account, change: () => { account = 'B'; return {}; } }));
  await assert.rejects(localRecord({ ...base, locks: null }));
  assert.deepEqual([...base.storage.data], old);
  await localRecord({ ...base, account: 'B', active: () => account });
  assert.equal(base.storage.data.size, 2);
});

function database(options = {}) {
  const calls = [];
  const request = { transaction: { abort: () => calls.push('abort') },
    result: { close: () => calls.push('close') } };
  const factory = { open: () => request };
  const ready = openRecords({ ...records(), version: 2, factory, stale: () => calls.push('stale'),
    migrations: { 1: () => calls.push('create'), 2: () => calls.push('upgrade') }, ...options });
  return { ready, request, calls };
}

test('IndexedDB upgrades are ordered and stale connections close on version changes', async () => {
  const { ready, request, calls } = database();
  request.onupgradeneeded({ oldVersion: 0 });
  request.onsuccess();
  (await ready).onversionchange();
  assert.deepEqual(calls, ['create', 'upgrade', 'close', 'stale']);
});

test('IndexedDB blocked and asynchronous upgrades abort safely', async () => {
  const blocked = database();
  blocked.request.onblocked();
  blocked.request.onupgradeneeded({ oldVersion: 1 });
  await assert.rejects(blocked.ready, /blocking/);
  assert.deepEqual(blocked.calls, ['abort']);
  const asyncStep = database({ migrations: { 2: async () => {} } });
  asyncStep.request.onupgradeneeded({ oldVersion: 1 });
  await assert.rejects(asyncStep.ready, /Synchronous/);
  assert.deepEqual(asyncStep.calls, ['abort']);
});

const digest = createHash('sha256').update('bundle').digest('hex');
const publicPolicy = 'public, max-age=3600, immutable';

function worker(body = 'bundle', policy = publicPolicy) {
  const handlers = {}, requests = [];
  const cache = new Map([['webapp7:public:demo:A', new Map()], ['webapp7:public:other:A', new Map()],
    ['private', new Map()]]);
  const scope = {
    location: { origin }, crypto: webcrypto,
    caches: {
      keys: async () => [...cache.keys()], delete: async key => cache.delete(key), has: async key => cache.has(key),
      async open(name) {
        if (!cache.has(name)) cache.set(name, new Map());
        const files = cache.get(name);
        return { match: async r => files.get(r.url)?.clone(), put: async (url, r) => files.set(url, r) };
      },
    },
    fetch: async (url, opts) => {
      requests.push([url, opts]);
      return new Response(body, { headers: { 'cache-control': policy, 'content-type': 'text/javascript' } });
    },
    addEventListener: (event, handler) => { handlers[event] = handler; },
  };
  installCacheWorker(scope, { build: 'B', cachePrefix: 'demo',
    assets: { '/B/app.mjs': digest }, screens: ['/orders'] });
  function fire(event, request) {
    let result;
    const capture = promise => { result = promise; };
    handlers[event]({ request, waitUntil: capture, respondWith: capture });
    return result;
  }
  return { fire, cache, requests, scope };
}

test('worker installs only matching public assets and waits for activation before cleanup', async () => {
  const { fire, cache, requests } = worker();
  await fire('install');
  assert.equal(requests[0][1].credentials, 'omit');
  assert.equal(requests[0][1].redirect, 'error');
  assert.equal(cache.has('webapp7:public:demo:A'), true);
  await fire('activate');
  assert.deepEqual([...cache.keys()], ['webapp7:public:other:A', 'private', 'webapp7:public:demo:B']);
  const response = await fire('fetch', new Request(origin + '/B/app.mjs'));
  assert.equal(await response.text(), 'bundle');
  assert.equal(requests.length, 1);
});

test('failed worker installation discards a partial cache, preserving the active version', async () => {
  for (const [bytes, policy] of [['wrong', publicPolicy], ['bundle', 'private, no-store'],
    ['bundle', publicPolicy + ', no-cache'], ['bundle', 'public, immutable, max-age=0']]) {
    const { fire, cache } = worker(bytes, policy);
    await assert.rejects(fire('install'));
    assert.equal(cache.has('webapp7:public:demo:B'), false);
    assert.equal(cache.has('webapp7:public:demo:A'), true);
  }
});

test('version, API, new assets, ranges, auth, and writes bypass worker cache', () => {
  const { fire } = worker();
  const asset = origin + '/B/app.mjs';
  for (const request of [new Request(origin + '/version.json'), new Request(origin + '/api/status'),
    new Request(origin + '/C/app.mjs'), new Request(asset + '?q=1'), new Request(asset, { method: 'POST' }),
    new Request(asset, { headers: { range: 'bytes=0-9' } }),
    new Request(asset, { headers: { authorization: 'mock' } })]) {
    assert.equal(fire('fetch', request), undefined);
  }
});

test('offline response is limited to known screens and preserves real HTTP errors', async () => {
  const { scope, fire } = worker();
  const request = { url: origin + '/orders', mode: 'navigate', method: 'GET', headers: new Headers() };
  scope.fetch = async () => new Response('missing', { status: 404 });
  assert.equal((await fire('fetch', request)).status, 404);
  scope.fetch = async () => { throw new Error('offline'); };
  const offline = await fire('fetch', request);
  assert.equal(offline.status, 503);
  assert.equal(offline.headers.get('cache-control'), 'no-store');
  assert.equal(fire('fetch', { ...request, url: origin + '/unknown' }), undefined);
});

test('Map, sparse arrays and nested lossy values cannot replace the old record', async () => {
  const base = records();
  await localRecord(base);
  const saved = [...base.storage.data];
  for (const value of [new Map([['draft', 'unsaved']]), new Array(2), { draft: undefined },
    { values: [NaN] }, new Date(), { value: -0 }, { [Symbol('hidden')]: true }]) {
    await assert.rejects(localRecord({ ...base, version: 2, migrations: { 2: () => value } }), /Lossless/);
    assert.deepEqual([...base.storage.data], saved);
  }
});

test('hash-only transitions perform a real reload and retain the intended fragment', async () => {
  const { guard, host, moves } = fixture();
  host.history = { state: {}, pushState: (_, __, value) => { host.location.href = value; } };
  host.location.reload = () => moves.push(['reload', host.location.href]);
  assert.equal(await guard.navigate('#part'), 'document');
  assert.deepEqual(moves, [['reload', origin + '/a#part']]);
});
