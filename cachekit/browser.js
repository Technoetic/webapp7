// The deployment as a browser meets it. rehearsal.py fills in the settings and runs this program in Aside,
// or with webdriver.mjs in another browser. Both offer openTab, closeTab, tab.goto and tab.evaluate.
const cfg = __CONFIG__;
const { entry, target } = cfg;
const TEXT = 'typed in the rehearsal';
const passed = [];
const skipped = [];
const milliseconds = {};
const tabs = [];
const own = {}; // address: the lines of text that only this screen shows
let step = 'opens';
let failed = null;
let because = null;
let main, writer, saver;

const pause = ms => new Promise(done => setTimeout(done, ms));
const ensure = (value, problem) => { if (!value) throw new Error(problem); };

// The name of a check is the reason in the report when something in it goes wrong. `because` says what it was.
async function check(name, run) {
  step = name;
  (await run() === 'not covered' ? skipped : passed).push(name);
}

// Asks until there is an answer. A page can be replaced while it is asked.
async function until(probe, problem, limit = 8000) {
  const start = Date.now();
  let last = '';
  do {
    try {
      const value = await probe();
      if (value) return value;
      last = '';
    } catch (error) { // The page is being replaced.
      last = ' (' + String(error?.message ?? error).split('\n')[0].slice(0, 90) + ')';
    }
    await pause(40);
  } while (Date.now() - start < limit);
  throw new Error(problem + last);
}

async function open(path) {
  const tab = await openTab('about:blank');
  tabs.push(tab);
  await tab.goto(cfg.base + path);
  return tab;
}

// Tells the local server what to answer from now on. Returns all requests so far, and how many are open.
const stage = (tab, state = {}) => until(() => tab.evaluate(async ([path, body]) => {
  const answer = await fetch(path, { method: 'POST', body, signal: AbortSignal.timeout(3000) });
  if (!answer.ok) throw new Error('status ' + answer.status);
  return answer.json();
}, [cfg.control, JSON.stringify(state)]), 'the page does not reach the local server');

const look = tab => tab.evaluate(({ a, b, onlyA, onlyB }) => {
  const files = [...document.querySelectorAll('script[src], link[href]')].map(e => new URL(e.src || e.href).pathname);
  const [fromA, fromB] = [onlyA, onlyB].map(names => files.some(file => names.includes(file)));
  return {
    address: location.pathname + location.search,
    build: document.querySelector('meta[name="webapp-build"]')?.content ?? (fromA === fromB ? null : fromA ? a : b),
    document: window.webapp7Rehearsal ??= Math.random(), // Not performance.timeOrigin: in Safari it changes while a page is open.
    loaded: document.readyState === 'complete' && [...document.querySelectorAll('link[rel~="stylesheet"]')].every(l => l.sheet),
    lines: document.body.innerText.split('\n').map(line => line.trim()).filter(Boolean),
  };
}, cfg);

const shows = (tab, build, path) => until(async () => {
  const now = await look(tab);
  return now.loaded && now.build === build && now.address === path;
}, 'build ' + build + ' does not appear at ' + path);

// The text of a screen, once nothing is being loaded and the text has not changed for a while.
async function settled(tab) {
  const start = Date.now();
  let last = null;
  let since = start;
  return until(async () => {
    const [{ lines }, { open: waiting }] = [await look(tab), await stage(tab)];
    if (lines.join('\n') !== last || waiting) [last, since] = [lines.join('\n'), Date.now()];
    return (Date.now() - since > 400 || Date.now() - start > 4000) && lines;
  }, 'the screen does not come to rest');
}

// Clicks the first of these addresses that the screen links to. Returns the time of the click.
async function click(tab, ...paths) {
  const addresses = paths.map(path => cfg.base + path);
  await until(() => tab.evaluate(list => [...document.links].some(link => list.includes(link.href)), addresses), 'no link to ' + paths.join(' or '));
  const start = Date.now();
  try {
    await tab.evaluate(list => {
      window.confirm = () => false; // the answer to "leave this screen?" is "stay"
      const wanted = list.find(address => [...document.links].some(link => link.href === address));
      [...document.links].find(link => link.href === wanted).click();
    }, addresses);
  } catch { /* The page was replaced at once. */ }
  return start;
}

// Clicks and waits until the screen is there: the address, and half of the lines that only this screen has.
// Drivers of Chrome and Edge answer only after a change of the screen is complete, so the time is compared at the end.
async function go(tab, path, limit = 8000) {
  const problem = 'the screen at ' + path + ' does not appear within ' + limit + ' ms';
  const start = await click(tab, path);
  await until(async () => {
    const now = await look(tab);
    return now.address === path && own[path].filter(line => now.lines.includes(line)).length >= own[path].length / 2;
  }, problem, limit);
  const took = Date.now() - start;
  ensure(took <= limit, problem);
  return took;
}

// Changes the screen while the version file does not answer as usual.
async function goDuring(version, path, name, extra) {
  const before = (await stage(main, { version })).log.length;
  milliseconds[name] = await go(main, path, milliseconds.usual + extra);
  const { log } = await stage(main);
  return log.slice(before).some(request => request.kind === 'version') || 'not covered';
}

// Types like a person would, in a way that frameworks notice as well.
async function type(tab) {
  await settled(tab);
  await until(() => tab.evaluate(([selector, text]) => {
    const field = document.querySelector(selector);
    if (!field) return false;
    const value = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), 'value');
    if (value) value.set.call(field, text);
    else field.textContent = text;
    for (const name of ['input', 'change']) field.dispatchEvent(new Event(name, { bubbles: true }));
    return true;
  }, [cfg.draft.field, TEXT]), 'no field ' + cfg.draft.field);
}
const typed = tab => tab.evaluate(([selector, text]) => {
  const field = document.querySelector(selector);
  return Boolean(field) && (field.value ?? field.textContent) === text;
}, [cfg.draft.field, TEXT]);

const stored = (tab, state) => until(() => tab.evaluate(([kinds, wanted]) => {
  const { webappLocal, webappIndexed } = document.documentElement.dataset;
  const found = { localStorage: webappLocal, indexedDB: webappIndexed };
  return kinds.every(kind => found[kind] === wanted);
}, [cfg.storage, state]), 'the stored data is not ' + state);

// Removes what the kit itself stores at the temporary address. The rest of the browser profile is not touched.
const forget = tab => tab.evaluate(async ({ base, worker, names, demo }) => {
  if (location.origin !== base) return false;
  for (const registration of worker ? await navigator.serviceWorker.getRegistrations() : []) await registration.unregister();
  for (const name of names) await caches.delete(name);
  if (demo) {
    localStorage.removeItem('webapp7:demo:demo:record:settings');
    const request = indexedDB.deleteDatabase('webapp7:demo:demo:records');
    await new Promise(done => { request.onsuccess = request.onerror = request.onblocked = done; });
  }
  return true;
}, { base: cfg.base, worker: cfg.worker, names: cfg.worker ? [cache(cfg.a), cache(cfg.b)] : [], demo: cfg.demo });

const cache = build => 'webapp7:public:' + cfg.prefix + ':' + build;
const worker = tab => tab.evaluate(async ({ url, prefix }) => {
  const registration = await navigator.serviceWorker.getRegistration();
  return {
    active: navigator.serviceWorker.controller?.scriptURL === url && registration?.active?.scriptURL === url,
    waiting: registration?.waiting?.scriptURL === url,
    caches: (await caches.keys()).filter(name => name.startsWith(prefix)),
  };
}, { url: cfg.base + cfg.worker, prefix: cache('') });

// A waiting worker takes over when all pages of the old one are closed. On a busy computer the browser may
// notice that too late, and then the new page still belongs to the old worker: close it and open it again.
async function reopen(build, path, old) {
  for (let visit = 1; ; visit++) {
    const fresh = await openTab('about:blank');
    for (const tab of tabs.splice(0)) await closeTab(tab);
    tabs.push(fresh);
    await pause(300 * visit);
    await fresh.goto(cfg.base + path);
    await shows(fresh, build, path);
    try {
      await until(async () => {
        const now = await worker(fresh);
        return now.active && !now.waiting && now.caches.includes(cache(build)) && !now.caches.includes(cache(old));
      }, 'the worker of build ' + build + ' does not take over, or files of build ' + old + ' stay', 4000);
      return fresh;
    } catch (error) {
      if (visit === 3) throw error;
    }
  }
}

try {
  await check('opens', async () => {
    main = await open(entry);
    await shows(main, cfg.a, entry);
    if (cfg.demo) { // A run that was stopped may have left its data at the same address.
      await forget(main);
      await main.goto(cfg.base + entry);
      await shows(main, cfg.a, entry);
    }
    own[entry] = await settled(main);
  });
  await check('changes_screen', async () => {
    await click(main, target);
    await until(async () => (await look(main)).address === target, 'the address does not change to ' + target);
    own[target] = await settled(main);
    const both = own[entry].filter(line => own[target].includes(line));
    for (const path of [entry, target]) own[path] = own[path].filter(line => !both.includes(line));
    ensure(own[entry].length + own[target].length, 'the screens at ' + entry + ' and ' + target + ' show the same text');
    await go(main, entry);
    milliseconds.usual = await go(main, target);
    await go(main, entry);
  });
  await check('version_fails', () => goDuring('fail', target, 'versionFails', 2000));
  await check('version_late', async () => {
    const result = await goDuring('late', entry, 'versionLate', 1000);
    await pause(cfg.late);
    await stage(main, { version: 'ok' });
    return result;
  });
  if (cfg.worker) await check('worker_controls', async () => {
    await until(async () => (await worker(main)).caches.includes(cache(cfg.a)), 'the worker stores no files under ' + cache(cfg.a));
    await main.goto(cfg.base + entry); // The first visit installs the worker, the second one uses it.
    await shows(main, cfg.a, entry);
    await until(async () => (await worker(main)).active, 'the worker does not control the page');
  });
  if (cfg.storage.length) await check('storage_seeded', () => stored(main, 'seeded'));

  // Three tabs are open when the next build arrives. Coming back to one must not reload it.
  await check('no_forced_reload', async () => {
    if (cfg.draft) await type(writer = await open(cfg.draft.page));
    if (cfg.save) await type(saver = await open(cfg.draft.page));
    await stage(main, { build: 'B' });
    const tab = writer ?? main;
    const before = await look(tab);
    await tab.evaluate(() => {
      document.dispatchEvent(new Event('visibilitychange'));
      window.dispatchEvent(new Event('focus'));
    });
    await pause(1500);
    const after = await look(tab);
    ensure(after.document === before.document && after.address === before.address, 'the tab loads its page again');
    ensure(!writer || await typed(writer), 'the typed text is gone');
  });
  await check('open_tab_updates', async () => {
    const start = await click(main, target);
    await shows(main, cfg.b, target);
    milliseconds.update = Date.now() - start;
  });
  if (cfg.draft) await check('draft_kept', async () => {
    const before = await look(writer);
    const moved = async () => {
      const now = await look(writer);
      return now.document !== before.document || now.address !== before.address;
    };
    await writer.evaluate(() => addEventListener('beforeunload', event => {
      if (event.defaultPrevented || event.returnValue) sessionStorage.setItem('webapp7:asked', 'yes');
    }));
    await click(writer, ...[target, entry].filter(path => path !== cfg.draft.page));
    // The app may stay, may ask before it leaves, or may show the text again when the user comes back.
    try { await until(moved, '', milliseconds.usual + 2000); } catch { return ensure(await typed(writer), 'the typed text is gone'); }
    await settled(writer);
    if (await writer.evaluate(() => sessionStorage.getItem('webapp7:asked'))) return;
    await writer.evaluate(() => { history.back(); });
    await until(() => typed(writer), 'the typed text is gone', 5000);
  });
  if (cfg.save) await check('save_finishes', async () => {
    const before = (await stage(main, { save: 'hold' })).log.length;
    const saves = async () => (await stage(main)).log.slice(before).filter(request => request.kind === 'save').length;
    const page = (await look(saver)).document;
    await saver.evaluate(selector => { document.querySelector(selector).click(); }, cfg.save);
    await until(saves, 'the button sends nothing to the address of the plan');
    await click(saver, ...[target, entry].filter(path => path !== cfg.draft.page));
    await pause(1500);
    // The page that waits for the answer must still be there. Whether the connection is cut depends on the browser.
    ensure((await until(() => look(saver), 'the tab does not answer')).document === page, 'the page that was saving is gone');
    await stage(main, { save: 'ok' });
    await pause(800);
    ensure(await saves() === 1, 'the save is sent more than once');
  });
  if (cfg.storage.length) await check('storage_migrated', () => stored(main, 'migrated'));
  await check('new_tab_updates', async () => {
    await shows(await open(entry), cfg.b, entry);
  });
  if (cfg.worker) {
    await check('worker_waits', () => until(async () => {
      const now = await worker(main);
      return now.active && now.waiting && now.caches.includes(cache(cfg.a)) && now.caches.includes(cache(cfg.b));
    }, 'the new worker does not wait beside the old one'));
    await check('worker_cleanup', async () => { main = await reopen(cfg.b, target, cfg.a); });
  }

  await check('open_tab_rolls_back', async () => {
    await stage(main, { build: 'R' });
    const start = await click(main, entry);
    await shows(main, cfg.a, entry);
    milliseconds.rollback = Date.now() - start;
  });
  if (cfg.storage.length) await check('storage_preserved', () => stored(main, 'preserved'));
  if (cfg.worker) await check('worker_rollback', async () => {
    await until(async () => (await worker(main)).waiting, 'the worker of the old build does not come back');
    main = await reopen(cfg.a, entry, cfg.b);
  });

  // A cache on the way still has the old page, while the version file already names the next build.
  await check('no_reload_loop', async () => {
    await stage(main, { build: 'B', page: 'stale' });
    for (const path of [target, entry]) {
      const before = (await stage(main)).log.length;
      await click(main, path);
      await pause(1500);
      const { log } = await stage(main);
      ensure(log.slice(before).filter(request => request.kind === 'page').length <= 1, 'the page is loaded again and again');
      ensure((await look(main)).address === path, 'the address does not change to ' + path);
    }
  });
} catch (error) {
  failed = step;
  because = String(error?.message).slice(0, 200);
} finally {
  for (const tab of [...tabs].reverse()) {
    try { if (await forget(tab)) break; } catch { /* This tab is gone already. */ }
  }
  for (const tab of tabs) {
    try { await closeTab(tab); } catch { /* The tabs also close with the session. */ }
  }
}
console.log(JSON.stringify({ webapp7: cfg.nonce, passed, skipped, failed, because, milliseconds }));
