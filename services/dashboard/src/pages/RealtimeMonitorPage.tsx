import { useState, useEffect, useRef } from 'react';
import {
  Radio,
  Loader2,
  Play,
  Square,
  Wifi,
  WifiOff,
  Activity,
  Clock,
  AlertTriangle,
  Bell,
  Gauge,
  MonitorPlay,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface StreamStatus {
  connected: boolean;
  stream_id: string | null;
  fps: number;
  latency_ms: number;
  uptime_sec: number;
}

interface DetectionPoint {
  timestamp: string;
  score: number;
  label: 'real' | 'fake' | 'uncertain';
}

interface AlertRecord {
  id: string;
  timestamp: string;
  severity: 'high' | 'medium' | 'low';
  message: string;
  score: number;
}

interface RealtimeData {
  status: StreamStatus;
  timeline: DetectionPoint[];
  alerts: AlertRecord[];
}

export default function RealtimeMonitorPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<RealtimeData | null>(null);
  const [streaming, setStreaming] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    fetchData();
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/realtime/status');
      setData(res.data);
      setStreaming(res.data.status?.connected ?? false);
    } catch (err) {
      toast.error(getErrorMessage(err, '실시간 모니터 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const startStream = async () => {
    try {
      await api.post('/realtime/start');
      setStreaming(true);
      toast.success('스트림 시작');
      intervalRef.current = setInterval(fetchData, 2000);
    } catch (err) {
      toast.error(getErrorMessage(err, '스트림 시작 실패'));
    }
  };

  const stopStream = async () => {
    try {
      await api.post('/realtime/stop');
      setStreaming(false);
      toast.success('스트림 중지');
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    } catch (err) {
      toast.error(getErrorMessage(err, '스트림 중지 실패'));
    }
  };

  const severityColor = (s: string) => {
    if (s === 'high') return 'text-red-500 bg-red-50 dark:bg-red-900/20';
    if (s === 'medium') return 'text-yellow-500 bg-yellow-50 dark:bg-yellow-900/20';
    return 'text-blue-500 bg-blue-50 dark:bg-blue-900/20';
  };

  const scoreBarColor = (score: number) => {
    if (score >= 0.7) return 'bg-red-500';
    if (score >= 0.4) return 'bg-yellow-500';
    return 'bg-green-500';
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
      </div>
    );
  }

  const status = data?.status;

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Radio className="w-7 h-7 text-rose-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Realtime Monitor</h1>
            {streaming && (
              <span className="flex items-center gap-1 px-2 py-0.5 bg-red-100 dark:bg-red-900/30 rounded-full text-xs text-red-600 dark:text-red-400 font-medium">
                <span className="w-2 h-2 bg-red-500 rounded-full animate-pulse" />
                LIVE
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <button
              onClick={startStream}
              disabled={streaming}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-lg transition font-medium',
                streaming
                  ? 'bg-gray-200 dark:bg-gray-700 text-gray-400 cursor-not-allowed'
                  : 'bg-green-600 text-white hover:bg-green-700'
              )}
            >
              <Play className="w-4 h-4" />
              시작
            </button>
            <button
              onClick={stopStream}
              disabled={!streaming}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-lg transition font-medium',
                !streaming
                  ? 'bg-gray-200 dark:bg-gray-700 text-gray-400 cursor-not-allowed'
                  : 'bg-red-600 text-white hover:bg-red-700'
              )}
            >
              <Square className="w-4 h-4" />
              중지
            </button>
          </div>
        </div>

        {/* Status Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            {status?.connected ? (
              <Wifi className="w-6 h-6 text-green-500" />
            ) : (
              <WifiOff className="w-6 h-6 text-gray-400" />
            )}
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">연결 상태</div>
              <div className={clsx('text-sm font-bold', status?.connected ? 'text-green-500' : 'text-gray-400')}>
                {status?.connected ? '연결됨' : '미연결'}
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <MonitorPlay className="w-6 h-6 text-blue-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">FPS</div>
              <div className="text-sm font-bold text-gray-900 dark:text-white">
                {status?.fps?.toFixed(1) ?? '-'}
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <Gauge className="w-6 h-6 text-orange-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">레이턴시</div>
              <div className="text-sm font-bold text-gray-900 dark:text-white">
                {status?.latency_ms != null ? `${status.latency_ms}ms` : '-'}
              </div>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
            <Clock className="w-6 h-6 text-purple-500" />
            <div>
              <div className="text-xs text-gray-500 dark:text-gray-400">업타임</div>
              <div className="text-sm font-bold text-gray-900 dark:text-white">
                {status?.uptime_sec != null ? `${Math.floor(status.uptime_sec / 60)}m ${status.uptime_sec % 60}s` : '-'}
              </div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Detection Timeline */}
          <div className="lg:col-span-2 bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
              <Activity className="w-5 h-5 text-blue-500" />
              탐지 스코어 타임라인
            </h2>
            <div className="space-y-1 max-h-[400px] overflow-y-auto">
              {data?.timeline?.length ? (
                data.timeline.map((p, i) => (
                  <div key={i} className="flex items-center gap-3">
                    <span className="text-xs text-gray-400 w-20 shrink-0">
                      {new Date(p.timestamp).toLocaleTimeString()}
                    </span>
                    <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-3">
                      <div
                        className={clsx('h-3 rounded-full transition-all', scoreBarColor(p.score))}
                        style={{ width: `${p.score * 100}%` }}
                      />
                    </div>
                    <span className="text-xs font-mono w-12 text-right text-gray-500">
                      {(p.score * 100).toFixed(0)}%
                    </span>
                  </div>
                ))
              ) : (
                <p className="text-gray-400 text-sm text-center py-8">타임라인 데이터 없음</p>
              )}
            </div>
          </div>

          {/* Alert History */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
              <Bell className="w-5 h-5 text-yellow-500" />
              경보 이력
            </h2>
            <div className="space-y-3 max-h-[400px] overflow-y-auto">
              {data?.alerts?.length ? (
                data.alerts.map((a) => (
                  <div
                    key={a.id}
                    className={clsx('p-3 rounded-lg border', severityColor(a.severity), 'border-current/10')}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <AlertTriangle className="w-4 h-4" />
                      <span className="text-xs font-bold uppercase">{a.severity}</span>
                      <span className="text-xs text-gray-500 dark:text-gray-400 ml-auto">
                        {new Date(a.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="text-sm text-gray-700 dark:text-gray-300">{a.message}</p>
                    <div className="text-xs text-gray-500 mt-1">Score: {(a.score * 100).toFixed(1)}%</div>
                  </div>
                ))
              ) : (
                <p className="text-gray-400 text-sm text-center py-8">경보 없음</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
