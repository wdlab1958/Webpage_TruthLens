import { useState, useEffect } from 'react';
import {
  Server, Cpu, HardDrive, Download, Trash2, RefreshCw,
  CheckCircle, XCircle, Settings, Zap, Save, Activity,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

interface InferenceModel {
  name: string;
  size: number;
  modified: string;
}

export default function LLMSettingsPage() {
  const [loading, setLoading] = useState(false);

  // Engine info
  const [engine, setEngine] = useState<string>('ollama');
  const [engineBaseUrl, setEngineBaseUrl] = useState('');

  // Connection
  const [baseUrl, setBaseUrl] = useState('http://localhost:11434');
  const [connected, setConnected] = useState<boolean | null>(null);
  const [models, setModels] = useState<InferenceModel[]>([]);

  // Model assignments
  const [llmModel, setLlmModel] = useState('llama3.2:3b');
  const [vlmModel, setVlmModel] = useState('llava:7b');
  const [embeddingModel, setEmbeddingModel] = useState('nomic-embed-text');

  // Performance
  const [contextWindow, setContextWindow] = useState(4096);
  const [temperature, setTemperature] = useState(0.1);
  const [topP, setTopP] = useState(0.9);
  const [maxTokens, setMaxTokens] = useState(2048);
  const [numGpu, setNumGpu] = useState(-1);

  // Pull model
  const [pullModelName, setPullModelName] = useState('');
  const [pulling, setPulling] = useState(false);

  useEffect(() => {
    loadEngineInfo();
    loadConfig();
    testConnection();
  }, []);

  const loadEngineInfo = async () => {
    try {
      const res = await api.get('/inference/engine');
      setEngine(res.data.engine || 'ollama');
      setEngineBaseUrl(res.data.base_url || '');
    } catch { /* ignore */ }
  };

  const loadConfig = async () => {
    try {
      const res = await api.get('/ollama/config');
      const d = res.data;
      if (d.base_url) setBaseUrl(d.base_url);
      if (d.llm_model) setLlmModel(d.llm_model);
      if (d.vlm_model) setVlmModel(d.vlm_model);
      if (d.embedding_model) setEmbeddingModel(d.embedding_model);
      if (d.context_window) setContextWindow(d.context_window);
      if (d.temperature !== undefined) setTemperature(d.temperature);
      if (d.top_p !== undefined) setTopP(d.top_p);
      if (d.max_tokens) setMaxTokens(d.max_tokens);
      if (d.num_gpu !== undefined) setNumGpu(d.num_gpu);
    } catch { /* ignore */ }
  };

  const testConnection = async () => {
    try {
      // Try unified inference status first
      const res = await api.get('/inference/status');
      setConnected(res.data.connected);
      if (res.data.models) setModels(res.data.models);
    } catch {
      // Fallback to legacy ollama endpoint
      try {
        const res = await api.get('/ollama/status');
        setConnected(res.data.connected);
        if (res.data.models) setModels(res.data.models);
      } catch {
        setConnected(false);
      }
    }
  };

  const saveConfig = async () => {
    setLoading(true);
    try {
      await api.put('/ollama/config', {
        base_url: baseUrl,
        llm_model: llmModel,
        vlm_model: vlmModel,
        embedding_model: embeddingModel,
        context_window: contextWindow,
        temperature,
        top_p: topP,
        max_tokens: maxTokens,
        num_gpu: numGpu,
      });
      toast.success('LLM settings saved');
    } catch {
      toast.error('Failed to save settings');
    } finally {
      setLoading(false);
    }
  };

  const handlePullModel = async () => {
    if (!pullModelName.trim()) return;
    setPulling(true);
    try {
      await api.post('/ollama/pull', { name: pullModelName.trim() });
      toast.success(`Pulling model: ${pullModelName}`);
      setPullModelName('');
      setTimeout(testConnection, 5000);
    } catch {
      toast.error('Failed to pull model');
    } finally {
      setPulling(false);
    }
  };

  const handleDeleteModel = async (name: string) => {
    if (!confirm(`Delete model "${name}"?`)) return;
    try {
      await api.delete(`/ollama/models/${name}`);
      toast.success(`Deleted: ${name}`);
      setModels(models.filter((m) => m.name !== name));
    } catch {
      toast.error('Failed to delete model');
    }
  };

  const formatSize = (bytes: number) => {
    if (bytes === 0) return 'N/A';
    const gb = bytes / (1024 * 1024 * 1024);
    if (gb >= 1) return `${gb.toFixed(1)} GB`;
    return `${(bytes / (1024 * 1024)).toFixed(0)} MB`;
  };

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Server className="w-7 h-7 text-primary-600" />
        <h1 className="text-2xl font-bold text-gray-900">LLM / Inference Settings</h1>
      </div>

      {/* Inference Engine Banner */}
      <div className={clsx(
        'rounded-xl border p-4 mb-6 flex items-center gap-4',
        engine === 'vllm'
          ? 'bg-purple-50 border-purple-200'
          : 'bg-blue-50 border-blue-200',
      )}>
        <Activity className={clsx('w-6 h-6', engine === 'vllm' ? 'text-purple-600' : 'text-blue-600')} />
        <div>
          <h3 className={clsx('font-semibold text-sm', engine === 'vllm' ? 'text-purple-800' : 'text-blue-800')}>
            Active Inference Engine: <span className="uppercase">{engine}</span>
          </h3>
          <p className="text-xs text-gray-500 mt-0.5">
            {engine === 'vllm'
              ? 'Production mode — vLLM with PagedAttention, Continuous Batching, CUDA optimization'
              : 'Development mode — Ollama local inference (set INFERENCE_ENGINE=vllm for production)'}
            {engineBaseUrl && <span className="ml-2 font-mono">{engineBaseUrl}</span>}
          </p>
        </div>
      </div>

      {/* Connection Status */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Zap className="w-5 h-5 text-primary-600" />
          Server Connection
        </h2>
        <div className="flex items-center gap-4">
          <div className="flex-1">
            <label className="text-sm text-gray-600 block mb-1">Server URL</label>
            <input type="text" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
          <div className="flex items-center gap-3 mt-5">
            {connected === true && <CheckCircle className="w-5 h-5 text-green-500" />}
            {connected === false && <XCircle className="w-5 h-5 text-red-500" />}
            {connected === null && <div className="w-5 h-5 rounded-full bg-gray-300" />}
            <span className={clsx('text-sm font-medium', connected ? 'text-green-600' : connected === false ? 'text-red-600' : 'text-gray-400')}>
              {connected ? 'Connected' : connected === false ? 'Disconnected' : 'Unknown'}
            </span>
            <button onClick={testConnection} className="flex items-center gap-1 px-3 py-2 bg-gray-100 rounded-lg text-sm hover:bg-gray-200">
              <RefreshCw className="w-4 h-4" />
              Test
            </button>
          </div>
        </div>
      </div>

      {/* Available Models */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <HardDrive className="w-5 h-5 text-primary-600" />
          Available Models
        </h2>

        {/* Pull Model (Ollama only) */}
        {engine === 'ollama' && (
          <div className="flex gap-2 mb-4">
            <input
              type="text"
              value={pullModelName}
              onChange={(e) => setPullModelName(e.target.value)}
              placeholder="Model name (e.g., llama3.2:3b)"
              className="flex-1 border rounded-lg px-3 py-2 text-sm"
              onKeyDown={(e) => e.key === 'Enter' && handlePullModel()}
            />
            <button
              onClick={handlePullModel}
              disabled={pulling || !pullModelName.trim()}
              className="flex items-center gap-1 px-4 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
            >
              <Download className="w-4 h-4" />
              {pulling ? 'Pulling...' : 'Pull Model'}
            </button>
          </div>
        )}

        {models.length === 0 ? (
          <p className="text-sm text-gray-400 py-4 text-center">No models found. {!connected && 'Connect to server first.'}</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Model</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Size</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Modified</th>
                {engine === 'ollama' && <th className="w-16"></th>}
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m.name} className="border-b hover:bg-gray-50">
                  <td className="py-2 px-3 font-mono text-sm">{m.name}</td>
                  <td className="py-2 px-3">{formatSize(m.size)}</td>
                  <td className="py-2 px-3 text-gray-500">{m.modified ? new Date(m.modified).toLocaleDateString() : '-'}</td>
                  {engine === 'ollama' && (
                    <td className="py-2 px-3">
                      <button onClick={() => handleDeleteModel(m.name)} className="text-red-400 hover:text-red-600">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Model Assignments */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Cpu className="w-5 h-5 text-primary-600" />
          Model Assignments
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">LLM Model (CrewAI/AutoGen)</label>
            <select value={llmModel} onChange={(e) => setLlmModel(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
              {models.length > 0 ? (
                models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)
              ) : (
                <option value={llmModel}>{llmModel}</option>
              )}
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">VLM Model (Visual Analysis)</label>
            <select value={vlmModel} onChange={(e) => setVlmModel(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
              {models.length > 0 ? (
                models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)
              ) : (
                <option value={vlmModel}>{vlmModel}</option>
              )}
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Embedding Model (Memory/RAG)</label>
            <select value={embeddingModel} onChange={(e) => setEmbeddingModel(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
              {models.length > 0 ? (
                models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)
              ) : (
                <option value={embeddingModel}>{embeddingModel}</option>
              )}
            </select>
          </div>
        </div>
      </div>

      {/* Performance Settings */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Settings className="w-5 h-5 text-primary-600" />
          Performance Settings
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">Context Window</label>
            <input type="number" value={contextWindow} onChange={(e) => setContextWindow(parseInt(e.target.value) || 4096)} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Temperature: {temperature.toFixed(2)}</label>
            <input type="range" min="0" max="2" step="0.05" value={temperature} onChange={(e) => setTemperature(parseFloat(e.target.value))} className="w-full" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Top P: {topP.toFixed(2)}</label>
            <input type="range" min="0" max="1" step="0.05" value={topP} onChange={(e) => setTopP(parseFloat(e.target.value))} className="w-full" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Max Tokens</label>
            <input type="number" value={maxTokens} onChange={(e) => setMaxTokens(parseInt(e.target.value) || 2048)} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">GPU Layers (-1 = auto)</label>
            <input type="number" value={numGpu} onChange={(e) => setNumGpu(parseInt(e.target.value))} min={-1} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
        </div>
      </div>

      <button onClick={saveConfig} disabled={loading} className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium">
        <Save className="w-4 h-4" />
        Save Settings
      </button>
    </div>
  );
}
