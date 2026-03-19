import { useState, useEffect } from 'react';
import {
  Brain, Settings, Cpu, Activity, Users, Sliders,
  GitBranch, Network, Save, Shield, Zap, Database, Lock,
  ChevronRight,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

// ============================================================================
// Pipeline nodes — must match LangGraph StateGraph in langgraph_orchestrator.py
// ============================================================================
interface PipelineNode {
  id: string;
  label: string;
  group: 'core' | 'analysis' | 'extended' | 'agent' | 'provenance' | 'v4';
  description: string;
  subTasks?: string[];
}

const PIPELINE_NODES: PipelineNode[] = [
  // Core pipeline
  { id: 'preprocess', label: 'Preprocess', group: 'core',
    description: 'Media loading, frame sampling (MAX_FRAMES=300), audio extraction' },
  { id: 'parallel_analysis', label: 'Parallel Analysis', group: 'analysis',
    description: 'Concurrent analysis via asyncio.gather',
    subTasks: ['Visual (VLM/OpenCV)', 'Audio (MFCC/Spectral)', 'Biological (rPPG/Blink)', 'A/V Sync (Lip-sync)'] },
  { id: 'few_shot', label: 'Few-Shot Learning', group: 'analysis',
    description: 'Adaptive learning from prototype embeddings for novel deepfake types' },
  { id: 'fusion', label: 'Multimodal Fusion', group: 'core',
    description: 'Dynamic weighted fusion with ADAG DER-adjusted weights' },
  // Extended analysis
  { id: 'ocr_text_forensics', label: 'OCR / Text Forensics', group: 'extended',
    description: 'PaddleOCR text extraction + forgery scoring + text consistency' },
  { id: 'cross_modal', label: 'Cross-Modal Verification', group: 'extended',
    description: 'Audio-text, visual-text, temporal text consistency checks' },
  // Multi-agent
  { id: 'autogen_debate', label: 'AutoGen Debate', group: 'agent',
    description: 'Adversarial debate (Prosecutor/Defense/Judge + 6 GroupChat agents)' },
  { id: 'xai', label: 'XAI Explanation', group: 'agent',
    description: 'Explainability generation (template + LLM-enhanced)' },
  { id: 'make_verdict', label: 'Verdict', group: 'agent',
    description: 'CrewAI 12-expert deliberation + threshold fallback',
    subTasks: ['State Validation (PydanticAI)', 'RAG Context (LlamaIndex)', 'Guardrails Pre-check', 'CrewAI Deliberation', 'Guardrails Post-check', 'Structured Output Validation'] },
  // Content provenance
  { id: 'c2pa_analysis', label: 'C2PA Provenance', group: 'provenance',
    description: 'Content Credentials (C2PA) manifest analysis' },
  { id: 'synthid_detection', label: 'SynthID Detection', group: 'provenance',
    description: 'Google SynthID watermark detection' },
  { id: 'forensic_tracking', label: 'Forensic Tracking', group: 'provenance',
    description: 'Digital forensic metadata extraction + distributor tracing' },
  { id: 'generate_tracking_report', label: 'Tracking Report', group: 'provenance',
    description: 'Legal report with tracking score + action recommendations' },
  // v4.0 integration layers (not separate LangGraph nodes but integrated into pipeline)
  { id: 'dspy_optimizer', label: 'DSPy Optimizer', group: 'v4',
    description: '[P0] Automatic prompt tuning for CrewAI/AutoGen agents via eval-driven bootstrapping' },
  { id: 'llamaindex_rag', label: 'LlamaIndex RAG', group: 'v4',
    description: '[P0] Semantic threat intelligence search — 52 deepfake tool knowledge base + past case retrieval' },
  { id: 'handoff_guardrails', label: 'Handoff / Guardrails', group: 'v4',
    description: '[P1] Dynamic agent routing + I/O validation + hallucination detection + E2E tracing' },
  { id: 'structured_output', label: 'PydanticAI Structured Output', group: 'v4',
    description: '[P1] Type-safe agent I/O — ForensicVerdict, ExpertAnalysis Pydantic models' },
  { id: 'a2a_protocol', label: 'A2A Protocol', group: 'v4',
    description: '[P1] Agent-to-Agent distributed architecture — hierarchical agent tree + external agent interop' },
];

// Nodes that are actual LangGraph graph nodes (for flow visualization)
const GRAPH_NODE_IDS = [
  'preprocess', 'parallel_analysis', 'few_shot', 'fusion',
  'ocr_text_forensics', 'cross_modal', 'autogen_debate', 'xai', 'make_verdict',
  'c2pa_analysis', 'synthid_detection', 'forensic_tracking', 'generate_tracking_report',
];

const GROUP_LABELS: Record<string, { label: string; color: string }> = {
  core: { label: 'Core Pipeline', color: 'text-blue-700' },
  analysis: { label: 'Analysis Nodes', color: 'text-green-700' },
  extended: { label: 'Extended Analysis', color: 'text-cyan-700' },
  agent: { label: 'Multi-Agent', color: 'text-purple-700' },
  provenance: { label: 'Content Provenance', color: 'text-orange-700' },
  v4: { label: 'v4.0 Frameworks (P0/P1)', color: 'text-rose-700' },
};

const NODE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  core: { bg: 'bg-blue-50', border: 'border-blue-300', text: 'text-blue-800' },
  analysis: { bg: 'bg-green-50', border: 'border-green-300', text: 'text-green-800' },
  extended: { bg: 'bg-cyan-50', border: 'border-cyan-300', text: 'text-cyan-800' },
  agent: { bg: 'bg-purple-50', border: 'border-purple-300', text: 'text-purple-800' },
  provenance: { bg: 'bg-orange-50', border: 'border-orange-300', text: 'text-orange-800' },
  v4: { bg: 'bg-rose-50', border: 'border-rose-300', text: 'text-rose-800' },
};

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
          setEnabledNodes((prev) => ({ ...prev, ...m }));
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

  const groupIcon = (group: string) => {
    switch (group) {
      case 'v4': return <Zap className="w-3.5 h-3.5 text-rose-500" />;
      case 'agent': return <Brain className="w-3.5 h-3.5 text-purple-500" />;
      case 'provenance': return <Shield className="w-3.5 h-3.5 text-orange-500" />;
      default: return null;
    }
  };

  const tabs: { key: Tab; label: string; icon: React.ElementType }[] = [
    { key: 'pipeline', label: 'Pipeline', icon: GitBranch },
    { key: 'experts', label: 'Experts', icon: Users },
    { key: 'fusion', label: 'Fusion', icon: Sliders },
  ];

  // Group nodes for display
  const groupedNodes = PIPELINE_NODES.reduce<Record<string, PipelineNode[]>>((acc, n) => {
    if (!acc[n.group]) acc[n.group] = [];
    acc[n.group].push(n);
    return acc;
  }, {});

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
                <span className="text-sm text-gray-700">Enable Checkpoint (MemorySaver)</span>
              </label>
              <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <input type="checkbox" checked={humanReview} onChange={(e) => setHumanReview(e.target.checked)} className="rounded text-primary-600" />
                <span className="text-sm text-gray-700">Human-in-the-Loop Review</span>
              </label>
              <div className="p-3 bg-gray-50 rounded-lg">
                <label className="text-sm text-gray-700 block mb-1">Review Threshold: {humanReviewThreshold.toFixed(2)}</label>
                <input type="range" min="0" max="1" step="0.05" value={humanReviewThreshold} onChange={(e) => setHumanReviewThreshold(parseFloat(e.target.value))} className="w-full" />
              </div>
            </div>
          </div>

          {/* Node-Detection Task Mapping (grouped) */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Cpu className="w-5 h-5 text-primary-600" />
              Node-Detection Task Mapping
            </h2>
            <p className="text-xs text-gray-500 mb-4">
              13 LangGraph graph nodes + 5 v4.0 integration layers = 18 pipeline components.
              Toggle individual nodes on/off. Disabled nodes are skipped during analysis.
            </p>
            {Object.entries(groupedNodes).map(([group, nodes]) => {
              const groupInfo = GROUP_LABELS[group] || { label: group, color: 'text-gray-700' };
              const colors = NODE_COLORS[group] || NODE_COLORS.core;
              return (
                <div key={group} className="mb-5">
                  <h3 className={clsx('text-xs font-bold uppercase tracking-wider mb-2', groupInfo.color)}>
                    {groupInfo.label}
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {nodes.map((node) => (
                      <label
                        key={node.id}
                        className={clsx(
                          'flex items-start gap-3 p-3 rounded-lg border transition-colors cursor-pointer',
                          enabledNodes[node.id] ? `${colors.bg} ${colors.border}` : 'bg-gray-50 border-gray-200',
                        )}
                      >
                        <input
                          type="checkbox"
                          checked={enabledNodes[node.id] ?? true}
                          onChange={(e) => setEnabledNodes({ ...enabledNodes, [node.id]: e.target.checked })}
                          className="rounded text-primary-600 mt-0.5"
                        />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            {groupIcon(node.group)}
                            <span className={clsx('text-sm font-medium', enabledNodes[node.id] ? colors.text : 'text-gray-500')}>
                              {node.label}
                            </span>
                          </div>
                          <p className="text-[11px] text-gray-500 mt-0.5 leading-tight">{node.description}</p>
                          {node.subTasks && (
                            <div className="mt-1.5 flex flex-wrap gap-1">
                              {node.subTasks.map((st) => (
                                <span key={st} className="text-[10px] px-1.5 py-0.5 bg-white/70 rounded border border-gray-200 text-gray-600">
                                  {st}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Pipeline Flow Visualization */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
              <Activity className="w-5 h-5 text-primary-600" />
              Pipeline Flow (LangGraph StateGraph)
            </h2>
            <p className="text-xs text-gray-500 mb-3">
              Actual execution order in the compiled StateGraph. Parallel Analysis runs 4 sub-tasks concurrently via asyncio.gather.
              v4.0 frameworks are integrated within Verdict node (not separate graph nodes).
            </p>

            {/* Main flow */}
            <div className="flex flex-wrap items-center gap-1.5 mb-4">
              <span className="text-xs font-mono text-gray-400 mr-1">START</span>
              <ChevronRight className="w-3 h-3 text-gray-300" />
              {GRAPH_NODE_IDS.map((nodeId, i) => {
                const node = PIPELINE_NODES.find((n) => n.id === nodeId);
                if (!node) return null;
                const colors = NODE_COLORS[node.group] || NODE_COLORS.core;
                const enabled = enabledNodes[nodeId] ?? true;
                return (
                  <div key={nodeId} className="flex items-center gap-1.5">
                    <div
                      className={clsx(
                        'px-2.5 py-1 rounded-lg text-[11px] font-medium border whitespace-nowrap',
                        enabled
                          ? `${colors.bg} ${colors.text} ${colors.border}`
                          : 'bg-gray-100 text-gray-400 border-gray-200 line-through',
                      )}
                      title={node.description}
                    >
                      {node.label}
                    </div>
                    {i < GRAPH_NODE_IDS.length - 1 && <ChevronRight className="w-3 h-3 text-gray-300 flex-shrink-0" />}
                  </div>
                );
              })}
              <ChevronRight className="w-3 h-3 text-gray-300" />
              <span className="text-xs font-mono text-gray-400 ml-1">END</span>
            </div>

            {/* Parallel analysis detail */}
            <div className="p-3 bg-green-50 rounded-lg border border-green-200 mb-3">
              <h4 className="text-xs font-bold text-green-800 mb-1.5">Parallel Analysis (asyncio.gather)</h4>
              <div className="flex flex-wrap gap-2">
                {['Visual (VLM/OpenCV)', 'Audio (MFCC/Spectral)', 'Biological (rPPG/Blink)', 'A/V Sync (Lip-sync)'].map((t) => (
                  <span key={t} className="text-[10px] px-2 py-1 bg-white rounded border border-green-200 text-green-700 font-medium">{t}</span>
                ))}
              </div>
            </div>

            {/* Verdict node v4.0 integration detail */}
            <div className="p-3 bg-purple-50 rounded-lg border border-purple-200">
              <h4 className="text-xs font-bold text-purple-800 mb-1.5">Verdict Node — v4.0 Integration Layers</h4>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { label: 'State Validation', icon: Lock, color: 'bg-purple-100 text-purple-700 border-purple-200', tag: 'PydanticAI' },
                  { label: 'RAG Context', icon: Database, color: 'bg-blue-100 text-blue-700 border-blue-200', tag: 'LlamaIndex' },
                  { label: 'Guardrails Pre', icon: Shield, color: 'bg-green-100 text-green-700 border-green-200', tag: 'Handoff' },
                  { label: 'CrewAI Deliberation', icon: Brain, color: 'bg-purple-100 text-purple-700 border-purple-200', tag: '12 experts' },
                  { label: 'Guardrails Post', icon: Shield, color: 'bg-green-100 text-green-700 border-green-200', tag: 'Handoff' },
                  { label: 'Output Validation', icon: Lock, color: 'bg-purple-100 text-purple-700 border-purple-200', tag: 'PydanticAI' },
                  { label: 'RAG Ingest', icon: Database, color: 'bg-blue-100 text-blue-700 border-blue-200', tag: 'LlamaIndex' },
                ].map((step, i) => {
                  const Icon = step.icon;
                  return (
                    <div key={i} className="flex items-center gap-1">
                      <span className={clsx('flex items-center gap-1 text-[10px] px-2 py-1 rounded border font-medium', step.color)}>
                        <Icon className="w-3 h-3" />
                        {step.label}
                        <span className="text-[9px] opacity-60">({step.tag})</span>
                      </span>
                      {i < 6 && <ChevronRight className="w-2.5 h-2.5 text-gray-300" />}
                    </div>
                  );
                })}
              </div>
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
                <h3 className="text-sm font-semibold text-gray-800 mb-2">parallel_analysis_node() — Media Type Routing</h3>
                <div className="grid grid-cols-3 gap-3 text-sm">
                  <div className="p-2 bg-blue-50 rounded border border-blue-200">
                    <span className="font-medium text-blue-800">Video</span>
                    <p className="text-blue-600 text-xs mt-1">visual + audio + biological + av_sync</p>
                  </div>
                  <div className="p-2 bg-green-50 rounded border border-green-200">
                    <span className="font-medium text-green-800">Audio</span>
                    <p className="text-green-600 text-xs mt-1">audio only</p>
                  </div>
                  <div className="p-2 bg-purple-50 rounded border border-purple-200">
                    <span className="font-medium text-purple-800">Image</span>
                    <p className="text-purple-600 text-xs mt-1">visual only</p>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="p-4 bg-gray-50 rounded-lg">
                  <h3 className="text-sm font-semibold text-gray-800">autogen_debate_node()</h3>
                  <p className="text-xs text-gray-500 mt-1">Triggers adversarial debate when fusion_score is in ambiguous range (0.35 ~ 0.65). Skipped if clearly REAL or FAKE.</p>
                </div>
                <div className="p-4 bg-gray-50 rounded-lg">
                  <h3 className="text-sm font-semibold text-gray-800">_get_dynamic_fusion_weights()</h3>
                  <p className="text-xs text-gray-500 mt-1">ADAG DER-based dynamic weight adjustment. High DER reduces that modality&apos;s weight; low DER increases it.</p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="p-4 bg-rose-50 rounded-lg border border-rose-200">
                  <h3 className="text-sm font-semibold text-rose-800 flex items-center gap-1.5">
                    <Zap className="w-3.5 h-3.5" />
                    v4.0 — Handoff Router
                  </h3>
                  <p className="text-xs text-rose-600 mt-1">Dynamic specialist routing based on media_type, fusion_scores, and detected anomalies. Routes to audio/visual/multimodal/forensic/realtime specialists.</p>
                </div>
                <div className="p-4 bg-rose-50 rounded-lg border border-rose-200">
                  <h3 className="text-sm font-semibold text-rose-800 flex items-center gap-1.5">
                    <Database className="w-3.5 h-3.5" />
                    v4.0 — RAG Context Injection
                  </h3>
                  <p className="text-xs text-rose-600 mt-1">LlamaIndex queries 52-tool knowledge base + past cases before CrewAI deliberation. Falls back to legacy ChromaDB RAG if unavailable.</p>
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
            <p className="text-sm text-gray-500 mb-6">
              Base weights for multimodal fusion. These are dynamically adjusted at runtime by ADAG DER results.
              Weights must sum to 1.0.
            </p>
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
            <p className="mt-2 text-xs text-gray-400">
              Note: Additional weights (av_sync, few_shot, ocr_text) are auto-managed by _get_dynamic_fusion_weights() in the orchestrator.
              The DSPy optimizer (P0) can auto-tune these weights via optimize_fusion_weights().
            </p>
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
