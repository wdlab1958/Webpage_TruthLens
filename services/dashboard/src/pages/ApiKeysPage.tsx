import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Key, Copy, Check, Eye, EyeOff, RefreshCw } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuthStore } from '../stores/authStore';
import { useT } from '../i18n';
import { usersApi } from '../services/api';

export default function ApiKeysPage() {
  const t = useT();
  const { user } = useAuthStore();
  const [apiKey, setApiKey] = useState<string | null>(user?.apiKey || null);
  const [showKey, setShowKey] = useState(false);
  const [copied, setCopied] = useState(false);

  const regenerate = useMutation({
    mutationFn: () => usersApi.regenerateApiKey(),
    onSuccess: (res) => {
      setApiKey(res.data.apiKey);
      setShowKey(true);
      toast.success(t('admin.apiKey.regenerated'));
    },
    onError: () => toast.error(t('admin.apiKey.regenerateFailed')),
  });

  const copyKey = () => {
    if (apiKey) {
      navigator.clipboard.writeText(apiKey);
      setCopied(true);
      toast.success('Copied to clipboard');
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const maskedKey = apiKey
    ? `${apiKey.slice(0, 6)}${'*'.repeat(20)}${apiKey.slice(-4)}`
    : null;

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Key className="w-6 h-6 text-primary-600" />
        <h2 className="text-2xl font-bold text-gray-900">
          {t('admin.apiKey.title')}
        </h2>
      </div>

      {/* Current API Key */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4">Current API Key</h3>

        {apiKey ? (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <div className="flex-1 p-3 bg-gray-50 rounded-lg font-mono text-sm break-all">
                {showKey ? apiKey : maskedKey}
              </div>
              <button
                onClick={() => setShowKey(!showKey)}
                className="p-2 text-gray-400 hover:text-gray-600 rounded"
                title={showKey ? 'Hide' : 'Show'}
              >
                {showKey ? (
                  <EyeOff className="w-5 h-5" />
                ) : (
                  <Eye className="w-5 h-5" />
                )}
              </button>
              <button
                onClick={copyKey}
                className="p-2 text-gray-400 hover:text-gray-600 rounded"
                title="Copy"
              >
                {copied ? (
                  <Check className="w-5 h-5 text-green-500" />
                ) : (
                  <Copy className="w-5 h-5" />
                )}
              </button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-gray-400">No API key generated yet.</p>
        )}

        <div className="mt-6 pt-4 border-t">
          <button
            onClick={() => regenerate.mutate()}
            disabled={regenerate.isPending}
            className="flex items-center gap-2 px-4 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
          >
            <RefreshCw
              className={`w-4 h-4 ${regenerate.isPending ? 'animate-spin' : ''}`}
            />
            {regenerate.isPending
              ? t('admin.apiKey.regenerating')
              : t('admin.apiKey.regenerate')}
          </button>
          <p className="text-xs text-gray-400 mt-2">
            {t('admin.apiKey.warning')}
          </p>
        </div>
      </div>

      {/* Usage Example */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4">Usage</h3>
        <div className="space-y-4">
          <div>
            <p className="text-sm text-gray-500 mb-2">HTTP Header</p>
            <pre className="bg-gray-900 text-green-400 p-3 rounded-lg text-sm">
              X-API-Key: {apiKey ? (showKey ? apiKey : 'tl_***') : 'tl_your_key'}
            </pre>
          </div>
          <div>
            <p className="text-sm text-gray-500 mb-2">Python SDK</p>
            <pre className="bg-gray-900 text-green-400 p-3 rounded-lg text-sm">
{`from truthlens import TruthLensClient

client = TruthLensClient(
    api_key="${apiKey ? (showKey ? apiKey : 'tl_***') : 'tl_your_key'}"
)`}
            </pre>
          </div>
          <div>
            <p className="text-sm text-gray-500 mb-2">cURL</p>
            <pre className="bg-gray-900 text-green-400 p-3 rounded-lg text-sm overflow-x-auto">
{`curl -X POST /api/v1/detect/upload \\
  -H "X-API-Key: ${apiKey ? (showKey ? apiKey : 'tl_***') : 'tl_your_key'}" \\
  -F "file=@video.mp4"`}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
