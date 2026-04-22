import { useState, useEffect } from 'react';
import {
  Blend,
  Loader2,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Filter,
  Layers,
  Palette,
  Sun,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface BoundaryInfo {
  id: string;
  label: string;
  bbox: [number, number, number, number];
  intensity: number;
  length_px: number;
}

interface BlendingResult {
  id: string;
  filename: string;
  timestamp: string;
  laa_score: number;
  boundary_score: number;
  poisson_score: number;
  color_inconsistency: number;
  lighting_inconsistency: number;
  verdict: 'real' | 'fake' | 'uncertain';
  boundary_mask: { x: number; y: number; value: number }[];
  detected_boundaries: BoundaryInfo[];
  color_map: { region: string; deviation: number }[];
  lighting_map: { region: string; deviation: number }[];
}

interface BlendingData {
  results: BlendingResult[];
  total: number;
  avg_laa_net: number;
  avg_poisson: number;
  avg_color_inconsistency: number;
}

type VerdictFilter = 'all' | 'real' | 'fake' | 'uncertain';

export default function BlendingAnalysisPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<BlendingData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilter>('all');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/blending-analysis');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '블렌딩 분석 데이터 로드 실패'));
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

  const intensityColor = (value: number) => {
    if (value >= 0.7) return 'bg-red-500';
    if (value >= 0.55) return 'bg-orange-400';
    if (value >= 0.4) return 'bg-yellow-400';
    if (value >= 0.2) return 'bg-sky-400';
    return 'bg-gray-200 dark:bg-gray-700';
  };

  const deviationBar = (deviation: number, maxDev = 1) => {
    const pct = Math.min((deviation / maxDev) * 100, 100);
    const color = deviation > 0.6 ? 'bg-red-500' : deviation > 0.3 ? 'bg-yellow-500' : 'bg-green-500';
    return (
      <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5">
        <div className={clsx('h-1.5 rounded-full', color)} style={{ width: `${pct}%` }} />
      </div>
    );
  };

  const filteredResults =
    data?.results.filter((r) => verdictFilter === 'all' || r.verdict.toLowerCase() === verdictFilter) ?? [];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gray-50 dark:bg-gray-900">
        <Loader2 className="w-8 h-8 animate-spin text-orange-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Blend className="w-8 h-8 text-orange-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">블렌딩 경계 분석</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              LAA-Net, Poisson, 색상/조명 불일치 기반 합성 경계 탐지
            </p>
          </div>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-700 transition"
        >
          <RefreshCw className="w-4 h-4" />
          새로고침
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: '분석 수', value: data?.total ?? 0, icon: Layers, color: 'text-orange-500' },
          { label: '평균 LAA-Net', value: (data?.avg_laa_net ?? 0).toFixed(3), icon: Blend, color: 'text-blue-500' },
          { label: '평균 Poisson', value: (data?.avg_poisson ?? 0).toFixed(3), icon: Sun, color: 'text-purple-500' },
          { label: '색상 불일치 평균', value: (data?.avg_color_inconsistency ?? 0).toFixed(3), icon: Palette, color: 'text-rose-500' },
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

      {/* Verdict Filter */}
      <div className="flex items-center gap-2">
        <Filter className="w-4 h-4 text-gray-500" />
        <span className="text-sm text-gray-600 dark:text-gray-400">판정 필터:</span>
        {(['all', 'real', 'fake', 'uncertain'] as VerdictFilter[]).map((f) => (
          <button
            key={f}
            onClick={() => setVerdictFilter(f)}
            className={clsx(
              'px-3 py-1 rounded-full text-xs font-medium transition',
              verdictFilter === f
                ? 'bg-orange-600 text-white'
                : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600'
            )}
          >
            {f === 'all' ? '전체' : f.toUpperCase()}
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
                <th colSpan={9} className="p-0">
                  <div className="flex items-center px-4 py-3">
                    <div className="flex-1 text-left font-medium text-gray-600 dark:text-gray-300">파일명 / Video ID</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">날짜</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">LAA-Net</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Boundary</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Poisson</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Color</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Lighting</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">판정</div>
                    <div className="w-8" />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredResults.map((r) => (
                <tr key={r.id} className="group">
                  <td colSpan={9} className="p-0">
                    <div>
                      <div
                        className="flex items-center cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 px-4 py-3"
                        onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                      >
                        <div className="flex-1 truncate font-medium text-gray-900 dark:text-white">{r.filename}</div>
                        <div className="w-24 text-center text-xs text-gray-500">{new Date(r.timestamp).toLocaleDateString('ko-KR')}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.laa_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.boundary_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.poisson_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.color_inconsistency ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.lighting_inconsistency ?? 0).toFixed(3)}</div>
                        <div className="w-24 text-center">{verdictBadge(r.verdict)}</div>
                        <div className="w-8 text-center">
                          {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                        </div>
                      </div>

                      {expandedId === r.id && (
                        <div className="px-6 pb-5 pt-2 bg-gray-50 dark:bg-gray-850 border-t border-gray-200 dark:border-gray-700 space-y-4">
                          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                            {/* Boundary Mask */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Boundary Mask</h4>
                              <div className="rounded overflow-hidden" style={{ display: 'grid', gridTemplateColumns: 'repeat(16, 1fr)', gap: '1px' }}>
                                {Array.from({ length: 256 }).map((_, i) => {
                                  const cell = r.boundary_mask.find((c) => c.x === i % 16 && c.y === Math.floor(i / 16));
                                  return (
                                    <div
                                      key={i}
                                      className={clsx('aspect-square', intensityColor(cell?.value ?? 0))}
                                      title={`(${i % 16},${Math.floor(i / 16)}) = ${(cell?.value ?? 0).toFixed(2)}`}
                                    />
                                  );
                                })}
                              </div>
                            </div>

                            {/* Detected Boundaries */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Detected Boundaries</h4>
                              {r.detected_boundaries.length === 0 ? (
                                <p className="text-xs text-gray-400">탐지된 경계 없음</p>
                              ) : (
                                <ul className="space-y-2 max-h-48 overflow-y-auto">
                                  {(r.detected_boundaries || []).map((b) => (
                                    <li key={b.id} className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                      <div className="flex items-center justify-between mb-1">
                                        <span className="text-sm font-medium text-gray-800 dark:text-gray-200">{b.label}</span>
                                        <span className="text-xs text-gray-400">{b.length_px}px</span>
                                      </div>
                                      <p className="text-xs text-gray-500">
                                        bbox: [{Array.isArray(b.bbox) ? b.bbox.join(', ') : String(b.bbox ?? '')}] &middot; intensity: {((b.intensity ?? 0) * 100).toFixed(1)}%
                                      </p>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>

                            {/* Color / Lighting Maps */}
                            <div className="space-y-4">
                              <div>
                                <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase flex items-center gap-1">
                                  <Palette className="w-3 h-3" /> Color Inconsistency Map
                                </h4>
                                <div className="space-y-2">
                                  {(r.color_map || []).map((c) => (
                                    <div key={c.region}>
                                      <div className="flex justify-between text-xs mb-0.5">
                                        <span className="text-gray-600 dark:text-gray-300">{c.region}</span>
                                        <span className="text-gray-400">{(c.deviation ?? 0).toFixed(3)}</span>
                                      </div>
                                      {deviationBar(c.deviation ?? 0)}
                                    </div>
                                  ))}
                                </div>
                              </div>
                              <div>
                                <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase flex items-center gap-1">
                                  <Sun className="w-3 h-3" /> Lighting Inconsistency Map
                                </h4>
                                <div className="space-y-2">
                                  {(r.lighting_map || []).map((l) => (
                                    <div key={l.region}>
                                      <div className="flex justify-between text-xs mb-0.5">
                                        <span className="text-gray-600 dark:text-gray-300">{l.region}</span>
                                        <span className="text-gray-400">{(l.deviation ?? 0).toFixed(3)}</span>
                                      </div>
                                      {deviationBar(l.deviation ?? 0)}
                                    </div>
                                  ))}
                                </div>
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
                  <td colSpan={9} className="text-center py-12 text-gray-400 dark:text-gray-500">
                    해당 필터 조건에 맞는 결과가 없습니다.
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
