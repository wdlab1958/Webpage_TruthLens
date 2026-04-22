import React, { useState, useEffect } from 'react';
import {
  ScanFace,
  Loader2,
  RefreshCw,
  Heart,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Activity,
  Zap,
  Hash,
  Frown,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface ActionUnit {
  au_number: number;
  name: string;
  active: boolean;
  intensity: number;
}

interface MicroExpressionEvent {
  timestamp_ms: number;
  emotion: string;
  duration_ms: number;
  confidence: number;
}

interface EmotionTransitionPoint {
  timestamp_ms: number;
  from_emotion: string;
  to_emotion: string;
  naturalness: number;
}

interface MicroExpressionResult {
  id: string;
  filename: string;
  timestamp: string;
  au_consistency: number;
  emotion_transition: number;
  micro_expressions_detected: number;
  impossible_au_pairs: number;
  verdict: 'real' | 'fake' | 'uncertain';
  action_units: ActionUnit[];
  micro_expression_events: MicroExpressionEvent[];
  emotion_transitions: EmotionTransitionPoint[];
}

interface MicroExpressionData {
  results: MicroExpressionResult[];
  total: number;
  avg_au_consistency: number;
  avg_emotion_transition: number;
  total_micro_expressions: number;
}

const AU_DESCRIPTIONS: Record<number, string> = {
  1: '내측 눈썹 올림', 2: '외측 눈썹 올림', 4: '눈썹 내림',
  6: '볼 올림', 7: '눈꺼풀 조임', 9: '코 주름',
  10: '윗입술 올림', 12: '입꼬리 올림', 14: '보조개',
  15: '입꼬리 내림', 17: '턱 올림', 20: '입술 늘림',
  25: '입술 벌림', 26: '턱 벌림', 43: '눈 감기', 45: '눈 깜빡임',
};

export default function MicroExpressionPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<MicroExpressionData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/micro-expression');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, 'FACS 미세 표정 데이터 로드 실패'));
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
              <ScanFace className="w-7 h-7 text-amber-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">FACS 미세 표정 분석</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              Action Unit 일관성, 감정 전이 패턴, 미세표정 탐지
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-700 transition">
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Hash className="w-6 h-6 text-amber-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">총 분석 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total ?? 0}</div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Activity className="w-6 h-6 text-blue-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">AU 일관성 평균</div>
                <div className={clsx('text-xl font-bold', scoreColor(data?.avg_au_consistency ?? 0))}>
                  {((data?.avg_au_consistency ?? 0) * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Heart className="w-6 h-6 text-rose-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">감정 전이 점수</div>
                <div className={clsx('text-xl font-bold', scoreColor(data?.avg_emotion_transition ?? 0))}>
                  {((data?.avg_emotion_transition ?? 0) * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Zap className="w-6 h-6 text-yellow-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">미세표정 탐지 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total_micro_expressions ?? 0}</div>
              </div>
            </div>
          </div>
        </div>

        {/* AU Visualization Grid */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 mb-6">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">주요 Action Unit (FACS)</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {Object.entries(AU_DESCRIPTIONS).map(([num, name]) => (
              <div key={num} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                <div className="text-lg font-bold text-amber-600 dark:text-amber-400">AU{num}</div>
                <div className="text-xs text-gray-600 dark:text-gray-300 mt-1">{name}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm table-fixed">
              <thead className="bg-gray-50 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                <tr>
                  <th className="w-[24%] px-4 py-3 text-left">파일명 / Video ID</th>
                  <th className="w-[13%] px-4 py-3 text-right">AU 일관성</th>
                  <th className="w-[13%] px-4 py-3 text-right">감정 전이</th>
                  <th className="w-[13%] px-4 py-3 text-right">미세표정 수</th>
                  <th className="w-[13%] px-4 py-3 text-right">불가능 AU쌍</th>
                  <th className="w-[14%] px-4 py-3 text-center">판정</th>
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
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.au_consistency))}>{(r.au_consistency * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.emotion_transition))}>{(r.emotion_transition * 100).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-right font-mono text-gray-900 dark:text-white">{r.micro_expressions_detected}</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', r.impossible_au_pairs > 0 ? 'text-red-500' : 'text-green-500')}>{r.impossible_au_pairs}</td>
                    <td className="px-4 py-3 text-center">{verdictBadge(r.verdict)}</td>
                    <td className="px-4 py-3 text-center">
                      {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400 inline" /> : <ChevronDown className="w-4 h-4 text-gray-400 inline" />}
                    </td>
                  </tr>
                  {expandedId === r.id && (
                  <tr key={`${r.id}-detail`}>
                    <td colSpan={7} className="p-0">
                      <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                          {/* AU Detail Grid */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">Action Unit 상세</h3>
                            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                              {r.action_units?.map((au) => (
                                <div key={au.au_number} className={clsx('p-2.5 rounded-lg border', au.active ? 'border-amber-300 dark:border-amber-600 bg-amber-50 dark:bg-amber-900/20' : 'border-gray-200 dark:border-gray-600 bg-gray-50 dark:bg-gray-700')}>
                                  <div className="flex items-center justify-between">
                                    <span className="text-sm font-bold text-gray-900 dark:text-white">AU{au.au_number}</span>
                                    <span className={clsx('text-xs px-1.5 py-0.5 rounded', au.active ? 'bg-amber-200 dark:bg-amber-800 text-amber-800 dark:text-amber-200' : 'bg-gray-200 dark:bg-gray-600 text-gray-600 dark:text-gray-300')}>
                                      {au.active ? 'ACTIVE' : 'OFF'}
                                    </span>
                                  </div>
                                  <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{au.name}</div>
                                  <div className="mt-1.5 bg-gray-200 dark:bg-gray-600 rounded-full h-1.5">
                                    <div className="h-full bg-amber-500 rounded-full" style={{ width: `${au.intensity * 100}%` }} />
                                  </div>
                                  <div className="text-xs text-right text-gray-400 mt-0.5">{(au.intensity * 100).toFixed(0)}%</div>
                                </div>
                              ))}
                              {(!r.action_units || r.action_units.length === 0) && <p className="text-sm text-gray-400 col-span-4">AU 데이터 없음</p>}
                            </div>
                          </div>

                          {/* Emotion Transition Chart */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">감정 전이 흐름</h3>
                            <div className="space-y-2 max-h-48 overflow-y-auto">
                              {r.emotion_transitions?.map((et, i) => (
                                <div key={i} className="flex items-center gap-3 p-2 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <span className="text-xs font-mono text-gray-500 dark:text-gray-400 w-16">{et.timestamp_ms}ms</span>
                                  <span className="px-2 py-0.5 rounded bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 text-xs">{et.from_emotion}</span>
                                  <span className="text-gray-400">→</span>
                                  <span className="px-2 py-0.5 rounded bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 text-xs">{et.to_emotion}</span>
                                  <div className="flex-1" />
                                  <span className={clsx('text-xs font-mono', scoreColor(et.naturalness))}>자연스러움: {(et.naturalness * 100).toFixed(0)}%</span>
                                </div>
                              ))}
                              {(!r.emotion_transitions || r.emotion_transitions.length === 0) && <p className="text-sm text-gray-400">전이 데이터 없음</p>}
                            </div>
                          </div>

                          {/* Micro-expression Events */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">탐지된 미세표정</h3>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                              {r.micro_expression_events?.map((me, i) => (
                                <div key={i} className="flex items-center justify-between p-2.5 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <div className="flex items-center gap-2">
                                    <Frown className="w-4 h-4 text-amber-500" />
                                    <div>
                                      <div className="text-sm font-medium text-gray-900 dark:text-white">{me.emotion}</div>
                                      <div className="text-xs text-gray-500 dark:text-gray-400">{me.timestamp_ms}ms | {me.duration_ms}ms 지속</div>
                                    </div>
                                  </div>
                                  <span className="text-sm font-mono text-gray-600 dark:text-gray-400">{(me.confidence * 100).toFixed(0)}%</span>
                                </div>
                              ))}
                              {(!r.micro_expression_events || r.micro_expression_events.length === 0) && <p className="text-sm text-gray-400">미세표정 미탐지</p>}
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
