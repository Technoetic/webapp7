import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto, createHash } from 'node:crypto';
import { localRecord, openRecords } from '../cachekit/runtime/storage.mjs';
import { installCacheWorker } from '../cachekit/runtime/worker.mjs';

const origin = 'https://preview.invalid';
const pause = ms => new Promise(done => setTimeout(done, ms));

function store() {
  const data = new Map();
  return { data, getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value), removeItem: key => data.delete(key) };
}

// The module reads the build from its page when it is loaded, so every test loads it again.
let loads = 0;
async function tab(answer) {
  const page = Object.assign(new EventTarget(), {
    visibilityState: 'visible', querySelector: () => ({ content: 'A' }),
  });
  const view = new EventTarget();
  const asked = [], said = [];
  Object.assign(globalThis, {
    document: page, addEventListener: view.addEventListener.bind(view), location: { reload: () => said.push('reload') },
    fetch: async (url, options) => { asked.push([url, options.cache, options.signal instanceof AbortSignal]); return tabs.answer(); },
  });
  const tabs = { page, view, asked, said, answer, api: { saving: 0 } };
  const { Update } = await import('../cachekit/runtime/update.mjs?load=' + ++loads);
  tabs.update = new Update(tabs.api, () => said.push('ready'));
  return tabs;
}
const runs = buildId => () => Response.json({ buildId });

test('another build is due, newer or older, and the same build is not', async () => {
  const t = await tab(runs('A'));
  assert.equal(await t.update.due(), false);
  assert.deepEqual(t.said, []);
  t.answer = runs('B');
  assert.equal(await t.update.due(), true);
  assert.deepEqual(t.asked.at(-1), ['/version.json', 'no-store', true]); // true: the question has a time limit
  assert.deepEqual(t.said, ['ready']);
  t.answer = runs('0'); // a rollback: other IDs do not have to be higher
  assert.equal(await t.update.due(), true);
  t.answer = runs('A'); // the server went back before anybody moved
  assert.equal(await t.update.due(), false);
});

test('nothing is due while a save is on its way', async () => {
  const t = await tab(runs('B'));
  t.api.saving = 1;
  assert.equal(await t.update.due(), false);
  t.api.saving = 0;
  assert.equal(await t.update.due(), true);
});

test('errors and answers without an ID change nothing, and the next good answer counts', async () => {
  const t = await tab(runs('A'));
  for (const answer of [() => Response.json({ buildId: 'B' }, { status: 503 }), () => new Response('<html>'), () => Response.json({}),
    () => Response.json({ buildId: '' }), () => { throw new TypeError('offline'); }]) {
    t.answer = answer;
    assert.equal(await t.update.due(), false);
  }
  assert.deepEqual(t.said, []);
  t.answer = runs('B');
  assert.equal(await t.update.due(), true);
});

test('a late answer is not waited for, and counts at the next change', async () => {
  const t = await tab(async () => { await pause(600); return Response.json({ buildId: 'B' }); });
  const start = Date.now();
  assert.equal(await t.update.due(), false);
  const waited = Date.now() - start;
  assert.ok(waited >= 250 && waited < 550, 'waited ' + waited + ' ms');
  await pause(500);
  t.answer = () => new Promise(() => {});
  assert.equal(await t.update.due(), true);
});

test('coming back to the tab asks and tells, but never reloads', async () => {
  const t = await tab(runs('B'));
  assert.equal(t.asked.length, 0);
  t.page.visibilityState = 'hidden';
  t.page.dispatchEvent(new Event('visibilitychange'));
  assert.equal(t.asked.length, 0);
  t.page.visibilityState = 'visible';
  t.page.dispatchEvent(new Event('visibilitychange'));
  t.view.dispatchEvent(new Event('pageshow'));
  await pause(20);
  assert.equal(t.asked.length, 2);
  assert.deepEqual(t.said, ['ready', 'ready']);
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
  for (const [step, reason] of [[async () => 2, /Synchronous/], [() => undefined, /Synchronous/], [() => { throw new Error('own'); }, /own/],
    [undefined, /Migration missing/]]) {
    await assert.rejects(localRecord({ ...base, version: 2, migrations: { 2: step } }), reason);
  }
  let account = 'A';
  await assert.rejects(localRecord({ ...base, active: () => account, change: () => { account = 'B'; return {}; } }));
  await assert.rejects(localRecord({ ...base, locks: null }));
  assert.deepEqual([...base.storage.data], old);
  await localRecord({ ...base, account: 'B', active: () => account });
  assert.equal(base.storage.data.size, 2);
});

test('the first value can come from `change` alone', async () => {
  const { initial, ...base } = records();
  await assert.rejects(localRecord(base), /Lossless/);
  assert.equal(base.storage.data.size, 0);
  assert.deepEqual(await localRecord({ ...base, change: (old = {}) => ({ ...old, theme: 'dark' }) }), { theme: 'dark' });
  assert.deepEqual(await localRecord(base), { theme: 'dark' });
});

test('the first value is a copy, so one account never finds what another one added', async () => {
  const base = { ...records(), initial: { recent: [] } };
  const add = row => { row.recent.push('an order of A'); return row; };
  assert.deepEqual(await localRecord({ ...base, change: add }), { recent: ['an order of A'] });
  await assert.rejects(localRecord({ ...base, key: 'other', change: row => { add(row); throw new Error('own'); } }), /own/);
  assert.deepEqual(await localRecord({ ...base, account: 'B', active: () => 'B' }), { recent: [] });
  assert.deepEqual(await localRecord({ ...base, key: 'other' }), { recent: [] });
  const saved = [...base.storage.data];
  for (const initial of [new Date(), { get note() { return 'read each time'; } }]) { // A copy would hide what is lost.
    await assert.rejects(localRecord({ ...base, key: 'third', initial }), /Lossless/);
  }
  assert.deepEqual([...base.storage.data], saved);
});

test('a change by another tab in the meantime is not overwritten', async () => {
  const base = records();
  await localRecord(base);
  const [name] = base.storage.data.keys();
  const theirs = JSON.stringify({ version: 1, value: { label: 'from another tab' } });
  await assert.rejects(localRecord({ ...base, change: row => { base.storage.setItem(name, theirs); return { ...row, label: 'mine' }; } }), /State changed/);
  assert.equal(base.storage.getItem(name), theirs);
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

test('a database is closed again when the account has changed while it was opened', async () => {
  let account = 'A';
  const { ready, request, calls } = database({ active: () => account });
  account = 'B';
  request.onsuccess();
  await assert.rejects(ready, /Inactive account/);
  assert.deepEqual(calls, ['close']);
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
  scope.skipWaiting = () => { throw new Error('A new worker has to wait'); };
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

test('a failed second installation keeps the files of the first one', async () => {
  const { fire, cache } = worker('wrong');
  cache.set('webapp7:public:demo:B', new Map([['kept', 1]]));
  await assert.rejects(fire('install'));
  assert.deepEqual([...cache.get('webapp7:public:demo:B').keys()], ['kept']);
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
