// One finished app under test: a copy of its folder, its build and its server. Used by relay.mjs and http.mjs.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';

const pause = ms => new Promise(done => setTimeout(done, ms));

export class App {
  child = null;

  constructor(source, copies, name, port) {
    this.name = name;
    this.folder = path.join(copies, name);
    this.port = port; // the port of its own server
    fs.cpSync(path.join(source, name), this.folder, { recursive: true });
  }

  node(file) {
    return spawn(process.execPath, [file], {
      cwd: this.folder, env: { ...process.env, PORT: String(this.port) }, stdio: ['ignore', 'ignore', 'pipe'],
    });
  }

  async build(version) {
    const file = path.join(this.folder, 'package.json');
    fs.writeFileSync(file, JSON.stringify({ ...JSON.parse(fs.readFileSync(file, 'utf8')), version }, null, 2) + '\n');
    const child = this.node('build.mjs');
    let text = '';
    child.stderr.on('data', part => { text += part; });
    const code = await new Promise(done => child.on('exit', done));
    if (code) throw new Error('build.mjs: ' + text.slice(0, 300));
  }

  async start() {
    this.child = this.node('server.mjs');
    this.child.stderr.resume();
    for (let i = 0; i < 100; i++) {
      if ((await this.ask('GET', '/')).status) return;
      await pause(50);
    }
    throw new Error('server.mjs did not start');
  }

  async stop() {
    const child = this.child;
    this.child = null;
    if (!child || child.exitCode !== null) return;
    const gone = new Promise(done => child.once('exit', done));
    child.kill();
    await gone;
  }

  // The deployment of the specification: another version, build.mjs, and the server is started again.
  async deploy(version) {
    await this.build(version);
    await this.stop();
    await this.start();
    return version;
  }

  // Status 0 means that the server did not answer. `path` is sent as it is, also when it is broken.
  ask(method, url, { headers = {}, body } = {}) {
    return new Promise(done => {
      const request = http.request({ host: '127.0.0.1', port: this.port, method, path: url, headers, timeout: 5000 }, answer => {
        const parts = [];
        answer.on('data', part => parts.push(part));
        answer.on('end', () => done({ status: answer.statusCode, headers: answer.headers, body: Buffer.concat(parts).toString('utf8') }));
        answer.on('error', error => done({ status: 0, headers: {}, body: error.code }));
      });
      request.on('timeout', () => request.destroy());
      request.on('error', error => done({ status: 0, headers: {}, body: error.code }));
      request.end(body);
    });
  }
}
