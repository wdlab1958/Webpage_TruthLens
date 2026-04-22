import React, { useState, useEffect } from 'react';
import {
  BrainCircuit,
  Loader2,
  RefreshCw,
  BarChart3,
  AudioWaveform,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Percent,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface SSLResult {
  id: string;
  filename: string;
  wav2vec2: number;
  hubert: number;
  wavlm: number;
  tdnn_amff: number;
  cnn_lstm_gru: number;
  ensemble: number;
  verdict: 'real' | 'fake' | 'uncertain';
  tts_classification: string | null;
  feature_embedding: number[] | null;
  confidence_distribution: Record<string, number> | null;
  timestamp: string;
}

interface SSLSummary {
  total: number;
  avg_wav2vec2: number;
  avg_hubert: number;
  avg_wavlm: number;
  eer_percent: number;
}

interface SSLData {
  results: SSLResult[];
  summary: SSLSummary;
}

const TTS_SYSTEMS = ['xTTS', 'OpenVoice', 'Tortoise', 'VALL-E', 'Bark', 'ElevenLabs'] as const;

const BACKBONE_COLORS: Record<string, string> = {
  wav2vec2: 'bg-blue-500',
  hubert: 'bg-purple-500',
  wavlm: 'bg-teal-500',
};

export default function AudioSSLPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<SSLData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filterVerdict, setFilterVerdict] = useState<string>('all');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/audio-ssl');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, 'SSL 음성 탐지 데이터 로드 실패'));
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

  const barWidth = (v: number) => `${Math.min(v * 100, 100)}%`;

  const filteredResults = data?.results?.filter(
    (r) => filterVerdict === 'all' || r.verdict.toLowerCase() === filterVerdict,
  ) ?? [];

  const ttsStats = TTS_SYSTEMS.map((sys) => ({
    name: sys,
    count: data?.results?.filter((r) => r.tts_classification === sys).length ?? 0,
    fakeCount: data?.results?.filter((r) => r.tts_classification === sys && r.verdict === 'fake').length ?? 0,
  }));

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
              <BrainCircuit className="w-7 h-7 text-indigo-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Audio SSL Detection</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              Wav2Vec2 + HuBERT + WavLM 기반 자기지도학습 음성 위조 탐지
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          {[
            { label: '분석 수', value: s?.total ?? 0, icon: AudioWaveform, color: 'text-indigo-500' },
            { label: 'Wav2Vec2 평균', value: `${pct(s?.avg_wav2vec2 ?? 0)}%`, icon: BarChart3, color: 'text-blue-500' },
            { label: 'HuBERT 평균', value: `${pct(s?.avg_hubert ?? 0)}%`, icon: BarChart3, color: 'text-purple-500' },
            { label: 'WavLM 평균', value: `${pct(s?.avg_wavlm ?? 0)}%`, icon: BarChart3, color: 'text-teal-500' },
            { label: 'EER (%)', value: `${(s?.eer_percent ?? 0).toFixed(2)}%`, icon: Percent, color: 'text-amber-500' },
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

        {/* SSL Backbone Comparison */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">SSL 백본 비교</h2>
          <div className="space-y-4">
            {(['wav2vec2', 'hubert', 'wavlm'] as const).map((backbone) => {
              const avg = backbone === 'wav2vec2' ? s?.avg_wav2vec2 : backbone === 'hubert' ? s?.avg_hubert : s?.avg_wavlm;
              return (
                <div key={backbone}>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300 uppercase">{backbone}</span>
                    <span className="text-sm font-mono text-gray-500 dark:text-gray-400">{pct(avg ?? 0)}%</span>
                  </div>
                  <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-4">
                    <div className={clsx('h-4 rounded-full transition-all', BACKBONE_COLORS[backbone])} style={{ width: barWidth(avg ?? 0) }} />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-4 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
            <div className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">NeXt-TDNN + AMFF 융합</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">
              3개 백본의 임베딩을 Attentive Multi-scale Feature Fusion으로 결합하여 최종 탐지 수행
            </div>
          </div>
        </div>

        {/* TTS System Classification */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">TTS 시스템 분류</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            {ttsStats.map((t) => (
              <div key={t.name} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                <div className="text-sm font-medium text-gray-900 dark:text-white">{t.name}</div>
                <div className="text-2xl font-bold text-indigo-500 mt-1">{t.count}</div>
                <div className="text-xs text-red-500 mt-1">위조: {t.fakeCount}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Filter */}
        <div className="flex items-center gap-3 mb-4">
          <span className="text-sm text-gray-500 dark:text-gray-400">필터:</span>
          {['all', 'real', 'fake', 'uncertain'].map((v) => (
            <button
              key={v}
              onClick={() => setFilterVerdict(v)}
              className={clsx(
                'px-3 py-1 rounded-full text-xs font-medium transition',
                filterVerdict === v
                  ? 'bg-indigo-600 text-white'
                  : 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600',
              )}
            >
              {v === 'all' ? '전체' : (v || 'UNCERTAIN').toUpperCase()}
            </button>
          ))}
        </div>

        {/* Results Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700">
                <tr>
                  {['파일명 / Video ID', 'Wav2Vec2', 'HuBERT', 'WavLM', 'TDNN-AMFF', 'CNN-LSTM-GRU', 'Ensemble', '판정', ''].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                {filteredResults.map((r) => (
                  <React.Fragment key={r.id}>
                    <tr className="hover:bg-gray-50 dark:hover:bg-gray-750 transition cursor-pointer" onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}>
                      <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-[200px] truncate">{r.filename}</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.wav2vec2)}%</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.hubert)}%</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.wavlm)}%</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.tdnn_amff)}%</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{pct(r.cnn_lstm_gru)}%</td>
                      <td className="px-4 py-3 font-mono font-bold text-gray-900 dark:text-white">{pct(r.ensemble)}%</td>
                      <td className="px-4 py-3">{verdictBadge(r.verdict)}</td>
                      <td className="px-4 py-3">{expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}</td>
                    </tr>
                    {expandedId === r.id && (
                      <tr key={`${r.id}-expand`}>
                        <td colSpan={9} className="px-4 py-4 bg-gray-50 dark:bg-gray-750">
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Feature Embedding Visualization */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">Feature Embedding</h4>
                              {r.feature_embedding ? (
                                <div className="flex items-end gap-0.5 h-20">
                                  {r.feature_embedding.slice(0, 64).map((v, i) => (
                                    <div key={i} className="flex-1 bg-indigo-400 dark:bg-indigo-500 rounded-t" style={{ height: `${Math.abs(v) * 100}%`, opacity: 0.5 + Math.abs(v) * 0.5 }} />
                                  ))}
                                </div>
                              ) : (
                                <p className="text-xs text-gray-400">임베딩 데이터 없음</p>
                              )}
                            </div>
                            {/* Confidence Distribution */}
                            <div>
                              <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">Confidence Distribution</h4>
                              {r.confidence_distribution ? (
                                <div className="space-y-2">
                                  {Object.entries(r.confidence_distribution).map(([k, v]) => (
                                    <div key={k}>
                                      <div className="flex justify-between text-xs mb-0.5">
                                        <span className="text-gray-600 dark:text-gray-400">{k}</span>
                                        <span className="font-mono">{(v * 100).toFixed(1)}%</span>
                                      </div>
                                      <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2">
                                        <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${v * 100}%` }} />
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-xs text-gray-400">분포 데이터 없음</p>
                              )}
                            </div>
                          </div>
                          {r.tts_classification && (
                            <div className="mt-3 flex items-center gap-2">
                              <AlertTriangle className="w-4 h-4 text-amber-500" />
                              <span className="text-sm text-gray-700 dark:text-gray-300">탐지된 TTS: <strong>{r.tts_classification}</strong></span>
                            </div>
                          )}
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
