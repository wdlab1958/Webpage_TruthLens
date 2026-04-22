import { useState, useEffect } from 'react';
import {
  Eye,
  Loader2,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  CheckCircle,
  XCircle,
  AlertTriangle,
  SlidersHorizontal,
  Grid3X3,
  BarChart3,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface HeatmapCell {
  x: number;
  y: number;
  value: number;
}

interface ManipulationRegion {
  label: string;
  bbox: [number, number, number, number];
  confidence: number;
}

interface ViTResult {
  id: string;
  filename: string;
  timestamp: string;
  swin_v2_score: number;
  cross_vit_score: number;
  timm_score: number;
  ensemble_score: number;
  verdict: 'real' | 'fake' | 'uncertain';
  attention_heatmap: HeatmapCell[];
  manipulation_regions: ManipulationRegion[];
  temporal_consistency: number;
  model_contributions: Record<string, number>;
}

interface ViTData {
  results: ViTResult[];
  total: number;
  avg_swin_v2: number;
  avg_cross_vit: number;
  avg_timm: number;
}

export default function ViTAnalysisPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<ViTData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [threshold, setThreshold] = useState(0.5);
  const [verdictFilter, setVerdictFilter] = useState<'all' | 'REAL' | 'FAKE' | 'UNCERTAIN'>('all');
  const [dateFilter, setDateFilter] = useState('');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/vit-analysis');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, 'ViT 분석 데이터 로드 실패'));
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

  const verdictIcon = (v: string) => {
    if (v === 'fake') return <XCircle className="w-4 h-4 text-red-500" />;
    if (v === 'real') return <CheckCircle className="w-4 h-4 text-green-500" />;
    return <AlertTriangle className="w-4 h-4 text-yellow-500" />;
  };

  const heatmapColor = (value: number) => {
    if (value > 0.8) return 'bg-red-600';
    if (value > 0.6) return 'bg-red-400';
    if (value > 0.4) return 'bg-yellow-400';
    if (value > 0.2) return 'bg-blue-400';
    return 'bg-blue-200 dark:bg-blue-900';
  };

  const scoreBar = (score: number, color: string) => (
    <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
      <div className={clsx('h-2 rounded-full', color)} style={{ width: `${Math.min(score * 100, 100)}%` }} />
    </div>
  );

  const filteredResults = data?.results.filter((r) => {
    if (r.ensemble_score < threshold) return false;
    if (verdictFilter !== 'all' && r.verdict.toUpperCase() !== verdictFilter) return false;
    if (dateFilter && !r.timestamp.startsWith(dateFilter)) return false;
    return true;
  }) ?? [];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gray-50 dark:bg-gray-900">
        <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Eye className="w-8 h-8 text-indigo-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Vision Transformer 분석</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              Swin V2, Cross-ViT, timm 앙상블 기반 딥페이크 탐지
            </p>
          </div>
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
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: '분석 완료 수', value: data?.total ?? 0, icon: Grid3X3, color: 'text-indigo-500' },
          { label: '평균 Swin V2', value: (data?.avg_swin_v2 ?? 0).toFixed(3), icon: BarChart3, color: 'text-blue-500' },
          { label: '평균 Cross-ViT', value: (data?.avg_cross_vit ?? 0).toFixed(3), icon: BarChart3, color: 'text-purple-500' },
          { label: '평균 timm', value: (data?.avg_timm ?? 0).toFixed(3), icon: BarChart3, color: 'text-teal-500' },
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

      {/* Threshold Slider */}
      <div className="bg-white dark:bg-gray-800 rounded-xl p-4 shadow-sm border border-gray-200 dark:border-gray-700">
        <div className="flex items-center gap-3">
          <SlidersHorizontal className="w-5 h-5 text-gray-500" />
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
            최소 앙상블 스코어 필터: <span className="text-indigo-500 font-bold">{threshold.toFixed(2)}</span>
          </label>
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={threshold}
            onChange={(e) => setThreshold(parseFloat(e.target.value))}
            className="flex-1 accent-indigo-500"
          />
          <span className="text-xs text-gray-400">{filteredResults.length}건 표시</span>
        </div>
      </div>

      {/* Date & Verdict Filters */}
      <div className="flex items-center gap-4 flex-wrap">
        <div className="flex items-center gap-2">
          <span className="text-sm text-gray-600 dark:text-gray-400">날짜:</span>
          <input
            type="date"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
          />
          {dateFilter && (
            <button onClick={() => setDateFilter('')} className="text-xs text-gray-400 hover:text-gray-600">초기화</button>
          )}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm text-gray-600 dark:text-gray-400">판정:</span>
          {(['all', 'REAL', 'FAKE', 'UNCERTAIN'] as const).map((v) => (
            <button
              key={v}
              onClick={() => setVerdictFilter(v)}
              className={clsx(
                'px-3 py-1 rounded-full text-xs font-medium transition',
                verdictFilter === v
                  ? 'bg-indigo-600 text-white'
                  : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300'
              )}
            >
              {v === 'all' ? '전체' : v}
            </button>
          ))}
        </div>
        <span className="text-xs text-gray-400">{filteredResults.length}건</span>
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
                    <div className="w-28 text-center font-medium text-gray-600 dark:text-gray-300">날짜</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Swin V2</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Cross-ViT</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">timm</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">앙상블</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">판정</div>
                    <div className="w-8" />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredResults.map((r) => (
                <tr key={r.id} className="group">
                  <td colSpan={8} className="p-0">
                    <div>
                      <div
                        className="flex items-center cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 px-4 py-3"
                        onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                      >
                        <div className="flex-1 truncate font-medium text-gray-900 dark:text-white">{r.filename}</div>
                        <div className="w-28 text-center text-gray-500 dark:text-gray-400 text-xs">
                          {new Date(r.timestamp).toLocaleDateString('ko-KR')}
                        </div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.swin_v2_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.cross_vit_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.timm_score ?? 0).toFixed(3)}</div>
                        <div className="w-20 text-center font-mono font-bold text-gray-900 dark:text-white">{(r.ensemble_score ?? 0).toFixed(3)}</div>
                        <div className="w-24 text-center">{verdictBadge(r.verdict)}</div>
                        <div className="w-8 text-center">
                          {expandedId === r.id ? (
                            <ChevronUp className="w-4 h-4 text-gray-400" />
                          ) : (
                            <ChevronDown className="w-4 h-4 text-gray-400" />
                          )}
                        </div>
                      </div>

                      {/* Expanded Detail */}
                      {expandedId === r.id && (
                        <div className="px-6 pb-5 pt-2 bg-gray-50 dark:bg-gray-850 border-t border-gray-200 dark:border-gray-700 space-y-4">
                          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                            {/* Attention Heatmap */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Attention Heatmap</h4>
                              <div className="grid grid-cols-16 gap-px bg-gray-300 dark:bg-gray-600 rounded overflow-hidden" style={{ gridTemplateColumns: 'repeat(16, 1fr)' }}>
                                {Array.from({ length: 256 }).map((_, i) => {
                                  const cell = { value: (r.attention_heatmap as any)?.[Math.floor(i / 16)]?.[i % 16] ?? 0 };
                                  const val = cell?.value ?? 0;
                                  return (
                                    <div
                                      key={i}
                                      className={clsx('aspect-square', heatmapColor(val))}
                                      title={`(${i % 16},${Math.floor(i / 16)}) = ${val.toFixed(2)}`}
                                    />
                                  );
                                })}
                              </div>
                            </div>

                            {/* Manipulation Regions */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Manipulation Regions</h4>
                              {r.manipulation_regions.length === 0 ? (
                                <p className="text-xs text-gray-400">탐지된 조작 영역 없음</p>
                              ) : (
                                <ul className="space-y-2">
                                  {(r.manipulation_regions || []).map((region, idx) => (
                                    <li key={idx} className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                      <div className="flex items-center justify-between">
                                        <span className="text-sm font-medium text-gray-800 dark:text-gray-200">{region.label}</span>
                                        {verdictIcon(region.confidence > 0.7 ? 'fake' : 'uncertain')}
                                      </div>
                                      <p className="text-xs text-gray-500 mt-1">
                                        bbox: [{Array.isArray(region.bbox) ? region.bbox.join(', ') : String(region.bbox ?? '')}] &middot; conf: {((region.confidence ?? 0) * 100).toFixed(1)}%
                                      </p>
                                    </li>
                                  ))}
                                </ul>
                              )}
                              <div className="mt-3 p-3 bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700">
                                <span className="text-xs text-gray-500">Temporal Consistency</span>
                                <p className="text-lg font-bold text-gray-900 dark:text-white">{((r.temporal_consistency ?? 0) * 100).toFixed(1)}%</p>
                              </div>
                            </div>

                            {/* Model Contributions */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Model Contributions</h4>
                              <div className="space-y-3">
                                {Object.entries(r.model_contributions ?? {}).map(([name, weight]) => (
                                  <div key={name}>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-gray-700 dark:text-gray-300">{name}</span>
                                      <span className="text-gray-500">
                                        weight: {((weight ?? 0) * 100).toFixed(0)}%
                                      </span>
                                    </div>
                                    {scoreBar(weight ?? 0, name.includes('swin') ? 'bg-blue-500' : name.includes('cross') ? 'bg-purple-500' : 'bg-teal-500')}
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
                    필터 조건에 맞는 결과가 없습니다. 임계값을 조정해 주세요.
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
