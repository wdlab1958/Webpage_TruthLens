"""
dm_detection_orchestrator.py - DM 탐지 오케스트레이터

Rev 3.0 Phase 2: Diffusion Model 전용 탐지 엔진 — 오케스트레이션 레이어

탐지 파이프라인:
1. DM 여부 사전 스크리닝 → GAN/DM 분류 (주파수 분석)
2. DistilDIRE (빠른 탐지, ~50ms)
3. SeDID (단계별 디노이징 오류 분석)
4. DiffusionFake (역생성 정밀 분석) — 고신뢰 판정 또는 HITL 트리거

HITL (Human-In-The-Loop):
- 자동 판정 신뢰도 < 임계값 시 전문가 검토 요청 트리거
- 모델 간 판정 불일치 시 HITL 에스컬레이션
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
from loguru import logger

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

# 내부 디텍터 임포트 (지연 로딩)
_dire_detector = None
_sedid_detector = None
_diffusion_fake_detector = None
_frequency_analyzer = None


# ─────────────────────────────────────────────
# 오케스트레이션 결과
# ─────────────────────────────────────────────
@dataclass
class DMScreeningResult:
    """DM 사전 스크리닝 결과"""
    is_dm_generated: bool = False
    is_gan_generated: bool = False
    generation_type: str = "unknown"  # "real" | "DM" | "GAN" | "unknown"
    dm_probability: float = 0.0
    gan_probability: float = 0.0
    screening_confidence: float = 0.0
    frequency_features: Dict[str, float] = field(default_factory=dict)


@dataclass
class DMOrchestratorResult:
    """DM 탐지 오케스트레이터 종합 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 사전 스크리닝
    screening: Optional[DMScreeningResult] = None
    generation_type: str = "unknown"
    # 개별 탐지기 결과
    distil_dire_score: float = 0.5
    sedid_score: float = 0.5
    diffusion_fake_score: float = 0.5
    # 소스 추정
    estimated_source: str = "unknown"
    source_probabilities: Dict[str, float] = field(default_factory=dict)
    # HITL
    hitl_required: bool = False
    hitl_reason: str = ""
    # 개별 탐지기 상세
    detector_results: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # 메타
    pipeline_stages_executed: List[str] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─────────────────────────────────────────────
# DM/GAN 사전 스크리닝
# ─────────────────────────────────────────────
class DMScreener:
    """
    DM/GAN 사전 스크리닝 모듈

    주파수 분석 기반으로 빠르게 GAN/DM 여부를 판별하여
    불필요한 정밀 분석을 건너뛰는 게이트키퍼 역할.

    - GAN 생성: 주기적 스펙트럼 아티팩트, 높은 고주파 비율
    - DM 생성: 매끄러운 스펙트럼, 낮은 고주파 비율
    - 실제 이미지: 자연스러운 1/f 스펙트럼 감쇠
    """

    def __init__(self):
        self._frequency_analyzer = None

    async def _get_frequency_analyzer(self):
        """주파수 분석기 지연 로딩"""
        global _frequency_analyzer
        if _frequency_analyzer is None:
            try:
                from detectors.frequency_analyzer import create_frequency_analyzer
                _frequency_analyzer = await create_frequency_analyzer()
            except ImportError:
                logger.warning("FrequencyAnalyzer not available for DM screening")
                return None
        return _frequency_analyzer

    async def screen(self, frame: np.ndarray) -> DMScreeningResult:
        """
        DM/GAN 사전 스크리닝

        Args:
            frame: 입력 프레임

        Returns:
            DMScreeningResult
        """
        result = DMScreeningResult()

        analyzer = await self._get_frequency_analyzer()

        if analyzer is not None:
            try:
                freq_result = await analyzer.analyze_frame(frame)

                # 주파수 특징 추출
                result.frequency_features = {
                    "fft_score": freq_result.fft_score,
                    "dct_score": freq_result.dct_score,
                    "wavelet_score": freq_result.wavelet_score,
                    "gan_fingerprint": freq_result.gan_fingerprint_score,
                    "source": freq_result.source_classification,
                }

                fake_prob = freq_result.fake_probability

                # GAN vs DM 판별 규칙
                source = freq_result.source_classification
                if source in ("stylegan2", "stylegan3", "progan"):
                    result.generation_type = "GAN"
                    result.is_gan_generated = True
                    result.gan_probability = fake_prob
                    result.dm_probability = fake_prob * 0.2
                elif source in ("stable_diffusion", "dalle", "midjourney"):
                    result.generation_type = "DM"
                    result.is_dm_generated = True
                    result.dm_probability = fake_prob
                    result.gan_probability = fake_prob * 0.2
                elif fake_prob > 0.5:
                    # 주파수만으로는 특정 불가 → DM 의심 (DM이 더 흔함)
                    result.generation_type = "DM"
                    result.is_dm_generated = True
                    result.dm_probability = fake_prob * 0.6
                    result.gan_probability = fake_prob * 0.4
                else:
                    result.generation_type = "real"

                result.screening_confidence = freq_result.confidence

            except Exception as e:
                logger.error(f"DM screening failed: {e}")
        else:
            # 주파수 분석기 미가용 → 스크리닝 건너뛰고 전체 파이프라인 실행
            result.generation_type = "unknown"
            result.screening_confidence = 0.0

        return result


# ─────────────────────────────────────────────
# HITL (Human-In-The-Loop) 트리거
# ─────────────────────────────────────────────
class HITLTrigger:
    """
    HITL 에스컬레이션 트리거

    자동 판정이 불확실할 때 전문가 검토를 요청하는 조건 판별
    """

    # 임계값 설정
    CONFIDENCE_THRESHOLD = 0.3       # 이 이하면 HITL
    DISAGREEMENT_THRESHOLD = 0.4     # 탐지기 간 점수 차이 임계
    BORDERLINE_RANGE = (0.4, 0.6)    # 경계선 영역

    @staticmethod
    def evaluate(
        scores: Dict[str, float],
        final_confidence: float,
        final_probability: float,
    ) -> Tuple[bool, str]:
        """
        HITL 필요 여부 판단

        Args:
            scores: 개별 탐지기 점수
            final_confidence: 최종 신뢰도
            final_probability: 최종 위변조 확률

        Returns:
            (HITL 필요 여부, 사유)
        """
        reasons = []

        # 1. 낮은 신뢰도
        if final_confidence < HITLTrigger.CONFIDENCE_THRESHOLD:
            reasons.append(f"Low confidence: {final_confidence:.2f}")

        # 2. 경계선 확률
        low, high = HITLTrigger.BORDERLINE_RANGE
        if low <= final_probability <= high:
            reasons.append(f"Borderline probability: {final_probability:.2f}")

        # 3. 탐지기 간 불일치
        if len(scores) >= 2:
            score_values = list(scores.values())
            max_diff = max(score_values) - min(score_values)
            if max_diff > HITLTrigger.DISAGREEMENT_THRESHOLD:
                reasons.append(f"Detector disagreement: {max_diff:.2f}")

        # 4. 상반된 판정 (일부 FAKE, 일부 REAL)
        fake_count = sum(1 for s in scores.values() if s > 0.5)
        real_count = len(scores) - fake_count
        if fake_count > 0 and real_count > 0:
            reasons.append(f"Conflicting verdicts: {fake_count} FAKE, {real_count} REAL")

        hitl_required = len(reasons) > 0
        reason = "; ".join(reasons) if reasons else ""

        return hitl_required, reason


# Tuple import for type hints in HITLTrigger
from typing import Tuple


# ─────────────────────────────────────────────
# DM 탐지 오케스트레이터
# ─────────────────────────────────────────────
class DMDetectionOrchestrator:
    """
    DM 탐지 오케스트레이터 — 메인 인터페이스

    3단계 점진적 분석 파이프라인:

    Stage 1: 사전 스크리닝 (주파수 분석)
        → GAN으로 판별되면 DM 파이프라인 건너뜀
        → DM 또는 불확실하면 Stage 2로

    Stage 2: 빠른 탐지 (DistilDIRE + SeDID)
        → 높은 확신이면 바로 판정
        → 불확실하면 Stage 3로

    Stage 3: 정밀 분석 (DiffusionFake)
        → 고신뢰 판정 또는 HITL 트리거
    """

    # 파이프라인 설정
    FAST_CONFIDENCE_THRESHOLD = 0.8   # Stage 2에서 즉시 판정 가능한 신뢰도
    DM_SCREENING_THRESHOLD = 0.3      # DM 가능성 임계값 (이상이면 DM 파이프라인)

    def __init__(self, device: str = "auto", enable_hitl: bool = True):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.enable_hitl = enable_hitl
        self._initialized = False

        # 서브 모듈
        self.screener = DMScreener()
        self.hitl_trigger = HITLTrigger()

        # 탐지기 (지연 로딩)
        self._dire_detector = None
        self._sedid_detector = None
        self._diffusion_fake_detector = None

        logger.info(f"DMDetectionOrchestrator initialized (device={self.device}, hitl={enable_hitl})")

    async def _get_dire_detector(self):
        """DIRE 탐지기 지연 로딩"""
        if self._dire_detector is None:
            try:
                from detectors.dire_detector import create_dire_detector
                self._dire_detector = await create_dire_detector(
                    device=self.device, enable_distil=True,
                )
            except ImportError as e:
                logger.warning(f"DIRE detector import failed: {e}")
        return self._dire_detector

    async def _get_sedid_detector(self):
        """SeDID 탐지기 지연 로딩"""
        if self._sedid_detector is None:
            try:
                from detectors.sedid_detector import create_sedid_detector
                self._sedid_detector = await create_sedid_detector(
                    device=self.device,
                )
            except ImportError as e:
                logger.warning(f"SeDID detector import failed: {e}")
        return self._sedid_detector

    async def _get_diffusion_fake_detector(self):
        """DiffusionFake 탐지기 지연 로딩"""
        if self._diffusion_fake_detector is None:
            try:
                from detectors.diffusion_fake_detector import create_diffusion_fake_detector
                self._diffusion_fake_detector = await create_diffusion_fake_detector(
                    device=self.device,
                )
            except ImportError as e:
                logger.warning(f"DiffusionFake detector import failed: {e}")
        return self._diffusion_fake_detector

    async def _stage1_screening(self, frame: np.ndarray) -> DMScreeningResult:
        """Stage 1: DM/GAN 사전 스크리닝"""
        return await self.screener.screen(frame)

    async def _stage2_fast_detection(
        self, frames: List[np.ndarray], max_frames: int,
    ) -> Dict[str, Any]:
        """
        Stage 2: 빠른 탐지 (DistilDIRE + SeDID 병렬)
        """
        results = {}

        dire = await self._get_dire_detector()
        sedid = await self._get_sedid_detector()

        # 병렬 실행
        tasks = []
        if dire is not None:
            tasks.append(("dire", dire.analyze(frames, max_frames=max_frames)))
        if sedid is not None:
            tasks.append(("sedid", sedid.analyze(frames, max_frames=max_frames)))

        for name, coro in tasks:
            try:
                result = await coro
                results[name] = result
            except Exception as e:
                logger.error(f"Stage 2 {name} failed: {e}")
                results[name] = {"score": 0.5, "error": str(e)}

        return results

    async def _stage3_precise_analysis(
        self, frames: List[np.ndarray], max_frames: int,
    ) -> Dict[str, Any]:
        """Stage 3: DiffusionFake 정밀 분석"""
        detector = await self._get_diffusion_fake_detector()
        if detector is None:
            return {"score": 0.5, "error": "DiffusionFake detector unavailable"}

        try:
            return await detector.analyze(frames, max_frames=max_frames)
        except Exception as e:
            logger.error(f"Stage 3 DiffusionFake failed: {e}")
            return {"score": 0.5, "error": str(e)}

    async def analyze_frame(self, frame: np.ndarray) -> DMOrchestratorResult:
        """
        단일 프레임 오케스트레이션 분석

        Args:
            frame: 입력 프레임

        Returns:
            DMOrchestratorResult
        """
        return await self.analyze([frame], max_frames=1)

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16) -> DMOrchestratorResult:
        """
        다중 프레임 오케스트레이션 분석

        Args:
            frames: 프레임 리스트
            max_frames: 최대 분석 프레임 수

        Returns:
            DMOrchestratorResult
        """
        start = time.time()
        result = DMOrchestratorResult()

        if not frames:
            result.verdict = "UNCERTAIN"
            return result

        # ━━━ Stage 1: 사전 스크리닝 ━━━
        screening = await self._stage1_screening(frames[0])
        result.screening = screening
        result.generation_type = screening.generation_type
        result.pipeline_stages_executed.append("screening")

        # GAN으로 판별되면 DM 파이프라인 불필요
        if screening.generation_type == "GAN" and screening.screening_confidence > 0.7:
            result.fake_probability = screening.gan_probability
            result.confidence = screening.screening_confidence
            result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"
            result.estimated_source = "GAN"
            result.processing_time_ms = (time.time() - start) * 1000
            logger.info(f"DM orchestrator: GAN detected at screening (conf={screening.screening_confidence:.2f})")
            return result

        # 실제 이미지로 높은 확신이면 종료
        if screening.generation_type == "real" and screening.screening_confidence > 0.8:
            result.fake_probability = max(screening.dm_probability, screening.gan_probability)
            result.confidence = screening.screening_confidence
            result.verdict = "REAL"
            result.processing_time_ms = (time.time() - start) * 1000
            return result

        # ━━━ Stage 2: 빠른 탐지 ━━━
        stage2_results = await self._stage2_fast_detection(frames, max_frames)
        result.pipeline_stages_executed.append("fast_detection")
        result.detector_results.update(stage2_results)

        # Stage 2 점수 집계
        dire_score = stage2_results.get("dire", {}).get("score", 0.5)
        sedid_score = stage2_results.get("sedid", {}).get("score", 0.5)

        result.distil_dire_score = dire_score
        result.sedid_score = sedid_score

        # 소스 추정 (DIRE)
        dire_result = stage2_results.get("dire", {})
        result.estimated_source = dire_result.get("estimated_source", "unknown")
        result.source_probabilities = dire_result.get("source_probabilities", {})

        # Stage 2 종합 점수
        stage2_score = dire_score * 0.55 + sedid_score * 0.45
        stage2_confidence = abs(stage2_score - 0.5) * 2

        # 높은 확신 → Stage 3 건너뛰기
        if stage2_confidence > self.FAST_CONFIDENCE_THRESHOLD:
            result.fake_probability = stage2_score
            result.confidence = stage2_confidence
            result.verdict = "FAKE" if stage2_score > 0.5 else "REAL"
            result.processing_time_ms = (time.time() - start) * 1000
            logger.info(f"DM orchestrator: Fast path decision (conf={stage2_confidence:.2f})")
            return result

        # ━━━ Stage 3: 정밀 분석 ━━━
        stage3_result = await self._stage3_precise_analysis(frames, max_frames)
        result.pipeline_stages_executed.append("precise_analysis")
        result.detector_results["diffusion_fake"] = stage3_result

        df_score = stage3_result.get("score", 0.5)
        result.diffusion_fake_score = df_score

        # ━━━ 종합 판정 ━━━
        # 3개 탐지기 가중 평균
        final_score = (
            dire_score * 0.35 +
            sedid_score * 0.30 +
            df_score * 0.35
        )

        result.fake_probability = float(final_score)
        result.confidence = float(abs(final_score - 0.5) * 2)
        result.verdict = "FAKE" if final_score > 0.5 else "REAL"

        # ━━━ HITL 평가 ━━━
        if self.enable_hitl:
            detector_scores = {
                "dire": dire_score,
                "sedid": sedid_score,
                "diffusion_fake": df_score,
            }
            hitl_required, hitl_reason = self.hitl_trigger.evaluate(
                detector_scores, result.confidence, result.fake_probability,
            )
            result.hitl_required = hitl_required
            result.hitl_reason = hitl_reason

            if hitl_required:
                logger.warning(f"DM orchestrator: HITL triggered — {hitl_reason}")

        result.processing_time_ms = (time.time() - start) * 1000

        logger.info(
            f"DM orchestrator complete: verdict={result.verdict}, "
            f"prob={result.fake_probability:.3f}, conf={result.confidence:.3f}, "
            f"stages={result.pipeline_stages_executed}, "
            f"hitl={result.hitl_required}, "
            f"time={result.processing_time_ms:.0f}ms"
        )

        return result


async def create_dm_detection_orchestrator(
    device: str = "auto",
    enable_hitl: bool = True,
) -> DMDetectionOrchestrator:
    """DM 탐지 오케스트레이터 팩토리 함수"""
    orchestrator = DMDetectionOrchestrator(
        device=device,
        enable_hitl=enable_hitl,
    )
    logger.info(
        f"DMDetectionOrchestrator created (device={orchestrator.device}, "
        f"hitl={enable_hitl})"
    )
    return orchestrator
