import { useState, useEffect } from 'react';
import {
  BrainCircuit,
  Loader2,
  RefreshCw,
  Eye,
  BarChart3,
  Target,
  Layers,
  FileSearch,
  ShieldCheck,
  ShieldAlert,
  ShieldQuestion,
  Info,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

/* ── Interfaces ──────────────────────────────────────────── */
interface ShapFeature {
  feature: string;
  value: number;
  impact: number;
}

interface ModuleContribution {
  module: string;
  contribution: number;
  color: string;
}

interface BayesianUncertainty {
  module: string;
  mean: number;
  std: number;
  ci_lower: number;
  ci_upper: number;
}

interface GradCAMRegion {
  x: number;
  y: number;
  intensity: number;
}

interface XAIAnalysis {
  id: string;
  analysis_id: string;
  created_at: string;
  verdict?: string;
  confidence?: number;
  file_name?: string;
  shap_features: ShapFeature[];
  gradcam_regions: GradCAMRegion[];
  gradcam_image_url: string | null;
  bayesian: BayesianUncertainty[];
  module_contributions: ModuleContribution[];
  overall_confidence: number;
}

interface XAIData {
  analyses: XAIAnalysis[];
  total: number;
}

/* ── Helpers ─────────────────────────────────────────────── */
const verdictMeta: Record<string, { label: string; color: string; bg: string; Icon: typeof ShieldCheck }> = {
  REAL: { label: 'REAL', color: 'text-green-600 dark:text-green-400', bg: 'bg-green-100 dark:bg-green-900/30', Icon: ShieldCheck },
  FAKE: { label: 'FAKE', color: 'text-red-600 dark:text-red-400', bg: 'bg-red-100 dark:bg-red-900/30', Icon: ShieldAlert },
  UNCERTAIN: { label: 'UNCERTAIN', color: 'text-yellow-600 dark:text-yellow-400', bg: 'bg-yellow-100 dark:bg-yellow-900/30', Icon: ShieldQuestion },
};

function VerdictBadge({ verdict }: { verdict?: string }) {
  const v = verdictMeta[(verdict ?? '').toUpperCase()] ?? verdictMeta.UNCERTAIN;
  return (
    <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold', v.bg, v.color)}>
      <v.Icon className="w-3 h-3" />
      {v.label}
    </span>
  );
}

/* ── Page Component ──────────────────────────────────────── */
export default function XAIDeepDivePage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<XAIData | null>(null);
  const [selectedAnalysis, setSelectedAnalysis] = useState<XAIAnalysis | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/xai/deep-dive');
      setData(res.data);
      if (res.data.analyses?.length > 0) {
        setSelectedAnalysis(res.data.analyses[0]);
      }
    } catch (err) {
      toast.error(getErrorMessage(err, 'XAI 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const maxContribution = (items: ModuleContribution[]) =>
    Math.max(...items.map((m) => Math.abs(m.contribution)), 0.01);

  /* ── Loading ── */
  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-violet-500" />
      </div>
    );
  }

  /* ── Empty state ── */
  if (!data?.analyses?.length) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
        <div className="max-w-7xl mx-auto">
          <Header onRefresh={fetchData} />
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-16 text-center mt-6">
            <FileSearch className="w-16 h-16 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
            <h3 className="text-lg font-semibold text-gray-700 dark:text-gray-300 mb-2">
              분석 결과가 없습니다
            </h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 max-w-md mx-auto">
              딥페이크 탐지를 먼저 실행하세요. 분석이 완료되면 XAI 심층 분석 결과가 여기에 표시됩니다.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        <Header onRefresh={fetchData} />

        {/* ── Analysis Selector ── */}
        <div className="flex gap-2 mb-6 overflow-x-auto pb-2">
          {data.analyses.map((a) => (
            <button
              key={a.id}
              onClick={() => setSelectedAnalysis(a)}
              className={clsx(
                'flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm whitespace-nowrap border transition',
                selectedAnalysis?.id === a.id
                  ? 'bg-violet-600 text-white border-violet-600 shadow-md'
                  : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 border-gray-200 dark:border-gray-700 hover:border-violet-400'
              )}
            >
              <VerdictBadge verdict={selectedAnalysis?.id === a.id ? undefined : a.verdict} />
              <span className="truncate max-w-[180px]">{a.analysis_id}</span>
            </button>
          ))}
        </div>

        {selectedAnalysis && (
          <>
            {/* ── Summary Banner ── */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 mb-6 flex flex-wrap items-center gap-6">
              <div className="flex items-center gap-2">
                <VerdictBadge verdict={selectedAnalysis.verdict} />
                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  {selectedAnalysis.file_name ?? selectedAnalysis.analysis_id}
                </span>
              </div>
              <div className="text-sm text-gray-500 dark:text-gray-400">
                신뢰도: <span className="font-bold text-violet-500">{((selectedAnalysis.overall_confidence ?? 0) * 100).toFixed(1)}%</span>
              </div>
              <div className="text-xs text-gray-400">
                {selectedAnalysis.created_at ? new Date(selectedAnalysis.created_at).toLocaleString('ko-KR') : ''}
              </div>
            </div>

            {/* ── 4-Panel Grid ── */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* 1) SHAP Waterfall */}
              <Panel title="SHAP 폭포차트" subtitle="각 모듈이 판정에 미치는 영향 (양: FAKE, 음: REAL)" icon={<BarChart3 className="w-5 h-5 text-blue-500" />}>
                {(selectedAnalysis.shap_features || []).length === 0 ? (
                  <EmptyPanel text="SHAP 데이터 없음" />
                ) : (
                  <div className="space-y-2">
                    {selectedAnalysis.shap_features.map((f) => {
                      const maxImpact = Math.max(...selectedAnalysis.shap_features.map((x) => Math.abs(x.impact ?? 0)), 0.01);
                      const width = (Math.abs(f.impact ?? 0) / maxImpact) * 50;
                      const isFake = (f.impact ?? 0) >= 0;
                      return (
                        <div key={f.feature} className="flex items-center gap-3">
                          <span className="text-xs text-gray-600 dark:text-gray-400 w-36 truncate text-right" title={f.feature}>
                            {f.feature}
                          </span>
                          <div className="flex-1 h-6 relative">
                            <div className="absolute left-1/2 top-0 bottom-0 w-px bg-gray-300 dark:bg-gray-600 z-10" />
                            <div
                              className={clsx('absolute h-6 rounded transition-all', isFake ? 'bg-red-400/80' : 'bg-blue-400/80')}
                              style={{
                                width: `${width}%`,
                                left: isFake ? '50%' : `${50 - width}%`,
                              }}
                            />
                          </div>
                          <span className={clsx('text-xs font-mono w-16', isFake ? 'text-red-500' : 'text-blue-500')}>
                            {isFake ? '+' : ''}{(f.impact ?? 0).toFixed(3)}
                          </span>
                        </div>
                      );
                    })}
                    <div className="flex justify-center gap-6 mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
                      <span className="text-xs text-blue-500 flex items-center gap-1"><span className="w-3 h-3 bg-blue-400 rounded" /> REAL 방향</span>
                      <span className="text-xs text-red-500 flex items-center gap-1"><span className="w-3 h-3 bg-red-400 rounded" /> FAKE 방향</span>
                    </div>
                  </div>
                )}
              </Panel>

              {/* 2) Grad-CAM++ Heatmap */}
              <Panel title="Grad-CAM++ 히트맵" subtitle="의심 영역 시각화 (밝을수록 높은 이상 확률)" icon={<Eye className="w-5 h-5 text-orange-500" />}>
                {selectedAnalysis.gradcam_image_url ? (
                  <img src={selectedAnalysis.gradcam_image_url} alt="Grad-CAM++" className="w-full rounded-lg" />
                ) : (selectedAnalysis.gradcam_regions || []).length > 0 ? (
                  <div>
                    <div
                      className="grid gap-px rounded-lg overflow-hidden bg-gray-200 dark:bg-gray-700"
                      style={{ gridTemplateColumns: 'repeat(16, 1fr)' }}
                    >
                      {selectedAnalysis.gradcam_regions.slice(0, 256).map((r, i) => (
                        <div
                          key={i}
                          className="aspect-square transition-all hover:scale-110 hover:z-10"
                          style={{ backgroundColor: gradcamColor(r.intensity ?? 0) }}
                          title={`(${r.x ?? 0}, ${r.y ?? 0}): ${(r.intensity ?? 0).toFixed(3)}`}
                        />
                      ))}
                    </div>
                    <div className="flex justify-between mt-2">
                      <span className="text-xs text-gray-400">Low</span>
                      <div className="flex-1 mx-3 h-2 rounded-full" style={{ background: 'linear-gradient(to right, #1e40af, #3b82f6, #fbbf24, #f97316, #dc2626)' }} />
                      <span className="text-xs text-gray-400">High</span>
                    </div>
                  </div>
                ) : (
                  <EmptyPanel text="Grad-CAM 데이터 없음" />
                )}
              </Panel>

              {/* 3) Bayesian Uncertainty */}
              <Panel title="Bayesian 불확실성 분석" subtitle="모듈별 사후 분포 및 90% 신뢰구간" icon={<Target className="w-5 h-5 text-green-500" />}>
                {(selectedAnalysis.bayesian || []).length === 0 ? (
                  <EmptyPanel text="Bayesian 데이터 없음" />
                ) : (
                  <div className="space-y-4">
                    {selectedAnalysis.bayesian.map((b) => (
                      <div key={b.module}>
                        <div className="flex justify-between text-sm mb-1">
                          <span className="text-gray-700 dark:text-gray-300 font-medium">{b.module}</span>
                          <span className="text-xs font-mono text-gray-500 dark:text-gray-400">
                            {(b.mean ?? 0).toFixed(3)} ± {(b.std ?? 0).toFixed(3)}
                          </span>
                        </div>
                        <div className="relative h-7 bg-gray-100 dark:bg-gray-700 rounded overflow-hidden">
                          {/* 0.5 midline */}
                          <div className="absolute left-1/2 top-0 bottom-0 w-px bg-gray-300 dark:bg-gray-600 z-10" />
                          {/* CI range */}
                          <div
                            className="absolute h-7 bg-green-200 dark:bg-green-900/40 rounded"
                            style={{
                              left: `${(b.ci_lower ?? 0) * 100}%`,
                              width: `${Math.max(((b.ci_upper ?? 0) - (b.ci_lower ?? 0)) * 100, 1)}%`,
                            }}
                          />
                          {/* Mean dot */}
                          <div
                            className="absolute top-1 w-5 h-5 rounded-full bg-green-600 border-2 border-white dark:border-gray-800 shadow"
                            style={{ left: `calc(${(b.mean ?? 0) * 100}% - 10px)` }}
                          />
                        </div>
                        <div className="flex justify-between text-xs text-gray-400 mt-0.5">
                          <span>{(b.ci_lower ?? 0).toFixed(3)}</span>
                          <span className="text-green-500 font-medium">{(b.mean ?? 0).toFixed(3)}</span>
                          <span>{(b.ci_upper ?? 0).toFixed(3)}</span>
                        </div>
                      </div>
                    ))}
                    <div className="flex items-center gap-2 text-xs text-gray-400 mt-2 pt-2 border-t border-gray-200 dark:border-gray-700">
                      <Info className="w-3 h-3" />
                      90% 신뢰구간 (CI) — 실선 중앙이 사후 평균
                    </div>
                  </div>
                )}
              </Panel>

              {/* 4) Module Contribution */}
              <Panel title="모듈별 기여도" subtitle="최종 판정에 대한 각 탐지 모듈의 기여 비율" icon={<Layers className="w-5 h-5 text-cyan-500" />}>
                {(selectedAnalysis.module_contributions || []).length === 0 ? (
                  <EmptyPanel text="기여도 데이터 없음" />
                ) : (
                  <>
                    <div className="space-y-3">
                      {selectedAnalysis.module_contributions.map((m) => {
                        const max = maxContribution(selectedAnalysis.module_contributions);
                        return (
                          <div key={m.module} className="flex items-center gap-3">
                            <span className="text-sm text-gray-700 dark:text-gray-300 w-40 truncate" title={m.module}>
                              {m.module}
                            </span>
                            <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-5 overflow-hidden">
                              <div
                                className="h-5 rounded-full transition-all duration-500"
                                style={{
                                  width: `${((m.contribution ?? 0) / max) * 100}%`,
                                  backgroundColor: m.color || '#6366f1',
                                }}
                              />
                            </div>
                            <span className="text-xs font-mono text-gray-500 dark:text-gray-400 w-14 text-right">
                              {((m.contribution ?? 0) * 100).toFixed(1)}%
                            </span>
                          </div>
                        );
                      })}
                    </div>
                    <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-700 flex items-center justify-between">
                      <span className="text-sm text-gray-600 dark:text-gray-400">종합 신뢰도</span>
                      <span className="text-xl font-bold text-violet-500">
                        {((selectedAnalysis.overall_confidence ?? 0) * 100).toFixed(1)}%
                      </span>
                    </div>
                  </>
                )}
              </Panel>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/* ── Sub-components ──────────────────────────────────────── */
function Header({ onRefresh }: { onRefresh: () => void }) {
  return (
    <div className="flex items-center justify-between mb-6">
      <div className="flex items-center gap-3">
        <BrainCircuit className="w-7 h-7 text-violet-500" />
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">XAI 심층 분석 워크스페이스</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            SHAP · Grad-CAM++ · Bayesian 불확실성 · 모듈 기여도 통합 분석
          </p>
        </div>
      </div>
      <button
        onClick={onRefresh}
        className="flex items-center gap-2 px-4 py-2 bg-violet-600 text-white rounded-lg hover:bg-violet-700 transition"
      >
        <RefreshCw className="w-4 h-4" />
        새로고침
      </button>
    </div>
  );
}

function Panel({ title, subtitle, icon, children }: { title: string; subtitle: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow border border-gray-200 dark:border-gray-700 p-6">
      <div className="mb-4">
        <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 flex items-center gap-2">
          {icon}
          {title}
        </h2>
        <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">{subtitle}</p>
      </div>
      {children}
    </div>
  );
}

function EmptyPanel({ text }: { text: string }) {
  return (
    <div className="py-12 text-center text-gray-400 dark:text-gray-500 text-sm">
      {text}
    </div>
  );
}

/* ── Grad-CAM color scale (blue → yellow → orange → red) ── */
function gradcamColor(intensity: number): string {
  const t = Math.max(0, Math.min(1, intensity));
  if (t < 0.25) {
    const s = t / 0.25;
    return `rgb(${Math.round(30 + 29 * s)}, ${Math.round(64 + 66 * s)}, ${Math.round(175 - 40 * s)})`;
  }
  if (t < 0.5) {
    const s = (t - 0.25) / 0.25;
    return `rgb(${Math.round(59 + 191 * s)}, ${Math.round(130 + 61 * s)}, ${Math.round(135 - 111 * s)})`;
  }
  if (t < 0.75) {
    const s = (t - 0.5) / 0.25;
    return `rgb(${Math.round(250)}, ${Math.round(191 - 72 * s)}, ${Math.round(24 + 12 * s)})`;
  }
  const s = (t - 0.75) / 0.25;
  return `rgb(${Math.round(250 - 30 * s)}, ${Math.round(119 - 80 * s)}, ${Math.round(36 - 20 * s)})`;
}
