"""
three_class_classifier.py - Real / Fake / Anti-Forensic 3-Class 분류기

TruthLens Rev 3.0 Phase 5: 적대적 방어 + 역추적 시스템
기존 2-class (Real/Fake) 분류를 3-class로 확장하여
적대적 회피 공격(Anti-Forensic) 자체를 탐지합니다.

핵심 기술:
  1. 3-Class 분류 (Real / Fake / Anti-Forensic)
     - Real: 원본 이미지
     - Fake: 딥페이크/AI 생성 이미지
     - Anti-Forensic: ADAG 등 회피 공격이 적용된 이미지
  2. ID + 공간 + 주파수 다채널 특징 추출
     - Identity Channel: 얼굴 ID 임베딩 일관성
     - Spatial Channel: 픽셀 도메인 조작 흔적
     - Frequency Channel: DCT/FFT 기반 주파수 이상 패턴
  3. ADAG 공격 탐지
     - Red Team (ADAG 4모듈) 회피 공격의 흔적 자체를 탐지
     - 주파수 마스킹/ISP 시뮬레이션/시간 조작 등의 아티팩트 검출
  4. 적대적 샘플 DB
     - ADAG 4모듈 출력을 Anti-Forensic 학습 데이터로 활용
     - 지속적 학습을 위한 샘플 수집/관리

참고:
- 기존 detectors와 동일한 인터페이스 (score/verdict/confidence/detector)
- Graph-of-Thought 파이프라인 통합 가능

Dependencies:
    pip install torch numpy opencv-python scipy

Author: TruthLens Rev3 Defense Team
Version: 1.0.0
Date: 2026-03-19
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import numpy as np
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - ThreeClassClassifier will use fallback mode")

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV not available - spatial analysis limited")

try:
    from scipy import stats as scipy_stats
    from scipy.fft import dctn, idctn
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("SciPy not available - DCT analysis disabled")


# ─────────────────────────────────────────────
# 분류 클래스 정의
# ─────────────────────────────────────────────
class ClassLabel(Enum):
    """3-Class 분류 레이블"""
    REAL = 0
    FAKE = 1
    ANTI_FORENSIC = 2


CLASS_NAMES = {
    ClassLabel.REAL: "REAL",
    ClassLabel.FAKE: "FAKE",
    ClassLabel.ANTI_FORENSIC: "ANTI_FORENSIC",
}


# ADAG 공격 유형 (탐지 대상)
class ADAGAttackType(Enum):
    """ADAG 모듈별 공격 유형"""
    GAN_FINGERPRINT_DISRUPTION = "gan_fingerprint_disruption"
    TEMPORAL_MANIPULATION = "temporal_manipulation"
    BIOLOGICAL_SIGNAL_INJECTION = "biological_signal_injection"
    TEXT_HUMANIZATION = "text_humanization"
    UNKNOWN_ANTI_FORENSIC = "unknown_anti_forensic"


# ─────────────────────────────────────────────
# 결과 데이터클래스
# ─────────────────────────────────────────────
@dataclass
class ChannelFeatures:
    """단일 채널(도메인)의 특징 추출 결과"""
    channel_name: str = "unknown"
    feature_vector: Optional[np.ndarray] = None
    feature_dim: int = 0
    anomaly_score: float = 0.0
    extraction_time_ms: float = 0.0


@dataclass
class ThreeClassResult:
    """3-Class 분류 결과"""
    # 메인 분류 결과
    predicted_class: str = "UNCERTAIN"
    class_probabilities: Dict[str, float] = field(default_factory=lambda: {
        "REAL": 0.33, "FAKE": 0.33, "ANTI_FORENSIC": 0.34
    })
    confidence: float = 0.0
    # Anti-Forensic 세부 분석
    anti_forensic_detected: bool = False
    anti_forensic_type: str = "none"
    anti_forensic_score: float = 0.0
    adag_attack_indicators: Dict[str, float] = field(default_factory=dict)
    # 채널별 특징
    identity_features: Optional[ChannelFeatures] = None
    spatial_features: Optional[ChannelFeatures] = None
    frequency_features: Optional[ChannelFeatures] = None
    # 주파수 분석 세부
    dct_anomaly_score: float = 0.0
    fft_anomaly_score: float = 0.0
    spectral_flatness: float = 0.0
    # 메타
    fake_probability: float = 0.5
    processing_time_ms: float = 0.0
    method_used: str = "three_class_v1"


# ─────────────────────────────────────────────
# Identity Channel: 얼굴 ID 임베딩 일관성 분석
# ─────────────────────────────────────────────
class IdentityChannelExtractor:
    """
    얼굴 ID 일관성 기반 특징 추출.

    원리: 딥페이크는 얼굴 교체 시 미세한 ID 불일치가 발생.
    Anti-Forensic은 이 불일치를 은폐하려는 추가 아티팩트 생성.
    """

    def __init__(self, embedding_dim: int = 512):
        self.embedding_dim = embedding_dim
        self._model = None

        if TORCH_AVAILABLE:
            self._build_surrogate_model()

    def _build_surrogate_model(self):
        """대리 ID 임베딩 모델 (실 배포 시 ArcFace/AdaFace 교체)"""
        try:
            self._model = nn.Sequential(
                nn.Conv2d(3, 64, 3, stride=2, padding=1),
                nn.BatchNorm2d(64),
                nn.ReLU(inplace=True),
                nn.Conv2d(64, 128, 3, stride=2, padding=1),
                nn.BatchNorm2d(128),
                nn.ReLU(inplace=True),
                nn.Conv2d(128, 256, 3, stride=2, padding=1),
                nn.BatchNorm2d(256),
                nn.ReLU(inplace=True),
                nn.AdaptiveAvgPool2d((4, 4)),
                nn.Flatten(),
                nn.Linear(256 * 4 * 4, self.embedding_dim),
            )
            self._model.eval()
            logger.debug("Identity channel surrogate model built")
        except Exception as e:
            logger.warning(f"Failed to build identity model: {e}")
            self._model = None

    def extract(self, image: np.ndarray,
                face_regions: Optional[List[Dict]] = None) -> ChannelFeatures:
        """
        ID 임베딩 특징 추출.

        Args:
            image: BGR 이미지
            face_regions: 얼굴 영역 목록

        Returns:
            ChannelFeatures
        """
        start = time.time()

        if self._model is not None and TORCH_AVAILABLE:
            features = self._extract_with_model(image, face_regions)
        else:
            features = self._extract_fallback(image, face_regions)

        elapsed = (time.time() - start) * 1000

        return ChannelFeatures(
            channel_name="identity",
            feature_vector=features,
            feature_dim=len(features) if features is not None else 0,
            anomaly_score=self._compute_id_anomaly(features),
            extraction_time_ms=elapsed,
        )

    def _extract_with_model(self, image: np.ndarray,
                            face_regions: Optional[List[Dict]]) -> Optional[np.ndarray]:
        """PyTorch 모델 기반 특징 추출"""
        try:
            # 이미지 전처리
            if CV2_AVAILABLE:
                resized = cv2.resize(image, (112, 112))
            else:
                # 단순 리사이즈 폴백
                resized = image[:112, :112] if image.shape[0] >= 112 else image

            img_tensor = torch.from_numpy(
                resized.transpose(2, 0, 1).astype(np.float32) / 255.0
            ).unsqueeze(0)

            with torch.no_grad():
                embedding = self._model(img_tensor).numpy().flatten()

            # L2 정규화
            norm = np.linalg.norm(embedding) + 1e-8
            embedding = embedding / norm

            return embedding

        except Exception as e:
            logger.warning(f"Model-based ID extraction failed: {e}")
            return self._extract_fallback(image, face_regions)

    def _extract_fallback(self, image: np.ndarray,
                          face_regions: Optional[List[Dict]]) -> np.ndarray:
        """폴백: 히스토그램 기반 대리 특징"""
        if not CV2_AVAILABLE:
            return np.random.default_rng(42).standard_normal(self.embedding_dim).astype(np.float32)

        # 얼굴 영역의 색상 히스토그램을 ID 대리 특징으로 사용
        if face_regions and len(face_regions) > 0:
            fr = face_regions[0]
            roi = image[fr['y']:fr['y'] + fr['h'], fr['x']:fr['x'] + fr['w']]
        else:
            h, w = image.shape[:2]
            roi = image[h // 4:3 * h // 4, w // 4:3 * w // 4]

        features = []
        for ch in range(3):
            hist = cv2.calcHist([roi], [ch], None, [64], [0, 256]).flatten()
            hist = hist / (hist.sum() + 1e-8)
            features.extend(hist.tolist())

        # 패딩 to embedding_dim
        features = np.array(features, dtype=np.float32)
        if len(features) < self.embedding_dim:
            features = np.pad(features, (0, self.embedding_dim - len(features)))
        else:
            features = features[:self.embedding_dim]

        return features

    def _compute_id_anomaly(self, features: Optional[np.ndarray]) -> float:
        """ID 이상 점수 계산 (특징 분포 기반)"""
        if features is None:
            return 0.5

        # 특징 벡터의 통계적 이상 지표
        kurtosis = float(np.mean((features - features.mean()) ** 4) /
                         (np.var(features) ** 2 + 1e-8))
        # 정상 분포 kurtosis는 ~3, 조작 시 편차 발생
        anomaly = abs(kurtosis - 3.0) / 10.0
        return float(np.clip(anomaly, 0.0, 1.0))


# ─────────────────────────────────────────────
# Spatial Channel: 공간 도메인 조작 흔적 분석
# ─────────────────────────────────────────────
class SpatialChannelExtractor:
    """
    픽셀 도메인 조작 아티팩트 검출.

    분석 요소:
    - 에지 불일치 (합성 경계)
    - 노이즈 분포 이상 (세척/주입 흔적)
    - 색상 일관성 (WB/감마 불일치)
    - JPEG 그리드 불일치
    """

    def __init__(self, feature_dim: int = 256):
        self.feature_dim = feature_dim

    def extract(self, image: np.ndarray) -> ChannelFeatures:
        """공간 도메인 특징 추출"""
        start = time.time()
        features = []

        # 1. 노이즈 불일치 분석
        noise_features = self._analyze_noise_inconsistency(image)
        features.extend(noise_features)

        # 2. 에지 아티팩트 분석
        edge_features = self._analyze_edge_artifacts(image)
        features.extend(edge_features)

        # 3. 색상 일관성 분석
        color_features = self._analyze_color_consistency(image)
        features.extend(color_features)

        # 4. JPEG 그리드 분석
        jpeg_features = self._analyze_jpeg_grid(image)
        features.extend(jpeg_features)

        features = np.array(features, dtype=np.float32)

        # 패딩 또는 트리밍
        if len(features) < self.feature_dim:
            features = np.pad(features, (0, self.feature_dim - len(features)))
        else:
            features = features[:self.feature_dim]

        anomaly = self._compute_spatial_anomaly(features)
        elapsed = (time.time() - start) * 1000

        return ChannelFeatures(
            channel_name="spatial",
            feature_vector=features,
            feature_dim=self.feature_dim,
            anomaly_score=anomaly,
            extraction_time_ms=elapsed,
        )

    def _analyze_noise_inconsistency(self, image: np.ndarray) -> List[float]:
        """
        로컬 노이즈 분포 불일치 분석.
        Anti-Forensic 공격은 노이즈 세척/재주입 흔적을 남김.
        """
        if not CV2_AVAILABLE:
            return [0.5] * 32

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)

        features = []
        # 블록별 노이즈 레벨 추출
        block_size = 32
        h, w = gray.shape
        noise_levels = []

        for y in range(0, h - block_size + 1, block_size):
            for x in range(0, w - block_size + 1, block_size):
                block = gray[y:y + block_size, x:x + block_size]
                # 고주파 성분 = 노이즈 근사
                blurred = cv2.GaussianBlur(block, (5, 5), 1.0)
                noise = block - blurred
                noise_levels.append(float(np.std(noise)))

        if noise_levels:
            noise_arr = np.array(noise_levels)
            features.extend([
                float(np.mean(noise_arr)),
                float(np.std(noise_arr)),
                float(np.median(noise_arr)),
                float(np.max(noise_arr) - np.min(noise_arr)),
                float(scipy_stats.skew(noise_arr)) if SCIPY_AVAILABLE else 0.0,
                float(scipy_stats.kurtosis(noise_arr)) if SCIPY_AVAILABLE else 0.0,
            ])
            # 노이즈 레벨 히스토그램 (26 bins)
            hist, _ = np.histogram(noise_arr, bins=26, range=(0, max(noise_arr.max(), 1.0)))
            hist = hist / (hist.sum() + 1e-8)
            features.extend(hist.tolist())
        else:
            features.extend([0.0] * 32)

        return features[:32]

    def _analyze_edge_artifacts(self, image: np.ndarray) -> List[float]:
        """에지 기반 합성 경계 분석"""
        if not CV2_AVAILABLE:
            return [0.5] * 32

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # Canny 에지
        edges_low = cv2.Canny(gray, 30, 80)
        edges_high = cv2.Canny(gray, 80, 200)

        # Laplacian
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)

        features = [
            float(np.mean(edges_low > 0)),      # 에지 밀도 (저)
            float(np.mean(edges_high > 0)),     # 에지 밀도 (고)
            float(np.std(laplacian)),            # Laplacian 표준편차
            float(np.mean(np.abs(laplacian))),   # 평균 절대 Laplacian
        ]

        # 에지 방향 히스토그램
        sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        angles = np.arctan2(sobel_y, sobel_x + 1e-10)
        magnitude = np.sqrt(sobel_x ** 2 + sobel_y ** 2)

        # 가중 방향 히스토그램 (28 bins)
        angle_hist, _ = np.histogram(angles[magnitude > 10], bins=28,
                                     range=(-np.pi, np.pi),
                                     weights=magnitude[magnitude > 10])
        angle_hist = angle_hist / (angle_hist.sum() + 1e-8)
        features.extend(angle_hist.tolist())

        return features[:32]

    def _analyze_color_consistency(self, image: np.ndarray) -> List[float]:
        """색상 일관성 분석 (White Balance / 감마 불일치 검출)"""
        if not CV2_AVAILABLE:
            return [0.5] * 16

        features = []

        # 채널별 통계
        for ch in range(3):
            channel = image[:, :, ch].astype(np.float64)
            features.extend([
                float(np.mean(channel)) / 255.0,
                float(np.std(channel)) / 128.0,
                float(np.median(channel)) / 255.0,
            ])

        # 채널 간 상관 계수
        b, g, r = image[:, :, 0].flatten().astype(np.float64), \
                  image[:, :, 1].flatten().astype(np.float64), \
                  image[:, :, 2].flatten().astype(np.float64)

        # 안전한 상관 계수 계산
        def safe_corrcoef(a, b):
            if np.std(a) < 1e-10 or np.std(b) < 1e-10:
                return 0.0
            return float(np.corrcoef(a, b)[0, 1])

        features.extend([
            safe_corrcoef(r, g),
            safe_corrcoef(r, b),
            safe_corrcoef(g, b),
        ])

        # HSV 채널 분석
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        for ch in range(3):
            features.append(float(np.std(hsv[:, :, ch])) / 128.0)

        # Lab 채널 분석
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2Lab)
        features.append(float(np.std(lab[:, :, 1])) / 128.0)

        return features[:16]

    def _analyze_jpeg_grid(self, image: np.ndarray) -> List[float]:
        """JPEG 블록 경계 불일치 분석"""
        if not CV2_AVAILABLE:
            return [0.5] * 16

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
        h, w = gray.shape
        features = []

        # 8×8 블록 경계 에너지 측정
        block_boundary_h = np.zeros(7, dtype=np.float64)
        block_boundary_v = np.zeros(7, dtype=np.float64)
        count = 0

        for offset in range(1, 8):
            # 수평 경계
            if offset < h:
                rows_at_boundary = gray[offset::8, :]
                rows_before = gray[offset - 1::8, :]
                min_len = min(len(rows_at_boundary), len(rows_before))
                if min_len > 0:
                    block_boundary_h[offset - 1] = float(
                        np.mean(np.abs(rows_at_boundary[:min_len] - rows_before[:min_len]))
                    )
            # 수직 경계
            if offset < w:
                cols_at_boundary = gray[:, offset::8]
                cols_before = gray[:, offset - 1::8]
                min_len = min(cols_at_boundary.shape[1], cols_before.shape[1])
                if min_len > 0:
                    block_boundary_v[offset - 1] = float(
                        np.mean(np.abs(
                            cols_at_boundary[:, :min_len] - cols_before[:, :min_len]
                        ))
                    )

        features.extend(block_boundary_h.tolist())
        features.extend(block_boundary_v.tolist())

        # 8 경계 vs 비8 경계 에너지 비율
        boundary_energy = (block_boundary_h[0] + block_boundary_v[0]) / 2.0
        non_boundary = np.mean(block_boundary_h[1:] + block_boundary_v[1:]) / 2.0 + 1e-8
        features.append(boundary_energy / non_boundary)
        features.append(float(np.std(block_boundary_h)))

        return features[:16]

    def _compute_spatial_anomaly(self, features: np.ndarray) -> float:
        """공간 특징 기반 이상 점수"""
        # 특징의 분산과 비대칭성 기반
        variance = float(np.var(features))
        abs_mean = float(np.mean(np.abs(features)))
        return float(np.clip(variance * 2.0 + abs_mean * 0.3, 0.0, 1.0))


# ─────────────────────────────────────────────
# Frequency Channel: 주파수 도메인 이상 패턴 분석
# ─────────────────────────────────────────────
class FrequencyChannelExtractor:
    """
    DCT/FFT 기반 주파수 도메인 특징 추출.

    Anti-Forensic 공격의 주파수 영역 흔적:
    - GAN 핑거프린트 세척 → 특정 주파수 에너지 감소
    - ISP 시뮬레이션 → 주파수 응답 불일치
    - JPEG 재압축 흔적 → 이중 양자화 아티팩트
    """

    def __init__(self, feature_dim: int = 256):
        self.feature_dim = feature_dim

    def extract(self, image: np.ndarray) -> Tuple[ChannelFeatures, Dict[str, float]]:
        """
        주파수 도메인 특징 추출.

        Returns:
            (ChannelFeatures, 주파수 세부 분석 결과 dict)
        """
        start = time.time()
        features = []
        freq_details = {}

        # 1. FFT 스펙트럼 분석
        fft_features, fft_anomaly = self._analyze_fft_spectrum(image)
        features.extend(fft_features)
        freq_details["fft_anomaly"] = fft_anomaly

        # 2. DCT 계수 분석
        dct_features, dct_anomaly = self._analyze_dct_coefficients(image)
        features.extend(dct_features)
        freq_details["dct_anomaly"] = dct_anomaly

        # 3. 스펙트럼 평탄도 (Spectral Flatness)
        flatness = self._compute_spectral_flatness(image)
        features.append(flatness)
        freq_details["spectral_flatness"] = flatness

        # 4. 대역별 에너지 분포
        band_features = self._analyze_frequency_bands(image)
        features.extend(band_features)

        features = np.array(features, dtype=np.float32)
        if len(features) < self.feature_dim:
            features = np.pad(features, (0, self.feature_dim - len(features)))
        else:
            features = features[:self.feature_dim]

        anomaly = (fft_anomaly + dct_anomaly) / 2.0
        elapsed = (time.time() - start) * 1000

        channel_result = ChannelFeatures(
            channel_name="frequency",
            feature_vector=features,
            feature_dim=self.feature_dim,
            anomaly_score=anomaly,
            extraction_time_ms=elapsed,
        )

        return channel_result, freq_details

    def _analyze_fft_spectrum(self, image: np.ndarray) -> Tuple[List[float], float]:
        """FFT 기반 주파수 스펙트럼 분석"""
        if not CV2_AVAILABLE:
            return [0.5] * 64, 0.5

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)

        # 2D FFT
        f_transform = np.fft.fft2(gray)
        f_shift = np.fft.fftshift(f_transform)
        magnitude = np.log1p(np.abs(f_shift))

        h, w = magnitude.shape
        cy, cx = h // 2, w // 2

        features = []

        # 방사형 평균 스펙트럼 (64 bins)
        max_radius = min(cy, cx)
        radial_bins = 64
        radial_profile = np.zeros(radial_bins)
        radial_count = np.zeros(radial_bins)

        y_coords, x_coords = np.ogrid[:h, :w]
        distances = np.sqrt((y_coords - cy) ** 2 + (x_coords - cx) ** 2)

        for b in range(radial_bins):
            r_low = b * max_radius / radial_bins
            r_high = (b + 1) * max_radius / radial_bins
            mask = (distances >= r_low) & (distances < r_high)
            if mask.any():
                radial_profile[b] = float(np.mean(magnitude[mask]))
                radial_count[b] = float(mask.sum())

        # 정규화
        radial_profile = radial_profile / (radial_profile.max() + 1e-8)
        features.extend(radial_profile.tolist())

        # 이상 탐지: 1/f 법칙 편차
        # 자연 이미지는 ~1/f 스펙트럼, 조작/AF 이미지는 편차 발생
        freqs = np.arange(1, radial_bins + 1, dtype=np.float64)
        expected_1f = 1.0 / freqs
        expected_1f = expected_1f / (expected_1f.max() + 1e-8)

        deviation = np.mean(np.abs(radial_profile - expected_1f))
        anomaly = float(np.clip(deviation * 3.0, 0.0, 1.0))

        return features, anomaly

    def _analyze_dct_coefficients(self, image: np.ndarray) -> Tuple[List[float], float]:
        """DCT 계수 분석 (이중 양자화 / 주파수 세척 탐지)"""
        if not CV2_AVAILABLE:
            return [0.5] * 64, 0.5

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
        h, w = gray.shape
        features = []

        # 블록 DCT (8×8)
        block_size = 8
        dct_stats = []

        for y in range(0, h - block_size + 1, block_size):
            for x in range(0, w - block_size + 1, block_size):
                block = gray[y:y + block_size, x:x + block_size]

                if SCIPY_AVAILABLE:
                    dct_block = dctn(block, type=2, norm='ortho')
                else:
                    # 폴백: 수동 DCT 근사
                    dct_block = np.fft.fft2(block).real

                dct_stats.append(dct_block.flatten())

        if dct_stats:
            dct_matrix = np.array(dct_stats)

            # 계수별 통계 (64 DCT 계수)
            for i in range(min(64, dct_matrix.shape[1])):
                coeff_col = dct_matrix[:, i]
                features.append(float(np.std(coeff_col)))

            # 패딩
            while len(features) < 64:
                features.append(0.0)

            # 이상 탐지: 계수 히스토그램의 비정상적 피크 (이중 양자화)
            low_freq_coeff = dct_matrix[:, 1:10]
            hist_vals, _ = np.histogram(low_freq_coeff.flatten(), bins=50)
            hist_norm = hist_vals / (hist_vals.sum() + 1e-8)

            # 엔트로피 기반 이상 점수
            entropy = -np.sum(hist_norm * np.log2(hist_norm + 1e-10))
            max_entropy = np.log2(50)
            anomaly = float(1.0 - entropy / max_entropy)
        else:
            features = [0.5] * 64
            anomaly = 0.5

        return features[:64], float(np.clip(anomaly, 0.0, 1.0))

    def _compute_spectral_flatness(self, image: np.ndarray) -> float:
        """
        스펙트럼 평탄도 (Spectral Flatness / Wiener Entropy).

        자연 이미지: 중간 평탄도
        GAN 생성 이미지: 특정 주파수 에너지 집중 → 낮은 평탄도
        Anti-Forensic: 인위적 평탄화 시도 → 비정상적 높은 평탄도
        """
        if not CV2_AVAILABLE:
            return 0.5

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
        f_transform = np.fft.fft2(gray)
        power_spectrum = np.abs(f_transform) ** 2 + 1e-10

        geometric_mean = np.exp(np.mean(np.log(power_spectrum)))
        arithmetic_mean = np.mean(power_spectrum)

        flatness = geometric_mean / (arithmetic_mean + 1e-10)
        return float(np.clip(flatness, 0.0, 1.0))

    def _analyze_frequency_bands(self, image: np.ndarray) -> List[float]:
        """주파수 대역별 에너지 분포"""
        if not CV2_AVAILABLE:
            return [0.5] * 16

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
        f_transform = np.fft.fft2(gray)
        f_shift = np.fft.fftshift(f_transform)
        magnitude = np.abs(f_shift)

        h, w = magnitude.shape
        cy, cx = h // 2, w // 2
        max_r = min(cy, cx)

        # 4개 대역 (저/중저/중고/고주파) × 4개 통계
        bands = [(0, 0.15), (0.15, 0.35), (0.35, 0.65), (0.65, 1.0)]
        features = []

        y_coords, x_coords = np.ogrid[:h, :w]
        distances = np.sqrt((y_coords - cy) ** 2 + (x_coords - cx) ** 2) / max_r

        for low, high in bands:
            mask = (distances >= low) & (distances < high)
            band_vals = magnitude[mask]
            if len(band_vals) > 0:
                features.extend([
                    float(np.mean(band_vals)),
                    float(np.std(band_vals)),
                    float(np.max(band_vals)),
                    float(np.sum(band_vals) / (magnitude.sum() + 1e-8)),
                ])
            else:
                features.extend([0.0, 0.0, 0.0, 0.0])

        return features[:16]


# ─────────────────────────────────────────────
# ADAG 공격 흔적 탐지기
# ─────────────────────────────────────────────
class ADAGAttackDetector:
    """
    ADAG (Adversarial Deepfake Attack Generator) 4모듈의
    회피 공격 흔적을 탐지하는 전문 탐지기.

    탐지 대상:
    - GAN Fingerprint Disruption: 주파수 마스킹 흔적
    - Temporal Manipulation: 시간축 보간 아티팩트
    - Biological Signal Injection: 합성 rPPG/눈깜빡임 패턴
    - Text Humanization: 텍스트 메타데이터 조작 흔적
    """

    # ADAG 공격별 탐지 가중치
    ATTACK_WEIGHTS: Dict[str, float] = {
        ADAGAttackType.GAN_FINGERPRINT_DISRUPTION.value: 0.35,
        ADAGAttackType.TEMPORAL_MANIPULATION.value: 0.25,
        ADAGAttackType.BIOLOGICAL_SIGNAL_INJECTION.value: 0.20,
        ADAGAttackType.TEXT_HUMANIZATION.value: 0.10,
        ADAGAttackType.UNKNOWN_ANTI_FORENSIC.value: 0.10,
    }

    def detect(self, image: np.ndarray,
               spatial_features: ChannelFeatures,
               frequency_features: ChannelFeatures) -> Dict[str, float]:
        """
        ADAG 공격 유형별 탐지 점수 계산.

        Args:
            image: 입력 이미지
            spatial_features: 공간 채널 특징
            frequency_features: 주파수 채널 특징

        Returns:
            공격 유형별 탐지 점수 {attack_type: score}
        """
        scores = {}

        # 1. GAN Fingerprint Disruption 탐지
        scores[ADAGAttackType.GAN_FINGERPRINT_DISRUPTION.value] = \
            self._detect_fingerprint_disruption(frequency_features)

        # 2. Temporal Manipulation 탐지 (단일 프레임 기반 간접 탐지)
        scores[ADAGAttackType.TEMPORAL_MANIPULATION.value] = \
            self._detect_temporal_manipulation_traces(spatial_features)

        # 3. Biological Signal Injection 탐지
        scores[ADAGAttackType.BIOLOGICAL_SIGNAL_INJECTION.value] = \
            self._detect_bio_signal_injection(image)

        # 4. Text Humanization (이미지 메타데이터 기반)
        scores[ADAGAttackType.TEXT_HUMANIZATION.value] = 0.1  # 이미지 단독으로는 제한적

        # 5. 기타 Anti-Forensic
        scores[ADAGAttackType.UNKNOWN_ANTI_FORENSIC.value] = \
            self._detect_generic_anti_forensic(spatial_features, frequency_features)

        return scores

    def _detect_fingerprint_disruption(self, freq_features: ChannelFeatures) -> float:
        """
        GAN 핑거프린트 세척 흔적 탐지.
        주파수 영역에서 비자연적 평활화/마스킹 패턴 검출.
        """
        if freq_features.feature_vector is None:
            return 0.3

        fv = freq_features.feature_vector

        # 주파수 특징의 고주파 대역 에너지 급감 패턴
        high_freq_idx = len(fv) * 3 // 4
        if high_freq_idx < len(fv):
            high_freq_energy = float(np.mean(np.abs(fv[high_freq_idx:])))
            low_freq_energy = float(np.mean(np.abs(fv[:len(fv) // 4]))) + 1e-8

            # 고주파 대비 저주파 비율이 비정상적으로 낮으면 세척 의심
            ratio = high_freq_energy / low_freq_energy
            if ratio < 0.1:
                return float(np.clip(1.0 - ratio * 5.0, 0.0, 1.0))

        return float(np.clip(freq_features.anomaly_score * 0.8, 0.0, 1.0))

    def _detect_temporal_manipulation_traces(self, spatial_features: ChannelFeatures) -> float:
        """시간 조작의 공간 흔적 탐지 (보간 아티팩트 등)"""
        if spatial_features.feature_vector is None:
            return 0.2

        # 공간 특징의 주기적 패턴 (보간 격자) 탐지
        fv = spatial_features.feature_vector
        autocorr = np.correlate(fv[:32], fv[:32], mode='full')
        autocorr = autocorr / (autocorr.max() + 1e-8)

        # 주기적 피크 검출
        peaks = []
        for i in range(2, len(autocorr) - 1):
            if autocorr[i] > autocorr[i - 1] and autocorr[i] > autocorr[i + 1]:
                if autocorr[i] > 0.3:
                    peaks.append(i)

        # 주기적 피크가 많으면 보간 의심
        if len(peaks) > 3:
            return float(np.clip(len(peaks) / 10.0, 0.0, 1.0))

        return 0.15

    def _detect_bio_signal_injection(self, image: np.ndarray) -> float:
        """
        합성 생체 신호(rPPG/눈깜빡임) 주입 흔적 탐지.
        단일 프레임에서는 피부 색상 분포의 비자연적 패턴으로 간접 탐지.
        """
        if not CV2_AVAILABLE:
            return 0.2

        # 피부 영역의 색상 분포 분석
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # 피부색 범위 마스크
        lower_skin = np.array([0, 20, 70])
        upper_skin = np.array([30, 255, 255])
        skin_mask = cv2.inRange(hsv, lower_skin, upper_skin)

        skin_pixels = hsv[skin_mask > 0]
        if len(skin_pixels) < 100:
            return 0.1

        # 피부 색상의 채도(S) 분포 분석
        saturation = skin_pixels[:, 1].astype(np.float64)
        sat_std = float(np.std(saturation))
        sat_skew = float(scipy_stats.skew(saturation)) if SCIPY_AVAILABLE else 0.0

        # 합성 rPPG 주입은 채도 분포를 비자연적으로 균일화시킴
        # 자연 피부: std ≈ 30~50, 합성: std < 20
        if sat_std < 15:
            return float(np.clip(1.0 - sat_std / 20.0, 0.0, 0.8))

        return 0.1

    def _detect_generic_anti_forensic(self, spatial: ChannelFeatures,
                                      frequency: ChannelFeatures) -> float:
        """범용 Anti-Forensic 탐지 (공간+주파수 채널 조합)"""
        spatial_score = spatial.anomaly_score if spatial else 0.3
        freq_score = frequency.anomaly_score if frequency else 0.3

        # 두 채널의 이상 점수가 모두 높으면 AF 가능성 증가
        combined = 0.5 * spatial_score + 0.5 * freq_score

        # 두 채널의 점수 차이가 극단적이면 의심 (한쪽만 조작된 경우)
        discrepancy = abs(spatial_score - freq_score)
        if discrepancy > 0.4:
            combined = max(combined, discrepancy * 0.8)

        return float(np.clip(combined, 0.0, 1.0))


# ─────────────────────────────────────────────
# 적대적 샘플 DB 관리자
# ─────────────────────────────────────────────
class AdversarialSampleDB:
    """
    ADAG 4모듈 출력을 Anti-Forensic 학습 데이터로 관리.

    기능:
    - ADAG 출력 샘플 등록
    - 학습 데이터셋 생성
    - 샘플 통계 조회
    """

    def __init__(self, max_samples: int = 10000):
        self.max_samples = max_samples
        self._samples: List[Dict[str, Any]] = []
        self._class_counts = {c.value: 0 for c in ClassLabel}
        logger.debug(f"AdversarialSampleDB initialized (max={max_samples})")

    def register_sample(self, feature_vector: np.ndarray,
                        label: ClassLabel,
                        attack_type: Optional[ADAGAttackType] = None,
                        metadata: Optional[Dict] = None) -> bool:
        """새 샘플 등록"""
        if len(self._samples) >= self.max_samples:
            # 가장 오래된 샘플 제거 (FIFO)
            removed = self._samples.pop(0)
            self._class_counts[removed["label"]] -= 1
            logger.debug("Sample DB full, removed oldest sample")

        sample = {
            "features": feature_vector.copy(),
            "label": label.value,
            "attack_type": attack_type.value if attack_type else None,
            "metadata": metadata or {},
            "timestamp": time.time(),
        }
        self._samples.append(sample)
        self._class_counts[label.value] = self._class_counts.get(label.value, 0) + 1

        return True

    def get_statistics(self) -> Dict[str, Any]:
        """샘플 DB 통계"""
        return {
            "total_samples": len(self._samples),
            "max_samples": self.max_samples,
            "class_distribution": dict(self._class_counts),
            "attack_type_counts": self._count_attack_types(),
        }

    def _count_attack_types(self) -> Dict[str, int]:
        """공격 유형별 샘플 수"""
        counts: Dict[str, int] = {}
        for s in self._samples:
            at = s.get("attack_type", "none") or "none"
            counts[at] = counts.get(at, 0) + 1
        return counts

    def get_training_data(self, balanced: bool = True) -> Tuple[np.ndarray, np.ndarray]:
        """
        학습용 데이터셋 생성.

        Args:
            balanced: 클래스 균형 맞춤 여부

        Returns:
            (features_array, labels_array)
        """
        if not self._samples:
            return np.array([]), np.array([])

        if balanced:
            min_count = min(
                c for c in self._class_counts.values() if c > 0
            ) if any(c > 0 for c in self._class_counts.values()) else 0

            if min_count == 0:
                return np.array([]), np.array([])

            balanced_samples = []
            class_samples: Dict[int, List] = {0: [], 1: [], 2: []}
            for s in self._samples:
                class_samples[s["label"]].append(s)

            rng = np.random.default_rng(42)
            for cls_list in class_samples.values():
                if len(cls_list) >= min_count:
                    indices = rng.choice(len(cls_list), min_count, replace=False)
                    balanced_samples.extend([cls_list[i] for i in indices])

            samples_to_use = balanced_samples
        else:
            samples_to_use = self._samples

        features = np.array([s["features"] for s in samples_to_use])
        labels = np.array([s["label"] for s in samples_to_use])

        return features, labels


# ─────────────────────────────────────────────
# 메인 3-Class 분류기
# ─────────────────────────────────────────────
class ThreeClassClassifier:
    """
    Real / Fake / Anti-Forensic 3-Class 분류기.

    기존 2-class (Real/Fake) 탐지를 확장하여
    적대적 회피 공격(Anti-Forensic)을 별도 클래스로 탐지합니다.

    사용 예시::

        classifier = ThreeClassClassifier(device="cuda")
        result = await classifier.analyze(image)
        # result = {'score': 0.85, 'verdict': 'ANTI_FORENSIC', ...}
    """

    def __init__(self, device: str = "auto",
                 enable_adag_detection: bool = True,
                 enable_sample_db: bool = True):
        """
        Args:
            device: 'cuda', 'cpu', or 'auto'
            enable_adag_detection: ADAG 공격 탐지 활성화
            enable_sample_db: 적대적 샘플 DB 활성화
        """
        # 디바이스 자동 감지
        if device == "auto":
            if TORCH_AVAILABLE and torch.cuda.is_available():
                self.device = "cuda"
            else:
                self.device = "cpu"
        else:
            self.device = device

        self.enable_adag_detection = enable_adag_detection

        # 채널별 특징 추출기
        self.identity_extractor = IdentityChannelExtractor()
        self.spatial_extractor = SpatialChannelExtractor()
        self.frequency_extractor = FrequencyChannelExtractor()

        # ADAG 탐지기
        self.adag_detector = ADAGAttackDetector() if enable_adag_detection else None

        # 샘플 DB
        self.sample_db = AdversarialSampleDB() if enable_sample_db else None

        # 분류 모델 (실 배포 시 학습된 모델 로딩)
        # G-4 fix: a randomly-initialized MLP must NOT be used as the primary
        # classifier. _model_trained is True only when real weights load.
        self._classifier_model = None
        self._model_trained = False
        if TORCH_AVAILABLE:
            self._build_classifier()

        logger.info(
            f"ThreeClassClassifier initialized "
            f"(device={self.device}, adag={enable_adag_detection}, "
            f"sample_db={enable_sample_db})"
        )

    def _build_classifier(self):
        """3-Class 분류 MLP 모델 구축"""
        try:
            # ID(512) + Spatial(256) + Frequency(256) = 1024 dim 입력
            self._classifier_model = nn.Sequential(
                nn.Linear(1024, 512),
                nn.BatchNorm1d(512),
                nn.ReLU(inplace=True),
                nn.Dropout(0.3),
                nn.Linear(512, 256),
                nn.BatchNorm1d(256),
                nn.ReLU(inplace=True),
                nn.Dropout(0.2),
                nn.Linear(256, 3),  # 3 classes
            )
            self._classifier_model.eval()
            # Attempt to load trained weights; only then is the NN trustworthy.
            import os as _os
            ckpt = _os.getenv("THREECLASS_CKPT", "models/three_class_classifier.pt")
            if _os.path.exists(ckpt):
                try:
                    self._classifier_model.load_state_dict(torch.load(ckpt, map_location=self.device))
                    self._model_trained = True
                    logger.info(f"3-Class classifier weights loaded from {ckpt}")
                except Exception as e:
                    logger.warning(f"3-Class checkpoint load failed ({e}) — using heuristic classifier")
            else:
                logger.info("3-Class classifier has no trained checkpoint — using heuristic classifier (NN disabled)")
        except Exception as e:
            logger.warning(f"Failed to build classifier model: {e}")
            self._classifier_model = None

    def _classify_with_model(self, combined_features: np.ndarray) -> Dict[str, float]:
        """모델 기반 3-class 분류"""
        try:
            input_tensor = torch.from_numpy(
                combined_features.astype(np.float32)
            ).unsqueeze(0)

            with torch.no_grad():
                logits = self._classifier_model(input_tensor)
                probs = F.softmax(logits, dim=-1).numpy().flatten()

            return {
                "REAL": float(probs[0]),
                "FAKE": float(probs[1]),
                "ANTI_FORENSIC": float(probs[2]),
            }
        except Exception as e:
            logger.warning(f"Model classification failed: {e}")
            return None

    def _classify_heuristic(self, identity_features: ChannelFeatures,
                            spatial_features: ChannelFeatures,
                            frequency_features: ChannelFeatures,
                            adag_scores: Optional[Dict[str, float]]) -> Dict[str, float]:
        """
        휴리스틱 기반 3-class 분류 (모델 미사용 시 폴백).

        각 채널의 이상 점수와 ADAG 탐지 점수를 결합하여 분류.
        """
        id_anomaly = identity_features.anomaly_score if identity_features else 0.3
        sp_anomaly = spatial_features.anomaly_score if spatial_features else 0.3
        fr_anomaly = frequency_features.anomaly_score if frequency_features else 0.3

        # 기본 Fake 점수: 채널 이상도 가중 평균
        fake_base = 0.35 * id_anomaly + 0.30 * sp_anomaly + 0.35 * fr_anomaly

        # Anti-Forensic 점수
        af_score = 0.0
        if adag_scores:
            weighted_af = sum(
                score * ADAGAttackDetector.ATTACK_WEIGHTS.get(attack, 0.1)
                for attack, score in adag_scores.items()
            )
            af_score = float(np.clip(weighted_af, 0.0, 1.0))

        # 점수 분배
        total = fake_base + af_score + 0.1  # 0.1은 Real 기본 점수
        real_prob = max(0.05, 1.0 - fake_base - af_score * 0.5)
        fake_prob = max(0.05, fake_base * (1.0 - af_score * 0.3))
        af_prob = max(0.05, af_score * 0.8)

        # 정규화
        total = real_prob + fake_prob + af_prob
        return {
            "REAL": float(real_prob / total),
            "FAKE": float(fake_prob / total),
            "ANTI_FORENSIC": float(af_prob / total),
        }

    async def analyze(self, image: np.ndarray,
                      options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        3-Class 분류 분석 수행.

        Args:
            image: BGR 이미지 (H, W, 3) uint8
            options: 분석 옵션
                - face_regions: 얼굴 영역 목록
                - register_sample: 결과를 샘플 DB에 등록할지 여부

        Returns:
            표준 결과 딕셔너리 (score, verdict, confidence, detector)
        """
        start = time.time()
        options = options or {}

        face_regions = options.get("face_regions", None)

        logger.debug(f"Starting 3-class analysis: image_shape={image.shape}")

        # 1. 3채널 특징 추출 (병렬)
        id_task = asyncio.to_thread(
            self.identity_extractor.extract, image, face_regions
        )
        sp_task = asyncio.to_thread(
            self.spatial_extractor.extract, image
        )
        fr_task = asyncio.to_thread(
            self.frequency_extractor.extract, image
        )

        id_features, sp_features, (freq_features, freq_details) = await asyncio.gather(
            id_task, sp_task, fr_task
        )

        # 2. ADAG 공격 탐지
        adag_scores = None
        if self.adag_detector:
            adag_scores = await asyncio.to_thread(
                self.adag_detector.detect, image, sp_features, freq_features
            )

        # 3. 분류
        # 특징 벡터 결합
        combined = np.concatenate([
            id_features.feature_vector if id_features.feature_vector is not None
            else np.zeros(512, dtype=np.float32),
            sp_features.feature_vector if sp_features.feature_vector is not None
            else np.zeros(256, dtype=np.float32),
            freq_features.feature_vector if freq_features.feature_vector is not None
            else np.zeros(256, dtype=np.float32),
        ])

        # 모델 분류 시도 → 실패 시 휴리스틱 폴백
        # G-4: only trust the NN when real weights were loaded; otherwise the
        # hand-tuned heuristic is the primary (and only honest) classifier.
        class_probs = None
        if self._classifier_model is not None and self._model_trained:
            class_probs = self._classify_with_model(combined)

        if class_probs is None:
            class_probs = self._classify_heuristic(
                id_features, sp_features, freq_features, adag_scores
            )

        # 4. 최종 판정
        predicted_class = max(class_probs, key=class_probs.get)
        confidence = class_probs[predicted_class]

        # Anti-Forensic 세부 분석
        af_detected = class_probs.get("ANTI_FORENSIC", 0) > 0.35
        af_type = "none"
        if af_detected and adag_scores:
            af_type = max(adag_scores, key=adag_scores.get)

        # fake_probability는 FAKE + ANTI_FORENSIC 확률 합산 (둘 다 비정상)
        fake_probability = class_probs.get("FAKE", 0) + class_probs.get("ANTI_FORENSIC", 0)

        # 5. 샘플 DB 등록 (옵션)
        if self.sample_db and options.get("register_sample", False):
            label = ClassLabel[predicted_class] if predicted_class in CLASS_NAMES.values() \
                else ClassLabel.REAL
            attack = ADAGAttackType(af_type) if af_type != "none" else None
            self.sample_db.register_sample(combined, label, attack)

        elapsed = (time.time() - start) * 1000

        # Verdict 매핑
        if predicted_class == "REAL":
            verdict = "REAL"
        elif predicted_class == "ANTI_FORENSIC":
            verdict = "ANTI_FORENSIC"
        else:
            verdict = "FAKE"

        result = ThreeClassResult(
            predicted_class=predicted_class,
            class_probabilities=class_probs,
            confidence=confidence,
            anti_forensic_detected=af_detected,
            anti_forensic_type=af_type,
            anti_forensic_score=class_probs.get("ANTI_FORENSIC", 0),
            adag_attack_indicators=adag_scores or {},
            identity_features=id_features,
            spatial_features=sp_features,
            frequency_features=freq_features,
            dct_anomaly_score=freq_details.get("dct_anomaly", 0),
            fft_anomaly_score=freq_details.get("fft_anomaly", 0),
            spectral_flatness=freq_details.get("spectral_flatness", 0),
            fake_probability=fake_probability,
            processing_time_ms=elapsed,
        )

        logger.info(
            f"3-class analysis complete: verdict={verdict}, "
            f"probs={class_probs}, af_detected={af_detected}, "
            f"time={elapsed:.0f}ms"
        )

        return {
            "score": float(fake_probability),
            "verdict": verdict,
            "confidence": float(confidence),
            "fake_probability": float(fake_probability),
            "class_probabilities": class_probs,
            "anti_forensic_detected": af_detected,
            "anti_forensic_type": af_type,
            "anti_forensic_score": float(class_probs.get("ANTI_FORENSIC", 0)),
            "adag_attack_indicators": adag_scores or {},
            "channel_anomalies": {
                "identity": id_features.anomaly_score,
                "spatial": sp_features.anomaly_score,
                "frequency": freq_features.anomaly_score,
            },
            "dct_anomaly_score": freq_details.get("dct_anomaly", 0),
            "fft_anomaly_score": freq_details.get("fft_anomaly", 0),
            "spectral_flatness": freq_details.get("spectral_flatness", 0),
            "sample_db_stats": self.sample_db.get_statistics() if self.sample_db else None,
            "processing_time_ms": elapsed,
            "detector": "three_class_classifier_v1",
        }


# ─────────────────────────────────────────────
# 팩토리 함수
# ─────────────────────────────────────────────
async def create_three_class_classifier(
    device: str = "auto",
    enable_adag_detection: bool = True,
    enable_sample_db: bool = True,
) -> ThreeClassClassifier:
    """
    ThreeClassClassifier 팩토리 함수.

    Args:
        device: 'cuda', 'cpu', or 'auto'
        enable_adag_detection: ADAG 공격 탐지 활성화
        enable_sample_db: 적대적 샘플 DB 활성화

    Returns:
        초기화된 ThreeClassClassifier 인스턴스
    """
    classifier = ThreeClassClassifier(
        device=device,
        enable_adag_detection=enable_adag_detection,
        enable_sample_db=enable_sample_db,
    )
    logger.info(
        f"ThreeClassClassifier created "
        f"(device={classifier.device}, adag={enable_adag_detection}, "
        f"sample_db={enable_sample_db})"
    )
    return classifier
