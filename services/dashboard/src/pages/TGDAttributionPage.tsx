import React, { useState, useEffect, useCallback } from 'react';
import {
  Fingerprint, Loader2, RefreshCw, Search, Shield, Scale,
  AlertTriangle, CheckCircle, Database, Cpu, Activity,
  FileText, Image, Film, Mic2, Type,
  Play,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import { useT } from '../i18n';
import clsx from 'clsx';

// ============================================================
// Types
// ============================================================
interface TGDStatus {
  module: string; device: string; backbone_loaded: boolean;
  detection_head_loaded: boolean; attribution_head_loaded: boolean;
  model_registry_size: number; vector_db_available: boolean;
  tensorrt_optimized: boolean; feature_dim: number;
}
interface RegistryStats {
  total_models: number; total_families: number;
  modality_distribution: Record<string, number>;
  family_distribution: Record<string, number>;
  legal_distribution: Record<string, number>;
  source_breakdown?: { curated: number; crawled_huggingface: number };
  placeholders_excluded?: number;
}
interface SearchResult {
  id: number; name: string; family: string; organization: string;
  release_date: string; legal_category: string; modality: string;
  known_artifacts?: string[];
}
interface HistoryEntry {
  id: string; job_id: string; file_name: string;
  verdict: string; confidence: number;
}
interface TGDResult {
  attributed_model: string; confidence: number; forgery_risk: number;
  is_reliable: boolean; model_scores: Record<string, number>;
}

type Tab = 'search' | 'analyze' | 'info';
type ModalityFilter = '' | 'image' | 'video' | 'audio' | 'text';

const MODALITY_ICONS: Record<string, JSX.Element> = {
  image: <Image className="w-4 h-4" />,
  video: <Film className="w-4 h-4" />,
  audio: <Mic2 className="w-4 h-4" />,
  text: <Type className="w-4 h-4" />,
};
const MODALITY_COLORS: Record<string, string> = {
  image: 'bg-blue-100 text-blue-700 border-blue-300',
  video: 'bg-purple-100 text-purple-700 border-purple-300',
  audio: 'bg-teal-100 text-teal-700 border-teal-300',
  text: 'bg-orange-100 text-orange-700 border-orange-300',
};
const LEGAL_COLORS: Record<string, string> = {
  Commercial: 'bg-blue-100 text-blue-700', 'Open-Source': 'bg-green-100 text-green-700',
  Research: 'bg-gray-100 text-gray-600',
};
const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');

// ============================================================
// Main Component
// ============================================================
export default function TGDAttributionPage() {
  const t = useT();
  const [tab, setTab] = useState<Tab>('search');
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState<TGDStatus | null>(null);
  const [registry, setRegistry] = useState<RegistryStats | null>(null);

  // Search state
  const [modality, setModality] = useState<ModalityFilter>('');
  const [letter, setLetter] = useState('');
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [alphaIndex, setAlphaIndex] = useState<Record<string, number>>({});
  const [searching, setSearching] = useState(false);
  const [totalResults, setTotalResults] = useState(0);

  // Analyze from history
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [analyzing, setAnalyzing] = useState<string | null>(null);
  const [tgdResult, setTgdResult] = useState<Record<string, TGDResult>>({});

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [statusRes, registryRes] = await Promise.all([
        api.get('/ai/tgd/status'), api.get('/ai/tgd/registry'),
      ]);
      setStatus(statusRes.data); setRegistry(registryRes.data);
    } catch { /* silent */ } finally { setLoading(false); }
  }, []);

  const fetchHistory = useCallback(async () => {
    try {
      const res = await api.get('/detect/history');
      const items = res.data?.items ?? (Array.isArray(res.data) ? res.data : []);
      setHistory(items.slice(0, 20));
    } catch { /* silent */ }
  }, []);

  useEffect(() => { fetchData(); fetchHistory(); }, [fetchData, fetchHistory]);

  // Search with filters
  const doSearch = useCallback(async (mod?: string, let_?: string, q?: string) => {
    setSearching(true);
    try {
      const params = new URLSearchParams();
      if (mod ?? modality) params.set('modality', mod ?? modality);
      if (let_ ?? letter) params.set('letter', let_ ?? letter);
      if (q ?? query) params.set('q', q ?? query);
      const res = await api.get(`/ai/tgd/registry/search?${params}`);
      setResults(res.data.results || []);
      setAlphaIndex(res.data.alphabet_index || {});
      setTotalResults(res.data.total || 0);
    } catch { /* silent */ } finally { setSearching(false); }
  }, [modality, letter, query]);

  // Modality click
  const selectModality = (mod: ModalityFilter) => {
    const next = mod === modality ? '' : mod;
    setModality(next); setLetter(''); setQuery('');
    doSearch(next, '', '');
  };

  // Letter click
  const selectLetter = (l: string) => {
    const next = l === letter ? '' : l;
    setLetter(next); setQuery('');
    doSearch(modality, next, '');
  };

  // Text search
  const handleQuerySearch = () => { doSearch(modality, letter, query); };

  // T-GD analyze from history
  const runTGDAnalysis = async (jobId: string) => {
    setAnalyzing(jobId);
    try {
      toast.loading('T-GD 출처 분석 중...', { id: 'tgd' });
      const res = await api.post(`/ai/tgd/analyze-from-history/${jobId}`);
      setTgdResult(prev => ({ ...prev, [jobId]: res.data.attribution }));
      toast.success(`출처 분석 완료: ${res.data.attribution?.attributed_model || '?'}`, { id: 'tgd' });
    } catch (err) {
      toast.error(getErrorMessage(err, 'T-GD 분석 실패'), { id: 'tgd' });
    } finally { setAnalyzing(null); }
  };

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Loader2 className="w-8 h-8 animate-spin text-purple-600" /></div>;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Fingerprint className="w-8 h-8 text-purple-600" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">T-GD 출처 분석</h1>
            <p className="text-gray-500 dark:text-gray-400 text-sm">{t('tgd.subtitle', { n: registry?.total_models ?? '—' })}</p>
          </div>
        </div>
        <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700 rounded-lg text-sm text-gray-700 dark:text-gray-300 transition shadow-sm">
          <RefreshCw className="w-4 h-4" /> 새로고침
        </button>
      </div>

      {/* Status Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatusCard icon={<Database className="w-5 h-5" />} label="등록 모델" value={`${registry?.total_models || 0}개`} color="purple" />
        <StatusCard icon={<Activity className="w-5 h-5" />} label="패밀리" value={`${registry?.total_families || 0}개`} color="blue" />
        {registry?.source_breakdown && (
          <div className="col-span-2 md:col-span-4 text-xs text-gray-500 dark:text-gray-400 -mt-2">
            {t('tgd.curated')} {registry.source_breakdown.curated} · {t('tgd.crawled')} {registry.source_breakdown.crawled_huggingface}
            {typeof registry.placeholders_excluded === 'number' && registry.placeholders_excluded > 0 && (
              <> · {t('tgd.placeholdersExcluded', { n: registry.placeholders_excluded })}</>
            )}
          </div>
        )}
        <StatusCard icon={<Cpu className="w-5 h-5" />} label="Device" value={status?.device || 'N/A'} color="green" />
        <StatusCard icon={<Shield className="w-5 h-5" />} label="Attribution Head" value={status?.attribution_head_loaded ? 'Active' : 'Fallback'} color={status?.attribution_head_loaded ? 'green' : 'yellow'} />
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-gray-200 dark:bg-gray-800 rounded-lg p-1">
        {([
          ['search', t('tgd.searchTab', { n: registry?.total_models ?? '—' }), <Search className="w-4 h-4" key="t1" />],
          ['analyze', '분석 이력 출처 추적', <Play className="w-4 h-4" key="t2" />],
          ['info', 'LES 법적 증거', <Scale className="w-4 h-4" key="t3" />],
        ] as [Tab, string, JSX.Element][]).map(([key, label, icon]) => (
          <button key={key} onClick={() => setTab(key)}
            className={clsx('flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition',
              tab === key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow' : 'text-gray-500 dark:text-gray-400')}>
            {icon} {label}
          </button>
        ))}
      </div>

      {/* Tab: Model Search */}
      {tab === 'search' && (
        <div className="space-y-4">
          {/* Step 1: Modality selection */}
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">Step 1. 모달리티 선택</h3>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {(['image', 'video', 'audio', 'text'] as ModalityFilter[]).map((mod) => (
                <button key={mod} onClick={() => selectModality(mod)}
                  className={clsx('flex items-center gap-3 p-4 rounded-xl border-2 transition',
                    modality === mod
                      ? 'border-purple-500 bg-purple-50 dark:bg-purple-900/20 ring-2 ring-purple-300'
                      : 'border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 hover:border-purple-300')}>
                  <div className={clsx('p-2 rounded-lg', MODALITY_COLORS[mod])}>{MODALITY_ICONS[mod]}</div>
                  <div className="text-left">
                    <div className="font-semibold text-gray-900 dark:text-white capitalize">{mod}</div>
                    <div className="text-xs text-gray-500 dark:text-gray-400">{registry?.modality_distribution?.[mod] || 0}개 모델</div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Step 2: Alphabet index */}
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">Step 2. 알파벳 인덱스</h3>
            <div className="flex flex-wrap gap-1">
              {ALPHABET.map((l) => {
                const count = alphaIndex[l] || 0;
                return (
                  <button key={l} onClick={() => count > 0 && selectLetter(l)}
                    disabled={count === 0}
                    className={clsx('w-9 h-9 rounded-lg text-sm font-bold transition',
                      letter === l ? 'bg-purple-600 text-white shadow-lg' :
                      count > 0 ? 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-purple-100 dark:hover:bg-purple-900/30' :
                      'bg-gray-50 dark:bg-gray-800 text-gray-300 dark:text-gray-600 cursor-not-allowed')}>
                    {l}
                  </button>
                );
              })}
              <button onClick={() => { setLetter(''); doSearch(modality, '', query); }}
                className="px-3 h-9 rounded-lg text-xs font-medium bg-gray-200 dark:bg-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-300 transition">
                전체
              </button>
            </div>
          </div>

          {/* Step 3: Text search */}
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input type="text" value={query} onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleQuerySearch()}
                placeholder="모델명, 조직명, 패밀리 검색..."
                className="w-full pl-9 pr-4 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm" />
            </div>
            <button onClick={handleQuerySearch} disabled={searching}
              className="px-4 py-2 bg-purple-600 hover:bg-purple-700 rounded-lg text-sm text-white transition disabled:opacity-50">
              {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : '검색'}
            </button>
          </div>

          {/* Results */}
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 text-sm text-gray-500 dark:text-gray-400">
              검색 결과: <strong className="text-gray-900 dark:text-white">{totalResults}</strong>건
              {modality && <span className="ml-2 px-2 py-0.5 bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-400 rounded text-xs">{modality}</span>}
              {letter && <span className="ml-1 px-2 py-0.5 bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 rounded text-xs">{letter}*</span>}
            </div>
            <div className="overflow-x-auto max-h-[500px] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 dark:bg-gray-700 sticky top-0">
                  <tr className="text-left text-gray-500 dark:text-gray-400">
                    <th className="px-4 py-2 font-medium">모델명</th>
                    <th className="px-4 py-2 font-medium">패밀리</th>
                    <th className="px-4 py-2 font-medium">조직</th>
                    <th className="px-4 py-2 font-medium">모달리티</th>
                    <th className="px-4 py-2 font-medium">법적 분류</th>
                    <th className="px-4 py-2 font-medium">출시</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                  {results.map((m) => (
                    <tr key={m.id} className="hover:bg-gray-50 dark:hover:bg-gray-750 transition text-gray-700 dark:text-gray-300">
                      <td className="px-4 py-2 font-medium text-gray-900 dark:text-white">{m.name}</td>
                      <td className="px-4 py-2 text-xs">{m.family}</td>
                      <td className="px-4 py-2">{m.organization}</td>
                      <td className="px-4 py-2">
                        <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', MODALITY_COLORS[m.modality] || 'bg-gray-100 text-gray-600')}>
                          {m.modality}
                        </span>
                      </td>
                      <td className="px-4 py-2">
                        <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', LEGAL_COLORS[m.legal_category] || 'bg-gray-100 text-gray-600')}>
                          {m.legal_category}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-xs text-gray-400">{m.release_date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {results.length === 0 && !searching && (
                <div className="text-center py-12 text-gray-400">
                  <Database className="w-10 h-10 mx-auto mb-2" />
                  <p>모달리티를 선택하거나 검색어를 입력하세요</p>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab: Analyze from History */}
      {tab === 'analyze' && (
        <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-gray-200 dark:border-gray-700">
            <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Play className="w-5 h-5 text-purple-600" /> 분석 이력에서 T-GD 출처 분석
            </h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              이전에 분석한 파일을 선택하여 AI 생성 모델 출처를 추적합니다.
            </p>
          </div>
          <div className="divide-y divide-gray-100 dark:divide-gray-700">
            {history.map((entry) => {
              const result = tgdResult[entry.id || entry.job_id];
              const jobId = entry.id || entry.job_id;
              const isAnalyzing = analyzing === jobId;
              return (
                <div key={jobId} className="px-5 py-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <Film className="w-5 h-5 text-gray-400" />
                      <div>
                        <div className="font-medium text-gray-900 dark:text-white">{entry.file_name}</div>
                        <div className="text-xs text-gray-500 dark:text-gray-400">
                          판정: <span className={clsx('font-semibold', entry.verdict === 'FAKE' ? 'text-red-500' : entry.verdict === 'REAL' ? 'text-green-500' : 'text-yellow-500')}>{entry.verdict}</span>
                          {' '}| 신뢰도: {(entry.confidence * 100).toFixed(1)}%
                        </div>
                      </div>
                    </div>
                    <button onClick={() => runTGDAnalysis(jobId)} disabled={isAnalyzing}
                      className="flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-sm transition disabled:opacity-50">
                      {isAnalyzing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Fingerprint className="w-4 h-4" />}
                      출처 분석
                    </button>
                  </div>

                  {result && (
                    <div className="mt-3 p-4 bg-purple-50 dark:bg-purple-900/20 rounded-lg border border-purple-200 dark:border-purple-700">
                      <div className="flex items-center gap-4 flex-wrap">
                        <div>
                          <span className="text-xs text-gray-500 dark:text-gray-400">귀속 모델</span>
                          <div className="text-lg font-bold text-purple-700 dark:text-purple-400">{result.attributed_model}</div>
                        </div>
                        <div>
                          <span className="text-xs text-gray-500 dark:text-gray-400">확신도</span>
                          <div className="text-lg font-bold text-gray-900 dark:text-white">{(result.confidence * 100).toFixed(1)}%</div>
                        </div>
                        <div>
                          <span className="text-xs text-gray-500 dark:text-gray-400">위조 위험</span>
                          <div className={clsx('text-lg font-bold', result.forgery_risk >= 0.5 ? 'text-red-500' : 'text-green-500')}>
                            {(result.forgery_risk * 100).toFixed(1)}%
                          </div>
                        </div>
                        <div>
                          <span className="text-xs text-gray-500 dark:text-gray-400">신뢰성</span>
                          <div>{result.is_reliable
                            ? <CheckCircle className="w-5 h-5 text-green-500" />
                            : <AlertTriangle className="w-5 h-5 text-yellow-500" />}</div>
                        </div>
                      </div>
                      {result.model_scores && Object.keys(result.model_scores).length > 0 && (
                        <div className="mt-3 flex gap-2 flex-wrap">
                          {Object.entries(result.model_scores)
                            .sort(([,a], [,b]) => b - a).slice(0, 5)
                            .map(([model, score]) => (
                              <span key={model} className={clsx('px-2 py-1 rounded text-xs font-medium',
                                model === result.attributed_model ? 'bg-purple-200 dark:bg-purple-800 text-purple-800 dark:text-purple-200' : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-400')}>
                                {model}: {(score as number).toFixed(2)}
                              </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
            {history.length === 0 && (
              <div className="text-center py-12 text-gray-400">
                <FileText className="w-10 h-10 mx-auto mb-2" />
                <p>분석 이력이 없습니다. 먼저 미디어를 분석해 주세요.</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab: LES Info */}
      {tab === 'info' && (
        <div className="space-y-4">
          <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl p-6">
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
              <Scale className="w-5 h-5 text-amber-600" /> 법적 증거 점수 (LES)
            </h3>
            <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
              LES(Legal Evidence Score)는 탐지 결과의 법적 활용 가능성을 0~100점으로 정량화합니다.
              수사기관 제출 기준: LES &ge; 75점 권장.
            </p>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: 'Detection', max: 30, desc: '탐지 확신도' },
                { label: 'Attribution', max: 35, desc: '출처 확신도' },
                { label: 'Margin', max: 20, desc: 'Top-1/2 마진' },
                { label: 'Consensus', max: 15, desc: '다중 합의' },
              ].map((c) => (
                <div key={c.label} className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700 rounded-lg p-4 text-center">
                  <div className="text-2xl font-bold text-amber-700 dark:text-amber-400">{c.max}</div>
                  <div className="text-xs font-medium text-gray-700 dark:text-gray-300">{c.label}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">{c.desc}</div>
                </div>
              ))}
            </div>
            <div className="flex items-center gap-2 mt-4 text-xs text-gray-400">
              <FileText className="w-4 h-4" />
              <span>근거 법령: 한국 AI 기본법 제15조 (AI 시스템의 투명성 확보)</span>
            </div>
          </div>

          {/* Registry distribution */}
          {registry && (
            <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl p-6">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">레지스트리 분포</h3>
              <div className="grid grid-cols-2 gap-6">
                <div>
                  <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">패밀리별</h4>
                  <div className="space-y-1">
                    {Object.entries(registry.family_distribution || {}).sort(([,a],[,b]) => b-a).map(([fam, cnt]) => (
                      <div key={fam} className="flex items-center gap-2">
                        <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-3 overflow-hidden">
                          <div className="h-full bg-purple-500 rounded-full" style={{ width: `${(cnt / registry.total_models) * 100}%` }} />
                        </div>
                        <span className="text-xs text-gray-600 dark:text-gray-400 w-32 truncate">{fam}</span>
                        <span className="text-xs font-mono text-gray-500 w-8 text-right">{cnt}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">법적 분류별</h4>
                  <div className="space-y-2">
                    {Object.entries(registry.legal_distribution || {}).map(([cat, cnt]) => (
                      <div key={cat} className="flex items-center gap-3">
                        <span className={clsx('px-2 py-1 rounded text-xs font-medium', LEGAL_COLORS[cat] || 'bg-gray-100')}>{cat}</span>
                        <span className="text-sm font-bold text-gray-900 dark:text-white">{cnt}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function StatusCard({ icon, label, value, color }: { icon: React.ReactNode; label: string; value: string; color: string }) {
  const cls: Record<string, string> = {
    blue: 'border-blue-200 dark:border-blue-700', purple: 'border-purple-200 dark:border-purple-700',
    green: 'border-green-200 dark:border-green-700', yellow: 'border-amber-200 dark:border-amber-700',
  };
  return (
    <div className={clsx('border rounded-xl p-4 bg-white dark:bg-gray-800 shadow-sm', cls[color] || cls.blue)}>
      <div className="flex items-center gap-2 text-gray-500 dark:text-gray-400 mb-1">{icon}<span className="text-xs">{label}</span></div>
      <div className="text-lg font-semibold text-gray-900 dark:text-white">{value}</div>
    </div>
  );
}
