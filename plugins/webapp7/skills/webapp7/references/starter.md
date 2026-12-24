# Starter for an app without a framework

Working code from [examples/starter](https://github.com/Technoetic/webapp7/tree/v0.7.2/examples/starter),
a ticket list with three screens. It meets rules 1–6 and is tried in a browser before every
release: a deployment and the way back with an open tab, unsaved text, a slow version answer. Copy
what the app needs, use the names of its domain, and leave out what it does not have.

It needs Chrome or Edge 123, Firefox 124 or Safari 17.5, for `AbortSignal.any()` and `light-dark()`.
There is no sign-in, and if two people save the same ticket the later one wins.

```text
src/index.html                     skeleton of the page
src/css/tokens.css base.css components.css
src/js/main.js                     starts the app, knows which class belongs to which address
src/js/paths.js                    the addresses, also read by the server
src/js/router.js                   changes screens, draws loading, errors and unknown addresses
src/js/update.js                   notices a deployment
src/js/api.js                      all requests
src/js/dom.js                      h() makes elements, say() writes the status line
src/js/screens/*.js                one class per screen
build.mjs static.mjs server.mjs    build, delivery, API
check.mjs                          asks the finished app over HTTP
```

## Page and start

The build replaces `__BUILD__`. Every file of a build lives under its own address, and the modules
import each other with relative paths, so they inherit it.

<!-- file: src/index.html -->
```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="webapp-build" content="__BUILD__">
  <title>Tickets</title>
  <link rel="stylesheet" href="/assets/__BUILD__/css/tokens.css">
  <link rel="stylesheet" href="/assets/__BUILD__/css/base.css">
  <link rel="stylesheet" href="/assets/__BUILD__/css/components.css">
  <script type="module" src="/assets/__BUILD__/js/main.js"></script>
</head>
<body>
  <nav><a href="/">Tickets</a> <a href="/summary">Summary</a></nav>
  <main tabindex="-1"></main>
  <p id="status" role="status"></p>
  <footer>Version __VERSION__ <span id="update" role="status"></span></footer>
</body>
</html>
```

<!-- file: src/js/paths.js -->
```js
// Every address of the app. The server reads this list too and answers 404 for the rest.
export const paths = {
  list: /^\/$/,
  ticket: /^\/tickets\/([\w-]+)$/,
  summary: /^\/summary$/,
};
```

<!-- file: src/js/main.js -->
```js
import { Api } from './api.js';
import { paths } from './paths.js';
import { Router } from './router.js';
import { Update } from './update.js';
import { ListScreen } from './screens/list.js';
import { SummaryScreen } from './screens/summary.js';
import { TicketScreen } from './screens/ticket.js';

const api = new Api();
const routes = [
  [paths.list, () => new ListScreen(api)],
  [paths.ticket, id => new TicketScreen(api, id)],
  [paths.summary, () => new SummaryScreen(api)],
];
const update = new Update(api, () => {
  document.querySelector('#update').textContent = 'A new version is ready. It opens with the next screen.';
});
new Router(routes, document.querySelector('main'), update).start();
```

## Update

<!-- file: src/js/update.js -->
```js
// Notices that the server runs another build. It never reloads the page by itself.
const build = document.querySelector('meta[name="webapp-build"]').content;

export class Update {
  constructor(api, announce) {
    this.api = api;
    this.announce = announce;
    this.latest = build;
    const look = () => { if (document.visibilityState === 'visible') this.ask(); };
    document.addEventListener('visibilitychange', look); // back to this tab
    addEventListener('pageshow', look); // first load, and Back from another page
  }

  // Should the next screen load the page? Yes if the server runs another build and no save is on its way.
  // It waits 0.3 seconds for the server at most. A later answer counts for the change after this one.
  async due() {
    await Promise.race([this.ask(), new Promise(done => setTimeout(done, 300))]);
    return this.latest !== build && !this.api.saving;
  }

  async ask() {
    try {
      const response = await fetch('/version.json', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
      const { buildId } = await response.json();
      if (response.ok && buildId) this.latest = buildId;
    } catch { /* Offline or no valid answer: go on with what is known. */ }
    if (this.latest !== build) this.announce();
  }
}
```

## Router

The browser reports every change of the screen, so there is no list of history entries to keep. The
router never has to refuse one, because typed text is not lost.

<!-- file: src/js/router.js -->
```js
// Shows the screen that belongs to the address. A screen has a title, load(signal) and render(data, signal).
import { Missing } from './api.js';
import { h, say } from './dom.js';

export class Router {
  constructor(routes, outlet, update) {
    this.routes = routes;
    this.outlet = outlet;
    this.update = update;
    this.current = new AbortController(); // aborted when the current screen is left
  }

  // The Navigation API reports links, Back and Forward, and looks after the scroll position. Firefox before
  // 147 and Safari before 26.2 do not have it. There every link loads the page, which is slower but correct.
  start() {
    window.navigation?.addEventListener('navigate', event => {
      if (this.opensScreen(event)) event.intercept({ focusReset: 'manual', handler: () => this.change() });
    });
    this.show();
  }

  async change() {
    await this.show(this.update.due()); // asks for a new build while the data is loading
    this.outlet.focus({ preventScroll: true });
  }

  async show(reload = false) {
    this.current.abort();
    const { signal } = this.current = new AbortController();
    const screen = this.find();
    document.title = screen.title;
    say('');
    this.outlet.replaceChildren(h('p', {}, 'Loading…'));
    const content = await this.content(screen, signal);
    if (await reload) return location.reload(); // brings the new code, at the address that is shown already
    if (!signal.aborted) this.outlet.replaceChildren(...content);
  }

  async content(screen, signal) {
    try {
      return screen.render(await screen.load(signal), signal);
    } catch (error) {
      const link = error instanceof Missing ? h('a', { href: '/' }, 'To the first screen') : h('a', { href: location.href }, 'Try again');
      return [h('p', { role: 'alert' }, error.message), link];
    }
  }

  find() {
    for (const [path, create] of this.routes) {
      const match = path.exec(location.pathname);
      if (match) return create(...match.slice(1));
    }
    return { title: 'Not found', load() { throw new Missing('There is no screen at this address.'); } };
  }

  // Back, Forward and links to a screen of this app. Files, posted forms and other pages stay with the browser.
  opensScreen({ canIntercept, hashChange, downloadRequest, formData, navigationType, destination }) {
    if (!canIntercept || hashChange || downloadRequest !== null || formData || navigationType === 'reload') return false;
    if (navigationType === 'traverse') return true;
    const { pathname } = new URL(destination.url);
    return !destination.sameDocument && this.routes.some(([path]) => path.test(pathname)); // not for history.replaceState()
  }
}
```

## A screen with a search

<!-- file: src/js/screens/list.js -->
```js
import { h } from '../dom.js';

export class ListScreen {
  constructor(api) {
    this.api = api;
    this.title = 'Tickets';
    this.query = new URLSearchParams(location.search).get('q') ?? '';
    this.rows = h('tbody');
    this.search = new AbortController();
  }

  load(signal) {
    return this.api.tickets(this.query, signal);
  }

  render({ items }, left) {
    this.draw(items);
    const field = h('input', { type: 'search', value: this.query, oninput: () => this.find(field.value, left) });
    return [h('h1', {}, this.title), h('label', {}, 'Search ', field), h('table', {}, this.rows)];
  }

  async find(query, left) {
    history.replaceState(null, '', query ? '?q=' + encodeURIComponent(query) : location.pathname); // for Back and links
    this.search.abort(); // a later letter wins
    this.search = new AbortController();
    const signal = AbortSignal.any([left, this.search.signal]);
    try {
      const { items } = await this.api.tickets(query, signal);
      this.draw(items);
    } catch (error) {
      if (signal.aborted) return;
      const again = h('button', { type: 'button', onclick: () => this.find(query, left) }, 'Try again');
      this.rows.replaceChildren(h('tr', {}, h('td', {}, h('p', { role: 'alert' }, 'The search failed. ' + error.message), again)));
    }
  }

  draw(items) {
    const rows = items.map(({ id, title, state }) =>
      h('tr', {}, h('td', {}, h('a', { href: '/tickets/' + id }, title)), h('td', {}, state)));
    this.rows.replaceChildren(...(rows.length ? rows : [h('tr', {}, h('td', {}, 'No ticket found.'))]));
  }
}
```

## A screen with text to save

The draft is stored with the first letter. Leaving, a reload and a deployment cannot lose it. If the
server has another text when the ticket opens again, both are shown.

<!-- file: src/js/draft.js -->
```js
// The typed text of one record. It outlives other screens and page loads, and ends with the tab.
import { say } from './dom.js';

export class Draft {
  constructor(record) {
    this.key = 'draft:' + record;
  }

  // Returns { text, seen } or null. `seen` is what the server had when the typing began.
  read() {
    try { return JSON.parse(sessionStorage.getItem(this.key)); } catch { return null; } // Some browsers refuse storage.
  }

  write(text, seen) {
    try {
      sessionStorage.setItem(this.key, JSON.stringify({ text, seen }));
    } catch {
      say('This browser does not keep your text. Save it before you leave this screen.');
    }
  }

  // The server has `text` now. What was typed after it stays.
  saved(text) {
    const rest = this.read();
    if (rest?.text === text) sessionStorage.removeItem(this.key);
    else if (rest) this.write(rest.text, text);
  }
}
```

<!-- file: src/js/screens/ticket.js -->
```js
import { h, say } from '../dom.js';
import { Draft } from '../draft.js';

export class TicketScreen {
  constructor(api, id) {
    this.api = api;
    this.id = id;
    this.title = 'Ticket ' + id;
    this.draft = new Draft('ticket:' + id);
  }

  load(signal) {
    this.typed = this.draft.read(); // before the request, because a save may end meanwhile
    return this.api.ticket(this.id, signal);
  }

  render(ticket) {
    this.seen = ticket.note;
    if (this.typed?.text === ticket.note) this.draft.saved(ticket.note); // It did arrive, only its answer was lost.
    const note = h('textarea', { name: 'note', oninput: () => this.draft.write(note.value, this.seen) });
    note.value = this.typed?.text ?? ticket.note;
    if (this.draft.read()) {
      const newer = this.typed.seen !== ticket.note;
      say('This text is not saved yet.' + (newer ? ' The server has another one by now: ' + ticket.note : ''));
    }
    const button = h('button', {}, 'Save');
    const onsubmit = async event => {
      event.preventDefault();
      button.disabled = true;
      await this.save(note.value);
      button.disabled = false;
    };
    return [h('h1', {}, ticket.title), h('p', {}, 'State: ' + ticket.state),
      h('form', { onsubmit }, h('label', {}, 'Note', note), button)];
  }

  async save(text) {
    this.draft.write(text, this.seen);
    say('Saving…');
    try {
      await this.api.saveNote(this.id, text);
    } catch (error) {
      return say(this.title + ' is not saved. ' + error.message + (this.draft.read() ? ' Your text is kept.' : ' Try again before you leave.'));
    }
    this.seen = text;
    this.draft.saved(text);
    say(this.title + (this.draft.read() ? ' is saved, without your latest changes.' : ' is saved.'));
  }
}
```

<!-- file: src/js/dom.js -->
```js
// h('a', { href: '/' }, 'Home') makes an element. Text is never read as HTML.
export function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  node.append(...children);
  return node;
}

// The line under the screen. It outlives the screen, so a save can report after the user has left.
export function say(text) {
  document.querySelector('#status').textContent = text;
}
```

## Requests

`saving` tells the router that a save is on its way.

<!-- file: src/js/api.js -->
```js
// Every request to the server. `saving` counts the ones that must not be cut off.
export class Missing extends Error {}

export class Api {
  saving = 0;

  tickets(query, signal) {
    return this.request('/api/tickets?q=' + encodeURIComponent(query), { signal });
  }

  ticket(id, signal) {
    return this.request('/api/tickets/' + id, { signal });
  }

  summary(signal) {
    return this.request('/api/summary', { signal });
  }

  async saveNote(id, note) {
    this.saving++;
    try {
      return await this.request('/api/tickets/' + id + '/note', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ note }),
      });
    } finally {
      this.saving--;
    }
  }

  async request(path, { signal, ...options }) {
    const limit = AbortSignal.timeout(10000);
    let response;
    try {
      response = await fetch(path, { ...options, signal: signal ? AbortSignal.any([signal, limit]) : limit });
      if (response.ok) return await response.json();
    } catch {
      throw new Error('The server does not answer.');
    }
    if (response.status === 404) throw new Missing('This entry does not exist.');
    throw new Error('The server reported an error (' + response.status + ').');
  }
}
```

## Build and delivery

<!-- file: build.mjs -->
```js
// Copies src/ to dist/assets/<build>/ and fills in the page. The build ID is a hash of everything that
// ships, so a deployment is noticed even when nobody raised the version.
import { createHash } from 'node:crypto';
import fs from 'node:fs';

const { version } = JSON.parse(fs.readFileSync('package.json', 'utf8'));
const files = fs.readdirSync('src', { recursive: true }).map(name => 'src/' + name.replaceAll('\\', '/'))
  .filter(name => fs.statSync(name).isFile()).sort();
const hash = createHash('sha256').update(version);
for (const name of files) hash.update(name).update(fs.readFileSync(name));
const build = hash.digest('hex').slice(0, 12);

// Earlier builds stay in dist/assets/: a page that was opened just before the deployment still needs them.
fs.cpSync('src', 'dist/assets/' + build, { recursive: true, filter: name => !name.endsWith('.html') });
const page = fs.readFileSync('src/index.html', 'utf8').replaceAll('__BUILD__', build).replaceAll('__VERSION__', version);
fs.writeFileSync('dist/index.html', page);
fs.writeFileSync('dist/version.json', JSON.stringify({ buildId: build }));
console.log('Built ' + version + ' as ' + build);
```

<!-- file: static.mjs -->
```js
// Delivers dist/. The files are read once, so a running server never mixes two builds.
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { paths } from './src/js/paths.js';

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };

if (!fs.existsSync('dist/index.html')) throw new Error('Nothing is built yet. Run: node build.mjs');
const files = new Map();
for (const name of fs.readdirSync('dist', { recursive: true })) {
  const file = path.join('dist', name);
  if (!fs.statSync(file).isFile()) continue;
  const body = fs.readFileSync(file);
  const etag = '"' + createHash('sha256').update(body).digest('hex').slice(0, 20) + '"';
  files.set('/' + name.replaceAll('\\', '/'), { body, etag });
}

export function sendFile(request, response, address) {
  const isFile = files.has(address) || address.startsWith('/assets/') || path.extname(address) !== '';
  const name = isFile ? address : '/index.html'; // every other address gets the app
  const file = files.get(name);
  if (!file) {
    response.writeHead(404, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
    return response.end('Not found');
  }
  const known = isFile || Object.values(paths).some(screen => screen.test(address));
  const headers = {
    'Content-Type': TYPES[path.extname(name)] ?? 'application/octet-stream',
    'Cache-Control': name.startsWith('/assets/') ? 'public, max-age=31536000, immutable' : 'no-cache',
    ETag: file.etag,
  };
  if (known && request.headers['if-none-match'] === file.etag) return response.writeHead(304, headers).end();
  response.writeHead(known ? 200 : 404, headers).end(file.body);
}
```

## Check

<!-- file: check.mjs -->
```js
// Runs a copy of the app with data of its own and asks over HTTP: addresses, a save, a restart, a deployment.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const PORT = process.env.PORT || '3999';
const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'check-'));
const get = (address, options) => fetch('http://127.0.0.1:' + PORT + address, options);
let server;

async function stop() {
  if (server?.exitCode === null) await new Promise(done => { server.once('exit', done).kill(); });
  server = undefined;
}
async function deploy(version) {
  await stop();
  fs.writeFileSync(path.join(folder, 'package.json'), JSON.stringify({ type: 'module', version }));
  execFileSync(process.execPath, ['build.mjs'], { cwd: folder });
  server = spawn(process.execPath, ['server.mjs'], { cwd: folder, env: { ...process.env, PORT, DATA: 'tickets.json' }, stdio: ['ignore', 'ignore', 'inherit'] });
  for (let tries = 200; tries; tries--) {
    try { return (await (await get('/version.json')).json()).buildId; } catch { await new Promise(done => setTimeout(done, 50)); }
  }
  throw new Error('The server does not answer on port ' + PORT + '.');
}

try {
  for (const name of ['src', 'build.mjs', 'static.mjs', 'server.mjs']) fs.cpSync(name, path.join(folder, name), { recursive: true });
  fs.writeFileSync(path.join(folder, 'tickets.json'), JSON.stringify([{ id: 'T-1', title: 'A lamp', state: 'open', note: '' }]));
  const first = await deploy('1.0.0');
  const page = await get('/tickets/T-1');
  assert.deepEqual([page.status, page.headers.get('cache-control')], [200, 'no-cache']);
  assert.match(await page.text(), new RegExp(first));
  for (const address of ['/no-such-screen', '/assets/none.js', '/api/none', '/api/tickets/none']) assert.equal((await get(address)).status, 404, address);
  assert.equal((await (await get('/api/tickets?q=LAMP')).json()).items.length, 1);
  assert.equal((await get('/api/tickets/T-1/note', { method: 'PUT', body: '{"note":"checked"}' })).status, 200);
  const second = await deploy('1.0.1');
  assert.notEqual(second, first);
  assert.equal((await (await get('/api/tickets/T-1')).json()).note, 'checked'); // kept over the restart
  assert.equal((await get('/assets/' + first + '/js/main.js')).status, 200); // for tabs that are still open
  console.log('All checks passed.');
} finally {
  await stop();
  fs.rmSync(folder, { recursive: true, force: true });
}
```

## Adapting it

- **Several fields or several forms:** let `Draft` take an object with the fields instead of a text, and
  compare it with `JSON.stringify()`. Store only the fields that differ from what the server sent.
- **Leaving a form after a save:** remove the draft, then call `location.replace(address)`. The router
  handles it like a link, and Back does not lead to the form again. Report the result with `say()` after
  that line, because a new screen clears the status line.
- **Sign-in:** put the account into the key of the draft and remove drafts on sign-out.
- **A static host:** leave out `static.mjs`. Let the build write `/version.json` and use the settings
  of the host for the headers and for unknown addresses ([frameworks.md](frameworks.md)).
- **Request bodies:** when one is too large, read it to the end before you answer `413`. Otherwise
  the browser reports a broken connection.
