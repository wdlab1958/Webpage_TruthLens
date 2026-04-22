import React, { useState, useEffect } from 'react';
import {
  Mic2,
  Loader2,
  RefreshCw,
  AudioLines,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Radio,
  Clock,
  Crosshair,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface SyncTimelinePoint {
  timestamp_ms: number;
  audio_offset: number;
  visual_offset: number;
  sync_diff: number;
}

interface MicroTimingDetail {
  segment: string;
  delay_ms: number;
  severity: 'low' | 'medium' | 'high';
}

interface LipForensicsResult {
  id: string;
  filename: string;
  timestamp: string;
  lip_forensics_score: number;
  syncnet_score: number;
  temporal_transformer_score: number;
  detected_tool: string | null;
  delay_ms: number;
  verdict: 'real' | 'fake' | 'uncertain';
  lip_roi_url: string | null;
  sync_timeline: SyncTimelinePoint[];
  micro_timing: MicroTimingDetail[];
}

interface ToolStat {
  count: number;
}

interface LipForensicsSummary {
  total: number;
  avg_lip: number;
  avg_syncnet: number;
  tool_stats: Record<string, ToolStat>;
}

interface LipForensicsData {
  results: LipForensicsResult[];
  summary: LipForensicsSummary;
}

const LIP_TOOLS = ['Wav2Lip', 'VideoRetalking', 'Diff2Lip', 'IP-Lap', 'PC-AVS', 'LipGAN'];

export default function LipForensicsPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<LipForensicsData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/lip-forensics');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '립싱크 포렌식 데이터 로드 실패'));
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

  const severityColor = (s: string) => {
    if (s === 'high') return 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400';
    if (s === 'medium') return 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400';
    return 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400';
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  const toolStatsMap = data?.summary?.tool_stats ?? {};

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Mic2 className="w-7 h-7 text-rose-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">립싱크 포렌식</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              LipForensics / SyncNet / Vision Temporal Transformer 기반 립싱크 위변조 탐지
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-rose-600 text-white rounded-lg hover:bg-rose-700 transition">
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <AudioLines className="w-6 h-6 text-rose-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">총 분석 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.summary?.total ?? 0}</div>
              </div>
            </div>
          </div>
          {[
            { label: 'LipForensics 평균', value: data?.summary?.avg_lip, icon: Crosshair, color: 'text-rose-500' },
            { label: 'SyncNet 평균', value: data?.summary?.avg_syncnet, icon: Radio, color: 'text-blue-500' },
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

        {/* Tool Detection Cards */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 mb-6">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">대응 도구별 탐지 건수</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            {LIP_TOOLS.map((tool) => {
              const det = toolStatsMap[tool];
              return (
                <div key={tool} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                  <div className="text-sm font-medium text-gray-900 dark:text-white mb-1">{tool}</div>
                  <div className={clsx('text-lg font-bold', det ? 'text-rose-500' : 'text-gray-400')}>
                    {det ? det.count : 'N/A'}
                  </div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                    {det ? `${det.count}건` : '데이터 없음'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm table-fixed">
              <thead className="bg-gray-50 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                <tr>
                  <th className="w-[20%] px-4 py-3 text-left">파일명 / Video ID</th>
                  <th className="w-[12%] px-4 py-3 text-right">LipForensics</th>
                  <th className="w-[11%] px-4 py-3 text-right">SyncNet</th>
                  <th className="w-[12%] px-4 py-3 text-right">Transformer</th>
                  <th className="w-[13%] px-4 py-3 text-center">탐지 도구</th>
                  <th className="w-[10%] px-4 py-3 text-right">Delay(ms)</th>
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
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.lip_forensics_score ?? 0))}>{((r.lip_forensics_score ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.syncnet_score ?? 0))}>{((r.syncnet_score ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.temporal_transformer_score ?? 0))}>{((r.temporal_transformer_score ?? 0) * 100).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-center">
                      {r.detected_tool ? (
                        <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-700 dark:bg-rose-900/30 dark:text-rose-300 text-xs font-medium">{r.detected_tool}</span>
                      ) : (
                        <span className="text-gray-400 text-xs">미식별</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-gray-600 dark:text-gray-400">{(r.delay_ms ?? 0).toFixed(0)}</td>
                    <td className="px-4 py-3 text-center">{verdictBadge(r.verdict)}</td>
                    <td className="px-4 py-3 text-center">
                      {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400 inline" /> : <ChevronDown className="w-4 h-4 text-gray-400 inline" />}
                    </td>
                  </tr>
                  {expandedId === r.id && (
                  <tr key={`${r.id}-detail`}>
                    <td colSpan={8} className="p-0">
                      <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                        {/* ── Lip Region ROI + Interpretation ── */}
                        <div>
                          <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">입술 영역 ROI (Lip Region of Interest)</h3>
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Left: ROI Visualization */}
                            <div>
                              {r.lip_roi_url ? (
                                <img src={r.lip_roi_url} alt="Lip ROI" className="w-full h-36 object-cover rounded-lg bg-gray-100 dark:bg-gray-700" />
                              ) : (
                                <div className="w-full h-36 rounded-lg bg-gray-100 dark:bg-gray-700 flex items-center justify-center text-gray-400 text-sm">
                                  ROI 시각화 대기 중
                                </div>
                              )}
                            </div>

                            {/* Right: Interpretation Text */}
                            <div className="p-4 rounded-lg bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800">
                              <h4 className="text-xs font-bold text-blue-700 dark:text-blue-400 mb-2 uppercase tracking-wide">ROI 분석 해설</h4>
                              <div className="space-y-2 text-xs text-gray-700 dark:text-gray-300 leading-relaxed">
                                <p>
                                  <strong>LipForensics 점수 {((r.lip_forensics_score ?? 0) * 100).toFixed(0)}%</strong>
                                  {(r.lip_forensics_score ?? 0) >= 0.7
                                    ? ' — 입술 움직임에서 심각한 부자연스러움이 탐지되었습니다. 딥페이크로 입술을 합성했을 가능성이 높습니다.'
                                    : (r.lip_forensics_score ?? 0) >= 0.4
                                    ? ' — 입술 영역에서 경미한 이상이 감지되었습니다. 압축 아티팩트 또는 저해상도에 의한 것일 수 있으나, 추가 확인이 권장됩니다.'
                                    : ' — 입술 움직임이 자연스러운 범위 내에 있습니다. 조작 흔적이 발견되지 않았습니다.'}
                                </p>
                                <p>
                                  <strong>SyncNet 점수 {((r.syncnet_score ?? 0) * 100).toFixed(0)}%</strong>
                                  {(r.syncnet_score ?? 0) >= 0.7
                                    ? ' — 음성과 입 모양의 동기화가 크게 어긋나 있습니다. 다른 사람의 음성을 입힌 립싱크 조작이 의심됩니다.'
                                    : (r.syncnet_score ?? 0) >= 0.4
                                    ? ' — 음성-입술 동기화에 약간의 편차가 존재합니다. 네트워크 지연이나 인코딩 문제일 수 있습니다.'
                                    : ' — 음성과 입 모양이 정확하게 동기화되어 있습니다.'}
                                </p>
                                <p>
                                  <strong>Delay {(r.delay_ms ?? 0).toFixed(0)}ms</strong>
                                  {Math.abs(r.delay_ms ?? 0) > 100
                                    ? ` — 음성 대비 영상이 ${(r.delay_ms ?? 0).toFixed(0)}ms 지연됩니다. 50ms 이상의 편차는 조작의 강력한 징후입니다.`
                                    : ` — 동기화 편차가 정상 범위(±50ms) 이내입니다.`}
                                </p>
                                {r.detected_tool && (
                                  <p className="mt-1 p-2 bg-red-50 dark:bg-red-900/20 rounded border border-red-200 dark:border-red-700 text-red-700 dark:text-red-400">
                                    ⚠ 탐지된 생성 도구: <strong>{r.detected_tool}</strong> — 이 도구는 음성에 맞춰 입술을 합성하는 립싱크 딥페이크 도구입니다.
                                  </p>
                                )}
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* ── Audio-Visual Sync Timeline + Interpretation ── */}
                        <div>
                          <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">오디오-비주얼 동기화 타임라인</h3>
                          <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
                            {/* Left 3/5: Timeline bars */}
                            <div className="md:col-span-3">
                              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                                {r.sync_timeline?.map((pt, i) => (
                                  <div key={i} className="flex items-center gap-3">
                                    <span className="text-xs text-gray-500 dark:text-gray-400 w-16 text-right font-mono">{pt.timestamp_ms}ms</span>
                                    <div className="flex-1 flex gap-1 items-center">
                                      <div className="w-1/2 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden flex justify-end">
                                        <div className="h-full bg-blue-500 rounded-full" style={{ width: `${Math.min(Math.abs(pt.audio_offset) * 10, 100)}%` }} />
                                      </div>
                                      <div className="w-1/2 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden">
                                        <div className="h-full bg-rose-500 rounded-full" style={{ width: `${Math.min(Math.abs(pt.visual_offset) * 10, 100)}%` }} />
                                      </div>
                                    </div>
                                    <span className={clsx('text-xs font-mono w-14 text-right', Math.abs(pt.sync_diff) > 5 ? 'text-red-500' : 'text-green-500')}>
                                      {(pt.sync_diff ?? 0) > 0 ? '+' : ''}{(pt.sync_diff ?? 0).toFixed(1)}
                                    </span>
                                  </div>
                                ))}
                                {(!r.sync_timeline || r.sync_timeline.length === 0) && <p className="text-sm text-gray-400">타임라인 데이터 없음</p>}
                              </div>
                              <div className="flex gap-4 mt-2 text-xs text-gray-400">
                                <span className="flex items-center gap-1"><span className="w-3 h-2 bg-blue-500 rounded" /> Audio (음성 오프셋)</span>
                                <span className="flex items-center gap-1"><span className="w-3 h-2 bg-rose-500 rounded" /> Visual (영상 오프셋)</span>
                              </div>
                            </div>

                            {/* Right 2/5: Interpretation */}
                            <div className="md:col-span-2 p-4 rounded-lg bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800">
                              <h4 className="text-xs font-bold text-amber-700 dark:text-amber-400 mb-2 uppercase tracking-wide">타임라인 판독법</h4>
                              <div className="space-y-2 text-xs text-gray-700 dark:text-gray-300 leading-relaxed">
                                <p><strong>파란 바 (Audio)</strong> — 해당 시점에서 음성 신호의 에너지 크기입니다. 발화 구간에서 길어집니다.</p>
                                <p><strong>빨간 바 (Visual)</strong> — 해당 시점에서 입술 움직임의 크기입니다. 발음에 따라 변화합니다.</p>
                                <p><strong>오른쪽 숫자</strong> — 음성과 영상의 동기화 편차입니다.
                                  <span className="text-green-600 font-semibold"> 초록색</span>이면 정상 동기화,
                                  <span className="text-red-600 font-semibold"> 빨간색</span>이면 편차가 커서 조작 의심입니다.
                                </p>
                                {(() => {
                                  const diffs = (r.sync_timeline || []).map(pt => Math.abs(pt.sync_diff));
                                  const maxDiff = Math.max(...diffs, 0);
                                  const avgDiff = diffs.length > 0 ? diffs.reduce((a, b) => a + b, 0) / diffs.length : 0;
                                  const badCount = diffs.filter(d => d > 5).length;
                                  return (
                                    <p className="mt-1 p-2 bg-white dark:bg-gray-800 rounded text-xs">
                                      <strong>종합:</strong> 최대 편차 {maxDiff.toFixed(1)}, 평균 편차 {avgDiff.toFixed(1)}, 이상 구간 {badCount}/{diffs.length}개
                                      {badCount > diffs.length * 0.5
                                        ? ' → 전체적으로 동기화가 불량합니다. 음성 변조 가능성이 높습니다.'
                                        : badCount > 0
                                        ? ' → 일부 구간에서 편차가 감지되었습니다. 해당 구간의 편집 여부를 확인하십시오.'
                                        : ' → 동기화가 양호합니다.'}
                                    </p>
                                  );
                                })()}
                              </div>
                            </div>
                          </div>
                        </div>

                        {/* ── Micro-Timing Analysis ── */}
                        <div>
                          <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">마이크로 타이밍 분석</h3>
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                            {r.micro_timing?.map((mt, i) => (
                              <div key={i} className="flex items-center justify-between p-2 rounded-lg bg-gray-50 dark:bg-gray-700">
                                <div className="flex items-center gap-2">
                                  <Clock className="w-3.5 h-3.5 text-gray-400" />
                                  <span className="text-sm text-gray-900 dark:text-white">{mt.segment}</span>
                                </div>
                                <div className="flex items-center gap-2">
                                  <span className="text-sm font-mono text-gray-600 dark:text-gray-400">{mt.delay_ms}ms</span>
                                  <span className={clsx('px-1.5 py-0.5 rounded text-xs font-medium', severityColor(mt.severity))}>
                                    {mt.severity}
                                  </span>
                                </div>
                              </div>
                            ))}
                            {(!r.micro_timing || r.micro_timing.length === 0) && <p className="text-sm text-gray-400">타이밍 데이터 없음</p>}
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
