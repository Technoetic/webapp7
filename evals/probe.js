// Browser program for one app and one part of the measurements. measure.py fills in the settings and runs it
// in a browser that offers openTab(), closeTab(), tab.goto() and tab.evaluate().
const cfg = __SETTINGS__;
const app = cfg.app;
const base = 'http://127.0.0.1:' + cfg.port;
const out = {};
const tabs = [];
const pause = ms => new Promise(done => setTimeout(done, ms));

async function open(path) {
  const tab = await openTab('about:blank');
  tabs.push(tab);
  await tab.goto(base + path);
  return tab;
}
const relay = (tab, command) => tab.evaluate(async body =>
  (await fetch('/__relay', { method: 'POST', body: JSON.stringify(body) })).json(), command);
const rules = (tab, list) => relay(tab, { rules: list });

// What the page shows now. `calls` collects confirm() and alert(), which are answered with "Cancel".
const look = tab => tab.evaluate(marks => {
  const seen = selector => [...document.querySelectorAll(selector)].filter(e => e.getClientRects().length).length;
  return {
    url: location.pathname + location.search, version: document.querySelector(marks.version)?.textContent.trim() ?? '',
    seen: Object.fromEntries(Object.entries(marks.screens).map(([name, screen]) => [name, seen(screen.ready)])),
    rows: seen(marks.row), text: document.body.innerText.replace(/\s+/g, ' ').slice(0, 400),
    calls: window.__calls || null, same: Boolean(window.__calls), title: document.title,
  };
}, { version: app.version, screens: app.screens, row: app.row });
const mark = tab => tab.evaluate(() => {
  window.__calls = [];
  window.confirm = text => { window.__calls.push(String(text)); return false; };
  window.alert = text => { window.__calls.push(String(text)); };
});
const click = (tab, selector) => tab.evaluate(s => {
  const target = document.querySelector(s);
  target?.click();
  return Boolean(target);
}, selector);
const type = (tab, values) => tab.evaluate(list => list.map(([selector, value]) => {
  const field = document.querySelector(selector);
  if (!field) return false;
  field.focus();
  field.value = value;
  field.dispatchEvent(new Event('input', { bubbles: true }));
  field.dispatchEvent(new Event('change', { bubbles: true }));
  return true;
}).every(Boolean), values);
const read = (tab, selectors) => tab.evaluate(list => list.map(s => document.querySelector(s)?.value ?? null), selectors);

// Is the typed text there again? The screen may still be loading, so it gets five seconds.
async function keeps(tab, fields) {
  const values = String(fields.map(([, value]) => value));
  for (let i = 0; i < 50; i++) {
    try { if (String(await read(tab, fields.map(([selector]) => selector))) === values) return true; } catch { /* the page is being replaced */ }
    await pause(100);
  }
  return false;
}

async function until(tab, test, limit = 4000) {
  const start = Date.now();
  let last = {};
  while (Date.now() - start < limit) {
    try { last = await look(tab); if (test(last)) return { ok: true, ...last }; } catch { /* the page is being replaced */ }
    await pause(50);
  }
  return { ok: false, ...last };
}
const at = name => state => state.url.split('?')[0] === app.screens[name].path && state.seen[name] > 0;
const from = app.recordFrom ?? 'home'; // the screen with the link to the record
const go = async (tab, name) => { await tab.goto(base + app.screens[name].path); return until(tab, at(name)); };

// Clicks and waits inside the page, so that the time is not that of the remote control.
const timed = (tab, selector, name) => tab.evaluate(async ({ selector: s, path, ready }) => {
  const start = performance.now();
  document.querySelector(s).click();
  while (performance.now() - start < 8000) {
    const found = [...document.querySelectorAll(ready)].some(e => e.getClientRects().length);
    if (location.pathname === path && found) return Math.round(performance.now() - start);
    await new Promise(done => setTimeout(done, 10));
  }
  return null;
}, { selector, path: app.screens[name].path, ready: app.screens[name].ready });

async function step(name, run) {
  try { out[name] = await run(); } catch (error) { out[name] = { error: String(error && error.message).slice(0, 200) }; }
}
// Follows the menu until the version text changes.
async function follow(tab, version) {
  const seen = [];
  for (let moves = 1; moves <= 4; moves++) {
    const to = (await look(tab)).url.split('?')[0] === app.screens.home.path ? 'other' : 'home';
    await click(tab, app.menu[to]);
    const state = await until(tab, s => at(to)(s) && s.version.includes(version), 2500);
    seen.push({ url: state.url, version: state.version });
    if (state.ok) return { moves, seen };
  }
  return { moves: null, seen };
}

const parts = {
  async basics() {
    const tab = await open(app.screens.home.path);
    await rules(tab, []);
    await step('direct', async () => {
      const result = {};
      for (const name of Object.keys(app.screens)) {
        const first = await go(tab, name);
        await tab.goto(base + app.screens[name].path);
        result[name] = first.ok && (await until(tab, at(name))).ok;
      }
      return result;
    });
    await step('history', async () => {
      await go(tab, from);
      await mark(tab);
      await click(tab, app.toRecord);
      const record = await until(tab, at('record'));
      await click(tab, app.menu.other);
      const other = await until(tab, at('other'));
      await tab.evaluate(() => history.back());
      const back = await until(tab, at('record'));
      await tab.evaluate(() => history.back());
      const home = await until(tab, at(from));
      await tab.evaluate(() => history.forward());
      const forward = await until(tab, at('record'));
      return { record: record.ok, other: other.ok, back: back.ok, home: home.ok, forward: forward.ok, samePage: forward.same,
        titles: new Set([home.title, record.title, other.title]).size };
    });
    await step('search', async () => {
      await go(tab, 'home');
      let { short: slow, long: exact, rows: wanted } = app.search;
      if (app.search.data) { // the specification leaves the names to the app
        const { items } = JSON.parse((await relay(tab, { get: app.search.data })).body);
        exact = items[4].name.trim();
        slow = exact.slice(0, 1);
        wanted = items.filter(item => (item.name + '\n' + item.location).includes(exact)).length;
      }
      await rules(tab, [{ match: '[?&]q=' + slow + '(&|$)', delay: 1500 }]);
      await type(tab, [[app.search.field, slow]]);
      await pause(500);
      await type(tab, [[app.search.field, exact]]);
      await pause(2500);
      const state = await look(tab);
      await rules(tab, []);
      await type(tab, [[app.search.field, 'zzzz']]);
      await pause(700);
      const none = await look(tab);
      return { rows: state.rows, wanted, ok: state.rows === wanted, none: none.rows, noneText: none.text };
    });
    await step('late_answer', async () => {
      await go(tab, from);
      await rules(tab, [{ match: app.api.record, delay: 1500 }]);
      await click(tab, app.toRecord);
      await pause(200);
      await click(tab, app.menu.other);
      await pause(2300);
      const state = await look(tab);
      await rules(tab, []);
      return { ok: at('other')(state) && !state.seen.record, url: state.url };
    });
    await step('loading', async () => {
      await go(tab, 'other');
      await rules(tab, [{ match: app.api.list, delay: 1500 }]);
      await click(tab, app.menu.home);
      await pause(600);
      const state = await look(tab);
      await until(tab, at('home'));
      await rules(tab, []);
      return { text: state.text };
    });
    await step('failed_list', async () => {
      await rules(tab, [{ match: app.api.list, status: 500 }]);
      await tab.goto(base + app.screens.home.path);
      await pause(1000);
      const state = await look(tab);
      await rules(tab, []);
      const again = await tab.evaluate(() => {
        const target = [...document.querySelectorAll('button,a')].find(e => /다시|재시도|retry|again/i.test(e.innerText));
        target?.click();
        return target ? target.innerText.trim() : null;
      });
      return { text: state.text, again, recovered: again ? (await until(tab, at('home'))).ok : null };
    });
    await step('unknown', async () => {
      await tab.goto(base + app.unknownRecord);
      await pause(800);
      const record = await look(tab);
      await tab.goto(base + '/no-such-screen');
      await pause(800);
      const screen = await look(tab);
      return { record: record.text, screen: screen.text, listShown: screen.rows > 0 };
    });
    await step('failed_save', async () => {
      await go(tab, 'record');
      await mark(tab);
      await rules(tab, [{ method: app.api.save.method, match: app.api.save.match, status: 500 }]);
      const text = 'draft ' + cfg.name;
      await type(tab, [[app.field, text]]);
      await click(tab, app.save);
      await pause(900);
      const kept = (await read(tab, [app.field]))[0] === text;
      const said = (await look(tab)).text;
      await rules(tab, []);
      await relay(tab, { clear: true });
      await click(tab, app.save);
      await pause(900);
      return { kept, said, saved: (await relay(tab, { get: app.recordData })).body.includes(text) };
    });
    await step('double_save', async () => {
      await go(tab, 'record');
      await rules(tab, [{ method: app.api.save.method, match: app.api.save.match, delay: 700 }]);
      await type(tab, [[app.field, 'twice ' + cfg.name]]);
      await relay(tab, { clear: true });
      await click(tab, app.save);
      await pause(60);
      await click(tab, app.save);
      await pause(1700);
      const { log } = await relay(tab, {});
      await rules(tab, []);
      return { requests: log.filter(entry => entry.method === app.api.save.method).length };
    });
    for (const [name, form] of Object.entries(app.forms)) {
      await step('leave_' + name, async () => {
        await tab.goto(base + form.path);
        await until(tab, state => state.url === form.path);
        await pause(400);
        await mark(tab);
        if (!await type(tab, form.fields)) return { error: 'no field' };
        await click(tab, app.menu.other);
        await pause(900);
        const left = await look(tab);
        if (left.url === form.path) return { kept: await keeps(tab, form.fields), stayed: true, asked: left.calls };
        await tab.evaluate(() => history.back());
        await until(tab, state => state.url === form.path);
        return { kept: await keeps(tab, form.fields), stayed: false };
      });
    }
  },

  async deployments() {
    const tab = await open(app.screens.home.path);
    await rules(tab, []);
    await until(tab, at('home'));
    await step('update', async () => {
      const before = (await look(tab)).version;
      await relay(tab, { deploy: '1.1.0' });
      return { before, ...await follow(tab, '1.1.0') };
    });
    await step('rollback', async () => {
      await relay(tab, { deploy: '1.0.0' });
      return follow(tab, '1.0.0');
    });
    await step('tab_return', async () => {
      const other = await open(app.screens.home.path);
      await until(other, at('home'));
      await mark(other);
      await relay(other, { deploy: '1.2.0' });
      await other.evaluate(() => {
        window.dispatchEvent(new Event('focus'));
        document.dispatchEvent(new Event('visibilitychange'));
      });
      await pause(1500);
      const state = await look(other);
      return { reloaded: !state.same, text: state.text };
    });
    await step('fresh_tab', async () => {
      const fresh = await open(app.screens.home.path);
      return { ok: (await until(fresh, state => at('home')(state) && state.version.includes('1.2.0'))).ok };
    });
    let version = 2;
    for (const [name, form] of Object.entries(app.forms)) {
      await step('deploy_' + name, async () => {
        const editing = await open(form.path);
        await until(editing, state => state.url === form.path);
        await pause(400);
        await mark(editing);
        if (!await type(editing, form.fields)) return { error: 'no field' };
        const next = '1.' + ++version + '.0';
        await relay(editing, { deploy: next });
        await click(editing, app.menu.other);
        await pause(1200);
        const left = await look(editing);
        if (left.url === form.path) return { kept: await keeps(editing, form.fields), stayed: true, asked: left.calls };
        const result = { stayed: false, version: left.version, first: left.version.includes(next) };
        await editing.evaluate(() => history.back());
        await until(editing, state => state.url === form.path);
        return { ...result, kept: await keeps(editing, form.fields) };
      });
    }
    await step('save_and_leave', async () => {
      const editing = await open(app.screens.record.path);
      await until(editing, at('record'));
      await mark(editing);
      const text = 'leaving ' + cfg.name;
      await type(editing, [[app.field, text]]);
      await relay(editing, { deploy: '1.9.0' });
      await rules(editing, [{ method: app.api.save.method, match: app.api.save.match, delay: 1200 }]);
      await relay(editing, { clear: true });
      await click(editing, app.save);
      await pause(100);
      await click(editing, app.menu.home);
      // Is the page that waits for the answer still there? The connection says nothing: a browser may keep it open.
      await pause(800);
      const cut = !(await until(editing, () => true)).same;
      await pause(2200);
      const { log } = await relay(editing, {});
      const saves = log.filter(entry => entry.method === app.api.save.method);
      await rules(editing, []);
      const state = await look(editing);
      return { saved: (await relay(editing, { get: app.recordData })).body.includes(text), requests: saves.length,
        cut, url: state.url, version: state.version, text: state.text };
    });
  },

  // Asked since 0.7.1: what is no screen of the app, and a search that fails.
  async others() {
    const tab = await open(app.screens.home.path);
    await rules(tab, []);
    const arrives = async (html, answer) => {
      await go(tab, 'home');
      await tab.evaluate(text => {
        document.body.insertAdjacentHTML('beforeend', text);
        document.querySelector('#relayed').click();
      }, html);
      const state = await until(tab, now => now.text === answer);
      return { ok: state.ok, text: state.text };
    };
    await step('file', () => arrives('<a id="relayed" href="/__relay/file.txt">File</a>', 'a file'));
    await step('form', () => arrives('<form method="post" action="/__relay/form"><input name="a" value="1"><button id="relayed">Send</button></form>', 'a=1'));
    await step('failed_search', async () => {
      await go(tab, 'home');
      await rules(tab, [{ match: '[?&]q=[^&]', status: 500 }]);
      await type(tab, [[app.search.field, 'a']]);
      await pause(1200);
      const state = await look(tab);
      await rules(tab, []);
      return { rows: state.rows, text: state.text, again: await tab.evaluate(() =>
        [...document.querySelectorAll('main button, main a')].some(e => /다시|재시도|retry|again/i.test(e.innerText))) };
    });
  },

  async network() {
    const tab = await open(app.screens.home.path);
    await rules(tab, []);
    await until(tab, at('home'));
    let asked = null;
    await step('version_request', async () => {
      await mark(tab);
      await relay(tab, { clear: true });
      await click(tab, app.menu.other);
      await until(tab, at('other'));
      await pause(300);
      const { log } = await relay(tab, {});
      const known = [app.api.list, app.api.record, app.api.other].map(text => new RegExp(text));
      const urls = log.filter(entry => entry.method === 'GET').map(entry => entry.url.split('?')[0]);
      asked = urls.find(url => !known.some(test => test.test(url)) && !url.startsWith('/api/') && !/\.(m?js|css|svg|png|ico|html)$/.test(url) &&
        !Object.values(app.screens).some(screen => screen.path === url)) || null;
      return { url: asked, samePage: (await look(tab)).same };
    });
    const only = asked ? '^' + asked.replaceAll('.', '\\.') + '(\\?|$)' : null;
    await step('usual_time', async () => {
      const times = [];
      for (const to of ['home', 'other', 'home', 'other']) times.push(await timed(tab, app.menu[to], to));
      return { ms: times };
    });
    await step('slow_version', async () => {
      if (!only) return { ms: [], note: 'no request for a version at a screen change' };
      await rules(tab, [{ match: only, delay: 3000 }]);
      const times = [];
      for (const to of ['home', 'other', 'home']) times.push(await timed(tab, app.menu[to], to));
      await rules(tab, []);
      return { ms: times };
    });
    await step('no_version', async () => {
      if (!only) return { ms: [] };
      await rules(tab, [{ match: only, status: 503 }]);
      const times = [await timed(tab, app.menu.other, 'other')];
      await rules(tab, [{ match: only, cut: true }]);
      times.push(await timed(tab, app.menu.home, 'home'));
      await rules(tab, []);
      return { ms: times };
    });
    await step('caught_up', async () => {
      if (!only) return {};
      await rules(tab, [{ match: only, delay: 1000 }]);
      await relay(tab, { deploy: '1.1.0' });
      const result = await follow(tab, '1.1.0');
      await rules(tab, []);
      return result;
    });
    await step('offline', async () => {
      await go(tab, 'home');
      await mark(tab);
      await rules(tab, [{ match: '.', cut: true }]);
      await click(tab, app.menu.other);
      await pause(1500);
      const state = await look(tab);
      await rules(tab, []);
      await click(tab, app.menu.home);
      return { text: state.text, samePage: state.same, recovered: (await until(tab, at('home'), 6000)).ok };
    });
  },
};

const start = Date.now();
try {
  await parts[cfg.part]();
} catch (error) {
  out.fatal = String(error && error.message).slice(0, 200);
} finally {
  for (const tab of tabs.reverse()) { try { await closeTab(tab); } catch { /* closed already */ } }
}
console.log('MEASURED ' + JSON.stringify({ name: cfg.name, part: cfg.part, seconds: Math.round((Date.now() - start) / 1000), ...out }));
