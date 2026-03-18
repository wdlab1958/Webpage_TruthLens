import { useState, useEffect } from 'react';
import {
  AudioWaveform,
  Loader2,
  RefreshCw,
  Mic,
  ShieldCheck,
  Clock,
  AlertCircle,
  Play,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface AudioResult {
  id: string;
  filename: string;
  timestamp: string;
  verdict: string;
  duration_sec?: number;
  sample_rate?: number;
  wav2vec2_score?: number;
  hubert_score?: number;
  aasist_score?: number;
  vocoder_id?: { vocoder: string; confidence: number } | null;
}

interface AudioData {
  results: AudioResult[];
  total: number;
}

export default function AudioForensicsPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<AudioData | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => { fetchData(); }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/audio-forensics');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '음성 포렌식 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const verdictBadge = (v?: string) => {
    const label = (v || 'UNCERTAIN').toUpperCase();
    const colors: Record<string, string> = {
      REAL: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
      FAKE: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
    };
    return <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', colors[label] ?? 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400')}>{label}</span>;
  };

  const scoreBar = (label: string, score?: number) => {
    const s = score ?? 0;
    const color = s >= 0.7 ? 'bg-red-500' : s >= 0.4 ? 'bg-yellow-500' : 'bg-green-500';
    return (
      <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700">
        <div className="text-xs text-gray-500 dark:text-gray-400">{label}</div>
        <div className="text-lg font-bold text-gray-900 dark:text-white mt-1">{(s * 100).toFixed(1)}%</div>
        <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2 mt-2">
          <div className={clsx('h-2 rounded-full', color)} style={{ width: `${Math.min(s * 100, 100)}%` }} />
        </div>
      </div>
    );
  };

  if (loading) {
    return <div className="flex items-center justify-center py-20"><Loader2 className="w-8 h-8 animate-spin text-teal-500" /></div>;
  }

  const results = data?.results || [];
  const fakeCount = results.filter(r => (r.verdict || '').toUpperCase() === 'FAKE').length;
  const realCount = results.filter(r => (r.verdict || '').toUpperCase() === 'REAL').length;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <AudioWaveform className="w-7 h-7 text-teal-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">오디오 포렌식</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">Wav2Vec2 / HuBERT / AASIST 기반 음성 위조 탐지</p>
          </div>
        </div>
        <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-teal-600 text-white rounded-lg hover:bg-teal-700 transition text-sm">
          <RefreshCw className="w-4 h-4" /> 새로고침
        </button>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 flex items-center gap-3">
          <Mic className="w-6 h-6 text-teal-500" />
          <div>
            <div className="text-sm text-gray-500 dark:text-gray-400">총 분석</div>
            <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total ?? 0}</div>
          </div>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 flex items-center gap-3">
          <AlertCircle className="w-6 h-6 text-red-500" />
          <div>
            <div className="text-sm text-gray-500 dark:text-gray-400">위조 탐지</div>
            <div className="text-xl font-bold text-red-500">{fakeCount}</div>
          </div>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5 flex items-center gap-3">
          <ShieldCheck className="w-6 h-6 text-green-500" />
          <div>
            <div className="text-sm text-gray-500 dark:text-gray-400">정상 판정</div>
            <div className="text-xl font-bold text-green-500">{realCount}</div>
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="space-y-4">
        {results.length === 0 ? (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-12 text-center">
            <AudioWaveform className="w-12 h-12 text-gray-300 mx-auto mb-3" />
            <p className="text-gray-500 dark:text-gray-400">오디오 분석 결과가 없습니다</p>
            <p className="text-xs text-gray-400 mt-1">비디오/오디오 파일을 업로드하여 분석을 시작하세요</p>
          </div>
        ) : results.map(r => (
          <div key={r.id} className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
            <button
              onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}
              className="w-full flex items-center justify-between p-5 hover:bg-gray-50 dark:hover:bg-gray-750 transition"
            >
              <div className="flex items-center gap-4">
                <Play className="w-5 h-5 text-gray-400" />
                <div className="text-left">
                  <div className="font-medium text-gray-900 dark:text-white">{r.filename}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 flex items-center gap-2 mt-1">
                    <Clock className="w-3 h-3" />
                    {(r.duration_sec ?? 0).toFixed(1)}s | {r.sample_rate ?? 16000}Hz | {new Date(r.timestamp).toLocaleString()}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                {verdictBadge(r.verdict)}
                {expandedId === r.id ? <ChevronUp className="w-5 h-5 text-gray-400" /> : <ChevronDown className="w-5 h-5 text-gray-400" />}
              </div>
            </button>

            {expandedId === r.id && (
              <div className="border-t border-gray-200 dark:border-gray-700 p-5 space-y-5">
                <div>
                  <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">모델 스코어</h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {scoreBar('Wav2Vec2', r.wav2vec2_score)}
                    {scoreBar('HuBERT', r.hubert_score)}
                    {scoreBar('AASIST', r.aasist_score)}
                  </div>
                </div>
                {r.vocoder_id && (
                  <div>
                    <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">보코더 식별</h3>
                    <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-700 inline-block">
                      <span className="font-medium text-gray-900 dark:text-white">{r.vocoder_id.vocoder}</span>
                      <span className="ml-3 text-sm text-gray-500">신뢰도: {(r.vocoder_id.confidence * 100).toFixed(1)}%</span>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
