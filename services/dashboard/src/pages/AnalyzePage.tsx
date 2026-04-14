import { useState, useCallback, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDropzone } from 'react-dropzone';
import { Upload, Link as LinkIcon, Loader2, X, Play, Eye, FileVideo, FileImage, FileAudio } from 'lucide-react';
import toast from 'react-hot-toast';
import { detectApi, getErrorMessage } from '../services/api';
import { useT } from '../i18n';
import { useTaskWebSocket } from '../hooks/useWebSocket';

/** Extract YouTube video ID from various URL formats */
function extractYouTubeId(url: string): string | null {
  const patterns = [
    /(?:youtube\.com\/watch\?v=|youtube\.com\/embed\/|youtube\.com\/v\/|youtu\.be\/|youtube\.com\/shorts\/)([a-zA-Z0-9_-]{11})/,
  ];
  for (const p of patterns) {
    const m = url.match(p);
    if (m) return m[1];
  }
  return null;
}

/** Determine URL media type */
function getUrlMediaType(url: string): 'youtube' | 'video' | 'image' | 'unknown' {
  if (extractYouTubeId(url)) return 'youtube';
  const lower = url.toLowerCase();
  if (/\.(mp4|webm|avi|mov|mkv|ogg)(\?|$)/.test(lower)) return 'video';
  if (/\.(jpg|jpeg|png|gif|webp|bmp|svg)(\?|$)/.test(lower)) return 'image';
  return 'unknown';
}

export default function AnalyzePage() {
  const t = useT();
  const [mode, setMode] = useState<'rapid' | 'standard' | 'precise'>('standard');
  const [url, setUrl] = useState('');
  const [uploading, setUploading] = useState(false);
  const [jobId, setJobId] = useState<string | undefined>();
  const [progress, setProgress] = useState(0);
  const [step, setStep] = useState('');
  const [showPreview, setShowPreview] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [filePreviewUrl, setFilePreviewUrl] = useState<string | null>(null);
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
    (files: File[]) => {
      if (files.length === 0) return;
      const file = files[0];
      setSelectedFile(file);
      // Create preview URL
      if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
      setFilePreviewUrl(URL.createObjectURL(file));
    },
    [filePreviewUrl],
  );

  // Clean up object URL on unmount
  useEffect(() => {
    return () => { if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl); };
  }, [filePreviewUrl]);

  const startFileAnalysis = useCallback(async () => {
    if (!selectedFile) return;
    setUploading(true);
    setProgress(0);
    setStep('');
    try {
      const res = await detectApi.upload(selectedFile, mode);
      const id = res.data.job_id;
      setJobId(id);
      toast.success(t('analyze.started'));
    } catch (err: any) {
      console.error('[Upload Error]', err.response?.status, err.response?.data);
      toast.error(getErrorMessage(err, t('analyze.uploadFailed')));
      setUploading(false);
    }
  }, [selectedFile, mode, t]);

  const clearSelectedFile = useCallback(() => {
    setSelectedFile(null);
    if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
    setFilePreviewUrl(null);
  }, [filePreviewUrl]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'video/*': ['.mp4', '.avi', '.mov', '.mkv', '.webm'],
      'image/*': ['.jpg', '.jpeg', '.png', '.gif', '.webp'],
      'audio/*': ['.mp3', '.wav', '.ogg'],
    },
    maxSize: 500 * 1024 * 1024,
    multiple: false,
    disabled: uploading,
  });

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setUploading(true);
    setProgress(0);
    setStep('');
    setShowPreview(false);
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

  // Auto-show preview when valid URL is entered
  const trimmedUrl = url.trim();
  const urlMediaType = useMemo(() => (trimmedUrl ? getUrlMediaType(trimmedUrl) : 'unknown'), [trimmedUrl]);
  const youtubeId = useMemo(() => extractYouTubeId(trimmedUrl), [trimmedUrl]);
  const canPreview = urlMediaType !== 'unknown' || !!youtubeId;

  // Debounced auto-preview: show preview 500ms after user stops typing a valid URL
  const previewTimerRef = useRef<ReturnType<typeof setTimeout>>();
  useEffect(() => {
    if (previewTimerRef.current) clearTimeout(previewTimerRef.current);
    if (canPreview && trimmedUrl.length > 10) {
      previewTimerRef.current = setTimeout(() => setShowPreview(true), 500);
    } else {
      setShowPreview(false);
    }
    return () => { if (previewTimerRef.current) clearTimeout(previewTimerRef.current); };
  }, [canPreview, trimmedUrl]);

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
      {uploading ? (
        <div className="border-2 border-primary-300 rounded-2xl p-12 text-center bg-primary-50">
          <Loader2 className="w-12 h-12 text-primary-500 mx-auto animate-spin mb-4" />
          <p className="text-2xl font-bold text-primary-700 mb-2">{progress}%</p>
          <p className="text-sm text-gray-600 mb-4">
            {step || (jobId ? t('results.processing') : t('analyze.uploading'))}
          </p>
          <div className="w-full max-w-md mx-auto bg-gray-200 rounded-full h-3 mb-4">
            <div
              className="bg-primary-500 h-3 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
          <button
            onClick={() => {
              pollingRef.current = false;
              setUploading(false);
              setJobId(undefined);
              setProgress(0);
              setStep('');
              clearSelectedFile();
            }}
            className="text-sm text-gray-500 hover:text-gray-700 underline"
          >
            {t('common.cancel')}
          </button>
        </div>
      ) : (
        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-2xl p-16 text-center cursor-pointer transition-colors ${
            isDragActive
              ? 'border-primary-500 bg-primary-50'
              : selectedFile
              ? 'border-primary-400 bg-primary-50/30'
              : 'border-gray-300 hover:border-primary-400 bg-white'
          }`}
        >
          <input {...getInputProps()} />
          <Upload className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          <p className="text-lg font-medium text-gray-700 mb-1">
            {isDragActive ? t('analyze.dropzone.active') : t('analyze.dropzone.default')}
          </p>
          <p className="text-sm text-gray-400">
            {t('analyze.dropzone.hint')}
          </p>
        </div>
      )}

      {/* File Preview */}
      {selectedFile && filePreviewUrl && !uploading && (
        <div
          className="mt-4 border-2 border-gray-200 rounded-2xl overflow-hidden bg-white shadow-lg transition-all duration-300"
          style={{ animation: 'previewSlideIn 0.3s ease-out' }}
        >
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 bg-gray-50 border-b">
            <div className="flex items-center gap-2 text-gray-700">
              <Eye className="w-4 h-4" />
              <span className="text-sm font-medium">{t('analyze.preview.title')}</span>
              {selectedFile.type.startsWith('video/') && (
                <span className="px-2 py-0.5 bg-blue-100 text-blue-600 text-xs rounded-full font-medium">Video</span>
              )}
              {selectedFile.type.startsWith('image/') && (
                <span className="px-2 py-0.5 bg-green-100 text-green-600 text-xs rounded-full font-medium">Image</span>
              )}
              {selectedFile.type.startsWith('audio/') && (
                <span className="px-2 py-0.5 bg-purple-100 text-purple-600 text-xs rounded-full font-medium">Audio</span>
              )}
            </div>
            <button
              onClick={clearSelectedFile}
              className="p-1 hover:bg-gray-200 rounded-full transition-colors"
              title={t('common.close')}
            >
              <X className="w-4 h-4 text-gray-500" />
            </button>
          </div>

          {/* Preview Content */}
          <div className="relative bg-black">
            {selectedFile.type.startsWith('video/') && (
              <div className="relative w-full" style={{ paddingBottom: '56.25%' }}>
                <video
                  className="absolute inset-0 w-full h-full object-contain"
                  src={filePreviewUrl}
                  controls
                  preload="metadata"
                />
              </div>
            )}
            {selectedFile.type.startsWith('image/') && (
              <div className="flex items-center justify-center p-4 min-h-[200px] max-h-[400px]">
                <img
                  src={filePreviewUrl}
                  alt="Preview"
                  className="max-w-full max-h-[380px] object-contain rounded"
                />
              </div>
            )}
            {selectedFile.type.startsWith('audio/') && (
              <div className="flex items-center justify-center p-8 bg-gray-900">
                <audio src={filePreviewUrl} controls className="w-full max-w-md" />
              </div>
            )}
          </div>

          {/* Footer - File info + Analyze button */}
          <div className="flex items-center justify-between px-4 py-3 bg-gray-50 border-t">
            <div className="flex items-center gap-2 text-xs text-gray-400 min-w-0">
              {selectedFile.type.startsWith('video/') && <FileVideo className="w-4 h-4 flex-shrink-0" />}
              {selectedFile.type.startsWith('image/') && <FileImage className="w-4 h-4 flex-shrink-0" />}
              {selectedFile.type.startsWith('audio/') && <FileAudio className="w-4 h-4 flex-shrink-0" />}
              <span className="truncate">{selectedFile.name}</span>
              <span className="flex-shrink-0">({(selectedFile.size / (1024 * 1024)).toFixed(1)} MB)</span>
            </div>
            <button
              onClick={startFileAnalysis}
              className="ml-3 px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm font-medium flex-shrink-0"
            >
              {t('analyze.url.submit')}
            </button>
          </div>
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
            disabled={uploading || !url.trim()}
            className="px-6 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 font-medium"
          >
            {t('analyze.url.submit')}
          </button>
        </form>
      </div>

      {/* URL Preview Modal */}
      {showPreview && trimmedUrl && !uploading && (
        <div
          className="mt-4 border-2 border-gray-200 rounded-2xl overflow-hidden bg-white shadow-lg transition-all duration-300"
          style={{ animation: 'previewSlideIn 0.3s ease-out' }}
        >
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 bg-gray-50 border-b">
            <div className="flex items-center gap-2 text-gray-700">
              <Eye className="w-4 h-4" />
              <span className="text-sm font-medium">
                {t('analyze.preview.title')}
              </span>
              {youtubeId && (
                <span className="px-2 py-0.5 bg-red-100 text-red-600 text-xs rounded-full font-medium">
                  YouTube
                </span>
              )}
              {urlMediaType === 'video' && !youtubeId && (
                <span className="px-2 py-0.5 bg-blue-100 text-blue-600 text-xs rounded-full font-medium">
                  Video
                </span>
              )}
              {urlMediaType === 'image' && (
                <span className="px-2 py-0.5 bg-green-100 text-green-600 text-xs rounded-full font-medium">
                  Image
                </span>
              )}
            </div>
            <button
              onClick={() => setShowPreview(false)}
              className="p-1 hover:bg-gray-200 rounded-full transition-colors"
              title={t('common.close')}
            >
              <X className="w-4 h-4 text-gray-500" />
            </button>
          </div>

          {/* Preview Content */}
          <div className="relative bg-black">
            {/* YouTube Preview — thumbnail + play button (avoids embed restrictions) */}
            {youtubeId && (
              <a
                href={trimmedUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="relative block w-full group"
                style={{ paddingBottom: '56.25%' }}
              >
                <img
                  className="absolute inset-0 w-full h-full object-cover"
                  src={`https://img.youtube.com/vi/${youtubeId}/hqdefault.jpg`}
                  alt="YouTube Thumbnail"
                />
                <div className="absolute inset-0 flex items-center justify-center bg-black/20 group-hover:bg-black/40 transition-colors">
                  <div className="w-16 h-16 bg-red-600 rounded-full flex items-center justify-center shadow-lg group-hover:scale-110 transition-transform">
                    <Play className="w-8 h-8 text-white fill-white ml-1" />
                  </div>
                </div>
              </a>
            )}

            {/* Direct Video Preview */}
            {urlMediaType === 'video' && !youtubeId && (
              <div className="relative w-full" style={{ paddingBottom: '56.25%' }}>
                <video
                  className="absolute inset-0 w-full h-full object-contain"
                  src={trimmedUrl}
                  controls
                  preload="metadata"
                  crossOrigin="anonymous"
                >
                  <source src={trimmedUrl} />
                </video>
              </div>
            )}

            {/* Image Preview */}
            {urlMediaType === 'image' && (
              <div className="flex items-center justify-center p-4 min-h-[200px] max-h-[400px]">
                <img
                  src={trimmedUrl}
                  alt="Preview"
                  className="max-w-full max-h-[380px] object-contain rounded"
                  crossOrigin="anonymous"
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.display = 'none';
                    (e.target as HTMLImageElement).parentElement!.innerHTML =
                      '<p class="text-gray-400 text-sm">이미지를 불러올 수 없습니다</p>';
                  }}
                />
              </div>
            )}

            {/* Unknown URL type - try YouTube-like heuristic */}
            {urlMediaType === 'unknown' && !youtubeId && (
              <div className="flex flex-col items-center justify-center py-12 text-gray-400">
                <Play className="w-12 h-12 mb-3 opacity-50" />
                <p className="text-sm">{t('analyze.preview.unsupported')}</p>
              </div>
            )}
          </div>

          {/* Footer - URL info */}
          <div className="px-4 py-2.5 bg-gray-50 border-t">
            <p className="text-xs text-gray-400 truncate" title={trimmedUrl}>
              {trimmedUrl}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
