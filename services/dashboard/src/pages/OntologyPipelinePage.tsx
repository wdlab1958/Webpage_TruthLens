import { useState, useEffect } from 'react';
import {
  GitBranch, Shield, AlertTriangle, CheckCircle, XCircle,
  RefreshCw, Activity, Layers, ArrowRight, Eye,
  Database, Cpu, ChevronDown, ChevronRight, Zap,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

// ============================================================================
// Types
// ============================================================================
interface OntologyStatus {
  ontology_version: string;
  pipeline_order: string[];
  node_count: number;
  module_count: number;
  statekey_count: number;
  swrl_rules: number;
  integrity_check: {
    passed: boolean;
    violations: Violation[];
  };
  runtime_summary: {
    total: number;
    by_severity: Record<string, number>;
    violations: Violation[];
  };
  fusion_weights: Record<string, number>;
}

interface Violation {
  rule_id: string;
  type: string;
  severity: string;
  message: string;
  details?: Record<string, any>;
}

interface Module {
  id: number;
  name: string;
  domain: string;
  file: string;
  node: string;
}

interface Dependency {
  from: string;
  to: string;
  type: string;
}

interface DataFlow {
  node: string;
  reads: string[];
  writes: string[];
}

interface ModulesData {
  modules: Module[];
  dependencies: Dependency[];
  data_flow: DataFlow[];
  modality_requirements: Record<string, string[]>;
}

type Tab = 'pipeline' | 'modules' | 'violations' | 'weights';

// ============================================================================
// Domain color mapping
// ============================================================================
const DOMAIN_COLORS: Record<string, string> = {
  visual: 'bg-blue-500/20 text-blue-700 dark:text-blue-400 border-blue-500/30',
  audio: 'bg-green-500/20 text-green-700 dark:text-green-400 border-green-500/30',
  biological: 'bg-purple-500/20 text-purple-700 dark:text-purple-400 border-purple-500/30',
  temporal: 'bg-orange-500/20 text-orange-700 dark:text-orange-400 border-orange-500/30',
  av_sync: 'bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border-cyan-500/30',
  text: 'bg-yellow-500/20 text-yellow-700 dark:text-yellow-400 border-yellow-500/30',
  metadata: 'bg-gray-500/20 text-gray-600 dark:text-gray-400 border-gray-500/30',
  infra: 'bg-slate-500/20 text-slate-700 dark:text-slate-400 border-slate-500/30',
  tgd: 'bg-violet-500/20 text-violet-700 dark:text-violet-400 border-violet-500/30',
};

const SEVERITY_STYLES: Record<string, string> = {
  CRITICAL: 'bg-red-500/20 text-red-700 dark:text-red-400 border-red-500/50',
  WARNING: 'bg-yellow-500/20 text-yellow-700 dark:text-yellow-400 border-yellow-500/50',
  INFO: 'bg-blue-500/20 text-blue-700 dark:text-blue-400 border-blue-500/50',
};

// ============================================================================
// Main Component
// ============================================================================
export default function OntologyPipelinePage() {
  const [tab, setTab] = useState<Tab>('pipeline');
  const [status, setStatus] = useState<OntologyStatus | null>(null);
  const [modulesData, setModulesData] = useState<ModulesData | null>(null);
  const [loading, setLoading] = useState(true);
  const [expandedNodes, setExpandedNodes] = useState<Set<string>>(new Set());

  const fetchData = async () => {
    setLoading(true);
    try {
      const [statusRes, modulesRes] = await Promise.all([
        api.get('/ai/ontology/status'),
        api.get('/ai/ontology/modules'),
      ]);
      setStatus(statusRes.data);
      setModulesData(modulesRes.data);
    } catch (e: any) {
      toast.error('Failed to load ontology data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  const toggleNode = (node: string) => {
    setExpandedNodes(prev => {
      const next = new Set(prev);
      next.has(node) ? next.delete(node) : next.add(node);
      return next;
    });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <RefreshCw className="w-8 h-8 animate-spin text-blue-700 dark:text-blue-400" />
        <span className="ml-3 text-gray-600 dark:text-gray-400">Loading ontology data...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <GitBranch className="w-7 h-7 text-blue-700 dark:text-blue-400" />
            Ontology Pipeline Validator
          </h1>
          <p className="text-gray-600 dark:text-gray-400 mt-1">
            OWL 2.0 Ontology — 40 Modules / 14 Nodes / 6 SWRL Rules
          </p>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      {/* Summary Cards */}
      {status && (
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
          <SummaryCard icon={<Layers className="w-5 h-5" />} label="Modules" value={status.module_count} color="text-blue-700 dark:text-blue-400" />
          <SummaryCard icon={<GitBranch className="w-5 h-5" />} label="Nodes" value={status.node_count} color="text-green-700 dark:text-green-400" />
          <SummaryCard icon={<Database className="w-5 h-5" />} label="StateKeys" value={status.statekey_count} color="text-purple-700 dark:text-purple-400" />
          <SummaryCard icon={<Shield className="w-5 h-5" />} label="SWRL Rules" value={status.swrl_rules} color="text-orange-700 dark:text-orange-400" />
          <SummaryCard
            icon={status.integrity_check.passed ? <CheckCircle className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
            label="Integrity"
            value={status.integrity_check.passed ? 'PASS' : 'FAIL'}
            color={status.integrity_check.passed ? 'text-green-700 dark:text-green-400' : 'text-red-700 dark:text-red-400'}
          />
          <SummaryCard
            icon={<AlertTriangle className="w-5 h-5" />}
            label="Violations"
            value={status.runtime_summary.total}
            color={status.runtime_summary.total > 0 ? 'text-yellow-700 dark:text-yellow-400' : 'text-green-700 dark:text-green-400'}
          />
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-white dark:bg-gray-800 rounded-lg p-1">
        {([
          ['pipeline', 'Pipeline Flow', <GitBranch className="w-4 h-4" key="t1" />],
          ['modules', 'Module Map (40)', <Layers className="w-4 h-4" key="t2" />],
          ['violations', 'SWRL Violations', <AlertTriangle className="w-4 h-4" key="t3" />],
          ['weights', 'Fusion Weights', <Activity className="w-4 h-4" key="t4" />],
        ] as [Tab, string, JSX.Element][]).map(([key, label, icon]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={clsx(
              'flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition',
              tab === key ? 'bg-blue-600 text-white' : 'text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white hover:bg-gray-200 dark:hover:bg-gray-700'
            )}
          >
            {icon} {label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {tab === 'pipeline' && status && modulesData && (
        <PipelineFlowTab status={status} dataFlow={modulesData.data_flow} expandedNodes={expandedNodes} toggleNode={toggleNode} />
      )}
      {tab === 'modules' && modulesData && (
        <ModuleMapTab modules={modulesData.modules} dependencies={modulesData.dependencies} />
      )}
      {tab === 'violations' && status && (
        <ViolationsTab status={status} />
      )}
      {tab === 'weights' && status && (
        <FusionWeightsTab weights={status.fusion_weights} />
      )}
    </div>
  );
}

// ============================================================================
// Summary Card
// ============================================================================
function SummaryCard({ icon, label, value, color }: { icon: JSX.Element; label: string; value: number | string; color: string }) {
  return (
    <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
      <div className={clsx('flex items-center gap-2 mb-1', color)}>
        {icon}
        <span className="text-xs text-gray-600 dark:text-gray-400 uppercase tracking-wide">{label}</span>
      </div>
      <div className={clsx('text-2xl font-bold', color)}>{value}</div>
    </div>
  );
}

// ============================================================================
// Pipeline Flow Tab
// ============================================================================
function PipelineFlowTab({ status: _status, dataFlow, expandedNodes, toggleNode }: {
  status: OntologyStatus; dataFlow: DataFlow[]; expandedNodes: Set<string>; toggleNode: (n: string) => void;
}) {
  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <GitBranch className="w-5 h-5 text-blue-700 dark:text-blue-400" />
          Corrected Pipeline Order (Ontology V-1/V-2 Applied)
        </h3>
        <div className="space-y-2">
          {dataFlow.map((node, i) => {
            const isExpanded = expandedNodes.has(node.node);
            return (
              <div key={node.node}>
                <div
                  className="flex items-center gap-3 p-3 bg-gray-100 dark:bg-gray-900 rounded-lg cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-700 transition"
                  onClick={() => toggleNode(node.node)}
                >
                  <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-sm font-bold">
                    {i + 1}
                  </div>
                  <div className="flex-1">
                    <span className="text-gray-900 dark:text-white font-mono text-sm">{node.node}</span>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-gray-500">
                    <span className="text-green-700 dark:text-green-400">R:{node.reads.length}</span>
                    <span className="text-orange-700 dark:text-orange-400">W:{node.writes.length}</span>
                  </div>
                  {isExpanded ? <ChevronDown className="w-4 h-4 text-gray-600 dark:text-gray-400" /> : <ChevronRight className="w-4 h-4 text-gray-600 dark:text-gray-400" />}
                </div>
                {isExpanded && (
                  <div className="ml-11 mt-1 p-3 bg-gray-50 dark:bg-gray-900/50 rounded-lg border border-gray-200 dark:border-gray-700 text-xs">
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <span className="text-green-700 dark:text-green-400 font-semibold">Reads:</span>
                        <div className="mt-1 space-y-1">
                          {node.reads.map(k => (
                            <span key={k} className="inline-block mr-2 px-2 py-0.5 bg-green-50 dark:bg-green-900/30 text-green-700 dark:text-green-400 rounded font-mono">{k}</span>
                          ))}
                        </div>
                      </div>
                      <div>
                        <span className="text-orange-700 dark:text-orange-400 font-semibold">Writes:</span>
                        <div className="mt-1 space-y-1">
                          {node.writes.map(k => (
                            <span key={k} className="inline-block mr-2 px-2 py-0.5 bg-orange-50 dark:bg-orange-900/30 text-orange-700 dark:text-orange-400 rounded font-mono">{k}</span>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
                {i < dataFlow.length - 1 && (
                  <div className="flex justify-center py-1">
                    <ArrowRight className="w-4 h-4 text-gray-600 rotate-90" />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// Module Map Tab
// ============================================================================
function ModuleMapTab({ modules, dependencies }: { modules: Module[]; dependencies: Dependency[] }) {
  const domains = [...new Set(modules.map(m => m.domain))];

  return (
    <div className="space-y-6">
      {/* Module Grid by Domain */}
      {domains.map(domain => {
        const domainModules = modules.filter(m => m.domain === domain);
        const colorClass = DOMAIN_COLORS[domain] || DOMAIN_COLORS.visual;
        return (
          <div key={domain} className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
            <h3 className="text-md font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
              <Cpu className="w-4 h-4 text-blue-700 dark:text-blue-400" />
              {domain.toUpperCase()} ({domainModules.length} modules)
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2">
              {domainModules.map(m => (
                <div key={m.id} className={clsx('border rounded-lg p-3 text-xs', colorClass)}>
                  <div className="flex items-center justify-between">
                    <span className="font-bold">#{m.id}</span>
                    <span className="font-mono opacity-60">{m.node}</span>
                  </div>
                  <div className="mt-1 font-medium">{m.name}</div>
                  <div className="mt-1 font-mono opacity-50 text-[10px] truncate">{m.file}</div>
                </div>
              ))}
            </div>
          </div>
        );
      })}

      {/* Dependencies */}
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-md font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
          <Zap className="w-4 h-4 text-yellow-700 dark:text-yellow-400" />
          Cross-Module Dependencies ({dependencies.length})
        </h3>
        <div className="space-y-2">
          {dependencies.map((dep, i) => (
            <div key={i} className="flex items-center gap-3 p-2 bg-gray-100 dark:bg-gray-900 rounded-lg text-sm">
              <span className="text-blue-700 dark:text-blue-400 font-medium">{dep.from}</span>
              <ArrowRight className="w-4 h-4 text-gray-500" />
              <span className="text-green-700 dark:text-green-400 font-medium">{dep.to}</span>
              <span className="ml-auto text-gray-500 text-xs">{dep.type}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// Violations Tab
// ============================================================================
function ViolationsTab({ status }: { status: OntologyStatus }) {
  const allViolations = [
    ...status.integrity_check.violations,
    ...status.runtime_summary.violations,
  ];

  return (
    <div className="space-y-4">
      {/* SWRL Rule Status */}
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <Shield className="w-5 h-5 text-orange-700 dark:text-orange-400" />
          SWRL Rule Status
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {[
            { id: 'SWRL-1', name: 'Single Point of Failure', desc: 'Active modality count check' },
            { id: 'SWRL-2', name: 'StateKey Order', desc: 'Read-write ordering verification' },
            { id: 'SWRL-3', name: 'VLM Hallucination', desc: 'Uniform score detection' },
            { id: 'SWRL-4', name: 'Circular Dependency', desc: 'DFS cycle detection' },
            { id: 'SWRL-5', name: 'Modality Requirements', desc: 'Required modality availability' },
            { id: 'SWRL-6', name: 'Weight Normalization', desc: 'Fusion weight sum = 1.0' },
          ].map(rule => {
            const violated = allViolations.some(v => v.rule_id === rule.id);
            return (
              <div key={rule.id} className={clsx(
                'border rounded-lg p-3',
                violated ? 'bg-red-50 dark:bg-red-900/20 border-red-500/50' : 'bg-green-50 dark:bg-green-900/10 border-green-500/30'
              )}>
                <div className="flex items-center justify-between">
                  <span className="text-gray-900 dark:text-white font-mono text-sm font-bold">{rule.id}</span>
                  {violated
                    ? <XCircle className="w-4 h-4 text-red-700 dark:text-red-400" />
                    : <CheckCircle className="w-4 h-4 text-green-700 dark:text-green-400" />
                  }
                </div>
                <div className="text-sm text-gray-900 dark:text-white mt-1">{rule.name}</div>
                <div className="text-xs text-gray-600 dark:text-gray-400 mt-0.5">{rule.desc}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Violation Log */}
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-yellow-700 dark:text-yellow-400" />
          Violation Log ({allViolations.length})
        </h3>
        {allViolations.length === 0 ? (
          <div className="text-center py-8 text-gray-500">
            <CheckCircle className="w-12 h-12 mx-auto mb-2 text-green-700 dark:text-green-400" />
            <p className="text-green-700 dark:text-green-400 font-medium">All SWRL rules pass — no violations detected</p>
          </div>
        ) : (
          <div className="space-y-2">
            {allViolations.map((v, i) => (
              <div key={i} className={clsx('border rounded-lg p-3', SEVERITY_STYLES[v.severity] || SEVERITY_STYLES.INFO)}>
                <div className="flex items-center gap-2 text-sm">
                  <span className="font-mono font-bold">{v.rule_id}</span>
                  <span className="px-2 py-0.5 rounded text-xs font-semibold bg-black/20">{v.severity}</span>
                  <span className="font-medium">{v.type}</span>
                </div>
                <p className="text-sm mt-1 opacity-80">{v.message}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Severity Summary */}
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-md font-semibold text-gray-900 dark:text-white mb-3">Severity Breakdown</h3>
        <div className="flex gap-6">
          {Object.entries(status.runtime_summary.by_severity).map(([sev, count]) => (
            <div key={sev} className="text-center">
              <div className={clsx('text-2xl font-bold', {
                'text-red-700 dark:text-red-400': sev === 'CRITICAL',
                'text-yellow-700 dark:text-yellow-400': sev === 'WARNING',
                'text-blue-700 dark:text-blue-400': sev === 'INFO',
              })}>{count}</div>
              <div className="text-xs text-gray-600 dark:text-gray-400">{sev}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// Fusion Weights Tab
// ============================================================================
function FusionWeightsTab({ weights }: { weights: Record<string, number> }) {
  const maxWeight = Math.max(...Object.values(weights));
  const total = Object.values(weights).reduce((a, b) => a + b, 0);

  const WEIGHT_COLORS: Record<string, string> = {
    visual: 'bg-blue-500',
    audio: 'bg-green-500',
    biological: 'bg-purple-500',
    av_sync: 'bg-cyan-500',
    few_shot: 'bg-orange-500',
    ocr_text: 'bg-yellow-500',
  };

  return (
    <div className="space-y-4">
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <Activity className="w-5 h-5 text-purple-700 dark:text-purple-400" />
          Base Fusion Weights (SWRL-6 Validated)
        </h3>
        <div className="space-y-3">
          {Object.entries(weights).map(([key, weight]) => (
            <div key={key} className="flex items-center gap-4">
              <div className="w-28 text-sm text-gray-700 dark:text-gray-300 font-medium">{key}</div>
              <div className="flex-1 h-8 bg-gray-100 dark:bg-gray-900 rounded-lg overflow-hidden relative">
                <div
                  className={clsx('h-full rounded-lg transition-all duration-500', WEIGHT_COLORS[key] || 'bg-gray-500')}
                  style={{ width: `${(weight / maxWeight) * 100}%` }}
                />
                <span className="absolute inset-0 flex items-center justify-center text-gray-900 dark:text-white text-sm font-bold">
                  {(weight * 100).toFixed(0)}%
                </span>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-4 pt-3 border-t border-gray-200 dark:border-gray-700 flex items-center justify-between">
          <span className="text-gray-600 dark:text-gray-400 text-sm">Total Weight Sum</span>
          <span className={clsx(
            'font-bold text-lg',
            Math.abs(total - 1.0) < 0.01 ? 'text-green-700 dark:text-green-400' : 'text-red-700 dark:text-red-400'
          )}>
            {total.toFixed(2)}
            {Math.abs(total - 1.0) < 0.01
              ? <CheckCircle className="w-4 h-4 inline ml-2" />
              : <XCircle className="w-4 h-4 inline ml-2" />
            }
          </span>
        </div>
      </div>

      {/* Confidence Caps */}
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <h3 className="text-md font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
          <Eye className="w-4 h-4 text-orange-700 dark:text-orange-400" />
          Confidence Caps (SWRL-1)
        </h3>
        <div className="grid grid-cols-3 gap-4 text-center">
          <div className="p-3 bg-red-50 dark:bg-red-900/20 border border-red-500/30 rounded-lg">
            <div className="text-2xl font-bold text-red-700 dark:text-red-400">60%</div>
            <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">1 Modality Active</div>
          </div>
          <div className="p-3 bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-500/30 rounded-lg">
            <div className="text-2xl font-bold text-yellow-700 dark:text-yellow-400">75%</div>
            <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">2 Modalities Active</div>
          </div>
          <div className="p-3 bg-green-50 dark:bg-green-900/20 border border-green-500/30 rounded-lg">
            <div className="text-2xl font-bold text-green-700 dark:text-green-400">100%</div>
            <div className="text-xs text-gray-600 dark:text-gray-400 mt-1">3+ Modalities Active</div>
          </div>
        </div>
      </div>
    </div>
  );
}
