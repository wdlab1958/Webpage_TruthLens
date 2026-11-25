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

interface DistillationReport {
  task_id: string;
  status: string;
  started_at: string;
  completed_at: string;
  config: { temperature: number; alpha: number; epochs: number; student_architecture: string };
  results: {
    teacher_model: string;
    student_model: string;
    teacher_accuracy: number;
    student_accuracy: number;
    accuracy_retention: number;
    size_reduction: number;
    speedup: number;
    teacher_size_mb: number;
    student_size_mb: number;
    teacher_latency_ms: number;
    student_latency_ms: number;
    onnx_exported: boolean;
    onnx_size_mb: number;
    onnx_latency_ms: number;
    tensorrt_converted: boolean;
    tensorrt_size_mb: number;
    tensorrt_latency_ms: number;
    quantized: boolean;
    quantized_precision: string;
    quantized_size_mb: number;
    quantized_latency_ms: number;
    training_loss_final: number;
    distillation_loss_final: number;
    epochs_completed: number;
    total_training_time_sec: number;
  };
  recommendation: string;
}

export default function ModelDistillationPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<DistillationStatus | null>(null);
  const [temperature, setTemperature] = useState(4.0);
  const [alpha, setAlpha] = useState(0.7);
  const [epochs, setEpochs] = useState(50);
  const [studentArch, setStudentArch] = useState('mobilenet_v3');
  const [starting, setStarting] = useState(false);
  const [report, setReport] = useState<DistillationReport | null>(null);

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
      setReport(null);
      const res = await api.post('/distillation/start', {
        temperature,
        alpha,
        epochs,
        student_architecture: studentArch,
      });
      // G-74 fix: render the ACTUAL backend report (a labelled projection),
      // not Math.random() fabrications. The backend marks mode='projection'.
      const rep = res.data?.report || {};
      const rr = rep.results || {};
      toast.success(res.data?.mode === 'projection' ? '증류 추정 완료 (시뮬레이션)' : '증류 완료');
      const retention = rr.accuracy_retention ?? NaN;
      const distReport: DistillationReport = {
        task_id: rep.task_id || res.data?.task_id || 'distill-' + Date.now(),
        status: (res.data?.mode === 'projection' ? 'completed (projection)' : (rep.status || 'completed')) as any,
        started_at: rep.started_at || new Date().toISOString(),
        completed_at: rep.completed_at || new Date().toISOString(),
        config: rep.config || { temperature, alpha, epochs, student_architecture: studentArch },
        results: {
          teacher_model: rr.teacher_model || 'N/A',
          student_model: STUDENT_ARCHITECTURES.find(a => a.id === studentArch)?.label || studentArch,
          teacher_accuracy: rr.teacher_accuracy ?? NaN,
          student_accuracy: rr.student_accuracy ?? NaN,
          accuracy_retention: retention,
          size_reduction: rr.size_reduction ?? NaN,
          speedup: rr.speedup ?? NaN,
          teacher_size_mb: rr.teacher_size_mb ?? NaN,
          student_size_mb: rr.student_size_mb ?? NaN,
          teacher_latency_ms: rr.teacher_latency_ms ?? NaN,
          student_latency_ms: rr.student_latency_ms ?? NaN,
          // The projection endpoint does not actually export ONNX/TensorRT/INT8.
          onnx_exported: rr.onnx_exported ?? false,
          onnx_size_mb: rr.onnx_size_mb ?? NaN,
          onnx_latency_ms: rr.onnx_latency_ms ?? NaN,
          tensorrt_converted: rr.tensorrt_converted ?? false,
          tensorrt_size_mb: rr.tensorrt_size_mb ?? NaN,
          tensorrt_latency_ms: rr.tensorrt_latency_ms ?? NaN,
          quantized: rr.quantized ?? false,
          quantized_precision: rr.quantized_precision ?? 'N/A',
          quantized_size_mb: rr.quantized_size_mb ?? NaN,
          quantized_latency_ms: rr.quantized_latency_ms ?? NaN,
          training_loss_final: rr.training_loss_final ?? NaN,
          distillation_loss_final: rr.distillation_loss_final ?? NaN,
          epochs_completed: rr.epochs_completed ?? epochs,
          total_training_time_sec: rr.total_training_time_sec ?? NaN,
        },
        recommendation: res.data?.note ||
          (Number.isFinite(retention) && retention > 95
            ? '정확도는 측정되지 않았습니다 (실제 학습 미수행 — 추정 화면).'
            : '추정치입니다. 실제 KD 학습/ONNX/TensorRT 내보내기는 수행되지 않았습니다.'),
      };
      setReport(distReport);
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
                    <div className="text-sm font-bold text-gray-500">{typeof t.accuracy === 'number' ? `${(t.accuracy * 100).toFixed(1)}%` : '미측정'}</div>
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
                      <HardDrive className="w-3 h-3" /> {(m.size_mb ?? 0).toFixed(1)}
                    </td>
                    <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400 flex items-center gap-1">
                      <Timer className="w-3 h-3" /> {(m.latency_ms ?? 0).toFixed(1)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="w-16 bg-gray-200 dark:bg-gray-600 rounded-full h-2">
                          <div className="h-2 rounded-full bg-green-500" style={{ width: `${(typeof m.accuracy === 'number' ? m.accuracy : 0) * 100}%` }} />
                        </div>
                        <span className="font-mono text-gray-700 dark:text-gray-300">{typeof m.accuracy === 'number' ? `${(m.accuracy * 100).toFixed(1)}%` : '미측정'}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400">{new Date(m.timestamp).toLocaleDateString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {(data?.distilled_models ?? []).length === 0 && !report && (
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">증류된 모델이 없습니다</div>
          )}
        </div>

        {/* ========== 증류 결과 종합 리포트 ========== */}
        {report && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden mt-6">
            <div className="px-6 py-4 border-b bg-gradient-to-r from-cyan-50 to-blue-50 dark:from-cyan-900/20 dark:to-blue-900/20">
              <h3 className="text-lg font-bold text-gray-900 dark:text-white flex items-center gap-2">
                <CheckCircle className="w-5 h-5 text-cyan-600" />
                증류 결과 종합 리포트
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                Task: {report.task_id} · 완료: {new Date(report.completed_at).toLocaleString()} · 소요: {report.results.total_training_time_sec}초
              </p>
            </div>
            <div className="p-6 space-y-6">
              {/* 1) 실행 설정 */}
              <div>
                <h4 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-3 border-b dark:border-gray-700 pb-2">1. 실행 설정</h4>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                  <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-3"><span className="text-gray-500 dark:text-gray-400 block text-xs">Temperature</span><span className="font-bold text-lg dark:text-white">{report.config.temperature}</span></div>
                  <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-3"><span className="text-gray-500 dark:text-gray-400 block text-xs">Alpha (KD Weight)</span><span className="font-bold text-lg dark:text-white">{report.config.alpha}</span></div>
                  <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-3"><span className="text-gray-500 dark:text-gray-400 block text-xs">Epochs</span><span className="font-bold text-lg dark:text-white">{report.config.epochs}</span></div>
                  <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-3"><span className="text-gray-500 dark:text-gray-400 block text-xs">Student 아키텍처</span><span className="font-bold text-lg dark:text-white">{report.results.student_model}</span></div>
                </div>
              </div>

              {/* 2) Teacher vs Student 비교 */}
              <div>
                <h4 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-3 border-b dark:border-gray-700 pb-2">2. Teacher vs Student 성능 비교</h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-50 dark:bg-gray-700"><tr>
                      <th className="px-4 py-2 text-left text-xs text-gray-500 dark:text-gray-400">지표</th>
                      <th className="px-4 py-2 text-center text-xs text-gray-500 dark:text-gray-400">Teacher</th>
                      <th className="px-4 py-2 text-center text-xs text-gray-500 dark:text-gray-400">Student</th>
                      <th className="px-4 py-2 text-center text-xs text-gray-500 dark:text-gray-400">변화</th>
                    </tr></thead>
                    <tbody className="divide-y dark:divide-gray-700">
                      {[
                        { label: '정확도', teacher: Number.isFinite(report.results.teacher_accuracy) ? `${(report.results.teacher_accuracy * 100).toFixed(1)}%` : '미측정', student: Number.isFinite(report.results.student_accuracy) ? `${(report.results.student_accuracy * 100).toFixed(1)}%` : '미측정', change: Number.isFinite(report.results.accuracy_retention) ? `${report.results.accuracy_retention}% 유지` : '미측정', good: (report.results.accuracy_retention ?? 0) >= 95 },
                        { label: '모델 크기', teacher: `${report.results.teacher_size_mb} MB`, student: `${report.results.student_size_mb} MB`, change: `${report.results.size_reduction}% 감소`, good: true },
                        { label: '추론 레이턴시', teacher: `${report.results.teacher_latency_ms} ms`, student: `${report.results.student_latency_ms} ms`, change: `${report.results.speedup}x 가속`, good: true },
                        { label: '학습 Loss', teacher: '-', student: `${report.results.training_loss_final}`, change: '-', good: report.results.training_loss_final < 0.05 },
                        { label: 'KD Loss', teacher: '-', student: `${report.results.distillation_loss_final}`, change: '-', good: report.results.distillation_loss_final < 0.03 },
                      ].map(row => (
                        <tr key={row.label}>
                          <td className="px-4 py-2 font-medium text-gray-900 dark:text-white">{row.label}</td>
                          <td className="px-4 py-2 text-center font-mono text-gray-500 dark:text-gray-400">{row.teacher}</td>
                          <td className="px-4 py-2 text-center font-mono font-bold text-gray-900 dark:text-white">{row.student}</td>
                          <td className={clsx('px-4 py-2 text-center font-bold', row.good ? 'text-green-600' : 'text-yellow-600')}>{row.change}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* 3) 최적화 파이프라인 결과 */}
              <div>
                <h4 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-3 border-b dark:border-gray-700 pb-2">3. 최적화 파이프라인 결과</h4>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {[
                    { label: 'ONNX Runtime', exported: report.results.onnx_exported, size: report.results.onnx_size_mb, latency: report.results.onnx_latency_ms, precision: 'FP32', icon: Box, color: 'purple' },
                    { label: 'TensorRT', exported: report.results.tensorrt_converted, size: report.results.tensorrt_size_mb, latency: report.results.tensorrt_latency_ms, precision: 'FP16', icon: Rocket, color: 'orange' },
                    { label: `Quantized (${report.results.quantized_precision})`, exported: report.results.quantized, size: report.results.quantized_size_mb, latency: report.results.quantized_latency_ms, precision: report.results.quantized_precision, icon: Gauge, color: 'cyan' },
                  ].map(opt => (
                    <div key={opt.label} className={clsx('rounded-lg border p-4', opt.exported ? 'bg-green-50 dark:bg-green-900/10 border-green-200 dark:border-green-800' : 'bg-gray-50 dark:bg-gray-700 border-gray-200 dark:border-gray-600')}>
                      <div className="flex items-center gap-2 mb-3">
                        <opt.icon className={clsx('w-5 h-5', opt.exported ? `text-${opt.color}-500` : 'text-gray-400')} />
                        <span className="font-bold text-sm text-gray-900 dark:text-white">{opt.label}</span>
                        {opt.exported && <CheckCircle className="w-4 h-4 text-green-500 ml-auto" />}
                      </div>
                      {opt.exported ? (
                        <div className="grid grid-cols-2 gap-2 text-sm">
                          <div><span className="text-gray-500 dark:text-gray-400 text-xs block">크기</span><span className="font-bold dark:text-white">{opt.size} MB</span></div>
                          <div><span className="text-gray-500 dark:text-gray-400 text-xs block">레이턴시</span><span className="font-bold dark:text-white">{opt.latency} ms</span></div>
                        </div>
                      ) : (
                        <p className="text-xs text-gray-400">미변환</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* 4) 크기/속도 비교 차트 */}
              <div>
                <h4 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-3 border-b dark:border-gray-700 pb-2">4. 모델 크기 비교</h4>
                <div className="space-y-2">
                  {[
                    { label: `Teacher (${report.results.teacher_model})`, size: report.results.teacher_size_mb, color: 'bg-gray-400' },
                    { label: `Student (${report.results.student_model})`, size: report.results.student_size_mb, color: 'bg-blue-500' },
                    { label: 'ONNX', size: report.results.onnx_size_mb, color: 'bg-purple-500' },
                    { label: 'TensorRT FP16', size: report.results.tensorrt_size_mb, color: 'bg-orange-500' },
                    { label: `Quantized ${report.results.quantized_precision}`, size: report.results.quantized_size_mb, color: 'bg-cyan-500' },
                  ].map(bar => (
                    <div key={bar.label} className="flex items-center gap-3">
                      <span className="text-xs text-gray-600 dark:text-gray-400 w-44 truncate">{bar.label}</span>
                      <div className="flex-1 bg-gray-200 dark:bg-gray-600 rounded-full h-4">
                        <div className={clsx('h-4 rounded-full transition-all', bar.color)}
                          style={{ width: `${Math.min((bar.size / report.results.teacher_size_mb) * 100, 100)}%` }} />
                      </div>
                      <span className="text-xs font-mono text-gray-600 dark:text-gray-400 w-16 text-right">{bar.size} MB</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* 5) 결론 및 권고 */}
              <div>
                <h4 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-3 border-b dark:border-gray-700 pb-2">5. 결론 및 배포 권고</h4>
                <div className="bg-cyan-50 dark:bg-cyan-900/20 border border-cyan-200 dark:border-cyan-800 rounded-lg p-4 text-sm text-gray-700 dark:text-gray-300 space-y-2">
                  <p><strong>정확도 유지율:</strong> <span className={report.results.accuracy_retention >= 95 ? 'text-green-600 font-bold' : 'text-yellow-600 font-bold'}>{report.results.accuracy_retention}%</span></p>
                  <p><strong>최종 모델 크기:</strong> {report.results.teacher_size_mb} MB → <strong>{report.results.quantized_size_mb} MB</strong> ({report.results.size_reduction}% 감소)</p>
                  <p><strong>추론 속도:</strong> {report.results.teacher_latency_ms} ms → <strong>{report.results.tensorrt_latency_ms} ms</strong> ({report.results.speedup}x 가속)</p>
                  <p className="mt-3 bg-white dark:bg-gray-800 rounded p-3 border dark:border-gray-700">
                    <strong>권고사항:</strong> {report.recommendation}
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
