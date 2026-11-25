import { useQuery } from '@tanstack/react-query';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { Shield, Activity, Clock, AlertTriangle, RefreshCw } from 'lucide-react';
import { usageApi } from '../services/api';
import { useT } from '../i18n';
import api from '../services/api';

const REFRESH_INTERVAL = 10_000; // 10 seconds
const COLORS = ['#22c55e', '#ef4444', '#f59e0b'];

export default function BIPage() {
  const t = useT();

  const { data: usageData, dataUpdatedAt: usageUpdatedAt } = useQuery({
    queryKey: ['usage-stats'],
    queryFn: () => usageApi.getStats(),
    refetchInterval: REFRESH_INTERVAL,
  });

  const { data: analyticsData, dataUpdatedAt: analyticsUpdatedAt } = useQuery({
    queryKey: ['analytics'],
    queryFn: () => api.get('/detect/analytics'),
    refetchInterval: REFRESH_INTERVAL,
  });

  const lastUpdated = Math.max(usageUpdatedAt || 0, analyticsUpdatedAt || 0);

  const stats = usageData?.data;
  const analytics = analyticsData?.data;

  const verdictData = analytics?.verdict_distribution
    ? Object.entries(analytics.verdict_distribution).map(([name, value]) => ({
        name,
        value: value as number,
      }))
    : [];

  const dailyData = stats?.byDay
    ? Object.entries(stats.byDay)
        .sort(([a], [b]) => a.localeCompare(b))
        .slice(-30)
        .map(([date, count]) => ({ date: date.slice(5), count }))
    : [];

  const performanceData = analytics?.model_performance || [];

  const formatTime = (ms: number) => {
    if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
    return `${ms}ms`;
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold text-gray-900">{t('bi.title')}</h2>
        {lastUpdated > 0 && (
          <div className="flex items-center gap-2 text-xs text-gray-400">
            <RefreshCw className="w-3 h-3 animate-spin" style={{ animationDuration: '3s' }} />
            <span>{new Date(lastUpdated).toLocaleTimeString()} updated</span>
          </div>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-4 gap-4">
        <KPICard
          icon={Shield}
          label={t('bi.totalAnalyses')}
          value={stats?.totalRequests?.toLocaleString() || '0'}
          color="text-primary-600"
        />
        <KPICard
          icon={AlertTriangle}
          label={t('bi.fakesDetected')}
          value={analytics?.verdict_distribution?.FAKE?.toLocaleString() || '0'}
          color="text-danger-500"
        />
        <KPICard
          icon={Clock}
          label={t('bi.avgResponse')}
          value={stats?.avgResponseTimeMs ? formatTime(stats.avgResponseTimeMs) : '0ms'}
          color="text-warning-500"
        />
        <KPICard
          icon={Activity}
          label={t('bi.accuracy')}
          value={typeof analytics?.accuracy === 'number'
            ? `${(analytics.accuracy * 100).toFixed(1)}%`
            : t('scope.accuracyUnverified')}
          color="text-success-500"
        />
      </div>

      <div className="grid grid-cols-2 gap-6">
        {/* Daily Usage */}
        <div className="bg-white rounded-xl p-6 shadow-sm">
          <h3 className="text-lg font-semibold mb-4">{t('bi.dailyRequests')}</h3>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={dailyData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Verdict Distribution */}
        <div className="bg-white rounded-xl p-6 shadow-sm">
          <h3 className="text-lg font-semibold mb-4">{t('bi.verdictDist')}</h3>
          <ResponsiveContainer width="100%" height={250}>
            <PieChart>
              <Pie
                data={verdictData}
                cx="50%"
                cy="50%"
                outerRadius={90}
                dataKey="value"
                label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
              >
                {verdictData.map((_, i) => (
                  <Cell key={i} fill={COLORS[i % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>

        {/* Model Performance Trend */}
        <div className="bg-white rounded-xl p-6 shadow-sm col-span-2">
          <h3 className="text-lg font-semibold mb-4">{t('bi.performance')}</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={performanceData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 1]} />
              <Tooltip />
              <Legend />
              {/* Operational statistics of the pipeline's own output — NOT accuracy (2026-11-26). */}
              <Line type="monotone" dataKey="mean_confidence" name={t('scope.meanConfidence')} stroke="#22c55e" strokeWidth={2} />
              <Line type="monotone" dataKey="decided_rate" name={t('scope.decidedRate')} stroke="#3b82f6" strokeWidth={2} />
              <Line type="monotone" dataKey="abstention_rate" name={t('scope.abstentionRate')} stroke="#f59e0b" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

function KPICard({
  icon: Icon,
  label,
  value,
  color,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  color: string;
}) {
  return (
    <div className="bg-white rounded-xl p-6 shadow-sm">
      <div className="flex items-center gap-3 mb-2">
        <Icon className={`w-5 h-5 ${color}`} />
        <span className="text-sm text-gray-500">{label}</span>
      </div>
      <p className="text-2xl font-bold text-gray-900">{value}</p>
    </div>
  );
}
