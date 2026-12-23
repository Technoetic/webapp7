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
