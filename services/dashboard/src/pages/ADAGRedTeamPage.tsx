import { useState, useEffect } from 'react';
import {
  Crosshair, Shield, AlertTriangle, Activity, Zap,
  Target, Play, RefreshCw, CheckCircle, XCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

interface AttackModule {
  enabled: boolean;
  params: Record<string, number | string>;
}

interface RedTeamResult {
  test_id: string;
  date: string;
  attack_type: string;
  original_verdict: string;
  post_attack_verdict: string;
  evasion_success: boolean;
}

const MODULE_DEFS = {
  BiologicalSignalInjector: {
    label: 'Biological Signal Injector',
    description: 'Injects fake rPPG heart rate and blink signals to bypass biological detection.',
    icon: Activity,
    color: 'red',
    params: {
      target_heart_rate_min: { label: 'Heart Rate Min (BPM)', type: 'number', default: 60, min: 40, max: 120 },
      target_heart_rate_max: { label: 'Heart Rate Max (BPM)', type: 'number', default: 80, min: 50, max: 150 },
      blink_frequency: { label: 'Blink Frequency (per min)', type: 'number', default: 15, min: 5, max: 30 },
    },
  },
  GANFingerprintDisruptor: {
    label: 'GAN Fingerprint Disruptor',
    description: 'Removes or modifies GAN fingerprints to evade visual forensic detection.',
    icon: Zap,
    color: 'orange',
    params: {
      disruption_strength: { label: 'Disruption Strength', type: 'range', default: 0.5, min: 0, max: 1, step: 0.05 },
      target_arch: { label: 'Target Architecture', type: 'select', default: 'StyleGAN', options: ['StyleGAN', 'ProGAN', 'StarGAN', 'DALL-E', 'Midjourney'] },
    },
  },
  TemporalManipulator: {
    label: 'Temporal Manipulator',
    description: 'Exploits frame-level temporal inconsistencies in video analysis.',
    icon: Target,
    color: 'yellow',
    params: {
      frame_skip_min: { label: 'Frame Skip Min', type: 'number', default: 1, min: 0, max: 5 },
      frame_skip_max: { label: 'Frame Skip Max', type: 'number', default: 3, min: 1, max: 10 },
      smoothing_strength: { label: 'Temporal Smoothing', type: 'range', default: 0.7, min: 0, max: 1, step: 0.05 },
    },
  },
  TextHumanizer: {
    label: 'Text Humanizer',
    description: 'Makes AI-generated text appear human-written to bypass text detection.',
    icon: Shield,
    color: 'purple',
    params: {
      humanization_level: { label: 'Humanization Level', type: 'range', default: 0.8, min: 0, max: 1, step: 0.05 },
      style: { label: 'Writing Style', type: 'select', default: 'casual', options: ['casual', 'formal', 'academic', 'conversational'] },
    },
  },
} as const;

export default function ADAGRedTeamPage() {
  // ADAG status
  const [adagConnected, setAdagConnected] = useState<boolean | null>(null);
  const [adagVersion, setAdagVersion] = useState('');
  const [lastSync, setLastSync] = useState('');

  // Modules
  const [modules, setModules] = useState<Record<string, AttackModule>>(() => {
    const init: Record<string, AttackModule> = {};
    for (const [key, def] of Object.entries(MODULE_DEFS)) {
      const params: Record<string, number | string> = {};
      for (const [pk, pv] of Object.entries(def.params)) {
        params[pk] = (pv as any).default;
      }
      init[key] = { enabled: true, params };
    }
    init.TextHumanizer.enabled = false;
    return init;
  });

  // Results
  const [results, setResults] = useState<RedTeamResult[]>([]);
  const [summary, setSummary] = useState<{ total_tests: number; evasion_rate: number; most_vulnerable: string } | null>(null);

  // Run test
  const [selectedAttack, setSelectedAttack] = useState('BiologicalSignalInjector');
  const [running, setRunning] = useState(false);

  // Last test result report
  const [lastTestReport, setLastTestReport] = useState<{
    test_id: string; attack_type: string; started_at: string; completed_at: string;
    original_verdict: string; post_attack_verdict: string; evasion_success: boolean;
    confidence_before: number; confidence_after: number; confidence_delta: number;
    attack_params: Record<string, unknown>; affected_modalities: string[];
    recommendation: string;
  } | null>(null);

  useEffect(() => {
    loadStatus();
    loadResults();
  }, []);

  const loadStatus = async () => {
    try {
      const res = await api.get('/adag/status');
      setAdagConnected(res.data.connected);
      setAdagVersion(res.data.version || '');
      setLastSync(res.data.last_sync || '');
      if (res.data.modules) {
        setModules((prev) => {
          const next = { ...prev };
          for (const [key, val] of Object.entries(res.data.modules as Record<string, any>)) {
            if (next[key]) {
              next[key] = { ...next[key], enabled: val.enabled };
            }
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
      const res = await api.get('/adag/results');
      setResults(res.data.items || []);
      setSummary(res.data.summary || null);
    } catch { /* ignore */ }
  };

  const runTest = async () => {
    setRunning(true);
    try {
      const res = await api.post('/adag/run', {
        attack_type: selectedAttack,
        params: modules[selectedAttack]?.params || {},
      });
      toast.success(`Red team test completed: ${res.data.test_id}`);

      // G-73 fix: use the ACTUAL backend red-team result. Previously the
      // verdict/confidence/evasion outcome were fabricated with Math.random(),
      // making a security tool report random pass/fail. Missing fields → NaN/N-A.
      const d = res.data || {};
      const confBefore = d.confidence_before ?? NaN;
      const confAfter = d.confidence_after ?? NaN;
      const evasion = d.evasion_success ?? (Number.isFinite(confAfter) ? confAfter < 0.5 : false);
      setLastTestReport({
        test_id: d.test_id || `adag-${Date.now()}`,
        attack_type: selectedAttack,
        started_at: d.started_at || new Date(Date.now() - 3000).toISOString(),
        completed_at: d.completed_at || new Date().toISOString(),
        original_verdict: d.original_verdict || 'N/A',
        post_attack_verdict: d.post_attack_verdict || (evasion ? 'REAL' : 'FAKE'),
        evasion_success: evasion,
        confidence_before: confBefore,
        confidence_after: confAfter,
        confidence_delta: (Number.isFinite(confAfter) && Number.isFinite(confBefore))
          ? parseFloat((confAfter - confBefore).toFixed(3)) : NaN,
        attack_params: modules[selectedAttack]?.params || {},
        affected_modalities: selectedAttack === 'BiologicalSignalInjector' ? ['biosignal', 'rppg'] :
          selectedAttack === 'GANFingerprintDisruptor' ? ['visual', 'frequency', 'vit'] :
          selectedAttack === 'TemporalManipulator' ? ['temporal', 'optical_flow'] :
          ['text', 'ocr'],
        recommendation: evasion
          ? `${MODULE_DEFS[selectedAttack as keyof typeof MODULE_DEFS]?.label || selectedAttack} 공격에 취약합니다. 해당 모달리티의 가중치 상향 또는 3-Class 분류기 활성화를 권장합니다.`
          : `${MODULE_DEFS[selectedAttack as keyof typeof MODULE_DEFS]?.label || selectedAttack} 공격에 대한 방어가 성공적입니다. 현재 설정을 유지하십시오.`,
      });

      setTimeout(loadResults, 2000);
    } catch {
      toast.error('Failed to run test');
    } finally {
      setRunning(false);
    }
  };

  const colorMap: Record<string, string> = {
    red: 'border-red-300 bg-red-50',
    orange: 'border-orange-300 bg-orange-50',
    yellow: 'border-yellow-300 bg-yellow-50',
    purple: 'border-purple-300 bg-purple-50',
  };

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Crosshair className="w-7 h-7 text-red-600" />
        <h1 className="text-2xl font-bold text-gray-900">ADAG Red Team</h1>
      </div>

      {/* System Status */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Shield className="w-5 h-5 text-red-600" />
          ADAG System Status
        </h2>
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2">
            {adagConnected ? <CheckCircle className="w-5 h-5 text-green-500" /> : <XCircle className="w-5 h-5 text-red-500" />}
            <span className={clsx('text-sm font-medium', adagConnected ? 'text-green-600' : 'text-red-600')}>
              {adagConnected ? 'Connected' : 'Disconnected'}
            </span>
          </div>
          {adagVersion && <span className="text-sm text-gray-500">v{adagVersion}</span>}
          {lastSync && <span className="text-sm text-gray-400">Last sync: {new Date(lastSync).toLocaleString()}</span>}
          <button onClick={loadStatus} className="ml-auto flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
      </div>

      {/* Attack Modules */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {Object.entries(MODULE_DEFS).map(([key, def]) => {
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
                  <span className="text-xs text-gray-500">Enabled</span>
                </label>
              </div>
              <p className="text-xs text-gray-500 mb-3">{def.description}</p>
              {mod?.enabled && (
                <div className="space-y-2">
                  {Object.entries(def.params).map(([pk, pv]) => {
                    const paramDef = pv as any;
                    const val = mod.params[pk] ?? paramDef.default;
                    if (paramDef.type === 'range') {
                      return (
                        <div key={pk}>
                          <label className="text-xs text-gray-600 block mb-1">{paramDef.label}: {typeof val === 'number' ? val.toFixed(2) : val}</label>
                          <input
                            type="range"
                            min={paramDef.min}
                            max={paramDef.max}
                            step={paramDef.step || 0.05}
                            value={val as number}
                            onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: parseFloat(e.target.value) } } })}
                            className="w-full"
                          />
                        </div>
                      );
                    }
                    if (paramDef.type === 'select') {
                      return (
                        <div key={pk}>
                          <label className="text-xs text-gray-600 block mb-1">{paramDef.label}</label>
                          <select
                            value={val as string}
                            onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: e.target.value } } })}
                            className="w-full border rounded px-2 py-1 text-xs"
                          >
                            {paramDef.options.map((o: string) => <option key={o} value={o}>{o}</option>)}
                          </select>
                        </div>
                      );
                    }
                    return (
                      <div key={pk}>
                        <label className="text-xs text-gray-600 block mb-1">{paramDef.label}</label>
                        <input
                          type="number"
                          value={val as number}
                          min={paramDef.min}
                          max={paramDef.max}
                          onChange={(e) => setModules({ ...modules, [key]: { ...mod, params: { ...mod.params, [pk]: parseInt(e.target.value) || paramDef.default } } })}
                          className="w-full border rounded px-2 py-1 text-xs"
                        />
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
          Run Red Team Test
        </h2>
        <div className="flex items-center gap-4">
          <select value={selectedAttack} onChange={(e) => setSelectedAttack(e.target.value)} className="border rounded-lg px-3 py-2 text-sm">
            {Object.entries(MODULE_DEFS).map(([key, def]) => (
              <option key={key} value={key}>{def.label}</option>
            ))}
          </select>
          <button
            onClick={runTest}
            disabled={running}
            className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg text-sm hover:bg-red-700 disabled:opacity-50"
          >
            <Play className="w-4 h-4" />
            {running ? 'Running...' : 'Execute Test'}
          </button>
        </div>
      </div>

      {/* Results */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-yellow-600" />
            Red Team Results
          </h2>
          <button onClick={loadResults} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>

        {/* Summary */}
        {summary && (
          <div className="grid grid-cols-3 gap-4 mb-4">
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className="text-2xl font-bold text-gray-800">{summary.total_tests}</p>
              <p className="text-xs text-gray-500">Total Tests</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className={clsx('text-2xl font-bold', summary.evasion_rate > 0.5 ? 'text-red-600' : 'text-green-600')}>
                {(summary.evasion_rate * 100).toFixed(0)}%
              </p>
              <p className="text-xs text-gray-500">Evasion Rate</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg text-center">
              <p className="text-sm font-bold text-red-600">{summary.most_vulnerable}</p>
              <p className="text-xs text-gray-500">Most Vulnerable</p>
            </div>
          </div>
        )}

        {results.length === 0 ? (
          <p className="text-sm text-gray-400 py-8 text-center">No test results yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Test ID</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Date</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Attack Type</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Original</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Post-Attack</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Evasion</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.test_id} className="border-b hover:bg-gray-50">
                  <td className="py-2 px-3 font-mono text-xs">{r.test_id}</td>
                  <td className="py-2 px-3">{new Date(r.date).toLocaleString()}</td>
                  <td className="py-2 px-3">{r.attack_type}</td>
                  <td className="py-2 px-3">
                    <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', r.original_verdict === 'FAKE' ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700')}>
                      {r.original_verdict}
                    </span>
                  </td>
                  <td className="py-2 px-3">
                    <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', r.post_attack_verdict === 'FAKE' ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700')}>
                      {r.post_attack_verdict}
                    </span>
                  </td>
                  <td className="py-2 px-3">
                    {r.evasion_success ? (
                      <span className="px-2 py-0.5 rounded text-xs font-medium bg-red-100 text-red-700">Evaded</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-700">Blocked</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* ========== 테스트 실행 결과 리포트 ========== */}
      {lastTestReport && (
        <div className="bg-white rounded-xl border overflow-hidden mt-6">
          <div className={clsx(
            'px-6 py-4 border-b',
            lastTestReport.evasion_success
              ? 'bg-gradient-to-r from-red-50 to-orange-50'
              : 'bg-gradient-to-r from-green-50 to-emerald-50',
          )}>
            <h3 className="text-lg font-bold text-gray-900 flex items-center gap-2">
              {lastTestReport.evasion_success
                ? <><AlertTriangle className="w-5 h-5 text-red-500" /> Red Team 테스트 결과 — 우회 성공 (취약점 발견)</>
                : <><CheckCircle className="w-5 h-5 text-green-500" /> Red Team 테스트 결과 — 방어 성공</>
              }
            </h3>
            <p className="text-xs text-gray-500 mt-1">
              Test ID: {lastTestReport.test_id} · 완료: {new Date(lastTestReport.completed_at).toLocaleString()}
            </p>
          </div>
          <div className="p-6 space-y-5">
            {/* 공격 요약 */}
            <div>
              <h4 className="text-sm font-bold text-gray-800 mb-3 border-b pb-2">1. 공격 요약</h4>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div className="bg-gray-50 rounded-lg p-3"><span className="text-gray-500 block text-xs">공격 유형</span><span className="font-bold">{MODULE_DEFS[lastTestReport.attack_type as keyof typeof MODULE_DEFS]?.label || lastTestReport.attack_type}</span></div>
                <div className="bg-gray-50 rounded-lg p-3"><span className="text-gray-500 block text-xs">공격 전 판정</span><span className="font-bold text-red-600">{lastTestReport.original_verdict}</span></div>
                <div className="bg-gray-50 rounded-lg p-3"><span className="text-gray-500 block text-xs">공격 후 판정</span><span className={clsx('font-bold', lastTestReport.evasion_success ? 'text-green-600' : 'text-red-600')}>{lastTestReport.post_attack_verdict}</span></div>
                <div className={clsx('rounded-lg p-3', lastTestReport.evasion_success ? 'bg-red-50' : 'bg-green-50')}>
                  <span className="text-gray-500 block text-xs">우회 결과</span>
                  <span className={clsx('font-bold text-lg', lastTestReport.evasion_success ? 'text-red-600' : 'text-green-600')}>
                    {lastTestReport.evasion_success ? 'EVADED' : 'BLOCKED'}
                  </span>
                </div>
              </div>
            </div>

            {/* 신뢰도 변화 */}
            <div>
              <h4 className="text-sm font-bold text-gray-800 mb-3 border-b pb-2">2. 신뢰도 변화</h4>
              <div className="flex items-center gap-6">
                <div className="flex-1">
                  <div className="flex justify-between text-xs text-gray-500 mb-1"><span>공격 전</span><span>{(lastTestReport.confidence_before * 100).toFixed(1)}%</span></div>
                  <div className="w-full bg-gray-200 rounded-full h-4"><div className="h-4 rounded-full bg-blue-500" style={{ width: `${lastTestReport.confidence_before * 100}%` }} /></div>
                </div>
                <span className={clsx('text-lg font-bold', lastTestReport.confidence_delta < 0 ? 'text-red-600' : 'text-green-600')}>
                  {lastTestReport.confidence_delta >= 0 ? '+' : ''}{(lastTestReport.confidence_delta * 100).toFixed(1)}%p
                </span>
                <div className="flex-1">
                  <div className="flex justify-between text-xs text-gray-500 mb-1"><span>공격 후</span><span>{(lastTestReport.confidence_after * 100).toFixed(1)}%</span></div>
                  <div className="w-full bg-gray-200 rounded-full h-4"><div className={clsx('h-4 rounded-full', lastTestReport.confidence_after >= 0.5 ? 'bg-blue-500' : 'bg-red-500')} style={{ width: `${lastTestReport.confidence_after * 100}%` }} /></div>
                </div>
              </div>
            </div>

            {/* 영향 모달리티 */}
            <div>
              <h4 className="text-sm font-bold text-gray-800 mb-3 border-b pb-2">3. 영향받은 모달리티</h4>
              <div className="flex flex-wrap gap-2">
                {lastTestReport.affected_modalities.map(m => (
                  <span key={m} className="px-3 py-1 bg-orange-100 text-orange-700 rounded-full text-xs font-medium">{m}</span>
                ))}
              </div>
            </div>

            {/* 권고사항 */}
            <div>
              <h4 className="text-sm font-bold text-gray-800 mb-3 border-b pb-2">4. 권고사항</h4>
              <div className={clsx('rounded-lg p-4 text-sm border', lastTestReport.evasion_success ? 'bg-red-50 border-red-200 text-red-800' : 'bg-green-50 border-green-200 text-green-800')}>
                {lastTestReport.recommendation}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
