/**
 * DetectionPanel — 개별 탐지 패널 14종 공용 화면 (2026-12-13)
 *
 * 서버(/ai/detection/{panel})가 돌려주는 실제 분석 결과만 그린다. 고정·합성 수치는 없다.
 *  - model 패널: 구성 모델별 p_fake, 앙상블 점수, 모델 카드(held-out 실측)가 허용할 때만 판정
 *  - composite(3-Class): 실제/조작/합성 확률
 *  - signal 패널: 측정값 + 그래프 (확률·판정 없음)
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, BadgeCheck, FileUp, FlaskConical, Info, Loader2, RefreshCw, Ruler, ShieldOff } from 'lucide-react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import api, { getErrorMessage } from '../services/api';

type Meas = { value: number | null; unit: string; desc: string };

interface Component {
  id: string; repo: string; revision: string; license: string; arch: string; input: string; installed: boolean;
}

interface PanelInfo {
  panel: string; title: string; kind: 'model' | 'composite' | 'signal'; media: string[]; desc: string;
  state: 'READY' | 'SCORE_ONLY' | 'MEASUREMENT_ONLY' | 'MODEL_NOT_INSTALLED';
  components: Component[]; missing: string[]; model_card: any | null;
  results: any[]; total: number;
}

const ACCEPT: Record<string, string> = {
  image: 'image/*', video: 'video/*', audio: 'audio/*',
};
const MEDIA_KO: Record<string, string> = { image: '이미지', video: '영상', audio: '음성' };
const COLORS = ['#6366f1', '#ef4444', '#10b981', '#f59e0b', '#06b6d4', '#a855f7'];

const STATE_BADGE: Record<string, { label: string; cls: string; icon: any }> = {
  READY: { label: '판정 가능 (실측 기준 충족)', cls: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300', icon: BadgeCheck },
  SCORE_ONLY: { label: '점수만 표시 — 판정 꺼짐', cls: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300', icon: AlertTriangle },
  MEASUREMENT_ONLY: { label: '측정 전용 — 확률·판정 없음', cls: 'bg-sky-100 text-sky-800 dark:bg-sky-900/30 dark:text-sky-300', icon: Ruler },
  MODEL_NOT_INSTALLED: { label: '모델 미설치 — 판정 불가', cls: 'bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-300', icon: ShieldOff },
};

const VERDICT_CLS: Record<string, string> = {
  FAKE: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  SYNTHETIC: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  MANIPULATED: 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-300',
  REAL: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300',
  UNCERTAIN: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300',
};

const fmt = (v: any, d = 3) => (v === null || v === undefined || Number.isNaN(v) ? '—' : typeof v === 'number' ? v.toFixed(d) : String(v));
const pct = (v: any) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`);

function Card({ title, children, className }: { title?: string; children: any; className?: string }) {
  return (
    <div className={clsx('bg-white dark:bg-gray-800 rounded-xl p-5 shadow-sm border border-gray-200 dark:border-gray-700', className)}>
      {title && <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-200 mb-3">{title}</h3>}
      {children}
    </div>
  );
}

function Bar({ value }: { value: number | null }) {
  if (value === null || value === undefined) return <div className="text-xs text-gray-400">—</div>;
  return (
    <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
      <div className={clsx('h-2 rounded-full', value >= 0.5 ? 'bg-red-500' : 'bg-emerald-500')} style={{ width: `${Math.min(100, value * 100)}%` }} />
    </div>
  );
}

function SignalChart({ chart }: { chart: any }) {
  const data = useMemo(() => {
    if (!chart) return [];
    const xs: number[] = chart.x ?? chart.t ?? [];
    const keys = Object.keys(chart.series ?? {}).length ? Object.keys(chart.series) : Object.keys(chart).filter((k) => !['type', 'title', 'x_label', 't', 'x', 'series'].includes(k));
    const src = chart.series ?? chart;
    return xs.map((x, i) => {
      const row: any = { x };
      keys.forEach((k) => { row[k] = src[k]?.[i]; });
      return row;
    });
  }, [chart]);
  if (!chart || !data.length) return null;
  const keys = Object.keys(data[0]).filter((k) => k !== 'x');
  return (
    <div>
      <p className="text-xs text-gray-500 mb-2">{chart.title}</p>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ left: 0, right: 12, top: 4, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis dataKey="x" tick={{ fontSize: 11 }} label={{ value: chart.x_label ?? '', position: 'insideBottomRight', offset: -2, fontSize: 11 }} />
          <YAxis tick={{ fontSize: 11 }} width={48} />
          <Tooltip />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          {keys.map((k, i) => (
            <Line key={k} type="monotone" dataKey={k} stroke={COLORS[i % COLORS.length]} dot={false} strokeWidth={1.6} connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function AttentionGrid({ att }: { att: any }) {
  if (!att?.grid) return null;
  const g: number[][] = att.grid;
  const n = g.length;
  return (
    <div>
      <p className="text-xs text-gray-500 mb-2">어텐션 롤아웃 ({att.model}, 프레임 {att.frame_index}) — 모델이 주목한 얼굴 영역 (판정 근거의 증명이 아님)</p>
      <div className="grid gap-px bg-gray-300 dark:bg-gray-600 rounded overflow-hidden w-56" style={{ gridTemplateColumns: `repeat(${n}, 1fr)` }}>
        {g.flatMap((row, y) => row.map((v, x) => (
          <div key={`${x}-${y}`} className="aspect-square" title={`(${x},${y}) ${v.toFixed(2)}`}
               style={{ background: `rgba(239,68,68,${0.08 + 0.92 * v})` }} />
        )))}
      </div>
    </div>
  );
}

function ModelCardBox({ info }: { info: PanelInfo }) {
  const c = info.model_card;
  if (info.kind === 'signal') {
    const sep = c?.separability?.measurements;
    const base = c?.real_baseline;
    return (
      <Card title="측정 방법과 한계">
        <p className="text-sm text-gray-600 dark:text-gray-300">{info.desc}</p>
        <p className="text-xs text-gray-500 mt-2">이 패널은 학습 모델 없이 신호를 측정합니다. 측정값만으로 진짜·가짜를 판정하지 않습니다.</p>
        {base?.measurements && (
          <div className="mt-3">
            <p className="text-xs font-semibold text-gray-500 mb-1">실제 인물 영상 기준 범위 — 공개 영상 {base.n_clips}개 구간, {c.evaluated_at} (가짜 영상과 비교한 값이 아님)</p>
            <table className="w-full text-xs">
              <thead><tr className="text-gray-400"><th className="text-left">측정값</th><th className="text-right">5%</th><th className="text-right">중앙값</th><th className="text-right">95%</th></tr></thead>
              <tbody>
                {Object.entries(base.measurements).map(([k, v]: any) => (
                  <tr key={k} className="border-t border-gray-100 dark:border-gray-700">
                    <td className="py-1 font-mono">{k}</td><td className="py-1 text-right">{fmt(v.p5)}</td>
                    <td className="py-1 text-right">{fmt(v.p50)}</td><td className="py-1 text-right">{fmt(v.p95)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {sep && (
          <div className="mt-3">
            <p className="text-xs font-semibold text-gray-500 mb-1">공개 데이터에서 측정값별 분리도 (held-out AUC, 0.5 = 구분 못 함) — {c.evaluated_at}</p>
            <table className="w-full text-xs">
              <tbody>
                {Object.entries(sep).map(([k, v]: any) => (
                  <tr key={k} className="border-t border-gray-100 dark:border-gray-700">
                    <td className="py-1 font-mono">{k}</td><td className="py-1 text-right">{fmt(v.heldout_auc)}</td>
                    <td className="py-1 pl-3 text-gray-500">{v.direction ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    );
  }
  const ho = c?.heldout;
  return (
    <Card title="모델 카드 (공개 데이터 실측)">
      {!c ? (
        <p className="text-sm text-amber-600">아직 실측 평가가 없습니다. 점수는 참고용이며 판정하지 않습니다.</p>
      ) : (
        <div className="space-y-2 text-sm">
          <p className="text-xs text-gray-500">평가일 {c.evaluated_at} · 버전 {c.version} · held-out {ho?.n ?? '—'}건</p>
          {info.kind === 'composite' ? (
            <div className="grid grid-cols-3 gap-2">
              <Stat label="3범주 정확도" value={pct(ho?.argmax_accuracy)} />
              <Stat label="합성 AUC" value={fmt(ho?.auc_synthetic_vs_rest)} />
              <Stat label="조작 AUC" value={fmt(ho?.auc_manipulated_vs_real)} />
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <Stat label="AUC" value={fmt(ho?.auc)} />
              <Stat label="EER" value={pct(ho?.eer)} />
              <Stat label="판정 비율" value={pct(ho?.coverage)} />
              <Stat label="실제→FAKE 오탐" value={pct(ho?.real_fpr)} />
            </div>
          )}
          {c.thresholds && info.kind !== 'composite' && (
            <p className="text-xs text-gray-500">임계값 (tune 분할): FAKE ≥ {c.thresholds.fake_at}, REAL ≤ {c.thresholds.real_at}</p>
          )}
          {!c.verdict_enabled && c.verdict_disabled_reason && (
            <p className="text-xs text-amber-700 dark:text-amber-400">판정 꺼짐: {c.verdict_disabled_reason}</p>
          )}
          {c.limitations?.length > 0 && (
            <ul className="list-disc ml-5 text-xs text-gray-500 space-y-0.5">
              {c.limitations.map((l: string) => <li key={l}>{l}</li>)}
            </ul>
          )}
        </div>
      )}
      <div className="mt-3 border-t border-gray-100 dark:border-gray-700 pt-2">
        <p className="text-xs font-semibold text-gray-500 mb-1">구성 모델</p>
        <ul className="text-xs space-y-1">
          {info.components.map((m) => (
            <li key={m.id} className="flex flex-wrap gap-x-2">
              <span className="font-mono text-gray-800 dark:text-gray-200">{m.repo}</span>
              <span className="text-gray-400">@{m.revision}</span>
              <span className="text-gray-500">{m.arch}</span>
              <span className="text-gray-500">{m.license}</span>
              {!m.installed && <span className="text-red-500">미설치</span>}
              {c?.per_component?.[m.id]?.heldout?.auc != null && <span className="text-indigo-500">AUC {fmt(c.per_component[m.id].heldout.auc)}</span>}
              {c?.excluded_from_ensemble?.includes(m.id) && <span className="text-amber-600">앙상블 제외(평가 데이터로 학습됨)</span>}
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-gray-50 dark:bg-gray-900/40 p-2">
      <p className="text-[11px] text-gray-500">{label}</p>
      <p className="text-base font-bold text-gray-900 dark:text-white">{value}</p>
    </div>
  );
}

function Detail({ r, info }: { r: any; info: PanelInfo }) {
  const names: Record<string, string> = Object.fromEntries(info.components.map((c) => [c.id, c.repo]));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-semibold text-gray-900 dark:text-white">{r.filename}</span>
        <span className="text-gray-500">{MEDIA_KO[r.media_type] ?? r.media_type}</span>
        <span className="text-gray-500">{r.elapsed_s}s</span>
        {r.verdict ? <span className={clsx('px-2 py-0.5 rounded-full text-xs font-semibold', VERDICT_CLS[r.verdict])}>{r.verdict}</span>
          : <span className="text-xs text-gray-500">판정 없음</span>}
      </div>
      {r.verdict_reason && <p className="text-xs text-gray-500">{r.verdict_reason}</p>}
      {r.note && <p className="text-xs text-amber-600 flex items-center gap-1"><Info className="w-3 h-3" />{r.note}</p>}

      {r.probs && (
        <div className="grid grid-cols-3 gap-2 max-w-lg">
          <Stat label="실제" value={pct(r.probs.real)} />
          <Stat label="얼굴 조작" value={pct(r.probs.manipulated)} />
          <Stat label="완전 합성" value={pct(r.probs.synthetic)} />
        </div>
      )}
      {r.score != null && (
        <div className="max-w-lg">
          <div className="flex justify-between text-xs mb-1"><span>앙상블 점수 (가짜 쪽 확률, 보정 전)</span><span className="font-mono">{fmt(r.score)}</span></div>
          <Bar value={r.score} />
        </div>
      )}
      {r.components && (
        <div className="space-y-2 max-w-lg">
          {Object.entries(r.components).map(([k, v]: any) => (
            <div key={k}>
              <div className="flex justify-between text-xs mb-1">
                <span className="font-mono">{names[k] ?? k}</span>
                <span className="font-mono">{v.p_fake == null ? (v.note ?? '—') : fmt(v.p_fake)}</span>
              </div>
              <Bar value={v.p_fake} />
            </div>
          ))}
          {r.faces_found != null && <p className="text-xs text-gray-500">얼굴 검출 {r.faces_found}/{r.frames_used} 프레임</p>}
        </div>
      )}
      <AttentionGrid att={r.attention} />
      {r.measurements && Object.keys(r.measurements).length > 0 && (
        <table className="w-full text-sm">
          <thead><tr className="text-xs text-gray-500 text-left"><th className="py-1">측정값</th><th className="py-1 text-right">값</th><th className="py-1 pl-2">단위</th><th className="py-1 pl-3">뜻</th></tr></thead>
          <tbody>
            {Object.entries(r.measurements as Record<string, Meas>).map(([k, m]) => {
              const b = info.model_card?.real_baseline?.measurements?.[k];
              const out = b && m.value != null && (m.value < b.p5 || m.value > b.p95);
              return (
              <tr key={k} className="border-t border-gray-100 dark:border-gray-700">
                <td className="py-1 font-mono text-xs">{k}{out && <span className="ml-1 text-amber-600" title={`실제 영상 기준 5~95% 범위 ${b.p5} ~ ${b.p95} 밖 — 이상 신호 후보일 뿐 판정 근거가 아님`}>범위 밖</span>}</td>
                <td className="py-1 text-right font-mono">{fmt(m.value, 4)}</td>
                <td className="py-1 pl-2 text-xs text-gray-500">{m.unit}</td>
                <td className="py-1 pl-3 text-xs text-gray-500">{m.desc}</td>
              </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <SignalChart chart={r.chart} />
      {r.events?.length > 0 && (
        <div>
          <p className="text-xs text-gray-500 mb-1">짧은 표정 변화 (최대 50건)</p>
          <div className="flex flex-wrap gap-1">
            {r.events.map((e: any, i: number) => (
              <span key={i} className="text-[11px] px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-700">{e.blendshape} @{e.start_s}s · {e.dur_s}s · +{e.peak}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function DetectionPanel({ panel, icon: Icon = FlaskConical }: { panel: string; icon?: any }) {
  const [info, setInfo] = useState<PanelInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [detail, setDetail] = useState<any | null>(null);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const res = await api.get(`/detection/${panel}`);
      setInfo(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '패널 정보를 불러오지 못했습니다'));
    } finally {
      setLoading(false);
    }
  }, [panel]);

  useEffect(() => { load(); setDetail(null); }, [load]);

  const open = async (id: string) => {
    try {
      const res = await api.get(`/detection/${panel}/${id}`);
      setDetail(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err, '결과를 불러오지 못했습니다'));
    }
  };

  const analyze = async () => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      setBusy(true);
      const res = await api.post(`/detection/${panel}/analyze`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      setDetail(res.data);
      toast.success('분석 완료');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err, '분석 실패'));
    } finally {
      setBusy(false);
    }
  };

  if (loading && !info) {
    return <div className="flex items-center justify-center h-96"><Loader2 className="w-8 h-8 animate-spin text-indigo-500" /></div>;
  }
  if (!info) return null;
  const badge = STATE_BADGE[info.state] ?? STATE_BADGE.MODEL_NOT_INSTALLED;
  const accept = info.media.map((m) => ACCEPT[m]).join(',');

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6 space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <Icon className="w-8 h-8 text-indigo-500 mt-1" />
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{info.title}</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400">{info.desc}</p>
            <div className="flex flex-wrap items-center gap-2 mt-2">
              <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium', badge.cls)}>
                <badge.icon className="w-3 h-3" />{badge.label}
              </span>
              <span className="text-xs text-gray-500">입력: {info.media.map((m) => MEDIA_KO[m]).join(' · ')}</span>
              <span className="text-xs text-gray-500">종합 판정(VerdictV2)에는 반영되지 않는 개별 분석 도구입니다</span>
            </div>
          </div>
        </div>
        <button onClick={load} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition">
          <RefreshCw className="w-4 h-4" />새로고침
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card title="파일 분석" className="lg:col-span-1">
          {info.state === 'MODEL_NOT_INSTALLED' ? (
            <p className="text-sm text-gray-500">모델이 설치되어 있지 않아 분석할 수 없습니다: {info.missing.join(', ')}</p>
          ) : (
            <div className="space-y-3">
              <label className="flex flex-col items-center justify-center border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-6 cursor-pointer hover:border-indigo-400">
                <FileUp className="w-6 h-6 text-gray-400 mb-2" />
                <span className="text-sm text-gray-600 dark:text-gray-300">{file ? file.name : `${info.media.map((m) => MEDIA_KO[m]).join(' / ')} 파일 선택`}</span>
                <input type="file" accept={accept} className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              <button onClick={analyze} disabled={!file || busy}
                      className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg disabled:opacity-50">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <FlaskConical className="w-4 h-4" />}
                {busy ? '분석 중…' : '분석'}
              </button>
              <p className="text-[11px] text-gray-400">업로드 파일은 분석 직후 서버에서 지워지고 파일 이름과 결과만 남습니다.</p>
            </div>
          )}
        </Card>
        <div className="lg:col-span-2"><ModelCardBox info={info} /></div>
      </div>

      {detail && (
        <Card title="분석 결과">
          <Detail r={detail} info={info} />
        </Card>
      )}

      <Card title={`최근 결과 (${info.total}건)`}>
        {info.results.length === 0 ? (
          <p className="text-sm text-gray-400 py-6 text-center">아직 분석한 파일이 없습니다. 위에서 파일을 올려 분석하십시오.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500">
                <th className="py-2">파일</th><th className="py-2">일시</th>
                <th className="py-2 text-right">{info.kind === 'signal' ? '주요 측정값' : info.kind === 'composite' ? '합성 / 조작' : '점수'}</th>
                <th className="py-2 text-center">판정</th>
              </tr>
            </thead>
            <tbody>
              {info.results.map((r) => {
                const firstMeas = r.measurements ? Object.entries(r.measurements).slice(0, 2).map(([k, v]: any) => `${k}=${fmt(v, 3)}`).join(', ') : '';
                return (
                  <tr key={r.id} onClick={() => open(r.id)} className="border-t border-gray-100 dark:border-gray-700 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/40">
                    <td className="py-2 truncate max-w-xs">{r.filename}</td>
                    <td className="py-2 text-xs text-gray-500">{(r.created_at ?? '').replace('T', ' ').slice(0, 19)}</td>
                    <td className="py-2 text-right font-mono text-xs">
                      {info.kind === 'signal' ? firstMeas : info.kind === 'composite' ? `${fmt(r.scores?.p_synthetic)} / ${fmt(r.scores?.p_manipulated)}` : fmt(r.score)}
                    </td>
                    <td className="py-2 text-center">
                      {r.verdict ? <span className={clsx('px-2 py-0.5 rounded-full text-xs font-semibold', VERDICT_CLS[r.verdict])}>{r.verdict}</span> : <span className="text-xs text-gray-400">—</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
