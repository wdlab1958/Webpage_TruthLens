import { useState, useEffect } from 'react';
import {
  Activity,
  Loader2,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Radio,
  Waves,
  BarChart3,
  Fingerprint,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface SpectralAnomaly {
  frequency_band: string;
  deviation: number;
  description: string;
}

interface WaveletLevelStat {
  level: number;
  energy: number;
  entropy: number;
  anomaly_score: number;
}

interface AzimuthalPoint {
  angle: number;
  magnitude: number;
}

interface SourceClassification {
  source: string;
  probability: number;
}

interface FrequencyResult {
  id: string;
  filename: string;
  timestamp: string;
  fft_score: number;
  dct_score: number;
  wavelet_score: number;
  gan_fingerprint_score: number;
  source_classification: SourceClassification[];
  verdict: 'real' | 'fake' | 'uncertain';
  spectral_anomalies: SpectralAnomaly[];
  wavelet_levels: WaveletLevelStat[];
  azimuthal_profile: AzimuthalPoint[];
}

interface FrequencySummary {
  total: number;
  avg_fft: number;
  avg_dct: number;
  avg_wavelet: number;
  avg_fingerprint: number;
  source_distribution: Record<string, number>;
}

interface FrequencyData {
  results: FrequencyResult[];
  summary: FrequencySummary;
}

export default function FrequencyAnalysisPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<FrequencyData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/frequency-analysis');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '주파수 분석 데이터 로드 실패'));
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

  const sourceColors: Record<string, string> = {
    StyleGAN2: 'bg-red-500',
    StyleGAN3: 'bg-rose-400',
    ProGAN: 'bg-orange-500',
    'Stable Diffusion': 'bg-violet-500',
    'DALL-E': 'bg-sky-500',
    Midjourney: 'bg-emerald-500',
    Real: 'bg-green-600',
  };

  const maxSourceProb = Math.max(...Object.values(data?.summary?.source_distribution ?? {}), 1);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gray-50 dark:bg-gray-900">
        <Loader2 className="w-8 h-8 animate-spin text-cyan-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Activity className="w-8 h-8 text-cyan-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">주파수 도메인 분석</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">
              FFT, DCT, Wavelet, GAN 핑거프린트 기반 생성 모델 탐지
            </p>
          </div>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2 bg-cyan-600 text-white rounded-lg hover:bg-cyan-700 transition"
        >
          <RefreshCw className="w-4 h-4" />
          새로고침
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {[
          { label: '분석 수', value: data?.summary?.total ?? 0, icon: BarChart3, color: 'text-cyan-500' },
          { label: 'FFT 평균', value: (data?.summary?.avg_fft ?? 0).toFixed(3), icon: Radio, color: 'text-blue-500' },
          { label: 'DCT 평균', value: (data?.summary?.avg_dct ?? 0).toFixed(3), icon: Waves, color: 'text-indigo-500' },
          { label: 'Wavelet 평균', value: (data?.summary?.avg_wavelet ?? 0).toFixed(3), icon: Activity, color: 'text-purple-500' },
          { label: 'GAN FP 평균', value: (data?.summary?.avg_fingerprint ?? 0).toFixed(3), icon: Fingerprint, color: 'text-rose-500' },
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

      {/* Source Classification Chart */}
      <div className="bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-200 dark:border-gray-700">
        <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-4">Source Classification 분포</h3>
        <div className="space-y-3">
          {Object.entries(data?.summary?.source_distribution ?? {}).map(([name, count]) => (
            <div key={name} className="flex items-center gap-3">
              <span className="w-32 text-sm text-gray-600 dark:text-gray-300 truncate">{name}</span>
              <div className="flex-1 bg-gray-200 dark:bg-gray-700 rounded-full h-5 relative overflow-hidden">
                <div
                  className={clsx('h-5 rounded-full transition-all duration-500', sourceColors[name] ?? 'bg-gray-500')}
                  style={{ width: `${(count / maxSourceProb) * 100}%` }}
                />
              </div>
              <span className="w-16 text-right text-sm font-mono text-gray-700 dark:text-gray-300">
                {count}
              </span>
            </div>
          ))}
        </div>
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
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">FFT</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">DCT</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">Wavelet</div>
                    <div className="w-20 text-center font-medium text-gray-600 dark:text-gray-300">GAN FP</div>
                    <div className="w-28 text-center font-medium text-gray-600 dark:text-gray-300">Source</div>
                    <div className="w-24 text-center font-medium text-gray-600 dark:text-gray-300">판정</div>
                    <div className="w-8" />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
              {(data?.results ?? []).map((r) => {
                const topSource = [...r.source_classification].sort((a, b) => b.probability - a.probability)[0];
                return (
                  <tr key={r.id}>
                    <td colSpan={8} className="p-0">
                      <div>
                        <div
                          className="flex items-center cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750 px-4 py-3"
                          onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
                        >
                          <div className="flex-1 truncate font-medium text-gray-900 dark:text-white">{r.filename}</div>
                          <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.fft_score ?? 0).toFixed(3)}</div>
                          <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.dct_score ?? 0).toFixed(3)}</div>
                          <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.wavelet_score ?? 0).toFixed(3)}</div>
                          <div className="w-20 text-center font-mono text-gray-700 dark:text-gray-300">{(r.gan_fingerprint_score ?? 0).toFixed(3)}</div>
                          <div className="w-28 text-center">
                            <span className="text-xs text-gray-600 dark:text-gray-300">{topSource?.source ?? '-'}</span>
                          </div>
                          <div className="w-24 text-center">{verdictBadge(r.verdict)}</div>
                          <div className="w-8 text-center">
                            {expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                          </div>
                        </div>

                        {expandedId === r.id && (
                          <div className="px-6 pb-5 pt-2 bg-gray-50 dark:bg-gray-850 border-t border-gray-200 dark:border-gray-700 space-y-4">
                            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                              {/* Spectral Anomalies */}
                              <div>
                                <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Spectral Anomalies</h4>
                                {(r.spectral_anomalies || []).length === 0 ? (
                                  <p className="text-xs text-gray-400">이상 없음</p>
                                ) : (
                                  <ul className="space-y-2">
                                    {(r.spectral_anomalies || []).map((a, idx) => (
                                      <li key={idx} className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                        <div className="flex items-center justify-between mb-1">
                                          <span className="text-sm font-medium text-gray-800 dark:text-gray-200">{a.frequency_band}</span>
                                          <span className={clsx('text-xs font-mono', (a.deviation ?? 0) > 0.5 ? 'text-red-500' : 'text-gray-400')}>
                                            +{(a.deviation ?? 0).toFixed(3)}
                                          </span>
                                        </div>
                                        <p className="text-xs text-gray-500">{a.description}</p>
                                      </li>
                                    ))}
                                  </ul>
                                )}
                              </div>

                              {/* Wavelet Level Stats */}
                              <div>
                                <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Wavelet Level Stats</h4>
                                <div className="space-y-2">
                                  {(r.wavelet_levels || []).map((wl) => (
                                    <div key={wl.level} className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                      <div className="flex justify-between text-xs mb-1">
                                        <span className="font-medium text-gray-700 dark:text-gray-300">Level {wl.level}</span>
                                        <span className={clsx('font-mono', wl.anomaly_score > 0.6 ? 'text-red-500' : 'text-gray-400')}>
                                          anomaly: {(wl.anomaly_score ?? 0).toFixed(3)}
                                        </span>
                                      </div>
                                      <div className="flex gap-4 text-xs text-gray-500">
                                        <span>energy: {(wl.energy ?? 0).toFixed(4)}</span>
                                        <span>entropy: {(wl.entropy ?? 0).toFixed(4)}</span>
                                      </div>
                                      <div className="mt-1 w-full bg-gray-200 dark:bg-gray-700 rounded-full h-1.5">
                                        <div
                                          className={clsx('h-1.5 rounded-full', wl.anomaly_score > 0.6 ? 'bg-red-500' : wl.anomaly_score > 0.3 ? 'bg-yellow-500' : 'bg-green-500')}
                                          style={{ width: `${Math.min(wl.anomaly_score * 100, 100)}%` }}
                                        />
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              </div>

                              {/* Azimuthal Profile */}
                              <div>
                                <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 uppercase">Azimuthal Profile</h4>
                                <div className="bg-white dark:bg-gray-800 rounded-lg p-3 border border-gray-200 dark:border-gray-700">
                                  <div className="flex items-end gap-px h-32">
                                    {(r.azimuthal_profile || []).map((p, idx) => {
                                      const maxMag = Math.max(...(r.azimuthal_profile || []).map((pp) => pp.magnitude), 1);
                                      const heightPct = (p.magnitude / maxMag) * 100;
                                      return (
                                        <div
                                          key={idx}
                                          className="flex-1 bg-cyan-500 dark:bg-cyan-400 rounded-t-sm hover:bg-cyan-600 transition"
                                          style={{ height: `${heightPct}%` }}
                                          title={`${p.angle ?? 0}\u00B0: ${(p.magnitude ?? 0).toFixed(3)}`}
                                        />
                                      );
                                    })}
                                  </div>
                                  <div className="flex justify-between mt-1 text-xs text-gray-400">
                                    <span>0\u00B0</span>
                                    <span>180\u00B0</span>
                                    <span>360\u00B0</span>
                                  </div>
                                </div>
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {(data?.results ?? []).length === 0 && (
                <tr>
                  <td colSpan={8} className="text-center py-12 text-gray-400 dark:text-gray-500">
                    주파수 분석 결과가 없습니다.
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
