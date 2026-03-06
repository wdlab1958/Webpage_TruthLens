import { useState } from 'react';
import { FileText, Copy, Check } from 'lucide-react';
import toast from 'react-hot-toast';
import { useT } from '../i18n';

const endpoints = [
  {
    method: 'POST',
    path: '/api/v1/auth/login',
    desc: 'User login',
    body: '{ "email": "string", "password": "string" }',
    auth: false,
  },
  {
    method: 'POST',
    path: '/api/v1/auth/register',
    desc: 'User registration',
    body: '{ "email": "string", "password": "string", "name": "string" }',
    auth: false,
  },
  {
    method: 'POST',
    path: '/api/v1/auth/request-code',
    desc: 'Request email verification code',
    body: '{ "email": "string" }',
    auth: false,
  },
  {
    method: 'POST',
    path: '/api/v1/auth/verify-code',
    desc: 'Verify email code',
    body: '{ "email": "string", "code": "string" }',
    auth: false,
  },
  {
    method: 'POST',
    path: '/api/v1/detect/upload',
    desc: 'Upload media for analysis',
    body: 'FormData: file, analysis_mode (rapid|standard|precise)',
    auth: true,
  },
  {
    method: 'POST',
    path: '/api/v1/detect/async',
    desc: 'Analyze URL asynchronously',
    body: '{ "url": "string", "analysis_mode": "standard" }',
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/detect/status/v2/:jobId',
    desc: 'Get analysis status and results',
    body: null,
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/detect/history',
    desc: 'Get analysis history',
    body: null,
    auth: true,
  },
  {
    method: 'POST',
    path: '/api/v1/report/generate/:jobId',
    desc: 'Generate PDF/Excel report',
    body: 'Params: language, report_format',
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/report/download/:jobId',
    desc: 'Download generated report',
    body: null,
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/users/me',
    desc: 'Get current user profile',
    body: null,
    auth: true,
  },
  {
    method: 'PUT',
    path: '/api/v1/users/me/api-key',
    desc: 'Regenerate API key',
    body: null,
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/organizations/me/quota',
    desc: 'Get organization quota',
    body: null,
    auth: true,
  },
  {
    method: 'GET',
    path: '/api/v1/usage/stats',
    desc: 'Get usage statistics',
    body: null,
    auth: true,
  },
];

const sdkExamples = {
  python: `from truthlens import TruthLensClient

client = TruthLensClient(
    base_url="https://api.truthlens.ai",
    api_key="tl_your_api_key_here"
)

# Analyze a file
result = client.analyze("suspicious_video.mp4", mode="precise")
print(f"Verdict: {result.verdict} ({result.confidence:.1%})")

# Generate report
client.generate_report(result.job_id, language="ko", format="pdf")`,

  typescript: `import { TruthLensClient } from '@truthlens/sdk';

const client = new TruthLensClient({
  baseUrl: 'https://api.truthlens.ai',
  apiKey: 'tl_your_api_key_here',
});

// Analyze a file
const result = await client.analyzeFile('./video.mp4', { mode: 'precise' });
console.log(\`Verdict: \${result.verdict} (\${result.confidence})\`);

// Wait for async result
const final = await client.waitForResult(result.jobId);`,

  curl: `# Upload and analyze
curl -X POST https://api.truthlens.ai/api/v1/detect/upload \\
  -H "X-API-Key: tl_your_api_key_here" \\
  -F "file=@video.mp4" \\
  -F "analysis_mode=standard"

# Check status
curl https://api.truthlens.ai/api/v1/detect/status/v2/{job_id} \\
  -H "X-API-Key: tl_your_api_key_here"`,
};

const methodColors: Record<string, string> = {
  GET: 'bg-green-100 text-green-700',
  POST: 'bg-blue-100 text-blue-700',
  PUT: 'bg-yellow-100 text-yellow-700',
  DELETE: 'bg-red-100 text-red-700',
};

export default function ApiDocsPage() {
  const t = useT();
  const [activeTab, setActiveTab] = useState<'python' | 'typescript' | 'curl'>('python');
  const [copied, setCopied] = useState<string | null>(null);

  const copyToClipboard = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopied(key);
    toast.success('Copied');
    setTimeout(() => setCopied(null), 2000);
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex items-center gap-3 mb-2">
        <FileText className="w-6 h-6 text-primary-600" />
        <h2 className="text-2xl font-bold text-gray-900">{t('nav.apiDocs')}</h2>
      </div>

      {/* SDK Quick Start */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4">SDK Quick Start</h3>
        <div className="flex gap-2 mb-4">
          {(['python', 'typescript', 'curl'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 rounded-lg text-sm font-medium capitalize ${
                activeTab === tab
                  ? 'bg-primary-600 text-white'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
        <div className="relative">
          <pre className="bg-gray-900 text-green-400 p-4 rounded-lg text-sm overflow-x-auto">
            <code>{sdkExamples[activeTab]}</code>
          </pre>
          <button
            onClick={() => copyToClipboard(sdkExamples[activeTab], activeTab)}
            className="absolute top-2 right-2 p-1.5 bg-gray-700 rounded hover:bg-gray-600 transition-colors"
          >
            {copied === activeTab ? (
              <Check className="w-4 h-4 text-green-400" />
            ) : (
              <Copy className="w-4 h-4 text-gray-400" />
            )}
          </button>
        </div>
        <div className="mt-3 flex gap-4 text-sm">
          <span className="text-gray-500">Install:</span>
          <code className="text-primary-600">pip install truthlens-sdk</code>
          <span className="text-gray-400">|</span>
          <code className="text-primary-600">npm install @truthlens/sdk</code>
        </div>
      </div>

      {/* API Endpoints */}
      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b">
          <h3 className="text-lg font-semibold">API Endpoints</h3>
        </div>
        <div className="divide-y">
          {endpoints.map((ep, i) => (
            <div key={i} className="px-6 py-3 hover:bg-gray-50">
              <div className="flex items-center gap-3">
                <span
                  className={`text-xs font-bold px-2 py-1 rounded ${
                    methodColors[ep.method]
                  }`}
                >
                  {ep.method}
                </span>
                <code className="text-sm font-mono text-gray-700">{ep.path}</code>
                {ep.auth && (
                  <span className="text-[10px] px-1.5 py-0.5 bg-orange-100 text-orange-600 rounded">
                    AUTH
                  </span>
                )}
                <span className="text-sm text-gray-400 ml-auto">{ep.desc}</span>
              </div>
              {ep.body && (
                <p className="text-xs text-gray-400 mt-1 ml-16 font-mono">
                  {ep.body}
                </p>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Auth Info */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-3">Authentication</h3>
        <div className="space-y-3 text-sm text-gray-600">
          <div className="p-3 bg-blue-50 rounded-lg">
            <p className="font-medium text-blue-700 mb-1">Bearer Token (JWT)</p>
            <code className="text-xs">Authorization: Bearer {'<token>'}</code>
          </div>
          <div className="p-3 bg-purple-50 rounded-lg">
            <p className="font-medium text-purple-700 mb-1">API Key</p>
            <code className="text-xs">X-API-Key: tl_{'<your_api_key>'}</code>
          </div>
        </div>
      </div>
    </div>
  );
}
