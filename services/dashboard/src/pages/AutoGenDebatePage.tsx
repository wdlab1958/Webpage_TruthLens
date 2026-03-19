import { useState, useEffect } from 'react';
import {
  MessageSquare, Users, Shield, ChevronDown,
  Save, RefreshCw,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../services/api';
import clsx from 'clsx';

interface DebateAgent {
  name: string;
  system_message: string;
}

interface DebateHistoryItem {
  job_id: string;
  date: string;
  initial_score: number;
  debate_verdict: string;
  debate_confidence: number;
  rounds: number;
  transcript?: { agent: string; message: string }[];
}

export default function AutoGenDebatePage() {
  const [loading, setLoading] = useState(false);

  // Config state
  const [modelName, setModelName] = useState('llama3.2:3b');
  const [maxRounds, setMaxRounds] = useState(3);
  const [thresholdLow, setThresholdLow] = useState(0.35);
  const [thresholdHigh, setThresholdHigh] = useState(0.65);
  const [alwaysDebate, setAlwaysDebate] = useState(false);
  const [debateMode, setDebateMode] = useState<'1v1' | 'group'>('1v1');

  // 1v1 agents
  const [prosecutor, setProsecutor] = useState<DebateAgent>({
    name: 'Prosecutor',
    system_message: 'You are the Prosecutor in a deepfake detection debate. Your role is to argue that the media content is FAKE.',
  });
  const [defense, setDefense] = useState<DebateAgent>({
    name: 'Defense Attorney',
    system_message: 'You are the Defense Attorney in a deepfake detection debate. Your role is to argue that the media content is REAL.',
  });
  const [judge, setJudge] = useState<DebateAgent>({
    name: 'Judge',
    system_message: 'You are the Judge presiding over a deepfake detection debate. After hearing arguments, render a final verdict.',
  });

  // Group chat agents
  const [groupAgents, setGroupAgents] = useState<Record<string, DebateAgent>>({
    visual_prosecutor: { name: 'Visual_Prosecutor', system_message: 'Focus on visual evidence of manipulation. Argue FAKE.' },
    audio_prosecutor: { name: 'Audio_Prosecutor', system_message: 'Focus on audio evidence of manipulation. Argue FAKE.' },
    bio_prosecutor: { name: 'Bio_Prosecutor', system_message: 'Focus on biological signal evidence. Argue FAKE.' },
    visual_defense: { name: 'Visual_Defense', system_message: 'Challenge visual evidence, explain normal artifacts.' },
    audio_defense: { name: 'Audio_Defense', system_message: 'Challenge audio evidence, explain normal variations.' },
    bio_defense: { name: 'Bio_Defense', system_message: 'Challenge biological evidence, explain normal physiology.' },
  });

  // History
  const [history, setHistory] = useState<DebateHistoryItem[]>([]);
  const [expandedRow, setExpandedRow] = useState<string | null>(null);

  useEffect(() => {
    loadConfig();
    loadHistory();
  }, []);

  const loadConfig = async () => {
    try {
      const res = await api.get('/autogen/config');
      const d = res.data;
      if (d.model_name) setModelName(d.model_name);
      if (d.max_rounds) setMaxRounds(d.max_rounds);
      if (d.debate_threshold_low !== undefined) setThresholdLow(d.debate_threshold_low);
      if (d.debate_threshold_high !== undefined) setThresholdHigh(d.debate_threshold_high);
      if (d.always_debate !== undefined) setAlwaysDebate(d.always_debate);
      if (d.debate_mode) setDebateMode(d.debate_mode);
      if (d.agents?.prosecutor) setProsecutor(d.agents.prosecutor);
      if (d.agents?.defense) setDefense(d.agents.defense);
      if (d.agents?.judge) setJudge(d.agents.judge);
      if (d.groupchat_agents) setGroupAgents(d.groupchat_agents);
    } catch { /* ignore */ }
  };

  const loadHistory = async () => {
    try {
      const res = await api.get('/debate/history');
      setHistory(res.data.items || []);
    } catch { /* ignore */ }
  };

  // Save confirmation report
  const [saveReport, setSaveReport] = useState<{
    saved_at: string; status: string; model: string; mode: string;
    max_rounds: number; agents_count: number; threshold_range: string;
    always_debate: boolean;
  } | null>(null);

  const saveConfig = async () => {
    setLoading(true);
    setSaveReport(null);
    try {
      const configData = {
        enabled: true,
        model_name: modelName,
        max_rounds: maxRounds,
        debate_threshold_low: thresholdLow,
        debate_threshold_high: thresholdHigh,
        always_debate: alwaysDebate,
        debate_mode: debateMode,
        agents: { prosecutor, defense, judge },
        groupchat_agents: groupAgents,
      };
      const res = await api.put('/autogen/config', configData);
      toast.success('AutoGen configuration saved');
      setSaveReport({
        saved_at: new Date().toISOString(),
        status: res.status === 200 ? 'success' : 'warning',
        model: modelName,
        mode: debateMode,
        max_rounds: maxRounds,
        agents_count: debateMode === '1v1' ? 3 : Object.keys(groupAgents).length + 1,
        threshold_range: `${thresholdLow.toFixed(2)} ~ ${thresholdHigh.toFixed(2)}`,
        always_debate: alwaysDebate,
      });
    } catch {
      toast.error('Failed to save configuration');
    } finally {
      setLoading(false);
    }
  };

  const renderAgentCard = (
    label: string,
    agent: DebateAgent,
    onChange: (a: DebateAgent) => void,
  ) => (
    <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
      <h4 className="text-sm font-semibold text-gray-700 mb-3">{label}</h4>
      <div className="space-y-2">
        <div>
          <label className="text-xs text-gray-500 block mb-1">Name</label>
          <input
            type="text"
            value={agent.name}
            onChange={(e) => onChange({ ...agent, name: e.target.value })}
            className="w-full border rounded-lg px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="text-xs text-gray-500 block mb-1">System Message</label>
          <textarea
            value={agent.system_message}
            onChange={(e) => onChange({ ...agent, system_message: e.target.value })}
            rows={3}
            className="w-full border rounded-lg px-3 py-1.5 text-sm"
          />
        </div>
      </div>
    </div>
  );

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <MessageSquare className="w-7 h-7 text-primary-600" />
        <h1 className="text-2xl font-bold text-gray-900">AutoGen Debate System</h1>
      </div>

      {/* Configuration */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-800 mb-4">Debate Configuration</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <div>
            <label className="text-sm text-gray-600 block mb-1">Model Name</label>
            <input type="text" value={modelName} onChange={(e) => setModelName(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Max Rounds</label>
            <input type="number" value={maxRounds} onChange={(e) => setMaxRounds(parseInt(e.target.value) || 3)} min={1} max={10} className="w-full border rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Debate Mode</label>
            <select value={debateMode} onChange={(e) => setDebateMode(e.target.value as '1v1' | 'group')} className="w-full border rounded-lg px-3 py-2 text-sm">
              <option value="1v1">1v1 (Prosecutor vs Defense)</option>
              <option value="group">Group Chat (6 agents)</option>
            </select>
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Threshold Low: {thresholdLow.toFixed(2)}</label>
            <input type="range" min="0" max="0.5" step="0.05" value={thresholdLow} onChange={(e) => setThresholdLow(parseFloat(e.target.value))} className="w-full" />
          </div>
          <div>
            <label className="text-sm text-gray-600 block mb-1">Threshold High: {thresholdHigh.toFixed(2)}</label>
            <input type="range" min="0.5" max="1" step="0.05" value={thresholdHigh} onChange={(e) => setThresholdHigh(parseFloat(e.target.value))} className="w-full" />
          </div>
          <label className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
            <input type="checkbox" checked={alwaysDebate} onChange={(e) => setAlwaysDebate(e.target.checked)} className="rounded text-primary-600" />
            <span className="text-sm text-gray-700">Always Debate</span>
          </label>
        </div>
        <p className="text-xs text-gray-400 mt-3">
          Debate activates when fusion score is between {thresholdLow.toFixed(2)} and {thresholdHigh.toFixed(2)} (ambiguous range).
        </p>
      </div>

      {/* Agents */}
      {debateMode === '1v1' ? (
        <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
            <Users className="w-5 h-5 text-primary-600" />
            1v1 Debate Agents
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {renderAgentCard('Prosecutor', prosecutor, setProsecutor)}
            {renderAgentCard('Defense Attorney', defense, setDefense)}
            {renderAgentCard('Judge', judge, setJudge)}
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mb-4">
            <Users className="w-5 h-5 text-primary-600" />
            Group Chat Agents
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {Object.entries(groupAgents).map(([key, agent]) => (
              <div key={key}>
                {renderAgentCard(
                  agent.name,
                  agent,
                  (updated) => setGroupAgents({ ...groupAgents, [key]: updated }),
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <button onClick={saveConfig} disabled={loading} className="flex items-center gap-2 px-6 py-2.5 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium mb-4">
        <Save className="w-4 h-4" />
        Save Configuration
      </button>

      {/* Save Confirmation Report */}
      {saveReport && (
        <div className="bg-green-50 border border-green-200 rounded-xl p-5 mb-8">
          <h3 className="text-sm font-bold text-green-800 flex items-center gap-2 mb-3">
            <Shield className="w-4 h-4" />
            설정 저장 완료 리포트
          </h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
            <div className="bg-white rounded-lg p-2 border border-green-100">
              <span className="text-xs text-gray-500 block">저장 시각</span>
              <span className="font-medium">{new Date(saveReport.saved_at).toLocaleString()}</span>
            </div>
            <div className="bg-white rounded-lg p-2 border border-green-100">
              <span className="text-xs text-gray-500 block">모델</span>
              <span className="font-medium font-mono">{saveReport.model}</span>
            </div>
            <div className="bg-white rounded-lg p-2 border border-green-100">
              <span className="text-xs text-gray-500 block">모드 / 에이전트</span>
              <span className="font-medium">{saveReport.mode === '1v1' ? '1v1' : 'Group'} ({saveReport.agents_count}명)</span>
            </div>
            <div className="bg-white rounded-lg p-2 border border-green-100">
              <span className="text-xs text-gray-500 block">토론 범위</span>
              <span className="font-medium">{saveReport.threshold_range} ({saveReport.max_rounds}R)</span>
            </div>
          </div>
          <p className="text-xs text-green-600 mt-2">
            {saveReport.always_debate ? '상시 토론 활성화 — 모든 분석에서 자동 토론 수행' : `융합 점수 ${saveReport.threshold_range} 범위에서 자동 토론 트리거`}
          </p>
        </div>
      )}

      {/* Debate History */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-800 flex items-center gap-2">
            <Shield className="w-5 h-5 text-primary-600" />
            Debate History
          </h2>
          <button onClick={loadHistory} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
        {history.length === 0 ? (
          <p className="text-sm text-gray-400 py-8 text-center">No debate history yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Job ID</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Date</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Initial Score</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Verdict</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Confidence</th>
                <th className="text-left py-2 px-3 text-gray-500 font-medium">Rounds</th>
                <th className="w-8"></th>
              </tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.job_id} className="border-b hover:bg-gray-50">
                  <td className="py-2 px-3 font-mono text-xs">{item.job_id}</td>
                  <td className="py-2 px-3">{new Date(item.date).toLocaleString()}</td>
                  <td className="py-2 px-3">{(item.initial_score * 100).toFixed(0)}%</td>
                  <td className="py-2 px-3">
                    <span className={clsx(
                      'px-2 py-0.5 rounded text-xs font-medium',
                      item.debate_verdict === 'FAKE' ? 'bg-red-100 text-red-700' :
                      item.debate_verdict === 'REAL' ? 'bg-green-100 text-green-700' :
                      'bg-yellow-100 text-yellow-700',
                    )}>
                      {item.debate_verdict}
                    </span>
                  </td>
                  <td className="py-2 px-3">{(item.debate_confidence * 100).toFixed(0)}%</td>
                  <td className="py-2 px-3">{item.rounds}</td>
                  <td className="py-2 px-3">
                    {item.transcript && (
                      <button onClick={() => setExpandedRow(expandedRow === item.job_id ? null : item.job_id)}>
                        <ChevronDown className={clsx('w-4 h-4 transition-transform', expandedRow === item.job_id && 'rotate-180')} />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {expandedRow && (
          <div className="mt-4 p-4 bg-gray-50 rounded-lg border">
            <h4 className="text-sm font-semibold text-gray-700 mb-3">Debate Transcript</h4>
            <div className="space-y-3">
              {history
                .find((h) => h.job_id === expandedRow)
                ?.transcript?.map((t, i) => (
                  <div key={i} className="flex gap-3">
                    <span className={clsx(
                      'text-xs font-semibold px-2 py-0.5 rounded h-fit',
                      t.agent === 'Prosecutor' ? 'bg-red-100 text-red-700' :
                      t.agent === 'Defense' ? 'bg-blue-100 text-blue-700' :
                      'bg-purple-100 text-purple-700',
                    )}>
                      {t.agent}
                    </span>
                    <p className="text-sm text-gray-700">{t.message}</p>
                  </div>
                ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
