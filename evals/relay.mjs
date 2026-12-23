// Stands in front of every app under test. It delays, fails or cuts off chosen requests, and it deploys a
// new version the way the specification says: change package.json, run build.mjs, restart server.mjs.
//
//     node evals/relay.mjs <folder with r1, r2, …> <new folder for copies> <first port> r1,r2,r3
//
// App rN is reached at <first port> + N, its own server listens 100 higher. POST /__relay controls it.
import http from 'node:http';
import { App } from './app.mjs';

const [source, copies, first, names] = process.argv.slice(2);
const pause = ms => new Promise(done => setTimeout(done, ms));

class Relayed extends App {
  rules = [];
  log = [];

  constructor(name) {
    const port = Number(first) + Number(name.slice(1));
    super(source, copies, name, port + 100);
    this.front = port;
  }

  async control(command, response) {
    let result;
    try {
      if (command.rules) { this.rules = command.rules; result = {}; }
      else if (command.deploy) result = { version: await this.deploy(command.deploy) };
      else if (command.get) result = await this.ask('GET', command.get);
      else if (command.clear) { this.log = []; result = {}; }
      else result = { log: this.log };
    } catch (error) {
      result = { error: error.message };
    }
    response.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    response.end(JSON.stringify(result));
  }

  async listen() {
    const server = http.createServer(async (request, response) => {
      const parts = [];
      for await (const part of request) parts.push(part);
      const body = Buffer.concat(parts);
      if (request.url === '/__relay') return this.control(JSON.parse(body.toString('utf8')), response);
      if (request.url.startsWith('/__relay/')) { // addresses of this site that are no screens: a file, and what a form sends
        response.writeHead(200, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' });
        return response.end(request.method === 'POST' ? body : 'a file');
      }
      const url = decodeURIComponent(request.url);
      const entry = { method: request.method, url, page: request.headers['sec-fetch-dest'] === 'document' };
      this.log.push(entry);
      const rule = this.rules.find(r => (!r.method || r.method === request.method) && new RegExp(r.match).test(url));
      if (rule?.delay) await pause(rule.delay);
      if (rule?.cut) return request.socket.destroy();
      if (rule?.status) {
        response.writeHead(rule.status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        return response.end('{"error":"injected"}');
      }
      const inner = http.request({ host: '127.0.0.1', port: this.port, method: request.method, path: request.url, headers: request.headers }, answer => {
        response.writeHead(answer.statusCode, answer.headers);
        answer.pipe(response);
      });
      inner.on('error', () => { if (!response.headersSent) response.writeHead(502); response.end(); });
      inner.end(body);
    });
    await new Promise(done => server.listen(this.front, '127.0.0.1', done));
  }
}

const apps = names.split(',').map(name => new Relayed(name));
await Promise.all(apps.map(async app => {
  try {
    await app.deploy('1.0.0');
    await app.listen();
    console.log(app.name + ' ready ' + app.front);
  } catch (error) {
    console.log(app.name + ' failed ' + error.message);
  }
}));
console.log('all ready');
process.stdin.on('end', async () => { // the parent closes our input to stop us
  await Promise.all(apps.map(app => app.stop()));
  process.exit(0);
}).resume();
