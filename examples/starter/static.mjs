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
