import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { CheckCircle, XCircle, AlertTriangle, Search, Plus, Pencil, Trash2, X, Eye, Loader2 } from 'lucide-react';
import { format } from 'date-fns';
import toast from 'react-hot-toast';
import { useT } from '../i18n';
import { historyApi, reportApi, getErrorMessage } from '../services/api';

interface HistoryItem {
  id: string;
  job_id: string;
  media_type: string;
  file_name?: string;
  verdict: string;
  confidence: number;
  created_at: string;
  processing_time_ms: number;
}

interface HistoryFormData {
  media_type: string;
  verdict: string;
  confidence: number;
  processing_time_ms: number;
}

const VERDICTS = ['REAL', 'FAKE', 'UNCERTAIN'] as const;
const MEDIA_TYPES = ['image', 'video', 'audio', 'text', 'url', 'auto', 'manual'] as const;

const verdictIcons = {
  REAL: <CheckCircle className="w-5 h-5 text-success-500" />,
  FAKE: <XCircle className="w-5 h-5 text-danger-500" />,
  UNCERTAIN: <AlertTriangle className="w-5 h-5 text-warning-500" />,
};

const defaultForm: HistoryFormData = {
  media_type: 'image',
  verdict: 'UNCERTAIN',
  confidence: 0.5,
  processing_time_ms: 1000,
};

export default function HistoryPage() {
  const t = useT();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingItem, setEditingItem] = useState<HistoryItem | null>(null);
  const [deletingItem, setDeletingItem] = useState<HistoryItem | null>(null);
  const [showClearAll, setShowClearAll] = useState(false);
  const [previewItem, setPreviewItem] = useState<HistoryItem | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [form, setForm] = useState<HistoryFormData>({ ...defaultForm });

  const { data, isLoading } = useQuery({
    queryKey: ['history', page, search],
    queryFn: () => historyApi.list(page, 20, search),
    refetchInterval: 10_000,
  });

  const createMutation = useMutation({
    mutationFn: (data: HistoryFormData) => historyApi.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['history'] });
      toast.success(t('history.createSuccess'));
      setShowCreateModal(false);
      setForm({ ...defaultForm });
    },
    onError: (err) => toast.error(getErrorMessage(err, t('history.createFailed'))),
  });

  const updateMutation = useMutation({
    mutationFn: ({ entryId, data }: { entryId: string; data: Partial<HistoryFormData> }) =>
      historyApi.update(entryId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['history'] });
      toast.success(t('history.updateSuccess'));
      setEditingItem(null);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('history.updateFailed'))),
  });

  const deleteMutation = useMutation({
    mutationFn: (entryId: string) => historyApi.delete(entryId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['history'] });
      toast.success(t('history.deleteSuccess'));
      setDeletingItem(null);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('history.deleteFailed'))),
  });

  const clearAllMutation = useMutation({
    mutationFn: () => historyApi.clearAll(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['history'] });
      toast.success(t('history.clearAllSuccess'));
      setShowClearAll(false);
      setPage(1);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('history.clearAllFailed'))),
  });

  const items: HistoryItem[] = data?.data?.items || [];
  const total: number = data?.data?.total || 0;
  const totalPages = Math.ceil(total / 20);

  const openEdit = (item: HistoryItem) => {
    setForm({
      media_type: item.media_type,
      verdict: item.verdict,
      confidence: item.confidence,
      processing_time_ms: item.processing_time_ms,
    });
    setEditingItem(item);
  };

  const openPreview = async (item: HistoryItem) => {
    setPreviewItem(item);
    setPreviewLoading(true);
    setPreviewUrl(null);
    try {
      await reportApi.generate(item.job_id, 'ko', 'pdf');
      await new Promise((r) => setTimeout(r, 3000));
      const res = await reportApi.download(item.job_id, 'pdf');
      const blob = new Blob([res.data], { type: 'application/pdf' });
      setPreviewUrl(URL.createObjectURL(blob));
    } catch {
      toast.error(t('results.reportFailed'));
      setPreviewItem(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  const closePreview = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPreviewItem(null);
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    createMutation.mutate(form);
  };

  const handleUpdate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingItem) return;
    updateMutation.mutate({ entryId: editingItem.id, data: form });
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-2xl font-bold text-gray-900">{t('history.title')}</h2>
        <div className="flex items-center gap-3">
          {total > 0 && (
            <button
              onClick={() => setShowClearAll(true)}
              className="flex items-center gap-1.5 px-3 py-2 border border-red-300 text-red-600 rounded-lg text-sm hover:bg-red-50 transition-colors"
            >
              <Trash2 className="w-4 h-4" />
              {t('history.clearAll')}
            </button>
          )}
          <button
            onClick={() => { setForm({ ...defaultForm }); setShowCreateModal(true); }}
            className="flex items-center gap-1.5 px-4 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 transition-colors"
          >
            <Plus className="w-4 h-4" />
            {t('history.addEntry')}
          </button>
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-3 text-gray-400" />
            <input
              type="text"
              placeholder={t('history.search')}
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              className="pl-10 pr-4 py-2 border rounded-lg focus:ring-2 focus:ring-primary-500 outline-none"
            />
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">파일명 / Video ID</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.date')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.type')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.verdict')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.confidence')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.time')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('history.columns.actions')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-6 py-12 text-center text-gray-400">
                  {t('history.loading')}
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-12 text-center text-gray-400">
                  {t('history.empty')}
                </td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 text-sm font-medium text-gray-900 max-w-[200px] truncate" title={item.file_name || item.id}>
                    {item.file_name || item.id.slice(0, 12)}
                  </td>
                  <td
                    className="px-6 py-4 text-sm text-gray-600 cursor-pointer"
                    onClick={() => navigate(`/results/${item.job_id}`)}
                  >
                    {format(new Date(item.created_at), 'yyyy-MM-dd HH:mm')}
                  </td>
                  <td className="px-6 py-4 text-sm">
                    <span className="px-2 py-1 bg-gray-100 rounded text-xs uppercase">
                      {item.media_type}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2">
                      {verdictIcons[item.verdict as keyof typeof verdictIcons]}
                      <span className="text-sm font-medium">{item.verdict}</span>
                    </div>
                  </td>
                  <td className="px-6 py-4 text-sm">
                    {(item.confidence * 100).toFixed(1)}%
                  </td>
                  <td className="px-6 py-4 text-sm text-gray-500">
                    {(item.processing_time_ms / 1000).toFixed(1)}s
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-1">
                      <button
                        onClick={(e) => { e.stopPropagation(); openEdit(item); }}
                        className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-colors"
                        title={t('history.editEntry')}
                      >
                        <Pencil className="w-4 h-4" />
                      </button>
                      <button
                        onClick={(e) => { e.stopPropagation(); setDeletingItem(item); }}
                        className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
                        title={t('history.deleteEntry')}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={(e) => { e.stopPropagation(); openPreview(item); }}
                        className="p-1.5 text-gray-400 hover:text-purple-600 hover:bg-purple-50 rounded transition-colors"
                        title={t('history.previewReport')}
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>

        {total > 20 && (
          <div className="px-6 py-3 border-t flex items-center justify-between">
            <span className="text-sm text-gray-500">
              {t('history.page', { current: String(page), total: String(totalPages) })}
            </span>
            <div className="flex gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                className="px-3 py-1 border rounded text-sm disabled:opacity-50"
              >
                {t('history.prev')}
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                className="px-3 py-1 border rounded text-sm disabled:opacity-50"
              >
                {t('history.next')}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Create Entry Modal */}
      {showCreateModal && (
        <Modal title={t('history.addEntry')} onClose={() => setShowCreateModal(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <FormField label={t('history.mediaType')}>
              <select
                value={form.media_type}
                onChange={(e) => setForm({ ...form, media_type: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {MEDIA_TYPES.map((mt) => (
                  <option key={mt} value={mt}>{mt}</option>
                ))}
              </select>
            </FormField>
            <FormField label={t('history.columns.verdict')}>
              <select
                value={form.verdict}
                onChange={(e) => setForm({ ...form, verdict: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {VERDICTS.map((v) => (
                  <option key={v} value={v}>{v}</option>
                ))}
              </select>
            </FormField>
            <FormField label={`${t('history.columns.confidence')} (0~1)`}>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                required
                value={form.confidence}
                onChange={(e) => setForm({ ...form, confidence: parseFloat(e.target.value) || 0 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('history.processingTime')}>
              <input
                type="number"
                min="0"
                required
                value={form.processing_time_ms}
                onChange={(e) => setForm({ ...form, processing_time_ms: parseInt(e.target.value) || 0 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
              >
                {createMutation.isPending ? t('common.loading') : t('common.save')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Edit Entry Modal */}
      {editingItem && (
        <Modal title={t('history.editEntry')} onClose={() => setEditingItem(null)}>
          <form onSubmit={handleUpdate} className="space-y-4">
            <div className="bg-gray-50 rounded-lg p-3">
              <p className="text-xs text-gray-500">{t('history.jobId')}</p>
              <p className="text-sm font-mono text-gray-700">{editingItem.job_id}</p>
            </div>
            <FormField label={t('history.mediaType')}>
              <select
                value={form.media_type}
                onChange={(e) => setForm({ ...form, media_type: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {MEDIA_TYPES.map((mt) => (
                  <option key={mt} value={mt}>{mt}</option>
                ))}
              </select>
            </FormField>
            <FormField label={t('history.columns.verdict')}>
              <select
                value={form.verdict}
                onChange={(e) => setForm({ ...form, verdict: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {VERDICTS.map((v) => (
                  <option key={v} value={v}>{v}</option>
                ))}
              </select>
            </FormField>
            <FormField label={`${t('history.columns.confidence')} (0~1)`}>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                required
                value={form.confidence}
                onChange={(e) => setForm({ ...form, confidence: parseFloat(e.target.value) || 0 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('history.processingTime')}>
              <input
                type="number"
                min="0"
                required
                value={form.processing_time_ms}
                onChange={(e) => setForm({ ...form, processing_time_ms: parseInt(e.target.value) || 0 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setEditingItem(null)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
              >
                {updateMutation.isPending ? t('common.loading') : t('common.save')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Delete Confirmation Modal */}
      {deletingItem && (
        <Modal title={t('history.deleteEntry')} onClose={() => setDeletingItem(null)}>
          <div className="space-y-4">
            <p className="text-gray-600">{t('history.confirmDelete')}</p>
            <div className="bg-red-50 border border-red-200 rounded-lg p-3 space-y-1">
              <div className="flex items-center gap-2">
                {verdictIcons[deletingItem.verdict as keyof typeof verdictIcons]}
                <span className="text-sm font-medium text-red-800">{deletingItem.verdict}</span>
                <span className="text-xs text-red-600">
                  ({(deletingItem.confidence * 100).toFixed(1)}%)
                </span>
              </div>
              <p className="text-xs text-red-500">
                {deletingItem.media_type} / {format(new Date(deletingItem.created_at), 'yyyy-MM-dd HH:mm')}
              </p>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setDeletingItem(null)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                onClick={() => deleteMutation.mutate(deletingItem.id)}
                disabled={deleteMutation.isPending}
                className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {deleteMutation.isPending ? t('common.loading') : t('common.delete')}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* PDF Preview Modal */}
      {previewItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/50" onClick={closePreview} />
          <div className="relative bg-white rounded-xl shadow-xl w-full max-w-5xl mx-4 h-[85vh] flex flex-col">
            <div className="flex items-center justify-between px-6 py-4 border-b">
              <div>
                <h3 className="text-lg font-semibold text-gray-900">{t('history.previewReport')}</h3>
                <p className="text-sm text-gray-500">
                  {previewItem.verdict} · {(previewItem.confidence * 100).toFixed(1)}% · {format(new Date(previewItem.created_at), 'yyyy-MM-dd HH:mm')}
                </p>
              </div>
              <button onClick={closePreview} className="p-1 hover:bg-gray-100 rounded">
                <X className="w-5 h-5 text-gray-400" />
              </button>
            </div>
            <div className="flex-1 p-4 overflow-hidden">
              {previewLoading ? (
                <div className="flex flex-col items-center justify-center h-full gap-3">
                  <Loader2 className="w-10 h-10 animate-spin text-primary-500" />
                  <p className="text-gray-500">{t('history.generatingReport')}</p>
                </div>
              ) : previewUrl ? (
                <iframe
                  src={previewUrl}
                  className="w-full h-full rounded-lg border"
                  title="PDF Preview"
                />
              ) : (
                <div className="flex items-center justify-center h-full text-gray-400">
                  {t('results.reportFailed')}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Clear All Confirmation Modal */}
      {showClearAll && (
        <Modal title={t('history.clearAll')} onClose={() => setShowClearAll(false)}>
          <div className="space-y-4">
            <p className="text-gray-600">{t('history.confirmClearAll')}</p>
            <div className="bg-red-50 border border-red-200 rounded-lg p-3">
              <p className="text-sm font-medium text-red-800">
                {total} {t('history.title')}
              </p>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setShowClearAll(false)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                onClick={() => clearAllMutation.mutate()}
                disabled={clearAllMutation.isPending}
                className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {clearAllMutation.isPending ? t('common.loading') : t('common.delete')}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative bg-white rounded-xl shadow-xl w-full max-w-md mx-4 p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded">
            <X className="w-5 h-5 text-gray-400" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function FormField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
      {children}
    </div>
  );
}
