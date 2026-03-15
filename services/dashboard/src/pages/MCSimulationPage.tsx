import { useState } from 'react';
import {
  Play,
  Loader2,
  CheckCircle,
  AlertTriangle,
  BarChart3,
  Target,
  Shield,
  Zap,
  TrendingUp,
  ChevronDown,
  ChevronUp,
  Check,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useT } from '../i18n';
import { mcSimApi, getErrorMessage } from '../services/api';

interface MethodResult {
  method: string;
  w_visual: number;
  w_audio: number;
  w_biological: number;
  f1_score: number;
  accuracy: number;
  fpr: number;
  uncertain_rate: number;
  mean_f1: number;
  std_f1: number;
  ci_lower: number;
  ci_upper: number;
  stability: number;
  reliability_score: number;
  reliability_grade: string;
  score_breakdown: {
    performance: number;
    robustness: number;
    reproducibility: number;
    consensus: number;
    cross_validation: number;
  };
}

interface SimulationResult {
  methods: MethodResult[];
  convergence: {
    level: string;
    range: { visual: number; audio: number; biological: number };
    max_range: number;
  };
  decision: {
    strategy: string;
    reason: string;
    recommended_weights: { w_visual: number; w_audio: number; w_biological: number };
    validation: { mean_f1: number; std_f1: number; ci_lower: number; ci_upper: number; stability: number };
  };
  vs_default: {
    current: { visual: number; audio: number; biological: number };
    current_mc_f1: number;
    improvement_pct: number;
  };
  config: { n_samples: number; step: number; mc_runs: number; noise_std: number };
  dataset_info: { total: number; fake: number; real: number; boundary: number };
  duration_ms: number;
  grid_search_combinations: number;
}

const METHOD_LABELS: Record<string, string> = {
  grid_search: 'Grid Search',
  optuna: 'Bayesian (Optuna TPE)',
  diff_evolution: 'Differential Evolution',
  monte_carlo: 'Monte Carlo',
};

const METHOD_ICONS: Record<string, React.ElementType> = {
  grid_search: BarChart3,
  optuna: Target,
  diff_evolution: Zap,
  monte_carlo: Shield,
};

const STRATEGY_LABELS: Record<string, string> = {
  CONSENSUS_MEAN: '합의 평균 (Consensus Mean)',
  ROBUSTNESS_PRIORITY: '강건성 우선 (Robustness Priority)',
  RELIABILITY_TOP: '최고 신뢰도 (Reliability Top)',
  META_ENSEMBLE: '메타 앙상블 (Meta-Ensemble)',
};

const GRADE_COLORS: Record<string, string> = {
  A: 'bg-green-100 text-green-800 border-green-300',
  B: 'bg-blue-100 text-blue-800 border-blue-300',
  C: 'bg-yellow-100 text-yellow-800 border-yellow-300',
  D: 'bg-orange-100 text-orange-800 border-orange-300',
  F: 'bg-red-100 text-red-800 border-red-300',
};

const CONV_COLORS: Record<string, string> = {
  HIGH: 'text-green-600 bg-green-50',
  MEDIUM: 'text-yellow-600 bg-yellow-50',
  LOW: 'text-red-600 bg-red-50',
};

export default function MCSimulationPage() {
  const t = useT();
  const [running, setRunning] = useState(false);
  const [applying, setApplying] = useState(false);
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [expandedMethod, setExpandedMethod] = useState<string | null>(null);

  // Config
  const [nSamples, setNSamples] = useState(500);
  const [step, setStep] = useState(0.05);
  const [mcRuns, setMcRuns] = useState(500);
  const [noiseStd, setNoiseStd] = useState(0.05);
  const [enabledMethods, setEnabledMethods] = useState<Record<string, boolean>>({
    grid_search: true,
    optuna: true,
    diff_evolution: true,
    monte_carlo: true,
  });
  const enabledCount = Object.values(enabledMethods).filter(Boolean).length;

  const toggleMethod = (key: string) => {
    setEnabledMethods((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (Object.values(next).every((v) => !v)) return prev;
      return next;
    });
  };

  const runSimulation = async () => {
    setRunning(true);
    setResult(null);
    try {
      const res = await mcSimApi.simulate({
        n_samples: nSamples,
        step,
        mc_runs: mcRuns,
        noise_std: noiseStd,
        enabled_methods: Object.entries(enabledMethods).filter(([, v]) => v).map(([k]) => k),
      });
      setResult(res.data);
      toast.success(t('mcSim.completed'));
    } catch (err) {
      toast.error(getErrorMessage(err, t('mcSim.failed')));
    } finally {
      setRunning(false);
    }
  };

  const applyWeights = async () => {
    if (!result) return;
    setApplying(true);
    try {
      const w = result.decision.recommended_weights;
      await mcSimApi.apply({ visual: w.w_visual, audio: w.w_audio, biological: w.w_biological });
      toast.success(t('mcSim.applied'));
    } catch (err) {
      toast.error(getErrorMessage(err, t('mcSim.applyFailed')));
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">{t('mcSim.title')}</h2>
          <p className="text-sm text-gray-500 mt-1">{t('mcSim.subtitle')}</p>
        </div>
      </div>

      {/* Config Panel */}
      <div className="bg-white rounded-xl shadow-sm border p-6">
        <h3 className="text-lg font-semibold mb-4">{t('mcSim.config')}</h3>
        <div className="grid grid-cols-4 gap-6">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">{t('mcSim.nSamples')}</label>
            <select value={nSamples} onChange={(e) => setNSamples(Number(e.target.value))}
              className="w-full border rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 outline-none">
              <option value={100}>100</option>
              <option value={300}>300</option>
              <option value={500}>500</option>
              <option value={1000}>1,000</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">{t('mcSim.gridStep')}</label>
            <select value={step} onChange={(e) => setStep(Number(e.target.value))}
              className="w-full border rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 outline-none">
              <option value={0.10}>0.10 (66 {t('mcSim.combos')})</option>
              <option value={0.05}>0.05 (231 {t('mcSim.combos')})</option>
              <option value={0.02}>0.02 (1,326 {t('mcSim.combos')})</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">{t('mcSim.mcRuns')}</label>
            <select value={mcRuns} onChange={(e) => setMcRuns(Number(e.target.value))}
              className="w-full border rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 outline-none">
              <option value={100}>100</option>
              <option value={500}>500</option>
              <option value={1000}>1,000</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">{t('mcSim.noiseStd')}</label>
            <select value={noiseStd} onChange={(e) => setNoiseStd(Number(e.target.value))}
              className="w-full border rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-primary-500 outline-none">
              <option value={0.02}>0.02 ({t('mcSim.low')})</option>
              <option value={0.05}>0.05 ({t('mcSim.medium')})</option>
              <option value={0.10}>0.10 ({t('mcSim.high')})</option>
            </select>
          </div>
        </div>

        {/* Method Enable/Disable Toggles */}
        <div className="mt-5 pt-5 border-t">
          <label className="block text-sm font-medium text-gray-700 mb-3">{t('mcSim.methodSelect')}</label>
          <div className="flex flex-wrap gap-3">
            {(['grid_search', 'optuna', 'diff_evolution', 'monte_carlo'] as const).map((key) => {
              const Icon = METHOD_ICONS[key];
              const enabled = enabledMethods[key];
              return (
                <button key={key} onClick={() => toggleMethod(key)}
                  className={`flex items-center gap-2 px-4 py-2 rounded-lg border-2 text-sm font-medium transition-all ${
                    enabled
                      ? 'border-primary-500 bg-primary-50 text-primary-700'
                      : 'border-gray-200 bg-gray-50 text-gray-400'
                  }`}>
                  <Icon className="w-4 h-4" />
                  {METHOD_LABELS[key]}
                  <span className={`w-2 h-2 rounded-full ${enabled ? 'bg-primary-500' : 'bg-gray-300'}`} />
                </button>
              );
            })}
          </div>
          <p className="text-xs text-gray-400 mt-2">{t('mcSim.methodSelectHint', { count: String(enabledCount) })}</p>
        </div>

        <div className="mt-6 flex items-center gap-4">
          <button onClick={runSimulation} disabled={running}
            className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 font-medium">
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {running ? t('mcSim.running') : t('mcSim.run')}
          </button>
          {result && (
            <span className="text-sm text-gray-500">
              {t('mcSim.elapsed')}: {(result.duration_ms / 1000).toFixed(1)}s
              · {result.grid_search_combinations} {t('mcSim.combos')}
              · {result.config.mc_runs} MC runs
            </span>
          )}
        </div>
      </div>

      {/* Results */}
      {result && (
        <>
          {/* Decision Card */}
          <div className="bg-gradient-to-r from-primary-50 to-blue-50 rounded-xl border border-primary-200 p-6">
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-2">
                  <CheckCircle className="w-5 h-5 text-primary-600" />
                  <h3 className="text-lg font-bold text-gray-900">{t('mcSim.recommendation')}</h3>
                  <span className="px-2 py-0.5 text-xs font-medium bg-primary-100 text-primary-700 rounded-full">
                    {STRATEGY_LABELS[result.decision.strategy] || result.decision.strategy}
                  </span>
                </div>
                <p className="text-sm text-gray-600 mb-4">{result.decision.reason}</p>

                <div className="grid grid-cols-3 gap-4 mb-4">
                  {(['w_visual', 'w_audio', 'w_biological'] as const).map((key) => {
                    const label = key.replace('w_', '');
                    const val = result.decision.recommended_weights[key];
                    const colors = { w_visual: 'bg-blue-500', w_audio: 'bg-green-500', w_biological: 'bg-purple-500' };
                    return (
                      <div key={key} className="bg-white rounded-lg p-3 border">
                        <p className="text-xs text-gray-500 capitalize">{label}</p>
                        <p className="text-2xl font-bold text-gray-900">{(val * 100).toFixed(1)}%</p>
                        <div className="w-full bg-gray-200 rounded-full h-2 mt-1">
                          <div className={`${colors[key]} h-2 rounded-full`} style={{ width: `${val * 100}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="flex items-center gap-6 text-sm">
                  <span className="text-gray-600">
                    MC F1: <strong>{result.decision.validation.mean_f1.toFixed(4)}</strong>
                    <span className="text-gray-400"> ±{result.decision.validation.std_f1.toFixed(4)}</span>
                  </span>
                  <span className="text-gray-600">
                    90% CI: [{result.decision.validation.ci_lower.toFixed(4)}, {result.decision.validation.ci_upper.toFixed(4)}]
                  </span>
                  <span className={result.vs_default.improvement_pct >= 0 ? 'text-green-600' : 'text-red-600'}>
                    <TrendingUp className="w-3 h-3 inline" />
                    {' '}{result.vs_default.improvement_pct >= 0 ? '+' : ''}{result.vs_default.improvement_pct.toFixed(2)}%
                    {' '}{t('mcSim.vsDefault')}
                  </span>
                </div>
              </div>

              <button onClick={applyWeights} disabled={applying}
                className="flex items-center gap-2 px-5 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 font-medium shrink-0 ml-4">
                {applying ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                {t('mcSim.apply')}
              </button>
            </div>
          </div>

          {/* Convergence + Dataset Info */}
          <div className="grid grid-cols-2 gap-6">
            <div className="bg-white rounded-xl shadow-sm border p-5">
              <h4 className="text-sm font-semibold text-gray-700 mb-3">{t('mcSim.convergence')}</h4>
              <div className="flex items-center gap-3 mb-3">
                <span className={`px-3 py-1 rounded-full text-sm font-bold ${CONV_COLORS[result.convergence.level] || 'text-gray-600 bg-gray-50'}`}>
                  {result.convergence.level}
                </span>
                <span className="text-sm text-gray-500">
                  {t('mcSim.maxRange')}: {(result.convergence.max_range * 100).toFixed(1)}%
                </span>
              </div>
              <div className="space-y-2">
                {(['visual', 'audio', 'biological'] as const).map((k) => (
                  <div key={k} className="flex items-center gap-2">
                    <span className="text-xs text-gray-500 w-20 capitalize">{k}</span>
                    <div className="flex-1 bg-gray-100 rounded-full h-2">
                      <div className={`h-2 rounded-full ${
                        (result.convergence.range[k] || 0) <= 0.03 ? 'bg-green-500' :
                        (result.convergence.range[k] || 0) <= 0.08 ? 'bg-yellow-500' : 'bg-red-500'
                      }`} style={{ width: `${Math.min(100, (result.convergence.range[k] || 0) * 1000)}%` }} />
                    </div>
                    <span className="text-xs text-gray-500 w-12 text-right">
                      ±{((result.convergence.range[k] || 0) * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="bg-white rounded-xl shadow-sm border p-5">
              <h4 className="text-sm font-semibold text-gray-700 mb-3">{t('mcSim.datasetInfo')}</h4>
              <div className="grid grid-cols-2 gap-3">
                <div className="bg-gray-50 rounded-lg p-3">
                  <p className="text-xs text-gray-500">{t('mcSim.totalSamples')}</p>
                  <p className="text-xl font-bold text-gray-900">{result.dataset_info.total}</p>
                </div>
                <div className="bg-red-50 rounded-lg p-3">
                  <p className="text-xs text-gray-500">FAKE</p>
                  <p className="text-xl font-bold text-red-600">{result.dataset_info.fake}</p>
                </div>
                <div className="bg-green-50 rounded-lg p-3">
                  <p className="text-xs text-gray-500">REAL</p>
                  <p className="text-xl font-bold text-green-600">{result.dataset_info.real}</p>
                </div>
                <div className="bg-yellow-50 rounded-lg p-3">
                  <p className="text-xs text-gray-500">Boundary</p>
                  <p className="text-xl font-bold text-yellow-600">{result.dataset_info.boundary}</p>
                </div>
              </div>
            </div>
          </div>

          {/* Method Comparison Table */}
          <div className="bg-white rounded-xl shadow-sm border overflow-hidden">
            <div className="px-6 py-4 border-b">
              <h3 className="text-lg font-semibold text-gray-900">{t('mcSim.methodComparison')}</h3>
            </div>
            <table className="w-full">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('mcSim.method')}</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Visual</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Audio</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Bio</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">F1</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">MC F1</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">{t('mcSim.stability')}</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">{t('mcSim.reliability')}</th>
                  <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">{t('mcSim.grade')}</th>
                  <th className="px-4 py-3 w-8"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {result.methods.map((m, idx) => {
                  const Icon = METHOD_ICONS[m.method] || BarChart3;
                  const isExpanded = expandedMethod === m.method;
                  const isRecommended = m.w_visual === result.decision.recommended_weights.w_visual
                    && m.w_audio === result.decision.recommended_weights.w_audio
                    && m.w_biological === result.decision.recommended_weights.w_biological;
                  return (
                    <tr key={m.method} className={`${isRecommended ? 'bg-primary-50/50' : 'hover:bg-gray-50'}`}>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <Icon className="w-4 h-4 text-gray-400" />
                          <span className="text-sm font-medium">{METHOD_LABELS[m.method] || m.method}</span>
                          {isRecommended && <span className="text-[10px] px-1.5 py-0.5 bg-primary-100 text-primary-700 rounded">PICK</span>}
                          {idx === 0 && <span className="text-[10px] px-1.5 py-0.5 bg-yellow-100 text-yellow-700 rounded">#1</span>}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-center text-sm">{(m.w_visual * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 text-center text-sm">{(m.w_audio * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 text-center text-sm">{(m.w_biological * 100).toFixed(0)}%</td>
                      <td className="px-4 py-3 text-center text-sm font-mono">{m.f1_score.toFixed(4)}</td>
                      <td className="px-4 py-3 text-center text-sm font-mono">
                        {m.mean_f1?.toFixed(4) || '-'}
                        {m.std_f1 ? <span className="text-gray-400 text-xs"> ±{m.std_f1.toFixed(4)}</span> : null}
                      </td>
                      <td className="px-4 py-3 text-center text-sm">
                        {m.stability ? (
                          <span className={m.stability >= 0.99 ? 'text-green-600' : m.stability >= 0.97 ? 'text-yellow-600' : 'text-red-600'}>
                            {(m.stability * 100).toFixed(2)}%
                          </span>
                        ) : '-'}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className="text-sm font-bold">{m.reliability_score}</span>
                        <span className="text-xs text-gray-400">/100</span>
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className={`px-2 py-0.5 text-xs font-bold rounded border ${GRADE_COLORS[m.reliability_grade] || 'bg-gray-100 text-gray-600'}`}>
                          {m.reliability_grade}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <button onClick={() => setExpandedMethod(isExpanded ? null : m.method)}
                          className="p-1 hover:bg-gray-100 rounded">
                          {isExpanded ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {/* Expanded detail */}
            {expandedMethod && (() => {
              const m = result.methods.find((x) => x.method === expandedMethod);
              if (!m) return null;
              const bd = m.score_breakdown;
              const bars = [
                { label: t('mcSim.scorePerf'), val: bd.performance, max: 30, color: 'bg-blue-500' },
                { label: t('mcSim.scoreRobust'), val: bd.robustness, max: 25, color: 'bg-green-500' },
                { label: t('mcSim.scoreRepro'), val: bd.reproducibility, max: 20, color: 'bg-purple-500' },
                { label: t('mcSim.scoreConsensus'), val: bd.consensus, max: 15, color: 'bg-yellow-500' },
                { label: t('mcSim.scoreCV'), val: bd.cross_validation, max: 10, color: 'bg-red-500' },
              ];
              return (
                <div className="px-6 py-4 bg-gray-50 border-t">
                  <h4 className="text-sm font-semibold text-gray-700 mb-3">
                    {METHOD_LABELS[m.method]} - {t('mcSim.scoreBreakdown')}
                  </h4>
                  <div className="grid grid-cols-5 gap-4">
                    {bars.map((b) => (
                      <div key={b.label}>
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-xs text-gray-500">{b.label}</span>
                          <span className="text-xs font-bold">{b.val.toFixed(1)}/{b.max}</span>
                        </div>
                        <div className="bg-gray-200 rounded-full h-2">
                          <div className={`${b.color} h-2 rounded-full`} style={{ width: `${(b.val / b.max) * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="mt-3 flex gap-6 text-xs text-gray-500">
                    <span>FPR: {(m.fpr * 100).toFixed(1)}%</span>
                    <span>Uncertain: {(m.uncertain_rate * 100).toFixed(1)}%</span>
                    {m.ci_lower != null && <span>90% CI: [{m.ci_lower.toFixed(4)}, {m.ci_upper.toFixed(4)}]</span>}
                  </div>
                </div>
              );
            })()}
          </div>

          {/* Default Comparison */}
          <div className="bg-white rounded-xl shadow-sm border p-5">
            <h4 className="text-sm font-semibold text-gray-700 mb-3">{t('mcSim.defaultComparison')}</h4>
            <div className="flex items-center gap-8">
              <div className="flex-1">
                <p className="text-xs text-gray-500 mb-1">{t('mcSim.currentDefault')}</p>
                <p className="text-sm font-mono">
                  V={result.vs_default.current.visual} A={result.vs_default.current.audio} B={result.vs_default.current.biological}
                </p>
                <p className="text-sm text-gray-500 mt-1">MC F1: {result.vs_default.current_mc_f1.toFixed(4)}</p>
              </div>
              <div className="text-center px-6">
                <AlertTriangle className="w-5 h-5 text-gray-300 mx-auto" />
                <p className="text-xs text-gray-400 mt-1">vs</p>
              </div>
              <div className="flex-1">
                <p className="text-xs text-gray-500 mb-1">{t('mcSim.optimized')}</p>
                <p className="text-sm font-mono">
                  V={result.decision.recommended_weights.w_visual.toFixed(2)}{' '}
                  A={result.decision.recommended_weights.w_audio.toFixed(2)}{' '}
                  B={result.decision.recommended_weights.w_biological.toFixed(2)}
                </p>
                <p className="text-sm mt-1">
                  MC F1: <strong>{result.decision.validation.mean_f1.toFixed(4)}</strong>
                  <span className={`ml-2 font-bold ${result.vs_default.improvement_pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                    ({result.vs_default.improvement_pct >= 0 ? '+' : ''}{result.vs_default.improvement_pct.toFixed(2)}%)
                  </span>
                </p>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
