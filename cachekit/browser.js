// The deployment as a browser meets it. rehearsal.py fills in the settings and runs this program in Aside,
// or with webdriver.mjs in another browser. Both offer openTab, closeTab, tab.goto and tab.evaluate.
const cfg = __CONFIG__;
const { entry, target } = cfg;
const TEXT = 'typed in the rehearsal';
const passed = [];
const skipped = [];
const milliseconds = {};
const tabs = [];
const own = {}; // address: the lines of text that only this screen shows in the first build
const usual = {}; // address: how long this screen takes to open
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

// Asks until there is an answer. A page can be replaced while it is asked. The limit is long because a busy computer
// is slow, and it costs time only when something is wrong.
async function until(probe, problem, limit = 20000) {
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
    loaded: document.readyState === 'complete' && [...document.querySelectorAll('link[rel~="stylesheet"]:not([disabled])')].every(l => l.sheet),
    lines: document.body.innerText.split('\n').map(line => line.trim()).filter(Boolean),
  };
}, cfg);

const shows = (tab, build, path) => until(async () => {
  const now = await look(tab);
  return now.loaded && now.build === build && now.address === path;
}, 'build ' + build + ' does not appear at ' + path);

// "Loading…" can still stand there after the last answer. The text by which a screen is recognised has to rest for longer.
const LONG = 1500;

// The text of a screen, once nothing is being loaded and the text has not changed for `rest` ms. A busy computer can need long
// from the last answer to the text on the screen, so with `known` the text must also have a line that is not among these.
// Both have an end: some texts never rest, and a screen may have no line of its own. The second one is longer than `go` waits.
async function settled(tab, known, rest = 600) {
  const start = Date.now();
  let last = null;
  let since = start;
  return until(async () => {
    const [{ lines }, { open: waiting }] = [await look(tab), await stage(tab)];
    const incomplete = known && lines.every(line => known.includes(line));
    if (lines.join('\n') !== last || waiting || incomplete) [last, since] = [lines.join('\n'), Date.now()];
    return (Date.now() - since > rest || Date.now() - start > (incomplete ? 10000 : 5000)) && lines;
  }, 'the screen does not come to rest');
}

// Waits until the app has asked the local server for nothing during 1.5 seconds. A time in which nobody answered says
// nothing about the app, so the seconds begin again after it. An app that asks all the time gets 8 seconds.
async function quiet(tab) {
  const start = Date.now();
  let [count, since, last] = [-1, start, start];
  await until(async () => {
    const { log, open: waiting } = await stage(tab);
    const now = Date.now();
    if (waiting || log.length !== count || now - last > 500) [count, since] = [log.length, now];
    last = now;
    return now - since > 1500 || now - start > 8000;
  }, 'the page does not reach the local server');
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
async function go(tab, path) {
  const problem = 'the screen at ' + path + ' does not appear within 8 seconds';
  const start = await click(tab, path);
  await until(async () => {
    const now = await look(tab);
    return now.address === path && own[path].filter(line => now.lines.includes(line)).length >= own[path].length / 2;
  }, problem, 8000);
  const took = Date.now() - start;
  ensure(took <= 8000, problem);
  return took;
}

// Changes the screen while the version file does not answer as usual. A computer can stop for a second, which is no fault of
// the app. So a late screen gets two more tries, but not if it came only with the late answer: then the app waited for that.
async function goDuring(version, path, name, extra) {
  const limit = usual[path] + extra;
  let slow = '';
  for (let visit = 1, asked = false; ; visit++) {
    const before = (await stage(main, { version })).log.length;
    const took = milliseconds[name] = await go(main, path);
    const asks = (await stage(main)).log.slice(before).some(request => request.kind === 'version');
    if (took <= limit && (asks || !asked)) return asks || 'not covered';
    if (took > limit) slow = 'the screen at ' + path + ' took ' + took + ' ms instead of ' + limit + ' at most';
    ensure(visit < 3 && took < cfg.late - 100, slow);
    asked ||= asks;
    await pause(cfg.late);
    await stage(main, { version: 'ok' });
    await go(main, path === entry ? target : entry);
  }
}

// Types like a person would, in a way that frameworks notice as well.
async function type(tab) {
  await settled(tab);
  await until(() => tab.evaluate(([selector, text]) => {
    const field = document.querySelector(selector);
    if (!field) return false;
    let value; // React puts a `value` on the field itself, and a component can inherit its one.
    for (let kind = Object.getPrototypeOf(field); kind && !value; kind = Object.getPrototypeOf(kind)) {
      value = Object.getOwnPropertyDescriptor(kind, 'value');
    }
    if (value?.set) value.set.call(field, text);
    else if ('value' in field) field.value = text;
    else field.textContent = text;
    for (const name of ['input', 'change']) field.dispatchEvent(new Event(name, { bubbles: true }));
    return true;
  }, [cfg.draft.field, TEXT]), 'no field ' + cfg.draft.field);
}
const typed = tab => tab.evaluate(([selector, text]) => {
  const field = document.querySelector(selector);
  return Boolean(field) && (field.value ?? field.textContent) === text;
}, [cfg.draft.field, TEXT]);

// Remembers in the tab that the page asks before it is left. The answer of this program is always "leave".
const watchQuestions = tab => tab.evaluate(() => addEventListener('beforeunload', event => {
  if (event.defaultPrevented || event.returnValue) sessionStorage.setItem('webapp7:asked', 'yes');
}));
const asked = tab => tab.evaluate(() => sessionStorage.getItem('webapp7:asked') === 'yes');

// Remembers in the page that it gives up the save. The local server would not notice: the browser keeps the connection.
const watchSave = tab => tab.evaluate(address => {
  const giveUp = (url, from) => { if (new URL(url?.url ?? url, from).href === address) window.webapp7GaveUp = true; };
  const reads = method => /^(get|head)$/i.test(method); // The app may stop reading from the same address.
  const { fetch: send, XMLHttpRequest: { prototype: request } } = window;
  window.fetch = (...call) => {
    const [answer, from] = [send(...call), location.href];
    if (!reads(call[1]?.method ?? call[0]?.method ?? 'GET')) answer.catch(() => giveUp(call[0], from));
    return answer;
  };
  const start = request.open;
  request.open = function (method, url, ...rest) {
    const from = location.href;
    if (!reads(method)) this.addEventListener('loadend', () => { if (!this.status) giveUp(url, from); });
    return start.call(this, method, url, ...rest);
  };
}, cfg.base + cfg.save.request);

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
  const installed = registration?.active?.scriptURL === url;
  return {
    installed,
    active: installed && navigator.serviceWorker.controller?.scriptURL === url,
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
    if (cfg.demo) { // Aside keeps its profile. A run that was stopped may have left its data at the same address.
      await forget(main);
      await main.goto(cfg.base + entry);
      await shows(main, cfg.a, entry);
    }
    own[entry] = await settled(main);
  });
  await check('changes_screen', async () => {
    // The second look at the first screen counts: the first one was perhaps too early.
    for (const [path, other] of [[target, entry], [entry, target]]) {
      await click(main, path);
      await until(async () => (await look(main)).address === path, 'the address does not change to ' + path);
      own[path] = await settled(main, own[other], LONG);
    }
    const both = own[entry].filter(line => own[target].includes(line));
    for (const path of [entry, target]) own[path] = own[path].filter(line => !both.includes(line));
    ensure(own[entry].length + own[target].length, 'the screens at ' + entry + ' and ' + target + ' show the same text');
    for (const path of [target, entry]) usual[path] = await go(main, path);
    milliseconds.usual = Math.max(usual[target], usual[entry]);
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
    // The worker of this kit does not claim pages, so only a page that is loaded after the installation belongs to it. The
    // cache is there earlier, and a busy computer can need several seconds for the rest.
    await until(async () => (await worker(main)).installed, 'the worker ' + cfg.worker + ' does not become active for this page');
    await main.goto(cfg.base + entry); // The first visit installs the worker, the second one uses it.
    await shows(main, cfg.a, entry);
    await until(async () => (await worker(main)).active, 'the worker does not control the page');
  });
  if (cfg.storage.length) await check('storage_seeded', () => stored(main, 'seeded'));

  // Three tabs are open when the next build arrives. Coming back to one must not reload it, with or without typed text.
  await check('no_forced_reload', async () => {
    if (cfg.draft) await type(writer = await open(cfg.draft.page));
    if (cfg.save) await type(saver = await open(cfg.draft.page));
    await stage(main, { build: 'B' });
    const visited = [];
    for (const tab of writer ? [writer, main] : [main]) {
      visited.push([tab, await look(tab)]);
      await tab.evaluate(() => { // Another window can cover this one, but for the app the person is back.
        for (const [name, value] of [['visibilityState', 'visible'], ['hidden', false]]) {
          Object.defineProperty(document, name, { configurable: true, get: () => value });
        }
        document.dispatchEvent(new Event('visibilitychange', { bubbles: true }));
        window.dispatchEvent(new Event('focus'));
      });
    }
    await quiet(main);
    for (const [tab, before] of visited) {
      const after = await until(() => look(tab), 'the tab does not answer');
      ensure(after.document === before.document && after.address === before.address, 'the tab loads its page again');
    }
    ensure(!writer || await typed(writer), 'the typed text is gone');
  });
  await check('open_tab_updates', async () => {
    const start = await click(main, target);
    await shows(main, cfg.b, target);
    milliseconds.update = Date.now() - start;
    await settled(main);
  });
  await check('new_tab_updates', async () => {
    const tab = await open(entry);
    await shows(tab, cfg.b, entry);
    // A page can name the next build and stay empty, because its script stops with an error.
    for (const [path, here, there] of [[entry, tab, main], [target, main, tab]]) {
      await settled(here, null, LONG);
      await until(async () => {
        const [{ lines }, other] = [await look(here), await look(there)];
        if (!own[path].length) return true;
        await pause(1100); // A clock on every screen is no text of this one. By then it shows another time.
        const later = (await look(here)).lines;
        return lines.some(line => later.includes(line) && !other.lines.includes(line));
      }, 'the next build shows no text of its own at ' + path);
    }
  });
  if (cfg.draft) await check('draft_kept', async () => {
    const before = await look(writer);
    const moved = async () => {
      const now = await look(writer);
      return now.document !== before.document || now.address !== before.address;
    };
    await watchQuestions(writer);
    await click(writer, ...[target, entry].filter(path => path !== cfg.draft.page));
    // The app may stay, may ask before it leaves, or may show the text again when the user comes back.
    try { await until(moved, '', milliseconds.usual + 2000); } catch { return ensure(await typed(writer), 'the typed text is gone'); }
    await settled(writer);
    if (await asked(writer)) return;
    await writer.evaluate(() => { history.back(); });
    await until(() => typed(writer), 'the typed text is gone');
  });
  if (cfg.save) await check('save_finishes', async () => {
    const before = (await stage(main, { save: 'hold' })).log.length;
    const saves = async () => (await stage(main)).log.slice(before).filter(request => request.kind === 'save').length;
    const page = (await look(saver)).document;
    await watchSave(saver);
    await saver.evaluate(selector => { document.querySelector(selector).click(); }, cfg.save.button);
    await until(saves, 'the button sends nothing to the address of the plan');
    await watchQuestions(saver);
    await click(saver, ...[target, entry].filter(path => path !== cfg.draft.page));
    await pause(milliseconds.usual + 1500);
    // The page that waits for the answer must still be there. Whether the connection is cut depends on the browser.
    const left = (await until(() => look(saver), 'the tab does not answer')).document !== page;
    ensure(!left || await asked(saver), 'the page that was saving is gone');
    ensure(left || !await saver.evaluate(() => window.webapp7GaveUp), 'the page gave the save up');
    await stage(main, { save: 'ok' });
    await pause(800);
    ensure(await saves() === 1, 'the save is sent more than once');
  });
  if (cfg.storage.length) await check('storage_migrated', () => stored(main, 'migrated'));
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
    await until(async () => {
      const { lines } = await look(main);
      return !own[entry].length || own[entry].some(line => lines.includes(line));
    }, 'the old build does not show its text again at ' + entry);
    await settled(main);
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
      await until(async () => (await look(main)).address === path, 'the address does not change to ' + path);
      await pause(2 * milliseconds.usual + 1500); // A loop shows itself at the second load, and a slow app needs its time for both.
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
