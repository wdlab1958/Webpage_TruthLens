import React, { useState, useEffect } from 'react';
import {
  Move3D,
  Loader2,
  RefreshCw,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Gauge,
  GitCompareArrows,
  Zap,
  RotateCcw,
  Hash,
  ArrowUpDown,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface PoseAngles {
  pitch: number;
  yaw: number;
  roll: number;
}

interface PoseDisplacement {
  x: number;
  y: number;
  z: number;
}

interface VelocityTimelinePoint {
  timestamp_ms: number;
  angular_velocity: number;
  linear_velocity: number;
  acceleration: number;
}

interface PhysicsViolation {
  type: string;
  description: string;
  frame: number;
  severity: 'low' | 'medium' | 'high';
}

interface PoseExpressionCorrelation {
  expression: string;
  expected_pose: string;
  actual_deviation: number;
  is_natural: boolean;
}

interface HeadPoseResult {
  id: string;
  filename: string;
  timestamp: string;
  inertia_score: number;
  pose_expression_correlation: number;
  jerk_anomaly_ratio: number;
  angular_velocity_consistency: number;
  verdict: 'real' | 'fake' | 'uncertain';
  pose_6dof: PoseAngles;
  displacement: PoseDisplacement;
  velocity_timeline: VelocityTimelinePoint[];
  physics_violations: PhysicsViolation[];
  pose_expression_details: PoseExpressionCorrelation[];
}

interface HeadPoseData {
  results: HeadPoseResult[];
  total: number;
  avg_inertia_score: number;
  avg_pose_expression_correlation: number;
  avg_jerk_anomaly_ratio: number;
}

export default function HeadPosePage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<HeadPoseData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/head-pose');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '머리 포즈 역학 데이터 로드 실패'));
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
  const anomalyColor = (s: number) => (s >= 0.3 ? 'text-red-500' : s >= 0.15 ? 'text-yellow-500' : 'text-green-500');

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
              <Move3D className="w-7 h-7 text-emerald-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">머리 포즈 역학 분석</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              6DoF 물리적 관성, 포즈-표정 상관, jerk 이상 탐지
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition">
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Hash className="w-6 h-6 text-emerald-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">총 분석 수</div>
                <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total ?? 0}</div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Gauge className="w-6 h-6 text-blue-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">물리적 관성 점수</div>
                <div className={clsx('text-xl font-bold', scoreColor(data?.avg_inertia_score ?? 0))}>
                  {((data?.avg_inertia_score ?? 0) * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <GitCompareArrows className="w-6 h-6 text-purple-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">포즈-표정 상관</div>
                <div className={clsx('text-xl font-bold', scoreColor(data?.avg_pose_expression_correlation ?? 0))}>
                  {((data?.avg_pose_expression_correlation ?? 0) * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center gap-3">
              <Zap className="w-6 h-6 text-orange-500" />
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">Jerk 이상 비율</div>
                <div className={clsx('text-xl font-bold', anomalyColor(data?.avg_jerk_anomaly_ratio ?? 0))}>
                  {((data?.avg_jerk_anomaly_ratio ?? 0) * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* 6DoF Visualization (latest result) */}
        {data?.results?.[0] && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 mb-6">
            <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">6DoF 포즈 시각화 (최근 분석)</h2>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
              {[
                { label: 'Pitch', value: (data.results?.[0]?.pose_6dof?.pitch ?? 0), unit: 'deg', icon: RotateCcw, color: 'text-red-500' },
                { label: 'Yaw', value: (data.results?.[0]?.pose_6dof?.yaw ?? 0), unit: 'deg', icon: RotateCcw, color: 'text-blue-500' },
                { label: 'Roll', value: (data.results?.[0]?.pose_6dof?.roll ?? 0), unit: 'deg', icon: RotateCcw, color: 'text-green-500' },
                { label: 'X 변위', value: 0, unit: 'px', icon: ArrowUpDown, color: 'text-red-400' },
                { label: 'Y 변위', value: 0, unit: 'px', icon: ArrowUpDown, color: 'text-blue-400' },
                { label: 'Z 변위', value: 0, unit: 'px', icon: ArrowUpDown, color: 'text-green-400' },
              ].map((item) => (
                <div key={item.label} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                  <item.icon className={clsx('w-5 h-5 mx-auto mb-1', item.color)} />
                  <div className="text-xs text-gray-500 dark:text-gray-400">{item.label}</div>
                  <div className="text-lg font-bold text-gray-900 dark:text-white mt-0.5">
                    {(item.value ?? 0).toFixed(2)}<span className="text-xs text-gray-400 ml-0.5">{item.unit}</span>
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
                  <th className="w-[22%] px-4 py-3 text-left">파일명</th>
                  <th className="w-[13%] px-4 py-3 text-right">관성 점수</th>
                  <th className="w-[15%] px-4 py-3 text-right">포즈-표정 상관</th>
                  <th className="w-[12%] px-4 py-3 text-right">Jerk 이상</th>
                  <th className="w-[14%] px-4 py-3 text-right">각속도 일관성</th>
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
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.inertia_score ?? 0))}>{((r.inertia_score ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.pose_expression_correlation ?? 0))}>{((r.pose_expression_correlation ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', anomalyColor(r.jerk_anomaly_ratio ?? 0))}>{((r.jerk_anomaly_ratio ?? 0) * 100).toFixed(1)}%</td>
                    <td className={clsx('px-4 py-3 text-right font-mono', scoreColor(r.angular_velocity_consistency ?? 0))}>{((r.angular_velocity_consistency ?? 0) * 100).toFixed(1)}%</td>
                    <td className="px-4 py-3 text-center">{verdictBadge(r.verdict)}</td>
                    <td className="px-4 py-3 text-center">
                      {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400 inline" /> : <ChevronDown className="w-4 h-4 text-gray-400 inline" />}
                    </td>
                  </tr>
                  {expandedId === r.id && (
                  <tr key={`${r.id}-detail`}>
                    <td colSpan={7} className="p-0">
                      <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                          {/* 6DoF for this result */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">포즈 각도 / 변위</h3>
                            <div className="grid grid-cols-3 md:grid-cols-6 gap-2">
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">Pitch</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.pose_6dof?.pitch ?? 0).toFixed(2)}</div>
                              </div>
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">Yaw</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.pose_6dof?.yaw ?? 0).toFixed(2)}</div>
                              </div>
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">Roll</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.pose_6dof?.roll ?? 0).toFixed(2)}</div>
                              </div>
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">X</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.displacement?.x ?? 0).toFixed(2)}</div>
                              </div>
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">Y</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.displacement?.y ?? 0).toFixed(2)}</div>
                              </div>
                              <div className="p-2 rounded bg-gray-50 dark:bg-gray-700 text-center">
                                <div className="text-xs text-gray-400">Z</div>
                                <div className="font-bold text-gray-900 dark:text-white">{(r.displacement?.z ?? 0).toFixed(2)}</div>
                              </div>
                            </div>
                          </div>

                          {/* Velocity/Acceleration Timeline */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">속도/가속도 타임라인</h3>
                            <div className="space-y-1.5 max-h-48 overflow-y-auto">
                              {r.velocity_timeline?.slice(0, 30).map((vt, i) => (
                                <div key={i} className="flex items-center gap-2 text-xs">
                                  <span className="font-mono text-gray-500 dark:text-gray-400 w-16 text-right">{vt.timestamp_ms}ms</span>
                                  <div className="flex-1 flex gap-1">
                                    <div className="w-1/3 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden" title="Angular velocity">
                                      <div className="h-full bg-blue-500 rounded-full" style={{ width: `${Math.min(vt.angular_velocity * 20, 100)}%` }} />
                                    </div>
                                    <div className="w-1/3 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden" title="Linear velocity">
                                      <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${Math.min(vt.linear_velocity * 20, 100)}%` }} />
                                    </div>
                                    <div className="w-1/3 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden" title="Acceleration">
                                      <div className={clsx('h-full rounded-full', vt.acceleration > 3 ? 'bg-red-500' : 'bg-yellow-500')} style={{ width: `${Math.min(vt.acceleration * 10, 100)}%` }} />
                                    </div>
                                  </div>
                                  <span className="font-mono text-gray-400 w-28 text-right">
                                    a:{(vt.angular_velocity ?? 0).toFixed(1)} l:{(vt.linear_velocity ?? 0).toFixed(1)} acc:{(vt.acceleration ?? 0).toFixed(1)}
                                  </span>
                                </div>
                              ))}
                              {(!r.velocity_timeline || r.velocity_timeline.length === 0) && <p className="text-sm text-gray-400">타임라인 데이터 없음</p>}
                            </div>
                            <div className="flex gap-4 mt-2 text-xs text-gray-400">
                              <span className="flex items-center gap-1"><span className="w-3 h-2 bg-blue-500 rounded" /> Angular</span>
                              <span className="flex items-center gap-1"><span className="w-3 h-2 bg-emerald-500 rounded" /> Linear</span>
                              <span className="flex items-center gap-1"><span className="w-3 h-2 bg-yellow-500 rounded" /> Acceleration</span>
                            </div>
                          </div>

                          {/* Physics Violations */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">물리 법칙 위반</h3>
                            <div className="space-y-2">
                              {r.physics_violations?.map((pv, i) => (
                                <div key={i} className="flex items-start gap-3 p-2.5 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <AlertTriangle className={clsx('w-4 h-4 mt-0.5', pv.severity === 'high' ? 'text-red-500' : pv.severity === 'medium' ? 'text-yellow-500' : 'text-green-500')} />
                                  <div className="flex-1">
                                    <div className="flex items-center gap-2">
                                      <span className="text-sm font-medium text-gray-900 dark:text-white">{pv.type}</span>
                                      {severityBadge(pv.severity)}
                                      <span className="text-xs text-gray-400 ml-auto">Frame {pv.frame}</span>
                                    </div>
                                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{pv.description}</p>
                                  </div>
                                </div>
                              ))}
                              {(!r.physics_violations || r.physics_violations.length === 0) && <p className="text-sm text-gray-400">물리 위반 미탐지</p>}
                            </div>
                          </div>

                          {/* Pose-Expression Correlation Details */}
                          <div>
                            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">포즈-표정 상관 상세</h3>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                              {r.pose_expression_details?.map((pe, i) => (
                                <div key={i} className="flex items-center justify-between p-2.5 rounded-lg bg-gray-50 dark:bg-gray-700">
                                  <div>
                                    <div className="text-sm font-medium text-gray-900 dark:text-white">{pe.expression}</div>
                                    <div className="text-xs text-gray-500 dark:text-gray-400">예상: {pe.expected_pose}</div>
                                  </div>
                                  <div className="flex items-center gap-2">
                                    <span className="text-xs font-mono text-gray-600 dark:text-gray-400">편차: {(pe.actual_deviation ?? 0).toFixed(2)}</span>
                                    <span className={clsx('px-1.5 py-0.5 rounded text-xs font-medium', pe.is_natural ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400')}>
                                      {pe.is_natural ? '자연' : '부자연'}
                                    </span>
                                  </div>
                                </div>
                              ))}
                              {(!r.pose_expression_details || r.pose_expression_details.length === 0) && <p className="text-sm text-gray-400">상관 데이터 없음</p>}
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
