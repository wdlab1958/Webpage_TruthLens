import React, { useState, useEffect, useCallback } from 'react';
import {
  Fingerprint,
  Loader2,
  RefreshCw,
  Search,
  Shield,
  Scale,
  AlertTriangle,
  CheckCircle,
  Database,
  Cpu,
  Activity,
  ChevronDown,
  ChevronUp,
  FileText,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface TGDStatus {
  module: string;
  device: string;
  backbone_loaded: boolean;
  detection_head_loaded: boolean;
  attribution_head_loaded: boolean;
  model_registry_size: number;
  vector_db_available: boolean;
  tensorrt_optimized: boolean;
  telegram_enabled: boolean;
  feature_dim: number;
}

interface RegistryStats {
  total_models: number;
  total_families: number;
  modality_distribution: Record<string, number>;
  family_distribution: Record<string, number>;
  legal_distribution: Record<string, number>;
}

interface SearchResult {
  id: number;
  name: string;
  family: string;
  organization: string;
  release_date: string;
  legal_category: string;
  modality: string;
}

export default function TGDAttributionPage() {
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState<TGDStatus | null>(null);
  const [registry, setRegistry] = useState<RegistryStats | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [expandedSection, setExpandedSection] = useState<string | null>('status');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [statusRes, registryRes] = await Promise.all([
        api.get('/ai/tgd/status'),
        api.get('/ai/tgd/registry'),
      ]);
      setStatus(statusRes.data);
      setRegistry(registryRes.data);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await api.get(`/ai/tgd/registry/search?q=${encodeURIComponent(searchQuery)}`);
      setSearchResults(res.data.results || []);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSearching(false);
    }
  };

  const toggleSection = (section: string) => {
    setExpandedSection(expandedSection === section ? null : section);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-purple-600" />
        <span className="ml-2 text-gray-500">Loading T-GD Module #40...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Fingerprint className="w-8 h-8 text-purple-600" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900">
              T-GD 출처 분석
            </h1>
            <p className="text-gray-500 text-sm">
              Transfer Learning for Generative Detection — Dual-Head Architecture
            </p>
          </div>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg text-sm text-gray-700 transition shadow-sm"
        >
          <RefreshCw className="w-4 h-4" />
          새로고침
        </button>
      </div>

      {/* Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatusCard
          icon={<Cpu className="w-5 h-5" />}
          label="Device"
          value={status?.device || 'N/A'}
          color="blue"
        />
        <StatusCard
          icon={<Database className="w-5 h-5" />}
          label="Model Registry"
          value={`${status?.model_registry_size || 0} models`}
          color="purple"
        />
        <StatusCard
          icon={<Activity className="w-5 h-5" />}
          label="Feature Dim"
          value={`${status?.feature_dim || 0}`}
          color="green"
        />
        <StatusCard
          icon={<Shield className="w-5 h-5" />}
          label="TensorRT"
          value={status?.tensorrt_optimized ? 'Optimized' : 'Standard'}
          color={status?.tensorrt_optimized ? 'green' : 'yellow'}
        />
      </div>

      {/* Component Status */}
      <SectionPanel
        title="컴포넌트 상태"
        icon={<CheckCircle className="w-5 h-5 text-green-600" />}
        expanded={expandedSection === 'status'}
        onToggle={() => toggleSection('status')}
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <ComponentBadge label="Backbone" active={status?.backbone_loaded} />
          <ComponentBadge label="Detection Head" active={status?.detection_head_loaded} />
          <ComponentBadge label="Attribution Head" active={status?.attribution_head_loaded} />
          <ComponentBadge label="Vector DB" active={status?.vector_db_available} />
        </div>
      </SectionPanel>

      {/* Registry Stats */}
      {registry && (
        <SectionPanel
          title="모델 레지스트리 통계"
          icon={<Database className="w-5 h-5 text-purple-600" />}
          expanded={expandedSection === 'registry'}
          onToggle={() => toggleSection('registry')}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-4 text-center">
              <div className="bg-purple-50 border border-purple-200 rounded-lg p-3">
                <div className="text-2xl font-bold text-purple-700">{registry.total_models}</div>
                <div className="text-xs text-purple-500">전체 모델 수</div>
              </div>
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                <div className="text-2xl font-bold text-blue-700">{registry.total_families}</div>
                <div className="text-xs text-blue-500">패밀리 수</div>
              </div>
              <div className="bg-green-50 border border-green-200 rounded-lg p-3">
                <div className="text-2xl font-bold text-green-700">
                  {Object.keys(registry.modality_distribution || {}).length}
                </div>
                <div className="text-xs text-green-500">모달리티 수</div>
              </div>
            </div>

            {/* Modality Distribution */}
            <div>
              <h4 className="text-sm font-medium text-gray-700 mb-2">모달리티 분포</h4>
              <div className="flex gap-2 flex-wrap">
                {Object.entries(registry.modality_distribution || {}).map(([mod, count]) => (
                  <span key={mod} className="px-3 py-1 bg-gray-100 border border-gray-200 rounded-full text-xs text-gray-700">
                    {mod}: {count}
                  </span>
                ))}
              </div>
            </div>

            {/* Legal Distribution */}
            <div>
              <h4 className="text-sm font-medium text-gray-700 mb-2">법적 분류</h4>
              <div className="flex gap-2 flex-wrap">
                {Object.entries(registry.legal_distribution || {}).map(([cat, count]) => (
                  <span key={cat} className={clsx(
                    'px-3 py-1 rounded-full text-xs font-medium',
                    cat === 'Commercial' ? 'bg-blue-100 text-blue-700 border border-blue-200' :
                    cat === 'Open-Source' ? 'bg-green-100 text-green-700 border border-green-200' :
                    'bg-gray-100 text-gray-700 border border-gray-200'
                  )}>
                    {cat}: {count}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </SectionPanel>
      )}

      {/* Model Search */}
      <SectionPanel
        title="모델 검색"
        icon={<Search className="w-5 h-5 text-blue-600" />}
        expanded={expandedSection === 'search'}
        onToggle={() => toggleSection('search')}
      >
        <div className="space-y-3">
          <div className="flex gap-2">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
              placeholder="모델명 또는 조직명 검색..."
              className="flex-1 bg-white border border-gray-300 rounded-lg px-4 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent"
            />
            <button
              onClick={handleSearch}
              disabled={searching}
              className="px-4 py-2 bg-purple-600 hover:bg-purple-700 rounded-lg text-sm text-white transition disabled:opacity-50"
            >
              {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : '검색'}
            </button>
          </div>

          {searchResults.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500 border-b border-gray-200">
                    <th className="pb-2 pr-4 font-medium">ID</th>
                    <th className="pb-2 pr-4 font-medium">이름</th>
                    <th className="pb-2 pr-4 font-medium">패밀리</th>
                    <th className="pb-2 pr-4 font-medium">조직</th>
                    <th className="pb-2 pr-4 font-medium">분류</th>
                    <th className="pb-2 font-medium">모달리티</th>
                  </tr>
                </thead>
                <tbody>
                  {searchResults.map((m) => (
                    <tr key={m.id} className="border-b border-gray-100 text-gray-700">
                      <td className="py-2 pr-4 text-gray-400">{m.id}</td>
                      <td className="py-2 pr-4 font-medium text-gray-900">{m.name}</td>
                      <td className="py-2 pr-4">{m.family}</td>
                      <td className="py-2 pr-4">{m.organization}</td>
                      <td className="py-2 pr-4">
                        <span className={clsx(
                          'px-2 py-0.5 rounded text-xs font-medium',
                          m.legal_category === 'Commercial' ? 'bg-blue-100 text-blue-700' :
                          m.legal_category === 'Open-Source' ? 'bg-green-100 text-green-700' :
                          'bg-gray-100 text-gray-600'
                        )}>
                          {m.legal_category}
                        </span>
                      </td>
                      <td className="py-2">{m.modality}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </SectionPanel>

      {/* Legal Evidence Score Info */}
      <SectionPanel
        title="법적 증거 점수 (LES)"
        icon={<Scale className="w-5 h-5 text-amber-600" />}
        expanded={expandedSection === 'les'}
        onToggle={() => toggleSection('les')}
      >
        <div className="space-y-3">
          <p className="text-sm text-gray-600">
            LES(Legal Evidence Score)는 탐지 결과의 법적 활용 가능성을 0~100점으로 정량화합니다.
            수사기관 제출 기준: LES &ge; 75점 권장.
          </p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <LESComponent label="Detection" max={30} desc="탐지 확신도" />
            <LESComponent label="Attribution" max={35} desc="출처 확신도" />
            <LESComponent label="Margin" max={20} desc="Top-1/2 마진" />
            <LESComponent label="Consensus" max={15} desc="다중 합의" />
          </div>
          <div className="flex items-center gap-2 mt-3 text-xs text-gray-400">
            <FileText className="w-4 h-4" />
            <span>근거 법령: 한국 AI 기본법 제15조 (AI 시스템의 투명성 확보)</span>
          </div>
        </div>
      </SectionPanel>
    </div>
  );
}

function StatusCard({ icon, label, value, color }: {
  icon: React.ReactNode;
  label: string;
  value: string;
  color: string;
}) {
  const colorClasses: Record<string, string> = {
    blue: 'border-blue-200 bg-blue-50 text-blue-600',
    purple: 'border-purple-200 bg-purple-50 text-purple-600',
    green: 'border-green-200 bg-green-50 text-green-600',
    yellow: 'border-amber-200 bg-amber-50 text-amber-600',
  };
  const cls = colorClasses[color] || colorClasses.blue;
  return (
    <div className={clsx('border rounded-xl p-4 bg-white shadow-sm', cls.split(' ').filter(c => c.startsWith('border-')).join(' '))}>
      <div className={clsx('flex items-center gap-2 mb-1', cls.split(' ').filter(c => c.startsWith('text-')).join(' '))}>
        {icon}
        <span className="text-xs text-gray-500">{label}</span>
      </div>
      <div className="text-lg font-semibold text-gray-900">{value}</div>
    </div>
  );
}

function ComponentBadge({ label, active }: { label: string; active?: boolean }) {
  return (
    <div className={clsx(
      'flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium',
      active
        ? 'bg-green-50 text-green-700 border border-green-200'
        : 'bg-gray-50 text-gray-500 border border-gray-200'
    )}>
      {active ? <CheckCircle className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
      {label}
    </div>
  );
}

function SectionPanel({ title, icon, expanded, onToggle, children }: {
  title: string;
  icon: React.ReactNode;
  expanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between px-5 py-4 hover:bg-gray-50 transition"
      >
        <div className="flex items-center gap-3">
          {icon}
          <span className="font-semibold text-gray-900">{title}</span>
        </div>
        {expanded ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
      </button>
      {expanded && <div className="px-5 pb-5 border-t border-gray-100">{children}</div>}
    </div>
  );
}

function LESComponent({ label, max, desc }: { label: string; max: number; desc: string }) {
  return (
    <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-center">
      <div className="text-lg font-bold text-amber-700">{max}</div>
      <div className="text-xs font-medium text-gray-700">{label}</div>
      <div className="text-xs text-gray-500 mt-1">{desc}</div>
    </div>
  );
}
