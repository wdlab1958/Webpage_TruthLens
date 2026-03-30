import { useState, useEffect, useRef } from 'react';
import {
  Fingerprint,
  Loader2,
  RefreshCw,
  Upload,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  BarChart3,
  Layers,
  Activity,
  FileSearch,
  Info,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

/* ── Interfaces ──────────────────────────────────────────── */
interface ModelScore {
  model: string;
  score: number;
}

interface AttributionResult {
  attributed_model: string;
  confidence: number;
  forgery_risk: number;
  is_reliable: boolean;
  model_scores: Record<string, number>;
  freq_anomaly_detected: boolean;
  temporal_drift_score: number;
  evidence_layers: string[];
  noise_residual_hash: string;
  disclaimer: string;
}

interface AnalysisResponse {
  status: string;
  elapsed_sec: number;
  model_attribution: AttributionResult;
}

interface ProfileEntry {
  model: string;
  mu: number;
  sigma: number;
  cross_pattern_baseline: number;
  drift_range: [number, number];
}

/* ── Model metadata ──────────────────────────────────────── */
const MODEL_COLORS: Record<string, string> = {
  sora: '#6366f1',
  kling: '#06b6d4',
  runway_gen4: '#f59e0b',
  stable_diffusion_xl: '#ec4899',
  pika: '#10b981',
  unknown: '#6b7280',
};

const MODEL_LABELS: Record<string, string> = {
  sora: 'OpenAI Sora',
  kling: 'Kling (Kuaishou)',
  runway_gen4: 'Runway Gen-4',
  stable_diffusion_xl: 'Stable Diffusion XL',
  pika: 'Pika 2.0',
  unknown: 'Unknown',
};

/* ── Page Component ──────────────────────────────────────── */
export default function ModelFingerprinterPage() {
  const [status, setStatus] = useState<any>(null);
  const [profiles, setProfiles] = useState<ProfileEntry[]>([]);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [loading, setLoading] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetchStatus();
  }, []);

  const fetchStatus = async () => {
    try {
      setLoading(true);
      const [statusRes, profilesRes] = await Promise.all([
        api.get('/fingerprinter/status'),
        api.get('/fingerprinter/profiles'),
      ]);
      setStatus(statusRes.data);
      setProfiles(profilesRes.data.profiles ?? []);
    } catch (err) {
      toast.error(getErrorMessage(err, 'Module #39 상태 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyze = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      toast.error('분석할 미디어 파일을 선택하세요');
      return;
    }

    try {
      setAnalyzing(true);
      setResult(null);
      const form = new FormData();
      form.append('file', file);
      const res = await api.post('/fingerprinter/analyze', form, { timeout: 120000 });
      setResult(res.data);
      toast.success(`분석 완료: ${MODEL_LABELS[res.data.model_attribution?.attributed_model] ?? 'Unknown'}`);
    } catch (err) {
      toast.error(getErrorMessage(err, '핑거프린팅 분석 실패'));
    } finally {
      setAnalyzing(false);
    }
  };

  const attr = result?.model_attribution;
  const sortedScores = attr
    ? Object.entries(attr.model_scores)
        .sort(([, a], [, b]) => b - a)
        .map(([model, score]) => ({ model, score }))
    : [];

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Fingerprint className="w-7 h-7 text-indigo-500" />
            <div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                Model Fingerprinter
                <span className="ml-2 text-xs bg-indigo-100 dark:bg-indigo-900/30 text-indigo-600 dark:text-indigo-400 px-2 py-0.5 rounded-full">
                  Module #39
                </span>
              </h1>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                생성 AI 모델 핑거프린팅 — Sora · Kling · RunwayGen4 · SDXL · Pika 귀속 분석
              </p>
            </div>
          </div>
          <button onClick={fetchStatus}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Upload & Analyze */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
            <Upload className="w-5 h-5 text-blue-500" />
            미디어 분석
          </h2>
          <div className="flex flex-wrap items-end gap-4">
            <div className="flex-1 min-w-[250px]">
              <label className="block text-sm text-gray-600 dark:text-gray-400 mb-1">
                이미지 또는 영상 파일 선택
              </label>
              <input ref={fileRef} type="file"
                accept="image/*,video/*"
                className="block w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4
                  file:rounded-lg file:border-0 file:text-sm file:font-semibold
                  file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100
                  dark:file:bg-indigo-900/30 dark:file:text-indigo-400" />
            </div>
            <button onClick={handleAnalyze} disabled={analyzing}
              className={clsx(
                'flex items-center gap-2 px-6 py-2.5 rounded-lg font-medium transition',
                analyzing
                  ? 'bg-gray-200 dark:bg-gray-700 text-gray-400 cursor-not-allowed'
                  : 'bg-indigo-600 text-white hover:bg-indigo-700'
              )}>
              {analyzing ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileSearch className="w-4 h-4" />}
              {analyzing ? '분석 중...' : '핑거프린팅 분석'}
            </button>
          </div>
        </div>

        {/* Analysis Result */}
        {attr && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Attribution Summary */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Fingerprint className="w-5 h-5 text-indigo-500" />
                귀속 결과
              </h2>
              <div className="text-center mb-4">
                <div className="text-3xl font-bold" style={{ color: MODEL_COLORS[attr.attributed_model] ?? '#6366f1' }}>
                  {MODEL_LABELS[attr.attributed_model] ?? attr.attributed_model}
                </div>
                <div className="text-sm text-gray-500 mt-1">
                  신뢰도: <span className="font-bold text-lg">{(attr.confidence * 100).toFixed(1)}%</span>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3 text-center">
                <div className={clsx('rounded-lg p-3', attr.is_reliable
                  ? 'bg-green-50 dark:bg-green-900/20' : 'bg-red-50 dark:bg-red-900/20')}>
                  {attr.is_reliable
                    ? <ShieldCheck className="w-5 h-5 text-green-500 mx-auto mb-1" />
                    : <ShieldAlert className="w-5 h-5 text-red-500 mx-auto mb-1" />}
                  <div className="text-xs text-gray-500">신뢰성</div>
                  <div className={clsx('text-sm font-bold', attr.is_reliable ? 'text-green-600' : 'text-red-600')}>
                    {attr.is_reliable ? '신뢰 가능' : '주의 필요'}
                  </div>
                </div>
                <div className="rounded-lg p-3 bg-orange-50 dark:bg-orange-900/20">
                  <AlertTriangle className="w-5 h-5 text-orange-500 mx-auto mb-1" />
                  <div className="text-xs text-gray-500">위조 위험</div>
                  <div className="text-sm font-bold text-orange-600">
                    {(attr.forgery_risk * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded-lg p-3 bg-blue-50 dark:bg-blue-900/20">
                  <Activity className="w-5 h-5 text-blue-500 mx-auto mb-1" />
                  <div className="text-xs text-gray-500">시간 드리프트</div>
                  <div className="text-sm font-bold text-blue-600">
                    {(attr.temporal_drift_score * 100).toFixed(1)}%
                  </div>
                </div>
              </div>

              {attr.freq_anomaly_detected && (
                <div className="mt-3 p-2 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg text-xs text-yellow-700 dark:text-yellow-400 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" />
                  주파수 이상 감지: GAN 십자형 패턴 탐지됨
                </div>
              )}

              {/* Elapsed time */}
              <div className="mt-3 text-xs text-gray-400 text-right">
                분석 소요: {result?.elapsed_sec ?? 0}초 · Hash: {attr.noise_residual_hash?.slice(0, 12)}...
              </div>
            </div>

            {/* Model Scores Bar Chart */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-cyan-500" />
                모델별 FDR 점수
              </h2>
              <div className="space-y-3">
                {sortedScores.map(({ model, score }) => {
                  const maxScore = Math.max(...sortedScores.map(s => s.score), 0.01);
                  const pct = (score / maxScore) * 100;
                  return (
                    <div key={model} className="flex items-center gap-3">
                      <span className="text-sm text-gray-700 dark:text-gray-300 w-36 truncate">
                        {MODEL_LABELS[model] ?? model}
                      </span>
                      <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-5 overflow-hidden">
                        <div className="h-5 rounded-full transition-all duration-500"
                          style={{ width: `${pct}%`, backgroundColor: MODEL_COLORS[model] ?? '#6366f1' }} />
                      </div>
                      <span className="text-xs font-mono text-gray-500 w-16 text-right">
                        {score.toFixed(4)}
                      </span>
                    </div>
                  );
                })}
              </div>
              <div className="mt-4 pt-3 border-t border-gray-200 dark:border-gray-700">
                <p className="text-xs text-gray-400 flex items-center gap-1">
                  <Info className="w-3 h-3" />
                  FDR (Fréchet Distance Ratio) — 높을수록 해당 모델과의 유사도가 높음
                </p>
              </div>
            </div>

            {/* Evidence Layers */}
            <div className="lg:col-span-2 bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Layers className="w-5 h-5 text-violet-500" />
                근거 레이어 (Evidence Layers)
              </h2>
              <div className="flex flex-wrap gap-2">
                {(attr.evidence_layers ?? []).map((layer, i) => (
                  <span key={i} className="px-3 py-1.5 bg-violet-50 dark:bg-violet-900/20 text-violet-700 dark:text-violet-400 rounded-lg text-sm font-medium">
                    {layer}
                  </span>
                ))}
              </div>
              <div className="mt-4 p-3 bg-gray-50 dark:bg-gray-900 rounded-lg text-xs text-gray-500">
                {attr.disclaimer}
              </div>
            </div>
          </div>
        )}

        {/* Model Profiles */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
            <Fingerprint className="w-5 h-5 text-emerald-500" />
            등록된 생성 모델 프로파일 ({profiles.length}종)
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {profiles.map((p) => (
              <div key={p.model} className="rounded-lg border border-gray-200 dark:border-gray-700 p-4">
                <div className="font-semibold text-gray-800 dark:text-gray-200 text-sm mb-2"
                  style={{ color: MODEL_COLORS[p.model] }}>
                  {MODEL_LABELS[p.model] ?? p.model}
                </div>
                <div className="text-xs text-gray-500 space-y-1">
                  <div>μ: {p.mu?.toFixed(3) ?? '-'}</div>
                  <div>σ: {p.sigma?.toFixed(3) ?? '-'}</div>
                  <div>Cross: {p.cross_pattern_baseline?.toFixed(2) ?? '-'}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Sub-modules Status */}
        {status && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
            <h2 className="text-sm font-semibold text-gray-500 dark:text-gray-400 mb-3">서브모듈 상태</h2>
            <div className="flex flex-wrap gap-2">
              {(status.sub_modules ?? []).map((m: string) => (
                <span key={m} className="px-3 py-1 bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400 rounded-full text-xs font-medium">
                  ✓ {m}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
