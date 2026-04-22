import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Shield,
  Loader2,
  RefreshCw,
  Upload,
  Image,
  CheckCircle,
  Activity,
  Gauge,
  Clock,
  ChevronDown,
  ChevronUp,
  Zap,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface DefenseStatus {
  protected_count: number;
  avg_psnr: number;
  avg_ssim: number;
  supported_models: number;
}

interface ProtectionRecord {
  id: string;
  filename: string;
  target_models: string[];
  psnr: number;
  ssim: number;
  perturbation_strength: string;
  l_inf_norm: number;
  status: 'protected' | 'pending' | 'failed';
  timestamp: string;
}

interface DefenseData {
  status: DefenseStatus;
  history: ProtectionRecord[];
}

const TARGET_MODELS = [
  { id: 'deepfacelab', label: 'DeepFaceLab' },
  { id: 'insightface', label: 'InsightFace' },
  { id: 'liveportrait', label: 'LivePortrait' },
  { id: 'faceswap', label: 'FaceSwap' },
  { id: 'ghost', label: 'Ghost' },
  { id: 'simswap', label: 'SimSwap' },
  { id: 'facefusion', label: 'FaceFusion' },
  { id: 'ensemble', label: 'Ensemble (전체)' },
];

const STRENGTH_OPTIONS = [
  { id: 'strict', label: 'Strict', desc: '최대 교란 (PSNR 낮음, 보호 강력)' },
  { id: 'standard', label: 'Standard', desc: '균형 잡힌 교란 (권장)' },
  { id: 'relaxed', label: 'Relaxed', desc: '최소 교란 (화질 유지 우선)' },
];

export default function ProactiveDefensePage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<DefenseData | null>(null);
  const [selectedModels, setSelectedModels] = useState<string[]>(['deepfacelab', 'insightface']);
  const [strength, setStrength] = useState('standard');
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [protectResult, setProtectResult] = useState<{ psnr: number; ssim: number; l_inf: number } | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/defense/status');
      setData(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '방어 시스템 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const toggleModel = (id: string) => {
    setSelectedModels((prev) =>
      prev.includes(id) ? prev.filter((m) => m !== id) : [...prev, id],
    );
  };

  const handleProtect = async (file: File) => {
    if (selectedModels.length === 0) {
      toast.error('대상 모델을 최소 1개 이상 선택하세요');
      return;
    }
    try {
      setUploading(true);
      setProtectResult(null);
      const formData = new FormData();
      formData.append('file', file);
      const modelsParam = selectedModels.join(',');
      const res = await api.post(
        `/defense/protect?target_models=${encodeURIComponent(modelsParam)}&method=mi_fgsm&constraint=${strength}`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000 },
      );
      setProtectResult(res.data);
      toast.success('교란 적용 완료');
      fetchData();
    } catch (err) {
      toast.error(getErrorMessage(err, '교란 적용 실패'));
    } finally {
      setUploading(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) handleProtect(file);
  };

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleProtect(file);
  }, [selectedModels, strength]);

  const statusBadge = (status: string) => {
    const colors: Record<string, string> = {
      protected: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
      pending: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
      failed: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
    };
    return (
      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', colors[status] ?? colors.pending)}>
        {status.toUpperCase()}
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

  const st = data?.status;

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <div className="flex items-center gap-3">
              <Shield className="w-7 h-7 text-emerald-500" />
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Proactive Defense</h1>
            </div>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 ml-10">
              사전 방어 교란 시스템 -- 이미지에 비인식 교란을 적용하여 딥페이크 생성을 방해
            </p>
          </div>
          <button onClick={fetchData} className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition">
            <RefreshCw className="w-4 h-4" /> 새로고침
          </button>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          {[
            { label: '보호된 이미지 수', value: st?.protected_count ?? 0, icon: Image, color: 'text-emerald-500' },
            { label: '평균 PSNR (dB)', value: `${(st?.avg_psnr ?? 0).toFixed(1)} dB`, icon: Activity, color: 'text-blue-500' },
            { label: '평균 SSIM', value: (st?.avg_ssim ?? 0).toFixed(4), icon: Gauge, color: 'text-purple-500' },
            { label: '지원 생성 모델 수', value: st?.supported_models ?? 0, icon: Zap, color: 'text-amber-500' },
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

        {/* Protection Controls */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">교란 적용</h2>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Upload Area */}
            <div>
              <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">이미지 업로드</h3>
              <div
                onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                onClick={() => fileInputRef.current?.click()}
                className={clsx(
                  'border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition',
                  dragOver ? 'border-emerald-500 bg-emerald-50 dark:bg-emerald-900/20' : 'border-gray-300 dark:border-gray-600 hover:border-emerald-400',
                )}
              >
                {uploading ? (
                  <Loader2 className="w-8 h-8 animate-spin text-emerald-500 mx-auto" />
                ) : (
                  <>
                    <Upload className="w-8 h-8 text-gray-400 mx-auto mb-2" />
                    <p className="text-sm text-gray-500 dark:text-gray-400">드래그 & 드롭 또는 클릭하여 업로드</p>
                    <p className="text-xs text-gray-400 mt-1">PNG, JPG, WEBP (최대 10MB)</p>
                  </>
                )}
                <input ref={fileInputRef} type="file" accept="image/*" onChange={handleFileChange} className="hidden" />
              </div>
            </div>

            {/* Target Models */}
            <div>
              <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">대상 모델 선택</h3>
              <div className="grid grid-cols-2 gap-2">
                {TARGET_MODELS.map((m) => (
                  <button
                    key={m.id}
                    onClick={() => toggleModel(m.id)}
                    className={clsx(
                      'px-3 py-2 rounded-lg text-sm font-medium transition border',
                      selectedModels.includes(m.id)
                        ? 'bg-emerald-100 dark:bg-emerald-900/30 border-emerald-500 text-emerald-700 dark:text-emerald-400'
                        : 'bg-gray-50 dark:bg-gray-700 border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-400 hover:border-emerald-300',
                    )}
                  >
                    {selectedModels.includes(m.id) && <CheckCircle className="w-3 h-3 inline mr-1" />}
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Strength */}
            <div>
              <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">교란 강도</h3>
              <div className="space-y-2">
                {STRENGTH_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    onClick={() => setStrength(opt.id)}
                    className={clsx(
                      'w-full px-4 py-3 rounded-lg text-left transition border',
                      strength === opt.id
                        ? 'bg-emerald-100 dark:bg-emerald-900/30 border-emerald-500'
                        : 'bg-gray-50 dark:bg-gray-700 border-gray-200 dark:border-gray-600 hover:border-emerald-300',
                    )}
                  >
                    <div className="text-sm font-semibold text-gray-900 dark:text-white">{opt.label}</div>
                    <div className="text-xs text-gray-500 dark:text-gray-400">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Result */}
          {protectResult && (
            <div className="mt-4 p-4 bg-emerald-50 dark:bg-emerald-900/20 rounded-lg border border-emerald-200 dark:border-emerald-800">
              <h3 className="text-sm font-semibold text-emerald-800 dark:text-emerald-300 mb-2 flex items-center gap-2">
                <CheckCircle className="w-4 h-4" /> 교란 적용 결과 — {(protectResult as any).status === 'protected' ? '성공' : '실패'}
              </h3>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-4 text-center">
                <div>
                  <div className="text-xs text-gray-500">PSNR</div>
                  <div className="text-lg font-bold text-gray-900 dark:text-white">{((protectResult as any).psnr_db ?? (protectResult as any).psnr ?? 0).toFixed(1)} dB</div>
                </div>
                <div>
                  <div className="text-xs text-gray-500">SSIM</div>
                  <div className="text-lg font-bold text-gray-900 dark:text-white">{((protectResult as any).ssim ?? 0).toFixed(4)}</div>
                </div>
                <div>
                  <div className="text-xs text-gray-500">예상 품질 저하</div>
                  <div className="text-lg font-bold text-red-600">{(((protectResult as any).avg_degradation ?? 0) * 100).toFixed(1)}%</div>
                </div>
                <div>
                  <div className="text-xs text-gray-500">얼굴 영역</div>
                  <div className="text-lg font-bold text-gray-900 dark:text-white">{(protectResult as any).face_regions_found ?? 0}개</div>
                </div>
                <div>
                  <div className="text-xs text-gray-500">비가시성</div>
                  <div className="text-lg font-bold text-gray-900 dark:text-white">
                    {(protectResult as any).visibility_constraint_met ? '✅ 충족' : '⚠️ 미충족'}
                  </div>
                </div>
              </div>
              {(protectResult as any).processing_time_ms && (
                <div className="text-xs text-gray-400 mt-2 flex items-center gap-1">
                  <Clock className="w-3 h-3" /> 처리 시간: {((protectResult as any).processing_time_ms / 1000).toFixed(1)}초
                  | 대상 모델: {((protectResult as any).target_models ?? []).join(', ')}
                  | 방법: {(protectResult as any).method ?? 'N/A'}
                </div>
              )}
            </div>
          )}
        </div>

        {/* History Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">보호 이력</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700">
                <tr>
                  {['파일명 / Video ID', '적용 모델', 'PSNR', 'SSIM', '교란 강도', '상태', '시간', ''].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                {(data?.history ?? []).map((r) => (
                  <React.Fragment key={r.id}>
                    <tr className="hover:bg-gray-50 dark:hover:bg-gray-750 transition cursor-pointer" onClick={() => setExpandedId(expandedId === r.id ? null : r.id)}>
                      <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-[180px] truncate">{r.filename}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {(r.target_models || []).map((m) => (
                            <span key={m} className="px-1.5 py-0.5 bg-gray-100 dark:bg-gray-700 text-xs rounded text-gray-600 dark:text-gray-400">{m}</span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{(r.psnr ?? 0).toFixed(1)} dB</td>
                      <td className="px-4 py-3 font-mono text-gray-600 dark:text-gray-400">{(r.ssim ?? 0).toFixed(4)}</td>
                      <td className="px-4 py-3 text-gray-600 dark:text-gray-400 capitalize">{r.perturbation_strength}</td>
                      <td className="px-4 py-3">{statusBadge(r.status)}</td>
                      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        {new Date(r.timestamp).toLocaleString()}
                      </td>
                      <td className="px-4 py-3">{expandedId === r.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}</td>
                    </tr>
                    {expandedId === r.id && (
                      <tr key={`${r.id}-expand`}>
                        <td colSpan={8} className="px-4 py-4 bg-gray-50 dark:bg-gray-750">
                          <div className="grid grid-cols-3 gap-4 text-center">
                            <div className="p-3 bg-white dark:bg-gray-800 rounded-lg">
                              <div className="text-xs text-gray-500 mb-1">PSNR (dB)</div>
                              <div className="text-2xl font-bold text-blue-600">{(r.psnr ?? 0).toFixed(2)}</div>
                              <div className="text-xs text-gray-400 mt-1">{r.psnr >= 40 ? '우수' : r.psnr >= 30 ? '양호' : '낮음'}</div>
                            </div>
                            <div className="p-3 bg-white dark:bg-gray-800 rounded-lg">
                              <div className="text-xs text-gray-500 mb-1">SSIM</div>
                              <div className="text-2xl font-bold text-purple-600">{(r.ssim ?? 0).toFixed(4)}</div>
                              <div className="text-xs text-gray-400 mt-1">{r.ssim >= 0.98 ? '우수' : r.ssim >= 0.95 ? '양호' : '낮음'}</div>
                            </div>
                            <div className="p-3 bg-white dark:bg-gray-800 rounded-lg">
                              <div className="text-xs text-gray-500 mb-1">L-inf Norm</div>
                              <div className="text-2xl font-bold text-amber-600">{(r.l_inf_norm ?? 0).toFixed(4)}</div>
                              <div className="text-xs text-gray-400 mt-1">교란 범위</div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
          {(data?.history ?? []).length === 0 && (
            <div className="text-center py-12 text-gray-500 dark:text-gray-400">보호 이력이 없습니다</div>
          )}
        </div>
      </div>
    </div>
  );
}
