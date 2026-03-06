import { useState, useEffect } from 'react';
import {
  Brain, Settings, Cpu, Activity, Users, Sliders,
  GitBranch, Network, Save,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

const PIPELINE_NODES = [
  { id: 'preprocess', label: 'Preprocess' },
  { id: 'visual', label: 'Visual Analysis' },
  { id: 'audio', label: 'Audio Analysis' },
  { id: 'biological', label: 'Biological Signals' },
  { id: 'fusion', label: 'Fusion' },
  { id: 'autogen_debate', label: 'AutoGen Debate' },
  { id: 'xai', label: 'Explainability (XAI)' },
  { id: 'verdict', label: 'Verdict' },
  { id: 'c2pa', label: 'C2PA Provenance' },
  { id: 'synthid', label: 'SynthID Detection' },
  { id: 'forensic', label: 'Forensic Logging' },
  { id: 'tracking_report', label: 'Tracking Report' },
];

const DEFAULT_EXPERTS: Record<string, { role: string; goal: string; backstory: string }> = {
  visual_forensics_expert: {
    role: 'Visual Forensics Expert',
    goal: 'Analyze visual artifacts, face manipulation traces, GAN fingerprints, and compression anomalies',
    backstory: 'Senior digital forensics analyst specializing in visual media authentication with 15 years of experience.',
  },
  audio_forensics_expert: {
    role: 'Audio Forensics Expert',
    goal: 'Analyze audio signals for voice cloning, TTS artifacts, and audio-visual synchronization anomalies',
    backstory: 'Audio forensics specialist with expertise in speech synthesis detection.',
  },
  biometric_analyst: {
    role: 'Biometric Analyst',
    goal: 'Evaluate biological signals including rPPG heart rate, eye blink patterns, and physiological consistency',
    backstory: 'Biometric signal analyst specializing in remote physiological measurement.',
  },
  ocr_document_expert: {
    role: 'OCR/Document Forensics Expert',
    goal: 'Analyze text overlays, subtitles, document authenticity, and font consistency',
    backstory: 'Document forensics and text analysis specialist.',
  },
  av_sync_expert: {
    role: 'Audio-Visual Sync Expert',
    goal: 'Analyze lip-sync accuracy, speaker consistency, and cross-modal coherence',
    backstory: 'Expert in audio-visual synchronization analysis.',
  },
  chief_analyst: {
    role: 'Chief Analyst',
    goal: 'Synthesize all expert analyses into a final verdict with confidence score and evidence chain',
    backstory: 'Lead analyst responsible for final determination, weighing all evidence sources.',
  },
};

type Tab = 'pipeline' | 'experts' | 'fusion';

export default function AgentSettingsPage() {
  const [tab, setTab] = useState<Tab>('pipeline');
  const [loading, setLoading] = useState(false);

  // Pipeline state
  const [enableCheckpoint, setEnableCheckpoint] = useState(false);
  const [humanReview, setHumanReview] = useState(false);
  const [humanReviewThreshold, setHumanReviewThreshold] = useState(0.4);
  const [enabledNodes, setEnabledNodes] = useState<Record<string, boolean>>(
    Object.fromEntries(PIPELINE_NODES.map((n) => [n.id, true])),
  );

  // CrewAI state
  const [processMode, setProcessMode] = useState('sequential');
  const [maxIter, setMaxIter] = useState(3);
  const [verbose, setVerbose] = useState(false);
  const [enableMemory, setEnableMemory] = useState(true);
  const [experts, setExperts] = useState(DEFAULT_EXPERTS);

  // Fusion state
  const [fusionWeights, setFusionWeights] = useState({ visual: 0.35, audio: 0.25, biological: 0.40 });

  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    try {
      const [pipeRes, agentRes] = await Promise.all([
        api.get('/pipeline/config').catch(() => null),
        api.get('/agents/config').catch(() => null),
      ]);
      if (pipeRes?.data) {
        const d = pipeRes.data;
        if (d.enable_checkpoint !== undefined) setEnableCheckpoint(d.enable_checkpoint);
        if (d.human_review !== undefined) setHumanReview(d.human_review);
        if (d.human_review_threshold !== undefined) setHumanReviewThreshold(d.human_review_threshold);
        if (d.fusion_weights) setFusionWeights(d.fusion_weights);
        if (d.nodes) {
          const m: Record<string, boolean> = {};
          d.nodes.forEach((n: any) => { m[n.id] = n.enabled !== false; });
          setEnabledNodes(m);
        }
      }
      if (agentRes?.data) {
        const d = agentRes.data;
        if (d.process_mode) setProcessMode(d.process_mode);
        if (d.max_iter) setMaxIter(d.max_iter);
        if (d.verbose !== undefined) setVerbose(d.verbose);
        if (d.enable_memory !== undefined) setEnableMemory(d.enable_memory);
        if (d.agents) {
          setExperts((prev) => ({ ...prev, ...d.agents }));
        }
      }
    } catch { /* ignore */ }
  };

  const savePipeline = async () => {
    setLoading(true);
    try {
      await api.put('/pipeline/config', {
        enable_checkpoint: enableCheckpoint,
        human_review: humanReview,
        human_review_threshold: humanReviewThreshold,
        fusion_weights: fusionWeights,
      });
      toast.success('Pipeline configuration saved');
    } catch {
      toast.error('Failed to save pipeline config');
    } finally {
      setLoading(false);
    }
  };

  const saveExperts = async () => {
    setLoading(true);
    try {
      await api.put('/agents/config', {
        enabled: true,
        model_name: 'ollama/llama3.2:3b',
        process_mode: processMode,
        max_iter: maxIter,
        verbose,
        enable_memory: enableMemory,
        memory_backend: 'sqlite',
        agents: experts,
      });
      toast.success('Agent configuration saved');
    } catch {
      toast.error('Failed to save agent config');
    } finally {
      setLoading(false);
    }
  };

  const updateWeight = (key: 'visual' | 'audio' | 'biological', val: number) => {
    const remaining = 1.0 - val;
    const others = Object.keys(fusionWeights).filter((k) => k !== key) as ('visual' | 'audio' | 'biological')[];
    const otherTotal = others.reduce((s, k) => s + fusionWeights[k], 0);
    const newWeights = { ...fusionWeights, [key]: val };
    others.forEach((k) => {
      newWeights[k] = otherTotal > 0 ? (fusionWeights[k] / otherTotal) * remaining : remaining / others.length;
    });
    setFusionWeights(newWeights);
  };

  const tabs: { key: Tab; label: string; icon: React.ElementType }[] = [
    { key: 'pipeline', label: 'Pipeline', icon: GitBranch },
    { key: 'experts', label: 'Experts', icon: Users },
    { key: 'fusion', label: 'Fusion', icon: Sliders },
  ];

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Brain className="w-7 h-7 text-primary-600" />
        <h1 className="text-2xl font-bold text-gray-900">Agent Settings</h1>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 bg-gray-100 p-1 rounded-lg w-fit">
        {tabs.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors',
                tab === t.key ? 'bg-white text-primary-700 shadow-sm' : 'text-gray-500 hover:text-gray-700',
              )}
            >
              <Icon className="w-4 h-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Pipeline Tab */}
      {tab === 'pipeline' && (
        <div className="space-y-6">
          {/* LangGraph Settings */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Network className="w-5 h-5 text-primary-600" />
              LangGraph Pipeline Orchestration
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <input type="checkbox" checked={enableCheckpoint} onChange={(e) => setEnableCheckpoint(e.target.checked)} className="rounded text-primary-600" />
                <span className="text-sm text-gray-700">Enable Checkpoint</span>
              </label>
              <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <input type="checkbox" checked={humanReview} onChange={(e) => setHumanReview(e.target.checked)} className="rounded text-primary-600" />
                <span className="text-sm text-gray-700">Human Review</span>
              </label>
              <div className="p-3 bg-gray-50 rounded-lg">
                <label className="text-sm text-gray-700 block mb-1">Review Threshold: {humanReviewThreshold.toFixed(2)}</label>
                <input type="range" min="0" max="1" step="0.05" value={humanReviewThreshold} onChange={(e) => setHumanReviewThreshold(parseFloat(e.target.value))} className="w-full" />
              </div>
            </div>
          </div>

          {/* Node Mapping */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Cpu className="w-5 h-5 text-primary-600" />
              Node-Detection Task Mapping
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
              {PIPELINE_NODES.map((node) => (
                <label
                  key={node.id}
                  className={clsx(
                    'flex items-center gap-3 p-3 rounded-lg border transition-colors cursor-pointer',
                    enabledNodes[node.id] ? 'bg-primary-50 border-primary-300' : 'bg-gray-50 border-gray-200',
                  )}
                >
                  <input
                    type="checkbox"
                    checked={enabledNodes[node.id] ?? true}
                    onChange={(e) => setEnabledNodes({ ...enabledNodes, [node.id]: e.target.checked })}
                    className="rounded text-primary-600"
                  />
                  <span className="text-sm text-gray-700">{node.label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Pipeline Visualization */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Activity className="w-5 h-5 text-primary-600" />
              Pipeline Flow
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              {PIPELINE_NODES.map((node, i) => (
                <div key={node.id} className="flex items-center gap-2">
                  <div
                    className={clsx(
                      'px-3 py-1.5 rounded-lg text-xs font-medium border',
                      enabledNodes[node.id]
                        ? 'bg-primary-100 text-primary-800 border-primary-300'
                        : 'bg-gray-100 text-gray-400 border-gray-200 line-through',
                    )}
                  >
                    {node.label}
                  </div>
                  {i < PIPELINE_NODES.length - 1 && <span className="text-gray-300">→</span>}
                </div>
              ))}
            </div>
          </div>

          {/* Conditional Routing */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <GitBranch className="w-5 h-5 text-primary-600" />
              Conditional Routing Logic
            </h2>
            <div className="space-y-4">
              <div className="p-4 bg-gray-50 rounded-lg">
                <h3 className="text-sm font-semibold text-gray-800 mb-2">route_by_media_type()</h3>
                <div className="grid grid-cols-3 gap-3 text-sm">
                  <div className="p-2 bg-blue-50 rounded border border-blue-200">
                    <span className="font-medium text-blue-800">Video</span>
                    <p className="text-blue-600 text-xs mt-1">→ visual, audio, biological</p>
                  </div>
                  <div className="p-2 bg-green-50 rounded border border-green-200">
                    <span className="font-medium text-green-800">Audio</span>
                    <p className="text-green-600 text-xs mt-1">→ audio</p>
                  </div>
                  <div className="p-2 bg-purple-50 rounded border border-purple-200">
                    <span className="font-medium text-purple-800">Image</span>
                    <p className="text-purple-600 text-xs mt-1">→ visual</p>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="p-4 bg-gray-50 rounded-lg">
                  <h3 className="text-sm font-semibold text-gray-800">route_after_visual()</h3>
                  <p className="text-xs text-gray-500 mt-1">Determines if audio/bio analysis is required based on media type and visual results.</p>
                </div>
                <div className="p-4 bg-gray-50 rounded-lg">
                  <h3 className="text-sm font-semibold text-gray-800">route_after_audio()</h3>
                  <p className="text-xs text-gray-500 mt-1">Determines if biological analysis is needed based on audio results.</p>
                </div>
              </div>
            </div>
          </div>

          <button onClick={savePipeline} disabled={loading} className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium">
            <Save className="w-4 h-4" />
            Save Pipeline Settings
          </button>
        </div>
      )}

      {/* Experts Tab */}
      {tab === 'experts' && (
        <div className="space-y-6">
          {/* CrewAI Global Settings */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Settings className="w-5 h-5 text-primary-600" />
              CrewAI Configuration
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div>
                <label className="text-sm text-gray-600 block mb-1">Process Mode</label>
                <select value={processMode} onChange={(e) => setProcessMode(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm">
                  <option value="sequential">Sequential</option>
                  <option value="hierarchical">Hierarchical</option>
                </select>
              </div>
              <div>
                <label className="text-sm text-gray-600 block mb-1">Max Iterations</label>
                <input type="number" value={maxIter} onChange={(e) => setMaxIter(parseInt(e.target.value) || 3)} min={1} max={10} className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <input type="checkbox" checked={verbose} onChange={(e) => setVerbose(e.target.checked)} className="rounded text-primary-600" />
                <span className="text-sm text-gray-700">Verbose</span>
              </label>
              <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <input type="checkbox" checked={enableMemory} onChange={(e) => setEnableMemory(e.target.checked)} className="rounded text-primary-600" />
                <span className="text-sm text-gray-700">Enable Memory</span>
              </label>
            </div>
          </div>

          {/* Expert Cards */}
          {Object.entries(experts).map(([key, expert]) => (
            <div key={key} className="bg-white rounded-xl border border-gray-200 p-6">
              <h3 className="text-md font-semibold text-gray-800 mb-3">{expert.role}</h3>
              <div className="space-y-3">
                <div>
                  <label className="text-sm text-gray-600 block mb-1">Role</label>
                  <input
                    type="text"
                    value={expert.role}
                    onChange={(e) => setExperts({ ...experts, [key]: { ...expert, role: e.target.value } })}
                    className="w-full border rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-sm text-gray-600 block mb-1">Goal</label>
                  <input
                    type="text"
                    value={expert.goal}
                    onChange={(e) => setExperts({ ...experts, [key]: { ...expert, goal: e.target.value } })}
                    className="w-full border rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-sm text-gray-600 block mb-1">Backstory</label>
                  <textarea
                    value={expert.backstory}
                    onChange={(e) => setExperts({ ...experts, [key]: { ...expert, backstory: e.target.value } })}
                    rows={2}
                    className="w-full border rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </div>
            </div>
          ))}

          <button onClick={saveExperts} disabled={loading} className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium">
            <Save className="w-4 h-4" />
            Save Expert Settings
          </button>
        </div>
      )}

      {/* Fusion Tab */}
      {tab === 'fusion' && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Sliders className="w-5 h-5 text-primary-600" />
              Fusion Weight Configuration
            </h2>
            <p className="text-sm text-gray-500 mb-6">Adjust the weights for each analysis module. Weights must sum to 1.0.</p>
            <div className="space-y-6">
              {(['visual', 'audio', 'biological'] as const).map((key) => (
                <div key={key} className="flex items-center gap-4">
                  <span className="text-sm font-medium text-gray-700 w-24 capitalize">{key}</span>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={fusionWeights[key]}
                    onChange={(e) => updateWeight(key, parseFloat(e.target.value))}
                    className="flex-1"
                  />
                  <span className="text-sm font-mono text-gray-600 w-16 text-right">{(fusionWeights[key] * 100).toFixed(0)}%</span>
                  <div className="w-32 bg-gray-200 rounded-full h-3">
                    <div
                      className={clsx(
                        'h-3 rounded-full',
                        key === 'visual' ? 'bg-blue-500' : key === 'audio' ? 'bg-green-500' : 'bg-purple-500',
                      )}
                      style={{ width: `${fusionWeights[key] * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 p-3 bg-gray-50 rounded-lg text-sm text-gray-600">
              Total: {((fusionWeights.visual + fusionWeights.audio + fusionWeights.biological) * 100).toFixed(0)}%
            </div>
          </div>

          <button onClick={savePipeline} disabled={loading} className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium">
            <Save className="w-4 h-4" />
            Save Fusion Weights
          </button>
        </div>
      )}
    </div>
  );
}
