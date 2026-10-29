import { useState, useEffect, useRef } from 'react';
import {
  Crosshair, Shield, AlertTriangle, Activity, Zap,
  Target, Play, RefreshCw, CheckCircle, XCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import { useT } from '../i18n';
import clsx from 'clsx';

// ─────────────────────────────────────────────────────────────
// API contract — mirrors services/ai-core/src/agents/adag_harness
// (FIX-03: key mismatches now fail at type-check time, not as NaN at runtime)
// ─────────────────────────────────────────────────────────────

export type AdagRunStatus = 'done' | 'partial' | 'failed' | 'error' | 'timeout' | 'pending';

export interface AdagAgentResult {
  agent_name: string;
  run_id: string;
  success: boolean;
  original_path: string;
  adversarial_path: string | null;
  attack_duration_sec: number;
  quality_metrics: Record<string, number>;
  error: string | null;
  metadata: Record<string, unknown>;
}

export interface AdagDetection {
  verdict?: string;
  confidence?: number;
  verdict_v2?: string;
  p_fake?: number;
  error?: string;
}

/** evaluable=false carries only a reason; evasion fields exist only when evaluable=true (ADR-001). */
export type AdagEvaluation =
  | { evaluable: false; reason: string; agent_name?: string }
  | {
      evaluable: true;
      agent_name?: string;
      evasion_success: boolean;
      evasion_rate_pct: number;
      original_verdict?: string;
      adversarial_verdict?: string;
      original_confidence?: number;
      adversarial_confidence?: number;
      confidence_delta?: number;
      quality_metrics?: Record<string, number>;
      mode?: string;
    };

export interface AdagRun {
  run_id: string;
  status: AdagRunStatus;
  mode: 'single' | 'composite' | 'regression';
  agent_results: AdagAgentResult[];
  original_detection: AdagDetection | null;
  adversarial_detection: AdagDetection | null;
  evaluation: AdagEvaluation | null;
  duration_sec: number;
  error: string | null;
  created_at?: string;
  failed_agents?: { agent_name: string; error: string | null }[];
  normalized?: boolean;
}

export interface AdagSummary {
  total_tests: number;
  evaluable_tests: number;
  failed_tests: number;
  partial_tests: number;
  evasion_count: number;
  /** null when evaluable_tests === 0 — never 0 or NaN */
  evasion_rate_pct: number | null;
  mean_der_pct: number | null;
  most_vulnerable: string | null;
  per_agent: Record<string, { evaluable: number; evasions: number; evasion_rate_pct: number }>;
  definition?: string;
}

export interface AdagResultsResponse {
  results: AdagRun[];
  total: number;
  page: number;
  limit: number;
  summary: AdagSummary;
}

interface AdagStatusResponse {
  connected: boolean;
  version?: string;
  last_sync?: string;
  modules?: Record<string, { enabled: boolean; status: string; media_types: string[] }>;
}

interface AttackModule {
  enabled: boolean;
  params: Record<string, number | string>;
}

type ModuleKey = 'BiologicalSignalInjector' | 'GANFingerprintDisruptor' | 'TemporalManipulator' | 'TextHumanizer';

const MODULE_DEFS: Record<ModuleKey, {
  label: string; descKey: string; icon: typeof Activity; color: string;
  params: Record<string, { labelKey: string; type: 'number' | 'range' | 'select'; default: number | string; min?: number; max?: number; step?: number; options?: string[] }>;
}> = {
  BiologicalSignalInjector: {
    label: 'Biological Signal Injector', descKey: 'adag.descBSI', icon: Activity, color: 'red',
    params: {
      target_heart_rate_min: { labelKey: 'adag.paramHeartMin', type: 'number', default: 60, min: 40, max: 120 },
      target_heart_rate_max: { labelKey: 'adag.paramHeartMax', type: 'number', default: 80, min: 50, max: 150 },
      blink_frequency: { labelKey: 'adag.paramBlink', type: 'number', default: 15, min: 5, max: 30 },
    },
  },
  GANFingerprintDisruptor: {
    label: 'GAN Fingerprint Disruptor', descKey: 'adag.descGFD', icon: Zap, color: 'orange',
    params: {
      disruption_strength: { labelKey: 'adag.paramStrength', type: 'range', default: 0.5, min: 0, max: 1, step: 0.05 },
      target_arch: { labelKey: 'adag.paramArch', type: 'select', default: 'StyleGAN', options: ['StyleGAN', 'ProGAN', 'StarGAN', 'DALL-E', 'Midjourney'] },
    },
  },
  TemporalManipulator: {
    label: 'Temporal Manipulator', descKey: 'adag.descTM', icon: Target, color: 'yellow',
    params: {
      frame_skip_min: { labelKey: 'adag.paramSkipMin', type: 'number', default: 1, min: 0, max: 5 },
      frame_skip_max: { labelKey: 'adag.paramSkipMax', type: 'number', default: 3, min: 1, max: 10 },
      smoothing_strength: { labelKey: 'adag.paramSmoothing', type: 'range', default: 0.7, min: 0, max: 1, step: 0.05 },
    },
  },
  TextHumanizer: {
    label: 'Text Humanizer', descKey: 'adag.descTH', icon: Shield, color: 'purple',
    params: {
      style_variation: { labelKey: 'adag.paramStyle', type: 'range', default: 0.5, min: 0, max: 1, step: 0.05 },
      typo_rate: { labelKey: 'adag.paramTypo', type: 'range', default: 0.02, min: 0, max: 0.1, step: 0.005 },
    },
  },
};

const STATUS_KEY: Record<AdagRunStatus, string> = {
  done: 'adag.statusDone', partial: 'adag.statusPartial', failed: 'adag.statusFailed',
  error: 'adag.statusError', timeout: 'adag.statusTimeout', pending: 'adag.statusPending',
};
const STATUS_CLASS: Record<AdagRunStatus, string> = {
  done: 'bg-green-100 text-green-700', partial: 'bg-amber-100 text-amber-700', failed: 'bg-gray-200 text-gray-700',
  error: 'bg-red-100 text-red-700', timeout: 'bg-red-100 text-red-700', pending: 'bg-blue-100 text-blue-700',
};

const fmtPct = (v: number | null | undefined) => (typeof v === 'number' && Number.isFinite(v) ? `${v.toFixed(1)}%` : '—');
const fmtNum = (v: number | null | undefined, d = 3) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(d) : '—');
const verdictClass = (v?: string | null) =>
  v === 'FAKE' || v === 'MANIPULATED' || v === 'LIKELY_MANIPULATED' ? 'bg-red-100 text-red-700'
  : v === 'REAL' || v === 'AUTHENTIC' || v === 'LIKELY_AUTHENTIC' ? 'bg-green-100 text-green-700'
  : 'bg-gray-100 text-gray-600';

const runAttackNames = (r: AdagRun) => r.agent_results.map((a) => a.agent_name).join(' → ') || '—';
const runFailureReason = (r: AdagRun) =>
  r.agent_results.find((a) => !a.success)?.error
  || (r.evaluation && !r.evaluation.evaluable ? r.evaluation.reason : null)
  || r.error || '';

export default function ADAGRedTeamPage() {
  const t = useT();
  const [adagConnected, setAdagConnected] = useState(false);
  const [adagVersion, setAdagVersion] = useState('');
  const [lastSync, setLastSync] = useState('');
  const [mediaTypes, setMediaTypes] = useState<Record<string, string[]>>({});

  const [modules, setModules] = useState<Record<string, AttackModule>>(() => {
    const init: Record<string, AttackModule> = {};
    for (const [key, def] of Object.entries(MODULE_DEFS)) {
      const params: Record<string, number | string> = {};
      for (const [pk, pv] of Object.entries(def.params)) params[pk] = pv.default;
      init[key] = { enabled: true, params };
    }
    init.TextHumanizer.enabled = false;
    return init;
  });

  const [results, setResults] = useState<AdagRun[]>([]);
  const [summary, setSummary] = useState<AdagSummary | null>(null);

  const [selectedAttack, setSelectedAttack] = useState<ModuleKey>('BiologicalSignalInjector');
  const [textContent, setTextContent] = useState('');
  const [running, setRunning] = useState(false);
  const [lastRun, setLastRun] = useState<AdagRun | null>(null);
  const pollTimer = useRef<number | null>(null);

  useEffect(() => {
    loadStatus();
    loadResults();
    return () => { if (pollTimer.current) window.clearTimeout(pollTimer.current); };
  }, []);

  const loadStatus = async () => {
    try {
      const res = await api.get<AdagStatusResponse>('/adag/status');
      setAdagConnected(res.data.connected);
      setAdagVersion(res.data.version || '');
      setLastSync(res.data.last_sync || '');
      if (res.data.modules) {
        const mt: Record<string, string[]> = {};
        for (const [key, val] of Object.entries(res.data.modules)) mt[key] = val.media_types || [];
        setMediaTypes(mt);
        setModules((prev) => {
          const next = { ...prev };
          for (const [key, val] of Object.entries(res.data.modules!)) {
            if (next[key]) next[key] = { ...next[key], enabled: val.enabled };
          }
          return next;
        });
      }
    } catch {
      setAdagConnected(false);
    }
  };

  const loadResults = async () => {
    try {
      // FIX-03: the API returns { results, total, page, limit, summary } — previously the page read `items`
      // and `summary.evasion_rate`, which do not exist → "No test results yet." and NaN%.
      const res = await api.get<AdagResultsResponse>('/adag/results', { params: { limit: 50 } });
      setResults(Array.isArray(res.data.results) ? res.data.results : []);
      setSummary(res.data.summary ?? null);
    } catch { /* ignore */ }
  };

  /** Poll /adag/results/{run_id} until the harness has persisted the run (max ~3 min). */
  const waitForRun = (runId: string, attempt = 0) => {
    if (attempt > 90) {
      toast.error(t('adag.timeoutPolling'));
      setRunning(false);
      return;
    }
    pollTimer.current = window.setTimeout(async () => {
      try {
        const res = await api.get<AdagRun | { run_id: string; status: 'pending' }>(`/adag/results/${runId}`);
        if (res.data.status === 'pending') {
          waitForRun(runId, attempt + 1);
          return;
        }
        setLastRun(res.data as AdagRun);
        toast.success(t('adag.completed'));
        setRunning(false);
        loadResults();
      } catch {
        waitForRun(runId, attempt + 1);
      }
    }, 2000);
  };

  const runTest = async () => {
    setRunning(true);
    setLastRun(null);
    try {
      const body: Record<string, unknown> = {
        attack_type: selectedAttack,
        params: modules[selectedAttack]?.params || {},
      };
      if (selectedAttack === 'TextHumanizer') body.text_content = textContent;
      const res = await api.post<{ run_id: string; status: string }>('/adag/run', body);
      toast.success(`${t('adag.queued')}: ${res.data.run_id.slice(0, 8)}`);
      waitForRun(res.data.run_id);
    } catch (err: any) {
      const detail = err?.response?.data?.detail ?? err?.response?.data?.message;
      toast.error(typeof detail === 'string' ? detail : detail?.message || t('adag.failedToRun'));
      setRunning(false);
    }
  };

  const colorMap: Record<string, string> = {
    red: 'border-red-300 bg-red-50',
    orange: 'border-orange-300 bg-orange-50',
    yellow: 'border-yellow-300 bg-yellow-50',
    purple: 'border-purple-300 bg-purple-50',
  };

  const lastEval = lastRun?.evaluation ?? null;
  const lastEvaluable = !!lastEval && lastEval.evaluable;
  const lastEvaded = lastEvaluable && (lastEval as Extract<AdagEvaluation, { evaluable: true }>).evasion_success;

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Crosshair className="w-7 h-7 text-red-600" />
        <h1 className="text-2xl font-bold text-gray-900">{t('adag.title')}</h1>
      </div>

      {/* System Status */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Shield className="w-5 h-5 text-red-600" />
          {t('adag.systemStatus')}
        </h2>
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            {adagConnected ? <CheckCircle className="w-5 h-5 text-green-500" /> : <XCircle className="w-5 h-5 text-red-500" />}
            <span className={clsx('text-sm font-medium', adagConnected ? 'text-green-600' : 'text-red-600')}>
              {adagConnected ? t('adag.connected') : t('adag.disconnected')}
            </span>
          </div>
          {adagVersion && <span className="text-sm text-gray-500">v{adagVersion}</span>}
          {lastSync && <span className="text-sm text-gray-400">{t('adag.lastSync')}: {new Date(lastSync).toLocaleString()}</span>}
          <button onClick={loadStatus} className="ml-auto flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
            <RefreshCw className="w-4 h-4" />
            {t('adag.refresh')}
          </button>
        </div>
      </div>

      {/* Attack Modules */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {(Object.entries(MODULE_DEFS) as [ModuleKey, typeof MODULE_DEFS[ModuleKey]][]).map(([key, def]) => {
          const Icon = def.icon;
          const mod = modules[key];
          return (
            <div key={key} className={clsx('rounded-xl border p-5', mod?.enabled ? colorMap[def.color] : 'bg-gray-50 border-gray-200')}>
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <Icon className={clsx('w-5 h-5', mod?.enabled ? `text-${def.color}-600` : 'text-gray-400')} />
                  <h3 className="text-sm font-semibold text-gray-800">{def.label}</h3>
                </div>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={mod?.enabled ?? false}
                    onChange={(e) => setModules({ ...modules, [key]: { ...mod, enabled: e.target.checked } })}
                    className="rounded text-red-600"
                  />
                  <span className="text-xs text-gray-500">{t('adag.enabled')}</span>
                </label>
              </div>
              <p className="text-xs text-gray-500 mb-1">{t(def.descKey)}</p>
              {mediaTypes[key] && (
                <p className="text-[11px] text-gray-400 mb-3">{t('adag.supports')}: {mediaTypes[key].join(', ')}</p>
              )}
              {mod?.enabled && (
                <div className="space-y-2">
                  {Object.entries(def.params).map(([pk, paramDef]) => {
                    const val = mod.params[pk] ?? paramDef.default;
                    if (paramDef.type === 'range') {
                      return (
                        <div key={pk}>
                          <label className="text-xs text-gray-600 block mb-1">{t(paramDef.labelKey)}: {typeof val === 'number' ? val.toFixed(2) : val}</label>
                          <input type="range" min={paramDef.min} max={paramDef.max} step={paramDef.step || 0.05} value={val as number}
                            onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: parseFloat(e.target.value) } } })}
                            className="w-full" />
                        </div>
                      );
                    }
                    if (paramDef.type === 'select') {
                      return (
                        <div key={pk}>
                          <label className="text-xs text-gray-600 block mb-1">{t(paramDef.labelKey)}</label>
                          <select value={val as string}
                            onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: e.target.value } } })}
                            className="w-full border rounded px-2 py-1 text-xs">
                            {(paramDef.options || []).map((o) => <option key={o} value={o}>{o}</option>)}
                          </select>
                        </div>
                      );
                    }
                    return (
                      <div key={pk}>
                        <label className="text-xs text-gray-600 block mb-1">{t(paramDef.labelKey)}</label>
                        <input type="number" value={val as number} min={paramDef.min} max={paramDef.max}
                          onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: parseInt(e.target.value) || (paramDef.default as number) } } })}
                          className="w-full border rounded px-2 py-1 text-xs" />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Run Test */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Play className="w-5 h-5 text-red-600" />
          {t('adag.runTest')}
        </h2>
        <div className="flex items-center gap-4 flex-wrap">
          <select value={selectedAttack} onChange={(e) => setSelectedAttack(e.target.value as ModuleKey)} className="border rounded-lg px-3 py-2 text-sm">
            {Object.entries(MODULE_DEFS).map(([key, def]) => (
              <option key={key} value={key}>{def.label}</option>
            ))}
          </select>
          <button
            onClick={runTest}
            disabled={running || (selectedAttack === 'TextHumanizer' && !textContent.trim())}
            className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg text-sm hover:bg-red-700 disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            {running ? t('adag.running') : t('adag.execute')}
          </button>
          <span className="text-xs text-gray-400">{t('adag.mediaHint')}</span>
        </div>
        {selectedAttack === 'TextHumanizer' && (
          <div className="mt-3">
            <label className="text-xs text-gray-600 block mb-1">{t('adag.textInput')}</label>
            <textarea value={textContent} onChange={(e) => setTextContent(e.target.value)} rows={4}
              placeholder={t('adag.textPlaceholder')} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
        )}
      </div>

      {/* Last run report */}
      {lastRun && (
        <div className={clsx('rounded-xl border p-6 mb-6',
          !lastEvaluable ? 'bg-gray-50 border-gray-200' : lastEvaded ? 'bg-red-50 border-red-200' : 'bg-green-50 border-green-200')}>
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-3">
            {!lastEvaluable ? <AlertTriangle className="w-5 h-5 text-gray-500" /> : lastEvaded ? <XCircle className="w-5 h-5 text-red-600" /> : <CheckCircle className="w-5 h-5 text-green-600" />}
            {t('adag.lastReport')} — {!lastEvaluable ? t('adag.attackFailed') : lastEvaded ? t('adag.defenseBreached') : t('adag.defenseHeld')}
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mb-3">
            <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colRunId')}</span><span className="font-mono text-xs">{lastRun.run_id}</span></div>
            <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colStatus')}</span>
              <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', STATUS_CLASS[lastRun.status])}>{t(STATUS_KEY[lastRun.status])}</span></div>
            <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colAttack')}</span><span className="font-medium">{runAttackNames(lastRun)}</span></div>
            <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colEvasion')}</span>
              <span className={clsx('font-bold', !lastEvaluable ? 'text-gray-500' : lastEvaded ? 'text-red-600' : 'text-green-600')}>
                {!lastEvaluable ? t('adag.notEvaluable') : lastEvaded ? t('adag.evaded') : t('adag.blocked')}
              </span></div>
          </div>
          {lastEvaluable ? (() => {
            const ev = lastEval as Extract<AdagEvaluation, { evaluable: true }>;
            return (
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
                <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colOriginal')}</span>
                  <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', verdictClass(ev.original_verdict))}>{ev.original_verdict ?? '—'}</span></div>
                <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.colPostAttack')}</span>
                  <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', verdictClass(ev.adversarial_verdict))}>{ev.adversarial_verdict ?? '—'}</span></div>
                <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.confBefore')} / {t('adag.confAfter')}</span>
                  <span className="font-mono">{fmtNum(ev.original_confidence)} → {fmtNum(ev.adversarial_confidence)}</span></div>
                <div className="bg-white/70 rounded-lg p-3"><span className="text-gray-500 block text-xs">{t('adag.quality')}</span>
                  <span className="font-mono text-xs">{Object.entries(ev.quality_metrics || {}).slice(0, 3).map(([k, v]) => `${k}=${fmtNum(v, 3)}`).join(' ') || '—'}</span></div>
                <div className="col-span-2 md:col-span-4 text-sm text-gray-700">
                  {lastEvaded
                    ? t('adag.recommendEvaded', { module: runAttackNames(lastRun) })
                    : t('adag.recommendBlocked', { module: runAttackNames(lastRun) })}
                </div>
              </div>
            );
          })() : (
            <div className="text-sm text-gray-700">
              <p className="font-mono text-xs text-red-700 mb-2">{runFailureReason(lastRun)}</p>
              <p>{t('adag.recommendFailed')}</p>
            </div>
          )}
        </div>
      )}

      {/* Results */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-yellow-600" />
            {t('adag.results')}
          </h2>
          <button onClick={loadResults} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
            <RefreshCw className="w-4 h-4" />
            {t('adag.refresh')}
          </button>
        </div>

        {/* Summary — values come straight from the API; nothing is computed here (ADR-021) */}
        {summary && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-4">
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className="text-2xl font-bold text-gray-800">{summary.total_tests}</p>
              <p className="text-xs text-gray-500">{t('adag.totalTests')}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className="text-2xl font-bold text-gray-800">{summary.evaluable_tests}</p>
              <p className="text-xs text-gray-500">{t('adag.evaluableTests')}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className="text-2xl font-bold text-gray-500">{summary.failed_tests}</p>
              <p className="text-xs text-gray-500">{t('adag.failedTests')}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className={clsx('text-2xl font-bold',
                summary.evasion_rate_pct === null ? 'text-gray-400' : summary.evasion_rate_pct > 50 ? 'text-red-600' : 'text-green-600')}>
                {fmtPct(summary.evasion_rate_pct)}
              </p>
              <p className="text-xs text-gray-500">
                {t('adag.evasionRate')}{summary.evasion_rate_pct === null && <> · {t('adag.noEvaluable')}</>}
              </p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className={clsx('text-sm font-bold', summary.most_vulnerable ? 'text-red-600' : 'text-gray-400')}>{summary.most_vulnerable ?? t('adag.none')}</p>
              <p className="text-xs text-gray-500">{t('adag.mostVulnerable')}</p>
            </div>
          </div>
        )}

        {results.length === 0 ? (
          <p className="text-sm text-gray-400 py-8 text-center">{t('adag.noResults')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colRunId')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colDate')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colAttack')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colStatus')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colOriginal')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colPostAttack')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colEvasion')}</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">{t('adag.colReason')}</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r) => {
                  const ev = r.evaluation;
                  const evaluable = !!ev && ev.evaluable;
                  const evaded = evaluable && (ev as Extract<AdagEvaluation, { evaluable: true }>).evasion_success;
                  const origV = evaluable ? (ev as Extract<AdagEvaluation, { evaluable: true }>).original_verdict ?? r.original_detection?.verdict : r.original_detection?.verdict;
                  const advV = evaluable ? (ev as Extract<AdagEvaluation, { evaluable: true }>).adversarial_verdict ?? r.adversarial_detection?.verdict : r.adversarial_detection?.verdict;
                  return (
                    <tr key={r.run_id} className="border-b hover:bg-gray-50 align-top">
                      <td className="py-2 px-3 font-mono text-xs">{r.run_id.slice(0, 8)}</td>
                      <td className="py-2 px-3 whitespace-nowrap">{r.created_at ? new Date(r.created_at).toLocaleString() : '—'}</td>
                      <td className="py-2 px-3">{runAttackNames(r)}</td>
                      <td className="py-2 px-3">
                        <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', STATUS_CLASS[r.status] || STATUS_CLASS.pending)}>{t(STATUS_KEY[r.status] || STATUS_KEY.pending)}</span>
                      </td>
                      <td className="py-2 px-3">
                        {origV ? <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', verdictClass(origV))}>{origV}</span> : <span className="text-gray-400">—</span>}
                      </td>
                      <td className="py-2 px-3">
                        {advV ? <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', verdictClass(advV))}>{advV}</span> : <span className="text-gray-400">—</span>}
                      </td>
                      <td className="py-2 px-3">
                        {!evaluable ? (
                          <span className="px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-500">{t('adag.notEvaluable')}</span>
                        ) : evaded ? (
                          <span className="px-2 py-0.5 rounded text-xs font-medium bg-red-100 text-red-700">{t('adag.evaded')}</span>
                        ) : (
                          <span className="px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-700">{t('adag.blocked')}</span>
                        )}
                      </td>
                      <td className="py-2 px-3 text-xs text-gray-500 max-w-xs truncate" title={runFailureReason(r)}>{runFailureReason(r) || ''}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
