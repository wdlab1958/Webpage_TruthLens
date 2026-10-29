import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Download,
  Loader2,
} from 'lucide-react';
import {
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
} from 'recharts';
import { detectApi, reportApi } from '../services/api';
import { useT } from '../i18n';
import { useTaskWebSocket } from '../hooks/useWebSocket';
import toast from 'react-hot-toast';

interface AnalysisResult {
  status: string;
  verdict?: string;
  verdict_v2?: string;
  p_fake?: number;
  uncertainty?: number;
  insufficient_evidence?: boolean;
  human_review_required?: boolean;
  review_reason?: string;
  cache_hit?: boolean;
  confidence?: number;
  modality_scores?: Record<string, number>;
  evidence_chain?: Array<{ modality: string; finding: string; score: number }>;
  explanation?: string;
  processing_time_ms?: number;
  progress?: { step: string; progress: number };
}

export default function ResultsPage() {
  const t = useT();
  const { jobId } = useParams<{ jobId: string }>();
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [wsActive, setWsActive] = useState(false);
  const [downloading, setDownloading] = useState<'pdf' | 'xlsx' | null>(null);

  // WebSocket real-time updates (primary)
  const onProgress = useCallback((progress: number, step: string) => {
    setResult((prev) => ({
      ...(prev || { status: 'PROCESSING' }),
      status: 'PROCESSING',
      progress: { step, progress },
    }));
  }, []);

  const onResult = useCallback((data: Record<string, unknown>) => {
    setResult({
      status: 'DONE',
      verdict: data.verdict as string,
      verdict_v2: data.verdict_v2 as string,
      p_fake: data.p_fake as number,
      uncertainty: data.uncertainty as number,
      insufficient_evidence: data.insufficient_evidence as boolean,
      human_review_required: data.human_review_required as boolean,
      review_reason: data.review_reason as string,
      cache_hit: data.cache_hit as boolean,
      confidence: data.confidence as number,
      modality_scores: data.modality_scores as Record<string, number>,
      evidence_chain: data.evidence_chain as AnalysisResult['evidence_chain'],
      explanation: data.explanation as string,
      processing_time_ms: data.processing_time_ms as number,
    });
  }, []);

  const { connected } = useTaskWebSocket(jobId, {
    onProgress,
    onResult,
    enabled: !!(jobId && (!result || (result.status !== 'DONE' && result.status !== 'FAILED'))),
  });

  useEffect(() => { setWsActive(connected); }, [connected]);

  // Polling fallback (when WebSocket is not available)
  useEffect(() => {
    if (!jobId || wsActive) return;
    let cancelled = false;

    const poll = async () => {
      while (!cancelled) {
        try {
          const res = await detectApi.getStatus(jobId);
          setResult(res.data);
          if (res.data.status === 'DONE' || res.data.status === 'FAILED') break;
        } catch {
          break;
        }
        await new Promise((r) => setTimeout(r, 2000));
      }
    };

    poll();
    return () => { cancelled = true; };
  }, [jobId, wsActive]);

  const handleDownload = async (format: 'pdf' | 'xlsx') => {
    if (!jobId || downloading) return;
    setDownloading(format);
    try {
      const genRes = await reportApi.generate(jobId, 'ko', format);
      await new Promise((r) => setTimeout(r, 3000));
      if (format === 'pdf' && genRes.data?.saved_path) {
        toast.success(t('results.reportSaved', { path: genRes.data.saved_path }));
      } else {
        const res = await reportApi.download(jobId, format);
        const blob = new Blob([res.data]);
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `truthlens_report_${jobId}.${format}`;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch {
      toast.error(t('results.reportFailed'));
    } finally {
      setDownloading(null);
    }
  };

  if (!result) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
      </div>
    );
  }

  if (result.status !== 'DONE') {
    return (
      <div className="max-w-lg mx-auto text-center py-16">
        <Loader2 className="w-12 h-12 animate-spin text-primary-500 mx-auto mb-4" />
        <h3 className="text-lg font-medium text-gray-700 mb-2">{t('results.analyzing')}</h3>
        <p className="text-sm text-gray-500 mb-4">{result.progress?.step || t('results.processing')}</p>
        {result.progress?.progress != null && (
          <div className="w-full bg-gray-200 rounded-full h-3">
            <div
              className="bg-primary-500 h-3 rounded-full transition-all"
              style={{ width: `${result.progress.progress}%` }}
            />
          </div>
        )}
      </div>
    );
  }

  const verdict = result.verdict || 'UNCERTAIN';
  const verdictConfig = {
    REAL: { icon: CheckCircle, color: 'text-success-500', bg: 'bg-green-50' },
    FAKE: { icon: XCircle, color: 'text-danger-500', bg: 'bg-red-50' },
    UNCERTAIN: { icon: AlertTriangle, color: 'text-warning-500', bg: 'bg-yellow-50' },
  };
  const vConfig = verdictConfig[verdict as keyof typeof verdictConfig] || verdictConfig.UNCERTAIN;
  const VIcon = vConfig.icon;

  const radarData = result.modality_scores
    ? Object.entries(result.modality_scores).map(([key, value]) => ({
        modality: key.replace(/_/g, ' '),
        score: typeof value === 'number' ? value * 100 : 0,
      }))
    : [];

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Verdict card */}
      <div className={`${vConfig.bg} rounded-2xl p-8 flex items-center gap-6`}>
        <VIcon className={`w-16 h-16 ${vConfig.color}`} />
        <div>
          <h2 className={`text-3xl font-bold ${vConfig.color}`}>
            {t(`results.verdict.${verdict}`)}
          </h2>
          {result.verdict_v2 && (
            <p className="text-sm font-semibold text-gray-700 mt-1" data-testid="verdict-v2">
              {t(`results.verdictV2.${result.verdict_v2}`)}
              {result.insufficient_evidence && (
                <span className="ml-2 rounded bg-yellow-100 px-1.5 py-0.5 text-xs text-yellow-800">INSUFFICIENT_EVIDENCE</span>
              )}
            </p>
          )}
          <p className="text-gray-600 mt-1">
            {t('results.confidence')}: {((result.confidence || 0) * 100).toFixed(1)}%
            {typeof result.p_fake === 'number' && (
              <span className="ml-3 text-sm text-gray-500">p_fake {(result.p_fake * 100).toFixed(1)}%</span>
            )}
            {typeof result.uncertainty === 'number' && (
              <span className="ml-3 text-sm text-gray-500">{t('results.uncertainty')} {(result.uncertainty * 100).toFixed(1)}%</span>
            )}
          </p>
          {result.human_review_required && (
            <p className="text-xs text-amber-700 mt-1">⚠ {t('results.humanReview')}{result.review_reason ? ` — ${result.review_reason}` : ''}</p>
          )}
          {result.cache_hit && (
            <p className="text-xs text-gray-400 mt-1">{t('results.cacheHit')}</p>
          )}
          {result.processing_time_ms && (
            <p className="text-sm text-gray-400">
              {t('results.processedIn', { time: (result.processing_time_ms / 1000).toFixed(1) })}
            </p>
          )}
        </div>
        <div className="ml-auto flex gap-2">
          <button
            onClick={() => handleDownload('pdf')}
            disabled={!!downloading}
            className="flex items-center gap-2 px-4 py-2 bg-white rounded-lg border hover:bg-gray-50 text-sm disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {downloading === 'pdf' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
            {t('results.download.pdf')}
          </button>
          <button
            onClick={() => handleDownload('xlsx')}
            disabled={!!downloading}
            className="flex items-center gap-2 px-4 py-2 bg-white rounded-lg border hover:bg-gray-50 text-sm disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {downloading === 'xlsx' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
            {t('results.download.excel')}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-6">
        {/* Radar chart */}
        {radarData.length > 0 && (
          <div className="bg-white rounded-xl p-6 shadow-sm">
            <h3 className="text-lg font-semibold mb-4">{t('results.modalityScores')}</h3>
            <ResponsiveContainer width="100%" height={300}>
              <RadarChart data={radarData}>
                <PolarGrid />
                <PolarAngleAxis dataKey="modality" tick={{ fontSize: 11 }} />
                <PolarRadiusAxis domain={[0, 100]} />
                <Radar dataKey="score" stroke="#2563eb" fill="#3b82f6" fillOpacity={0.3} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Evidence chain */}
        <div className="bg-white rounded-xl p-6 shadow-sm">
          <h3 className="text-lg font-semibold mb-4">{t('results.evidenceChain')}</h3>
          <div className="space-y-3">
            {(result.evidence_chain || []).map((ev, i) => (
              <div key={i} className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg">
                <span
                  className={`text-xs font-bold px-2 py-1 rounded ${
                    ev.score > 0.7 ? 'bg-red-100 text-red-700' : ev.score > 0.4 ? 'bg-yellow-100 text-yellow-700' : 'bg-green-100 text-green-700'
                  }`}
                >
                  {(ev.score * 100).toFixed(0)}%
                </span>
                <div>
                  <p className="text-sm font-medium text-gray-700">{ev.modality}</p>
                  <p className="text-xs text-gray-500">{ev.finding}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Explanation */}
      {result.explanation && (
        <div className="bg-white rounded-xl p-6 shadow-sm">
          <h3 className="text-lg font-semibold mb-3">{t('results.explanation')}</h3>
          <p className="text-gray-600 whitespace-pre-wrap">{result.explanation}</p>
        </div>
      )}
    </div>
  );
}
