"""
Module #39 — Forgery Risk Assessor (§6)

Edinburgh SaTML 2026 연구 반영:
- 전체 접근 시 80% 이상 핑거프린트 제거 가능
- 단순 공격(JPEG 압축, 리사이징)으로도 50% 이상 제거
→ 탐지된 핑거프린트가 위조되었을 가능성을 수치화

금지 사항(§10): forgery_risk ≥ 0.5인 결과를 is_reliable=True로 처리 금지
"""

import numpy as np
from loguru import logger


class ForgeryRiskAssessor:
    """핑거프린트 위조 가능성 평가기 (ADAG Red Team 역방향 활용)."""

    def assess(self, causal_fp: np.ndarray) -> float:
        """
        Returns: forgery_risk in [0.0, 1.0]
        0.0 = 위조 가능성 없음 (안전)
        1.0 = 위조 가능성 매우 높음 (신뢰 불가)
        """
        entropy_score = self._measure_entropy(causal_fp)
        anomaly_score = self._detect_statistical_anomaly(causal_fp)
        compression_trace = self._detect_compression_artifacts(causal_fp)

        # Edinburgh 연구 기반 가중치
        forgery_risk = (
            0.4 * (1.0 - entropy_score) +
            0.4 * anomaly_score +
            0.2 * compression_trace
        )
        return float(np.clip(forgery_risk, 0.0, 1.0))

    def _measure_entropy(self, fp: np.ndarray) -> float:
        """핑거프린트 엔트로피 (낮으면 인위적 조작 의심)."""
        flat = fp.flatten()
        if len(flat) == 0:
            return 0.5

        # 히스토그램 기반 Shannon 엔트로피
        hist, _ = np.histogram(flat, bins=64, density=True)
        hist = hist[hist > 0]
        if len(hist) == 0:
            return 0.0
        entropy = -np.sum(hist * np.log2(hist + 1e-10))
        # 정규화: log2(64) ≈ 6.0
        return float(np.clip(entropy / 6.0, 0.0, 1.0))

    def _detect_statistical_anomaly(self, fp: np.ndarray) -> float:
        """통계적 이상치 탐지 (분포 이탈 → 조작 가능성)."""
        flat = fp.flatten()
        if len(flat) < 10:
            return 0.0

        # Kurtosis와 Skewness 기반 이상 탐지
        mean = np.mean(flat)
        std = np.std(flat) + 1e-8
        skew = float(np.mean(((flat - mean) / std) ** 3))
        kurt = float(np.mean(((flat - mean) / std) ** 4) - 3.0)

        # 정상 분포에서 벗어난 정도
        anomaly = (abs(skew) / 3.0 + abs(kurt) / 10.0) / 2.0
        return float(np.clip(anomaly, 0.0, 1.0))

    def _detect_compression_artifacts(self, fp: np.ndarray) -> float:
        """JPEG/리사이징 흔적 탐지."""
        flat = fp.flatten()
        if len(flat) < 64:
            return 0.0

        # JPEG 블록 아티팩트: 8x8 그리드 패턴 탐지
        # 핑거프린트에서 주기적 패턴이 있으면 압축 흔적
        autocorr = np.correlate(flat[:256], flat[:256], mode='full')
        autocorr = autocorr[len(autocorr) // 2:]
        if len(autocorr) > 8:
            peak_8 = float(abs(autocorr[8])) / (float(abs(autocorr[0])) + 1e-8)
            return float(np.clip(peak_8 * 2, 0.0, 1.0))
        return 0.0
