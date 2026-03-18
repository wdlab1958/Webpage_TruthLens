import { useState, useEffect } from 'react';
import {
  FileText,
  Loader2,
  RefreshCw,
  Download,
  CheckCircle,
  XCircle,
  Shield,
  Eye,
  Clock,
  FileCheck,
  AlertTriangle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

interface ReportTemplate {
  id: string;
  name: string;
  description: string;
  sections: string[];
}

interface HashChainStatus {
  verified: boolean;
  chain_length: number;
  last_hash: string;
  tamper_detected: boolean;
}

interface ReportPreview {
  analysis_id: string;
  filename: string;
  created_at: string;
  overall_verdict: string;
  overall_score: number;
  sections_available: string[];
}

interface ForensicReportData {
  templates: ReportTemplate[];
  recent_analyses: ReportPreview[];
  hash_chain: HashChainStatus;
}

export default function ForensicReportPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<ForensicReportData | null>(null);
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null);
  const [selectedAnalysis, setSelectedAnalysis] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/forensic-report/data');
      setData(res.data);
      if (res.data.templates?.length > 0) {
        setSelectedTemplate(res.data.templates[0].id);
      }
    } catch (err) {
      toast.error(getErrorMessage(err, '보고서 데이터 로드 실패'));
    } finally {
      setLoading(false);
    }
  };

  const exportPDF = async () => {
    if (!selectedTemplate || !selectedAnalysis) {
      toast.error('템플릿과 분석 결과를 모두 선택하세요');
      return;
    }
    try {
      setExporting(true);
      const res = await api.post(
        '/forensic-report/export',
        { template_id: selectedTemplate, analysis_id: selectedAnalysis },
        { responseType: 'blob' }
      );
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.download = `forensic_report_${selectedAnalysis}.pdf`;
      link.click();
      window.URL.revokeObjectURL(url);
      toast.success('PDF 내보내기 완료');
    } catch (err) {
      toast.error(getErrorMessage(err, 'PDF 내보내기 실패'));
    } finally {
      setExporting(false);
    }
  };

  const activeTemplate = data?.templates?.find((t) => t.id === selectedTemplate);
  const activeAnalysis = data?.recent_analyses?.find((a) => a.analysis_id === selectedAnalysis);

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
            <FileText className="w-7 h-7 text-emerald-500" />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Forensic Report Builder</h1>
          </div>
          <button
            onClick={fetchData}
            className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition"
          >
            <RefreshCw className="w-4 h-4" />
            새로고침
          </button>
        </div>

        {/* Hash Chain Status */}
        <div className={clsx(
          'rounded-xl shadow p-4 mb-6 flex items-center gap-4',
          data?.hash_chain?.tamper_detected
            ? 'bg-red-50 dark:bg-red-900/20 border border-red-300 dark:border-red-700'
            : 'bg-green-50 dark:bg-green-900/20 border border-green-300 dark:border-green-700'
        )}>
          {data?.hash_chain?.tamper_detected ? (
            <XCircle className="w-6 h-6 text-red-500 shrink-0" />
          ) : (
            <Shield className="w-6 h-6 text-green-500 shrink-0" />
          )}
          <div className="flex-1">
            <div className="font-medium text-gray-900 dark:text-white">
              해시 체인 무결성: {data?.hash_chain?.tamper_detected ? '위변조 감지' : '정상'}
            </div>
            <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              체인 길이: {data?.hash_chain?.chain_length ?? 0} | 최종 해시: {data?.hash_chain?.last_hash?.slice(0, 16) ?? '-'}...
            </div>
          </div>
          <div className={clsx(
            'px-3 py-1 rounded-full text-xs font-medium',
            data?.hash_chain?.verified
              ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
              : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
          )}>
            {data?.hash_chain?.verified ? '검증 완료' : '미검증'}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Template Selection */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
              <FileCheck className="w-5 h-5 text-blue-500" />
              보고서 템플릿
            </h2>
            <div className="space-y-3">
              {data?.templates?.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setSelectedTemplate(t.id)}
                  className={clsx(
                    'w-full text-left p-3 rounded-lg border transition',
                    selectedTemplate === t.id
                      ? 'border-emerald-500 bg-emerald-50 dark:bg-emerald-900/20'
                      : 'border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700'
                  )}
                >
                  <div className="font-medium text-gray-900 dark:text-white text-sm">{t.name}</div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">{t.description}</div>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {(t.sections || []).map((s) => (
                      <span
                        key={s}
                        className="px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-700 text-xs text-gray-600 dark:text-gray-400"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </button>
              )) ?? <p className="text-gray-400 text-sm">템플릿 없음</p>}
            </div>
          </div>

          {/* Analysis Selection */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
              <Clock className="w-5 h-5 text-purple-500" />
              분석 결과 선택
            </h2>
            <div className="space-y-2 max-h-[400px] overflow-y-auto">
              {data?.recent_analyses?.map((a) => (
                <button
                  key={a.analysis_id}
                  onClick={() => setSelectedAnalysis(a.analysis_id)}
                  className={clsx(
                    'w-full text-left p-3 rounded-lg border transition',
                    selectedAnalysis === a.analysis_id
                      ? 'border-emerald-500 bg-emerald-50 dark:bg-emerald-900/20'
                      : 'border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700'
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-gray-900 dark:text-white truncate">
                      {a.filename}
                    </span>
                    <span className={clsx(
                      'text-xs font-medium px-2 py-0.5 rounded-full',
                      a.overall_verdict === 'fake'
                        ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
                        : 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                    )}>
                      {a.overall_verdict}
                    </span>
                  </div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                    {new Date(a.created_at).toLocaleString()} | Score: {(a.overall_score * 100).toFixed(1)}%
                  </div>
                </button>
              )) ?? <p className="text-gray-400 text-sm">분석 결과 없음</p>}
            </div>
          </div>

          {/* Preview & Export */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-6">
            <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
              <Eye className="w-5 h-5 text-orange-500" />
              보고서 미리보기
            </h2>
            {activeTemplate && activeAnalysis ? (
              <div className="space-y-4">
                <div className="p-4 rounded-lg bg-gray-50 dark:bg-gray-700">
                  <div className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                    {activeTemplate.name}
                  </div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                    대상: {activeAnalysis.filename}
                  </div>
                  <div className="space-y-2">
                    {(activeTemplate.sections || []).map((sec) => {
                      const available = activeAnalysis.sections_available.includes(sec);
                      return (
                        <div key={sec} className="flex items-center gap-2 text-sm">
                          {available ? (
                            <CheckCircle className="w-4 h-4 text-green-500" />
                          ) : (
                            <AlertTriangle className="w-4 h-4 text-yellow-500" />
                          )}
                          <span className={clsx(
                            available ? 'text-gray-700 dark:text-gray-300' : 'text-gray-400'
                          )}>
                            {sec}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
                <button
                  onClick={exportPDF}
                  disabled={exporting}
                  className="w-full flex items-center justify-center gap-2 px-4 py-3 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition font-medium disabled:opacity-50"
                >
                  {exporting ? (
                    <Loader2 className="w-5 h-5 animate-spin" />
                  ) : (
                    <Download className="w-5 h-5" />
                  )}
                  PDF 내보내기
                </button>
              </div>
            ) : (
              <div className="text-center py-12 text-gray-400 text-sm">
                템플릿과 분석 결과를 선택하면 미리보기가 표시됩니다
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
