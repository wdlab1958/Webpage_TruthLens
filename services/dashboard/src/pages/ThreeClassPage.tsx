import React, { useState, useEffect } from 'react';
import {
  Layers,
  Loader2,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
  ShieldOff,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Bug,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface FeatureChannels {
  identity: number;
  spatial: number;
  frequency: number;
}

interface ThreeClassResult {
  id: string;
  filename: string;
  real_prob: number;
  fake_prob: number;
  anti_forensic_prob: number;
  predicted_class: 'real' | 'fake' | 'anti_forensic';
  features: FeatureChannels;
  adag_attack_detected: string | null;
  verdict: 'real' | 'fake' | 'anti_forensic';
  timestamp: string;
}

interface ADAGAttackStat {
  type: string;
  count: number;
}

interface ThreeClassSummary {
  total: number;
  real_ratio: number;
  fake_ratio: number;
  anti_forensic_ratio: number;
}

interface ThreeClassData {
  results: ThreeClassResult[];
  summary: ThreeClassSummary;
  adag_stats: ADAGAttackStat[];
}

const CLASS_CONFIG: Record<string, { label: string; color: string; bgColor: string; darkBg: string; darkText: string }> = {
  real: { label: 'REAL', color: 'text-green-600', bgColor: 'bg-green-100', darkBg: 'dark:bg-green-900/30', darkText: 'dark:text-green-400' },
  fake: { label: 'FAKE', color: 'text-red-600', bgColor: 'bg-red-100', darkBg: 'dark:bg-red-900/30', darkText: 'dark:text-red-400' },
  anti_forensic: { label: 'ANTI-FORENSIC', color: 'text-purple-600', bgColor: 'bg-purple-100', darkBg: 'dark:bg-purple-900/30', darkText: 'dark:text-purple-400' },
};

const ADAG_ATTACK_LABELS: Record<string, string> = {
  'gan_fingerprint_disruption': 'GAN Fingerprint Disruption',
  'temporal_manipulation': 'Temporal Manipulation',
  'bio_signal_injection': 'Bio Signal Injection',
  'text_humanization': 'Text Humanization',
};

export default function ThreeClassPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<ThreeClassData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filterClass, setFilterClass] = useState<string>('all');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/three-class');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '3-Class 분류 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const classBadge = (cls: string) => {
    const cfg = CLASS_CONFIG[cls] ?? CLASS_CONFIG.fake;
    return (
      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', cfg.bgColor, cfg.color, cfg.darkBg, cfg.darkText)}>
        {cfg.label}
      </span>
    );
  };

  const pct = (v: number) => (v * 100).toFixed(1);

  const filteredResults = data?.results?.filter(
    (r) => filterClass === 'all' || r.predicted_class === filterClass,
  ) ?? [];

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  const s = data?.summary;

  // Donut-style visualization using CSS
  const classDistribution = [
    { key: 'real', ratio: s?.real_ratio ?? 0, color: 'bg-green-500', label: 'Real' },
    { key: 'fake', ratio: s?.fake_ratio ?? 0, color: 'bg-red-500', label: 'Fake' },
    { key: 'anti_forensic', ratio: s?.anti_forensic_ratio ?? 0, color: 'bg-purple-500', label: 'Anti-Forensic' },
  ];

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Layers className="w-7 h-7 text-violet-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">3-Class Classification</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              Real / Fake / Anti-Forensic 3-Class 분류 및 ADAG 공격 탐지
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-violet-600 text-white rounded-lg hover:bg-violet-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          {[
            { label: '분석 수', value: s?.total ?? 0, icon: Layers, color: 'text-violet-500' },
            { label: 'Real 비율', value: `${pct(s?.real_ratio ?? 0)}%`, icon: ShieldCheck, color: 'text-green-500' },
            { label: 'Fake 비율', value: `${pct(s?.fake_ratio ?? 0)}%`, icon: ShieldAlert, color: 'text-red-500' },
            { label: 'Anti-Forensic 비율', value: `${pct(s?.anti_forensic_ratio ?? 0)}%`, icon: ShieldOff, color: 'text-purple-500' },
          ].map((c, i) => (
            <div key={i} className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
              <div className="flex items-center gap-3">
                <c.icon className={clsx('w-6 h-6', c.color)} />
                <div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">{c.label}</div>
                  <div className="text-xl font-bold text-gray-900 dark:text-white">{c.value}</div>
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          {/* 3-Class Distribution */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">3-Class 분포</h2>
            <div className="flex items-center gap-8">
              {/* Visual ring */}
              <div className="relative w-36 h-36 flex-shrink-0">
                <svg viewBox="0 0 36 36" className="w-full h-full -rotate-90">
                  {(() => {
                    let offset = 0;
                    const colors = ['#22c55e', '#ef4444', '#a855f7'];
                    return classDistribution.map((d, i) => {
                      const dash = d.ratio * 100;
                      const el = (
                        <circle key={d.key} cx="18" cy="18" r="15.9" fill="none" stroke={colors[i]} strokeWidth="3.2"
                          strokeDasharray={`${dash} ${100 - dash}`} strokeDashoffset={`${-offset}`} />
                      );
                      offset += dash;
                      return el;
                    });
                  })()}
                </svg>
                <div className="absolute inset-0 flex items-center justify-center">
                  <div className="text-center">
                    <div className="text-2xl font-bold text-gray-900 dark:text-white">{s?.total ?? 0}</div>
                    <div className="text-xs text-gray-400">total</div>
                  </div>
                </div>
              </div>
              {/* Legend */}
              <div className="space-y-3 flex-1">
                {classDistribution.map((d) => (
                  <div key={d.key} className="flex items-center gap-3">
                    <div className={clsx('w-3 h-3 rounded-full', d.color)} />
                    <span className="text-sm text-gray-700 dark:text-gray-300 flex-1">{d.label}</span>
                    <span className="text-sm font-bold text-gray-900 dark:text-white">{pct(d.ratio)}%</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* ADAG Attack Stats */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
              <Bug className="w-5 h-5 text-amber-500" /> ADAG 공격 탐지 현황
            </h2>
            <div className="space-y-3">
              {(data?.adag_stats ?? []).map((stat) => {
                const maxCount = Math.max(...(data?.adag_stats?.map((a) => a.count) ?? [1]));
                return (
                  <div key={stat.type}>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-gray-700 dark:text-gray-300">{ADAG_ATTACK_LABELS[stat.type] ?? stat.type}</span>
                      <span className="font-bold text-gray-900 dark:text-white">{stat.count}</span>
                    </div>
                    <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-3">
                      <div className="h-3 rounded-full bg-amber-500 transition-all" style={{ width: `${(stat.count / maxCount) * 100}%` }} />
                    </div>
                  </div>
                );
              })}
              {(data?.adag_stats ?? []).length === 0 && (
                <p className="text-sm text-gray-400 text-center py-4">탐지된 ADAG 공격 없음</p>
              )}
            </div>
          </div>
        </div>

        {/* Filter */}
        <div className="flex items-center gap-3 mb-4">
          <span className="text-sm text-gray-500 dark:text-gray-400">필터:</span>
          {['all', 'real', 'fake', 'anti_forensic'].map((v) => (
            <button
              key={v}
              onClick={() => setFilterClass(v)}
              className={clsx(
                'px-3 py-1 rounded-full text-xs font-medium transition',
                filterClass === v
                  ? 'bg-violet-600 text-white'
                  : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600',
              )}
            >
              {v === 'all' ? '전체' : (CLASS_CONFIG[v]?.label ?? v)}
            </button>
          ))}
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700">
                <tr>
                  {['파일명 / Video ID', 'Real', 'Fake', 'Anti-Forensic', '분류', 'ADAG 공격', '판정', ''].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                {filteredResults.map((r) => (
                  <React.Fragment key={r.id}>
                    <tr className="hover:bg-gray-50 dark:hover:bg-gray-750 transition cursor-pointer" onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}>
                      <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-[180px] truncate">{r.filename}</td>
                      <td className="px-4 py-3 font-mono text-green-600 dark:text-green-400">{pct(r.real_prob)}%</td>
                      <td className="px-4 py-3 font-mono text-red-600 dark:text-red-400">{pct(r.fake_prob)}%</td>
                      <td className="px-4 py-3 font-mono text-purple-600 dark:text-purple-400">{pct(r.anti_forensic_prob)}%</td>
                      <td className="px-4 py-3">{classBadge(r.predicted_class)}</td>
                      <td className="px-4 py-3">
                        {r.adag_attack_detected ? (
                          <span className="flex items-center gap-1 text-amber-600 dark:text-amber-400 text-xs">
                            <AlertTriangle className="w-3 h-3" />
                            {ADAG_ATTACK_LABELS[r.adag_attack_detected] ?? r.adag_attack_detected}
                          </span>
                        ) : (
                          <span className="text-gray-400 text-xs">-</span>
                        )}
                      </td>
                      <td className="px-4 py-3">{classBadge(r.verdict)}</td>
                      <td className="px-4 py-3">{expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}</td>
                    </tr>
                    {expandedId === r.id && (
                      <tr key={`${r.id}-expand`}>
                        <td colSpan={8} className="px-4 py-4 bg-gray-50 dark:bg-gray-750">
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Feature Channels */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-3">Feature Channels (Identity / Spatial / Frequency)</h4>
                              <div className="space-y-3">
                                {[
                                  { label: 'Identity', value: (r.features?.identity ?? 0), color: 'bg-blue-500' },
                                  { label: 'Spatial', value: (r.features?.spatial ?? 0), color: 'bg-emerald-500' },
                                  { label: 'Frequency', value: (r.features?.frequency ?? 0), color: 'bg-orange-500' },
                                ].map((ch) => (
                                  <div key={ch.label}>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-gray-600 dark:text-gray-400">{ch.label}</span>
                                      <span className="font-mono font-bold">{pct(ch.value)}%</span>
                                    </div>
                                    <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-3">
                                      <div className={clsx('h-3 rounded-full transition-all', ch.color)} style={{ width: `${ch.value * 100}%` }} />
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                            {/* Attack Trace Analysis */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-3">Attack Trace Analysis</h4>
                              {r.adag_attack_detected ? (
                                <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800">
                                  <div className="flex items-center gap-2 mb-2">
                                    <AlertTriangle className="w-4 h-4 text-amber-600" />
                                    <span className="text-sm font-semibold text-amber-800 dark:text-amber-300">
                                      {ADAG_ATTACK_LABELS[r.adag_attack_detected] ?? r.adag_attack_detected}
                                    </span>
                                  </div>
                                  <p className="text-xs text-amber-700 dark:text-amber-400">
                                    Anti-Forensic 공격 흔적이 탐지되었습니다. 해당 파일은 위조 후 탐지 회피를 위한 후처리가 적용된 것으로 판단됩니다.
                                  </p>
                                  <div className="mt-2 grid grid-cols-3 gap-2 text-center">
                                    <div className="p-2 bg-white dark:bg-gray-800 rounded">
                                      <div className="text-xs text-gray-500">Real</div>
                                      <div className="font-mono font-bold text-green-600">{pct(r.real_prob)}%</div>
                                    </div>
                                    <div className="p-2 bg-white dark:bg-gray-800 rounded">
                                      <div className="text-xs text-gray-500">Fake</div>
                                      <div className="font-mono font-bold text-red-600">{pct(r.fake_prob)}%</div>
                                    </div>
                                    <div className="p-2 bg-white dark:bg-gray-800 rounded">
                                      <div className="text-xs text-gray-500">Anti-F.</div>
                                      <div className="font-mono font-bold text-purple-600">{pct(r.anti_forensic_prob)}%</div>
                                    </div>
                                  </div>
                                </div>
                              ) : (
                                <div className="p-4 rounded-lg bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800">
                                  <div className="flex items-center gap-2">
                                    <ShieldCheck className="w-4 h-4 text-green-600" />
                                    <span className="text-sm text-green-800 dark:text-green-300">ADAG 공격 흔적 미탐지</span>
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
          {filteredResults.length === 0 && (
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">분석 결과가 없습니다</div>
          )}
        </div>
      </div>
    </div>
  );
}
