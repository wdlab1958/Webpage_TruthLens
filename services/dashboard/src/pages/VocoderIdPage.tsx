import React, { useState, useEffect } from 'react';
import {
  Waves,
  Loader2,
  RefreshCw,
  Fingerprint,
  Target,
  TrendingUp,
  ShieldCheck,
  ChevronDown,
  ChevronUp,
  Search,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface VocoderProfile {
  name: string;
  detections: number;
  avg_confidence: number;
  category: string;
}

interface VocoderResult {
  id: string;
  filename: string;
  identified_vocoder: string;
  confidence: number;
  tts_system: string | null;
  spectral_tilt: number;
  harmonic_distortion: number;
  cm_score: number;
  verdict: 'real' | 'fake' | 'uncertain';
  subband_analysis: Record<string, number> | null;
  fingerprint_vector: number[] | null;
  timestamp: string;
}

interface VocoderProfileEntry {
  count: number;
}

interface VocoderSummary {
  total: number;
  unique_vocoders: number;
  most_frequent: string;
  avg_confidence: number;
  vocoder_distribution: Record<string, number>;
  vocoder_profiles: Record<string, VocoderProfileEntry>;
}

interface VocoderIdData {
  results: VocoderResult[];
  profiles: VocoderProfile[];
  summary: VocoderSummary;
}

export default function VocoderIdPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<VocoderIdData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/vocoder-id');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '보코더 식별 데이터 로드 실패'));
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

  const pct = (v: number) => (v * 100).toFixed(1);

  const filteredResults = data?.results?.filter(
    (r) => !searchQuery || r.filename.toLowerCase().includes(searchQuery.toLowerCase()) || r.identified_vocoder.toLowerCase().includes(searchQuery.toLowerCase()),
  ) ?? [];

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  const s = data?.summary;

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Fingerprint className="w-7 h-7 text-rose-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Vocoder Fingerprint ID</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              보코더 핑거프린트 기반 음성 합성 엔진 식별
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-rose-600 text-white rounded-lg hover:bg-rose-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          {[
            { label: '식별된 보코더 수', value: s?.unique_vocoders ?? 0, icon: Waves, color: 'text-rose-500' },
            { label: '가장 빈번한 보코더', value: s?.most_frequent ?? '-', icon: Target, color: 'text-amber-500' },
            { label: '평균 식별 신뢰도', value: `${pct(s?.avg_confidence ?? 0)}%`, icon: TrendingUp, color: 'text-blue-500' },
            { label: '총 분석 수', value: s?.total ?? 0, icon: ShieldCheck, color: 'text-green-500' },
          ].map((c, i) => (
            <div key={i} className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
              <div className="flex items-center gap-3">
                <c.icon className={clsx('w-6 h-6', c.color)} />
                <div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">{c.label}</div>
                  <div className="text-xl font-bold text-gray-900 dark:text-white truncate">{c.value}</div>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Vocoder Profiles */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">보코더 프로파일</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
            {Object.entries(data?.summary?.vocoder_profiles ?? {}).map(([name, profile]) => (
              <div key={name} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 border border-gray-200 dark:border-gray-600">
                <div className="text-sm font-semibold text-gray-900 dark:text-white truncate">{name}</div>
                <div className="mt-2 flex items-end justify-between">
                  <div>
                    <div className="text-2xl font-bold text-rose-500">{profile.count}</div>
                    <div className="text-xs text-gray-400">탐지 횟수</div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Search */}
        <div className="flex items-center gap-3 mb-4">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="파일명 / Video ID 또는 보코더 검색..."
              className="w-full pl-10 pr-4 py-2 rounded-lg bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 text-sm text-gray-900 dark:text-white focus:ring-2 focus:ring-rose-500 focus:outline-none"
            />
          </div>
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700">
                <tr>
                  {['파일명 / Video ID', '식별 보코더', '신뢰도', 'TTS 시스템', 'Spectral Tilt', 'Harmonic Dist.', 'CM Score', '판정', ''].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                {filteredResults.map((r) => (
                  <React.Fragment key={r.id}>
                    <tr className="hover:bg-gray-50 dark:hover:bg-gray-750 transition cursor-pointer" onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}>
                      <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-[180px] truncate">{r.filename}</td>
                      <td className="px-4 py-3 text-rose-600 dark:text-rose-400 font-semibold">{r.identified_vocoder}</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.confidence)}%</td>
                      <td className="px-4 py-3 text-gray-600 dark:text-gray-400">{r.tts_system ?? '-'}</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{(r.spectral_tilt ?? 0).toFixed(3)}</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{(r.harmonic_distortion ?? 0).toFixed(3)}</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{(r.cm_score ?? 0).toFixed(3)}</td>
                      <td className="px-4 py-3">{verdictBadge(r.verdict)}</td>
                      <td className="px-4 py-3">{expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}</td>
                    </tr>
                    {expandedId === r.id && (
                      <tr key={`${r.id}-expand`}>
                        <td colSpan={9} className="px-4 py-4 bg-gray-50 dark:bg-gray-750">
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Subband Analysis */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">Subband Analysis</h4>
                              {r.subband_analysis ? (
                                <div className="space-y-2">
                                  {Object.entries(r.subband_analysis).map(([band, val]) => (
                                    <div key={band}>
                                      <div className="flex justify-between text-xs mb-0.5">
                                        <span className="text-gray-600 dark:text-gray-400">{band}</span>
                                        <span className="font-mono">{val.toFixed(4)}</span>
                                      </div>
                                      <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2">
                                        <div className="h-2 rounded-full bg-rose-500" style={{ width: `${Math.min(val * 100, 100)}%` }} />
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-xs text-gray-400">서브밴드 데이터 없음</p>
                              )}
                            </div>
                            {/* Fingerprint Vector */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">Vocoder Fingerprint</h4>
                              {r.fingerprint_vector ? (
                                <div className="flex items-end gap-0.5 h-20 bg-gray-100 dark:bg-gray-700 rounded-lg p-2">
                                  {r.fingerprint_vector.slice(0, 48).map((v, i) => (
                                    <div
                                      key={i}
                                      className={clsx('flex-1 rounded-t', v >= 0 ? 'bg-rose-400' : 'bg-blue-400')}
                                      style={{ height: `${Math.abs(v) * 100}%`, opacity: 0.5 + Math.abs(v) * 0.5 }}
                                    />
                                  ))}
                                </div>
                              ) : (
                                <p className="text-xs text-gray-400">핑거프린트 데이터 없음</p>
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
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">검색 결과가 없습니다</div>
          )}
        </div>
      </div>
    </div>
  );
}
