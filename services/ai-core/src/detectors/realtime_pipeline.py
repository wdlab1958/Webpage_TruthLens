"""
realtime_pipeline.py - 실시간 딥페이크 탐지 파이프라인

Rev 3.0 Phase 7: 실시간 파이프라인 + 엣지 배포

WebRTC 입력을 통한 실시간 비디오 스트림 수신 및 분석:
- 적응형 키프레임 선택 (장면 변화 감지, 모든 프레임 분석 불필요)
- 경량 모델 체인: rPPG 실시간 + CNN 경량 + 주파수 빠른 체크
- < 500ms 레이턴시 target
- WebSocket push 경보 (딥페이크 탐지 시)

대응: Deep-Live-Cam, Rope (Live) — 실시간 얼굴 교체 대응
"""

import asyncio
import time
import uuid
import hashlib
import collections
from typing import List, Dict, Any, Optional, Callable, Tuple, Deque
from dataclasses import dataclass, field
from enum import Enum
import numpy as np
from loguru import logger

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV not available — frame processing limited")

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available — CNN detector disabled")

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
    from aiortc.contrib.media import MediaRelay
    AIORTC_AVAILABLE = True
except ImportError:
    AIORTC_AVAILABLE = False
    logger.warning("aiortc not available — WebRTC fallback to HTTP streaming")

try:
    from scipy import fftpack, signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("SciPy not available — frequency analysis limited")

try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    logger.warning("websockets not available — alert system uses callback fallback")


# ─────────────────────────────────────────────
# 상수 & 설정
# ─────────────────────────────────────────────
DEFAULT_LATENCY_TARGET_MS = 500
DEFAULT_KEYFRAME_INTERVAL = 5
SCENE_CHANGE_THRESHOLD = 30.0
MIN_FACE_SIZE = 40
ALERT_COOLDOWN_SECONDS = 5.0
MAX_FRAME_BUFFER_SIZE = 120
RPPG_WINDOW_SIZE = 150       # 약 5초 @ 30fps
CNN_INPUT_SIZE = (224, 224)
FFT_QUICK_SIZE = 256


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────
class AlertSeverity(Enum):
    """경보 심각도 레벨"""
    LOW = "low"               # 의심 신호 약함
    MEDIUM = "medium"         # 단일 탐지기 경고
    HIGH = "high"             # 복수 탐지기 경고
    CRITICAL = "critical"     # 강력한 딥페이크 탐지


class StreamProtocol(Enum):
    """스트림 수신 프로토콜"""
    WEBRTC = "webrtc"
    HTTP_MJPEG = "http_mjpeg"
    FILE_STREAM = "file_stream"


class PipelineState(Enum):
    """파이프라인 상태"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"


# ─────────────────────────────────────────────
# 데이터 클래스
# ─────────────────────────────────────────────
@dataclass
class RealtimeFrame:
    """실시간 프레임 데이터"""
    frame: np.ndarray               # BGR numpy array
    timestamp: float                 # UNIX timestamp (초 단위)
    frame_id: str = ""               # 고유 프레임 ID
    sequence_number: int = 0         # 스트림 내 프레임 순서
    is_keyframe: bool = False        # 키프레임 여부
    face_regions: List[Dict[str, int]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.frame_id:
            self.frame_id = f"rt_{uuid.uuid4().hex[:12]}"


@dataclass
class DetectionResult:
    """단일 탐지기의 실시간 판정 결과"""
    detector_name: str = ""
    fake_probability: float = 0.5
    confidence: float = 0.0
    latency_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RealtimeAnalysisResult:
    """프레임 분석 종합 결과"""
    frame_id: str = ""
    timestamp: float = 0.0
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"       # "REAL" | "FAKE" | "UNCERTAIN"
    is_alert: bool = False
    alert_severity: AlertSeverity = AlertSeverity.LOW
    detector_results: List[DetectionResult] = field(default_factory=list)
    total_latency_ms: float = 0.0
    processing_pipeline: List[str] = field(default_factory=list)
    face_count: int = 0


@dataclass
class AlertEvent:
    """WebSocket 경보 이벤트"""
    alert_id: str = ""
    timestamp: float = 0.0
    severity: AlertSeverity = AlertSeverity.LOW
    frame_id: str = ""
    fake_probability: float = 0.0
    confidence: float = 0.0
    message: str = ""
    detector_details: Dict[str, Any] = field(default_factory=dict)
    thumbnail_b64: Optional[str] = None

    def __post_init__(self):
        if not self.alert_id:
            self.alert_id = f"alert_{uuid.uuid4().hex[:10]}"

    def to_dict(self) -> Dict[str, Any]:
        """JSON 직렬화용 dict 변환"""
        return {
            "alert_id": self.alert_id,
            "timestamp": self.timestamp,
            "severity": self.severity.value,
            "frame_id": self.frame_id,
            "fake_probability": round(self.fake_probability, 4),
            "confidence": round(self.confidence, 4),
            "message": self.message,
            "detector_details": self.detector_details,
        }


@dataclass
class PipelineStats:
    """파이프라인 성능 통계"""
    total_frames_received: int = 0
    total_frames_analyzed: int = 0
    total_keyframes_selected: int = 0
    total_alerts_sent: int = 0
    avg_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    min_latency_ms: float = float("inf")
    fps_input: float = 0.0
    fps_analyzed: float = 0.0
    start_time: float = 0.0
    _latency_sum: float = 0.0

    def update_latency(self, latency_ms: float):
        """레이턴시 통계 갱신"""
        self._latency_sum += latency_ms
        if self.total_frames_analyzed > 0:
            self.avg_latency_ms = self._latency_sum / self.total_frames_analyzed
        self.max_latency_ms = max(self.max_latency_ms, latency_ms)
        self.min_latency_ms = min(self.min_latency_ms, latency_ms)


# ─────────────────────────────────────────────
# 키프레임 선택기
# ─────────────────────────────────────────────
class KeyframeSelector:
    """적응형 키프레임 선택기 — 장면 변화 감지 + 적응형 샘플링

    모든 프레임을 분석하지 않고, 의미 있는 프레임만 선택하여
    레이턴시를 줄이고 처리 효율을 극대화합니다.

    전략:
    1) 히스토그램 기반 장면 변화 감지
    2) 주기적 간격 샘플링 (최소 보장)
    3) 얼굴 영역 변화 감지
    4) 동적 간격 조정 (부하 기반)
    """

    def __init__(
        self,
        scene_threshold: float = SCENE_CHANGE_THRESHOLD,
        min_interval: int = 3,
        max_interval: int = 30,
        default_interval: int = DEFAULT_KEYFRAME_INTERVAL,
    ):
        self._scene_threshold = scene_threshold
        self._min_interval = min_interval
        self._max_interval = max_interval
        self._current_interval = default_interval
        self._prev_hist: Optional[np.ndarray] = None
        self._frames_since_keyframe: int = 0
        self._recent_scene_scores: Deque[float] = collections.deque(maxlen=30)
        self._total_keyframes: int = 0
        self._total_frames: int = 0

        logger.info(
            f"KeyframeSelector initialized: threshold={scene_threshold}, "
            f"interval={default_interval}, range=[{min_interval}, {max_interval}]"
        )

    def _compute_histogram(self, frame: np.ndarray) -> np.ndarray:
        """프레임의 색상 히스토그램 계산"""
        if not CV2_AVAILABLE:
            return np.zeros(256, dtype=np.float32)

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
        hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
        cv2.normalize(hist, hist)
        return hist.flatten()

    def _compute_scene_change_score(self, frame: np.ndarray) -> float:
        """현재 프레임과 이전 프레임 간의 장면 변화 점수 계산"""
        current_hist = self._compute_histogram(frame)

        if self._prev_hist is None:
            self._prev_hist = current_hist
            return 100.0  # 첫 프레임은 항상 키프레임

        # 히스토그램 상관 비교 (Bhattacharyya distance)
        if CV2_AVAILABLE:
            score = cv2.compareHist(
                self._prev_hist.reshape(-1, 1),
                current_hist.reshape(-1, 1),
                cv2.HISTCMP_BHATTACHARYYA,
            )
        else:
            # fallback: L2 distance
            score = float(np.linalg.norm(current_hist - self._prev_hist))

        # 0~100 범위로 정규화
        score = min(score * 100.0, 100.0)
        self._prev_hist = current_hist
        return score

    def _adapt_interval(self):
        """최근 장면 변화 빈도에 따라 샘플링 간격을 동적 조정"""
        if len(self._recent_scene_scores) < 5:
            return

        avg_change = float(np.mean(self._recent_scene_scores))

        if avg_change > self._scene_threshold * 0.8:
            # 장면 변화 활발 → 간격 줄임
            self._current_interval = max(
                self._min_interval,
                self._current_interval - 1,
            )
        elif avg_change < self._scene_threshold * 0.2:
            # 장면 안정 → 간격 늘림
            self._current_interval = min(
                self._max_interval,
                self._current_interval + 1,
            )

    def should_select(self, frame: RealtimeFrame) -> bool:
        """프레임을 키프레임으로 선택할지 판단

        Args:
            frame: 실시간 프레임 데이터

        Returns:
            키프레임 선택 여부
        """
        self._total_frames += 1
        self._frames_since_keyframe += 1

        scene_score = self._compute_scene_change_score(frame.frame)
        self._recent_scene_scores.append(scene_score)

        # 장면 변화 감지
        is_scene_change = scene_score > self._scene_threshold

        # 주기적 강제 선택
        is_periodic = self._frames_since_keyframe >= self._current_interval

        # 얼굴 영역 등장/소멸 감지
        has_face_change = len(frame.face_regions) > 0

        should = is_scene_change or is_periodic or has_face_change

        if should:
            self._frames_since_keyframe = 0
            self._total_keyframes += 1
            self._adapt_interval()
            logger.debug(
                f"Keyframe selected: frame={frame.frame_id}, "
                f"scene={scene_score:.1f}, periodic={is_periodic}, "
                f"face_change={has_face_change}, interval={self._current_interval}"
            )

        return should

    def reset(self):
        """선택기 상태 초기화"""
        self._prev_hist = None
        self._frames_since_keyframe = 0
        self._recent_scene_scores.clear()
        self._total_keyframes = 0
        self._total_frames = 0

    @property
    def stats(self) -> Dict[str, Any]:
        """선택기 통계"""
        ratio = (
            self._total_keyframes / self._total_frames
            if self._total_frames > 0
            else 0.0
        )
        return {
            "total_frames": self._total_frames,
            "total_keyframes": self._total_keyframes,
            "selection_ratio": round(ratio, 4),
            "current_interval": self._current_interval,
        }


# ─────────────────────────────────────────────
# 경량 CNN 탐지기 (fallback 포함)
# ─────────────────────────────────────────────
class _LightweightCNNModel(nn.Module):
    """MobileNet 스타일 경량 딥페이크 탐지 CNN

    추론 시간 < 50ms (CPU), < 5ms (GPU)
    """

    def __init__(self, num_classes: int = 2):
        super().__init__()
        self.features = nn.Sequential(
            # Depthwise separable conv blocks
            self._depthwise_block(3, 32, stride=2),
            self._depthwise_block(32, 64, stride=1),
            self._depthwise_block(64, 128, stride=2),
            self._depthwise_block(128, 128, stride=1),
            self._depthwise_block(128, 256, stride=2),
            self._depthwise_block(256, 256, stride=1),
            self._depthwise_block(256, 512, stride=2),
        )
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.classifier = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(512, num_classes),
        )

    @staticmethod
    def _depthwise_block(in_ch: int, out_ch: int, stride: int = 1) -> nn.Sequential:
        return nn.Sequential(
            # Depthwise
            nn.Conv2d(in_ch, in_ch, 3, stride, 1, groups=in_ch, bias=False),
            nn.BatchNorm2d(in_ch),
            nn.ReLU6(inplace=True),
            # Pointwise
            nn.Conv2d(in_ch, out_ch, 1, 1, 0, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU6(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)
        x = self.pool(x)
        x = x.view(x.size(0), -1)
        x = self.classifier(x)
        return x


class _LightweightCNNDetector:
    """경량 CNN 기반 딥페이크 탐지기

    PyTorch 불가 시 히스토그램/통계 기반 fallback 사용.
    """

    def __init__(self, model_path: Optional[str] = None):
        self._model: Optional[nn.Module] = None
        self._device = "cpu"
        self._fallback_mode = False

        if TORCH_AVAILABLE:
            try:
                self._device = "cuda" if torch.cuda.is_available() else "cpu"
                self._model = _LightweightCNNModel(num_classes=2)
                if model_path:
                    state = torch.load(model_path, map_location=self._device)
                    self._model.load_state_dict(state)
                self._model.to(self._device)
                self._model.eval()
                logger.info(f"Lightweight CNN loaded on {self._device}")
            except Exception as e:
                logger.warning(f"CNN model load failed ({e}), using fallback")
                self._fallback_mode = True
        else:
            self._fallback_mode = True

    async def predict(self, frame: np.ndarray) -> DetectionResult:
        """프레임 딥페이크 확률 예측"""
        t0 = time.perf_counter()

        if self._fallback_mode or self._model is None:
            result = await self._fallback_predict(frame)
        else:
            result = await self._cnn_predict(frame)

        result.latency_ms = (time.perf_counter() - t0) * 1000
        return result

    async def _cnn_predict(self, frame: np.ndarray) -> DetectionResult:
        """CNN 기반 예측"""
        try:
            img = cv2.resize(frame, CNN_INPUT_SIZE)
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            tensor = torch.from_numpy(img).float().permute(2, 0, 1) / 255.0
            tensor = tensor.unsqueeze(0).to(self._device)

            with torch.no_grad():
                logits = self._model(tensor)
                probs = F.softmax(logits, dim=1)
                fake_prob = float(probs[0, 1])

            return DetectionResult(
                detector_name="lightweight_cnn",
                fake_probability=fake_prob,
                confidence=abs(fake_prob - 0.5) * 2.0,
                details={"method": "cnn", "device": self._device},
            )
        except Exception as e:
            logger.warning(f"CNN prediction failed: {e}")
            return await self._fallback_predict(frame)

    async def _fallback_predict(self, frame: np.ndarray) -> DetectionResult:
        """통계 기반 fallback 예측"""
        try:
            if CV2_AVAILABLE:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            else:
                gray = np.mean(frame, axis=2).astype(np.uint8) if len(frame.shape) == 3 else frame

            # 에지 분포 분석 — 딥페이크는 에지 분포가 자연과 다름
            laplacian_var = float(np.var(cv2.Laplacian(gray, cv2.CV_64F))) if CV2_AVAILABLE else float(np.var(gray))

            # 정규화 (경험적 범위 0~2000)
            edge_score = min(laplacian_var / 2000.0, 1.0)

            # 색상 채널 일관성
            if len(frame.shape) == 3:
                channel_stds = [float(np.std(frame[:, :, c])) for c in range(3)]
                channel_var = float(np.var(channel_stds))
                color_score = min(channel_var / 500.0, 1.0)
            else:
                color_score = 0.5

            fake_prob = 0.3 * edge_score + 0.3 * color_score + 0.4 * 0.5
            fake_prob = max(0.0, min(1.0, fake_prob))

            return DetectionResult(
                detector_name="lightweight_cnn_fallback",
                fake_probability=fake_prob,
                confidence=max(0.1, abs(fake_prob - 0.5)),
                details={
                    "method": "statistical_fallback",
                    "laplacian_var": round(laplacian_var, 2),
                    "channel_var": round(color_score, 4),
                },
            )
        except Exception as e:
            logger.error(f"Fallback prediction failed: {e}")
            return DetectionResult(
                detector_name="lightweight_cnn_fallback",
                fake_probability=0.5,
                confidence=0.0,
                details={"error": str(e)},
            )


# ─────────────────────────────────────────────
# rPPG 실시간 체크
# ─────────────────────────────────────────────
class _FastRPPGChecker:
    """실시간 rPPG 기반 생체 신호 검증

    CHROM 방식의 경량 구현 — 얼굴 ROI에서 피부색 변화를
    추적하여 심박 신호 유무를 빠르게 확인.

    딥페이크(특히 Deep-Live-Cam, Rope Live)는 rPPG 신호가
    부재하거나 비정상적 패턴을 보임.
    """

    def __init__(self, window_size: int = RPPG_WINDOW_SIZE):
        self._window_size = window_size
        self._signal_buffer: Deque[np.ndarray] = collections.deque(maxlen=window_size)
        self._timestamp_buffer: Deque[float] = collections.deque(maxlen=window_size)

    def add_sample(self, frame: np.ndarray, face_roi: Optional[Dict[str, int]], timestamp: float):
        """프레임에서 rPPG 샘플 수집"""
        if face_roi is None:
            return

        try:
            x, y, w, h = face_roi["x"], face_roi["y"], face_roi["w"], face_roi["h"]
            # 이마 영역 추출 (rPPG 신호가 강한 영역)
            forehead_y = y + int(h * 0.1)
            forehead_h = int(h * 0.2)
            roi = frame[forehead_y:forehead_y + forehead_h, x:x + w]

            if roi.size == 0:
                return

            # 채널 평균
            mean_rgb = np.mean(roi, axis=(0, 1))  # (B, G, R) in OpenCV
            self._signal_buffer.append(mean_rgb)
            self._timestamp_buffer.append(timestamp)
        except Exception as e:
            logger.debug(f"rPPG sample collection failed: {e}")

    async def check(self) -> DetectionResult:
        """현재 축적된 신호에서 rPPG 유효성 검사"""
        t0 = time.perf_counter()

        if len(self._signal_buffer) < 30:
            return DetectionResult(
                detector_name="fast_rppg",
                fake_probability=0.5,
                confidence=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000,
                details={"status": "insufficient_samples", "samples": len(self._signal_buffer)},
            )

        try:
            signals = np.array(list(self._signal_buffer))
            timestamps = np.array(list(self._timestamp_buffer))

            # CHROM 간이 구현
            r_channel = signals[:, 2]  # OpenCV BGR → R
            g_channel = signals[:, 1]  # G
            b_channel = signals[:, 0]  # B

            # 정규화
            r_norm = r_channel / (np.mean(r_channel) + 1e-8) - 1.0
            g_norm = g_channel / (np.mean(g_channel) + 1e-8) - 1.0
            b_norm = b_channel / (np.mean(b_channel) + 1e-8) - 1.0

            # CHROM 신호: X = 3R - 2G, Y = 1.5R + G - 1.5B
            x_sig = 3.0 * r_norm - 2.0 * g_norm
            y_sig = 1.5 * r_norm + g_norm - 1.5 * b_norm

            # 밴드패스 대체: 이동 평균 제거
            window = min(15, len(x_sig) // 3)
            if window > 1:
                kernel = np.ones(window) / window
                x_sig = x_sig - np.convolve(x_sig, kernel, mode="same")
                y_sig = y_sig - np.convolve(y_sig, kernel, mode="same")

            # 신호 품질 평가
            alpha = np.std(x_sig) / (np.std(y_sig) + 1e-8)
            pulse_signal = x_sig - alpha * y_sig

            # FFT로 심박 주파수 탐색
            if SCIPY_AVAILABLE:
                dt = np.mean(np.diff(timestamps)) if len(timestamps) > 1 else 1.0 / 30.0
                freqs = np.fft.rfftfreq(len(pulse_signal), d=dt)
                fft_mag = np.abs(np.fft.rfft(pulse_signal))

                # 심박 주파수 범위: 0.7 ~ 3.5 Hz (42 ~ 210 bpm)
                hr_mask = (freqs >= 0.7) & (freqs <= 3.5)
                if np.any(hr_mask):
                    hr_fft = fft_mag[hr_mask]
                    peak_power = float(np.max(hr_fft))
                    total_power = float(np.sum(fft_mag[1:])) + 1e-8
                    snr = peak_power / total_power

                    # rPPG SNR > 0.15 → 자연스러운 심박 있음 → real
                    # rPPG SNR < 0.05 → 심박 없음 → 의심
                    if snr > 0.15:
                        fake_prob = max(0.1, 0.5 - snr * 2.0)
                    elif snr < 0.05:
                        fake_prob = min(0.9, 0.7 + (0.05 - snr) * 4.0)
                    else:
                        fake_prob = 0.5

                    peak_freq = float(freqs[hr_mask][np.argmax(hr_fft)])
                    estimated_bpm = peak_freq * 60.0
                else:
                    fake_prob = 0.6
                    snr = 0.0
                    estimated_bpm = 0.0
            else:
                # SciPy 없으면 신호 분산 기반 판단
                signal_var = float(np.var(pulse_signal))
                fake_prob = 0.7 if signal_var < 0.0001 else 0.3
                snr = signal_var
                estimated_bpm = 0.0

            confidence = min(0.9, len(self._signal_buffer) / self._window_size)

            return DetectionResult(
                detector_name="fast_rppg",
                fake_probability=max(0.0, min(1.0, fake_prob)),
                confidence=confidence,
                latency_ms=(time.perf_counter() - t0) * 1000,
                details={
                    "snr": round(snr, 4),
                    "estimated_bpm": round(estimated_bpm, 1),
                    "samples_used": len(self._signal_buffer),
                },
            )
        except Exception as e:
            logger.warning(f"rPPG check failed: {e}")
            return DetectionResult(
                detector_name="fast_rppg",
                fake_probability=0.5,
                confidence=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000,
                details={"error": str(e)},
            )

    def reset(self):
        """버퍼 초기화"""
        self._signal_buffer.clear()
        self._timestamp_buffer.clear()


# ─────────────────────────────────────────────
# 빠른 주파수 체크
# ─────────────────────────────────────────────
class _QuickFrequencyChecker:
    """주파수 도메인 빠른 딥페이크 검사

    전체 주파수 분석 대비 축소된 FFT로 빠르게 GAN/DM 아티팩트를 탐지.
    Full 분석은 frequency_analyzer.py 참조.
    """

    def __init__(self, fft_size: int = FFT_QUICK_SIZE):
        self._fft_size = fft_size

    async def check(self, frame: np.ndarray) -> DetectionResult:
        """빠른 주파수 분석"""
        t0 = time.perf_counter()

        try:
            if CV2_AVAILABLE:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
                gray = cv2.resize(gray, (self._fft_size, self._fft_size))
            else:
                if len(frame.shape) == 3:
                    gray = np.mean(frame, axis=2).astype(np.float32)
                else:
                    gray = frame.astype(np.float32)

            # 2D FFT
            f_transform = np.fft.fft2(gray.astype(np.float64))
            f_shift = np.fft.fftshift(f_transform)
            magnitude = np.log1p(np.abs(f_shift))

            # 방사형 평균 스펙트럼 계산
            center = self._fft_size // 2
            y, x = np.ogrid[:self._fft_size, :self._fft_size]
            radius = np.sqrt((x - center) ** 2 + (y - center) ** 2).astype(int)
            max_r = center

            radial_profile = np.zeros(max_r)
            for r in range(max_r):
                mask = radius == r
                if np.any(mask):
                    radial_profile[r] = float(np.mean(magnitude[mask]))

            # GAN 핑거프린트: 고주파 영역의 비정상적 피크
            if max_r > 10:
                mid_freq = radial_profile[max_r // 4: max_r * 3 // 4]
                high_freq = radial_profile[max_r * 3 // 4:]

                mid_mean = float(np.mean(mid_freq)) + 1e-8
                high_mean = float(np.mean(high_freq)) + 1e-8

                # GAN은 mid-frequency에 특이한 피크가 나타남
                mid_peak_ratio = float(np.max(mid_freq)) / mid_mean
                high_drop = high_mean / mid_mean

                # 자연 이미지: 부드러운 감쇠, GAN: 불규칙한 피크
                spectral_irregularity = float(np.std(np.diff(radial_profile[5:])))

                # 경험적 스코어링
                fake_indicators = 0.0
                total_weight = 0.0

                # 중간 주파수 피크 비율이 높으면 GAN 의심
                if mid_peak_ratio > 3.0:
                    fake_indicators += 0.3
                total_weight += 0.3

                # 고주파 급감 → DM 의심
                if high_drop < 0.1:
                    fake_indicators += 0.3
                total_weight += 0.3

                # 스펙트럼 불규칙성
                if spectral_irregularity > 0.5:
                    fake_indicators += 0.4
                total_weight += 0.4

                fake_prob = fake_indicators / total_weight if total_weight > 0 else 0.5
            else:
                fake_prob = 0.5
                mid_peak_ratio = 0.0
                spectral_irregularity = 0.0

            return DetectionResult(
                detector_name="quick_frequency",
                fake_probability=max(0.0, min(1.0, fake_prob)),
                confidence=0.5,  # 빠른 체크이므로 신뢰도 중간
                latency_ms=(time.perf_counter() - t0) * 1000,
                details={
                    "method": "radial_fft",
                    "mid_peak_ratio": round(mid_peak_ratio, 3) if 'mid_peak_ratio' in dir() else 0.0,
                    "spectral_irregularity": round(spectral_irregularity, 4) if 'spectral_irregularity' in dir() else 0.0,
                },
            )
        except Exception as e:
            logger.warning(f"Quick frequency check failed: {e}")
            return DetectionResult(
                detector_name="quick_frequency",
                fake_probability=0.5,
                confidence=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000,
                details={"error": str(e)},
            )


# ─────────────────────────────────────────────
# 경량 모델 체인
# ─────────────────────────────────────────────
class LightweightDetectorChain:
    """경량 탐지기 체인 — 3단계 순차 실행

    1. rPPG 실시간 체크 (축적형, < 10ms per frame)
    2. 경량 CNN 추론 (< 50ms)
    3. 주파수 빠른 체크 (< 30ms)

    총 레이턴시 목표: < 100ms (키프레임 당)

    가중 앙상블로 최종 판정을 생성하며,
    조기 종료(early stopping)를 지원합니다.
    """

    def __init__(
        self,
        cnn_model_path: Optional[str] = None,
        rppg_window: int = RPPG_WINDOW_SIZE,
        early_stop_threshold: float = 0.85,
        weights: Optional[Dict[str, float]] = None,
    ):
        self._rppg = _FastRPPGChecker(window_size=rppg_window)
        self._cnn = _LightweightCNNDetector(model_path=cnn_model_path)
        self._freq = _QuickFrequencyChecker()
        self._early_stop = early_stop_threshold

        self._weights = weights or {
            "fast_rppg": 0.35,
            "lightweight_cnn": 0.40,
            "quick_frequency": 0.25,
        }

        logger.info(
            f"LightweightDetectorChain initialized: "
            f"weights={self._weights}, early_stop={self._early_stop}"
        )

    def feed_rppg_sample(self, frame: np.ndarray, face_roi: Optional[Dict[str, int]], timestamp: float):
        """rPPG 샘플 축적 (키프레임이 아닌 프레임에서도 호출 가능)"""
        self._rppg.add_sample(frame, face_roi, timestamp)

    async def analyze(self, frame: RealtimeFrame) -> RealtimeAnalysisResult:
        """키프레임 3단계 분석 수행"""
        t0 = time.perf_counter()
        results: List[DetectionResult] = []
        pipeline_stages: List[str] = []

        # Stage 1: rPPG 체크
        rppg_result = await self._rppg.check()
        results.append(rppg_result)
        pipeline_stages.append("rppg")

        # 조기 종료 판단
        if rppg_result.confidence > 0.7 and rppg_result.fake_probability > self._early_stop:
            logger.debug(f"Early stop after rPPG: prob={rppg_result.fake_probability:.3f}")
            return self._build_result(frame, results, pipeline_stages, t0)

        # Stage 2: CNN 추론
        cnn_result = await self._cnn.predict(frame.frame)
        results.append(cnn_result)
        pipeline_stages.append("cnn")

        # 조기 종료 (rPPG + CNN 둘 다 강하게 판정)
        avg_prob = (rppg_result.fake_probability * self._weights.get("fast_rppg", 0.35)
                    + cnn_result.fake_probability * self._weights.get("lightweight_cnn", 0.4))
        avg_weight = self._weights.get("fast_rppg", 0.35) + self._weights.get("lightweight_cnn", 0.4)
        if avg_weight > 0:
            combined = avg_prob / avg_weight
            if combined > self._early_stop and min(rppg_result.confidence, cnn_result.confidence) > 0.5:
                logger.debug(f"Early stop after CNN: combined={combined:.3f}")
                return self._build_result(frame, results, pipeline_stages, t0)

        # Stage 3: 주파수 체크
        freq_result = await self._freq.check(frame.frame)
        results.append(freq_result)
        pipeline_stages.append("frequency")

        return self._build_result(frame, results, pipeline_stages, t0)

    def _build_result(
        self,
        frame: RealtimeFrame,
        results: List[DetectionResult],
        stages: List[str],
        t0: float,
    ) -> RealtimeAnalysisResult:
        """개별 탐지 결과를 가중 앙상블로 통합"""
        total_latency = (time.perf_counter() - t0) * 1000

        weighted_sum = 0.0
        weight_sum = 0.0
        confidence_sum = 0.0

        for r in results:
            w = self._weights.get(r.detector_name, 0.25)
            weighted_sum += r.fake_probability * w * r.confidence
            weight_sum += w * r.confidence
            confidence_sum += r.confidence

        fake_prob = weighted_sum / weight_sum if weight_sum > 0 else 0.5
        confidence = confidence_sum / len(results) if results else 0.0

        if fake_prob >= 0.7:
            verdict = "FAKE"
        elif fake_prob <= 0.3:
            verdict = "REAL"
        else:
            verdict = "UNCERTAIN"

        # 알림 여부 결정
        is_alert = fake_prob >= 0.65 and confidence >= 0.4

        if fake_prob >= 0.85 and confidence >= 0.6:
            severity = AlertSeverity.CRITICAL
        elif fake_prob >= 0.75:
            severity = AlertSeverity.HIGH
        elif fake_prob >= 0.65:
            severity = AlertSeverity.MEDIUM
        else:
            severity = AlertSeverity.LOW

        return RealtimeAnalysisResult(
            frame_id=frame.frame_id,
            timestamp=frame.timestamp,
            fake_probability=round(fake_prob, 4),
            confidence=round(confidence, 4),
            verdict=verdict,
            is_alert=is_alert,
            alert_severity=severity,
            detector_results=results,
            total_latency_ms=round(total_latency, 2),
            processing_pipeline=stages,
            face_count=len(frame.face_regions),
        )

    def reset(self):
        """체인 상태 초기화"""
        self._rppg.reset()


# ─────────────────────────────────────────────
# 실시간 경보 시스템
# ─────────────────────────────────────────────
class RealtimeAlertSystem:
    """WebSocket 기반 실시간 경보 시스템

    딥페이크 탐지 시 WebSocket을 통해 클라이언트에게
    즉시 경보를 push 합니다.

    기능:
    - 쿨다운: 동일 세션에서 연속 경보 방지
    - 심각도 필터링: 최소 심각도 이상만 전송
    - 콜백 지원: WebSocket 불가 시 콜백 함수로 대체
    - 경보 히스토리 보관
    """

    def __init__(
        self,
        ws_url: Optional[str] = None,
        cooldown_seconds: float = ALERT_COOLDOWN_SECONDS,
        min_severity: AlertSeverity = AlertSeverity.MEDIUM,
        alert_callback: Optional[Callable] = None,
        max_history: int = 100,
    ):
        self._ws_url = ws_url
        self._cooldown = cooldown_seconds
        self._min_severity = min_severity
        self._callback = alert_callback
        self._last_alert_time: float = 0.0
        self._ws_connection = None
        self._alert_history: Deque[AlertEvent] = collections.deque(maxlen=max_history)
        self._total_alerts_sent: int = 0
        self._severity_order = {
            AlertSeverity.LOW: 0,
            AlertSeverity.MEDIUM: 1,
            AlertSeverity.HIGH: 2,
            AlertSeverity.CRITICAL: 3,
        }

        logger.info(
            f"RealtimeAlertSystem initialized: "
            f"cooldown={cooldown_seconds}s, min_severity={min_severity.value}"
        )

    def _severity_meets_threshold(self, severity: AlertSeverity) -> bool:
        """심각도가 최소 기준 이상인지 확인"""
        return self._severity_order.get(severity, 0) >= self._severity_order.get(self._min_severity, 0)

    def _is_cooldown_active(self) -> bool:
        """쿨다운 기간 중인지 확인"""
        return (time.time() - self._last_alert_time) < self._cooldown

    async def connect(self):
        """WebSocket 연결 수립"""
        if not self._ws_url:
            logger.debug("No WebSocket URL configured, using callback mode")
            return

        if not WEBSOCKETS_AVAILABLE:
            logger.warning("websockets library not available, using callback mode")
            return

        try:
            self._ws_connection = await websockets.connect(self._ws_url)
            logger.info(f"WebSocket connected: {self._ws_url}")
        except Exception as e:
            logger.warning(f"WebSocket connection failed ({e}), falling back to callback mode")
            self._ws_connection = None

    async def disconnect(self):
        """WebSocket 연결 해제"""
        if self._ws_connection:
            try:
                await self._ws_connection.close()
                logger.info("WebSocket disconnected")
            except Exception as e:
                logger.debug(f"WebSocket disconnect error: {e}")
            finally:
                self._ws_connection = None

    async def send_alert(self, result: RealtimeAnalysisResult) -> Optional[AlertEvent]:
        """분석 결과에 따라 경보 전송

        Args:
            result: 실시간 분석 결과

        Returns:
            전송된 AlertEvent 또는 None (전송 조건 미충족)
        """
        if not result.is_alert:
            return None

        if not self._severity_meets_threshold(result.alert_severity):
            return None

        if self._is_cooldown_active():
            logger.debug(
                f"Alert suppressed (cooldown): frame={result.frame_id}, "
                f"prob={result.fake_probability:.3f}"
            )
            return None

        alert = AlertEvent(
            timestamp=result.timestamp,
            severity=result.alert_severity,
            frame_id=result.frame_id,
            fake_probability=result.fake_probability,
            confidence=result.confidence,
            message=self._build_message(result),
            detector_details={
                r.detector_name: {
                    "probability": round(r.fake_probability, 4),
                    "confidence": round(r.confidence, 4),
                }
                for r in result.detector_results
            },
        )

        # 전송
        sent = await self._dispatch_alert(alert)
        if sent:
            self._last_alert_time = time.time()
            self._alert_history.append(alert)
            self._total_alerts_sent += 1
            logger.warning(
                f"🚨 DEEPFAKE ALERT [{alert.severity.value.upper()}]: "
                f"frame={alert.frame_id}, prob={alert.fake_probability:.3f}, "
                f"conf={alert.confidence:.3f}"
            )

        return alert

    def _build_message(self, result: RealtimeAnalysisResult) -> str:
        """경보 메시지 구성"""
        severity_labels = {
            AlertSeverity.LOW: "의심 신호 감지",
            AlertSeverity.MEDIUM: "딥페이크 의심 감지",
            AlertSeverity.HIGH: "딥페이크 가능성 높음",
            AlertSeverity.CRITICAL: "딥페이크 강력 탐지",
        }
        label = severity_labels.get(result.alert_severity, "알 수 없는 경보")
        detectors = ", ".join(result.processing_pipeline)
        return (
            f"[{label}] 탐지 확률: {result.fake_probability:.1%}, "
            f"신뢰도: {result.confidence:.1%}, "
            f"분석 파이프라인: {detectors}, "
            f"레이턴시: {result.total_latency_ms:.0f}ms"
        )

    async def _dispatch_alert(self, alert: AlertEvent) -> bool:
        """경보를 WebSocket 또는 콜백으로 전달"""
        import json

        payload = json.dumps(alert.to_dict(), ensure_ascii=False)
        sent = False

        # WebSocket 전송 시도
        if self._ws_connection:
            try:
                await self._ws_connection.send(payload)
                sent = True
            except Exception as e:
                logger.warning(f"WebSocket send failed: {e}")
                self._ws_connection = None

        # 콜백 전송
        if self._callback:
            try:
                result = self._callback(alert)
                if asyncio.iscoroutine(result):
                    await result
                sent = True
            except Exception as e:
                logger.warning(f"Alert callback failed: {e}")

        if not sent:
            logger.debug(f"Alert logged only (no transport): {alert.alert_id}")
            sent = True  # 히스토리에는 기록

        return sent

    @property
    def history(self) -> List[AlertEvent]:
        """경보 히스토리"""
        return list(self._alert_history)

    @property
    def stats(self) -> Dict[str, Any]:
        """경보 시스템 통계"""
        severity_counts: Dict[str, int] = {}
        for a in self._alert_history:
            key = a.severity.value
            severity_counts[key] = severity_counts.get(key, 0) + 1
        return {
            "total_alerts_sent": self._total_alerts_sent,
            "history_size": len(self._alert_history),
            "severity_counts": severity_counts,
            "cooldown_seconds": self._cooldown,
            "min_severity": self._min_severity.value,
        }


# ─────────────────────────────────────────────
# 얼굴 검출 (경량)
# ─────────────────────────────────────────────
class _FaceDetectorLight:
    """경량 얼굴 검출 — Haar Cascade 또는 DNN fallback

    실시간 파이프라인에서 사용하는 빠른 얼굴 검출기.
    """

    def __init__(self):
        self._cascade = None
        self._dnn_net = None

        if CV2_AVAILABLE:
            try:
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                self._cascade = cv2.CascadeClassifier(cascade_path)
                if self._cascade.empty():
                    self._cascade = None
                    logger.warning("Haar cascade load failed")
                else:
                    logger.info("Face detector initialized (Haar cascade)")
            except Exception as e:
                logger.warning(f"Face detector init failed: {e}")

    def detect(self, frame: np.ndarray) -> List[Dict[str, int]]:
        """얼굴 영역 검출"""
        if self._cascade is None or not CV2_AVAILABLE:
            return []

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self._cascade.detectMultiScale(
                gray,
                scaleFactor=1.2,
                minNeighbors=4,
                minSize=(MIN_FACE_SIZE, MIN_FACE_SIZE),
            )

            if len(faces) == 0:
                return []

            return [
                {"x": int(x), "y": int(y), "w": int(w), "h": int(h)}
                for (x, y, w, h) in faces
            ]
        except Exception as e:
            logger.debug(f"Face detection failed: {e}")
            return []


# ─────────────────────────────────────────────
# WebRTC 스트림 수신기
# ─────────────────────────────────────────────
class _WebRTCReceiver:
    """WebRTC 비디오 스트림 수신기

    aiortc 사용 가능 시 WebRTC, 불가 시 HTTP MJPEG 폴백.
    """

    def __init__(self):
        self._peer_connection: Optional[Any] = None
        self._frame_queue: asyncio.Queue = asyncio.Queue(maxsize=MAX_FRAME_BUFFER_SIZE)
        self._running = False
        self._protocol = StreamProtocol.WEBRTC if AIORTC_AVAILABLE else StreamProtocol.HTTP_MJPEG

        logger.info(f"Stream receiver initialized: protocol={self._protocol.value}")

    @property
    def protocol(self) -> StreamProtocol:
        return self._protocol

    async def start_webrtc(self, offer_sdp: str, offer_type: str = "offer") -> Optional[str]:
        """WebRTC 연결 시작 및 SDP 응답 반환"""
        if not AIORTC_AVAILABLE:
            logger.warning("aiortc not available, cannot start WebRTC")
            return None

        try:
            self._peer_connection = RTCPeerConnection()
            offer = RTCSessionDescription(sdp=offer_sdp, type=offer_type)
            await self._peer_connection.setRemoteDescription(offer)

            @self._peer_connection.on("track")
            async def on_track(track):
                if track.kind == "video":
                    self._running = True
                    logger.info("WebRTC video track received")
                    asyncio.ensure_future(self._receive_frames(track))

            answer = await self._peer_connection.createAnswer()
            await self._peer_connection.setLocalDescription(answer)
            return self._peer_connection.localDescription.sdp
        except Exception as e:
            logger.error(f"WebRTC start failed: {e}")
            return None

    async def _receive_frames(self, track):
        """트랙에서 프레임 수신 루프"""
        seq = 0
        while self._running:
            try:
                av_frame = await track.recv()
                img = av_frame.to_ndarray(format="bgr24")
                rt_frame = RealtimeFrame(
                    frame=img,
                    timestamp=time.time(),
                    sequence_number=seq,
                )
                seq += 1

                if not self._frame_queue.full():
                    await self._frame_queue.put(rt_frame)
                else:
                    # 버퍼 초과 시 오래된 프레임 버림
                    try:
                        self._frame_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                    await self._frame_queue.put(rt_frame)
            except Exception as e:
                if self._running:
                    logger.warning(f"Frame receive error: {e}")
                break

        logger.info("Frame receive loop ended")

    async def push_frame(self, frame: np.ndarray, timestamp: Optional[float] = None):
        """외부에서 프레임을 직접 주입 (HTTP MJPEG / 파일 스트림 폴백용)"""
        rt_frame = RealtimeFrame(
            frame=frame,
            timestamp=timestamp or time.time(),
        )
        if not self._frame_queue.full():
            await self._frame_queue.put(rt_frame)

    async def get_frame(self, timeout: float = 1.0) -> Optional[RealtimeFrame]:
        """다음 프레임 가져오기"""
        try:
            return await asyncio.wait_for(self._frame_queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    async def stop(self):
        """수신 종료"""
        self._running = False
        if self._peer_connection:
            try:
                await self._peer_connection.close()
            except Exception as e:
                logger.debug(f"Peer connection close error: {e}")
            self._peer_connection = None

    @property
    def queue_size(self) -> int:
        return self._frame_queue.qsize()


# ─────────────────────────────────────────────
# 메인 오케스트레이터: RealtimePipeline
# ─────────────────────────────────────────────
class RealtimePipeline:
    """실시간 딥페이크 탐지 파이프라인 — 메인 오케스트레이터

    WebRTC 또는 HTTP 스트림에서 비디오 프레임을 수신하고,
    적응형 키프레임 선택 → 경량 탐지 체인 → 경보 시스템으로
    End-to-End 실시간 분석을 수행합니다.

    Target latency: < 500ms per keyframe analysis

    대응 시나리오:
    - Deep-Live-Cam: 실시간 얼굴 교체 탐지
    - Rope (Live): 라이브 스트림 변조 탐지
    - 화상 회의 딥페이크: Zoom/Teams 등에서의 얼굴 변조
    """

    def __init__(
        self,
        session_id: Optional[str] = None,
        cnn_model_path: Optional[str] = None,
        ws_alert_url: Optional[str] = None,
        alert_callback: Optional[Callable] = None,
        latency_target_ms: float = DEFAULT_LATENCY_TARGET_MS,
        alert_cooldown: float = ALERT_COOLDOWN_SECONDS,
        min_alert_severity: AlertSeverity = AlertSeverity.MEDIUM,
        detector_weights: Optional[Dict[str, float]] = None,
    ):
        self.session_id = session_id or f"session_{uuid.uuid4().hex[:10]}"
        self._latency_target = latency_target_ms

        # 하위 컴포넌트 초기화
        self._receiver = _WebRTCReceiver()
        self._face_detector = _FaceDetectorLight()
        self._keyframe_selector = KeyframeSelector()
        self._detector_chain = LightweightDetectorChain(
            cnn_model_path=cnn_model_path,
            weights=detector_weights,
        )
        self._alert_system = RealtimeAlertSystem(
            ws_url=ws_alert_url,
            cooldown_seconds=alert_cooldown,
            min_severity=min_alert_severity,
            alert_callback=alert_callback,
        )

        self._state = PipelineState.IDLE
        self._stats = PipelineStats()
        self._analysis_results: Deque[RealtimeAnalysisResult] = collections.deque(maxlen=500)
        self._stop_event = asyncio.Event()

        logger.info(
            f"RealtimePipeline initialized: session={self.session_id}, "
            f"latency_target={latency_target_ms}ms, protocol={self._receiver.protocol.value}"
        )

    # ── 라이프사이클 ──

    async def start_webrtc(self, offer_sdp: str) -> Optional[str]:
        """WebRTC 세션 시작

        Args:
            offer_sdp: 클라이언트의 SDP offer

        Returns:
            SDP answer 문자열 또는 None
        """
        answer = await self._receiver.start_webrtc(offer_sdp)
        if answer:
            await self._alert_system.connect()
            self._state = PipelineState.RUNNING
            self._stats.start_time = time.time()
            logger.info(f"Pipeline started via WebRTC: session={self.session_id}")
        return answer

    async def start_push_mode(self):
        """Push 모드 시작 (외부에서 push_frame()으로 프레임 주입)"""
        await self._alert_system.connect()
        self._state = PipelineState.RUNNING
        self._stats.start_time = time.time()
        self._stop_event.clear()
        logger.info(f"Pipeline started in push mode: session={self.session_id}")

    async def push_frame(self, frame: np.ndarray, timestamp: Optional[float] = None):
        """외부에서 프레임 주입 (HTTP MJPEG, 파일 스트림 등)"""
        if self._state != PipelineState.RUNNING:
            return
        await self._receiver.push_frame(frame, timestamp)

    async def stop(self):
        """파이프라인 중지"""
        logger.info(f"Stopping pipeline: session={self.session_id}")
        self._state = PipelineState.STOPPING
        self._stop_event.set()
        await self._receiver.stop()
        await self._alert_system.disconnect()
        self._state = PipelineState.IDLE
        logger.info(
            f"Pipeline stopped: session={self.session_id}, "
            f"frames_analyzed={self._stats.total_frames_analyzed}, "
            f"alerts={self._stats.total_alerts_sent}"
        )

    # ── 메인 처리 루프 ──

    async def run(self):
        """메인 프레임 처리 루프

        이 코루틴은 파이프라인이 stop() 될 때까지 실행됩니다.
        각 프레임을 수신하고, 키프레임 선택 후 탐지 체인을 실행합니다.
        """
        if self._state != PipelineState.RUNNING:
            logger.warning("Pipeline not in RUNNING state, call start first")
            return

        logger.info(f"Processing loop started: session={self.session_id}")

        while not self._stop_event.is_set():
            frame = await self._receiver.get_frame(timeout=0.5)
            if frame is None:
                continue

            self._stats.total_frames_received += 1

            try:
                result = await self._process_frame(frame)
                if result:
                    self._analysis_results.append(result)

                    # FPS 통계 갱신
                    elapsed = time.time() - self._stats.start_time
                    if elapsed > 0:
                        self._stats.fps_input = self._stats.total_frames_received / elapsed
                        self._stats.fps_analyzed = self._stats.total_frames_analyzed / elapsed

            except Exception as e:
                logger.error(f"Frame processing error: {e}")

        logger.info(f"Processing loop ended: session={self.session_id}")

    async def _process_frame(self, frame: RealtimeFrame) -> Optional[RealtimeAnalysisResult]:
        """단일 프레임 처리

        1. 얼굴 검출
        2. rPPG 샘플 축적 (모든 프레임)
        3. 키프레임 여부 판단
        4. 키프레임이면 → 탐지 체인 실행 → 경보 확인
        """
        # 얼굴 검출
        face_regions = self._face_detector.detect(frame.frame)
        frame.face_regions = face_regions

        # rPPG 샘플 축적 (모든 프레임에서, 첫 번째 얼굴 사용)
        primary_face = face_regions[0] if face_regions else None
        self._detector_chain.feed_rppg_sample(frame.frame, primary_face, frame.timestamp)

        # 키프레임 선택
        if not self._keyframe_selector.should_select(frame):
            return None

        frame.is_keyframe = True
        self._stats.total_keyframes_selected += 1

        # 탐지 체인 실행
        result = await self._detector_chain.analyze(frame)
        self._stats.total_frames_analyzed += 1
        self._stats.update_latency(result.total_latency_ms)

        # 레이턴시 초과 경고
        if result.total_latency_ms > self._latency_target:
            logger.warning(
                f"Latency exceeded target: {result.total_latency_ms:.1f}ms "
                f"> {self._latency_target}ms (frame={frame.frame_id})"
            )

        # 경보 확인 및 전송
        if result.is_alert:
            alert = await self._alert_system.send_alert(result)
            if alert:
                self._stats.total_alerts_sent += 1

        return result

    # ── 단일 프레임 분석 (비 스트리밍) ──

    async def analyze_single_frame(self, frame: np.ndarray) -> RealtimeAnalysisResult:
        """단일 프레임을 독립적으로 분석 (스트리밍 없이)

        주로 테스트 또는 스냅샷 분석에 사용.

        Args:
            frame: BGR numpy array

        Returns:
            RealtimeAnalysisResult
        """
        rt_frame = RealtimeFrame(
            frame=frame,
            timestamp=time.time(),
            is_keyframe=True,
        )

        face_regions = self._face_detector.detect(frame)
        rt_frame.face_regions = face_regions

        primary_face = face_regions[0] if face_regions else None
        self._detector_chain.feed_rppg_sample(frame, primary_face, rt_frame.timestamp)

        result = await self._detector_chain.analyze(rt_frame)
        return result

    # ── 상태 & 통계 ──

    @property
    def state(self) -> PipelineState:
        return self._state

    @property
    def stats(self) -> Dict[str, Any]:
        """파이프라인 종합 통계"""
        return {
            "session_id": self.session_id,
            "state": self._state.value,
            "pipeline_stats": {
                "total_frames_received": self._stats.total_frames_received,
                "total_frames_analyzed": self._stats.total_frames_analyzed,
                "total_keyframes_selected": self._stats.total_keyframes_selected,
                "avg_latency_ms": round(self._stats.avg_latency_ms, 2),
                "max_latency_ms": round(self._stats.max_latency_ms, 2),
                "fps_input": round(self._stats.fps_input, 1),
                "fps_analyzed": round(self._stats.fps_analyzed, 1),
            },
            "keyframe_selector": self._keyframe_selector.stats,
            "alert_system": self._alert_system.stats,
            "stream_protocol": self._receiver.protocol.value,
            "buffer_size": self._receiver.queue_size,
        }

    @property
    def recent_results(self) -> List[RealtimeAnalysisResult]:
        """최근 분석 결과 목록"""
        return list(self._analysis_results)


# ─────────────────────────────────────────────
# 팩토리 함수
# ─────────────────────────────────────────────
def create_realtime_pipeline(
    session_id: Optional[str] = None,
    cnn_model_path: Optional[str] = None,
    ws_alert_url: Optional[str] = None,
    alert_callback: Optional[Callable] = None,
    latency_target_ms: float = DEFAULT_LATENCY_TARGET_MS,
    alert_cooldown: float = ALERT_COOLDOWN_SECONDS,
    min_alert_severity: str = "medium",
    detector_weights: Optional[Dict[str, float]] = None,
) -> RealtimePipeline:
    """실시간 파이프라인 팩토리 함수

    Args:
        session_id: 세션 식별자 (미지정 시 자동 생성)
        cnn_model_path: 경량 CNN 모델 파일 경로
        ws_alert_url: WebSocket 경보 URL
        alert_callback: 경보 콜백 함수
        latency_target_ms: 레이턴시 목표 (밀리초)
        alert_cooldown: 경보 쿨다운 (초)
        min_alert_severity: 최소 경보 심각도 ("low", "medium", "high", "critical")
        detector_weights: 탐지기별 가중치 dict

    Returns:
        RealtimePipeline 인스턴스
    """
    severity_map = {
        "low": AlertSeverity.LOW,
        "medium": AlertSeverity.MEDIUM,
        "high": AlertSeverity.HIGH,
        "critical": AlertSeverity.CRITICAL,
    }
    severity = severity_map.get(min_alert_severity.lower(), AlertSeverity.MEDIUM)

    pipeline = RealtimePipeline(
        session_id=session_id,
        cnn_model_path=cnn_model_path,
        ws_alert_url=ws_alert_url,
        alert_callback=alert_callback,
        latency_target_ms=latency_target_ms,
        alert_cooldown=alert_cooldown,
        min_alert_severity=severity,
        detector_weights=detector_weights,
    )

    logger.info(f"RealtimePipeline created via factory: session={pipeline.session_id}")
    return pipeline


def create_keyframe_selector(
    scene_threshold: float = SCENE_CHANGE_THRESHOLD,
    min_interval: int = 3,
    max_interval: int = 30,
    default_interval: int = DEFAULT_KEYFRAME_INTERVAL,
) -> KeyframeSelector:
    """키프레임 선택기 팩토리 함수"""
    return KeyframeSelector(
        scene_threshold=scene_threshold,
        min_interval=min_interval,
        max_interval=max_interval,
        default_interval=default_interval,
    )


def create_detector_chain(
    cnn_model_path: Optional[str] = None,
    rppg_window: int = RPPG_WINDOW_SIZE,
    early_stop_threshold: float = 0.85,
    weights: Optional[Dict[str, float]] = None,
) -> LightweightDetectorChain:
    """경량 탐지기 체인 팩토리 함수"""
    return LightweightDetectorChain(
        cnn_model_path=cnn_model_path,
        rppg_window=rppg_window,
        early_stop_threshold=early_stop_threshold,
        weights=weights,
    )


def create_alert_system(
    ws_url: Optional[str] = None,
    cooldown_seconds: float = ALERT_COOLDOWN_SECONDS,
    min_severity: str = "medium",
    alert_callback: Optional[Callable] = None,
) -> RealtimeAlertSystem:
    """경보 시스템 팩토리 함수"""
    severity_map = {
        "low": AlertSeverity.LOW,
        "medium": AlertSeverity.MEDIUM,
        "high": AlertSeverity.HIGH,
        "critical": AlertSeverity.CRITICAL,
    }
    return RealtimeAlertSystem(
        ws_url=ws_url,
        cooldown_seconds=cooldown_seconds,
        min_severity=severity_map.get(min_severity.lower(), AlertSeverity.MEDIUM),
        alert_callback=alert_callback,
    )
