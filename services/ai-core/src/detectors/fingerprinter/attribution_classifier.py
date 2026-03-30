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

        # 시간축 분석 보정 (영상)
        temporal_model = temporal_result.get("inferred_model", "unknown") if temporal_result else "unknown"
        if temporal_model != "unknown" and temporal_model == best_model:
            confidence = min(confidence + 0.1, 1.0)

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
        """Fréchet Distance Ratio 계산."""
        fp_mean = float(np.mean(fp))
        fp_var = float(np.var(fp)) + 1e-8

        p_mu = profile.get("mu", 0.0)
        p_sigma = profile.get("sigma", 1.0)

        # 간이 Fréchet Distance
        fd = (fp_mean - p_mu) ** 2 + fp_var + p_sigma - 2 * np.sqrt(fp_var * p_sigma + 1e-10)
        return 1.0 / (float(fd) + 1e-8)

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
