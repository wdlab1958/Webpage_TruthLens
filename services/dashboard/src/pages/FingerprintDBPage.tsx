import { useState, useEffect, useRef } from 'react';
import {
  Fingerprint,
  Loader2,
  RefreshCw,
  Search,
  Upload,
  Clock,
  Hash,
  FileImage,
  CheckCircle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface FingerprintRecord {
  id: string;
  filename: string;
  registered_at: string;
  phash: string;
  dhash: string;
  file_type: string;
  file_size_kb: number;
}

interface MatchRecord {
  id: string;
  query_filename: string;
  matched_fingerprint_id: string;
  matched_filename: string;
  similarity: number;
  matched_at: string;
  hash_type: string;
}

interface FingerprintDBData {
  fingerprints: FingerprintRecord[];
  matches: MatchRecord[];
  total_fingerprints: number;
  total_matches: number;
}

export default function FingerprintDBPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<FingerprintDBData | null>(null);
  const [search, setSearch] = useState('');
  const [uploading, setUploading] = useState(false);
  const [activeTab, setActiveTab] = useState<'fingerprints' | 'matches'>('fingerprints');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/fingerprint-db');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '핑거프린트 DB 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setUploading(true);
      const formData = new FormData();
      formData.append('file', file);
      await api.post('/fingerprint-db/register', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      toast.success('핑거프린트 등록 완료');
      fetchData();
    } catch (err) {
      toast.error(getErrorMessage(err, '핑거프린트 등록 실패'));
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const filteredFingerprints = (data?.fingerprints ?? []).filter(
    (f) => !search || f.filename.toLowerCase().includes(search.toLowerCase()) || f.phash.includes(search) || f.dhash.includes(search)
  );

  const filteredMatches = (data?.matches ?? []).filter(
    (m) => !search || m.query_filename.toLowerCase().includes(search.toLowerCase()) || m.matched_filename.toLowerCase().includes(search.toLowerCase())
  );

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
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Fingerprint className="w-7 h-7 text-amber-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Content Fingerprint DB</h1>
          </div>
          <div className="flex gap-2">
            <input
              ref={fileInputRef}
              type="file"
              className="hidden"
              accept="image/*,video/*,audio/*"
              onChange={handleUpload}
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className="flex items-center gap-2 px-4 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-700 transition disabled:opacity-50"
            >
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              새 핑거프린트 등록
            </button>
            <button
              onClick={fetchData}
              className="flex items-center gap-2 px-4 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 transition"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Summary */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <Fingerprint className="w-6 h-6 text-amber-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">등록 핑거프린트</div>
              <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total_fingerprints ?? 0}</div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <CheckCircle className="w-6 h-6 text-green-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">매칭 이력</div>
              <div className="text-xl font-bold text-gray-900 dark:text-white">{data?.total_matches ?? 0}</div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <Hash className="w-6 h-6 text-blue-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">해시 타입</div>
              <div className="text-sm font-bold text-gray-900 dark:text-white">pHash / dHash</div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <FileImage className="w-6 h-6 text-purple-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">지원 형식</div>
              <div className="text-sm font-bold text-gray-900 dark:text-white">Image / Video / Audio</div>
            </div>
          </div>
        </div>

        {/* Search & Tabs */}
        <div className="flex flex-wrap gap-3 mb-4">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="파일명 또는 해시 검색..."
              className="w-full pl-9 pr-4 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm"
            />
          </div>
          <div className="flex rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden">
            <button
              onClick={() => setActiveTab('fingerprints')}
              className={clsx(
                'px-4 py-2 text-sm font-medium transition',
                activeTab === 'fingerprints'
                  ? 'bg-amber-600 text-white'
                  : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300'
              )}
            >
              핑거프린트 목록
            </button>
            <button
              onClick={() => setActiveTab('matches')}
              className={clsx(
                'px-4 py-2 text-sm font-medium transition',
                activeTab === 'matches'
                  ? 'bg-amber-600 text-white'
                  : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300'
              )}
            >
              매칭 이력
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow">
          {activeTab === 'fingerprints' ? (
            <div className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredFingerprints.length > 0 ? (
                filteredFingerprints.map((fp) => (
                  <div key={fp.id} className="p-4">
                    <button
                      onClick={() => setExpandedId(expandedId === fp.id ? null : fp.id)}
                      className="w-full flex items-center justify-between"
                    >
                      <div className="flex items-center gap-3">
                        <FileImage className="w-5 h-5 text-gray-400" />
                        <div className="text-left">
                          <div className="text-sm font-medium text-gray-900 dark:text-white">{fp.filename}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400">
                            {fp.file_type} | {fp.file_size_kb}KB | {new Date(fp.registered_at).toLocaleString()}
                          </div>
                        </div>
                      </div>
                      {expandedId === fp.id ? (
                        <ChevronUp className="w-5 h-5 text-gray-400" />
                      ) : (
                        <ChevronDown className="w-5 h-5 text-gray-400" />
                      )}
                    </button>
                    {expandedId === fp.id && (
                      <div className="mt-3 ml-8 p-3 rounded-lg bg-gray-50 dark:bg-gray-700 space-y-2">
                        <div className="flex items-center gap-2">
                          <Hash className="w-4 h-4 text-blue-500" />
                          <span className="text-xs text-gray-500 dark:text-gray-400 w-12">pHash</span>
                          <code className="text-xs font-mono text-gray-800 dark:text-gray-200 bg-gray-100 dark:bg-gray-600 px-2 py-0.5 rounded">
                            {fp.phash}
                          </code>
                        </div>
                        <div className="flex items-center gap-2">
                          <Hash className="w-4 h-4 text-purple-500" />
                          <span className="text-xs text-gray-500 dark:text-gray-400 w-12">dHash</span>
                          <code className="text-xs font-mono text-gray-800 dark:text-gray-200 bg-gray-100 dark:bg-gray-600 px-2 py-0.5 rounded">
                            {fp.dhash}
                          </code>
                        </div>
                      </div>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-gray-400 text-sm text-center py-12">등록된 핑거프린트가 없습니다</p>
              )}
            </div>
          ) : (
            <div className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredMatches.length > 0 ? (
                filteredMatches.map((m) => (
                  <div key={m.id} className="p-4 flex items-center gap-4">
                    <CheckCircle className={clsx('w-5 h-5 shrink-0', m.similarity >= 0.9 ? 'text-green-500' : 'text-yellow-500')} />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm text-gray-900 dark:text-white">
                        <span className="font-medium">{m.query_filename}</span>
                        <span className="text-gray-400 mx-2">-&gt;</span>
                        <span className="font-medium">{m.matched_filename}</span>
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 flex items-center gap-2">
                        <Clock className="w-3 h-3" />
                        {new Date(m.matched_at).toLocaleString()}
                        <span className="ml-2">| {m.hash_type}</span>
                      </div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className={clsx('text-lg font-bold', m.similarity >= 0.9 ? 'text-green-500' : 'text-yellow-500')}>
                        {(m.similarity * 100).toFixed(1)}%
                      </div>
                      <div className="text-xs text-gray-500">유사도</div>
                    </div>
                  </div>
                ))
              ) : (
                <p className="text-gray-400 text-sm text-center py-12">매칭 이력이 없습니다</p>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
