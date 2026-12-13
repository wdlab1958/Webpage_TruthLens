import { useEffect, useState } from 'react';
import { AlertTriangle, Ban, FlaskConical } from 'lucide-react';
import api from '../services/api';
import { useT } from '../i18n';

/**
 * Release-scope gate (2026-11-26).
 *
 * The backend is the single source of truth (GET /release/scope): features that are not part of the
 * sellable release answer 501 and must not be reachable from the UI — no dead buttons. If the call
 * fails the static list below is used, i.e. the UI fails CLOSED (excluded pages stay hidden).
 */
export const EXCLUDED_PAGES_FALLBACK = [
  '/dm-detection', '/vit-analysis', '/blending-analysis', '/frequency-analysis', '/foundation-models',
  '/temporal-analysis', '/lip-forensics', '/micro-expression', '/gaze-analysis', '/head-pose',
  '/audio-forensics', '/audio-ssl', '/vocoder-id', '/three-class',
  '/xai-deep-dive', '/realtime-monitor', '/model-distillation', '/mc-simulation', '/adag-redteam',
  '/proactive-defense', '/tgd-attribution',
];

/**
 * Pages blocked client-side because their detector model is not installed.
 * 2026-12-13: empty — the 14 detection panels are real analysis tools now and report their own install
 * state from the server (GET /ai/detection/{panel} → state MODEL_NOT_INSTALLED shows the abstention in-page).
 * They remain excluded from the sellable release (hidden unless experimental), via excludedPages.
 */
export const MODEL_NOT_INSTALLED_PAGES: string[] = [];

export interface ReleaseScopeState {
  hiddenPages: string[];
  excludedPages: string[];
  experimental: boolean;
  reasons: Record<string, string>;
}

const FALLBACK: ReleaseScopeState = {
  hiddenPages: EXCLUDED_PAGES_FALLBACK, excludedPages: EXCLUDED_PAGES_FALLBACK, experimental: false, reasons: {},
};

let cached: ReleaseScopeState | null = null;
let pending: Promise<ReleaseScopeState> | null = null;

function load(): Promise<ReleaseScopeState> {
  if (cached) return Promise.resolve(cached);
  if (!pending) {
    pending = api.get('/release/scope')
      .then((r) => {
        const reasons: Record<string, string> = {};
        for (const f of r.data?.features ?? []) {
          for (const p of f.pages ?? []) if (!f.in_release) reasons[p] = f.reason ?? '';
        }
        cached = {
          hiddenPages: r.data?.hidden_pages ?? EXCLUDED_PAGES_FALLBACK,
          excludedPages: r.data?.excluded_pages ?? EXCLUDED_PAGES_FALLBACK,
          experimental: !!r.data?.experimental_enabled,
          reasons,
        };
        return cached;
      })
      .catch(() => FALLBACK)
      .finally(() => { pending = null; });
  }
  return pending;
}

export function matchesPage(pages: string[], pathname: string): boolean {
  return pages.some((p) => pathname === p || pathname.startsWith(p + '/'));
}

export function useReleaseScope(): ReleaseScopeState {
  const [state, setState] = useState<ReleaseScopeState>(cached ?? FALLBACK);
  useEffect(() => {
    let alive = true;
    load().then((s) => { if (alive) setState(s); });
    return () => { alive = false; };
  }, []);
  return state;
}

/** Header badge for pages that are outside the release but opened by the experimental flag. */
export function ScopeBadge({ pathname }: { pathname: string }) {
  const scope = useReleaseScope();
  const t = useT();
  if (!matchesPage(scope.excludedPages, pathname)) return null;
  const notInstalled = matchesPage(MODEL_NOT_INSTALLED_PAGES, pathname);
  return (
    <span
      title={scope.reasons[Object.keys(scope.reasons).find((p) => pathname === p || pathname.startsWith(p + '/')) ?? ''] ?? ''}
      className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800"
      data-testid="scope-badge"
    >
      {notInstalled ? <AlertTriangle className="h-3.5 w-3.5" /> : <FlaskConical className="h-3.5 w-3.5" />}
      {notInstalled ? t('scope.modelNotInstalled') : t('scope.experimental')}
    </span>
  );
}

/** Rendered instead of the page when the feature is not available in this deployment. */
export function FeatureUnavailable({ pathname }: { pathname: string }) {
  const scope = useReleaseScope();
  const t = useT();
  const notInstalled = matchesPage(MODEL_NOT_INSTALLED_PAGES, pathname);
  const key = Object.keys(scope.reasons).find((p) => pathname === p || pathname.startsWith(p + '/'));
  return (
    <div className="mx-auto mt-10 max-w-2xl rounded-xl border border-amber-300 bg-amber-50 p-8 text-center" data-testid="feature-unavailable">
      <Ban className="mx-auto mb-3 h-10 w-10 text-amber-600" />
      <h2 className="text-lg font-bold text-amber-900">
        {notInstalled ? t('scope.modelNotInstalled') : t('scope.notInRelease')}
      </h2>
      <p className="mt-2 text-sm text-amber-900">
        {notInstalled ? t('scope.modelNotInstalledDetail') : t('scope.notInReleaseDetail')}
      </p>
      {key && scope.reasons[key] && <p className="mt-3 text-xs text-amber-800">{scope.reasons[key]}</p>}
    </div>
  );
}

/** Persistent usage-limit notice shown on every authenticated page. */
export function UsageNoticeBar() {
  const t = useT();
  return (
    <div
      className="border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-center text-xs font-medium text-amber-900"
      data-testid="usage-notice"
      role="note"
    >
      {t('scope.usageNotice')}
    </div>
  );
}
