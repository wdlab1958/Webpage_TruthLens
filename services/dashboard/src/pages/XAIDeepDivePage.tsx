import { useState, useEffect } from 'react';
import {
  BrainCircuit,
  Loader2,
  RefreshCw,
  Eye,
  BarChart3,
  Target,
  Layers,
  ChevronRight,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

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
    Math.max(...items.map((m) => Math.abs(m.contribution)), 1);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <BrainCircuit className="w-7 h-7 text-violet-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">XAI Deep Dive</h1>
          </div>
          <button
            onClick={fetchData}
            className="flex items-center gap-2 px-4 py-2 bg-violet-600 text-white rounded-lg hover:bg-violet-700 transition"
          >
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Analysis Selector */}
        <div className="flex gap-2 mb-6 overflow-x-auto pb-2">
          {data?.analyses?.map((a) => (
            <button
              key={a.id}
              onClick={() => setSelectedAnalysis(a)}
              className={clsx(
                'px-4 py-2 rounded-lg text-sm whitespace-nowrap border transition',
                selectedAnalysis?.id === a.id
                  ? 'bg-violet-600 text-white border-violet-600'
                  : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 border-gray-200 dark:border-gray-700 hover:border-violet-400'
              )}
            >
              {a.analysis_id}
            </button>
          ))}
        </div>

        {selectedAnalysis ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* SHAP Waterfall */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-blue-500" />
                SHAP 폭포차트
              </h2>
              <div className="space-y-2">
                {(selectedAnalysis.shap_features || []).map((f) => {
                  const maxImpact = Math.max(...(selectedAnalysis.shap_features || []).map((x) => Math.abs(x.impact)), 0.01);
                  const width = (Math.abs(f.impact) / maxImpact) * 100;
                  return (
                    <div key={f.feature} className="flex items-center gap-3">
                      <span className="text-xs text-gray-600 dark:text-gray-400 w-28 truncate text-right">
                        {f.feature}
                      </span>
                      <div className="flex-1 flex items-center">
                        <div className="w-full h-5 relative">
                          <div
                            className={clsx(
                              'absolute h-5 rounded',
                              f.impact >= 0 ? 'bg-red-400' : 'bg-blue-400'
                            )}
                            style={{
                              width: `${width}%`,
                              left: f.impact >= 0 ? '50%' : `${50 - width}%`,
                            }}
                          />
                          <div className="absolute left-1/2 top-0 bottom-0 w-px bg-gray-300 dark:bg-gray-600" />
                        </div>
                      </div>
                      <span className="text-xs font-mono w-16 text-gray-500 dark:text-gray-400">
                        {f.impact >= 0 ? '+' : ''}{f.impact.toFixed(3)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Grad-CAM++ Heatmap */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Eye className="w-5 h-5 text-orange-500" />
                Grad-CAM++ 히트맵
              </h2>
              {selectedAnalysis.gradcam_image_url ? (
                <img
                  src={selectedAnalysis.gradcam_image_url}
                  alt="Grad-CAM++ Heatmap"
                  className="w-full rounded-lg"
                />
              ) : (
                <div
                  className="grid gap-px rounded overflow-hidden"
                  style={{ gridTemplateColumns: 'repeat(16, 1fr)' }}
                >
                  {selectedAnalysis.gradcam_regions.slice(0, 256).map((r, i) => (
                    <div
                      key={i}
                      className="aspect-square"
                      style={{
                        backgroundColor: `rgba(251, 146, 60, ${Math.min(r.intensity, 1)})`,
                      }}
                      title={`(${r.x},${r.y}): ${r.intensity.toFixed(3)}`}
                    />
                  ))}
                  {selectedAnalysis.gradcam_regions.length === 0 && (
                    <div className="col-span-full py-12 text-center text-gray-400 text-sm">
                      Grad-CAM 데이터 없음
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Bayesian Uncertainty */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Target className="w-5 h-5 text-green-500" />
                Bayesian 불확실성
              </h2>
              <div className="space-y-4">
                {(selectedAnalysis.bayesian || []).map((b) => (
                  <div key={b.module}>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-gray-700 dark:text-gray-300">{b.module}</span>
                      <span className="text-gray-500 dark:text-gray-400">
                        {b.mean.toFixed(3)} +/- {b.std.toFixed(3)}
                      </span>
                    </div>
                    <div className="relative h-6 bg-gray-100 dark:bg-gray-700 rounded">
                      {/* CI range */}
                      <div
                        className="absolute h-6 bg-green-200 dark:bg-green-900/40 rounded"
                        style={{
                          left: `${b.ci_lower * 100}%`,
                          width: `${(b.ci_upper - b.ci_lower) * 100}%`,
                        }}
                      />
                      {/* Mean marker */}
                      <div
                        className="absolute top-0 bottom-0 w-0.5 bg-green-600"
                        style={{ left: `${b.mean * 100}%` }}
                      />
                    </div>
                    <div className="flex justify-between text-xs text-gray-400 mt-0.5">
                      <span>{b.ci_lower.toFixed(3)}</span>
                      <span>{b.ci_upper.toFixed(3)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Module Contribution Bar Chart */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Layers className="w-5 h-5 text-cyan-500" />
                모듈별 기여도
              </h2>
              <div className="space-y-3">
                {(selectedAnalysis.module_contributions || []).map((m) => {
                  const max = maxContribution(selectedAnalysis.module_contributions);
                  return (
                    <div key={m.module} className="flex items-center gap-3">
                      <span className="text-sm text-gray-700 dark:text-gray-300 w-32 truncate">
                        {m.module}
                      </span>
                      <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-4">
                        <div
                          className="h-4 rounded-full"
                          style={{
                            width: `${(m.contribution / max) * 100}%`,
                            backgroundColor: m.color || '#6366f1',
                          }}
                        />
                      </div>
                      <span className="text-xs font-mono text-gray-500 dark:text-gray-400 w-14 text-right">
                        {(m.contribution * 100).toFixed(1)}%
                      </span>
                    </div>
                  );
                })}
              </div>
              <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-700 text-sm text-gray-600 dark:text-gray-400">
                종합 신뢰도:{' '}
                <span className="font-bold text-violet-500">
                  {(selectedAnalysis.overall_confidence * 100).toFixed(1)}%
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-12 text-center">
            <ChevronRight className="w-12 h-12 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
            <p className="text-gray-500 dark:text-gray-400">분석 결과를 선택하세요</p>
          </div>
        )}
      </div>
    </div>
  );
}
