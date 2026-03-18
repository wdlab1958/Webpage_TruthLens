import { useState, useEffect } from 'react';
import {
  ShieldAlert,
  Loader2,
  RefreshCw,
  Search,
  CheckCircle,
  XCircle,
  AlertTriangle,
  Grid3x3,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface ThreatTool {
  id: string;
  name: string;
  category: 'image' | 'video' | 'audio' | 'text' | 'multimodal';
  detection_rate: number;
  status: 'covered' | 'partial' | 'uncovered';
  last_seen: string | null;
  severity: 'critical' | 'high' | 'medium' | 'low';
}

interface ThreatSummary {
  total_tools: number;
  covered: number;
  partial: number;
  uncovered: number;
  avg_detection_rate: number;
}

interface ThreatIntelData {
  tools: ThreatTool[];
  summary: ThreatSummary;
}

type CategoryFilter = 'all' | 'image' | 'video' | 'audio' | 'text' | 'multimodal';
type StatusFilter = 'all' | 'covered' | 'partial' | 'uncovered';

export default function ThreatIntelPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<ThreatIntelData | null>(null);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/threat-intel/matrix');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '위협 정보 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const filteredTools = (data?.tools ?? []).filter((t) => {
    if (search && !t.name.toLowerCase().includes(search.toLowerCase())) return false;
    if (categoryFilter !== 'all' && t.category !== categoryFilter) return false;
    if (statusFilter !== 'all' && t.status !== statusFilter) return false;
    return true;
  });

  const statusIcon = (status: string) => {
    if (status === 'covered') return <CheckCircle className="w-4 h-4 text-green-500" />;
    if (status === 'partial') return <AlertTriangle className="w-4 h-4 text-yellow-500" />;
    return <XCircle className="w-4 h-4 text-red-500" />;
  };

  const statusBg = (status: string) => {
    if (status === 'covered') return 'bg-green-100 dark:bg-green-900/30 border-green-300 dark:border-green-700';
    if (status === 'partial') return 'bg-yellow-100 dark:bg-yellow-900/30 border-yellow-300 dark:border-yellow-700';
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
    return (
      <span className={clsx('px-2 py-0.5 rounded text-xs font-medium', colors[cat] ?? 'bg-gray-100 text-gray-700')}>
        {cat}
      </span>
    );
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  const summary = data?.summary;

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <ShieldAlert className="w-7 h-7 text-red-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Threat Intelligence</h1>
          </div>
          <button
            onClick={fetchData}
            className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition"
          >
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Summary */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-gray-900 dark:text-white">{summary?.total_tools ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">총 생성 도구</div>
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
            <div className="text-2xl font-bold text-red-500">{summary?.uncovered ?? 0}</div>
            <div className="text-xs text-gray-500 dark:text-gray-400">미대응</div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 text-center">
            <div className="text-2xl font-bold text-blue-500">
              {summary?.avg_detection_rate != null ? `${(summary.avg_detection_rate * 100).toFixed(1)}%` : '-'}
            </div>
            <div className="text-xs text-gray-500 dark:text-gray-400">평균 탐지율</div>
          </div>
        </div>

        {/* Filters */}
        <div className="flex flex-wrap gap-3 mb-6">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="도구명 검색..."
              className="w-full pl-9 pr-4 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm"
            />
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as CategoryFilter)}
            className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm"
          >
            <option value="all">모든 카테고리</option>
            <option value="image">Image</option>
            <option value="video">Video</option>
            <option value="audio">Audio</option>
            <option value="text">Text</option>
            <option value="multimodal">Multimodal</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            className="px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm"
          >
            <option value="all">모든 상태</option>
            <option value="covered">탐지 완비</option>
            <option value="partial">부분 대응</option>
            <option value="uncovered">미대응</option>
          </select>
        </div>

        {/* Coverage Grid */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
            <Grid3x3 className="w-5 h-5 text-indigo-500" />
            탐지 커버리지 맵 ({filteredTools.length}종)
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {filteredTools.map((t) => (
              <div
                key={t.id}
                className={clsx('p-3 rounded-lg border text-center', statusBg(t.status))}
                title={`${t.name} - ${t.status} (${(t.detection_rate * 100).toFixed(0)}%)`}
              >
                <div className="flex justify-between items-start mb-2">
                  {categoryBadge(t.category)}
                  {statusIcon(t.status)}
                </div>
                <div className="text-sm font-medium text-gray-900 dark:text-white truncate">{t.name}</div>
                <div className="text-lg font-bold mt-1 text-gray-800 dark:text-gray-200">
                  {(t.detection_rate * 100).toFixed(0)}%
                </div>
                <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  {t.last_seen ? new Date(t.last_seen).toLocaleDateString() : '미확인'}
                </div>
              </div>
            ))}
          </div>
          {filteredTools.length === 0 && (
            <p className="text-gray-400 text-sm text-center py-8">필터 조건에 맞는 도구가 없습니다</p>
          )}
        </div>
      </div>
    </div>
  );
}
