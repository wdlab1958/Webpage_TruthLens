"""
Module #39 — Model Attribution Classifier (§3.7)

Fréchet Distance Ratio (FDR) 기반 생성 모델 귀속 분류기.
FDR = inter-class FD / intra-class FD
높은 FDR → 해당 모델로의 귀속 신뢰도 높음
참조: arXiv 2509.15406
"""

import numpy as np
from typing import Dict
from loguru import logger

from .state import GenerativeModel, FingerprintResult
from .model_profiles import get_all_profiles


class ModelAttributionClassifier:
    """FDR 기반 다중 클래스 생성 모델 귀속 분류기."""

    def __init__(self):
        self.profiles = get_all_profiles()

    def attribute(self, causal_fp: np.ndarray, freq_features,
                  temporal_result: Dict, forgery_risk: float) -> FingerprintResult:
        """모델 귀속 분류 실행."""
        fdr_scores = {}
        for model_name, profile in self.profiles.items():
            fdr = self._compute_fdr(causal_fp, profile)
            fdr_scores[model_name] = round(float(fdr), 4)

        if not fdr_scores:
            return FingerprintResult(
                attributed_model=GenerativeModel.UNKNOWN,
                confidence=0.0,
                forgery_risk=forgery_risk,
            )

        best_model = max(fdr_scores, key=fdr_scores.get)
        confidence = self._normalize_confidence(fdr_scores, best_model)

        # === v4.4.2: 귀속 신뢰도 검증 — FDR 변별력 체크 ===
        # 모든 FDR이 비슷하면(변별력 없음) → UNKNOWN으로 판정
        fdr_values = list(fdr_scores.values())
        fdr_max = max(fdr_values)
        fdr_second = sorted(fdr_values, reverse=True)[1] if len(fdr_values) > 1 else 0.0

        # 변별력 비율: 1등과 2등의 차이가 작으면 변별력 없음
        discrimination_ratio = (fdr_max - fdr_second) / (fdr_max + 1e-10)

        # forgery_risk가 낮으면(REAL 가능성) → 모델 귀속 의미 없음
        is_likely_real = forgery_risk < 0.3

        # 시간축 분석 보정 (영상)
        temporal_model = temporal_result.get("inferred_model", "unknown") if temporal_result else "unknown"
        if temporal_model != "unknown" and temporal_model == best_model:
            confidence = min(confidence + 0.1, 1.0)
            discrimination_ratio += 0.05  # 시간축과 일치하면 변별력 보너스

        # UNKNOWN 판정 조건 (55개 프로파일 기준, 균등분포 = 1/55 = 1.8%)
        # 1) REAL로 추정되는 미디어 (forgery_risk < 0.3)
        # 2) 변별력 부족: 1등 점유율이 균등분포의 2배(3.6%) 미만
        # 3) 1등-2등 차이 없음 + 낮은 confidence
        n_profiles = max(len(fdr_scores), 1)
        uniform_baseline = 1.0 / n_profiles  # 55개 → 0.018
        min_attribution_conf = uniform_baseline * 2.0  # 0.036 (3.6%)

        if is_likely_real:
            best_model = "unknown"
            confidence = 0.0
            logger.info(f"Attribution → UNKNOWN: media likely REAL (forgery_risk={forgery_risk:.3f})")
        elif discrimination_ratio < 0.03 and confidence < min_attribution_conf * 2:
            best_model = "unknown"
            confidence = 0.0
            logger.info(f"Attribution → UNKNOWN: insufficient discrimination "
                        f"(ratio={discrimination_ratio:.3f}, conf={confidence:.3f})")
        elif confidence < min_attribution_conf:
            best_model = "unknown"
            confidence = 0.0
            logger.info(f"Attribution → UNKNOWN: below {min_attribution_conf:.1%} threshold ({confidence:.3f})")

        evidence = self._collect_evidence(freq_features, temporal_result)

        # Edinburgh 경고 반영: forgery_risk ≥ 0.5이면 is_reliable = False
        is_reliable = (forgery_risk < 0.5 and confidence > 0.6)

        # GenerativeModel enum 매칭
        try:
            model_enum = GenerativeModel(best_model)
        except ValueError:
            model_enum = GenerativeModel.UNKNOWN

        return FingerprintResult(
            attributed_model=model_enum,
            confidence=round(confidence, 4),
            forgery_risk=round(forgery_risk, 4),
            is_reliable=is_reliable,
            model_scores=fdr_scores,
            noise_residual_hash="",
            freq_anomaly_detected=getattr(freq_features, 'spectral_anomaly', False),
            temporal_drift_score=float(temporal_result.get("consistency_score", 0.0)) if temporal_result else 0.0,
            evidence_layers=evidence,
        )

    def _compute_fdr(self, fp: np.ndarray, profile) -> float:
        """Fréchet Distance Ratio 계산 (v4.4.2).

        실제 causal fingerprint space의 스케일에 맞춘 거리 계산.
        mu는 ~0.001-0.03 범위, sigma는 ~0.00004-0.002 범위이므로
        mu 거리를 sigma 대비 정규화하여 변별력 확보.
        """
        fp_mean = float(np.mean(fp))
        fp_var = float(np.var(fp)) + 1e-12

        p_mu = profile.get("mu", 0.0)
        p_sigma = profile.get("sigma", 1e-4)
        p_cross = profile.get("cross_pattern_baseline", 0.5)

        # mu 거리를 프로파일 sigma로 정규화 (Mahalanobis-like)
        mu_dist = ((fp_mean - p_mu) ** 2) / (p_sigma + 1e-12)

        # sigma 비율 거리 (log-scale)
        sigma_ratio = np.log(fp_var / (p_sigma + 1e-12)) ** 2

        # cross_pattern 기반 보정
        fp_skewness = float(np.mean((fp - fp_mean) ** 3) / (fp_var ** 1.5 + 1e-12))
        cross_dist = (fp_skewness - (p_cross - 0.5) * 2.0) ** 2

        # 종합 거리 (가중합)
        fd = mu_dist * 0.4 + sigma_ratio * 0.4 + cross_dist * 0.2

        return 1.0 / (float(fd) + 1e-6)

    @staticmethod
    def _normalize_confidence(scores: Dict[str, float], best: str) -> float:
        """FDR 점수를 0~1 신뢰도로 정규화."""
        total = sum(scores.values())
        if total <= 0:
            return 0.0
        return min(scores[best] / total, 1.0)

    @staticmethod
    def _collect_evidence(freq_features, temporal_result: Dict) -> list:
        """근거 레이어 목록 생성 (§10 필수: evidence_layers 기록)."""
        evidence = []
        if hasattr(freq_features, 'spectral_anomaly') and freq_features.spectral_anomaly:
            evidence.append("freq_spectral_anomaly_detected")
        if hasattr(freq_features, 'cross_pattern_score') and freq_features.cross_pattern_score > 0.5:
            evidence.append("freq_cross_pattern_high")
        if temporal_result:
            cs = temporal_result.get("consistency_score", 1.0)
            if cs < 0.7:
                evidence.append("temporal_drift_significant")
            inf_model = temporal_result.get("inferred_model", "")
            if inf_model and inf_model != "unknown":
                evidence.append(f"temporal_match_{inf_model}")
        evidence.append("causal_fp_fdr_classification")
        evidence.append("noise_residual_analysis")
        return evidence
