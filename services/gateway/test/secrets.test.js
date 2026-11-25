// Gateway secure-default tests (2026-11-26). Run after `npx tsc -p tsconfig.json`:
//   node --test test/
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const { assertStrongSecret, getJwtSecret, getCorsOrigins, requireEnv, InsecureSecretError } = require('../dist/config/secrets');

const STRONG = 'k3'.repeat(4) + 'Zx9-Qw7_Lp2+Vb5!Nm8#Tr4$Hy6%';

test('a missing JWT secret is refused', () => {
  delete process.env.JWT_SECRET;
  assert.throws(() => getJwtSecret(), InsecureSecretError);
});

for (const weak of ['truthlens-jwt-secret-change-me', 'changeme', 'secret', 'short', 'a'.repeat(40),
  'please-change-me-' + 'x'.repeat(30)]) {
  test(`weak/default secret refused: ${weak.slice(0, 24)}`, () => {
    process.env.JWT_SECRET = weak;
    assert.throws(() => getJwtSecret(), InsecureSecretError);
  });
}

test('a strong secret is accepted', () => {
  process.env.JWT_SECRET = STRONG;
  assert.equal(getJwtSecret(), STRONG);
  assert.equal(assertStrongSecret(` ${STRONG} `, 'X'), STRONG);
});

test('wildcard CORS is refused, explicit origins are kept', () => {
  process.env.CORS_ORIGINS = '*';
  assert.throws(() => getCorsOrigins(), InsecureSecretError);
  process.env.CORS_ORIGINS = 'https://app.corp.test, https://b.corp.test';
  assert.deepEqual(getCorsOrigins(), ['https://app.corp.test', 'https://b.corp.test']);
  delete process.env.CORS_ORIGINS;
  assert.ok(!getCorsOrigins().includes('*'));
});

test('no source file falls back to the public default secret', () => {
  const fs = require('node:fs');
  const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
  const offenders = walk(path.join(__dirname, '..', 'src')).filter((f) => f.endsWith('.ts')
    && !f.endsWith(path.join('config', 'secrets.ts'))
    && /process\.env\.JWT_SECRET\s*\|\|/.test(fs.readFileSync(f, 'utf8')));
  assert.deepEqual(offenders, []);
});

test('the gateway process exits instead of starting without JWT_SECRET', () => {
  const env = { ...process.env };
  delete env.JWT_SECRET;
  const r = spawnSync(process.execPath, ['-e', "require('./dist/config/secrets').getJwtSecret()"],
    { cwd: path.join(__dirname, '..'), env, encoding: 'utf8' });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /JWT_SECRET is not set/);
});

test('database password has no fallback', () => {
  delete process.env.DB_PASSWORD;
  assert.throws(() => requireEnv('DB_PASSWORD'), InsecureSecretError);
  process.env.DB_PASSWORD = 'x';
  assert.equal(requireEnv('DB_PASSWORD'), 'x');
  delete process.env.DB_PASSWORD;
  const fs = require('node:fs');
  const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'app.module.ts'), 'utf8');
  assert.ok(!/process\.env\.DB_PASSWORD\s*\|\|/.test(src));
});
