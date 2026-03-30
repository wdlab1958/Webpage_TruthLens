"""
Module #39 — Temporal Consistency Analyzer (§3.6, 영상 전용)

프레임 간 핑거프린트 드리프트 패턴 분석.
참조: Drexel Constrained Neural Network (2024)

실제 영상: 핑거프린트 일관성 높음 (낮은 드리프트)
AI 생성: 핑거프린트가 프레임 간 체계적으로 변동 (모델별 고유 패턴)
"""

import numpy as np
from typing import Dict, List

# 생성 모델별 시간축 드리프트 프로파일
MODEL_DRIFT_PROFILES = {
    "sora": {"motion_blur_variance": (0.3, 0.7), "inter_frame_delta": (0.15, 0.45)},
    "kling": {"bg_fg_boundary_drift": (0.2, 0.6), "diffusion_trail": (0.1, 0.4)},
    "runway_gen4": {"light_inconsistency": (0.25, 0.55), "transition_flicker": (0.1, 0.35)},
    "stable_diffusion_xl": {"temporal_flicker": (0.05, 0.3), "vae_artifact": (0.2, 0.5)},
    "pika": {"low_freq_clustering": (0.1, 0.4), "face_boundary_blur": (0.15, 0.45)},
}


class TemporalConsistencyAnalyzer:
    """프레임 간 핑거프린트 드리프트 패턴 분석 (영상 전용)."""

    def analyze(self, fingerprints: List[np.ndarray],
                frame_indices: List[int]) -> Dict:
        if len(fingerprints) < 2:
            return {
                "consistency_score": 1.0,
                "mean_delta": 0.0,
                "drift_pattern": {},
                "inferred_model": "unknown",
            }

        deltas = [
            float(np.linalg.norm(fingerprints[i + 1] - fingerprints[i]))
            for i in range(len(fingerprints) - 1)
        ]

        mean_delta = float(np.mean(deltas))
        std_delta = float(np.std(deltas))
        drift_score = std_delta / (mean_delta + 1e-8)

        pattern = self._match_drift_pattern(deltas, mean_delta, std_delta)

        return {
            "consistency_score": round(1.0 - min(drift_score, 1.0), 4),
            "mean_delta": round(mean_delta, 4),
            "std_delta": round(std_delta, 4),
            "drift_pattern": pattern,
            "inferred_model": pattern.get("best_match", "unknown"),
        }

    def _match_drift_pattern(self, deltas: List[float],
                             mean_d: float, std_d: float) -> Dict:
        """각 모델의 드리프트 프로파일과 통계적 거리 계산."""
        scores = {}
        for model_name, profile in MODEL_DRIFT_PROFILES.items():
            distance = 0.0
            for metric_name, (lo, hi) in profile.items():
                center = (lo + hi) / 2
                spread = (hi - lo) / 2
                # 정규화된 mean_delta를 프로파일 범위와 비교
                normalized = mean_d / (std_d + 1e-8)
                dist = abs(normalized - center) / (spread + 1e-8)
                distance += dist
            scores[model_name] = round(1.0 / (distance / len(profile) + 1e-8), 4)

        if not scores:
            return {"best_match": "unknown", "scores": {}}

        best = max(scores, key=scores.get)
        return {"best_match": best, "scores": scores}
