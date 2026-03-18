"""
adaptive_router.py - 적응형 탐지 라우터

Rev 3.0 Phase 7: 실시간 파이프라인 + 엣지 배포

입력 미디어의 특성(해상도, FPS, 오디오 유무, 파일 크기, 긴급도)에 따라
최적의 탐지 모드와 디텍터 조합을 동적으로 선택합니다.

4가지 분석 모드:
- REALTIME (<500ms): 실시간 스트림, 최소 탐지기
- FAST (<5s): 빠른 사전 스크리닝
- PRECISE (<30s): 높은 정확도, 다중 탐지기
- FORENSIC (<5min): 전수 조사, 모든 탐지기 가동

대응 시나리오:
- 라이브 스트림 → REALTIME
- SNS 업로드 검증 → FAST
- 뉴스/미디어 팩트체크 → PRECISE
- 법적 증거/포렌식 → FORENSIC
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import numpy as np
from loguru import logger

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from scipy import signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────
class AnalysisMode(Enum):
    """분석 모드"""
    REALTIME = "realtime"      # < 500ms — 실시간 스트림 탐지
    FAST = "fast"              # < 5s — 빠른 사전 스크리닝
    PRECISE = "precise"        # < 30s — 정밀 분석
    FORENSIC = "forensic"      # < 5min — 전수 포렌식 분석


class ContentType(Enum):
    """미디어 콘텐츠 유형"""
    VIDEO = "video"
    IMAGE = "image"
    AUDIO = "audio"
    LIVESTREAM = "livestream"
    UNKNOWN = "unknown"


class UrgencyLevel(Enum):
    """분석 긴급도"""
    LOW = "low"                # 배치 처리 가능
    MEDIUM = "medium"          # 일반 요청
    HIGH = "high"              # 빠른 응답 필요
    CRITICAL = "critical"      # 즉시 응답 필요 (라이브 스트림 등)


# ─────────────────────────────────────────────
# 데이터 클래스
# ─────────────────────────────────────────────
@dataclass
class MediaProfile:
    """미디어 프로파일 — 입력 미디어의 특성 정보"""
    resolution: Tuple[int, int] = (0, 0)      # (width, height)
    fps: float = 0.0
    has_audio: bool = False
    file_size_mb: float = 0.0
    has_faces: bool = False
    face_count: int = 0
    content_type: ContentType = ContentType.UNKNOWN
    duration_seconds: float = 0.0
    codec: str = ""
    bit_depth: int = 8
    is_livestream: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def total_pixels(self) -> int:
        """총 픽셀 수"""
        return self.resolution[0] * self.resolution[1]

    @property
    def is_high_resolution(self) -> bool:
        """고해상도 여부 (1080p 이상)"""
        return self.total_pixels >= 1920 * 1080

    @property
    def is_low_resolution(self) -> bool:
        """저해상도 여부 (480p 이하)"""
        return self.total_pixels <= 854 * 480

    @property
    def is_high_fps(self) -> bool:
        """고FPS 여부 (30fps 초과)"""
        return self.fps > 30.0

    @property
    def estimated_frames(self) -> int:
        """추정 총 프레임 수"""
        return int(self.fps * self.duration_seconds) if self.fps > 0 else 0


@dataclass
class DetectorConfig:
    """개별 탐지기 설정"""
    name: str = ""
    enabled: bool = True
    priority: int = 0              # 낮을수록 높은 우선순위
    timeout_ms: float = 0.0       # 0 = 무제한
    lightweight: bool = False      # 경량 모드 여부
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RoutingDecision:
    """라우팅 결정 결과"""
    mode: AnalysisMode = AnalysisMode.FAST
    detectors: List[DetectorConfig] = field(default_factory=list)
    total_timeout_ms: float = 5000.0
    estimated_latency_ms: float = 0.0
    reasoning: List[str] = field(default_factory=list)
    media_profile: Optional[MediaProfile] = None
    parallelizable: bool = True
    max_frames_to_analyze: int = 0
    frame_sampling_interval: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def detector_names(self) -> List[str]:
        return [d.name for d in self.detectors if d.enabled]


# ─────────────────────────────────────────────
# 탐지기 레지스트리 — 모드별 탐지기 구성
# ─────────────────────────────────────────────
# 각 모드에서 활성화되는 탐지기와 설정
_DETECTOR_REGISTRY: Dict[AnalysisMode, List[Dict[str, Any]]] = {
    AnalysisMode.REALTIME: [
        {"name": "fast_rppg", "priority": 1, "timeout_ms": 100, "lightweight": True,
         "desc": "실시간 rPPG 심박 신호 검증"},
        {"name": "lightweight_cnn", "priority": 2, "timeout_ms": 80, "lightweight": True,
         "desc": "경량 CNN 딥페이크 분류"},
        {"name": "quick_frequency", "priority": 3, "timeout_ms": 50, "lightweight": True,
         "desc": "빠른 주파수 도메인 체크"},
    ],
    AnalysisMode.FAST: [
        {"name": "vit_detector", "priority": 1, "timeout_ms": 1500, "lightweight": False,
         "desc": "ViT 기반 딥페이크 탐지"},
        {"name": "frequency_analyzer", "priority": 2, "timeout_ms": 1000, "lightweight": False,
         "desc": "주파수 도메인 분석"},
        {"name": "fast_rppg", "priority": 3, "timeout_ms": 500, "lightweight": True,
         "desc": "rPPG 심박 검증"},
        {"name": "blending_boundary", "priority": 4, "timeout_ms": 800, "lightweight": False,
         "desc": "경계 블렌딩 탐지"},
    ],
    AnalysisMode.PRECISE: [
        {"name": "vit_detector", "priority": 1, "timeout_ms": 5000, "lightweight": False,
         "desc": "ViT 딥페이크 정밀 탐지"},
        {"name": "frequency_analyzer", "priority": 2, "timeout_ms": 5000, "lightweight": False,
         "desc": "주파수 도메인 정밀 분석"},
        {"name": "rppg_analyzer", "priority": 3, "timeout_ms": 5000, "lightweight": False,
         "desc": "rPPG CHROM/POS 생체 분석"},
        {"name": "blending_boundary", "priority": 4, "timeout_ms": 3000, "lightweight": False,
         "desc": "경계 블렌딩 정밀 탐지"},
        {"name": "gaze_analyzer", "priority": 5, "timeout_ms": 3000, "lightweight": False,
         "desc": "시선 일관성 분석"},
        {"name": "dm_orchestrator", "priority": 6, "timeout_ms": 8000, "lightweight": False,
         "desc": "Diffusion Model 전용 탐지"},
        {"name": "c2pa_analyzer", "priority": 7, "timeout_ms": 2000, "lightweight": False,
         "desc": "C2PA 프로비넌스 검증"},
        {"name": "synthid_detector", "priority": 8, "timeout_ms": 2000, "lightweight": False,
         "desc": "SynthID 워터마크 탐지"},
    ],
    AnalysisMode.FORENSIC: [
        {"name": "vit_detector", "priority": 1, "timeout_ms": 15000, "lightweight": False,
         "desc": "ViT 전수 분석"},
        {"name": "frequency_analyzer", "priority": 2, "timeout_ms": 15000, "lightweight": False,
         "desc": "SA3WT + GAN 핑거프린트 전수 분석"},
        {"name": "rppg_analyzer", "priority": 3, "timeout_ms": 30000, "lightweight": False,
         "desc": "rPPG 전 프레임 분석"},
        {"name": "blending_boundary", "priority": 4, "timeout_ms": 10000, "lightweight": False,
         "desc": "블렌딩 경계 고해상도 분석"},
        {"name": "gaze_analyzer", "priority": 5, "timeout_ms": 10000, "lightweight": False,
         "desc": "시선 추적 전수 분석"},
        {"name": "dm_orchestrator", "priority": 6, "timeout_ms": 30000, "lightweight": False,
         "desc": "DIRE + SeDID + DiffusionFake 전수"},
        {"name": "c2pa_analyzer", "priority": 7, "timeout_ms": 5000, "lightweight": False,
         "desc": "C2PA 전체 프로비넌스 체인 검증"},
        {"name": "synthid_detector", "priority": 8, "timeout_ms": 5000, "lightweight": False,
         "desc": "SynthID 오디오/텍스트 워터마크 전수"},
        {"name": "vlm_analyzer", "priority": 9, "timeout_ms": 30000, "lightweight": False,
         "desc": "VLM 시각-언어 모델 정밀 분석"},
        {"name": "xai_visualizer", "priority": 10, "timeout_ms": 20000, "lightweight": False,
         "desc": "XAI 설명 가능성 시각화"},
    ],
}

# 모드별 최대 레이턴시 (ms)
_MODE_TIMEOUT: Dict[AnalysisMode, float] = {
    AnalysisMode.REALTIME: 500.0,
    AnalysisMode.FAST: 5_000.0,
    AnalysisMode.PRECISE: 30_000.0,
    AnalysisMode.FORENSIC: 300_000.0,
}


# ─────────────────────────────────────────────
# MediaProfiler — 미디어 특성 분석
# ─────────────────────────────────────────────
class MediaProfiler:
    """미디어 파일에서 프로파일 정보를 추출

    OpenCV 기반으로 해상도, FPS, 코덱 등을 분석하고,
    얼굴 존재 여부도 간이 확인합니다.
    """

    def __init__(self):
        self._face_cascade = None
        if CV2_AVAILABLE:
            try:
                path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                self._face_cascade = cv2.CascadeClassifier(path)
                if self._face_cascade.empty():
                    self._face_cascade = None
            except Exception:
                pass
        logger.info("MediaProfiler initialized")

    async def profile(
        self,
        file_path: Optional[str] = None,
        frame: Optional[np.ndarray] = None,
        content_type: ContentType = ContentType.UNKNOWN,
        urgency: UrgencyLevel = UrgencyLevel.MEDIUM,
        is_livestream: bool = False,
    ) -> MediaProfile:
        """미디어 프로파일 생성

        Args:
            file_path: 미디어 파일 경로
            frame: 단일 프레임 (스트림 모드)
            content_type: 콘텐츠 유형 (지정 시 자동 감지 스킵)
            urgency: 긴급도
            is_livestream: 라이브 스트림 여부

        Returns:
            MediaProfile
        """
        profile = MediaProfile(
            content_type=content_type,
            is_livestream=is_livestream,
        )

        if is_livestream:
            profile.content_type = ContentType.LIVESTREAM
            profile.fps = 30.0  # 기본값
            if frame is not None:
                h, w = frame.shape[:2]
                profile.resolution = (w, h)
                profile.has_faces, profile.face_count = self._detect_faces(frame)
            profile.metadata["urgency"] = urgency.value
            return profile

        if file_path:
            profile = await self._profile_from_file(file_path, profile)

        if frame is not None and profile.resolution == (0, 0):
            h, w = frame.shape[:2]
            profile.resolution = (w, h)
            profile.has_faces, profile.face_count = self._detect_faces(frame)

        profile.metadata["urgency"] = urgency.value
        return profile

    async def _profile_from_file(self, file_path: str, profile: MediaProfile) -> MediaProfile:
        """파일에서 프로파일 추출"""
        import os

        try:
            profile.file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        except OSError:
            pass

        if not CV2_AVAILABLE:
            return profile

        # 확장자 기반 콘텐츠 유형 추정
        ext = file_path.rsplit(".", 1)[-1].lower() if "." in file_path else ""
        video_exts = {"mp4", "avi", "mov", "mkv", "webm", "flv", "wmv"}
        image_exts = {"jpg", "jpeg", "png", "bmp", "tiff", "webp", "gif"}
        audio_exts = {"mp3", "wav", "flac", "aac", "ogg", "m4a"}

        if profile.content_type == ContentType.UNKNOWN:
            if ext in video_exts:
                profile.content_type = ContentType.VIDEO
            elif ext in image_exts:
                profile.content_type = ContentType.IMAGE
            elif ext in audio_exts:
                profile.content_type = ContentType.AUDIO

        # 비디오 메타데이터 추출
        if profile.content_type in (ContentType.VIDEO, ContentType.UNKNOWN):
            try:
                cap = cv2.VideoCapture(file_path)
                if cap.isOpened():
                    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))

                    profile.resolution = (w, h)
                    profile.fps = fps if fps > 0 else 30.0
                    profile.duration_seconds = frame_count / profile.fps if profile.fps > 0 else 0.0
                    profile.codec = "".join([chr((fourcc >> 8 * i) & 0xFF) for i in range(4)])

                    if profile.content_type == ContentType.UNKNOWN and w > 0:
                        profile.content_type = ContentType.VIDEO

                    # 첫 프레임에서 얼굴 검출
                    ret, first_frame = cap.read()
                    if ret and first_frame is not None:
                        profile.has_faces, profile.face_count = self._detect_faces(first_frame)

                    cap.release()
            except Exception as e:
                logger.debug(f"Video metadata extraction failed: {e}")

        # 이미지 메타데이터
        elif profile.content_type == ContentType.IMAGE:
            try:
                img = cv2.imread(file_path)
                if img is not None:
                    h, w = img.shape[:2]
                    profile.resolution = (w, h)
                    profile.has_faces, profile.face_count = self._detect_faces(img)
            except Exception as e:
                logger.debug(f"Image metadata extraction failed: {e}")

        return profile

    def _detect_faces(self, frame: np.ndarray) -> Tuple[bool, int]:
        """프레임에서 얼굴 검출"""
        if self._face_cascade is None or not CV2_AVAILABLE:
            return False, 0

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
            # 빠른 검출을 위해 축소
            scale = 1.0
            if gray.shape[0] > 480:
                scale = 480.0 / gray.shape[0]
                gray = cv2.resize(gray, None, fx=scale, fy=scale)

            faces = self._face_cascade.detectMultiScale(
                gray, scaleFactor=1.3, minNeighbors=3, minSize=(30, 30),
            )
            count = len(faces) if faces is not None else 0
            return count > 0, count
        except Exception:
            return False, 0


# ─────────────────────────────────────────────
# AdaptiveRouter — 적응형 탐지 라우터
# ─────────────────────────────────────────────
class AdaptiveRouter:
    """적응형 탐지 라우터 — 입력 미디어 특성에 따른 동적 탐지 경로 선택

    미디어 프로파일을 분석하여 최적의 AnalysisMode를 선택하고,
    해당 모드에 맞는 탐지기 조합과 설정을 반환합니다.

    결정 기준:
    1. 라이브 스트림 여부 → REALTIME 강제
    2. 긴급도 (urgency) → CRITICAL이면 REALTIME/FAST 우선
    3. 파일 크기 / 해상도 → 대용량이면 FAST, 소형이면 PRECISE
    4. 얼굴 존재 여부 → 얼굴 있으면 rPPG/gaze 활성화
    5. 오디오 유무 → 오디오 있으면 SynthID 오디오 추가
    6. 콘텐츠 유형 → 이미지는 비디오 탐지기 제외
    """

    def __init__(
        self,
        default_mode: AnalysisMode = AnalysisMode.FAST,
        mode_overrides: Optional[Dict[str, Any]] = None,
    ):
        self._default_mode = default_mode
        self._mode_overrides = mode_overrides or {}
        self._profiler = MediaProfiler()
        self._routing_history: List[Dict[str, Any]] = []

        logger.info(f"AdaptiveRouter initialized: default_mode={default_mode.value}")

    async def route(
        self,
        file_path: Optional[str] = None,
        frame: Optional[np.ndarray] = None,
        content_type: str = "unknown",
        urgency: str = "medium",
        is_livestream: bool = False,
        force_mode: Optional[str] = None,
        profile: Optional[MediaProfile] = None,
    ) -> RoutingDecision:
        """입력 미디어를 분석하고 최적의 탐지 경로를 결정

        Args:
            file_path: 미디어 파일 경로
            frame: 단일 프레임 (스트림 모드)
            content_type: 콘텐츠 유형
            urgency: 긴급도 ("low", "medium", "high", "critical")
            is_livestream: 라이브 스트림 여부
            force_mode: 강제 모드 지정 ("realtime", "fast", "precise", "forensic")
            profile: 사전 생성된 MediaProfile (있으면 프로파일링 스킵)

        Returns:
            RoutingDecision
        """
        t0 = time.perf_counter()

        # 콘텐츠 유형 / 긴급도 파싱
        ct = self._parse_content_type(content_type)
        urg = self._parse_urgency(urgency)

        # 미디어 프로파일링
        if profile is None:
            profile = await self._profiler.profile(
                file_path=file_path,
                frame=frame,
                content_type=ct,
                urgency=urg,
                is_livestream=is_livestream,
            )

        # 모드 결정
        if force_mode:
            mode = self._parse_mode(force_mode)
            reasoning = [f"강제 모드 지정: {mode.value}"]
        else:
            mode, reasoning = self._select_mode(profile, urg)

        # 탐지기 체인 구성
        detectors, det_reasoning = self._build_detector_chain(mode, profile)
        reasoning.extend(det_reasoning)

        # 프레임 샘플링 설정
        max_frames, sampling_interval = self._compute_frame_sampling(mode, profile)

        total_timeout = _MODE_TIMEOUT.get(mode, 5000.0)
        latency_ms = (time.perf_counter() - t0) * 1000

        decision = RoutingDecision(
            mode=mode,
            detectors=detectors,
            total_timeout_ms=total_timeout,
            estimated_latency_ms=round(latency_ms, 2),
            reasoning=reasoning,
            media_profile=profile,
            parallelizable=mode != AnalysisMode.REALTIME,
            max_frames_to_analyze=max_frames,
            frame_sampling_interval=sampling_interval,
            metadata={
                "urgency": urg.value,
                "content_type": profile.content_type.value,
                "routing_latency_ms": round(latency_ms, 2),
            },
        )

        # 히스토리 기록
        self._routing_history.append({
            "timestamp": time.time(),
            "mode": mode.value,
            "detectors": decision.detector_names,
            "content_type": profile.content_type.value,
            "urgency": urg.value,
        })

        logger.info(
            f"Routing decision: mode={mode.value}, "
            f"detectors={decision.detector_names}, "
            f"timeout={total_timeout}ms, "
            f"content={profile.content_type.value}"
        )

        return decision

    def _select_mode(self, profile: MediaProfile, urgency: UrgencyLevel) -> Tuple[AnalysisMode, List[str]]:
        """미디어 프로파일과 긴급도에 따라 분석 모드 선택"""
        reasoning: List[str] = []

        # 규칙 1: 라이브 스트림 → REALTIME
        if profile.is_livestream:
            reasoning.append("라이브 스트림 감지 → REALTIME 모드")
            return AnalysisMode.REALTIME, reasoning

        # 규칙 2: CRITICAL 긴급도 → REALTIME 또는 FAST
        if urgency == UrgencyLevel.CRITICAL:
            reasoning.append("긴급도 CRITICAL → FAST 모드 (빠른 응답 필요)")
            return AnalysisMode.FAST, reasoning

        # 규칙 3: 대용량 비디오 (> 500MB 또는 > 5분)
        if profile.file_size_mb > 500 or profile.duration_seconds > 300:
            reasoning.append(
                f"대용량 미디어 (size={profile.file_size_mb:.0f}MB, "
                f"duration={profile.duration_seconds:.0f}s) → FAST 모드"
            )
            return AnalysisMode.FAST, reasoning

        # 규칙 4: 소형 파일 + 낮은 긴급도 → PRECISE
        if profile.file_size_mb < 50 and urgency == UrgencyLevel.LOW:
            reasoning.append("소형 파일 + 낮은 긴급도 → FORENSIC 모드")
            return AnalysisMode.FORENSIC, reasoning

        # 규칙 5: 소형 파일 + 중간 긴급도 → PRECISE
        if profile.file_size_mb < 100 and urgency == UrgencyLevel.MEDIUM:
            reasoning.append("중소형 파일 + 중간 긴급도 → PRECISE 모드")
            return AnalysisMode.PRECISE, reasoning

        # 규칙 6: 이미지 (비디오 대비 빠른 처리 가능)
        if profile.content_type == ContentType.IMAGE:
            if urgency == UrgencyLevel.HIGH:
                reasoning.append("이미지 + 높은 긴급도 → FAST 모드")
                return AnalysisMode.FAST, reasoning
            reasoning.append("이미지 → PRECISE 모드")
            return AnalysisMode.PRECISE, reasoning

        # 규칙 7: 높은 긴급도 → FAST
        if urgency == UrgencyLevel.HIGH:
            reasoning.append("높은 긴급도 → FAST 모드")
            return AnalysisMode.FAST, reasoning

        # 기본값
        reasoning.append(f"기본 모드 적용: {self._default_mode.value}")
        return self._default_mode, reasoning

    def _build_detector_chain(
        self,
        mode: AnalysisMode,
        profile: MediaProfile,
    ) -> Tuple[List[DetectorConfig], List[str]]:
        """모드와 프로파일에 따른 탐지기 체인 구성"""
        reasoning: List[str] = []
        registry = _DETECTOR_REGISTRY.get(mode, _DETECTOR_REGISTRY[AnalysisMode.FAST])
        detectors: List[DetectorConfig] = []

        for entry in registry:
            config = DetectorConfig(
                name=entry["name"],
                enabled=True,
                priority=entry["priority"],
                timeout_ms=entry["timeout_ms"],
                lightweight=entry.get("lightweight", False),
                params={},
            )
            detectors.append(config)

        # 프로파일 기반 조정
        detectors, adj_reasoning = self._adjust_for_profile(detectors, profile, mode)
        reasoning.extend(adj_reasoning)

        # 우선순위 정렬
        detectors.sort(key=lambda d: d.priority)
        reasoning.append(f"총 {len([d for d in detectors if d.enabled])}개 탐지기 활성화")

        return detectors, reasoning

    def _adjust_for_profile(
        self,
        detectors: List[DetectorConfig],
        profile: MediaProfile,
        mode: AnalysisMode,
    ) -> Tuple[List[DetectorConfig], List[str]]:
        """미디어 프로파일에 따른 탐지기 조정"""
        reasoning: List[str] = []
        detector_map = {d.name: d for d in detectors}

        # 얼굴 없는 경우 → rPPG/gaze 비활성화
        if not profile.has_faces:
            for name in ("fast_rppg", "rppg_analyzer", "gaze_analyzer"):
                if name in detector_map:
                    detector_map[name].enabled = False
            reasoning.append("얼굴 미검출 → rPPG/gaze 탐지기 비활성화")

        # 이미지 → 비디오 전용 탐지기 비활성화
        if profile.content_type == ContentType.IMAGE:
            video_only = {"fast_rppg", "rppg_analyzer", "gaze_analyzer"}
            for name in video_only:
                if name in detector_map:
                    detector_map[name].enabled = False
            reasoning.append("이미지 콘텐츠 → 비디오 전용 탐지기 비활성화")

        # 오디오 있는 경우 → SynthID 오디오 파라미터 추가
        if profile.has_audio:
            if "synthid_detector" in detector_map:
                detector_map["synthid_detector"].params["check_audio"] = True
                reasoning.append("오디오 포함 → SynthID 오디오 워터마크 탐지 활성화")

        # 고해상도 → VLM/ViT에 다운스케일 힌트
        if profile.is_high_resolution and mode != AnalysisMode.FORENSIC:
            for name in ("vit_detector", "vlm_analyzer"):
                if name in detector_map:
                    detector_map[name].params["downscale"] = True
            reasoning.append("고해상도 → 일부 탐지기 다운스케일 활성화")

        # 오디오 전용 → 시각 탐지기 비활성화
        if profile.content_type == ContentType.AUDIO:
            for d in detectors:
                if d.name not in ("synthid_detector", "c2pa_analyzer"):
                    d.enabled = False
            reasoning.append("오디오 전용 콘텐츠 → 시각 탐지기 비활성화")

        return detectors, reasoning

    def _compute_frame_sampling(
        self,
        mode: AnalysisMode,
        profile: MediaProfile,
    ) -> Tuple[int, int]:
        """프레임 샘플링 설정 계산"""
        total_frames = profile.estimated_frames

        if mode == AnalysisMode.REALTIME:
            # 실시간: 키프레임 선택기에 위임
            return 0, 1  # 무제한, 키프레임만

        if mode == AnalysisMode.FAST:
            # 빠른 모드: 최대 30프레임, 균등 간격
            max_frames = 30
            interval = max(1, total_frames // max_frames) if total_frames > 0 else 10
            return max_frames, interval

        if mode == AnalysisMode.PRECISE:
            # 정밀 모드: 최대 100프레임
            max_frames = 100
            interval = max(1, total_frames // max_frames) if total_frames > 0 else 5
            return max_frames, interval

        # 포렌식 모드: 최대 500프레임 (또는 전체)
        max_frames = min(500, max(total_frames, 500))
        interval = max(1, total_frames // max_frames) if total_frames > 0 else 1
        return max_frames, interval

    # ── 파싱 헬퍼 ──

    @staticmethod
    def _parse_content_type(value: str) -> ContentType:
        mapping = {
            "video": ContentType.VIDEO,
            "image": ContentType.IMAGE,
            "audio": ContentType.AUDIO,
            "livestream": ContentType.LIVESTREAM,
        }
        return mapping.get(value.lower(), ContentType.UNKNOWN)

    @staticmethod
    def _parse_urgency(value: str) -> UrgencyLevel:
        mapping = {
            "low": UrgencyLevel.LOW,
            "medium": UrgencyLevel.MEDIUM,
            "high": UrgencyLevel.HIGH,
            "critical": UrgencyLevel.CRITICAL,
        }
        return mapping.get(value.lower(), UrgencyLevel.MEDIUM)

    @staticmethod
    def _parse_mode(value: str) -> AnalysisMode:
        mapping = {
            "realtime": AnalysisMode.REALTIME,
            "fast": AnalysisMode.FAST,
            "precise": AnalysisMode.PRECISE,
            "forensic": AnalysisMode.FORENSIC,
        }
        return mapping.get(value.lower(), AnalysisMode.FAST)

    # ── 통계 ──

    @property
    def routing_history(self) -> List[Dict[str, Any]]:
        return list(self._routing_history)

    @property
    def stats(self) -> Dict[str, Any]:
        """라우터 통계"""
        mode_counts: Dict[str, int] = {}
        for entry in self._routing_history:
            m = entry.get("mode", "unknown")
            mode_counts[m] = mode_counts.get(m, 0) + 1

        return {
            "total_routings": len(self._routing_history),
            "mode_distribution": mode_counts,
            "default_mode": self._default_mode.value,
        }


# ─────────────────────────────────────────────
# 팩토리 함수
# ─────────────────────────────────────────────
def create_adaptive_router(
    default_mode: str = "fast",
    mode_overrides: Optional[Dict[str, Any]] = None,
) -> AdaptiveRouter:
    """적응형 라우터 팩토리 함수

    Args:
        default_mode: 기본 분석 모드 ("realtime", "fast", "precise", "forensic")
        mode_overrides: 모드별 탐지기 오버라이드 설정

    Returns:
        AdaptiveRouter 인스턴스
    """
    mode_map = {
        "realtime": AnalysisMode.REALTIME,
        "fast": AnalysisMode.FAST,
        "precise": AnalysisMode.PRECISE,
        "forensic": AnalysisMode.FORENSIC,
    }
    mode = mode_map.get(default_mode.lower(), AnalysisMode.FAST)

    router = AdaptiveRouter(default_mode=mode, mode_overrides=mode_overrides)
    logger.info(f"AdaptiveRouter created via factory: default_mode={mode.value}")
    return router


def create_media_profiler() -> MediaProfiler:
    """미디어 프로파일러 팩토리 함수"""
    return MediaProfiler()
