import { useState, useCallback, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDropzone } from 'react-dropzone';
import { Upload, Link as LinkIcon, Loader2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { detectApi, getErrorMessage } from '../services/api';
import { useT } from '../i18n';
import { useTaskWebSocket } from '../hooks/useWebSocket';

export default function AnalyzePage() {
  const t = useT();
  const [mode, setMode] = useState<'rapid' | 'standard' | 'precise'>('standard');
  const [url, setUrl] = useState('');
  const [uploading, setUploading] = useState(false);
  const [jobId, setJobId] = useState<string | undefined>();
  const [progress, setProgress] = useState(0);
  const [step, setStep] = useState('');
  const navigate = useNavigate();
  const pollingRef = useRef(false);

  // WebSocket for real-time progress
  const onWsProgress = useCallback((p: number, s: string) => {
    setProgress(p);
    setStep(s);
  }, []);

  const onWsResult = useCallback(() => {
    if (jobId) navigate(`/results/${jobId}`);
  }, [jobId, navigate]);

  useTaskWebSocket(jobId, {
    onProgress: onWsProgress,
    onResult: onWsResult,
    enabled: !!jobId,
  });

  // Polling always runs as safety net (WebSocket may miss result message)
  useEffect(() => {
    if (!jobId) return;
    pollingRef.current = true;
    let unknownCount = 0;

    const poll = async () => {
      // Wait before first poll — backend needs time to download & enqueue
      await new Promise((r) => setTimeout(r, 3000));

      while (pollingRef.current) {
        try {
          const res = await detectApi.getStatus(jobId);
          const d = res.data;
          if (d.progress?.progress != null) setProgress((prev) => Math.max(prev, d.progress.progress));
          if (d.progress?.step) setStep(d.progress.step);
          if (d.status === 'DONE' || d.status === 'FAILED') {
            navigate(`/results/${jobId}`);
            break;
          }
          if (d.status === 'UNKNOWN' || d.status === 'NOT_FOUND') {
            unknownCount++;
            // Allow up to 30 UNKNOWN polls (~60s) for download+enqueue time
            if (unknownCount > 30) {
              toast.error('분석 세션이 만료되었습니다. 다시 시도해 주세요.');
              setUploading(false);
              setJobId(undefined);
              break;
            }
          } else {
            unknownCount = 0;
          }
        } catch { /* ignore */ }
        await new Promise((r) => setTimeout(r, 2000));
      }
    };
    poll();
    return () => { pollingRef.current = false; };
  }, [jobId, navigate]);

  const onDrop = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return;
      setUploading(true);
      setProgress(0);
      setStep('');
      try {
        const res = await detectApi.upload(files[0], mode);
        const id = res.data.job_id;
        setJobId(id);
        toast.success(t('analyze.started'));
      } catch (err: any) {
        toast.error(getErrorMessage(err, t('analyze.uploadFailed')));
        setUploading(false);
      }
    },
    [mode, t],
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'video/*': ['.mp4', '.avi', '.mov', '.mkv', '.webm'],
      'image/*': ['.jpg', '.jpeg', '.png', '.gif', '.webp'],
      'audio/*': ['.mp3', '.wav', '.ogg'],
    },
    maxSize: 500 * 1024 * 1024,
    multiple: false,
  });

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setUploading(true);
    setProgress(0);
    setStep('');
    try {
      const res = await detectApi.asyncAnalyze(url, mode);
      const id = res.data.job_id;
      setJobId(id);
      toast.success(t('analyze.started'));
    } catch (err: any) {
      toast.error(getErrorMessage(err, t('analyze.uploadFailed')));
      setUploading(false);
    }
  };

  const analyzing = uploading && !!jobId;

  return (
    <div className="max-w-3xl mx-auto">
      <h2 className="text-2xl font-bold text-gray-900 mb-6">{t('analyze.title')}</h2>

      {/* Mode selector */}
      <div className="flex gap-3 mb-6">
        {(['rapid', 'standard', 'precise'] as const).map((m) => (
          <button
            key={m}
            onClick={() => setMode(m)}
            className={`px-4 py-2 rounded-lg text-sm font-medium ${
              mode === m
                ? 'bg-primary-600 text-white'
                : 'bg-white text-gray-600 border hover:bg-gray-50'
            }`}
          >
            {t(`analyze.mode.${m}`)}
          </button>
        ))}
      </div>

      {/* Dropzone / Progress */}
      {analyzing ? (
        <div className="border-2 border-primary-300 rounded-2xl p-16 text-center bg-primary-50">
          <Loader2 className="w-12 h-12 text-primary-500 mx-auto animate-spin mb-4" />
          <p className="text-2xl font-bold text-primary-700 mb-2">{progress}%</p>
          <p className="text-sm text-gray-600 mb-4">{step || t('results.processing')}</p>
          <div className="w-full max-w-md mx-auto bg-gray-200 rounded-full h-3">
            <div
              className="bg-primary-500 h-3 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      ) : (
        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-2xl p-16 text-center cursor-pointer transition-colors ${
            isDragActive
              ? 'border-primary-500 bg-primary-50'
              : 'border-gray-300 hover:border-primary-400 bg-white'
          }`}
        >
          <input {...getInputProps()} />
          {uploading ? (
            <Loader2 className="w-12 h-12 text-primary-500 mx-auto animate-spin" />
          ) : (
            <Upload className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          )}
          <p className="text-lg font-medium text-gray-700 mb-1">
            {isDragActive ? t('analyze.dropzone.active') : t('analyze.dropzone.default')}
          </p>
          <p className="text-sm text-gray-400">
            {t('analyze.dropzone.hint')}
          </p>
        </div>
      )}

      {/* URL input */}
      <div className="mt-6">
        <div className="flex items-center gap-2 mb-2 text-gray-500">
          <LinkIcon className="w-4 h-4" />
          <span className="text-sm">{t('analyze.url.label')}</span>
        </div>
        <form onSubmit={handleUrlSubmit} className="flex gap-3">
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder={t('analyze.url.placeholder')}
            className="flex-1 px-4 py-3 border rounded-lg focus:ring-2 focus:ring-primary-500 outline-none"
          />
          <button
            type="submit"
            disabled={uploading || analyzing || !url.trim()}
            className="px-6 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 font-medium"
          >
            {t('analyze.url.submit')}
          </button>
        </form>
      </div>
    </div>
  );
}
