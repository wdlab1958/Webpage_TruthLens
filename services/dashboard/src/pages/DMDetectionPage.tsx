import { useState, useEffect } from 'react';
import {
  Scan,
  Loader2,
  AlertTriangle,
  RefreshCw,
  Cpu,
  BarChart3,
  ChevronRight,
  CheckCircle,
  XCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface SourceProbabilities {
  [key: string]: number;
}

interface DMResult {
  id: string;
  filename: string;
  timestamp: string;
  verdict: string;
  confidence: number;
  dire_score: number;
  sedid_score: number;
  diffusion_fake_score: number;
  source_classification: string;
  source_probabilities: SourceProbabilities;
}

export default function DMDetectionPage() {
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState<DMResult[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => { fetchData(); }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/detection/dm');
      const data = res.data;
      setResults(data.results || []);
      setTotal(data.total || 0);
      if (data.results?.length > 0 && !selectedId) {
        setSelectedId(data.results[0].id);
      }
    } catch (err) {
      toast.error(getErrorMessage(err, 'DM 탐지 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const selected = results.find(r => r.id === selectedId) || null;

  const verdictBadge = (v: string) => {
    if (v === 'FAKE') return <span className="flex items-center gap-1 text-xs font-medium text-red-600 bg-red-100 dark:bg-red-900/30 dark:text-red-400 px-2 py-0.5 rounded-full"><XCircle className="w-3 h-3" />FAKE</span>;
    if (v === 'REAL') return <span className="flex items-center gap-1 text-xs font-medium text-green-600 bg-green-100 dark:bg-green-900/30 dark:text-green-400 px-2 py-0.5 rounded-full"><CheckCircle className="w-3 h-3" />REAL</span>;
    return <span className="flex items-center gap-1 text-xs font-medium text-yellow-600 bg-yellow-100 dark:bg-yellow-900/30 dark:text-yellow-400 px-2 py-0.5 rounded-full"><AlertTriangle className="w-3 h-3" />UNCERTAIN</span>;
  };

  const scoreColor = (s: number) => s >= 0.7 ? 'text-red-500' : s >= 0.4 ? 'text-yellow-500' : 'text-green-500';
  const barColor = (s: number) => s >= 0.7 ? 'bg-red-500' : s >= 0.4 ? 'bg-yellow-500' : 'bg-green-500';

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gray-50 dark:bg-gray-900">
        <Loader2 className="w-8 h-8 animate-spin text-purple-500" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Scan className="w-7 h-7 text-purple-500" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">DM 탐지 센터</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">Diffusion Model 전용 탐지 — DIRE / SeDID / DiffusionFake</p>
          </div>
        </div>
        <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition text-sm">
          <RefreshCw className="w-4 h-4" /> 새로고침
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4">
          <p className="text-xs text-gray-500 dark:text-gray-400">총 분석</p>
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{total}</p>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4">
          <p className="text-xs text-gray-500 dark:text-gray-400">평균 DIRE</p>
          <p className="text-2xl font-bold text-purple-600">{results.length ? (results.reduce((a, r) => a + r.dire_score, 0) / results.length).toFixed(2) : '—'}</p>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4">
          <p className="text-xs text-gray-500 dark:text-gray-400">평균 SeDID</p>
          <p className="text-2xl font-bold text-blue-600">{results.length ? (results.reduce((a, r) => a + r.sedid_score, 0) / results.length).toFixed(2) : '—'}</p>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4">
          <p className="text-xs text-gray-500 dark:text-gray-400">평균 DiffusionFake</p>
          <p className="text-2xl font-bold text-indigo-600">{results.length ? (results.reduce((a, r) => a + r.diffusion_fake_score, 0) / results.length).toFixed(2) : '—'}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Results List */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4">
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-3">탐지 결과 ({results.length})</h2>
          <div className="space-y-2 max-h-[550px] overflow-y-auto">
            {results.length === 0 ? (
              <p className="text-gray-400 text-sm text-center py-8">분석 결과가 없습니다</p>
            ) : results.map(r => (
              <button
                key={r.id}
                onClick={() => setSelectedId(r.id)}
                className={clsx(
                  'w-full text-left p-3 rounded-lg border transition',
                  selectedId === r.id
                    ? 'border-purple-500 bg-purple-50 dark:bg-purple-900/20'
                    : 'border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-750'
                )}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-gray-900 dark:text-white truncate max-w-[180px]">{r.filename}</span>
                  {verdictBadge(r.verdict)}
                </div>
                <div className="flex items-center justify-between mt-1">
                  <span className="text-xs text-gray-500">{new Date(r.timestamp).toLocaleDateString()}</span>
                  <span className="text-xs text-gray-500">신뢰도 {(r.confidence * 100).toFixed(0)}%</span>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Detail Panel */}
        <div className="lg:col-span-2 space-y-6">
          {selected ? (
            <>
              {/* Detector Scores */}
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
                <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                  <Cpu className="w-5 h-5 text-blue-500" /> 탐지 모듈 스코어
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {[
                    { name: 'DIRE', score: selected.dire_score, desc: '재구성 오류 분석' },
                    { name: 'SeDID', score: selected.sedid_score, desc: '디노이징 단계별 분석' },
                    { name: 'DiffusionFake', score: selected.diffusion_fake_score, desc: '역생성 추적' },
                  ].map(d => (
                    <div key={d.name} className="p-4 rounded-lg bg-gray-50 dark:bg-gray-700">
                      <div className="text-sm font-medium text-gray-600 dark:text-gray-300">{d.name}</div>
                      <div className="text-xs text-gray-400 dark:text-gray-500">{d.desc}</div>
                      <div className={clsx('text-2xl font-bold mt-2', scoreColor(d.score))}>
                        {(d.score * 100).toFixed(1)}%
                      </div>
                      <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2 mt-2">
                        <div className={clsx('h-2 rounded-full transition-all', barColor(d.score))} style={{ width: `${Math.min(d.score * 100, 100)}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Source Classification */}
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
                <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                  <BarChart3 className="w-5 h-5 text-indigo-500" /> 소스 분류 결과
                </h2>
                <div className="mb-3">
                  <span className="text-sm text-gray-500 dark:text-gray-400">추정 소스: </span>
                  <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">{selected.source_classification || 'unknown'}</span>
                </div>
                <div className="space-y-3">
                  {Object.entries(selected.source_probabilities || {})
                    .sort(([, a], [, b]) => b - a)
                    .map(([source, prob]) => (
                    <div key={source} className="flex items-center gap-3">
                      <span className="text-sm text-gray-700 dark:text-gray-300 w-36 truncate capitalize">{source.replace(/_/g, ' ')}</span>
                      <div className="flex-1 bg-gray-200 dark:bg-gray-600 rounded-full h-3">
                        <div className="h-3 rounded-full bg-indigo-500 transition-all" style={{ width: `${prob * 100}%` }} />
                      </div>
                      <span className="text-sm font-mono text-gray-500 dark:text-gray-400 w-14 text-right">{(prob * 100).toFixed(1)}%</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Info */}
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
                <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-3">분석 정보</h2>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div><span className="text-gray-500">파일명:</span> <span className="text-gray-900 dark:text-white font-medium">{selected.filename}</span></div>
                  <div><span className="text-gray-500">판정:</span> {verdictBadge(selected.verdict)}</div>
                  <div><span className="text-gray-500">신뢰도:</span> <span className="font-bold">{(selected.confidence * 100).toFixed(1)}%</span></div>
                  <div><span className="text-gray-500">분석일:</span> <span>{new Date(selected.timestamp).toLocaleString()}</span></div>
                </div>
              </div>
            </>
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-12 text-center">
              <ChevronRight className="w-12 h-12 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
              <p className="text-gray-500 dark:text-gray-400">좌측에서 결과를 선택하세요</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
