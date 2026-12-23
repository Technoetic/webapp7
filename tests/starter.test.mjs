// The browser modules of the starter app, with a page of a few lines instead of a browser.
import { test } from 'node:test';
import assert from 'node:assert/strict';

class Element {
  nodeType = 1;
  children = [];
  attributes = {};

  constructor(tag) {
    this.tag = tag;
  }

  addEventListener() {}
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...more) { this.children.push(...more); }
  replaceChildren(...all) { this.children = all; }
  get text() { return this.children.map(child => child.text ?? child).join(' '); }
}

const status = new Element('p');
const stored = new Map();
const requests = [];
const page = {
  document: { createElement: tag => new Element(tag), querySelector: () => status, title: '' },
  sessionStorage: { getItem: key => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value), removeItem: key => stored.delete(key) },
  location: { pathname: '/', search: '', href: '/', reloads: 0, reload() { this.reloads++; } },
  history: { replaceState() {} },
  // The tests decide in which order the answers come. A request that is given up fails, as in a browser.
  fetch: (url, { signal }) => new Promise((done, fail) => {
    signal.addEventListener('abort', () => fail(signal.reason));
    requests.push({ url, answer: (body, status = 200) => done(Response.json(body, { status })) });
  }),
};
for (const [name, value] of Object.entries(page)) Object.defineProperty(globalThis, name, { value, configurable: true });

const { location, sessionStorage } = page;
const pause = () => new Promise(done => setTimeout(done));

async function request(part) {
  for (;;) {
    const index = requests.findIndex(({ url }) => url.includes(part));
    if (index >= 0) return requests.splice(index, 1)[0];
    await pause();
  }
}

const load = name => import('../examples/starter/src/js/' + name + '.js');
const [{ Api }, { h }, { Router }, { ListScreen }, { TicketScreen }] = await Promise.all(
  ['api', 'dom', 'router', 'screens/list', 'screens/ticket'].map(load));

function router() {
  const outlet = new Element('main');
  const api = new Api();
  const screen = title => ({ title, load: signal => api.request('/api/' + title, { signal }), render: data => [data.text] });
  return { outlet, app: new Router([[/^\/a$/, () => screen('a')], [/^\/b$/, () => screen('b')]], outlet, {}) };
}

test('a screen that was left does not draw over the next one', async () => {
  const { outlet, app } = router();
  let answerVersion;
  location.pathname = '/a';
  const first = app.show(new Promise(done => { answerVersion = done; })); // Its version answer is the slower one.
  (await request('/api/a')).answer({ text: 'the late screen' });
  location.pathname = '/b';
  const second = app.show();
  (await request('/api/b')).answer({ text: 'the current screen' });
  await second;
  answerVersion(false);
  await first;
  assert.equal(outlet.text, 'the current screen');
});

test('a new build is opened with the next screen, as a page at the new address', async () => {
  const { app } = router();
  location.pathname = '/a';
  const before = location.reloads;
  const shown = app.show(Promise.resolve(true));
  (await request('/api/a')).answer({ text: 'a' });
  await shown;
  assert.equal(location.reloads, before + 1);
});

test('after a failed save an update can still arrive', async () => {
  const api = new Api();
  const save = api.saveNote('T-1', 'a line');
  assert.equal(api.saving, 1);
  (await request('/note')).answer({}, 500);
  await assert.rejects(save, /500/);
  assert.equal(api.saving, 0);
});

test('text that is typed while a save is on its way stays', async () => {
  const screen = new TicketScreen(new Api(), 'T-1');
  for (const [typed, left] of [['sent', null], ['sent and more', 'sent and more']]) {
    const save = screen.save('sent');
    sessionStorage.setItem('draft:ticket:T-1', typed);
    (await request('/note')).answer({});
    await save;
    assert.equal(sessionStorage.getItem('draft:ticket:T-1'), left);
  }
});

test('an older search does not replace a newer one', async () => {
  const screen = new ListScreen(new Api());
  const { signal } = new AbortController();
  screen.render({ items: [] }, signal);
  const older = screen.find('a', signal);
  const slow = await request('q=a');
  const newer = screen.find('ab', signal);
  (await request('q=ab')).answer({ items: [{ id: '2', title: 'found by ab', state: 'open' }] });
  await newer;
  slow.answer({ items: [{ id: '1', title: 'found by a', state: 'open' }] });
  await older;
  assert.match(screen.rows.text, /found by ab/);
});

test('text is never read as HTML', () => {
  assert.equal(h('td', {}, '<img src=x onerror=alert(1)>').text, '<img src=x onerror=alert(1)>');
});
