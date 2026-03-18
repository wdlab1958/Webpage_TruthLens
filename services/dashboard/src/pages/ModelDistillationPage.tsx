import { useState, useEffect } from 'react';
import {
  Cpu,
  Loader2,
  RefreshCw,
  Brain,
  GraduationCap,
  Rocket,
  Box,
  Play,
  CheckCircle,
  Circle,
  ArrowRight,
  Settings,
  Gauge,
  Timer,
  HardDrive,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface TeacherModel {
  name: string;
  accuracy: number;
  size_mb: number;
  latency_ms: number;
}

interface DistilledModel {
  id: string;
  name: string;
  precision: string;
  size_mb: number;
  latency_ms: number;
  accuracy: number;
  teacher: string;
  timestamp: string;
}

interface PipelineStage {
  name: string;
  status: 'completed' | 'running' | 'pending';
  progress: number;
}

interface DistillationStatus {
  teacher_count: number;
  student_count: number;
  tensorrt_count: number;
  onnx_count: number;
  teachers: TeacherModel[];
  distilled_models: DistilledModel[];
  pipeline: PipelineStage[];
  is_running: boolean;
}

const STUDENT_ARCHITECTURES = [
  { id: 'mobilenet_v3', label: 'MobileNet V3' },
  { id: 'efficientnet_b0', label: 'EfficientNet B0' },
  { id: 'shufflenet_v2', label: 'ShuffleNet V2' },
  { id: 'resnet18', label: 'ResNet-18' },
];

const PIPELINE_ICONS: Record<string, typeof Cpu> = {
  'Distill': GraduationCap,
  'ONNX': Box,
  'TensorRT': Rocket,
  'Quantize': Gauge,
};

export default function ModelDistillationPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<DistillationStatus | null>(null);
  const [temperature, setTemperature] = useState(4.0);
  const [alpha, setAlpha] = useState(0.7);
  const [epochs, setEpochs] = useState(50);
  const [studentArch, setStudentArch] = useState('mobilenet_v3');
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/distillation/status');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '증류 상태 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const handleStartDistillation = async () => {
    try {
      setStarting(true);
      await api.post('/distillation/start', {
        temperature,
        alpha,
        epochs,
        student_architecture: studentArch,
      });
      toast.success('증류 시작됨');
      fetchData();
    } catch (err) {
      toast.error(getErrorMessage(err, '증류 시작 실패'));
    } finally {
      setStarting(false);
    }
  };

  const stageStatusIcon = (status: string) => {
    if (status === 'completed') return <CheckCircle className="w-5 h-5 text-green-500" />;
    if (status === 'running') return <Loader2 className="w-5 h-5 animate-spin text-blue-500" />;
    return <Circle className="w-5 h-5 text-gray-400" />;
  };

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
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Cpu className="w-7 h-7 text-cyan-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Model Distillation</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              Teacher-Student 모델 증류 및 TensorRT/ONNX 최적화 파이프라인
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-cyan-600 text-white rounded-lg hover:bg-cyan-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          {[
            { label: 'Teacher 모델 수', value: data?.teacher_count ?? 0, icon: Brain, color: 'text-cyan-500' },
            { label: 'Student 모델 수', value: data?.student_count ?? 0, icon: GraduationCap, color: 'text-blue-500' },
            { label: 'TensorRT 모델 수', value: data?.tensorrt_count ?? 0, icon: Rocket, color: 'text-orange-500' },
            { label: 'ONNX 모델 수', value: data?.onnx_count ?? 0, icon: Box, color: 'text-purple-500' },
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

        {/* Teacher Models */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
            <Brain className="w-5 h-5 text-cyan-500" /> Teacher 모델 목록
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(data?.teachers ?? []).map((t) => (
              <div key={t.name} className="p-4 rounded-lg border border-gray-200 dark:border-gray-600 bg-gray-50 dark:bg-gray-700">
                <div className="text-sm font-bold text-gray-900 dark:text-white mb-3">{t.name}</div>
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div>
                    <div className="text-xs text-gray-500">Accuracy</div>
                    <div className="text-sm font-bold text-green-600">{(t.accuracy * 100).toFixed(1)}%</div>
                  </div>
                  <div>
                    <div className="text-xs text-gray-500">Size</div>
                    <div className="text-sm font-bold text-gray-700 dark:text-gray-300">{t.size_mb} MB</div>
                  </div>
                  <div>
                    <div className="text-xs text-gray-500">Latency</div>
                    <div className="text-sm font-bold text-amber-600">{t.latency_ms} ms</div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Pipeline Stages */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">증류 파이프라인</h2>
          <div className="flex items-center justify-between">
            {(data?.pipeline ?? []).map((stage, i) => {
              const Icon = PIPELINE_ICONS[stage.name] ?? Cpu;
              return (
                <div key={stage.name} className="flex items-center flex-1">
                  <div className="flex flex-col items-center flex-1">
                    <div className={clsx(
                      'w-14 h-14 rounded-full flex items-center justify-center border-2 transition',
                      stage.status === 'completed' ? 'border-green-500 bg-green-50 dark:bg-green-900/20' :
                      stage.status === 'running' ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/20' :
                      'border-gray-300 dark:border-gray-600 bg-gray-50 dark:bg-gray-700',
                    )}>
                      {stage.status === 'running' ? (
                        <Loader2 className="w-6 h-6 animate-spin text-blue-500" />
                      ) : (
                        <Icon className={clsx('w-6 h-6', stage.status === 'completed' ? 'text-green-500' : 'text-gray-400')} />
                      )}
                    </div>
                    <div className="text-xs font-medium text-gray-700 dark:text-gray-300 mt-2">{stage.name}</div>
                    {stage.status === 'running' && (
                      <div className="w-full max-w-[80px] bg-gray-200 dark:bg-gray-600 rounded-full h-1.5 mt-1">
                        <div className="h-1.5 rounded-full bg-blue-500 transition-all" style={{ width: `${stage.progress}%` }} />
                      </div>
                    )}
                    <div className="mt-0.5">{stageStatusIcon(stage.status)}</div>
                  </div>
                  {i < (data?.pipeline?.length ?? 0) - 1 && (
                    <ArrowRight className="w-5 h-5 text-gray-400 flex-shrink-0 mx-2" />
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Distillation Settings */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
            <Settings className="w-5 h-5 text-gray-500" /> 증류 설정
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Temperature */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Temperature</label>
              <input
                type="number"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value) || 1)}
                min={1} max={20} step={0.5}
                className="w-full px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-cyan-500 focus:outline-none"
              />
              <p className="text-xs text-gray-400 mt-1">소프트 타겟 온도 (1-20)</p>
            </div>
            {/* Alpha */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Alpha (KD Loss Weight)</label>
              <input
                type="number"
                value={alpha}
                onChange={(e) => setAlpha(parseFloat(e.target.value) || 0.5)}
                min={0} max={1} step={0.05}
                className="w-full px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-cyan-500 focus:outline-none"
              />
              <p className="text-xs text-gray-400 mt-1">증류 손실 가중치 (0-1)</p>
            </div>
            {/* Epochs */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Epochs</label>
              <input
                type="number"
                value={epochs}
                onChange={(e) => setEpochs(parseInt(e.target.value) || 10)}
                min={1} max={500}
                className="w-full px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-cyan-500 focus:outline-none"
              />
              <p className="text-xs text-gray-400 mt-1">학습 에폭 수</p>
            </div>
            {/* Student Architecture */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Student Architecture</label>
              <select
                value={studentArch}
                onChange={(e) => setStudentArch(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-cyan-500 focus:outline-none"
              >
                {STUDENT_ARCHITECTURES.map((a) => (
                  <option key={a.id} value={a.id}>{a.label}</option>
                ))}
              </select>
              <p className="text-xs text-gray-400 mt-1">경량 학생 모델 구조</p>
            </div>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <button
              onClick={handleStartDistillation}
              disabled={starting || data?.is_running}
              className={clsx(
                'flex items-center gap-2 px-6 py-2.5 rounded-lg font-medium transition',
                starting || data?.is_running
                  ? 'bg-gray-300 dark:bg-gray-600 text-gray-500 cursor-not-allowed'
                  : 'bg-cyan-600 text-white hover:bg-cyan-700',
              )}
            >
              {starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              {data?.is_running ? '증류 진행 중...' : '증류 시작'}
            </button>
            {data?.is_running && (
              <span className="text-sm text-blue-500 animate-pulse">파이프라인 실행 중</span>
            )}
          </div>
        </div>

        {/* Distilled Models Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">증류된 모델 목록</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700">
                <tr>
                  {['모델명', 'Teacher', 'Precision', 'Size (MB)', 'Latency (ms)', 'Accuracy', '생성일'].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                {(data?.distilled_models ?? []).map((m) => (
                  <tr key={m.id} className="hover:bg-gray-50 dark:hover:bg-gray-750 transition">
                    <td className="px-4 py-3 font-medium text-gray-900 dark:text-white">{m.name}</td>
                    <td className="px-4 py-3 text-gray-600 dark:text-gray-400">{m.teacher}</td>
                    <td className="px-4 py-3">
                      <span className={clsx(
                        'px-2 py-0.5 rounded-full text-xs font-medium',
                        m.precision === 'FP16' ? 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400' :
                        m.precision === 'INT8' ? 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400' :
                        'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-400',
                      )}>
                        {m.precision}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400 flex items-center gap-1">
                      <HardDrive className="w-3 h-3" /> {m.size_mb.toFixed(1)}
                    </td>
                    <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400 flex items-center gap-1">
                      <Timer className="w-3 h-3" /> {m.latency_ms.toFixed(1)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="w-16 bg-gray-200 dark:bg-gray-600 rounded-full h-2">
                          <div className="h-2 rounded-full bg-green-500" style={{ width: `${m.accuracy * 100}%` }} />
                        </div>
                        <span className="font-mono text-gray-700 dark:text-gray-300">{(m.accuracy * 100).toFixed(1)}%</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400">{new Date(m.timestamp).toLocaleDateString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {(data?.distilled_models ?? []).length === 0 && (
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">증류된 모델이 없습니다</div>
          )}
        </div>
      </div>
    </div>
  );
}
