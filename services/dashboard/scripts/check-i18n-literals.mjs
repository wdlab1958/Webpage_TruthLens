#!/usr/bin/env node
/**
 * FIX-06 / ADR-025 — find hard-coded English UI literals in JSX text nodes.
 *
 * Reports JSX text children (`>Some English words<`) and common label attributes
 * (placeholder/title/aria-label) that contain 2+ consecutive English words and are
 * not wrapped in t('...'). Exit code is 0 unless --strict is passed, so it can be
 * adopted incrementally (`npm run i18n:check`, `npm run i18n:check -- --strict`).
 *
 *   node scripts/check-i18n-literals.mjs [--strict] [--only src/pages/Foo.tsx,...]
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const ROOT = new URL('../src/', import.meta.url).pathname;
const args = process.argv.slice(2);
const strict = args.includes('--strict');
const onlyIdx = args.indexOf('--only');
const only = onlyIdx >= 0 ? args[onlyIdx + 1].split(',').map((s) => s.trim()) : null;

const ALLOW = new Set(['TruthLens', 'ADAG', 'API', 'OK', 'ID', 'URL', 'JSON', 'JWT', 'LLM', 'VLM', 'GPU', 'CPU', 'N/A', 'C2PA', 'SynthID', 'rPPG', 'MC Fusion', 'T-GD', 'LangGraph', 'CrewAI', 'AutoGen', 'DSPy', 'Ollama', 'HuggingFace', 'Hugging Face']);
const WORD = /\b[A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+)+\b/; // 2+ consecutive words

function* walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    const st = statSync(p);
    if (st.isDirectory()) yield* walk(p);
    else if (/\.(tsx|jsx)$/.test(name)) yield p;
  }
}

function findings(file) {
  const src = readFileSync(file, 'utf8');
  const out = [];
  const lines = src.split('\n');
  lines.forEach((line, i) => {
    if (/^\s*(\/\/|\*|\/\*)/.test(line)) return;              // comments
    if (/\bt\(['"`]/.test(line) && !/>[^<{]*[A-Za-z]{3,}[^<{]*</.test(line)) return; // already i18n'd line
    // JSX text nodes: >text<  (skip expressions)
    for (const m of line.matchAll(/>([^<>{}]+)</g)) {
      const text = m[1].trim();
      if (!text || ALLOW.has(text) || !WORD.test(text)) continue;
      if (/^[\d\s.%:/()\-—·,+]+$/.test(text)) continue;
      out.push({ line: i + 1, kind: 'text', text });
    }
    for (const m of line.matchAll(/\b(placeholder|title|aria-label|label)=["']([^"']+)["']/g)) {
      const text = m[2].trim();
      if (!WORD.test(text) || ALLOW.has(text)) continue;
      out.push({ line: i + 1, kind: m[1], text });
    }
  });
  return out;
}

let total = 0;
const perFile = [];
for (const file of walk(ROOT)) {
  const rel = relative(process.cwd(), file);
  if (only && !only.some((o) => rel.endsWith(o))) continue;
  const f = findings(file);
  if (f.length) { perFile.push([rel, f]); total += f.length; }
}
perFile.sort((a, b) => b[1].length - a[1].length);
for (const [rel, f] of perFile) {
  console.log(`${rel}: ${f.length}`);
  for (const x of f.slice(0, strict ? f.length : 5)) console.log(`   L${x.line} [${x.kind}] ${x.text}`);
}
console.log(`\n${total} hard-coded English literal(s) in ${perFile.length} file(s)`);
process.exit(strict && total > 0 ? 1 : 0);
