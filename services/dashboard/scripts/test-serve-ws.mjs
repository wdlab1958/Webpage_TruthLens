#!/usr/bin/env node
/**
 * serve.mjs WebSocket pass-through test (2026-11-26).
 *
 * Starts a fake backend that completes a WebSocket handshake and echoes the request line, runs
 * serve.mjs against it on free ports, and checks that an upgrade to /ws/task/<id>?token=... reaches
 * the backend with path and query intact, and that non-/ws upgrades are refused.
 *
 *   node scripts/test-serve-ws.mjs      (exit 0 = pass)
 */
import { createServer } from 'node:http';
import { connect, createServer as createTcp } from 'node:net';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const here = fileURLToPath(new URL('.', import.meta.url));
const freePort = () => new Promise((res) => { const s = createTcp(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); }); });

const backendPort = await freePort();
const frontPort = await freePort();
const seen = [];
const backend = createServer((req, res) => { res.writeHead(200); res.end('ok'); });
backend.on('upgrade', (req, socket) => {
  seen.push({ url: req.url, auth: req.headers['sec-websocket-protocol'] ?? null });
  socket.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n');
  socket.write(`ECHO ${req.url}`);
});
await new Promise((r) => backend.listen(backendPort, '127.0.0.1', r));

const child = spawn(process.execPath, [here + '../serve.mjs'], {
  env: { ...process.env, FRONTEND_PORT: String(frontPort), BACKEND_PORT: String(backendPort) }, stdio: 'pipe',
});
await new Promise((res, rej) => {
  child.stdout.on('data', (d) => { if (String(d).includes('ready')) res(); });
  child.on('exit', (c) => rej(new Error('serve.mjs exited ' + c)));
  setTimeout(() => rej(new Error('serve.mjs did not start')), 8000);
});

function upgrade(path) {
  return new Promise((res) => {
    const s = connect(frontPort, '127.0.0.1', () => {
      s.write(`GET ${path} HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n` +
              'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n');
    });
    let buf = '';
    s.on('data', (d) => { buf += d; if (buf.includes('ECHO')) { s.destroy(); res(buf); } });
    s.on('close', () => res(buf));
    s.on('error', () => res(buf));
    setTimeout(() => { s.destroy(); res(buf); }, 3000);
  });
}

let failed = false;
try {
  const ok = await upgrade('/ws/task/job-123?token=abc.def.ghi');
  assert.match(ok, /^HTTP\/1\.1 101/, 'handshake must be proxied');
  assert.match(ok, /ECHO \/ws\/task\/job-123\?token=abc\.def\.ghi/, 'path + query must reach the backend');
  assert.deepEqual(seen.map((s) => s.url), ['/ws/task/job-123?token=abc.def.ghi']);
  const refused = await upgrade('/api/v1/users');
  assert.equal(refused, '', 'non-/ws upgrade requests are dropped');
  assert.equal(seen.length, 1);
  console.log('serve.mjs WebSocket pass-through: PASS');
} catch (e) {
  failed = true;
  console.error('serve.mjs WebSocket pass-through: FAIL —', e.message);
} finally {
  child.kill();
  backend.close();
}
process.exit(failed ? 1 : 0);
