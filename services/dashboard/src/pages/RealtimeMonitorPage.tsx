import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Radio,
  Loader2,
  Play,
  Square,
  Wifi,
  WifiOff,
  Activity,
  Clock,
  AlertTriangle,
  Bell,
  Gauge,
  MonitorPlay,
  Camera,
  Mic,
  MicOff,
  CameraOff,
  VideoIcon,
  Sparkles,
  Grid3X3,
  Waves,
  Layers,
  Wand2,
  Cpu,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { getErrorMessage } from '../services/api';
import clsx from 'clsx';

/* ── MediaPipe FaceMesh Tesselation — 468-point triangulated grid ───── */
// Face contour connections
const FACE_OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109];
const LEFT_EYE = [33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246];
const RIGHT_EYE = [362,382,381,380,374,373,390,249,263,466,388,387,386,385,384,398];
const LEFT_EYEBROW = [70,63,105,66,107,55,65,52,53,46];
const RIGHT_EYEBROW = [300,293,334,296,336,285,295,282,283,276];
const LIPS_OUTER = [61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185];
const LIPS_INNER = [78,95,88,178,87,14,317,402,318,324,308,415,310,311,312,13,82,81,80,191];
const NOSE_BRIDGE = [168,6,197,195,5,4,1,19];
const NOSE_BOTTOM = [98,60,75,59,166,219,218,237,44,1,274,457,438,439,399,327];
// Triangulated mesh edges — MediaPipe canonical tesselation (key subset for performance)
const MESH_EDGES: [number,number][] = [
  // Forehead horizontal
  [10,109],[109,67],[67,103],[103,54],[54,21],[21,162],[162,127],
  [10,338],[338,297],[297,332],[332,284],[284,251],[251,389],
  // Forehead to eyes
  [109,69],[69,104],[104,68],[68,71],[71,21],
  [338,299],[299,333],[333,298],[298,301],[301,251],
  // Left eye area
  [33,246],[246,161],[161,160],[160,159],[159,158],[158,157],[157,173],[173,133],
  [33,130],[130,25],[25,110],[110,24],[24,23],[23,22],[22,26],[26,112],
  [130,247],[247,30],[30,29],[29,27],[27,28],[28,56],[56,190],
  // Right eye area
  [362,398],[398,384],[384,385],[385,386],[386,387],[387,388],[388,466],[466,263],
  [362,359],[359,255],[255,339],[339,254],[254,253],[253,252],[252,256],[256,341],
  [359,467],[467,260],[260,259],[259,257],[257,258],[258,286],[286,414],
  // Nose structure
  [168,6],[6,197],[197,195],[195,5],[5,4],[4,1],
  [6,122],[122,196],[196,3],[3,51],[51,45],[45,44],[44,1],
  [6,351],[351,419],[419,248],[248,281],[281,275],[275,274],[274,1],
  // Nose sides
  [45,220],[220,115],[115,48],[48,64],[64,98],
  [275,440],[440,344],[344,278],[278,294],[294,327],
  // Mouth area
  [61,185],[185,40],[40,39],[39,37],[37,0],[0,267],[267,269],[269,270],[270,409],[409,291],
  [61,146],[146,91],[91,181],[181,84],[84,17],[17,314],[314,405],[405,321],[321,375],[375,291],
  [78,191],[191,80],[80,81],[81,82],[82,13],[13,312],[312,311],[311,310],[310,415],[415,308],
  [78,95],[95,88],[88,178],[178,87],[87,14],[14,317],[317,402],[402,318],[318,324],[324,308],
  // Cheeks
  [234,227],[227,116],[116,111],[111,117],[117,118],[118,119],[119,120],[120,121],[121,128],
  [454,447],[447,345],[345,340],[340,346],[346,347],[347,348],[348,349],[349,350],[350,357],
  // Jaw
  [234,93],[93,132],[132,58],[58,172],[172,136],[136,150],[150,149],[149,176],[176,148],[148,152],
  [454,323],[323,361],[361,288],[288,397],[397,365],[365,379],[379,378],[378,400],[400,377],[377,152],
  // Vertical connections
  [70,156],[156,143],[143,111],[111,117],
  [300,383],[383,372],[372,340],[340,346],
  [168,8],[8,9],[9,151],[151,10],
];

function drawLandmarkMesh(ctx: CanvasRenderingContext2D, landmarks: {x:number;y:number}[], w: number, h: number) {
  const px = (lm: {x:number;y:number}) => [lm.x * w, lm.y * h] as const;

  // 1) Triangulated mesh edges — fine grid mapped to face contour
  ctx.strokeStyle = 'rgba(0, 220, 255, 0.25)';
  ctx.lineWidth = 0.5;
  for (const [a, b] of MESH_EDGES) {
    if (!landmarks[a] || !landmarks[b]) continue;
    const [ax, ay] = px(landmarks[a]);
    const [bx, by] = px(landmarks[b]);
    ctx.beginPath();
    ctx.moveTo(ax, ay);
    ctx.lineTo(bx, by);
    ctx.stroke();
  }

  // 2) Key contours — thicker lines for face oval, eyes, brows, lips, nose
  ctx.lineWidth = 1.2;
  const drawPoly = (indices: number[], color: string, close = true) => {
    ctx.strokeStyle = color;
    ctx.beginPath();
    let started = false;
    for (const idx of indices) {
      const lm = landmarks[idx];
      if (!lm) continue;
      const [x, y] = px(lm);
      if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, y); }
    }
    if (close) ctx.closePath();
    ctx.stroke();
  };

  drawPoly(FACE_OVAL, 'rgba(0, 255, 128, 0.6)');
  drawPoly(LEFT_EYE, 'rgba(0, 255, 200, 0.7)');
  drawPoly(RIGHT_EYE, 'rgba(0, 255, 200, 0.7)');
  drawPoly(LEFT_EYEBROW, 'rgba(200, 255, 0, 0.5)', false);
  drawPoly(RIGHT_EYEBROW, 'rgba(200, 255, 0, 0.5)', false);
  drawPoly(LIPS_OUTER, 'rgba(255, 100, 100, 0.6)');
  drawPoly(LIPS_INNER, 'rgba(255, 150, 150, 0.5)');
  drawPoly(NOSE_BRIDGE, 'rgba(0, 200, 255, 0.5)', false);
  drawPoly(NOSE_BOTTOM, 'rgba(0, 200, 255, 0.4)');

  // 3) Landmark points — key points only (every 3rd for density)
  ctx.fillStyle = 'rgba(0, 255, 100, 0.5)';
  for (let i = 0; i < landmarks.length; i += 3) {
    const lm = landmarks[i];
    if (!lm) continue;
    const [x, y] = px(lm);
    ctx.beginPath();
    ctx.arc(x, y, 1, 0, Math.PI * 2);
    ctx.fill();
  }
  // Key feature points — larger dots
  ctx.fillStyle = 'rgba(0, 255, 0, 0.8)';
  for (const idx of [1, 4, 5, 6, 10, 33, 133, 152, 168, 234, 263, 362, 454]) {
    const lm = landmarks[idx];
    if (!lm) continue;
    const [x, y] = px(lm);
    ctx.beginPath();
    ctx.arc(x, y, 2.5, 0, Math.PI * 2);
    ctx.fill();
  }
}

/* ── Interfaces ──────────────────────────────────────────── */
interface IadSignal { value: any; flagged: boolean; status: string; basis: string; threshold?: number; weak?: boolean }
interface IadReport { status: 'suspicious' | 'watch' | 'clear' | 'insufficient'; flagged: string[]; frames: number; signals: Record<string, IadSignal> }
interface ChallengeState {
  id: string; phase: 'baseline' | 'challenge' | 'done'; instruction: string | null; step: number; total: number;
  remaining_s: number | null; verdict: 'pass' | 'fail' | null;
  results: { challenge: string; instruction: string; passed: boolean; response_ms: number | null; face_lost_ratio: number | null }[];
}
interface StreamStatus {
  connected: boolean;
  stream_id: string | null;
  fps: number;
  latency_ms: number;
  uptime_sec: number;
  latency?: { p50_ms: number | null; p95_ms: number | null; samples: number };
  iad?: IadReport;
  challenge?: ChallengeState | null;
  beauty_selftest?: { tp: number; fp: number; tn: number; fn: number; tpr: number | null; fpr: number | null };
}

interface DetectionPoint {
  timestamp: string;
  score: number | null;
  verdict?: string;
  label?: 'real' | 'fake' | 'uncertain';
  iad?: string;
  beauty?: boolean | null;
  filter?: string | null;
}

interface AlertRecord {
  id: string;
  timestamp: string;
  severity: 'high' | 'medium' | 'low';
  message: string;
  score: number;
}

interface FrameResult {
  score: number | null;
  label: string;
  session_id?: string;
  iad?: IadReport;
  challenge?: ChallengeState | null;
  beauty?: { status: string; suspected: boolean | null; texture_drop?: number; baseline_progress?: string };
  landmarks?: { x: number; y: number }[] | null;
  num_faces?: number;
  latency_ms: number;
  frame_count: number;
  filter_type: string;
  filter_applied: boolean;
  filtered_frame: string | null;  // base64 JPEG
  metrics: {
    has_face: boolean;
    num_faces: number;
  };
}

const IAD_LABELS: Record<string, string> = {
  virtual_device: '가상카메라 장치', timing_regularity: '프레임 타이밍', duplicate_frames: '동일 프레임 반복',
  loop_replay: '루프 재생', sensor_noise: '센서 노이즈(약)', residual_corr: '잔차 상관(약)',
};
const IAD_STATUS: Record<string, { text: string; cls: string }> = {
  suspicious: { text: '주입 의심', cls: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400' },
  watch: { text: '약한 신호', cls: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400' },
  clear: { text: '징후 없음', cls: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' },
  insufficient: { text: '측정 중', cls: 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300' },
};
const EVAL_LABELS = [
  { v: '', t: '평가 라벨 없음' },
  { v: 'genuine', t: '정상 카메라 (FPR 측정용)' },
  { v: 'attack:virtual_camera', t: '공격: 가상카메라' },
  { v: 'attack:video_replay', t: '공격: 영상 재생' },
  { v: 'attack:static_image', t: '공격: 정지 이미지' },
  { v: 'attack:face_swap', t: '공격: 실시간 얼굴 교체' },
];

/* ── Beauty Filter Definitions ──────────────────────────── */
type FilterKey = 'none' | 'mesh_warp' | 'freq_separation' | 'semantic_seg' | 'gan_lite';

interface FilterOption {
  key: FilterKey;
  label: string;
  shortLabel: string;
  icon: React.ReactNode;
  description: string;
  color: string;
  borderColor: string;
  bgActive: string;
}

const BEAUTY_FILTERS: FilterOption[] = [
  {
    key: 'none',
    label: 'No Filter (Baseline)',
    shortLabel: 'OFF',
    icon: <CameraOff className="w-5 h-5" />,
    description: '필터를 적용하지 않은 원본 영상으로 딥페이크 탐지를 수행합니다. 기준선(Baseline) 측정에 사용되며, 정상 영상은 REAL로 판정되어야 합니다.',
    color: 'text-gray-500 dark:text-gray-400',
    borderColor: 'border-gray-300 dark:border-gray-600',
    bgActive: 'bg-gray-100 dark:bg-gray-700/50 border-gray-500 dark:border-gray-400',
  },
  {
    key: 'mesh_warp',
    label: 'Mesh Warping',
    shortLabel: 'Mesh Warp',
    icon: <Grid3X3 className="w-5 h-5" />,
    description: 'TPS(Thin-Plate Spline) 기반 얼굴 형태 변형 필터입니다. 턱라인 축소(V-line), 눈 확대, 코 축소 등 얼굴의 기하학적 구조를 실시간으로 워핑합니다. 배경 직선의 미세 왜곡이 발생하며, 이는 TruthLens의 공간 일관성(Spatial Consistency) 분석에서 감지됩니다.',
    color: 'text-violet-600 dark:text-violet-400',
    borderColor: 'border-violet-200 dark:border-violet-800',
    bgActive: 'bg-violet-50 dark:bg-violet-900/30 border-violet-500 dark:border-violet-400',
  },
  {
    key: 'freq_separation',
    label: 'Frequency Separation',
    shortLabel: 'Freq Sep',
    icon: <Waves className="w-5 h-5" />,
    description: '주파수 도메인 분리 기반 피부 스무딩 필터입니다. 이미지를 고주파(텍스처)와 저주파(색상/형태)로 분리한 후, 피부 영역의 고주파 성분을 선택적으로 감쇠하여 모공과 잡티를 제거합니다. 자연 피부와 다른 비정상적인 주파수 스펙트럼 패턴이 TruthLens의 주파수 분석 레이어에서 감지됩니다.',
    color: 'text-cyan-600 dark:text-cyan-400',
    borderColor: 'border-cyan-200 dark:border-cyan-800',
    bgActive: 'bg-cyan-50 dark:bg-cyan-900/30 border-cyan-500 dark:border-cyan-400',
  },
  {
    key: 'semantic_seg',
    label: 'Semantic Segmentation',
    shortLabel: 'Seg',
    icon: <Layers className="w-5 h-5" />,
    description: '시맨틱 세그멘테이션 기반 선택적 영역 처리 필터입니다. MediaPipe 랜드마크로 피부/눈/입술 영역을 분리하고, 각 영역에 독립적인 보정을 적용합니다 — 피부 스무딩 + 톤 균일화, 눈 선명도 강화, 입술 색감 강화. 영역 경계에서의 텍스처 불연속이 감지 시그니처가 됩니다.',
    color: 'text-emerald-600 dark:text-emerald-400',
    borderColor: 'border-emerald-200 dark:border-emerald-800',
    bgActive: 'bg-emerald-50 dark:bg-emerald-900/30 border-emerald-500 dark:border-emerald-400',
  },
  {
    key: 'gan_lite',
    label: 'GAN-lite Enhancement',
    shortLabel: 'GAN-lite',
    icon: <Wand2 className="w-5 h-5" />,
    description: '경량 GAN 기반 얼굴 전체 리터칭 필터입니다. 다중 패스 스무딩, 디테일 향상, 색상 정규화를 순차 적용하며, GAN 특유의 주기적 주파수 패턴(Fingerprint)을 생성합니다. FFT 스펙트럼에서 가장 뚜렷한 아티팩트가 남아 TruthLens에서 높은 확률로 FAKE 판정이 예상됩니다.',
    color: 'text-rose-600 dark:text-rose-400',
    borderColor: 'border-rose-200 dark:border-rose-800',
    bgActive: 'bg-rose-50 dark:bg-rose-900/30 border-rose-500 dark:border-rose-400',
  },
];

/* ── Page Component ──────────────────────────────────────── */
export default function RealtimeMonitorPage() {
  const [loading, setLoading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [hasCamera, setHasCamera] = useState(false);
  const [hasMic, setHasMic] = useState(false);
  const [lastResult, setLastResult] = useState<FrameResult | null>(null);
  const [timeline, setTimeline] = useState<DetectionPoint[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [status, setStatus] = useState<StreamStatus | null>(null);
  const [deviceError, setDeviceError] = useState<string | null>(null);
  const [selectedFilter, setSelectedFilter] = useState<FilterKey>('none');
  const [filterIntensity, setFilterIntensity] = useState(0.5);
  const [detectionModels, setDetectionModels] = useState<any[]>([]);
  const [selectedModel, setSelectedModel] = useState('none');
  const [filteredFrameSrc, setFilteredFrameSrc] = useState<string | null>(null);
  const [transport, setTransport] = useState<'http' | 'webrtc'>('http');
  const [evalLabel, setEvalLabel] = useState('');
  const [deviceLabel, setDeviceLabel] = useState<string | null>(null);
  const [evalReport, setEvalReport] = useState<any>(null);
  const sessionIdRef = useRef<string | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const dcRef = useRef<RTCDataChannel | null>(null);
  const frameIntervalsRef = useRef<number[]>([]);
  const rvfcActiveRef = useRef(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const analyzeIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const landmarkLoopRef = useRef<number | null>(null);
  const [lockedFaceCount, setLockedFaceCount] = useState<number | null>(null);
  const [showMesh, setShowMesh] = useState(true);

  // ★ FIX: Refs to hold latest filter state — avoids stale closure in setInterval
  const selectedFilterRef = useRef<FilterKey>(selectedFilter);
  const filterIntensityRef = useRef<number>(filterIntensity);

  useEffect(() => { selectedFilterRef.current = selectedFilter; }, [selectedFilter]);
  useEffect(() => { filterIntensityRef.current = filterIntensity; }, [filterIntensity]);
  // WebRTC 경로: 필터 변경을 데이터채널로 서버에 전달
  useEffect(() => {
    const dc = dcRef.current;
    if (dc && dc.readyState === 'open') {
      dc.send(JSON.stringify({ type: 'options', filter_type: selectedFilter, filter_intensity: filterIntensity }));
    }
  }, [selectedFilter, filterIntensity]);

  /* ── Detect devices + load models on mount ── */
  useEffect(() => {
    detectDevices();
    loadDetectionModels();
    api.get('/realtime/eval/report').then(r => setEvalReport(r.data?.available ? r.data.report : null)).catch(() => {});
    return () => { void stopStream(); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const detectDevices = async () => {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      setHasCamera(devices.some(d => d.kind === 'videoinput'));
      setHasMic(devices.some(d => d.kind === 'audioinput'));
      setDeviceError(null);
    } catch (e) {
      setDeviceError('미디어 장치를 감지할 수 없습니다.');
    }
  };

  const loadDetectionModels = async () => {
    try {
      const res = await api.get('/realtime/models');
      setDetectionModels(res.data.models || []);
      setSelectedModel(res.data.current_model || 'none');
    } catch { /* silent */ }
  };

  const changeDetectionModel = async (modelId: string) => {
    setSelectedModel(modelId);
    try {
      await api.post('/realtime/select-model', { model_id: modelId });
      const m = detectionModels.find((m: any) => m.id === modelId);
      toast.success(`탐지 모델 변경: ${m?.name || modelId}`);
    } catch (err) {
      toast.error(getErrorMessage(err, '모델 변경 실패'));
    }
  };

  /* ── Start stream ── */
  const startStream = useCallback(async () => {
    try {
      setLoading(true);
      setDeviceError(null);

      // 1) getUserMedia — 카메라 + 마이크 접근
      const constraints: MediaStreamConstraints = {
        video: hasCamera ? { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' } : false,
        audio: hasMic,
      };

      if (!hasCamera && !hasMic) {
        setDeviceError('카메라 또는 마이크가 감지되지 않습니다.');
        setLoading(false);
        return;
      }

      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      streamRef.current = stream;

      // 비디오 엘리먼트에 스트림 연결
      if (videoRef.current && hasCamera) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      // 2) 백엔드 세션 시작 — 장치 라벨·트랙 설정은 주입공격탐지(IAD) 입력
      const vtrack = stream.getVideoTracks()[0];
      const settings: any = vtrack?.getSettings?.() ?? {};
      setDeviceLabel(vtrack?.label ?? null);
      const startRes = await api.post('/realtime/start', {
        mode: 'camera',
        client_meta: {
          device_label: vtrack?.label ?? '', eval_label: evalLabel || null, transport,
          width: settings.width, height: settings.height, frame_rate: settings.frameRate,
          user_agent: navigator.userAgent,
        },
      });
      sessionIdRef.current = startRes.data.session_id;

      // 카메라 프레임 간격 측정 (requestVideoFrameCallback — 모든 카메라 프레임)
      frameIntervalsRef.current = [];
      const v: any = videoRef.current;
      if (v && typeof v.requestVideoFrameCallback === 'function') {
        rvfcActiveRef.current = true;
        let last: number | null = null;
        const onFrame = (_now: number, meta: any) => {
          const t = meta?.captureTime ?? meta?.expectedDisplayTime;
          if (last !== null && t) frameIntervalsRef.current.push(t - last);
          if (t) last = t;
          if (frameIntervalsRef.current.length > 240) frameIntervalsRef.current.splice(0, 120);
          if (rvfcActiveRef.current) v.requestVideoFrameCallback(onFrame);
        };
        v.requestVideoFrameCallback(onFrame);
      }

      setStreaming(true);

      // 3) 프레임 분석 — WebRTC(서버가 5fps 샘플링, 데이터채널 push) 또는 HTTP 업로드(2fps)
      if (transport === 'webrtc' && vtrack) {
        const pc = new RTCPeerConnection({ iceServers: [] });
        pcRef.current = pc;
        const dc = pc.createDataChannel('results');
        dcRef.current = dc;
        dc.onopen = () => dc.send(JSON.stringify({
          type: 'options', filter_type: selectedFilterRef.current, filter_intensity: filterIntensityRef.current }));
        dc.onmessage = (ev) => {
          try {
            const m = JSON.parse(ev.data);
            if (m.type === 'result') handleResult({ ...m.data, score: m.data.window?.mean_score ?? null,
              label: m.data.window?.verdict ?? 'no_model', metrics: { has_face: m.data.num_faces > 0, num_faces: m.data.num_faces } });
          } catch { /* ignore */ }
        };
        pc.addTrack(vtrack, stream);
        await pc.setLocalDescription(await pc.createOffer());
        // ICE 수집 완료 대기 (호스트 후보만 — 외부 STUN 미사용)
        await new Promise<void>(resolve => {
          if (pc.iceGatheringState === 'complete') return resolve();
          const t = setTimeout(resolve, 2000);
          pc.addEventListener('icegatheringstatechange', () => {
            if (pc.iceGatheringState === 'complete') { clearTimeout(t); resolve(); }
          });
        });
        const ans = await api.post('/realtime/webrtc/offer', {
          session_id: sessionIdRef.current, sdp: pc.localDescription?.sdp, type: 'offer', target_fps: 5,
          options: { filter_type: selectedFilterRef.current, filter_intensity: filterIntensityRef.current, landmarks: true },
        });
        await pc.setRemoteDescription(ans.data);
      } else {
        analyzeIntervalRef.current = setInterval(() => captureAndAnalyze(), 500);
      }

      // 4) 상태 폴링 (2초마다)
      pollIntervalRef.current = setInterval(() => pollStatus(), 2000);

      // 5) 랜드마크 오버레이 루프 (500ms마다)
      setLockedFaceCount(null);
      const landmarkLoop = async () => {
        if (pcRef.current) return;  // WebRTC 경로는 서버 결과의 랜드마크로 오버레이
        if (!videoRef.current || !overlayCanvasRef.current || !canvasRef.current) {
          landmarkLoopRef.current = window.setTimeout(landmarkLoop, 500);
          return;
        }
        const video = videoRef.current;
        const overlay = overlayCanvasRef.current;
        const captureCanvas = canvasRef.current;
        if (video.readyState < 2) {
          landmarkLoopRef.current = window.setTimeout(landmarkLoop, 500);
          return;
        }
        // Capture frame
        captureCanvas.width = video.videoWidth;
        captureCanvas.height = video.videoHeight;
        captureCanvas.getContext('2d')?.drawImage(video, 0, 0);
        const blob = await new Promise<Blob|null>(r => captureCanvas.toBlob(r, 'image/jpeg', 0.5));
        if (!blob) { landmarkLoopRef.current = window.setTimeout(landmarkLoop, 500); return; }
        try {
          const form = new FormData();
          form.append('file', blob, 'frame.jpg');
          const res = await api.post('/realtime/landmarks', form, { timeout: 3000 });
          const { landmarks, num_faces } = res.data;

          // Lock face count on first detection
          setLockedFaceCount(prev => {
            if (prev === null && num_faces > 0) return num_faces;
            return prev;
          });

          // Draw overlay
          overlay.width = video.videoWidth;
          overlay.height = video.videoHeight;
          const ctx = overlay.getContext('2d');
          if (ctx) {
            ctx.clearRect(0, 0, overlay.width, overlay.height);
            if (landmarks && showMesh) {
              drawLandmarkMesh(ctx, landmarks, overlay.width, overlay.height);
            }
          }

        } catch { /* silent */ }
        landmarkLoopRef.current = window.setTimeout(landmarkLoop, 500);
      };
      landmarkLoop();

      toast.success('실시간 모니터링 시작');
    } catch (err: any) {
      if (err.name === 'NotAllowedError') {
        setDeviceError('카메라/마이크 접근이 거부되었습니다. 브라우저 권한을 확인하세요.');
      } else if (err.name === 'NotFoundError') {
        setDeviceError('카메라 또는 마이크를 찾을 수 없습니다.');
      } else {
        setDeviceError(`미디어 접근 오류: ${err.message || err}`);
      }
      toast.error(getErrorMessage(err, '스트림 시작 실패'));
    } finally {
      setLoading(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasCamera, hasMic, transport, evalLabel]);

  /* ── Stop stream ── */
  const stopStream = useCallback(async () => {
    // 인터벌 정리
    if (analyzeIntervalRef.current) {
      clearInterval(analyzeIntervalRef.current);
      analyzeIntervalRef.current = null;
    }
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
    if (landmarkLoopRef.current) {
      clearTimeout(landmarkLoopRef.current);
      landmarkLoopRef.current = null;
    }
    setLockedFaceCount(null);
    rvfcActiveRef.current = false;
    if (pcRef.current) { pcRef.current.close(); pcRef.current = null; }
    dcRef.current = null;

    // 미디어 스트림 정리
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }

    // 백엔드 세션 중지
    try {
      await api.post('/realtime/stop', { session_id: sessionIdRef.current });
    } catch { /* ignore */ }

    sessionIdRef.current = null;
    setStreaming(false);
    setFilteredFrameSrc(null);
  }, []);

  /* ── 결과 반영 (HTTP · WebRTC 공통) ── */
  const handleResult = (data: FrameResult) => {
    setLastResult(data);
    if (data.filtered_frame) setFilteredFrameSrc(`data:image/jpeg;base64,${data.filtered_frame}`);
    else if (!data.filter_applied) setFilteredFrameSrc(null);
    if (data.challenge) setStatus(prev => (prev ? { ...prev, challenge: data.challenge } : prev));
    // WebRTC 경로: 서버가 보낸 랜드마크로 오버레이
    if (pcRef.current && overlayCanvasRef.current && videoRef.current) {
      const overlay = overlayCanvasRef.current;
      overlay.width = videoRef.current.videoWidth;
      overlay.height = videoRef.current.videoHeight;
      const ctx = overlay.getContext('2d');
      if (ctx) {
        ctx.clearRect(0, 0, overlay.width, overlay.height);
        if (data.landmarks && showMesh) drawLandmarkMesh(ctx, data.landmarks, overlay.width, overlay.height);
      }
    }
  };

  /* ── 챌린지-응답 시작 ── */
  const startChallenge = async () => {
    try {
      const res = await api.post('/realtime/challenge', { session_id: sessionIdRef.current, steps: 3 });
      setStatus(prev => (prev ? { ...prev, challenge: res.data.challenge } : prev));
    } catch (err) {
      toast.error(getErrorMessage(err, '챌린지 시작 실패'));
    }
  };

  /* ── Capture frame & send to backend ── */
  // Guard: prevent overlapping requests that cause frame tearing
  const analyzingRef = useRef(false);

  const captureAndAnalyze = async () => {
    // Skip if previous analysis is still in progress
    if (analyzingRef.current) return;
    if (!videoRef.current || !canvasRef.current) return;

    const video = videoRef.current;
    // Wait until video is ready
    if (video.readyState < 2 || video.videoWidth === 0) return;

    analyzingRef.current = true;

    try {
      const canvas = canvasRef.current;
      const vw = video.videoWidth;
      const vh = video.videoHeight;

      // Resize to max 640px to reduce transfer and processing time
      const scale = Math.min(640 / vw, 480 / vh, 1);
      canvas.width = Math.round(vw * scale);
      canvas.height = Math.round(vh * scale);

      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

      // Canvas → Blob (JPEG, lower quality for speed)
      const blob = await new Promise<Blob | null>(resolve =>
        canvas.toBlob(resolve, 'image/jpeg', 0.6)
      );
      if (!blob) return;

      // Read from refs (always latest)
      const currentFilter = selectedFilterRef.current;
      const currentIntensity = filterIntensityRef.current;

      const formData = new FormData();
      formData.append('file', blob, 'frame.jpg');
      formData.append('filter_type', currentFilter);
      formData.append('filter_intensity', currentIntensity.toString());
      if (sessionIdRef.current) formData.append('session_id', sessionIdRef.current);
      const intervals = frameIntervalsRef.current.splice(0);
      if (intervals.length) formData.append('frame_intervals', JSON.stringify(intervals.map(x => Math.round(x * 100) / 100)));

      const res = await api.post('/realtime/analyze-frame', formData, {
        timeout: 10000,
      });
      handleResult(res.data);
    } catch {
      // 분석 실패 시 무시 (다음 프레임에서 재시도)
    } finally {
      analyzingRef.current = false;
    }
  };

  /* ── Poll status ── */
  const pollStatus = async () => {
    try {
      const res = await api.get('/realtime/status', { params: { session_id: sessionIdRef.current ?? undefined } });
      setStatus(res.data.status);
      setTimeline(res.data.timeline ?? []);
      // 백엔드 alerts와 프론트엔드 로컬 alerts 병합 (중복 제거)
      const serverAlerts: AlertRecord[] = res.data.alerts ?? [];
      setAlerts(prev => {
        const existingIds = new Set(serverAlerts.map(a => a.id));
        const localOnly = prev.filter(a => !existingIds.has(a.id) && a.id.length > 8); // 로컬 alert은 긴 id
        return [...localOnly, ...serverAlerts]
          .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
          .slice(0, 100);
      });
    } catch { /* ignore */ }
  };

  /* ── Helpers ── */
  const scoreColor = (score: number) => {
    if (score >= 0.7) return 'text-red-500';
    if (score >= 0.4) return 'text-yellow-500';
    return 'text-green-500';
  };

  const scoreBarColor = (score: number) => {
    if (score >= 0.7) return 'bg-red-500';
    if (score >= 0.4) return 'bg-yellow-500';
    return 'bg-green-500';
  };

  const severityColor = (s: string) => {
    if (s === 'high') return 'text-red-500 bg-red-50 dark:bg-red-900/20';
    if (s === 'medium') return 'text-yellow-500 bg-yellow-50 dark:bg-yellow-900/20';
    return 'text-blue-500 bg-blue-50 dark:bg-blue-900/20';
  };

  const renderScore = (r: FrameResult) => {
    const iad = r.iad ? IAD_STATUS[r.iad.status] : null;
    return (
      <>
        {r.score == null ? (
          <div className="text-sm font-bold text-gray-300" title="학습된 프레임 분류 모델이 선택되지 않아 딥페이크 점수를 만들지 않습니다">
            점수 없음 (모델 미선택)
          </div>
        ) : (
          <>
            <div className={clsx('text-2xl font-bold', scoreColor(r.score))}>{(r.score * 100).toFixed(0)}%</div>
            <div className="mt-1">{labelBadge(r.label)}</div>
          </>
        )}
        {iad && <div className="mt-1"><span className={clsx('px-2 py-0.5 rounded-full text-[10px] font-bold', iad.cls)}>IAD · {iad.text}</span></div>}
        {r.beauty && r.beauty.suspected !== null && (
          <div className={clsx('text-[10px] mt-1', r.beauty.suspected ? 'text-amber-300' : 'text-gray-400')}>
            뷰티필터 {r.beauty.suspected ? '의심' : '미관측'}{r.beauty.texture_drop != null ? ` (질감 ${(r.beauty.texture_drop * 100).toFixed(0)}%)` : ''}
          </div>
        )}
        {r.beauty?.status === 'baseline' && <div className="text-[10px] mt-1 text-gray-400">필터 기준선 측정 {r.beauty.baseline_progress}</div>}
      </>
    );
  };

  const labelBadge = (label: string) => {
    const styles: Record<string, string> = {
      real: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
      fake: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
      uncertain: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
    };
    return (
      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-bold uppercase', styles[label] ?? styles.uncertain)}>
        {label}
      </span>
    );
  };

  // Whether we should show side-by-side view
  const showFiltered = selectedFilter !== 'none' && streaming;

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Radio className="w-7 h-7 text-rose-500" />
            <div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Realtime Monitor</h1>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                카메라/마이크 실시간 딥페이크 탐지
              </p>
            </div>
            {streaming && (
              <span className="flex items-center gap-1 px-2 py-0.5 bg-red-100 dark:bg-red-900/30 rounded-full text-xs text-red-600 dark:text-red-400 font-medium">
                <span className="w-2 h-2 bg-red-500 rounded-full animate-pulse" />
                LIVE
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <button
              onClick={startStream}
              disabled={streaming || loading}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-lg transition font-medium',
                streaming || loading
                  ? 'bg-gray-200 dark:bg-gray-700 text-gray-400 cursor-not-allowed'
                  : 'bg-green-600 text-white hover:bg-green-700'
              )}
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              시작
            </button>
            <button
              onClick={stopStream}
              disabled={!streaming}
              className={clsx(
                'flex items-center gap-2 px-4 py-2 rounded-lg transition font-medium',
                !streaming
                  ? 'bg-gray-200 dark:bg-gray-700 text-gray-400 cursor-not-allowed'
                  : 'bg-red-600 text-white hover:bg-red-700'
              )}
            >
              <Square className="w-4 h-4" />
              중지
            </button>
            <button
              onClick={() => setShowMesh(v => !v)}
              className={clsx(
                'flex items-center gap-2 px-3 py-2 rounded-lg transition text-sm',
                showMesh ? 'bg-cyan-600 text-white' : 'bg-gray-200 dark:bg-gray-700 text-gray-500'
              )}
              title="468 랜드마크 메쉬 표시 토글"
            >
              <Grid3X3 className="w-4 h-4" />
              메쉬
            </button>
          </div>
        </div>

        {/* Device status bar */}
        <div className="flex flex-wrap gap-3 mb-4">
          <span className={clsx('flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium',
            hasCamera ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                      : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-500')}>
            {hasCamera ? <Camera className="w-3.5 h-3.5" /> : <CameraOff className="w-3.5 h-3.5" />}
            카메라 {hasCamera ? '감지됨' : '없음'}
          </span>
          <span className={clsx('flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium',
            hasMic ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                   : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-500')}>
            {hasMic ? <Mic className="w-3.5 h-3.5" /> : <MicOff className="w-3.5 h-3.5" />}
            마이크 {hasMic ? '감지됨' : '없음'}
          </span>
        </div>

        {deviceError && (
          <div className="mb-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg text-sm text-red-600 dark:text-red-400">
            <AlertTriangle className="w-4 h-4 inline mr-1" />
            {deviceError}
          </div>
        )}

        {/* ── Detection Model Selection ── */}
        {detectionModels.length > 0 && (
          <div className="mb-6 bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Cpu className="w-5 h-5 text-purple-500" />
                <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200">탐지 모델 선택</h2>
              </div>
              <span className="text-xs text-gray-400">{detectionModels.length}개 모델 사용 가능</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
              {detectionModels.map((m: any) => (
                <button
                  key={m.id}
                  onClick={() => changeDetectionModel(m.id)}
                  className={clsx(
                    'p-3 rounded-lg border-2 text-left transition',
                    selectedModel === m.id
                      ? 'border-purple-500 bg-purple-50 dark:bg-purple-900/20'
                      : 'border-gray-200 dark:border-gray-600 hover:border-purple-300'
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold text-gray-900 dark:text-white truncate">{m.name}</span>
                    {m.type === 'distilled' && (
                      <span className="px-1.5 py-0.5 bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 text-xs rounded">경량</span>
                    )}
                  </div>
                  <div className="flex items-center gap-3 mt-1 text-xs text-gray-500 dark:text-gray-400">
                    {m.size_mb != null && <span>{m.size_mb}MB</span>}
                    <span>{typeof m.accuracy === 'number' ? `정확도 ${(m.accuracy * 100).toFixed(0)}%` : '정확도 미측정'}</span>
                  </div>
                </button>
              ))}
            </div>
            <p className="text-xs text-gray-400 mt-2">
              학습된 프레임 분류 모델(ONNX + 모델 카드)이 설치된 경우에만 딥페이크 점수를 냅니다. 정확도는 모델 카드의 실측값만 표시합니다.
            </p>
          </div>
        )}

        {/* ── Beauty Filter Selection ── */}
        <div className="mb-6 bg-white dark:bg-gray-800 rounded-xl shadow p-5">
          <div className="flex items-center gap-2 mb-4">
            <Sparkles className="w-5 h-5 text-amber-500" />
            <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200">
              Beauty Filter Module
            </h2>
            <span className="text-xs text-gray-400 dark:text-gray-500 ml-1">
              — 하나의 필터만 선택 가능
            </span>
            {selectedFilter !== 'none' && (
              <span className="ml-auto flex items-center gap-1.5 px-2.5 py-0.5 bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400 rounded-full text-xs font-medium">
                <Sparkles className="w-3 h-3" />
                {BEAUTY_FILTERS.find(f => f.key === selectedFilter)?.shortLabel} 적용 중
              </span>
            )}
          </div>

          {/* Filter Radio Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
            {BEAUTY_FILTERS.map((filter) => {
              const isActive = selectedFilter === filter.key;
              return (
                <button
                  key={filter.key}
                  onClick={() => setSelectedFilter(filter.key)}
                  className={clsx(
                    'relative flex flex-col items-center gap-2 p-4 rounded-xl border-2 transition-all duration-200 text-center',
                    'hover:shadow-md cursor-pointer',
                    isActive
                      ? filter.bgActive + ' shadow-md ring-1 ring-current/10'
                      : 'bg-white dark:bg-gray-800 ' + filter.borderColor + ' hover:bg-gray-50 dark:hover:bg-gray-750'
                  )}
                >
                  {/* Radio indicator */}
                  <div className={clsx(
                    'absolute top-2.5 right-2.5 w-4 h-4 rounded-full border-2 flex items-center justify-center transition-colors',
                    isActive
                      ? 'border-current ' + filter.color
                      : 'border-gray-300 dark:border-gray-600'
                  )}>
                    {isActive && (
                      <div className={clsx('w-2 h-2 rounded-full bg-current', filter.color)} />
                    )}
                  </div>

                  <div className={clsx(
                    'p-2 rounded-lg transition-colors',
                    isActive ? filter.color : 'text-gray-400 dark:text-gray-500'
                  )}>
                    {filter.icon}
                  </div>
                  <span className={clsx(
                    'text-xs font-semibold leading-tight',
                    isActive ? filter.color : 'text-gray-600 dark:text-gray-400'
                  )}>
                    {filter.shortLabel}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Selected filter description */}
          {(() => {
            const active = BEAUTY_FILTERS.find(f => f.key === selectedFilter);
            if (!active) return null;
            return (
              <div className={clsx(
                'mt-4 p-4 rounded-lg border transition-all duration-300',
                active.borderColor,
                selectedFilter === 'none'
                  ? 'bg-gray-50 dark:bg-gray-800/50'
                  : active.bgActive.split(' ')[0] + ' dark:bg-gray-800/50'
              )}>
                <div className="flex items-start gap-3">
                  <div className={clsx('p-1.5 rounded-md shrink-0 mt-0.5', active.color)}>
                    {active.icon}
                  </div>
                  <div>
                    <h3 className={clsx('text-sm font-bold mb-1', active.color)}>
                      {active.label}
                    </h3>
                    <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed">
                      {active.description}
                    </p>
                  </div>
                </div>

                {/* Intensity slider — only for active filters */}
                {selectedFilter !== 'none' && (
                  <div className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-xs font-medium text-gray-500 dark:text-gray-400">
                        Filter Intensity
                      </span>
                      <span className={clsx('text-xs font-bold', active.color)}>
                        {(filterIntensity * 100).toFixed(0)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min="0.1"
                      max="1.0"
                      step="0.1"
                      value={filterIntensity}
                      onChange={(e) => setFilterIntensity(parseFloat(e.target.value))}
                      className="w-full h-1.5 bg-gray-200 dark:bg-gray-700 rounded-full appearance-none cursor-pointer accent-current"
                    />
                    <div className="flex justify-between text-[10px] text-gray-400 mt-0.5">
                      <span>Low</span>
                      <span>Medium</span>
                      <span>High</span>
                    </div>
                  </div>
                )}
              </div>
            );
          })()}
        </div>

        {/* ── 주입공격탐지 · 챌린지-응답 · 전송 방식 ── */}
        <div className="mb-6 grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 mb-3 flex items-center gap-2">
              <Wifi className="w-4 h-4 text-indigo-500" /> 전송 · 평가 설정
            </h2>
            <label className="block text-xs text-gray-500 mb-1">전송 방식</label>
            <div className="flex gap-2 mb-3">
              {(['http', 'webrtc'] as const).map(t => (
                <button key={t} disabled={streaming} onClick={() => setTransport(t)}
                  className={clsx('px-3 py-1.5 rounded-lg border text-sm', transport === t
                    ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300'
                    : 'border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300', streaming && 'opacity-50')}>
                  {t === 'http' ? 'HTTP 프레임 (2fps)' : 'WebRTC (5fps)'}
                </button>
              ))}
            </div>
            <label className="block text-xs text-gray-500 mb-1">평가 라벨 (세션 종료 시 실측 로그에 기록)</label>
            <select value={evalLabel} disabled={streaming} onChange={e => setEvalLabel(e.target.value)}
              className="w-full text-sm rounded-lg border border-gray-200 dark:border-gray-600 dark:bg-gray-700 px-2 py-1.5">
              {EVAL_LABELS.map(o => <option key={o.v} value={o.v}>{o.t}</option>)}
            </select>
            <p className="text-[11px] text-gray-400 mt-2">
              카메라: {deviceLabel || '-'}<br />
              WebRTC 는 같은 LAN 에서 호스트 후보로 직결합니다(외부 STUN 미사용). 카메라는 HTTPS 또는 localhost 에서만 허용됩니다.
            </p>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-500" /> 주입공격탐지 (IAD)
              </h2>
              {status?.iad && (
                <span className={clsx('px-2 py-0.5 rounded-full text-xs font-bold', IAD_STATUS[status.iad.status]?.cls)}>
                  {IAD_STATUS[status.iad.status]?.text}
                </span>
              )}
            </div>
            {status?.iad ? (
              <table className="w-full text-xs">
                <tbody>
                  {Object.entries(status.iad.signals).map(([k, v]) => (
                    <tr key={k} className="border-b border-gray-100 dark:border-gray-700" title={v.basis}>
                      <td className="py-1 text-gray-600 dark:text-gray-300">{IAD_LABELS[k] ?? k}</td>
                      <td className="py-1 font-mono text-right text-gray-500">
                        {v.status === 'measured' ? (typeof v.value === 'number' ? v.value : String(v.value ?? '-')) : '측정 중'}
                      </td>
                      <td className="py-1 pl-2 text-right">
                        {v.status !== 'measured' ? <span className="text-gray-400">…</span>
                          : v.flagged ? <span className="text-red-500 font-bold">의심</span>
                          : <span className="text-green-500">정상</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="text-sm text-gray-400">스트림을 시작하면 신호를 측정합니다.</p>}
            <p className="text-[11px] text-gray-400 mt-2">측정값이며 확률이 아닙니다. (약) 신호는 단독으로 판정하지 않습니다.</p>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 flex items-center gap-2">
                <Activity className="w-4 h-4 text-emerald-500" /> 챌린지-응답 (라이브니스)
              </h2>
              <button onClick={startChallenge} disabled={!streaming || status?.challenge?.phase === 'challenge' || status?.challenge?.phase === 'baseline'}
                className="px-3 py-1 rounded-lg bg-emerald-600 text-white text-xs disabled:opacity-40">무작위 챌린지</button>
            </div>
            {status?.challenge ? (
              <div className="text-sm">
                {status.challenge.phase !== 'done' ? (
                  <div className="mb-2 p-3 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 text-emerald-800 dark:text-emerald-300 font-semibold text-center">
                    {status.challenge.instruction}
                    {status.challenge.remaining_s != null && <span className="ml-2 text-xs font-normal">({status.challenge.remaining_s}s)</span>}
                    <div className="text-[11px] font-normal mt-1">단계 {status.challenge.step}/{status.challenge.total}</div>
                  </div>
                ) : (
                  <div className={clsx('mb-2 p-2 rounded-lg text-center font-bold',
                    status.challenge.verdict === 'pass' ? 'bg-green-50 text-green-700 dark:bg-green-900/20' : 'bg-red-50 text-red-700 dark:bg-red-900/20')}>
                    {status.challenge.verdict === 'pass' ? '통과' : '실패'}
                  </div>
                )}
                <ul className="text-xs space-y-1">
                  {status.challenge.results.map((r, i) => (
                    <li key={i} className="flex justify-between">
                      <span>{r.instruction}</span>
                      <span className={r.passed ? 'text-green-600' : 'text-red-500'}>
                        {r.passed ? `통과 ${r.response_ms}ms` : '시간 초과'}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : <p className="text-sm text-gray-400">스트림 시작 후 버튼을 누르면 무작위 동작을 지시하고 FaceMesh 로 검증합니다.</p>}
            {status?.beauty_selftest && (status.beauty_selftest.tp + status.beauty_selftest.fn + status.beauty_selftest.tn + status.beauty_selftest.fp) > 0 && (
              <p className="text-[11px] text-gray-500 mt-3 border-t border-gray-100 dark:border-gray-700 pt-2">
                이번 세션 필터 자가시험: 탐지율 {status.beauty_selftest.tpr ?? '-'} · 오탐률 {status.beauty_selftest.fpr ?? '-'}
                {' '}(TP {status.beauty_selftest.tp} / FN {status.beauty_selftest.fn} / FP {status.beauty_selftest.fp} / TN {status.beauty_selftest.tn})
              </p>
            )}
          </div>
        </div>

        {evalReport && (
          <div className="mb-6 bg-white dark:bg-gray-800 rounded-xl shadow p-5 text-xs text-gray-600 dark:text-gray-300">
            <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200 mb-2">
              오프라인 실측 리포트 ({evalReport.generated_at}, 원천 {evalReport.source_videos?.length}구간)
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <div className="font-semibold mb-1">주입 시나리오 탐지율 (지터 2ms)</div>
                {Object.entries(evalReport.attacks ?? {}).map(([k, v]: any) => (
                  <div key={k} className="flex justify-between"><span>{k}</span><span className="font-mono">{v.jitter_2ms?.detection_rate ?? '-'}</span></div>
                ))}
              </div>
              <div>
                <div className="font-semibold mb-1">챌린지 통과율 (낮을수록 좋음)</div>
                {Object.entries(evalReport.challenge_response ?? {}).map(([k, v]: any) => (
                  <div key={k} className="flex justify-between"><span>{k}</span><span className="font-mono">{v.pass_rate ?? '-'}</span></div>
                ))}
                <div className="mt-2">정상 카메라 FPR: {evalReport.genuine?.measured ? JSON.stringify(evalReport.genuine.sessions ?? evalReport.genuine.clips) : '미측정'}</div>
              </div>
              <div>
                <div className="font-semibold mb-1">뷰티필터 탐지율 (held-out)</div>
                {Object.entries(evalReport.beauty_and_latency?.held_out?.filters ?? {}).map(([k, v]: any) => (
                  <div key={k} className="flex justify-between"><span>{k}</span><span className="font-mono">{v.tpr ?? '-'}</span></div>
                ))}
                <div className="flex justify-between"><span>오탐률(무필터)</span><span className="font-mono">{evalReport.beauty_and_latency?.held_out?.unfiltered?.fpr ?? '-'}</span></div>
                <div className="mt-1">서버 처리 p95: {evalReport.beauty_and_latency?.latency?.p95_ms}ms</div>
              </div>
            </div>
          </div>
        )}

        {/* Status Cards */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          <StatusCard
            icon={status?.connected ? <Wifi className="w-5 h-5 text-green-500" /> : <WifiOff className="w-5 h-5 text-gray-400" />}
            label="연결 상태"
            value={status?.connected ? '연결됨' : '미연결'}
            valueClass={status?.connected ? 'text-green-500' : 'text-gray-400'}
          />
          <StatusCard icon={<MonitorPlay className="w-5 h-5 text-blue-500" />} label="FPS" value={`${(status?.fps ?? 0).toFixed(1)}`} />
          <StatusCard icon={<Gauge className="w-5 h-5 text-orange-500" />} label="처리 지연 p50 / p95"
            value={status?.latency?.p50_ms != null ? `${status.latency.p50_ms} / ${status.latency.p95_ms}ms` : '-'} />
          <StatusCard icon={<Clock className="w-5 h-5 text-purple-500" />} label="업타임"
            value={status?.uptime_sec ? `${Math.floor(status.uptime_sec / 60)}m ${status.uptime_sec % 60}s` : '-'} />
          <StatusCard icon={<VideoIcon className="w-5 h-5 text-cyan-500" />} label="분석 프레임"
            value={`${lastResult?.frame_count ?? 0}`} />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Camera Preview + Live Score */}
          <div className="lg:col-span-2 space-y-4">
            {/* Video preview — side-by-side when filter active */}
            <div className={clsx(
              'rounded-xl overflow-hidden',
              showFiltered ? 'grid grid-cols-2 gap-1 bg-gray-900' : ''
            )}>
              {/* Original camera feed */}
              <div className="bg-black relative" style={{ aspectRatio: '4/3' }}>
                <video ref={videoRef} muted playsInline autoPlay className="w-full h-full object-cover" style={{ transform: 'scaleX(-1)' }} />
                <canvas ref={overlayCanvasRef} className="absolute inset-0 w-full h-full pointer-events-none" style={{ transform: 'scaleX(-1)' }} />
                <canvas ref={canvasRef} className="hidden" />

                {/* Label */}
                {showFiltered && (
                  <div className="absolute top-2 left-2 px-2 py-0.5 bg-black/60 backdrop-blur rounded text-[10px] font-bold text-green-400 uppercase tracking-wide">
                    Original
                  </div>
                )}

                {!streaming && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center text-gray-400 bg-gray-900/80">
                    <Camera className="w-16 h-16 mb-3 opacity-40" />
                    <p className="text-sm">시작 버튼을 눌러 카메라를 활성화하세요</p>
                  </div>
                )}

                {/* Live score overlay — show on original when no filter */}
                {streaming && lastResult && !showFiltered && (
                  <div className="absolute top-3 right-3 bg-black/70 backdrop-blur rounded-lg p-3 text-white min-w-[160px]">
                    <div className="flex items-center gap-2 mb-1">
                      <Activity className="w-4 h-4" />
                      <span className="text-xs font-medium">실시간 스코어</span>
                    </div>
                    {renderScore(lastResult)}
                    <div className="text-xs text-gray-400 mt-1">
                      얼굴: {lockedFaceCount ?? lastResult.metrics.num_faces}명{lockedFaceCount !== null ? ' (고정)' : ''} · {lastResult.latency_ms}ms
                    </div>
                  </div>
                )}
              </div>

              {/* Filtered frame preview — only when filter active */}
              {showFiltered && (
                <div className="bg-black relative" style={{ aspectRatio: '4/3' }}>
                  {filteredFrameSrc ? (
                    <img
                      src={filteredFrameSrc}
                      alt="Filtered frame"
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <div className="absolute inset-0 flex flex-col items-center justify-center text-gray-500">
                      <Sparkles className="w-10 h-10 mb-2 opacity-40 animate-pulse" />
                      <p className="text-xs">필터 적용 프레임 대기 중...</p>
                    </div>
                  )}

                  {/* Label */}
                  <div className="absolute top-2 left-2 px-2 py-0.5 bg-black/60 backdrop-blur rounded text-[10px] font-bold text-amber-400 uppercase tracking-wide flex items-center gap-1">
                    <Sparkles className="w-3 h-3" />
                    {BEAUTY_FILTERS.find(f => f.key === selectedFilter)?.shortLabel} Applied
                  </div>

                  {/* Live score overlay on filtered frame */}
                  {lastResult && (
                    <div className="absolute top-3 right-3 bg-black/70 backdrop-blur rounded-lg p-3 text-white min-w-[150px]">
                      <div className="flex items-center gap-2 mb-1">
                        <Activity className="w-4 h-4" />
                        <span className="text-xs font-medium">탐지 결과</span>
                      </div>
                      {renderScore(lastResult)}
                      <div className="text-xs text-gray-400 mt-1">
                        얼굴: {lockedFaceCount ?? lastResult.metrics.num_faces}명{lockedFaceCount !== null ? ' (고정)' : ''} · {lastResult.latency_ms}ms
                      </div>
                      {lastResult.filter_applied ? (
                        <div className="text-[10px] text-green-400 mt-1">필터 적용됨</div>
                      ) : (
                        <div className="text-[10px] text-yellow-400 mt-1">얼굴 미감지 — 필터 미적용</div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Detection Timeline */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
              <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 mb-3 flex items-center gap-2">
                <Activity className="w-4 h-4 text-blue-500" />
                탐지 타임라인 (점수 · 주입공격 · 필터)
              </h2>
              <div className="space-y-1 max-h-[300px] overflow-y-auto">
                {timeline.length > 0 ? (
                  [...timeline].reverse().map((p, i) => (
                    <div key={i} className="flex items-center gap-3">
                      <span className="text-xs text-gray-400 w-16 shrink-0">
                        {new Date(p.timestamp).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </span>
                      {p.score != null ? (
                        <>
                          <div className="flex-1 bg-gray-100 dark:bg-gray-700 rounded-full h-3">
                            <div
                              className={clsx('h-3 rounded-full transition-all', scoreBarColor(p.score))}
                              style={{ width: `${p.score * 100}%` }}
                            />
                          </div>
                          <span className={clsx('text-xs font-mono w-10 text-right', scoreColor(p.score))}>
                            {(p.score * 100).toFixed(0)}%
                          </span>
                          {labelBadge(p.verdict ?? p.label ?? 'uncertain')}
                        </>
                      ) : (
                        <span className="flex-1 text-xs text-gray-400">점수 없음</span>
                      )}
                      {p.iad && IAD_STATUS[p.iad] && (
                        <span className={clsx('px-1.5 py-0.5 rounded text-[10px] font-medium shrink-0', IAD_STATUS[p.iad].cls)}>
                          IAD {IAD_STATUS[p.iad].text}
                        </span>
                      )}
                      {p.beauty && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400 shrink-0">
                          필터 의심
                        </span>
                      )}
                      {p.filter && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400 shrink-0">
                          {BEAUTY_FILTERS.find(f => f.key === p.filter)?.shortLabel ?? p.filter}
                        </span>
                      )}
                    </div>
                  ))
                ) : (
                  <p className="text-gray-400 text-sm text-center py-8">
                    {streaming ? '프레임 분석 대기 중...' : '스트림을 시작하면 타임라인이 표시됩니다'}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Alert History */}
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-5">
            <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 mb-3 flex items-center gap-2">
              <Bell className="w-4 h-4 text-yellow-500" />
              경보 이력
              {alerts.length > 0 && (
                <span className="ml-auto text-xs bg-red-100 dark:bg-red-900/30 text-red-600 dark:text-red-400 px-2 py-0.5 rounded-full">
                  {alerts.length}
                </span>
              )}
            </h2>
            <div className="space-y-3 max-h-[600px] overflow-y-auto">
              {alerts.length > 0 ? (
                [...alerts].reverse().map((a) => (
                  <div
                    key={a.id}
                    className={clsx('p-3 rounded-lg border border-current/10', severityColor(a.severity))}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      <span className="text-xs font-bold uppercase">{a.severity}</span>
                      <span className="text-xs text-gray-500 dark:text-gray-400 ml-auto">
                        {new Date(a.timestamp).toLocaleTimeString('ko-KR')}
                      </span>
                    </div>
                    <p className="text-sm text-gray-700 dark:text-gray-300">{a.message}</p>
                    <div className="text-xs text-gray-500 mt-1">Score: {((a.score ?? 0) * 100).toFixed(1)}%</div>
                  </div>
                ))
              ) : (
                <p className="text-gray-400 text-sm text-center py-8">경보 없음</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ── Sub-components ──────────────────────────────────────── */
function StatusCard({ icon, label, value, valueClass }: {
  icon: React.ReactNode; label: string; value: string; valueClass?: string;
}) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow p-4 flex items-center gap-3">
      {icon}
      <div>
        <div className="text-xs text-gray-500 dark:text-gray-400">{label}</div>
        <div className={clsx('text-sm font-bold text-gray-900 dark:text-white', valueClass)}>
          {value}
        </div>
      </div>
    </div>
  );
}
