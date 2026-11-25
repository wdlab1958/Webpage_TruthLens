/**
 * serve.mjs — TruthLens Dashboard Static Server + API Proxy
 *
 * Serves Vite-built dist/ + proxies /api/v1/* → AI Core Backend.
 * Replaces the Vite dev proxy in production mode.
 */
import { createServer } from 'node:http';
import { readFileSync, statSync, existsSync } from 'node:fs';
import { join, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { request as httpRequest } from 'node:http';
import { connect as netConnect } from 'node:net';

const __dirname = fileURLToPath(new URL('.', import.meta.url));
const DIST = join(__dirname, 'dist');
const PORT = parseInt(process.env.FRONTEND_PORT || '7001', 10);
const BACKEND_PORT = process.env.BACKEND_PORT || '8000';
const BACKEND_HOST = '127.0.0.1';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js':   'application/javascript; charset=utf-8',
  '.mjs':  'application/javascript; charset=utf-8',
  '.css':  'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg':  'image/svg+xml',
  '.png':  'image/png',
  '.jpg':  'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif':  'image/gif',
  '.ico':  'image/x-icon',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2':'font/woff2',
  '.ttf':  'font/ttf',
  '.map':  'application/json; charset=utf-8',
};

// ── Proxy routing table (order matters — more specific first) ──────
const PROXY_RULES = [
  // Auth & Users
  { prefix: '/api/v1/auth',            target: '/auth' },
  { prefix: '/api/v1/users',           target: '/users' },
  { prefix: '/api/v1/organizations',   target: '/organizations' },
  // Detection — specific routes before generic /detect
  { prefix: '/api/v1/detect/history',  target: '/ai/detect/history' },
  { prefix: '/api/v1/detect/analytics',target: '/ai/detect/analytics' },
  { prefix: '/api/v1/detection',       target: '/ai/detection' },
  { prefix: '/api/v1/detect/url',      target: '/detect/url' },
  { prefix: '/api/v1/detect',          target: '/detect' },
  { prefix: '/api/v1/report',          target: '/report' },
  { prefix: '/api/v1/usage',           target: '/ai/usage' },
  { prefix: '/api/v1/ollama',          target: '/ai/ollama' },
  { prefix: '/api/v1/agents',          target: '/ai/agents' },
  { prefix: '/api/v1/pipeline',        target: '/ai/pipeline' },
  { prefix: '/api/v1/autogen',         target: '/ai/autogen' },
  { prefix: '/api/v1/debate',          target: '/ai/debate' },
  { prefix: '/api/v1/inference',       target: '/ai/inference' },
  { prefix: '/api/v1/adag',            target: '/ai/adag' },
  { prefix: '/api/v1/mc-fusion',       target: '/ai/mc-fusion' },
  { prefix: '/api/v1/multi-agent',     target: '/ai/multi-agent' },
  { prefix: '/api/v1/xai',             target: '/ai/xai' },
  { prefix: '/api/v1/realtime',        target: '/ai/realtime' },
  { prefix: '/api/v1/threat-intel',    target: '/ai/threat-intel' },
  { prefix: '/api/v1/forensic-report', target: '/ai/forensic-report' },
  { prefix: '/api/v1/fingerprint-db',  target: '/ai/fingerprint-db' },
  { prefix: '/api/v1/fingerprinter',   target: '/ai/fingerprinter' },
  { prefix: '/api/v1/defense',         target: '/ai/defense' },
  { prefix: '/api/v1/distillation',    target: '/ai/distillation' },
  { prefix: '/api/v1/tgd',             target: '/ai/tgd' },
  { prefix: '/api/v1/ontology',        target: '/ai/ontology' },
  { prefix: '/api/v1/ai/ontology',     target: '/ai/ontology' },
  // Catch-all: strip /api/v1 prefix, forward remainder
  { prefix: '/api/v1',                 target: '' },
];

function rewritePath(pathname) {
  for (const rule of PROXY_RULES) {
    if (pathname.startsWith(rule.prefix)) {
      return pathname.replace(rule.prefix, rule.target);
    }
  }
  return null; // not a proxy path
}

function proxyRequest(req, res, targetPath) {
  const opts = {
    hostname: BACKEND_HOST,
    port: BACKEND_PORT,
    path: targetPath + (req.url.includes('?') ? '?' + req.url.split('?')[1] : ''),
    method: req.method,
    headers: { ...req.headers, host: `${BACKEND_HOST}:${BACKEND_PORT}` },
  };

  const proxy = httpRequest(opts, (pres) => {
    res.writeHead(pres.statusCode, pres.headers);
    pres.pipe(res);
  });

  proxy.on('error', (err) => {
    console.error(`Proxy error: ${req.url} → ${targetPath}: ${err.message}`);
    res.writeHead(502);
    res.end('Bad Gateway');
  });

  req.pipe(proxy);
}

const server = createServer((req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  const pathname = url.pathname;

  // ── API proxy ───────────────────────────────────────────────────
  const targetPath = rewritePath(pathname);
  if (targetPath !== null) {
    return proxyRequest(req, res, targetPath);
  }

  // ── WebSocket upgrade proxy ─────────────────────────────────────
  if (pathname.startsWith('/ws')) {
    return proxyRequest(req, res, pathname);
  }

  // ── Static files ────────────────────────────────────────────────
  const filePath = join(DIST, pathname === '/' ? 'index.html' : pathname);
  const ext = extname(filePath).toLowerCase();

  if (ext && existsSync(filePath) && statSync(filePath).isFile()) {
    const contentType = MIME[ext] || 'application/octet-stream';
    res.writeHead(200, { 'Content-Type': contentType });
    res.end(readFileSync(filePath));
    return;
  }

  // SPA fallback
  const indexPath = join(DIST, 'index.html');
  if (existsSync(indexPath)) {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(readFileSync(indexPath));
    return;
  }

  res.writeHead(404);
  res.end('Not Found');
});

// ── WebSocket upgrade proxy (/ws/*) ──────────────────────────────────
// 2026-11-26: the request handler above never sees upgrade requests, so task-progress sockets were not
// proxied at all. Raw TCP pass-through to the backend; the query string (?token=<JWT>) is forwarded
// unchanged — ai-core authenticates the socket.
server.on('upgrade', (req, socket, head) => {
  const pathname = new URL(req.url, `http://${req.headers.host || 'localhost'}`).pathname;
  if (!pathname.startsWith('/ws/')) { socket.destroy(); return; }
  const upstream = netConnect(Number(BACKEND_PORT), BACKEND_HOST, () => {
    const headers = { ...req.headers, host: `${BACKEND_HOST}:${BACKEND_PORT}` };
    const lines = [`${req.method} ${req.url} HTTP/${req.httpVersion}`];
    for (const [k, v] of Object.entries(headers)) {
      for (const one of Array.isArray(v) ? v : [v]) lines.push(`${k}: ${one}`);
    }
    upstream.write(lines.join('\r\n') + '\r\n\r\n');
    if (head && head.length) upstream.write(head);
    socket.pipe(upstream);
    upstream.pipe(socket);
  });
  upstream.on('error', () => socket.destroy());
  socket.on('error', () => upstream.destroy());
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`TruthLens Dashboard ready on http://0.0.0.0:${PORT}`);
  console.log(`Proxying /api/v1/* → http://${BACKEND_HOST}:${BACKEND_PORT}`);
});
