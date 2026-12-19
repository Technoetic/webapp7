// Aside REPL program. The CLI supplies only a local origin and non-secret test markers.
const cfg = __CONFIG__;
const passed = [];
const tabs = [];
let step = 'loaded_a';
let failed = null;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const mark = () => passed.push(step);
const ensure = value => { if (!value) throw new Error(step); };

async function open(path) {
  const tab = await openTab('about:blank');
  tabs.push(tab);
  await tab.goto(cfg.base + path);
  return tab;
}
async function until(probe) {
  for (let i = 0; i < 70; i++) {
    try {
      const value = await probe();
      if (value) return value;
    } catch { /* The document can be replaced between probes. */ }
    await delay(110);
  }
  throw new Error(step);
}
async function switchTo(tab, phase) {
  const ok = await tab.evaluate(async args => {
    const r = await fetch(args.path, { method: 'POST', body: args.phase, cache: 'no-store' });
    return r.status === 204;
  }, { path: cfg.phase, phase });
  ensure(ok);
}
async function info(tab) {
  return tab.evaluate(() => {
    const { webappBuild, webappApi, webappState, webappLocal, webappIndexed } = document.documentElement.dataset;
    return {
      url: location.href, build: webappBuild, api: webappApi, state: webappState,
      storage: { localStorage: webappLocal, indexedDB: webappIndexed },
      id: document.querySelector('meta[name="webapp-build"]')?.content,
      start: performance.timeOrigin, retained: Boolean(window.__webapp7OldDocument),
      styles: [...document.querySelectorAll('link[rel~="stylesheet"]')].every(el => !!el.sheet),
      css: getComputedStyle(document.documentElement).getPropertyValue('--release').replace(/["'\s]/g, ''),
      draft: document.querySelector('[data-webapp-draft]')?.value === 'local-test-draft',
    };
  });
}
async function ready(tab, build, path, prior) {
  const api = build === cfg.a ? cfg.apiA : cfg.apiB;
  return until(async () => {
    const data = await info(tab);
    return data.url === cfg.base + path && data.id === build && data.build === build &&
      data.styles && (!cfg.demo || data.css === build) && (!api || data.api === api) &&
      (!prior || (prior.start !== data.start && !data.retained)) && data;
  });
}
async function click(tab) {
  await tab.evaluate(() => {
    window.__webapp7OldDocument = true;
    document.querySelector('[data-webapp-next]').click();
  });
}
async function edit(tab, dirty) {
  await tab.evaluate(value => {
    const el = document.querySelector('[data-webapp-draft]');
    el.value = value ? 'local-test-draft' : '';
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }, dirty);
}
async function protectedState(tab, state, draft, prior) {
  await until(async () => {
    const data = await info(tab);
    return data.start === prior.start && data.url === prior.url && data.retained &&
      data.build === prior.build && data.state === state && data.draft === draft;
  });
}
async function workerState(tab) {
  return tab.evaluate(async opts => {
    const r = await navigator.serviceWorker.getRegistration();
    return {
      active: navigator.serviceWorker.controller?.scriptURL === opts.url && r?.active?.scriptURL === opts.url,
      waiting: r?.waiting?.scriptURL === opts.url,
      caches: (await caches.keys()).filter(k => k.startsWith(opts.prefix)),
    };
  }, { url: cfg.base + cfg.worker, prefix: 'webapp7:public:' + cfg.prefix + ':' });
}

const cache = name => 'webapp7:public:' + cfg.prefix + ':' + name;

async function retireAndOpen(build, path, retired) {
  // Allow natural activation by retiring all documents of this origin.
  while (tabs.length) {
    await closeTab(tabs[tabs.length - 1]);
    tabs.pop();
  }
  const tab = await open(path);
  const data = await ready(tab, build, path);
  await until(async () => {
    const s = await workerState(tab);
    return s.active && !s.waiting && s.caches.includes(cache(build)) && !s.caches.includes(cache(retired));
  });
  return [tab, data];
}

try {
  let clean = await open(cfg.entry);
  let a = await ready(clean, cfg.a, cfg.entry);
  if (!cfg.worker) ensure(await clean.evaluate(async () => !(await navigator.serviceWorker?.getRegistration())));
  mark();
  if (cfg.worker) {
    step = 'worker_controls';
    await until(async () => (await workerState(clean)).caches.includes(cache(cfg.a)));
    // An initial installation normally does not claim an existing document.
    await clean.goto(cfg.base + cfg.entry);
    a = await ready(clean, cfg.a, cfg.entry);
    await until(async () => (await workerState(clean)).active);
    mark();
  }
  let dirty, draftA;
  if (cfg.draft) {
    step = 'draft_protected';
    dirty = await open(cfg.entry);
    draftA = await ready(dirty, cfg.a, cfg.entry);
    await edit(dirty, true);
  }
  step = 'version_failure';
  await switchTo(clean, 'F');
  await click(clean);
  await protectedState(clean, 'unavailable', false, a);
  mark();
  if (cfg.draft) {
    step = 'saving_protected';
    await switchTo(clean, 'B');
    await clean.evaluate(() => document.querySelector('[data-webapp-save-toggle]').click());
    await click(clean);
    await protectedState(clean, 'protected', false, a);
    await clean.evaluate(() => document.querySelector('[data-webapp-save-toggle]').click());
    mark();
    step = 'late_edit_protected';
    await switchTo(clean, 'L');
    await clean.evaluate(() => {
      document.documentElement.dataset.webappState = '';
      window.__webapp7OldDocument = true;
      document.querySelector('[data-webapp-next]').click();
      const el = document.querySelector('[data-webapp-draft]');
      el.value = 'local-test-draft';
      el.dispatchEvent(new Event('input', { bubbles: true }));
    });
    await protectedState(clean, 'protected', true, a);
    await edit(clean, false);
    mark();
  }
  step = 'open_tab_b';
  await switchTo(clean, 'B');
  if (cfg.draft) {
    step = 'draft_protected';
    await click(dirty);
    await protectedState(dirty, 'protected', true, draftA);
    mark();
  }
  step = 'open_tab_b';
  await click(clean);
  let b = await ready(clean, cfg.b, cfg.target, a);
  mark();
  if (cfg.storage.length) {
    step = 'storage_migrated';
    ensure(cfg.storage.every(k => a.storage[k] === 'seeded' && b.storage[k] === 'migrated'));
    mark();
  }
  step = 'new_tab_b';
  const fresh = await open(cfg.entry);
  await ready(fresh, cfg.b, cfg.entry);
  if (!cfg.worker) ensure(await fresh.evaluate(async () => !(await navigator.serviceWorker?.getRegistration())));
  mark();
  if (cfg.worker) {
    step = 'worker_waits';
    await until(async () => {
      const s = await workerState(clean);
      return s.active && s.waiting && s.caches.includes(cache(cfg.a)) && s.caches.includes(cache(cfg.b));
    });
    mark();
  }
  step = 'old_asset_available';
  ensure(await (dirty || clean).evaluate(async args => {
    const r = await fetch(args.path);
    if (!r.ok) return false;
    const digest = await crypto.subtle.digest('SHA-256', await r.arrayBuffer());
    return Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, '0')).join('') === args.digest;
  }, { path: cfg.oldAsset, digest: cfg.oldDigest }));
  mark();
  if (dirty) {
    step = 'draft_released';
    await protectedState(dirty, 'protected', true, draftA);
    await edit(dirty, false);
    await click(dirty);
    await ready(dirty, cfg.b, cfg.target, draftA);
    mark();
  }
  if (cfg.worker) {
    step = 'worker_cleanup';
    [clean, b] = await retireAndOpen(cfg.b, cfg.target, cfg.a);
    mark();
  }
  step = 'rollback_a';
  await switchTo(clean, 'A');
  await click(clean);
  let restored = await ready(clean, cfg.a, cfg.entry, b);
  mark();
  if (cfg.storage.length) {
    step = 'downgrade_protected';
    ensure(cfg.storage.every(k => restored.storage[k] === 'preserved'));
    mark();
  }
  if (cfg.worker) {
    step = 'worker_rollback';
    await until(async () => {
      const s = await workerState(clean);
      return s.waiting && s.caches.includes(cache(cfg.a)) && s.caches.includes(cache(cfg.b));
    });
    [clean, restored] = await retireAndOpen(cfg.a, cfg.entry, cfg.b);
    mark();
  }
  step = 'loop_stopped';
  await switchTo(clean, 'S');
  await click(clean);
  const sticky = await ready(clean, cfg.a, cfg.target, restored);
  await click(clean);
  await protectedState(clean, 'stale-entry', false, sticky);
  mark();
  await switchTo(clean, 'A');
} catch {
  failed = step;
} finally {
  // Only the temporary replay origin is in scope. Never clear a browser profile.
  for (const tab of [...tabs].reverse()) {
    try {
      const cleaned = await tab.evaluate(async opts => {
        if (location.origin !== opts.base) return false;
        if (opts.worker) {
          const reg = await navigator.serviceWorker.getRegistration();
          if (reg && [reg.active, reg.waiting, reg.installing].some(w => w?.scriptURL === opts.base + opts.worker)) {
            await reg.unregister();
          }
          for (const build of [opts.a, opts.b]) await caches.delete('webapp7:public:' + opts.prefix + ':' + build);
        }
        if (opts.demo) {
          localStorage.removeItem('webapp7:demo:demo:record:settings');
          indexedDB.deleteDatabase('webapp7:demo:demo:records');
        }
        return true;
      }, cfg);
      if (cleaned) break;
    } catch { /* Browser may already be closing. */ }
  }
  for (const tab of tabs) {
    try { await closeTab(tab); } catch { /* Session exit retires opened tabs. */ }
  }
}
console.log(JSON.stringify({ webapp7: cfg.nonce, passed, failed }));
