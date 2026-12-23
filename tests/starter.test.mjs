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

  addEventListener(name, run) { this['on' + name] = run; }
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...more) { this.children.push(...more); }
  replaceChildren(...all) { this.children = all; }
  get text() { return this.children.map(child => child.text ?? child).join(' '); }
  all(tag) { return this.children.flatMap(child => child.tag ? [...(child.tag === tag ? [child] : []), ...child.all(tag)] : []); }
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

const { document, location } = page;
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

// Opens the ticket while the server has this note.
async function visit(note) {
  const screen = new TicketScreen(new Api(), 'T-1');
  status.textContent = '';
  const loading = screen.load(new AbortController().signal);
  (await request('/api/tickets/T-1')).answer({ title: 'A lamp', state: 'open', note });
  const main = new Element('main');
  main.append(...screen.render(await loading));
  const [[form], [field], [button]] = ['form', 'textarea', 'button'].map(tag => main.all(tag));
  return { field, button, type(text) { field.value = text; field.oninput(); }, save: () => form.onsubmit({ preventDefault() {} }) };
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
  assert.deepEqual([outlet.text, document.title], ['the current screen', 'b']);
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

test('a screen that cannot be loaded offers to try again, and an unknown address leads to the first screen', async () => {
  const { outlet, app } = router();
  location.pathname = '/a';
  const shown = app.show();
  (await request('/api/a')).answer({}, 500);
  await shown;
  assert.match(outlet.text, /500.*Try again/);
  location.pathname = '/none';
  await app.show();
  assert.match(outlet.text, /no screen.*To the first screen/);
});

test('the router takes its own screens, and files, forms and other pages stay with the browser', () => {
  const { app } = router();
  const link = { canIntercept: true, hashChange: false, downloadRequest: null, formData: null, navigationType: 'push' };
  const to = (path, sameDocument = false) => ({ destination: { url: 'http://localhost' + path, sameDocument } });
  for (const [taken, event] of [
    [true, { ...link, ...to('/a') }],
    [true, { ...link, ...to('/b?q=1') }],
    [true, { ...link, ...to('/none', true), navigationType: 'traverse' }], // Back to the "not found" screen
    [false, { ...link, ...to('/files/prices.csv') }],
    [false, { ...link, ...to('/a'), formData: {} }],
    [false, { ...link, ...to('/a'), downloadRequest: '' }],
    [false, { ...link, ...to('/a'), navigationType: 'reload' }],
    [false, { ...link, ...to('/a#more', true), hashChange: true }],
    [false, { ...link, ...to('/a?q=1', true), navigationType: 'replace' }], // history.replaceState()
    [false, { ...link, ...to('/a'), canIntercept: false }],
  ]) assert.equal(app.opensScreen(event), taken, JSON.stringify(event));
});

test('after a failed save an update can still arrive', async () => {
  const api = new Api();
  const save = api.saveNote('T-1', 'a line');
  assert.equal(api.saving, 1);
  (await request('/note')).answer({}, 500);
  await assert.rejects(save, /500/);
  assert.equal(api.saving, 0);
});

test('typed text is there again after the screen was left or a save has failed', async () => {
  const first = await visit('old');
  first.type('new');
  const second = await visit('old');
  assert.deepEqual([second.field.value, status.textContent], ['new', 'This text is not saved yet.']);
  const saving = second.save();
  assert.equal(second.button.disabled, true);
  (await request('/note')).answer({}, 500);
  await saving;
  assert.equal(second.button.disabled, false);
  assert.match(status.textContent, /is not saved.*Your text is kept/);
  assert.equal((await visit('old')).field.value, 'new');
});

test('if the server has another text by now, both are shown', async () => {
  const { field } = await visit('from somebody else');
  assert.equal(field.value, 'new');
  assert.match(status.textContent, /not saved yet.*from somebody else/);
});

test('a text that did arrive is no draft any more', async () => {
  const { field } = await visit('new'); // The save came through, but its answer was lost.
  assert.deepEqual([field.value, status.textContent, stored.size], ['new', '', 0]);
  const { type, save } = await visit('new');
  type('newer');
  const saving = save();
  (await request('/note')).answer({});
  await saving;
  assert.deepEqual([status.textContent, stored.size], ['Ticket T-1 is saved.', 0]);
  type('newest');
  await visit('newer'); // The server has what was saved here, not a text of somebody else.
  assert.equal(status.textContent, 'This text is not saved yet.');
  stored.clear();
});

test('text that is typed while a save is on its way stays', async () => {
  const { type, save } = await visit('old');
  type('sent');
  const saving = save();
  type('sent and more');
  (await request('/note')).answer({});
  await saving;
  assert.match(status.textContent, /without your latest changes/);
  const { field } = await visit('sent');
  assert.deepEqual([field.value, status.textContent], ['sent and more', 'This text is not saved yet.']);
  stored.clear();
});

test('a browser that refuses storage can still open and save', async () => {
  Object.defineProperty(globalThis, 'sessionStorage', { get() { throw new Error('refused'); }, configurable: true });
  try {
    const { type, save } = await visit('old');
    type('new');
    assert.match(status.textContent, /does not keep your text/);
    const saving = save();
    (await request('/note')).answer({});
    await saving;
    assert.equal(status.textContent, 'Ticket T-1 is saved.');
  } finally {
    Object.defineProperty(globalThis, 'sessionStorage', { value: page.sessionStorage, configurable: true });
  }
});

test('an older search does not replace a newer one, and a failed one can be tried again', async () => {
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
  const failing = screen.find('abc', signal);
  (await request('q=abc')).answer({}, 500);
  await failing;
  assert.match(screen.rows.text, /^The search failed.*Try again$/);
  screen.rows.all('button')[0].onclick();
  (await request('q=abc')).answer({ items: [{ id: '3', title: 'found by abc', state: 'open' }] });
  await pause();
  assert.match(screen.rows.text, /^found by abc/);
});

test('text is never read as HTML', () => {
  assert.equal(h('td', {}, '<img src=x onerror=alert(1)>').text, '<img src=x onerror=alert(1)>');
});
