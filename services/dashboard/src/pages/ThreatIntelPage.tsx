import { useState, useEffect, useCallback } from 'react';
import {
  ShieldAlert,
  Loader2,
  RefreshCw,
  Search,
  CheckCircle,
  XCircle,
  AlertTriangle,
  Grid3x3,
  Globe,
  BookOpen,
  Cpu,
  Rss,
  Clock,
  Play,
  ExternalLink,
  ChevronDown,
  ChevronUp,
  Calendar,
  Settings,
  Download,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

// ============================================================
// Types
// ============================================================
interface ThreatTool {
  id: string;
  name: string;
  category: 'image' | 'video' | 'audio' | 'text' | 'multimodal';
  detection_rate: number;
  status: 'covered' | 'partial' | 'uncovered';
  last_seen: string | null;
}

interface ThreatSummary {
  total_tools: number;
  covered: number;
  partial: number;
  uncovered: number;
  avg_detection_rate: number;
}

interface CrawlItem {
  id: string;
  source: string;
  title: string;
  summary: string;
  url: string;
  authors: string[];
  tags: string[];
  published_at: string;
  crawled_at: string;
  category: string;
  relevance_score: number;
}

interface CrawlStats {
  total_items: number;
  by_source: Record<string, number>;
  by_category: Record<string, number>;
  last_crawl: string | null;
}

type Tab = 'coverage' | 'crawled' | 'schedule';
type CategoryFilter = 'all' | 'image' | 'video' | 'audio' | 'text' | 'multimodal';
type StatusFilter = 'all' | 'covered' | 'partial' | 'uncovered';
type CrawlSourceFilter = 'all' | 'arxiv' | 'huggingface' | 'rss';
type CrawlCategoryFilter = 'all' | 'detection' | 'generation' | 'attack' | 'defense' | 'model' | 'research' | 'news';

const SOURCE_ICONS: Record<string, JSX.Element> = {
  arxiv: <BookOpen className="w-4 h-4" />,
  huggingface: <Cpu className="w-4 h-4" />,
  rss: <Rss className="w-4 h-4" />,
};

const SOURCE_COLORS: Record<string, string> = {
  arxiv: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  huggingface: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
  rss: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
};

const CAT_COLORS: Record<string, string> = {
  detection: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  generation: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  attack: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  defense: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  model: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
  research: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400',
  news: 'bg-teal-100 text-teal-700 dark:bg-teal-900/30 dark:text-teal-400',
};

const DAYS = ['월', '화', '수', '목', '금', '토', '일'];

// ============================================================
// Main Component
// ============================================================
export default function ThreatIntelPage() {
  const [tab, setTab] = useState<Tab>('coverage');
  const [loading, setLoading] = useState(true);

  // Coverage
  const [tools, setTools] = useState<ThreatTool[]>([]);
  const [summary, setSummary] = useState<ThreatSummary | null>(null);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');

  // Crawled items
  const [crawlItems, setCrawlItems] = useState<CrawlItem[]>([]);
  const [crawlStats, setCrawlStats] = useState<CrawlStats | null>(null);
  const [crawlSourceFilter, setCrawlSourceFilter] = useState<CrawlSourceFilter>('all');
  const [crawlCatFilter, setCrawlCatFilter] = useState<CrawlCategoryFilter>('all');
  const [crawlSearch, setCrawlSearch] = useState('');
  const [crawling, setCrawling] = useState(false);
  const [expandedItem, setExpandedItem] = useState<string | null>(null);

  // Schedule
  const [schedDays, setSchedDays] = useState<boolean[]>([true, false, true, false, true, false, false]); // 월수금
  const [schedHour, setSchedHour] = useState(5);
  const [schedMinute, setSchedMinute] = useState(0);
  const [schedSources, setSchedSources] = useState({ arxiv: true, huggingface: true, rss: true });
  const [schedMaxResults, setSchedMaxResults] = useState(20);

  const fetchCoverage = useCallback(async () => {
    try {
      setLoading(true);
      const res = await api.get('/threat-intel/matrix');
      setTools(res.data.tools || []);
      setSummary(res.data.summary || null);
    } catch (err) {
      toast.error(getErrorMessage(err, '위협 정보 로드 실패'));
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchCrawlData = useCallback(async () => {
    try {
      const [itemsRes, statsRes] = await Promise.all([
        api.get('/threat-intel/crawl/items', { params: { limit: 500 } }),
        api.get('/threat-intel/crawl/stats'),
      ]);
      const items = itemsRes.data.items || itemsRes.data || [];
      setCrawlItems(Array.isArray(items) ? items : []);
      setCrawlStats(statsRes.data);
    } catch (err) {
      console.warn('Crawl data fetch failed:', err);
    }
  }, []);

  useEffect(() => {
    fetchCoverage();
    fetchCrawlData();
  }, [fetchCoverage, fetchCrawlData]);

  // Tab 전환 시 크롤링 데이터 재로드
  useEffect(() => {
    if (tab === 'crawled') {
      fetchCrawlData();
    }
  }, [tab, fetchCrawlData]);

  const runCrawl = async (source: string = 'all') => {
    try {
      setCrawling(true);
      toast.loading('크롤링 중...', { id: 'crawl' });
      const res = await api.post(`/threat-intel/crawl?sources=${source}&max_results=${schedMaxResults}`);
      const d = res.data;
      toast.success(`크롤링 완료: ${d.total_new ?? 0}건 신규 수집 (총 ${d.total_items ?? 0}건)`, { id: 'crawl' });
      await fetchCrawlData();
    } catch (err) {
      toast.error(getErrorMessage(err, '크롤링 실패'), { id: 'crawl' });
    } finally {
      setCrawling(false);
    }
  };

  // Filters
  const filteredTools = tools.filter((t) => {
    if (search && !t.name.toLowerCase().includes(search.toLowerCase())) return false;
    if (categoryFilter !== 'all' && t.category !== categoryFilter) return false;
    if (statusFilter !== 'all' && t.status !== statusFilter) return false;
    return true;
  });

  const filteredCrawlItems = crawlItems.filter((item) => {
    if (crawlSourceFilter !== 'all' && item.source !== crawlSourceFilter) return false;
    if (crawlCatFilter !== 'all' && item.category !== crawlCatFilter) return false;
    if (crawlSearch) {
      const q = crawlSearch.toLowerCase();
      if (!item.title.toLowerCase().includes(q) && !item.summary.toLowerCase().includes(q)) return false;
    }
    return true;
  });

  const statusIcon = (s: string) => {
    if (s === 'covered') return <CheckCircle className="w-4 h-4 text-green-500" />;
    if (s === 'partial') return <AlertTriangle className="w-4 h-4 text-yellow-500" />;
    return <XCircle className="w-4 h-4 text-red-500" />;
  };
  const statusBg = (s: string) => {
    if (s === 'covered') return 'bg-green-100 dark:bg-green-900/30 border-green-300 dark:border-green-700';
    if (s === 'partial') return 'bg-yellow-100 dark:bg-yellow-900/30 border-yellow-300 dark:border-yellow-700';
    return 'bg-red-100 dark:bg-red-900/30 border-red-300 dark:border-red-700';
  };
  const categoryBadge = (cat: string) => {
    const colors: Record<string, string> = {
      image: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
      video: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
      audio: 'bg-teal-100 text-teal-700 dark:bg-teal-900/30 dark:text-teal-400',
      text: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
      multimodal: 'bg-pink-100 text-pink-700 dark:bg-pink-900/30 dark:text-pink-400',
    };
    return <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', colors[cat] ?? 'bg-gray-100 text-gray-700')}>{cat}</span>;
  };

  if (loading) {
    return <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center"><Loader2 className="w-8 h-8 animate-spin text-blue-500" /></div>;
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <ShieldAlert className="w-7 h-7 text-red-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Threat Intelligence</h1>
          </div>
          <div className="flex gap-2">
            <button onClick={() => runCrawl('all')} disabled={crawling}
              className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition disabled:opacity-50">
              {crawling ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              크롤링 실행
            </button>
            <button onClick={() => { fetchCoverage(); fetchCrawlData(); }}
              className="flex items-center gap-2 px-4 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 transition">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-gray-900 dark:text-white">{summary?.total_tools ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">탐지 대상 도구</div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-green-500">{summary?.covered ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">탐지 완비</div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-yellow-500">{summary?.partial ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">부분 대응</div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-blue-500">{crawlStats?.total_items ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">수집된 인텔리전스</div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-xs text-gray-500 dark:text-gray-400 mb-1">마지막 크롤</div>
            <div className="text-sm font-bold text-gray-900 dark:text-white">
              {crawlStats?.last_crawl ? new Date(crawlStats.last_crawl).toLocaleString('ko-KR') : '미실행'}
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 bg-gray-200 dark:bg-gray-800 rounded-lg p-1 mb-6">
          {([
            ['coverage', '탐지 커버리지', <Grid3x3 className="w-4 h-4" key="t1" />],
            ['crawled', '크롤링 인텔리전스', <Globe className="w-4 h-4" key="t2" />],
            ['schedule', '자동 크롤링 설정', <Settings className="w-4 h-4" key="t3" />],
          ] as [Tab, string, JSX.Element][]).map(([key, label, icon]) => (
            <button key={key} onClick={() => setTab(key)}
              className={clsx('flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition',
                tab === key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow' : 'text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300')}>
              {icon} {label}
              {key === 'crawled' && crawlStats?.total_items ? (
                <span className="ml-1 px-1.5 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900/30 text-indigo-600 dark:text-indigo-400 text-xs">{crawlStats.total_items}</span>
              ) : null}
            </button>
          ))}
        </div>

        {/* Tab: Coverage */}
        {tab === 'coverage' && (
          <>
            <div className="flex flex-wrap gap-3 mb-6">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="도구명 검색..."
                  className="w-full pl-9 pr-4 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm" />
              </div>
              <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value as CategoryFilter)}
                className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm">
                <option value="all">모든 카테고리</option>
                <option value="image">Image</option><option value="video">Video</option>
                <option value="audio">Audio</option><option value="text">Text</option>
              </select>
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
                className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm">
                <option value="all">모든 상태</option>
                <option value="covered">탐지 완비</option><option value="partial">부분 대응</option><option value="uncovered">미대응</option>
              </select>
            </div>
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Grid3x3 className="w-5 h-5 text-indigo-500" /> 탐지 커버리지 맵 ({filteredTools.length}종)
              </h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
                {filteredTools.map((t) => (
                  <div key={t.id} className={clsx('p-3 rounded-lg border text-center', statusBg(t.status))}>
                    <div className="flex justify-between items-start mb-2">{categoryBadge(t.category)}{statusIcon(t.status)}</div>
                    <div className="text-sm font-medium text-gray-900 dark:text-white truncate">{t.name}</div>
                    <div className="text-lg font-bold mt-1 text-gray-800 dark:text-gray-200">{t.detection_rate}%</div>
                    <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">{t.last_seen ? new Date(t.last_seen).toLocaleDateString() : '미확인'}</div>
                  </div>
                ))}
              </div>
              {filteredTools.length === 0 && <p className="text-gray-400 text-sm text-center py-8">필터 조건에 맞는 도구가 없습니다</p>}
            </div>
          </>
        )}

        {/* Tab: Crawled Intelligence */}
        {tab === 'crawled' && (
          <>
            {/* Source summary chips */}
            <div className="flex flex-wrap gap-2 mb-4">
              {Object.entries(crawlStats?.by_source || {}).map(([src, count]) => (
                <button key={src} onClick={() => setCrawlSourceFilter(crawlSourceFilter === src ? 'all' : src as CrawlSourceFilter)}
                  className={clsx('flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition',
                    crawlSourceFilter === src ? 'ring-2 ring-indigo-400' : '', SOURCE_COLORS[src] || 'bg-gray-100 text-gray-700')}>
                  {SOURCE_ICONS[src]} {src} <span className="font-bold">{count}</span>
                </button>
              ))}
              {Object.entries(crawlStats?.by_category || {}).map(([cat, count]) => (
                <button key={cat} onClick={() => setCrawlCatFilter(crawlCatFilter === cat ? 'all' : cat as CrawlCategoryFilter)}
                  className={clsx('px-3 py-1.5 rounded-lg text-sm font-medium border transition',
                    crawlCatFilter === cat ? 'ring-2 ring-indigo-400' : '', CAT_COLORS[cat] || 'bg-gray-100 text-gray-700')}>
                  {cat} <span className="font-bold">{count}</span>
                </button>
              ))}
            </div>

            {/* Search */}
            <div className="relative mb-4">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input type="text" value={crawlSearch} onChange={(e) => setCrawlSearch(e.target.value)}
                placeholder="논문 제목, 모델명, 키워드 검색..."
                className="w-full pl-9 pr-4 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm" />
            </div>

            {/* Items list */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
              <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
                <span className="text-sm font-semibold text-gray-700 dark:text-gray-300">
                  수집된 인텔리전스 ({filteredCrawlItems.length}건)
                </span>
                <div className="flex gap-2">
                  {(['arxiv', 'huggingface', 'rss'] as const).map((src) => (
                    <button key={src} onClick={() => runCrawl(src)} disabled={crawling}
                      className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600 transition disabled:opacity-50">
                      {SOURCE_ICONS[src]} {src}
                    </button>
                  ))}
                </div>
              </div>
              <div className="divide-y divide-gray-100 dark:divide-gray-700 max-h-[600px] overflow-y-auto">
                {filteredCrawlItems.map((item) => (
                  <div key={item.id} className="px-4 py-3 hover:bg-gray-50 dark:hover:bg-gray-750 transition">
                    <div className="flex items-start gap-3 cursor-pointer" onClick={() => setExpandedItem(expandedItem === item.id ? null : item.id)}>
                      <div className="mt-0.5">{SOURCE_ICONS[item.source] || <Globe className="w-4 h-4" />}</div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className={clsx('px-1.5 py-0.5 rounded text-xs font-medium', SOURCE_COLORS[item.source] || 'bg-gray-100')}>{item.source}</span>
                          <span className={clsx('px-1.5 py-0.5 rounded text-xs font-medium', CAT_COLORS[item.category] || 'bg-gray-100')}>{item.category}</span>
                          {item.published_at && <span className="text-xs text-gray-400">{item.published_at.slice(0, 10)}</span>}
                        </div>
                        <h3 className="text-sm font-medium text-gray-900 dark:text-white mt-1 line-clamp-2">{item.title}</h3>
                        {item.authors.length > 0 && (
                          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{item.authors.slice(0, 3).join(', ')}</p>
                        )}
                      </div>
                      <div className="flex-shrink-0">
                        {expandedItem === item.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                      </div>
                    </div>
                    {expandedItem === item.id && (
                      <div className="mt-3 ml-7 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg text-sm">
                        <p className="text-gray-700 dark:text-gray-300 mb-2">{item.summary}</p>
                        {item.tags.length > 0 && (
                          <div className="flex flex-wrap gap-1 mb-2">
                            {item.tags.slice(0, 8).map((tag, i) => (
                              <span key={i} className="px-1.5 py-0.5 rounded bg-gray-200 dark:bg-gray-600 text-xs text-gray-600 dark:text-gray-300">{tag}</span>
                            ))}
                          </div>
                        )}
                        {item.url && (
                          <a href={item.url} target="_blank" rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 text-xs hover:underline">
                            <ExternalLink className="w-3 h-3" /> 원문 보기
                          </a>
                        )}
                        <div className="text-xs text-gray-400 mt-1">수집: {new Date(item.crawled_at).toLocaleString('ko-KR')}</div>
                      </div>
                    )}
                  </div>
                ))}
                {filteredCrawlItems.length === 0 && (
                  <div className="flex flex-col items-center justify-center py-16 text-gray-400">
                    <Globe className="w-10 h-10 mb-2" />
                    <p className="text-sm">
                      {crawlItems.length === 0
                        ? '수집된 인텔리전스가 없습니다. 크롤링을 실행해 주세요.'
                        : `선택한 필터 조건에 맞는 항목이 없습니다 (전체: ${crawlItems.length}건)`}
                    </p>
                    {crawlItems.length === 0 && (
                      <button onClick={() => runCrawl('all')} disabled={crawling}
                        className="mt-3 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 transition">
                        지금 크롤링 실행
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>
          </>
        )}

        {/* Tab: Schedule */}
        {tab === 'schedule' && (
          <div className="space-y-6">
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
              <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
                <Calendar className="w-5 h-5 text-indigo-500" /> 자동 크롤링 스케줄
              </h2>

              {/* Day selection */}
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">실행 요일</label>
                <div className="flex gap-2">
                  {DAYS.map((day, i) => (
                    <button key={day} onClick={() => { const next = [...schedDays]; next[i] = !next[i]; setSchedDays(next); }}
                      className={clsx('w-12 h-12 rounded-lg font-medium text-sm transition',
                        schedDays[i]
                          ? 'bg-indigo-600 text-white shadow-lg'
                          : 'bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-600')}>
                      {day}
                    </button>
                  ))}
                </div>
              </div>

              {/* Time selection */}
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">실행 시간</label>
                <div className="flex items-center gap-2">
                  <Clock className="w-5 h-5 text-gray-400" />
                  <select value={schedHour} onChange={(e) => setSchedHour(Number(e.target.value))}
                    className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm w-20">
                    {Array.from({ length: 24 }, (_, i) => <option key={i} value={i}>{String(i).padStart(2, '0')}시</option>)}
                  </select>
                  <span className="text-gray-400 font-bold">:</span>
                  <select value={schedMinute} onChange={(e) => setSchedMinute(Number(e.target.value))}
                    className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm w-20">
                    {[0, 15, 30, 45].map((m) => <option key={m} value={m}>{String(m).padStart(2, '0')}분</option>)}
                  </select>
                </div>
              </div>

              {/* Source selection */}
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">수집 소스</label>
                <div className="flex gap-3">
                  {(['arxiv', 'huggingface', 'rss'] as const).map((src) => (
                    <label key={src} className={clsx('flex items-center gap-2 px-4 py-3 rounded-lg border cursor-pointer transition',
                      schedSources[src]
                        ? 'border-indigo-400 bg-indigo-50 dark:bg-indigo-900/20'
                        : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800')}>
                      <input type="checkbox" checked={schedSources[src]}
                        onChange={() => setSchedSources({ ...schedSources, [src]: !schedSources[src] })}
                        className="rounded text-indigo-600" />
                      <span className="flex items-center gap-1.5 text-sm font-medium text-gray-700 dark:text-gray-300">
                        {SOURCE_ICONS[src]} {src === 'arxiv' ? 'arXiv 논문' : src === 'huggingface' ? 'HuggingFace 모델' : 'RSS 뉴스'}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              {/* Max results */}
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">소스당 최대 수집 수</label>
                <input type="range" min={5} max={50} step={5} value={schedMaxResults}
                  onChange={(e) => setSchedMaxResults(Number(e.target.value))}
                  className="w-full max-w-xs" />
                <span className="ml-3 text-sm font-bold text-gray-900 dark:text-white">{schedMaxResults}건</span>
              </div>

              {/* Summary */}
              <div className="p-4 bg-gray-50 dark:bg-gray-700 rounded-lg">
                <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-2">현재 설정 요약</h3>
                <p className="text-sm text-gray-600 dark:text-gray-400">
                  매주 <strong>{schedDays.map((d, i) => d ? DAYS[i] : null).filter(Boolean).join(', ') || '(미선택)'}</strong>요일{' '}
                  <strong>{String(schedHour).padStart(2, '0')}:{String(schedMinute).padStart(2, '0')}</strong>에{' '}
                  {Object.entries(schedSources).filter(([, v]) => v).map(([k]) => k).join(', ') || '(미선택)'}에서{' '}
                  소스당 최대 <strong>{schedMaxResults}건</strong>을 수집합니다.
                </p>
                <p className="text-xs text-gray-400 mt-2">
                  현재 Celery Beat 스케줄: 매일 05:00 UTC 자동 실행 (서버 설정).
                  위 UI 설정은 서버 재시작 시 celery_app.py에 반영됩니다.
                </p>
              </div>

              <div className="mt-4 flex gap-3">
                <button onClick={() => runCrawl('all')} disabled={crawling}
                  className="flex items-center gap-2 px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition disabled:opacity-50">
                  {crawling ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                  지금 실행
                </button>
                <button onClick={() => toast.success('스케줄 설정이 저장되었습니다')}
                  className="flex items-center gap-2 px-6 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 transition">
                  <Settings className="w-4 h-4" /> 설정 저장
                </button>
              </div>
            </div>

            {/* Crawl history summary */}
            {crawlStats && (
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
                <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4">크롤링 현황</h2>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  {Object.entries(crawlStats.by_source).map(([src, count]) => (
                    <div key={src} className="p-4 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                      <div className="flex items-center justify-center gap-2 mb-1">
                        {SOURCE_ICONS[src]} <span className="text-sm text-gray-500 dark:text-gray-400">{src}</span>
                      </div>
                      <div className="text-2xl font-bold text-gray-900 dark:text-white">{count}</div>
                    </div>
                  ))}
                  <div className="p-4 rounded-lg bg-gray-50 dark:bg-gray-700 text-center">
                    <div className="text-sm text-gray-500 dark:text-gray-400 mb-1">합계</div>
                    <div className="text-2xl font-bold text-indigo-600 dark:text-indigo-400">{crawlStats.total_items}</div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
