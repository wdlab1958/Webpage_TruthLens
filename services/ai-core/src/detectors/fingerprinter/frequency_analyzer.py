"""
Module #39 — Frequency Analyzer (§3.4)

DCT / FFT / QFT 멀티도메인 주파수 분석.
참조: arXiv 2505.11110

실제 이미지: 대칭 저주파 집중 패턴
GAN 생성: 십자형(cross-shaped) 고주파 컴포넌트 → spectral anomaly
"""

import numpy as np
from dataclasses import dataclass
from loguru import logger

try:
    from scipy.fft import dctn
    _HAS_SCIPY_FFT = True
except ImportError:
    _HAS_SCIPY_FFT = False


@dataclass
class FrequencyFeatures:
    dct_coefficients: np.ndarray    # 2D DCT 계수
    fft_spectrum: np.ndarray        # 2D FFT 전력 스펙트럼
    qft_low_freq: np.ndarray        # QFT 저주파 컴포넌트
    cross_pattern_score: float      # 십자형 고주파 패턴 점수 (GAN 지표)
    spectral_anomaly: bool          # 비정상 주파수 분포 여부


class FrequencyAnalyzer:
    """DCT / FFT / QFT 멀티도메인 주파수 분석."""

    def analyze(self, noise_residual: np.ndarray) -> FrequencyFeatures:
        gray = self._to_grayscale(noise_residual)

        # DCT 분석
        if _HAS_SCIPY_FFT:
            dct = dctn(gray, norm='ortho')
        else:
            dct = np.zeros_like(gray)

        # 2D FFT 전력 스펙트럼
        fft = np.abs(np.fft.fftshift(np.fft.fft2(gray))) ** 2

        # QFT 저주파 추출
        qft = self._extract_qft_low_freq(gray)

        # 십자형 고주파 패턴 감지
        cross_score = self._detect_cross_pattern(fft)
        anomaly = cross_score > 0.65

        return FrequencyFeatures(
            dct_coefficients=dct,
            fft_spectrum=fft,
            qft_low_freq=qft,
            cross_pattern_score=float(cross_score),
            spectral_anomaly=anomaly,
        )

    def _detect_cross_pattern(self, fft: np.ndarray) -> float:
        """수평·수직 고주파 에너지 비율 → 십자형 패턴 정량화."""
        h, w = fft.shape
        if h == 0 or w == 0:
            return 0.0
        h_energy = float(fft[h // 2, :].mean())
        v_energy = float(fft[:, w // 2].mean())
        total = float(fft.mean()) + 1e-8
        return (h_energy + v_energy) / (2 * total)

    def _extract_qft_low_freq(self, gray: np.ndarray, cutoff: float = 0.1) -> np.ndarray:
        """QFT 저주파 컴포넌트 추출 (저역 통과 필터)."""
        fft2 = np.fft.fftshift(np.fft.fft2(gray))
        h, w = gray.shape
        cy, cx = h // 2, w // 2
        r = int(min(h, w) * cutoff)
        mask = np.zeros((h, w), dtype=np.float64)
        y, x = np.ogrid[:h, :w]
        mask[(y - cy) ** 2 + (x - cx) ** 2 <= r ** 2] = 1.0
        return np.abs(np.fft.ifft2(np.fft.ifftshift(fft2 * mask)))

    @staticmethod
    def _to_grayscale(rgb: np.ndarray) -> np.ndarray:
        if rgb.ndim == 2:
            return rgb.astype(np.float64)
        return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float64)
