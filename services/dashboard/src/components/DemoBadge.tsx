import { useEffect, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import api from '../services/api';

/**
 * Phase 0-4 (C-02): pages whose numbers are synthetic showcase data get a DEMO badge.
 * The list is served by the backend (/health/modules → demo_panels) so the UI never
 * disagrees with the API; a static fallback covers the case where the call fails.
 */
const FALLBACK_DEMO_PAGES = [
  '/dm-detection', '/vit-analysis', '/blending-analysis', '/frequency-analysis', '/foundation-models',
  '/temporal-analysis', '/lip-forensics', '/micro-expression', '/gaze-analysis', '/head-pose',
  '/audio-ssl', '/audio-forensics', '/vocoder-id', '/three-class',
];

const ENDPOINT_TO_PAGE: Record<string, string> = {
  '/ai/detection/dm': '/dm-detection',
  '/ai/detection/vit-analysis': '/vit-analysis',
  '/ai/detection/blending-analysis': '/blending-analysis',
  '/ai/detection/frequency-analysis': '/frequency-analysis',
  '/ai/detection/foundation-models': '/foundation-models',
  '/ai/detection/temporal-analysis': '/temporal-analysis',
  '/ai/detection/lip-forensics': '/lip-forensics',
  '/ai/detection/micro-expression': '/micro-expression',
  '/ai/detection/gaze-analysis': '/gaze-analysis',
  '/ai/detection/head-pose': '/head-pose',
  '/ai/detection/audio-ssl': '/audio-ssl',
  '/ai/detection/audio-forensics': '/audio-forensics',
  '/ai/detection/vocoder-id': '/vocoder-id',
  '/ai/detection/three-class': '/three-class',
};

let cachedPages: string[] | null = null;
let cachedMode: string = 'badge';

export default function DemoBadge({ pathname }: { pathname: string }) {
  const [pages, setPages] = useState<string[]>(cachedPages ?? FALLBACK_DEMO_PAGES);
  const [mode, setMode] = useState<string>(cachedMode);

  useEffect(() => {
    if (cachedPages) return;
    api.get('/health/modules')
      .then((r) => {
        const eps: string[] = r.data?.demo_panels ?? [];
        const mapped = eps.map((e) => ENDPOINT_TO_PAGE[e]).filter(Boolean);
        cachedPages = mapped.length ? mapped : FALLBACK_DEMO_PAGES;
        cachedMode = r.data?.demo_panel_mode ?? 'badge';
        setPages(cachedPages);
        setMode(cachedMode);
      })
      .catch(() => { /* keep fallback */ });
  }, []);

  const isDemo = pages.some((p) => pathname === p || pathname.startsWith(p + '/'));
  if (!isDemo) return null;

  return (
    <span
      title="이 페이지의 수치는 실제 모델 추론이 아닌 합성 시연값입니다. 판정·감사·법적 근거로 사용할 수 없습니다."
      className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800"
      data-testid="demo-badge"
    >
      <AlertTriangle className="h-3.5 w-3.5" />
      DEMO · {mode === 'off' ? 'DISABLED' : 'SYNTHETIC DATA'}
    </span>
  );
}
