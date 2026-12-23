#!/usr/bin/env node
// Runs a browser program in Chrome, Edge, Firefox or Safari through the driver that belongs to the browser:
//   node cachekit/webdriver.mjs firefox program.js
// The program gets openTab(address), closeTab(tab), tab.goto(address) and tab.evaluate(function, value), as in Aside.
// Every run has its own empty browser profile. A "tab" is a window here: hidden tabs would slow their timers down.
import { spawn } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import http from 'node:http';
import { createServer } from 'node:net';
import path from 'node:path';

const CHROMIUM = ['--headless=new', '--no-first-run', '--disable-background-timer-throttling',
  '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'];
// The runners of GitHub Actions name the folder of a driver in these variables. Elsewhere it is on PATH.
const BROWSERS = {
  chrome: ['chromedriver', 'CHROMEWEBDRIVER', { browserName: 'chrome', 'goog:chromeOptions': { args: CHROMIUM } }],
  edge: ['msedgedriver', 'EDGEWEBDRIVER', { browserName: 'MicrosoftEdge', 'ms:edgeOptions': { args: CHROMIUM } }],
  firefox: ['geckodriver', 'GECKOWEBDRIVER', { browserName: 'firefox', 'moz:firefoxOptions': { args: ['-headless'] } }],
  safari: ['safaridriver', '', { browserName: 'safari' }],
};

const [name, file] = process.argv.slice(2);
if (!BROWSERS[name] || !file) {
  console.error('Usage: node webdriver.mjs chrome|edge|firefox|safari program.js');
  process.exit(2);
}
const [program, folder, wanted] = BROWSERS[name];
const port = await new Promise(done => {
  const server = createServer().listen(0, '127.0.0.1', () => {
    const free = server.address().port;
    server.close(() => done(free));
  });
});
const command = process.env[folder] ? path.join(process.env[folder], program) : program;
const driver = spawn(command, name === 'safari' ? ['-p', String(port)] : ['--port=' + port], { stdio: 'ignore' });
let missing = false;
driver.on('error', () => { missing = true; });

// Every command has its own connection: a driver may close an idle one at any time. Windows keeps the port of a closed
// connection for two minutes. If none is free, nothing was sent yet, so the command can wait for one.
async function send(method, address, body) {
  for (let tries = 100; ; tries--) {
    try { return await sendOnce(method, address, body); } catch (error) {
      if (error.code !== 'EADDRINUSE' || !tries) throw error;
      await new Promise(done => setTimeout(done, 200));
    }
  }
}

async function sendOnce(method, address, body) {
  const [status, text] = await new Promise((done, fail) => {
    const request = http.request({ host: '127.0.0.1', port, method, path: address, agent: false, headers: { 'Content-Type': 'application/json' } }, response => {
      const parts = [];
      response.on('data', part => parts.push(part)).on('error', fail);
      response.on('end', () => done([response.statusCode, Buffer.concat(parts).toString('utf8')]));
    });
    request.on('error', fail);
    request.end(body && JSON.stringify(body));
  });
  const { value } = JSON.parse(text);
  if (status !== 200) throw new Error(value.error + ': ' + value.message);
  return value;
}

async function ready() {
  for (let i = 0; i < 200 && !missing; i++) {
    try { if ((await send('GET', '/status')).ready) return; } catch { /* It is still starting. */ }
    await new Promise(done => setTimeout(done, 100));
  }
  throw new Error(program + ' does not start' + (missing ? '. Is it installed and on PATH?' : ''));
}

let session = '';
let current = '';
let queue = Promise.resolve();
// A session has one current window, so the calls run one after the other.
const inWindow = (handle, run) => queue = queue.catch(() => {}).then(async () => {
  if (handle !== current) await send('POST', session + '/window', { handle });
  current = handle;
  return run();
});

class Tab {
  constructor(handle) {
    this.handle = handle;
  }

  goto(url) {
    return inWindow(this.handle, () => send('POST', session + '/url', { url }));
  }

  async evaluate(run, value = null) {
    const script = `const done = arguments[1];
      (async () => (${run})(arguments[0]))().then(value => done({ value }), error => done({ error: String(error) }));`;
    const answer = await inWindow(this.handle, () => send('POST', session + '/execute/async', { script, args: [value] }));
    if (answer.error) throw new Error(answer.error);
    return answer.value;
  }
}

async function openTab(url) {
  const { handle } = await (queue = queue.catch(() => {}).then(() => send('POST', session + '/window/new', { type: 'window' })));
  const tab = new Tab(handle);
  if (url !== 'about:blank') await tab.goto(url);
  return tab;
}
const closeTab = tab => inWindow(tab.handle, () => {
  current = '';
  return send('DELETE', session + '/window');
});

try {
  await ready();
  const { sessionId } = await send('POST', '/session', { capabilities: { alwaysMatch: { ...wanted, unhandledPromptBehavior: 'accept' } } });
  session = '/session/' + sessionId;
  try {
    await send('POST', session + '/timeouts', { script: 30000, pageLoad: 30000 });
    const Program = (async () => {}).constructor;
    await new Program('openTab', 'closeTab', await readFile(file, 'utf8'))(openTab, closeTab);
  } finally {
    await send('DELETE', session);
  }
} catch (error) {
  console.error(missing || driver.exitCode === null ? error.message : `${program} stopped with exit code ${driver.exitCode}`);
  process.exitCode = 1;
} finally {
  driver.kill();
}
