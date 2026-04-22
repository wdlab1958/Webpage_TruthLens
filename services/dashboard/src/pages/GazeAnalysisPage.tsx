import React, { useState, useEffect } from 'react';
import {
  Eye,
  Loader2,
  RefreshCw,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Focus,
  CircleDot,
  Scan,
  Hash,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface EyeDetail {
  side: 'left' | 'right';
  specular_count: number;
  specular_brightness: number;
  specular_relative_position: number;
  pupil_size: number;
}

interface GazeAnomaly {
  type: string;
  description: string;
  severity: 'low' | 'medium' | 'high';
  frame: number;
}

interface GazeVector {
  timestamp_ms: number;
  left_x: number;
  left_y: number;
  right_x: number;
  right_y: number;
  divergence: number;
}

interface EyeMetrics {
  highlights: number;
  brightness: number;
  pupil_radius: number;
}

interface GazeAnalysisResult {
  id: string;
  filename: string;
  timestamp: string;
  corneal_specular: number;
  gaze_consistency: number;
  iris_texture: number;
  pupil_symmetry: number;

  verdict: 'real' | 'fake' | 'uncertain';
  eye_details: EyeDetail[];
  anomalies: GazeAnomaly[];
  gaze_vectors: GazeVector[];
  left_eye?: EyeMetrics;
  right_eye?: EyeMetrics;
}

interface GazeAnalysisData {
  results: GazeAnalysisResult[];
  total: number;
  avg_corneal_specular: number;
  avg_gaze_consistency: number;
  avg_iris_texture: number;
  avg_pupil_symmetry: number;
}

export default function GazeAnalysisPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<GazeAnalysisData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/gaze-analysis');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '양안 불일치 분석 데이터 로드 실패'));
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

  const scoreColor = (s: number) => (s >= 0.7 ? 'text-green-500' : s >= 0.4 ? 'text-yellow-500' : 'text-red-500');

  const severityBadge = (s: string) => {
    const colors: Record<string, string> = {
      high: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
      medium: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
      low: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
    };
    return <span className={clsx('px-1.5 py-0.5 rounded text-xs font-medium', colors[s] ?? colors.low)}>{s}</span>;
  };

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
              <Eye className="w-7 h-7 text-cyan-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">양안 불일치 분석</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              각막 반사광, 시선 일관성, 홍채 텍스처, 동공 대칭 분석
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-cyan-600 text-white rounded-lg hover:bg-cyan-700 transition">
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Hash className="w-6 h-6 text-cyan-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">총 분석 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total ?? 0}</div>
              </div>
            </div>
          </div>
          {[
            { label: '반사광 대칭 점수', value: data?.avg_corneal_specular, icon: Sparkles, color: 'text-yellow-500' },
            { label: '시선 일관성 점수', value: data?.avg_gaze_consistency, icon: Focus, color: 'text-blue-500' },
            { label: '홍채 텍스처 점수', value: data?.avg_iris_texture, icon: CircleDot, color: 'text-emerald-500' },
            { label: '동공 대칭 점수', value: data?.avg_pupil_symmetry, icon: Scan, color: 'text-purple-500' },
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

        {/* Eye Comparison Diagram */}
        {data?.results?.[0] && (data.results[0].left_eye || data.results[0].right_eye) && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 mb-6">
            <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">좌안/우안 비교 (최근 분석)</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[
                { side: '좌안 (Left)', data: data.results[0].left_eye, color: 'text-blue-500' },
                { side: '우안 (Right)', data: data.results[0].right_eye, color: 'text-purple-500' },
              ].filter(e => e.data).map((eye) => (
                <div key={eye.side} className="p-4 rounded-xl border border-gray-200 dark:border-gray-600 bg-gray-50 dark:bg-gray-700">
                  <div className="flex items-center gap-2 mb-3">
                    <Eye className={clsx('w-5 h-5', eye.color)} />
                    <h3 className="text-base font-semibold text-gray-900 dark:text-white">{eye.side}</h3>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-2 rounded bg-white dark:bg-gray-800">
                      <div className="text-xs text-gray-500 dark:text-gray-400">반사광 수</div>
                      <div className="text-lg font-bold text-gray-900 dark:text-white">{eye.data?.highlights ?? 0}</div>
                    </div>
                    <div className="p-2 rounded bg-white dark:bg-gray-800">
                      <div className="text-xs text-gray-500 dark:text-gray-400">밝기</div>
                      <div className="text-lg font-bold text-gray-900 dark:text-white">{eye.data?.brightness ?? 0}</div>
                    </div>
                    <div className="p-2 rounded bg-white dark:bg-gray-800">
                      <div className="text-xs text-gray-500 dark:text-gray-400">동공 반경</div>
                      <div className="text-lg font-bold text-gray-900 dark:text-white">{(eye.data?.pupil_radius ?? 0).toFixed(3)}</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm table-fixed">
              <thead className="bg-gray-50 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                <tr>
                  <th className="w-[20%] px-4 py-3 text-left">파일명 / Video ID</th>
                  <th className="w-[12%] px-4 py-3 text-right">반사광 대칭</th>
                  <th className="w-[12%] px-4 py-3 text-right">시선 일관성</th>
                  <th className="w-[12%] px-4 py-3 text-right">홍채 텍스처</th>
                  <th className="w-[12%] px-4 py-3 text-right">동공 대칭</th>
                  <th className="w-[10%] px-4 py-3 text-right">이상 수</th>
                  <th className="w-[12%] px-4 py-3 text-center">판정</th>
                  <th className="w-[10%] px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {data?.results?.map((r) => (
                  <React.Fragment key={r.id}>
                  <tr
                    className="cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 transition"
                    onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                  >
                    <td className="px-4 py-3 text-left font-medium text-gray-900 dark:text-white truncate">{r.filename}</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.corneal_specular ?? 0))}>{((r.corneal_specular ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.gaze_consistency ?? 0))}>{((r.gaze_consistency ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.iris_texture ?? 0))}>{((r.iris_texture ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.pupil_symmetry ?? 0))}>{((r.pupil_symmetry ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', (r.anomalies || []).length > 0 ? 'text-red-500' : 'text-green-500')}>{(r.anomalies || []).length}</td>
                    <td className="px-4 py-3 text-center">{verdictBadge(r.verdict)}</td>
                    <td className="px-4 py-3 text-center">
                      {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400 inline" /> : <ChevronDown className="w-4 h-4 text-gray-400 inline" />}
                    </td>
                  </tr>
                  {expandedId === r.id && (
                  <tr key={`${r.id}-detail`}>
                    <td colSpan={8} className="p-0">
                      <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                          {/* Left/Right Eye Comparison */}
                          {(r.left_eye || r.right_eye) && (
                            <div>
                              <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">좌안/우안 비교</h3>
                              <div className="grid grid-cols-2 gap-4">
                                {[
                                  { label: '좌안', data: r.left_eye },
                                  { label: '우안', data: r.right_eye },
                                ].filter(e => e.data).map((eye) => (
                                  <div key={eye.label} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700">
                                    <div className="text-sm font-medium text-gray-900 dark:text-white mb-2">{eye.label}</div>
                                    <div className="space-y-1 text-xs">
                                      <div className="flex justify-between"><span className="text-gray-500 dark:text-gray-400">반사광 수</span><span className="text-gray-900 dark:text-white">{eye.data?.highlights ?? 0}개</span></div>
                                      <div className="flex justify-between"><span className="text-gray-500 dark:text-gray-400">밝기</span><span className="text-gray-900 dark:text-white">{eye.data?.brightness ?? 0}</span></div>
                                      <div className="flex justify-between"><span className="text-gray-500 dark:text-gray-400">동공 반경</span><span className="text-gray-900 dark:text-white">{(eye.data?.pupil_radius ?? 0).toFixed(3)}</span></div>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Anomaly Details */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">이상 탐지 상세</h3>
                            <div className="space-y-2">
                              {r.anomalies?.map((a, i) => (
                                <div key={i} className="flex items-start gap-3 p-2.5 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <AlertTriangle className={clsx('w-4 h-4 mt-0.5', a.severity === 'high' ? 'text-red-500' : a.severity === 'medium' ? 'text-yellow-500' : 'text-green-500')} />
                                  <div className="flex-1">
                                    <div className="flex items-center gap-2">
                                      <span className="text-sm font-medium text-gray-900 dark:text-white">{a.type}</span>
                                      {severityBadge(a.severity)}
                                      <span className="text-xs text-gray-400 ml-auto">Frame {a.frame}</span>
                                    </div>
                                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{a.description}</p>
                                  </div>
                                </div>
                              ))}
                              {(!r.anomalies || r.anomalies.length === 0) && <p className="text-sm text-gray-400">이상 탐지 없음</p>}
                            </div>
                          </div>

                          {/* Gaze Direction Vectors */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">시선 방향 벡터</h3>
                            <div className="space-y-1.5 max-h-40 overflow-y-auto">
                              {r.gaze_vectors?.slice(0, 20).map((gv, i) => (
                                <div key={i} className="flex items-center gap-3 text-xs">
                                  <span className="font-mono text-gray-500 dark:text-gray-400 w-16 text-right">{gv.timestamp_ms}ms</span>
                                  <span className="text-blue-500 w-24">L({(gv.left_x ?? 0).toFixed(2)}, {(gv.left_y ?? 0).toFixed(2)})</span>
                                  <span className="text-purple-500 w-24">R({(gv.right_x ?? 0).toFixed(2)}, {(gv.right_y ?? 0).toFixed(2)})</span>
                                  <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-2">
                                    <div className={clsx('h-full rounded-full', gv.divergence > 0.3 ? 'bg-red-500' : gv.divergence > 0.15 ? 'bg-yellow-500' : 'bg-green-500')} style={{ width: `${Math.min(gv.divergence * 200, 100)}%` }} />
                                  </div>
                                  <span className={clsx('font-mono w-12 text-right', (gv.divergence ?? 0) > 0.3 ? 'text-red-500' : 'text-green-500')}>{(gv.divergence ?? 0).toFixed(3)}</span>
                                </div>
                              ))}
                              {(!r.gaze_vectors || r.gaze_vectors.length === 0) && <p className="text-sm text-gray-400">시선 벡터 데이터 없음</p>}
                            </div>
                          </div>
                      </div>
                    </td>
                  </tr>
                )}
                  </React.Fragment>
                ))}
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
