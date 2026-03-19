import { useState, useEffect } from 'react';
import {
  Server, Cpu, HardDrive, Download, Trash2, RefreshCw,
  CheckCircle, XCircle, Settings, Zap, Save, Activity,
  ArrowRightLeft, Loader2, ExternalLink, AlertTriangle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

interface InferenceModel {
  name: string;
  size: number;
  modified: string;
  family?: string;
  parameter_size?: string;
  quantization?: string;
}

interface ModelMapping {
  [ollamaName: string]: string;
}

const ENGINE_INFO = {
  ollama: {
    label: 'Ollama',
    color: 'blue',
    icon: '🦙',
    desc: 'Local inference with GGUF quantized models. Low VRAM usage, ideal for development and 12GB GPUs.',
    defaultUrl: 'http://localhost:11434',
    features: ['GGUF Quantization (Q4_K_M)', 'Low VRAM (~3-6GB)', 'Easy model management', 'Pull & run'],
  },
  vllm: {
    label: 'vLLM',
    color: 'purple',
    icon: '⚡',
    desc: 'Production inference with PagedAttention & Continuous Batching. CUDA optimized for 24GB+ GPUs.',
    defaultUrl: 'http://localhost:8000',
    features: ['PagedAttention', 'Continuous Batching', 'Tensor Parallelism', 'CUDA Graph'],
  },
} as const;

type EngineType = keyof typeof ENGINE_INFO;

export default function LLMSettingsPage() {
  const [loading, setLoading] = useState(false);
  const [switching, setSwitching] = useState(false);

  // Engine state
  const [engine, setEngine] = useState<EngineType>('ollama');
  const [pendingEngine, setPendingEngine] = useState<EngineType>('ollama');

  // Connection
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [vllmUrl, setVllmUrl] = useState('http://localhost:8000');
  const [connected, setConnected] = useState<boolean | null>(null);
  const [models, setModels] = useState<InferenceModel[]>([]);
  const [modelMap, setModelMap] = useState<ModelMapping>({});

  // Model assignments
  const [llmModel, setLlmModel] = useState('qwen2.5:7b');
  const [vlmModel, setVlmModel] = useState('llama3.2-vision:latest');
  const [embeddingModel, setEmbeddingModel] = useState('nomic-embed-text:latest');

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
    loadModelMap();
  }, []);

  const loadEngineInfo = async () => {
    try {
      const res = await api.get('/inference/engine');
      const eng = (res.data.engine || 'ollama') as EngineType;
      setEngine(eng);
      setPendingEngine(eng);
      if (eng === 'vllm' && res.data.base_url) setVllmUrl(res.data.base_url);
      if (eng === 'ollama' && res.data.base_url) setOllamaUrl(res.data.base_url);
    } catch { /* ignore */ }
  };

  const loadConfig = async () => {
    try {
      const res = await api.get('/inference/config');
      const d = res.data;
      if (d.llm_model) setLlmModel(d.llm_model);
      if (d.vlm_model) setVlmModel(d.vlm_model);
      if (d.embedding_model) setEmbeddingModel(d.embedding_model);
      if (d.context_window) setContextWindow(d.context_window);
      if (d.temperature !== undefined) setTemperature(d.temperature);
      if (d.top_p !== undefined) setTopP(d.top_p);
      if (d.max_tokens) setMaxTokens(d.max_tokens);
      if (d.num_gpu !== undefined) setNumGpu(d.num_gpu);
    } catch {
      // Fallback to legacy
      try {
        const res = await api.get('/ollama/config');
        const d = res.data;
        if (d.llm_model) setLlmModel(d.llm_model);
        if (d.vlm_model) setVlmModel(d.vlm_model);
        if (d.embedding_model) setEmbeddingModel(d.embedding_model);
        if (d.context_window) setContextWindow(d.context_window);
        if (d.temperature !== undefined) setTemperature(d.temperature);
        if (d.top_p !== undefined) setTopP(d.top_p);
        if (d.max_tokens) setMaxTokens(d.max_tokens);
        if (d.num_gpu !== undefined) setNumGpu(d.num_gpu);
      } catch { /* ignore */ }
    }
  };

  const loadModelMap = async () => {
    try {
      const res = await api.get('/inference/model-map');
      if (res.data.mappings) setModelMap(res.data.mappings);
    } catch { /* ignore */ }
  };

  const testConnection = async () => {
    try {
      const res = await api.get('/inference/status');
      setConnected(res.data.connected);
      // status endpoint returns running_models, not the full list
      // fetch full model list separately
      const modelsRes = await api.get('/ollama/models');
      const rawModels = modelsRes.data.models ?? [];
      setModels(rawModels.map((m: InferenceModel & { modified_at?: string }) => ({
        ...m,
        modified: m.modified_at ?? m.modified ?? '',
      })));
    } catch {
      try {
        const res = await api.get('/ollama/status');
        setConnected(res.data.connected);
        if (res.data.models) setModels(res.data.models);
      } catch {
        setConnected(false);
      }
    }
  };

  const handleSwitchEngine = async () => {
    if (pendingEngine === engine) return;
    setSwitching(true);
    try {
      const targetUrl = pendingEngine === 'vllm' ? vllmUrl : ollamaUrl;
      const res = await api.post('/inference/switch', {
        engine: pendingEngine,
        base_url: targetUrl,
      });
      setEngine(pendingEngine);
      setConnected(res.data.connected ?? null);
      if (res.data.models) setModels(res.data.models);
      toast.success(`Switched to ${ENGINE_INFO[pendingEngine].label}`);
      // Reload config for new engine
      loadConfig();
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to switch engine';
      toast.error(msg);
      setPendingEngine(engine); // Revert selection
    } finally {
      setSwitching(false);
    }
  };

  const saveConfig = async () => {
    setLoading(true);
    try {
      await api.put('/ollama/config', {
        base_url: engine === 'ollama' ? ollamaUrl : vllmUrl,
        llm_model: llmModel,
        vlm_model: vlmModel,
        embedding_model: embeddingModel,
        context_window: contextWindow,
        temperature,
        top_p: topP,
        max_tokens: maxTokens,
        num_gpu: numGpu,
      });
      toast.success('Settings saved');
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

  const activeUrl = engine === 'ollama' ? ollamaUrl : vllmUrl;
  const info = ENGINE_INFO[engine];
  const pendingInfo = ENGINE_INFO[pendingEngine];
  const engineChanged = pendingEngine !== engine;

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex items-center gap-3">
        <Server className="w-7 h-7 text-primary-600" />
        <div>
          <h1 className="text-2xl font-bold text-gray-900">LLM / Inference Settings</h1>
          <p className="text-sm text-gray-500">Hybrid inference engine management — Ollama (Dev) ↔ vLLM (Prod)</p>
        </div>
      </div>

      {/* ═══ Engine Switcher ═══ */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-5">
          <ArrowRightLeft className="w-5 h-5 text-primary-600" />
          Inference Engine
        </h2>

        {/* Engine Toggle Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-5">
          {(Object.keys(ENGINE_INFO) as EngineType[]).map((eng) => {
            const ei = ENGINE_INFO[eng];
            const isSelected = pendingEngine === eng;
            const isActive = engine === eng;
            return (
              <button
                key={eng}
                onClick={() => setPendingEngine(eng)}
                disabled={switching}
                className={clsx(
                  'relative text-left rounded-xl border-2 p-5 transition-all duration-200',
                  isSelected
                    ? eng === 'vllm'
                      ? 'border-purple-400 bg-purple-50 ring-2 ring-purple-200'
                      : 'border-blue-400 bg-blue-50 ring-2 ring-blue-200'
                    : 'border-gray-200 bg-white hover:border-gray-300 hover:shadow-sm',
                  switching && 'opacity-60 cursor-not-allowed',
                )}
              >
                {/* Active badge */}
                {isActive && (
                  <span className={clsx(
                    'absolute top-3 right-3 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full',
                    eng === 'vllm'
                      ? 'bg-purple-200 text-purple-700'
                      : 'bg-blue-200 text-blue-700',
                  )}>
                    Active
                  </span>
                )}

                <div className="flex items-center gap-3 mb-3">
                  <span className="text-2xl">{ei.icon}</span>
                  <div>
                    <h3 className="font-bold text-gray-900">{ei.label}</h3>
                    <p className="text-xs text-gray-500">{eng === 'ollama' ? 'Development / Local' : 'Production / CUDA'}</p>
                  </div>
                </div>

                <p className="text-xs text-gray-600 mb-3">{ei.desc}</p>

                <div className="flex flex-wrap gap-1.5">
                  {ei.features.map((f) => (
                    <span
                      key={f}
                      className={clsx(
                        'text-[10px] px-2 py-0.5 rounded-full font-medium',
                        isSelected
                          ? eng === 'vllm' ? 'bg-purple-200 text-purple-700' : 'bg-blue-200 text-blue-700'
                          : 'bg-gray-100 text-gray-500',
                      )}
                    >
                      {f}
                    </span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>

        {/* Base URL for pending engine */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">
              Ollama Server URL
            </label>
            <input
              type="text"
              value={ollamaUrl}
              onChange={(e) => setOllamaUrl(e.target.value)}
              placeholder="http://localhost:11434"
              className={clsx(
                'w-full border rounded-lg px-3 py-2 text-sm font-mono',
                pendingEngine === 'ollama' ? 'border-blue-300 bg-blue-50/50' : 'border-gray-200',
              )}
            />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">
              vLLM Server URL
            </label>
            <input
              type="text"
              value={vllmUrl}
              onChange={(e) => setVllmUrl(e.target.value)}
              placeholder="http://localhost:8000"
              className={clsx(
                'w-full border rounded-lg px-3 py-2 text-sm font-mono',
                pendingEngine === 'vllm' ? 'border-purple-300 bg-purple-50/50' : 'border-gray-200',
              )}
            />
          </div>
        </div>

        {/* Switch Button */}
        {engineChanged && (
          <div className={clsx(
            'flex items-center gap-3 p-4 rounded-lg border',
            pendingEngine === 'vllm'
              ? 'bg-purple-50 border-purple-200'
              : 'bg-blue-50 border-blue-200',
          )}>
            <AlertTriangle className="w-5 h-5 text-amber-500 flex-shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-gray-800">
                Switch from <span className="font-bold">{ENGINE_INFO[engine].label}</span> to{' '}
                <span className="font-bold">{pendingInfo.label}</span>?
              </p>
              <p className="text-xs text-gray-500 mt-0.5">
                All active inference requests will use the new engine immediately.
                {pendingEngine === 'vllm' && ' Make sure the vLLM server is running with models loaded.'}
              </p>
            </div>
            <button
              onClick={handleSwitchEngine}
              disabled={switching}
              className={clsx(
                'flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold text-white transition-colors',
                pendingEngine === 'vllm'
                  ? 'bg-purple-600 hover:bg-purple-700'
                  : 'bg-blue-600 hover:bg-blue-700',
                switching && 'opacity-60 cursor-not-allowed',
              )}
            >
              {switching ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Switching...
                </>
              ) : (
                <>
                  <ArrowRightLeft className="w-4 h-4" />
                  Switch Engine
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {/* ═══ Connection Status ═══ */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Zap className="w-5 h-5 text-primary-600" />
          Connection Status
        </h2>
        <div className="flex items-center gap-4 flex-wrap">
          <div className="flex items-center gap-3">
            <Activity className={clsx('w-5 h-5', engine === 'vllm' ? 'text-purple-600' : 'text-blue-600')} />
            <div>
              <p className="text-sm font-semibold text-gray-700">
                {info.icon} {info.label}
              </p>
              <p className="text-xs text-gray-400 font-mono">{activeUrl}</p>
            </div>
          </div>

          <div className="flex items-center gap-2 ml-auto">
            {connected === true && <CheckCircle className="w-5 h-5 text-green-500" />}
            {connected === false && <XCircle className="w-5 h-5 text-red-500" />}
            {connected === null && <div className="w-5 h-5 rounded-full bg-gray-300 animate-pulse" />}
            <span className={clsx(
              'text-sm font-medium',
              connected ? 'text-green-600' : connected === false ? 'text-red-600' : 'text-gray-400',
            )}>
              {connected ? 'Connected' : connected === false ? 'Disconnected' : 'Checking...'}
            </span>
            <button
              onClick={testConnection}
              className="flex items-center gap-1 px-3 py-2 bg-gray-100 rounded-lg text-sm hover:bg-gray-200 transition-colors"
            >
              <RefreshCw className="w-4 h-4" />
              Test
            </button>
          </div>
        </div>
      </div>

      {/* ═══ Available Models ═══ */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <HardDrive className="w-5 h-5 text-primary-600" />
          Available Models
          <span className="text-xs text-gray-400 font-normal ml-1">({engine.toUpperCase()})</span>
        </h2>

        {/* Pull Model (Ollama only) */}
        {engine === 'ollama' && (
          <div className="flex gap-2 mb-4">
            <input
              type="text"
              value={pullModelName}
              onChange={(e) => setPullModelName(e.target.value)}
              placeholder="Model name (e.g., llama3.2:3b, qwen2.5:7b)"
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
          <div className="text-center py-8">
            <HardDrive className="w-8 h-8 text-gray-300 mx-auto mb-2" />
            <p className="text-sm text-gray-400">
              {!connected
                ? 'Connect to server first.'
                : engine === 'vllm'
                  ? 'No models loaded on vLLM server. Start vLLM with --model flag.'
                  : 'No models found. Pull a model to get started.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">Model</th>
                  {engine === 'vllm' && (
                    <th className="text-left py-2 px-3 text-gray-500 font-medium">HuggingFace ID</th>
                  )}
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">Size</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">Quantization</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">Modified</th>
                  {engine === 'ollama' && <th className="w-16"></th>}
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.name} className="border-b hover:bg-gray-50">
                    <td className="py-2 px-3 font-mono text-sm">{m.name}</td>
                    {engine === 'vllm' && (
                      <td className="py-2 px-3 text-xs text-gray-500 font-mono">
                        {modelMap[m.name] || '—'}
                      </td>
                    )}
                    <td className="py-2 px-3">{formatSize(m.size)}</td>
                    <td className="py-2 px-3 text-gray-500">{m.quantization || '—'}</td>
                    <td className="py-2 px-3 text-gray-500">
                      {m.modified ? new Date(m.modified).toLocaleDateString() : '—'}
                    </td>
                    {engine === 'ollama' && (
                      <td className="py-2 px-3">
                        <button
                          onClick={() => handleDeleteModel(m.name)}
                          className="text-red-400 hover:text-red-600"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ═══ Model Name Mapping ═══ */}
      {Object.keys(modelMap).length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
            <ExternalLink className="w-5 h-5 text-primary-600" />
            Model Name Mapping
            <span className="text-xs text-gray-400 font-normal ml-1">Ollama ↔ HuggingFace</span>
          </h2>
          <p className="text-xs text-gray-500 mb-3">
            When switching engines, model names are automatically resolved via this registry.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">Ollama (GGUF)</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">→</th>
                  <th className="text-left py-2 px-3 text-gray-500 font-medium">HuggingFace (vLLM)</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(modelMap).map(([ollama, hf]) => (
                  <tr key={ollama} className="border-b hover:bg-gray-50">
                    <td className="py-1.5 px-3 font-mono text-xs text-blue-700">{ollama}</td>
                    <td className="py-1.5 px-3 text-gray-300">→</td>
                    <td className="py-1.5 px-3 font-mono text-xs text-purple-700">{hf}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ═══ Model Assignments ═══ */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Cpu className="w-5 h-5 text-primary-600" />
          Model Assignments
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">LLM Model (CrewAI/AutoGen)</label>
            <select
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
            >
              {models.length > 0 ? (
                models.map((m) => (
                  <option key={m.name} value={m.name}>{m.name}</option>
                ))
              ) : (
                <option value={llmModel}>{llmModel}</option>
              )}
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">VLM Model (Visual Analysis)</label>
            <select
              value={vlmModel}
              onChange={(e) => setVlmModel(e.target.value)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
            >
              {models.length > 0 ? (
                models.map((m) => (
                  <option key={m.name} value={m.name}>{m.name}</option>
                ))
              ) : (
                <option value={vlmModel}>{vlmModel}</option>
              )}
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Embedding Model (Memory/RAG)</label>
            <select
              value={embeddingModel}
              onChange={(e) => setEmbeddingModel(e.target.value)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
            >
              {models.length > 0 ? (
                models.map((m) => (
                  <option key={m.name} value={m.name}>{m.name}</option>
                ))
              ) : (
                <option value={embeddingModel}>{embeddingModel}</option>
              )}
            </select>
          </div>
        </div>
      </div>

      {/* ═══ Performance Settings ═══ */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
          <Settings className="w-5 h-5 text-primary-600" />
          Performance Settings
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">Context Window</label>
            <input
              type="number"
              value={contextWindow}
              onChange={(e) => setContextWindow(parseInt(e.target.value) || 4096)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">
              Temperature: {temperature.toFixed(2)}
            </label>
            <input
              type="range" min="0" max="2" step="0.05"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">
              Top P: {topP.toFixed(2)}
            </label>
            <input
              type="range" min="0" max="1" step="0.05"
              value={topP}
              onChange={(e) => setTopP(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Max Tokens</label>
            <input
              type="number"
              value={maxTokens}
              onChange={(e) => setMaxTokens(parseInt(e.target.value) || 2048)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
            />
          </div>
          {engine === 'ollama' && (
            <div>
              <label className="text-sm text-gray-600 block mb-1">GPU Layers (-1 = auto)</label>
              <input
                type="number"
                value={numGpu}
                onChange={(e) => setNumGpu(parseInt(e.target.value))}
                min={-1}
                className="w-full border rounded-lg px-3 py-2 text-sm"
              />
            </div>
          )}
        </div>
      </div>

      {/* Save Button */}
      <div className="flex items-center gap-4">
        <button
          onClick={saveConfig}
          disabled={loading}
          className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium transition-colors"
        >
          <Save className="w-4 h-4" />
          {loading ? 'Saving...' : 'Save Settings'}
        </button>
        <span className="text-xs text-gray-400">
          Current engine: <span className={clsx('font-semibold', engine === 'vllm' ? 'text-purple-600' : 'text-blue-600')}>
            {info.icon} {info.label}
          </span>
        </span>
      </div>
    </div>
  );
}
