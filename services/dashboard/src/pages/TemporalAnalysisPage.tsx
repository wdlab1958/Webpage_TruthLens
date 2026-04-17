import { useState, useEffect } from 'react';
import {
  Timer,
  Loader2,
  RefreshCw,
  Film,
  AlertTriangle,
  TrendingUp,
  ChevronDown,
  ChevronUp,
  Layers,
  Zap,
  Target,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface FrameScore {
  frame: number;
  score: number;
}

interface GeneratorProfile {
  tool: string;
  confidence: number;
}

interface AttentionRegion {
  region: string;
  score: number;
  type: 'spatial' | 'temporal';
}

interface TemporalResult {
  id: string;
  filename: string;
  timestamp: string;
  videomae_score: number;
  tall_score: number;
  vast_score: number;
  resnext_lstm_score: number;
  temporal_consistency: number;
  verdict: 'real' | 'fake' | 'uncertain';
  frame_scores: FrameScore[];
  generator_profiles: GeneratorProfile[];
  attention_regions: AttentionRegion[];
}

interface TemporalAnalysisData {
  results: TemporalResult[];
  total: number;
  avg_videomae: number;
  avg_tall: number;
  avg_vast: number;
  avg_resnext_lstm: number;
}

const KNOWN_TOOLS = ['Face2Face', 'NeuralTextures', 'First Order Motion', 'FaceSwap', 'DeepFaceLab', 'FSGAN'];

export default function TemporalAnalysisPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<TemporalAnalysisData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/temporal-analysis');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '시간 도메인 분석 데이터 로드 실패'));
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

  const scoreColor = (s: number) => (s >= 0.7 ? 'text-red-500' : s >= 0.4 ? 'text-yellow-500' : 'text-green-500');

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
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Timer className="w-7 h-7 text-indigo-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">시간 도메인 고도화 분석</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              VideoMAE / TALL / VAST / ResNeXt+LSTM 기반 시간적 일관성 탐지
            </p>
          </div>
          <button
            onClick={fetchData}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition"
          >
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Film className="w-6 h-6 text-indigo-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">총 분석 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total ?? 0}</div>
              </div>
            </div>
          </div>
          {[
            { label: 'VideoMAE 평균', value: data?.avg_videomae, icon: Layers, color: 'text-purple-500' },
            { label: 'TALL 평균', value: data?.avg_tall, icon: TrendingUp, color: 'text-blue-500' },
            { label: 'VAST 평균', value: data?.avg_vast, icon: Zap, color: 'text-orange-500' },
            { label: 'ResNeXt+LSTM 평균', value: data?.avg_resnext_lstm, icon: Target, color: 'text-teal-500' },
          ].map((card) => (
            <div key={card.label} className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
              <div className="flex items-center gap-3">
                <card.icon className={clsx('w-6 h-6', card.color)} />
                <div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">{card.label}</div>
                  <div className={clsx('text-xl font-bold', scoreColor(card.value ?? 0))}>
                    {((card.value ?? 0) * 100).toFixed(1)}%
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Known Tools */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 mb-6">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">대응 생성 도구</h2>
          <div className="flex flex-wrap gap-2">
            {KNOWN_TOOLS.map((tool) => (
              <span key={tool} className="px-3 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-900/20 text-indigo-700 dark:text-indigo-300 text-sm font-medium">
                {tool}
              </span>
            ))}
          </div>
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm table-fixed">
              <thead className="bg-gray-50 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                <tr>
                  <th className="w-[22%] px-4 py-3 text-left">파일명</th>
                  <th className="w-[11%] px-4 py-3 text-right">VideoMAE</th>
                  <th className="w-[11%] px-4 py-3 text-right">TALL</th>
                  <th className="w-[11%] px-4 py-3 text-right">VAST</th>
                  <th className="w-[13%] px-4 py-3 text-right">ResNeXt+LSTM</th>
                  <th className="w-[12%] px-4 py-3 text-right">Consistency</th>
                  <th className="w-[12%] px-4 py-3 text-center">판정</th>
                  <th className="w-[8%] px-4 py-3 text-center" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {data?.results?.map((r) => (
                  <tr
                    key={r.id}
                    className="group cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 transition"
                    onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                  >
                    <td className="px-4 py-3 text-left font-medium text-gray-900 dark:text-white truncate">{r.filename}</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.videomae_score))}>{(r.videomae_score * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.tall_score))}>{(r.tall_score * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.vast_score))}>{(r.vast_score * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.resnext_lstm_score))}>{(r.resnext_lstm_score * 100).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-right font-mono text-gray-600 dark:text-gray-400">{(r.temporal_consistency * 100).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-center">{verdictBadge(r.verdict)}</td>
                    <td className="px-4 py-3 text-center">
                      {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400 inline" /> : <ChevronDown className="w-4 h-4 text-gray-400 inline" />}
                    </td>
                  </tr>
                ))}
                {data?.results?.map((r) => expandedId === r.id && (
                  <tr key={`${r.id}-detail`}>
                    <td colSpan={8} className="p-0">

                      {expandedId === r.id && (
                        <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                          {/* Per-frame score timeline */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">프레임별 스코어 타임라인</h3>
                            <div className="space-y-1.5">
                              {r.frame_scores?.slice(0, 30).map((fs) => (
                                <div key={fs.frame} className="flex items-center gap-2">
                                  <span className="text-xs text-gray-500 dark:text-gray-400 w-12 text-right">F{fs.frame}</span>
                                  <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-3 overflow-hidden">
                                    <div
                                      className={clsx('h-full rounded-full transition-all', fs.score >= 0.7 ? 'bg-red-500' : fs.score >= 0.4 ? 'bg-yellow-500' : 'bg-green-500')}
                                      style={{ width: `${Math.min(fs.score * 100, 100)}%` }}
                                    />
                                  </div>
                                  <span className="text-xs font-mono text-gray-500 dark:text-gray-400 w-12">{(fs.score * 100).toFixed(1)}%</span>
                                </div>
                              ))}
                            </div>
                          </div>

                          {/* Generator Profiling */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">생성기 프로파일링</h3>
                            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                              {r.generator_profiles?.map((gp) => (
                                <div key={gp.tool} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <div className="text-sm font-medium text-gray-900 dark:text-white">{gp.tool}</div>
                                  <div className="mt-1 flex items-center gap-2">
                                    <div className="flex-1 bg-gray-200 dark:bg-gray-600 rounded-full h-2">
                                      <div
                                        className="h-full bg-indigo-500 rounded-full"
                                        style={{ width: `${gp.confidence * 100}%` }}
                                      />
                                    </div>
                                    <span className="text-xs font-mono text-gray-500 dark:text-gray-400">{(gp.confidence * 100).toFixed(0)}%</span>
                                  </div>
                                </div>
                              ))}
                              {(!r.generator_profiles || r.generator_profiles.length === 0) && (
                                <p className="text-sm text-gray-400 col-span-3">프로파일링 결과 없음</p>
                              )}
                            </div>
                          </div>

                          {/* Spatial-Temporal Attention */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">공간-시간 주의 영역</h3>
                            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                              {r.attention_regions?.map((ar, i) => (
                                <div key={i} className="p-2 rounded-lg bg-gray-50 dark:bg-gray-700 flex items-center justify-between">
                                  <div>
                                    <span className="text-xs text-gray-500 dark:text-gray-400 uppercase">{ar.type}</span>
                                    <div className="text-sm font-medium text-gray-900 dark:text-white">{ar.region}</div>
                                  </div>
                                  <span className={clsx('text-sm font-mono font-bold', scoreColor(ar.score))}>{(ar.score * 100).toFixed(0)}%</span>
                                </div>
                              ))}
                              {(!r.attention_regions || r.attention_regions.length === 0) && (
                                <p className="text-sm text-gray-400 col-span-4">주의 영역 데이터 없음</p>
                              )}
                            </div>
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {/* Empty fragment to close the second map */}
              </tbody>
            </table>
            {(!data?.results || data.results.length === 0) && (
              <div className="flex flex-col items-center justify-center py-16 text-gray-400">
                <AlertTriangle className="w-8 h-8 mb-2" />
                <p>분석 결과가 없습니다</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
