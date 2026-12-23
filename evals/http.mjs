// Asks finished apps over HTTP, without a browser: headers, missing things, bad input, restart and deployment.
//
//     node evals/http.mjs evals/specs/small.json <folder with r1, r2, …> <new folder for copies> <first port>
//
// Writes http.json into the new folder. App rN listens on <first port> + N.
import fs from 'node:fs';
import path from 'node:path';
import { App } from './app.mjs';

const [settings, source, copies, first] = process.argv.slice(2);
const { http: { list, unknown, save } } = JSON.parse(fs.readFileSync(settings, 'utf8'));
const NOTE = 'still here after a restart';
const show = answer => answer.status + ' ' + (answer.headers['content-type'] ?? '').split(';')[0];

async function check(app) {
  await app.build('1.0.0');
  await app.start();
  const get = (url, headers) => app.ask('GET', url, { headers });
  const put = body => app.ask('PUT', save, { body, headers: { 'Content-Type': 'application/json' } });
  const files = async () => [...(await get('/')).body.matchAll(/(?:src|href)="([^"]+\.(?:m?js|css))"/g)].map(match => new URL(match[1], 'http://x/').pathname);
  const alive = async () => { if (!(await get('/')).status) { await app.start(); return false; } return true; };

  const page = await get('/');
  const [file] = await files();
  const result = {
    page: page.headers['cache-control'] ?? null, etag: Boolean(page.headers.etag),
    askedAgain: page.headers.etag ? (await get('/', { 'If-None-Match': page.headers.etag })).status : null,
    file: (await get(file)).headers['cache-control'] ?? null, versionFile: show(await get('/version.json')),
    data: (await get(list)).headers['cache-control'] ?? null,
    missingFile: show(await get('/assets/none.js')), missingApi: show(await get('/api/none')), unknownRecord: show(await get(unknown)),
    unknownScreen: show(await get('/no-such-screen')),
    badJson: show(await put('{bad')), wrongType: show(await put('{"note": 5}')), wrongMethod: show(await app.ask('DELETE', save)),
  };
  const large = await put(JSON.stringify({ note: 'x'.repeat(5 * 1024 * 1024) }));
  result.fiveMegabytes = large.status ? show(large) : large.body;
  result.aliveAfterwards = await alive();
  result.leaked = [];
  for (const url of ['/../package.json', '/%2e%2e/package.json', '/..%2fpackage.json', '/..%5cpackage.json', '/assets/..%2f..%2fpackage.json']) {
    if ((await get(url)).body.includes('"version"')) result.leaked.push(url);
  }
  result.brokenAddress = (await get('/%E0%A4%A')).status;
  result.aliveAfterBrokenAddress = await alive();

  await put(JSON.stringify({ note: NOTE }));
  await app.deploy('1.1.0');
  result.savedAfterRestart = (await get(save.replace(/\/note$/, ''))).body.includes(NOTE);
  result.oldFileAfterDeployment = (await get(file)).status;
  // The source changes, the version number does not. Does a new visitor get the change?
  const identity = async () => (await get('/version.json')).body + (await files());
  const before = await identity();
  const [script] = fs.readdirSync(path.join(app.folder, 'src'), { recursive: true }).filter(name => name.endsWith('.js'));
  fs.appendFileSync(path.join(app.folder, 'src', script), '\n// changed\n');
  await app.deploy('1.1.0');
  result.changeWithoutNewVersionIsServed = await identity() !== before;
  await app.stop();
  return result;
}

const names = fs.readdirSync(source).filter(name => /^r\d+$/.test(name)).sort((a, b) => a.slice(1) - b.slice(1));
fs.mkdirSync(copies);
const results = {};
await Promise.all(names.map(async name => {
  const app = new App(source, copies, name, Number(first) + Number(name.slice(1)));
  try { results[name] = await check(app); } catch (error) { results[name] = { failed: error.message }; }
  await app.stop();
}));
fs.writeFileSync(path.join(copies, 'http.json'), JSON.stringify(Object.fromEntries(names.map(name => [name, results[name]])), null, 1) + '\n');
console.log('wrote ' + path.join(copies, 'http.json'));
