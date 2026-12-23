// Serves dist/ and a small API with the Node.js standard library.
import fs from 'node:fs';
import http from 'node:http';
import { sendFile } from './static.mjs';

const DATA = process.env.DATA || 'data/tickets.json';
const PORT = Number(process.env.PORT || 3000);
const tickets = JSON.parse(fs.readFileSync(DATA, 'utf8'));

function sendJson(response, status, value) {
  response.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
  response.end(JSON.stringify(value));
}

async function readJson(request, limit = 100000) {
  const parts = [];
  let size = 0;
  // Read to the end even when it is too large. A cut connection would hide the 413 from the browser.
  for await (const part of request) {
    size += part.length;
    if (size <= limit) parts.push(part);
  }
  if (size > limit) throw Object.assign(new Error('Too large'), { status: 413 });
  try {
    return JSON.parse(Buffer.concat(parts).toString('utf8'));
  } catch {
    throw Object.assign(new Error('Not JSON'), { status: 400 });
  }
}

async function api(request, response, url) {
  const [, , name, id, field] = url.pathname.split('/');
  const ticket = tickets.find(item => item.id === id);
  if (request.method === 'GET' && name === 'tickets' && !id) {
    const query = (url.searchParams.get('q') || '').toLowerCase();
    return sendJson(response, 200, { items: tickets.filter(item => item.title.toLowerCase().includes(query)) });
  }
  if (request.method === 'GET' && name === 'summary') {
    const counts = {};
    for (const item of tickets) counts[item.state] = (counts[item.state] || 0) + 1;
    return sendJson(response, 200, { counts });
  }
  if (name !== 'tickets' || !ticket) return sendJson(response, 404, { error: 'Not found' });
  if (request.method === 'GET' && !field) return sendJson(response, 200, ticket);
  if (request.method === 'PUT' && field === 'note') {
    const { note } = (await readJson(request)) ?? {}; // null is JSON as well
    if (typeof note !== 'string') return sendJson(response, 400, { error: 'A note is required' });
    ticket.note = note;
    fs.writeFileSync(DATA + '.new', JSON.stringify(tickets, null, 2) + '\n');
    fs.renameSync(DATA + '.new', DATA);
    return sendJson(response, 200, ticket);
  }
  return sendJson(response, 405, { error: 'Not allowed' });
}

http.createServer(async (request, response) => {
  try {
    const url = new URL('http://localhost' + request.url); // in here, because some addresses are not valid
    if (url.pathname.startsWith('/api/')) await api(request, response, url);
    else sendFile(request, response, url.pathname);
  } catch (error) {
    if (!response.headersSent) sendJson(response, error.status || 500, { error: error.status ? error.message : 'Server error' });
  }
}).listen(PORT, '127.0.0.1', () => console.log('Open http://127.0.0.1:' + PORT));
