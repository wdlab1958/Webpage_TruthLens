import { useState, useEffect } from 'react';
import {
  BrainCircuit,
  Loader2,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Shield,
  Sparkles,
  Cpu,
  BarChart3,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

type Technique = 'general' | 'gan' | 'diffusion' | 'faceswap';

interface FoundationResult {
  id: string;
  filename: string;
  timestamp: string;
  unifd_score: number;
  lnclip_score: number;
  dinov2_score: number;
  technique: Technique;
  ensemble_score: number;
  verdict: 'real' | 'fake' | 'uncertain';
  feature_embeddings: { dimension: string; value: number }[];
  confidence_breakdown: { model: string; confidence: number; detail: string }[];
}

interface FoundationData {
  results: FoundationResult[];
  total: number;
  avg_unifd: number;
  avg_lnclip_df: number;
  avg_dinov2: number;
}

const MODEL_INFO = [
  {
    name: 'UniFD',
    key: 'avg_unifd' as const,
    color: 'text-violet-500',
    bgColor: 'bg-violet-500',
    borderColor: 'border-violet-500',
    description: 'CLIP 기반 범용 위조 탐지기. 사전학습된 시각-언어 모델의 특징 공간에서 실제/생성 이미지를 구분합니다.',
    strengths: ['GAN/Diffusion 범용', '제로샷 일반화', 'CLIP ViT-L/14 백본'],
  },
  {
    name: 'LNCLIP-DF',
    key: 'avg_lnclip_df' as const,
    color: 'text-sky-500',
    bgColor: 'bg-sky-500',
    borderColor: 'border-sky-500',
    description: 'Layer-Normalized CLIP 기반 딥페이크 전용 탐지기. 얼굴 합성에 특화된 미세 특징을 포착합니다.',
    strengths: ['얼굴 합성 특화', 'Layer Norm 최적화', '고해상도 패치 분석'],
  },
  {
    name: 'DINOv2',
    key: 'avg_dinov2' as const,
    color: 'text-emerald-500',
    bgColor: 'bg-emerald-500',
    borderColor: 'border-emerald-500',
    description: 'Meta DINOv2 자기지도학습 비전 모델. 라벨 없이 학습된 풍부한 시각 특징으로 조작 흔적을 탐지합니다.',
    strengths: ['자기지도학습', '풍부한 시각 표현', '도메인 일반화 우수'],
  },
];

const TECHNIQUE_LABELS: Record<Technique, string> = {
  general: '전체',
  gan: 'GAN',
  diffusion: 'Diffusion',
  faceswap: 'Face Swap',
};

export default function FoundationModelsPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<FoundationData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [technique, setTechnique] = useState<Technique>('general');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/foundation-models');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, 'Foundation Model 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const verdictBadge = (v: string) => {
    const colors: Record<string, string> = {
      real: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
      fake: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
      uncertain: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
    };
    return (
      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', colors[v] ?? colors.uncertain)}>
        {(v || 'UNCERTAIN').toUpperCase()}
      </span>
    );
  };

  const techniqueBadge = (t: Technique) => {
    const colors: Record<Technique, string> = {
      general: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
      gan: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
      diffusion: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
      faceswap: 'bg-pink-100 text-pink-700 dark:bg-pink-900/30 dark:text-pink-400',
    };
    return (
      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', colors[t])}>
        {TECHNIQUE_LABELS[t]}
      </span>
    );
  };

  const filteredResults =
    data?.results.filter((r) => technique === 'general' || r.technique === technique) ?? [];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gray-50 dark:bg-gray-900">
        <Loader2 className="w-8 h-8 animate-spin text-violet-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <BrainCircuit className="w-8 h-8 text-violet-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Foundation Model 적응 탐지</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              UniFD, LNCLIP-DF, DINOv2 기반 범용 위조 탐지
            </p>
          </div>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2 bg-violet-600 text-white rounded-lg hover:bg-violet-700 transition"
        >
          <RefreshCw className="w-4 h-4" />
          새로고침
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: '분석 수', value: data?.total ?? 0, icon: BarChart3, color: 'text-violet-500' },
          { label: '평균 UniFD', value: (data?.avg_unifd ?? 0).toFixed(3), icon: Shield, color: 'text-violet-500' },
          { label: '평균 LNCLIP-DF', value: (data?.avg_lnclip_df ?? 0).toFixed(3), icon: Sparkles, color: 'text-sky-500' },
        ].map((card) => (
          <div key={card.label} className="bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-200 dark:border-gray-700">
            <div className="flex items-center gap-2 mb-1">
              <card.icon className={clsx('w-5 h-5', card.color)} />
              <span className="text-sm text-gray-500 dark:text-gray-400">{card.label}</span>
            </div>
            <p className="text-2xl font-bold text-gray-900 dark:text-white">{card.value}</p>
          </div>
        ))}
      </div>

      {/* Model Comparison Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {MODEL_INFO.map((model) => (
          <div key={model.name} className={clsx('bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border-l-4', model.borderColor)}>
            <div className="flex items-center gap-2 mb-2">
              <Cpu className={clsx('w-5 h-5', model.color)} />
              <h3 className="text-lg font-bold text-gray-900 dark:text-white">{model.name}</h3>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">{model.description}</p>
            <div className="mb-3">
              <span className="text-sm text-gray-600 dark:text-gray-300">평균 스코어: </span>
              <span className={clsx('text-xl font-bold', model.color)}>
                {(data?.[model.key] ?? 0).toFixed(3)}
              </span>
            </div>
            <div className="flex flex-wrap gap-1">
              {(model.strengths || []).map((s) => (
                <span key={s} className="px-2 py-0.5 bg-gray-100 dark:bg-gray-700 rounded text-xs text-gray-600 dark:text-gray-300">
                  {s}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Technique Tabs */}
      <div className="flex items-center gap-2">
        <span className="text-sm text-gray-600 dark:text-gray-400 mr-1">기법 필터:</span>
        {(Object.keys(TECHNIQUE_LABELS) as Technique[]).map((t) => (
          <button
            key={t}
            onClick={() => setTechnique(t)}
            className={clsx(
              'px-4 py-1.5 rounded-lg text-sm font-medium transition',
              technique === t
                ? 'bg-violet-600 text-white'
                : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600'
            )}
          >
            {TECHNIQUE_LABELS[t]}
          </button>
        ))}
        <span className="text-xs text-gray-400 ml-2">{filteredResults.length}건</span>
      </div>

      {/* Results Table */}
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-100 dark:bg-gray-700">
              <tr>
                <th colSpan={8} className="p-0">
                  <div className="flex items-center px-4 py-3">
                    <div className="flex-1 text-left font-medium text-gray-600 dark:text-gray-300">파일명 / Video ID</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">UniFD</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">LNCLIP-DF</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">DINOv2</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">기법</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">앙상블</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">판정</div>
                    <div className="w-8" />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredResults.map((r) => (
                <tr key={r.id}>
                  <td colSpan={8} className="p-0">
                    <div>
                      <div
                        className="flex items-center cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 px-4 py-3"
                        onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                      >
                        <div className="flex-1 truncate font-medium text-gray-900 dark:text-white">{r.filename}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.unifd_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.lnclip_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.dinov2_score ?? 0).toFixed(3)}</div>
                        <div className="w-24 text-center">{techniqueBadge(r.technique)}</div>
                        <div className="w-20 text-center font-mono font-bold text-gray-900 dark:text-white">{(r.ensemble_score ?? 0).toFixed(3)}</div>
                        <div className="w-24 text-center">{verdictBadge(r.verdict)}</div>
                        <div className="w-8 text-center">
                          {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                        </div>
                      </div>

                      {expandedId === r.id && (
                        <div className="px-6 pb-5 pt-2 bg-gray-50 dark:bg-gray-850 border-t border-gray-200 dark:border-gray-700 space-y-4">
                          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                            {/* Feature Embeddings */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Feature Embedding 주요 차원</h4>
                              <div className="space-y-2">
                                {(r.feature_embeddings || []).map((fe) => {
                                  const absPct = Math.min(Math.abs(fe.value) * 100, 100);
                                  return (
                                    <div key={fe.dimension}>
                                      <div className="flex justify-between text-xs mb-0.5">
                                        <span className="text-gray-600 dark:text-gray-300">{fe.dimension}</span>
                                        <span className="font-mono text-gray-400">{(fe.value ?? 0).toFixed(4)}</span>
                                      </div>
                                      <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5">
                                        <div
                                          className={clsx('h-1.5 rounded-full', fe.value > 0 ? 'bg-violet-500' : 'bg-sky-500')}
                                          style={{ width: `${absPct}%` }}
                                        />
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            </div>

                            {/* Confidence Breakdown */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Confidence Breakdown</h4>
                              <div className="space-y-2">
                                {(r.confidence_breakdown || []).map((cb) => (
                                  <div key={cb.model} className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                    <div className="flex items-center justify-between mb-1">
                                      <span className="text-sm font-medium text-gray-800 dark:text-gray-200">{cb.model}</span>
                                      <span className={clsx('text-sm font-bold', (cb.confidence ?? 0) > 0.7 ? 'text-red-500' : (cb.confidence ?? 0) > 0.4 ? 'text-yellow-500' : 'text-green-500')}>
                                        {((cb.confidence ?? 0) * 100).toFixed(1)}%
                                      </span>
                                    </div>
                                    <p className="text-xs text-gray-500">{cb.detail}</p>
                                    <div className="mt-1 w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5">
                                      <div
                                        className={clsx('h-1.5 rounded-full', (cb.confidence ?? 0) > 0.7 ? 'bg-red-500' : (cb.confidence ?? 0) > 0.4 ? 'bg-yellow-500' : 'bg-green-500')}
                                        style={{ width: `${Math.min((cb.confidence ?? 0) * 100, 100)}%` }}
                                      />
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {filteredResults.length === 0 && (
                <tr>
                  <td colSpan={8} className="text-center py-12 text-gray-400 dark:text-gray-500">
                    해당 기법에 대한 분석 결과가 없습니다.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
