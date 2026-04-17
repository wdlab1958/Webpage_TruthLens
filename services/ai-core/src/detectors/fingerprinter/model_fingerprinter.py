"""
Module #39 — Model Fingerprinter 메인 오케스트레이터 (§3.8)

TruthLens LangGraph StateGraph 노드로 등록되어 기존 파이프라인에 통합.
6단계 파이프라인: 노이즈 잔차 → 주파수 분석 → 인과 핑거프린트 → 시간축 →
위조위험 → 모델 귀속 분류
"""

import time
import numpy as np
from typing import Dict, List, Optional
from loguru import logger

from .noise_extractor import NoisePrintExtractor
from .frequency_analyzer import FrequencyAnalyzer
from .causal_decoupler import CausalFingerprintDecoupler
from .temporal_analyzer import TemporalConsistencyAnalyzer
from .attribution_classifier import ModelAttributionClassifier
from .forgery_risk_assessor import ForgeryRiskAssessor
from .state import FingerprintResult


class ModelFingerprinter:
    """
    TruthLens Module #39 — 생성 AI 모델 핑거프린팅 오케스트레이터.

    §10 금지: fingerprint_result 단독으로 최종 판정을 내리지 않음.
    CrewAI 합의 시스템의 보조 신호로만 사용.
    """

    def __init__(self, config: dict = None):
        cfg = config or {}
        self.noise_extractor = NoisePrintExtractor(
            weights_path=cfg.get("noiseprint_weights", "weights/dncnn_noiseprint.pth"),
            device=cfg.get("device", "cpu"),
        )
        self.freq_analyzer = FrequencyAnalyzer()
        self.causal_decoupler = CausalFingerprintDecoupler(
            vae_checkpoint=cfg.get("sils_vae", "weights/sils_vae.pth"),
            device=cfg.get("device", "cpu"),
        )
        self.temporal_analyzer = TemporalConsistencyAnalyzer()
        self.classifier = ModelAttributionClassifier()
        self.forgery_assessor = ForgeryRiskAssessor()

    def run(self, frames: List[np.ndarray], is_video: bool = True) -> FingerprintResult:
        """
        모델 핑거프린팅 6단계 파이프라인 실행.

        Args:
            frames: 샘플링된 RGB 프레임 리스트 (최소 1장)
            is_video: True=영상, False=이미지 단독
        Returns:
            FingerprintResult
        """
        t0 = time.time()

        if not frames:
            logger.warning("ModelFingerprinter: No frames provided")
            return FingerprintResult()

        # Stage 1: 노이즈 잔차 추출
        logger.info("Fingerprinter Stage 1: Noise residual extraction")
        noise_residual = self.noise_extractor.extract(frames)
        residual_hash = self.noise_extractor.compute_hash(noise_residual)

        # Stage 2: 주파수 도메인 분석
        logger.info("Fingerprinter Stage 2: Frequency domain analysis")
        freq_features = self.freq_analyzer.analyze(noise_residual)

        # Stage 3: 인과적 핑거프린트 추출 (SILS)
        logger.info("Fingerprinter Stage 3: Causal fingerprint disentanglement")
        causal_fp = self.causal_decoupler.disentangle(
            frames=frames, noise=noise_residual, freq=freq_features,
        )

        # Stage 4: 시간축 일관성 (영상 전용, 최소 5프레임)
        temporal_result = {}
        if is_video and len(frames) >= 5:
            logger.info("Fingerprinter Stage 4: Temporal consistency analysis")
            sample_indices = np.linspace(0, len(frames) - 1,
                                        min(8, len(frames)), dtype=int)
            per_frame_fps = []
            for idx in sample_indices:
                fp = self.causal_decoupler.disentangle(
                    [frames[idx]], noise_residual, freq_features,
                )
                per_frame_fps.append(fp)
            temporal_result = self.temporal_analyzer.analyze(
                per_frame_fps, list(sample_indices),
            )

        # Stage 5: 위조위험 평가 (Edinburgh 경고 반영)
        logger.info("Fingerprinter Stage 5: Forgery risk assessment")
        forgery_risk = self.forgery_assessor.assess(causal_fp)

        # Stage 6: 모델 귀속 분류
        logger.info("Fingerprinter Stage 6: Model attribution classification")
        result = self.classifier.attribute(
            causal_fp, freq_features, temporal_result, forgery_risk,
        )
        result.noise_residual_hash = residual_hash

        # Stage 7: 프로파일 자동 학습 (Auto Profile Expansion)
        # 귀속 신뢰도가 충분하면 노이즈 잔차 통계를 프로파일 DB에 누적
        try:
            from .model_profiles import learn_from_analysis
            learned = learn_from_analysis(
                noise_residual=noise_residual,
                attributed_model=result.attributed_model.value,
                confidence=result.confidence,
                min_confidence=0.2,  # Low threshold for early-stage profile building
            )
            if learned:
                logger.info(f"Fingerprinter Stage 7: Profile auto-learned for "
                           f"'{result.attributed_model.value}' "
                           f"(samples={learned.get('sample_count', 0)})")
        except Exception as e:
            logger.debug(f"Profile auto-learning skipped: {e}")

        elapsed = time.time() - t0
        logger.info(
            f"Fingerprinter complete: model={result.attributed_model.value}, "
            f"conf={result.confidence:.3f}, forgery_risk={result.forgery_risk:.3f}, "
            f"reliable={result.is_reliable}, elapsed={elapsed:.2f}s"
        )

        return result
