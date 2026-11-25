/**
 * Secret handling for the gateway (2026-11-26).
 *
 * There is NO default signing secret any more. The gateway refuses to start unless JWT_SECRET is set
 * to a value of at least 32 characters that is not a known placeholder. Previously every module fell
 * back to the public string 'truthlens-jwt-secret-change-me', so anyone could mint an ADMIN token for
 * a deployment that forgot to set the variable.
 */
export const MIN_SECRET_LENGTH = 32;

const KNOWN_DEFAULTS = new Set([
  'truthlens-jwt-secret-change-me', 'changeme', 'change-me', 'change_me', 'secret', 'jwt-secret', 'jwt_secret',
  'your-secret-key', 'your_jwt_secret', 'supersecret', 'password', 'truthlens', 'test', 'dev', 'default',
]);

export class InsecureSecretError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'InsecureSecretError';
  }
}

export function assertStrongSecret(value: string | undefined, name: string): string {
  const v = (value ?? '').trim();
  const low = v.toLowerCase();
  if (!v) {
    throw new InsecureSecretError(`${name} is not set — the gateway does not start without it (see docs/INSTALL.md)`);
  }
  if (KNOWN_DEFAULTS.has(low) || low.includes('change-me') || low.includes('change_me') || low.includes('changeme')) {
    throw new InsecureSecretError(`${name} is a known default/placeholder value — set a random secret`);
  }
  if (v.length < MIN_SECRET_LENGTH) {
    throw new InsecureSecretError(`${name} is too short (${v.length} chars; minimum ${MIN_SECRET_LENGTH})`);
  }
  if (new Set(v).size < 8) {
    throw new InsecureSecretError(`${name} has too little variety (repeated characters)`);
  }
  return v;
}

/** The JWT signing/verification secret. Throws InsecureSecretError when it is missing or weak. */
export function getJwtSecret(): string {
  return assertStrongSecret(process.env.JWT_SECRET, 'JWT_SECRET');
}

/** Explicit CORS origin list; a wildcard is rejected. */
export function getCorsOrigins(): string[] {
  const raw = process.env.CORS_ORIGINS;
  const origins = (raw ? raw.split(',') : ['http://localhost:5173', 'http://localhost:7001'])
    .map((o) => o.trim())
    .filter(Boolean);
  if (origins.includes('*')) {
    throw new InsecureSecretError('CORS_ORIGINS must list explicit origins — "*" is not allowed with credentials');
  }
  return origins;
}

/** A required, non-empty environment variable (no fallback value). */
export function requireEnv(name: string): string {
  const v = (process.env[name] ?? '').trim();
  if (!v) {
    throw new InsecureSecretError(`${name} is not set — the gateway does not start without it (see docs/INSTALL.md)`);
  }
  return v;
}
