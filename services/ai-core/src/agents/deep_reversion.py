"""
TruthLens Rev 3.0 Phase 5 - Deep Reversion (딥페이크 역추적)
============================================================

딥페이크 이미지로부터 원본 얼굴을 복원하고,
소스 인물의 정체성을 추정하는 역추적 시스템.

핵심 기술:
  1. UNet 기반 역추적 (DeepReversion Network)
     - 딥페이크 얼굴 → 원본 얼굴 복원 시도
     - Face Swap 역변환 학습 (Inverse Mapping)
     - 다중 스케일 스킵 연결을 통한 디테일 복원
  2. PSNR / SSIM 평가
     - 복원 품질의 정량적 평가
     - 복원 신뢰도 자동 산출
     - Ground Truth 없이도 자기 일관성 기반 평가 가능
  3. 소스 ID 추정
     - 원본 인물의 특징 벡터 추출
     - 익명화 옵션: 원본 ID 해시만 저장 (프라이버시 보호)
     - 특징 벡터 간 유사도 기반 동일 소스 클러스터링
  4. 법적/윤리적 가드레일
     - 프라이버시 보호 모드: 원본 ID 해시만 저장, 얼굴 이미지 미저장
     - 감사 로그 기록 (한국 AI기본법 제15조 준수)
     - 복원 이미지 접근 권한 관리
     - 자동 익명화 처리 옵션

Dependencies:
    pip install torch torchvision numpy opencv-python scipy

Author: TruthLens Rev3 Defense Team
Version: 1.0.0
Date: 2026-03-19
"""

import asyncio
import time
import hashlib
import uuid
from pathlib import Path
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
    logger.warning("PyTorch not available - DeepReversion will use fallback mode")

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV not available - image processing limited")

try:
    from scipy.ndimage import gaussian_filter
    from scipy import stats as scipy_stats
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("SciPy not available - advanced metrics limited")

try:
    import torchvision.transforms as T
    TORCHVISION_AVAILABLE = True
except ImportError:
    TORCHVISION_AVAILABLE = False


# ─────────────────────────────────────────────
# 프라이버시 모드 정의
# ─────────────────────────────────────────────
class PrivacyMode(Enum):
    """프라이버시 보호 레벨"""
    FULL_ACCESS = "full_access"          # 복원 이미지 + ID 벡터 전체 접근
    HASH_ONLY = "hash_only"              # ID 해시만 저장, 복원 이미지 즉시 삭제
    ANONYMIZED = "anonymized"            # 복원 이미지 자동 익명화(블러) 후 저장
    AUDIT_ONLY = "audit_only"            # 감사 로그만 기록, 데이터 미저장


class ReversionQuality(Enum):
    """복원 품질 등급"""
    EXCELLENT = "excellent"   # PSNR ≥ 35, SSIM ≥ 0.95
    GOOD = "good"             # PSNR ≥ 28, SSIM ≥ 0.85
    MODERATE = "moderate"     # PSNR ≥ 22, SSIM ≥ 0.70
    POOR = "poor"             # 그 외
    FAILED = "failed"         # 복원 실패


# ─────────────────────────────────────────────
# 결과 데이터클래스
# ─────────────────────────────────────────────
@dataclass
class QualityMetrics:
    """복원 품질 메트릭"""
    psnr: float = 0.0                      # Peak Signal-to-Noise Ratio
    ssim: float = 0.0                      # Structural Similarity Index
    self_consistency: float = 0.0          # 자기 일관성 (2회 복원 비교)
    feature_distance: float = 0.0          # 원본-복원 특징 거리
    quality_grade: str = "unknown"
    is_reliable: bool = False              # 복원 결과 신뢰 가능 여부


@dataclass
class SourceIdentity:
    """소스 인물 ID 추정 결과"""
    identity_hash: str = ""                # SHA-256 해시 (프라이버시 보호)
    feature_vector: Optional[np.ndarray] = None  # ID 임베딩 (privacy mode에 따라 None)
    embedding_dim: int = 512
    confidence: float = 0.0
    # 클러스터링
    cluster_id: Optional[str] = None       # 동일 소스 클러스터 ID
    cluster_similarity: float = 0.0
    # 프라이버시
    anonymized: bool = False
    privacy_mode: str = "hash_only"


@dataclass
class AuditRecord:
    """감사 로그 기록 (AI기본법 제15조 준수)"""
    record_id: str = ""
    timestamp: float = 0.0
    action: str = "deep_reversion"
    input_hash: str = ""                   # 입력 이미지 해시
    output_hash: str = ""                  # 복원 이미지 해시
    identity_hash: str = ""                # 소스 ID 해시
    privacy_mode: str = "hash_only"
    quality_grade: str = "unknown"
    processing_time_ms: float = 0.0
    operator_id: str = "system"            # 작업자 ID
    legal_basis: str = "AI기본법_제15조"
    # 해시 체인 (감사 무결성)
    previous_hash: str = ""
    record_hash: str = ""


@dataclass
class DeepReversionResult:
    """딥페이크 역추적 전체 결과"""
    success: bool = False
    # 복원 이미지 (프라이버시 모드에 따라 None/블러 처리)
    reverted_image: Optional[np.ndarray] = None
    reverted_face: Optional[np.ndarray] = None
    # 품질 메트릭
    quality: Optional[QualityMetrics] = None
    # 소스 ID
    source_identity: Optional[SourceIdentity] = None
    # 감사 기록
    audit: Optional[AuditRecord] = None
    # 메타
    face_regions_found: int = 0
    faces_processed: int = 0
    privacy_mode: str = "hash_only"
    processing_time_ms: float = 0.0
    method_used: str = "deep_reversion_v1"


# ─────────────────────────────────────────────
# 복원 품질 평가기
# ─────────────────────────────────────────────
class ReversionQualityEvaluator:
    """복원 품질을 정량 평가하는 메트릭 모음"""

    @staticmethod
    def compute_psnr(original: np.ndarray, reconstructed: np.ndarray) -> float:
        """Peak Signal-to-Noise Ratio 계산"""
        mse = np.mean(
            (original.astype(np.float64) - reconstructed.astype(np.float64)) ** 2
        )
        if mse < 1e-10:
            return 100.0
        return float(10.0 * np.log10(255.0 ** 2 / mse))

    @staticmethod
    def compute_ssim(original: np.ndarray, reconstructed: np.ndarray) -> float:
        """Structural Similarity Index 계산"""
        if not CV2_AVAILABLE:
            mse = np.mean(
                (original.astype(np.float64) - reconstructed.astype(np.float64)) ** 2
            )
            return float(max(0.0, 1.0 - mse / 10000.0))

        c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2

        orig = original.astype(np.float64)
        recon = reconstructed.astype(np.float64)

        mu1 = cv2.GaussianBlur(orig, (11, 11), 1.5)
        mu2 = cv2.GaussianBlur(recon, (11, 11), 1.5)

        sigma1_sq = cv2.GaussianBlur(orig ** 2, (11, 11), 1.5) - mu1 ** 2
        sigma2_sq = cv2.GaussianBlur(recon ** 2, (11, 11), 1.5) - mu2 ** 2
        sigma12 = cv2.GaussianBlur(orig * recon, (11, 11), 1.5) - mu1 * mu2

        ssim_map = ((2 * mu1 * mu2 + c1) * (2 * sigma12 + c2)) / \
                   ((mu1 ** 2 + mu2 ** 2 + c1) * (sigma1_sq + sigma2_sq + c2))

        return float(np.mean(ssim_map))

    @staticmethod
    def compute_self_consistency(model_fn, image: np.ndarray) -> float:
        """
        자기 일관성 평가: 동일 입력을 2회 복원하여 결과 일관성 측정.
        Ground Truth 없이도 복원 안정성을 평가할 수 있음.
        """
        try:
            result1 = model_fn(image)
            result2 = model_fn(image)

            if result1 is None or result2 is None:
                return 0.0

            mse = np.mean((result1.astype(np.float64) - result2.astype(np.float64)) ** 2)
            consistency = max(0.0, 1.0 - mse / 1000.0)
            return float(consistency)
        except Exception as e:
            logger.warning(f"Self-consistency check failed: {e}")
            return 0.0

    @classmethod
    def evaluate(cls, original: Optional[np.ndarray],
                 reconstructed: np.ndarray,
                 feature_distance: float = 0.0) -> QualityMetrics:
        """
        종합 품질 평가.

        Args:
            original: 원본 이미지 (Ground Truth, 없을 수 있음)
            reconstructed: 복원 이미지
            feature_distance: 특징 벡터 거리

        Returns:
            QualityMetrics
        """
        if original is not None:
            psnr = cls.compute_psnr(original, reconstructed)
            ssim = cls.compute_ssim(original, reconstructed)
        else:
            # Ground Truth 없이 자체 평가
            psnr = 0.0
            ssim = 0.0

        # 품질 등급 판정
        if psnr >= 35 and ssim >= 0.95:
            grade = ReversionQuality.EXCELLENT.value
            reliable = True
        elif psnr >= 28 and ssim >= 0.85:
            grade = ReversionQuality.GOOD.value
            reliable = True
        elif psnr >= 22 and ssim >= 0.70:
            grade = ReversionQuality.MODERATE.value
            reliable = True
        elif psnr > 0:
            grade = ReversionQuality.POOR.value
            reliable = False
        else:
            # GT 없는 경우 feature distance 기반 판정
            if feature_distance < 0.3:
                grade = ReversionQuality.GOOD.value
                reliable = True
            elif feature_distance < 0.6:
                grade = ReversionQuality.MODERATE.value
                reliable = True
            else:
                grade = ReversionQuality.POOR.value
                reliable = False

        return QualityMetrics(
            psnr=psnr,
            ssim=ssim,
            self_consistency=0.0,  # 별도 계산 필요
            feature_distance=feature_distance,
            quality_grade=grade,
            is_reliable=reliable,
        )


# ─────────────────────────────────────────────
# UNet 기반 역추적 네트워크
# ─────────────────────────────────────────────
class UNetConvBlock(nn.Module):
    """UNet 컨볼루션 블록 (Conv → BN → ReLU × 2)"""

    def __init__(self, in_ch: int, out_ch: int):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class UNetEncoder(nn.Module):
    """UNet 인코더 (다운샘플링 경로)"""

    def __init__(self, in_channels: int = 3, features: List[int] = None):
        super().__init__()
        if features is None:
            features = [64, 128, 256, 512]

        self.encoders = nn.ModuleList()
        self.pools = nn.ModuleList()

        prev_ch = in_channels
        for f in features:
            self.encoders.append(UNetConvBlock(prev_ch, f))
            self.pools.append(nn.MaxPool2d(2))
            prev_ch = f

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor]]:
        skip_connections = []
        for encoder, pool in zip(self.encoders, self.pools):
            x = encoder(x)
            skip_connections.append(x)
            x = pool(x)
        return x, skip_connections


class UNetDecoder(nn.Module):
    """UNet 디코더 (업샘플링 경로 + 스킵 연결)"""

    def __init__(self, features: List[int] = None):
        super().__init__()
        if features is None:
            features = [512, 256, 128, 64]

        self.upconvs = nn.ModuleList()
        self.decoders = nn.ModuleList()

        for i in range(len(features) - 1):
            self.upconvs.append(
                nn.ConvTranspose2d(features[i], features[i + 1], 2, stride=2)
            )
            # 스킵 연결로 채널 2배
            self.decoders.append(
                UNetConvBlock(features[i + 1] * 2, features[i + 1])
            )

    def forward(self, x: torch.Tensor,
                skip_connections: List[torch.Tensor]) -> torch.Tensor:
        for i, (upconv, decoder) in enumerate(zip(self.upconvs, self.decoders)):
            x = upconv(x)
            skip = skip_connections[-(i + 1)]

            # 크기 불일치 처리
            if x.shape != skip.shape:
                x = F.interpolate(x, size=skip.shape[2:], mode='bilinear',
                                  align_corners=False)

            x = torch.cat([skip, x], dim=1)
            x = decoder(x)

        return x


class DeepReversionUNet(nn.Module):
    """
    딥페이크 역추적 UNet.

    Face Swap의 역변환을 학습하여 딥페이크 얼굴에서
    원본 얼굴의 구조/특징을 복원합니다.

    아키텍처:
    - Encoder: 4-level 다운샘플링 (3→64→128→256→512)
    - Bottleneck: 512→1024→512
    - Decoder: 4-level 업샘플링 + 스킵 연결
    - Output: 3채널 RGB 복원 이미지
    """

    def __init__(self, in_channels: int = 3, out_channels: int = 3,
                 features: Optional[List[int]] = None):
        super().__init__()
        if features is None:
            features = [64, 128, 256, 512]

        self.encoder = UNetEncoder(in_channels, features)

        # Bottleneck
        self.bottleneck = UNetConvBlock(features[-1], features[-1] * 2)
        self.bottleneck_up = nn.ConvTranspose2d(
            features[-1] * 2, features[-1], 2, stride=2
        )

        # Decoder
        self.decoder = UNetDecoder(features)

        # Final output
        self.final_conv = nn.Sequential(
            nn.Conv2d(features[0], features[0], 3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(features[0], out_channels, 1),
            nn.Sigmoid(),  # 출력을 0~1 범위로
        )

        # Residual learning: 입력과 출력의 차이만 학습
        self.use_residual = True

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        순전파.

        Args:
            x: 딥페이크 얼굴 이미지 (B, 3, H, W), 0~1 범위

        Returns:
            복원된 얼굴 이미지 (B, 3, H, W), 0~1 범위
        """
        # 인코더
        bottleneck_input, skip_connections = self.encoder(x)

        # 병목
        bottleneck = self.bottleneck(bottleneck_input)
        bottleneck = self.bottleneck_up(bottleneck)

        # 크기 일치
        if bottleneck.shape != skip_connections[-1].shape:
            bottleneck = F.interpolate(
                bottleneck, size=skip_connections[-1].shape[2:],
                mode='bilinear', align_corners=False
            )

        # 디코더
        decoded = self.decoder(
            torch.cat([skip_connections[-1], bottleneck], dim=1)
            if bottleneck.shape[1] + skip_connections[-1].shape[1] == skip_connections[-1].shape[1] * 2
            else bottleneck,
            skip_connections[:-1]
        )

        # 최종 출력
        output = self.final_conv(decoded)

        # 잔차 학습: 원본과의 차이를 학습
        if self.use_residual:
            # 크기 맞춤
            if output.shape != x.shape:
                output = F.interpolate(output, size=x.shape[2:],
                                       mode='bilinear', align_corners=False)
            output = torch.clamp(x + (output - 0.5) * 2.0, 0.0, 1.0)

        return output


# ─────────────────────────────────────────────
# 소스 ID 추정기
# ─────────────────────────────────────────────
class SourceIdentityEstimator:
    """
    복원된 얼굴에서 원본 인물의 ID 특징을 추출하고,
    프라이버시 보호 모드에 따라 처리합니다.
    """

    def __init__(self, embedding_dim: int = 512,
                 privacy_mode: PrivacyMode = PrivacyMode.HASH_ONLY):
        self.embedding_dim = embedding_dim
        self.privacy_mode = privacy_mode
        self._model = None

        if TORCH_AVAILABLE:
            self._build_model()

        # ID 클러스터 저장소 (동일 소스 추적용)
        self._identity_clusters: Dict[str, List[np.ndarray]] = {}

        logger.debug(
            f"SourceIdentityEstimator initialized "
            f"(dim={embedding_dim}, privacy={privacy_mode.value})"
        )

    def _build_model(self):
        """ID 임베딩 모델 (실 배포 시 ArcFace/AdaFace 교체)"""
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
                nn.Conv2d(256, 512, 3, stride=2, padding=1),
                nn.BatchNorm2d(512),
                nn.ReLU(inplace=True),
                nn.AdaptiveAvgPool2d((1, 1)),
                nn.Flatten(),
                nn.Linear(512, self.embedding_dim),
            )
            self._model.eval()
        except Exception as e:
            logger.warning(f"Failed to build ID model: {e}")
            self._model = None

    def extract_identity(self, face_image: np.ndarray) -> SourceIdentity:
        """
        복원된 얼굴에서 소스 ID 추정.

        Args:
            face_image: 복원된 얼굴 BGR 이미지

        Returns:
            SourceIdentity
        """
        # 특징 벡터 추출
        feature_vector = self._extract_features(face_image)

        # ID 해시 생성 (항상 수행)
        identity_hash = self._compute_identity_hash(feature_vector)

        # 클러스터 매칭
        cluster_id, cluster_sim = self._match_cluster(feature_vector, identity_hash)

        # 프라이버시 모드 적용
        result = SourceIdentity(
            identity_hash=identity_hash,
            embedding_dim=self.embedding_dim,
            confidence=self._estimate_confidence(feature_vector),
            cluster_id=cluster_id,
            cluster_similarity=cluster_sim,
            privacy_mode=self.privacy_mode.value,
        )

        if self.privacy_mode == PrivacyMode.FULL_ACCESS:
            result.feature_vector = feature_vector
            result.anonymized = False
        elif self.privacy_mode == PrivacyMode.ANONYMIZED:
            result.feature_vector = feature_vector
            result.anonymized = True
        elif self.privacy_mode == PrivacyMode.HASH_ONLY:
            result.feature_vector = None  # 벡터 미저장
            result.anonymized = True
        else:  # AUDIT_ONLY
            result.feature_vector = None
            result.anonymized = True

        return result

    def _extract_features(self, face_image: np.ndarray) -> np.ndarray:
        """얼굴 특징 벡터 추출"""
        if self._model is not None and TORCH_AVAILABLE:
            return self._extract_with_model(face_image)
        return self._extract_fallback(face_image)

    def _extract_with_model(self, face_image: np.ndarray) -> np.ndarray:
        """PyTorch 모델 기반 특징 추출"""
        try:
            if CV2_AVAILABLE:
                resized = cv2.resize(face_image, (112, 112))
            else:
                resized = face_image[:112, :112] if face_image.shape[0] >= 112 else face_image

            img_tensor = torch.from_numpy(
                resized.transpose(2, 0, 1).astype(np.float32) / 255.0
            ).unsqueeze(0)

            with torch.no_grad():
                embedding = self._model(img_tensor).numpy().flatten()

            # L2 정규화
            norm = np.linalg.norm(embedding) + 1e-8
            return embedding / norm

        except Exception as e:
            logger.warning(f"Model-based extraction failed: {e}")
            return self._extract_fallback(face_image)

    def _extract_fallback(self, face_image: np.ndarray) -> np.ndarray:
        """폴백: 히스토그램 + 구조적 특징"""
        features = []

        if CV2_AVAILABLE:
            # 색상 히스토그램
            for ch in range(3):
                hist = cv2.calcHist([face_image], [ch], None, [64], [0, 256]).flatten()
                hist = hist / (hist.sum() + 1e-8)
                features.extend(hist.tolist())

            # LBP-like 텍스처 특징
            gray = cv2.cvtColor(face_image, cv2.COLOR_BGR2GRAY)
            resized = cv2.resize(gray, (64, 64))
            sobel_x = cv2.Sobel(resized, cv2.CV_64F, 1, 0, ksize=3)
            sobel_y = cv2.Sobel(resized, cv2.CV_64F, 0, 1, ksize=3)
            gradient_mag = np.sqrt(sobel_x ** 2 + sobel_y ** 2)

            # 그래디언트 히스토그램
            grad_hist, _ = np.histogram(gradient_mag.flatten(), bins=64,
                                        range=(0, gradient_mag.max() + 1e-8))
            grad_hist = grad_hist / (grad_hist.sum() + 1e-8)
            features.extend(grad_hist.tolist())
        else:
            features = list(np.random.default_rng(42).standard_normal(self.embedding_dim))

        features = np.array(features, dtype=np.float32)
        if len(features) < self.embedding_dim:
            features = np.pad(features, (0, self.embedding_dim - len(features)))
        else:
            features = features[:self.embedding_dim]

        # L2 정규화
        norm = np.linalg.norm(features) + 1e-8
        return features / norm

    def _compute_identity_hash(self, feature_vector: np.ndarray) -> str:
        """
        특징 벡터에서 프라이버시 보호 ID 해시 생성.
        양자화 후 해싱하여 유사 벡터가 같은 해시를 갖도록 함.
        """
        # 양자화 (유사 벡터 → 동일 해시)
        quantized = np.round(feature_vector * 10).astype(np.int32)
        hash_input = quantized.tobytes()
        return hashlib.sha256(hash_input).hexdigest()

    def _match_cluster(self, feature_vector: np.ndarray,
                       identity_hash: str) -> Tuple[Optional[str], float]:
        """
        기존 클러스터와 매칭하여 동일 소스인지 확인.

        Returns:
            (cluster_id, similarity) — 매칭 없으면 새 클러스터 생성
        """
        best_cluster = None
        best_similarity = 0.0
        threshold = 0.75  # 코사인 유사도 임계값

        for cluster_id, vectors in self._identity_clusters.items():
            for vec in vectors:
                similarity = float(np.dot(feature_vector, vec))
                if similarity > best_similarity:
                    best_similarity = similarity
                    best_cluster = cluster_id

        if best_similarity >= threshold and best_cluster is not None:
            # 기존 클러스터에 추가
            self._identity_clusters[best_cluster].append(feature_vector.copy())
            return best_cluster, best_similarity
        else:
            # 새 클러스터 생성
            new_cluster_id = f"cluster_{uuid.uuid4().hex[:8]}"
            self._identity_clusters[new_cluster_id] = [feature_vector.copy()]
            return new_cluster_id, 1.0

    def _estimate_confidence(self, feature_vector: np.ndarray) -> float:
        """ID 추정 신뢰도 계산"""
        # 특징 벡터의 L2 norm과 엔트로피 기반
        l2_norm = float(np.linalg.norm(feature_vector))
        # 정규화된 벡터의 분산
        variance = float(np.var(feature_vector))

        # 높은 분산 = 풍부한 특징 = 높은 신뢰도
        confidence = np.clip(variance * 50, 0.0, 1.0)
        return float(confidence)

    def get_cluster_statistics(self) -> Dict[str, Any]:
        """클러스터 통계"""
        return {
            "total_clusters": len(self._identity_clusters),
            "total_identities": sum(
                len(v) for v in self._identity_clusters.values()
            ),
            "cluster_sizes": {
                k: len(v) for k, v in self._identity_clusters.items()
            },
        }


# ─────────────────────────────────────────────
# 감사 로그 관리자
# ─────────────────────────────────────────────
class AuditLogManager:
    """
    감사 로그 관리 (한국 AI기본법 제15조 준수).

    해시 체인을 통한 감사 무결성 보장.
    """

    def __init__(self):
        self._records: List[AuditRecord] = []
        self._last_hash: str = "genesis"
        logger.debug("AuditLogManager initialized")

    def create_record(self, input_image: np.ndarray,
                      output_image: Optional[np.ndarray],
                      identity_hash: str,
                      privacy_mode: PrivacyMode,
                      quality_grade: str,
                      processing_time_ms: float,
                      operator_id: str = "system") -> AuditRecord:
        """
        감사 기록 생성.

        Args:
            input_image: 입력 이미지
            output_image: 복원 이미지
            identity_hash: 소스 ID 해시
            privacy_mode: 프라이버시 모드
            quality_grade: 복원 품질 등급
            processing_time_ms: 처리 시간
            operator_id: 작업자 ID

        Returns:
            AuditRecord
        """
        record_id = f"audit_{uuid.uuid4().hex[:12]}"

        # 입출력 해시
        input_hash = hashlib.sha256(
            input_image.tobytes()[:4096]
        ).hexdigest()[:32]

        output_hash = ""
        if output_image is not None:
            output_hash = hashlib.sha256(
                output_image.tobytes()[:4096]
            ).hexdigest()[:32]

        # 해시 체인 연결
        chain_data = f"{self._last_hash}:{record_id}:{input_hash}:{identity_hash}"
        record_hash = hashlib.sha256(chain_data.encode()).hexdigest()

        record = AuditRecord(
            record_id=record_id,
            timestamp=time.time(),
            action="deep_reversion",
            input_hash=input_hash,
            output_hash=output_hash,
            identity_hash=identity_hash,
            privacy_mode=privacy_mode.value,
            quality_grade=quality_grade,
            processing_time_ms=processing_time_ms,
            operator_id=operator_id,
            legal_basis="AI기본법_제15조",
            previous_hash=self._last_hash,
            record_hash=record_hash,
        )

        self._records.append(record)
        self._last_hash = record_hash

        logger.debug(
            f"Audit record created: id={record_id}, "
            f"chain_hash={record_hash[:16]}..."
        )

        return record

    def verify_chain_integrity(self) -> Tuple[bool, int]:
        """
        해시 체인 무결성 검증.

        Returns:
            (무결성 여부, 검증된 레코드 수)
        """
        if not self._records:
            return True, 0

        prev_hash = "genesis"
        for i, record in enumerate(self._records):
            if record.previous_hash != prev_hash:
                logger.error(f"Chain integrity broken at record {i}: {record.record_id}")
                return False, i

            expected_hash = hashlib.sha256(
                f"{prev_hash}:{record.record_id}:{record.input_hash}:{record.identity_hash}".encode()
            ).hexdigest()

            if record.record_hash != expected_hash:
                logger.error(f"Record hash mismatch at {i}: {record.record_id}")
                return False, i

            prev_hash = record.record_hash

        return True, len(self._records)

    def get_records(self, limit: int = 100) -> List[Dict[str, Any]]:
        """최근 감사 기록 조회"""
        records = self._records[-limit:]
        return [
            {
                "record_id": r.record_id,
                "timestamp": r.timestamp,
                "action": r.action,
                "identity_hash": r.identity_hash,
                "privacy_mode": r.privacy_mode,
                "quality_grade": r.quality_grade,
                "processing_time_ms": r.processing_time_ms,
            }
            for r in records
        ]


# ─────────────────────────────────────────────
# 얼굴 영역 유틸리티
# ─────────────────────────────────────────────
class FaceExtractor:
    """얼굴 영역 추출 및 정렬"""

    def __init__(self):
        self._cascade = None
        if CV2_AVAILABLE:
            cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            try:
                self._cascade = cv2.CascadeClassifier(cascade_path)
            except Exception as e:
                logger.warning(f"Failed to load face cascade: {e}")

    def detect_and_crop(self, image: np.ndarray,
                        target_size: int = 256) -> List[Tuple[np.ndarray, Dict]]:
        """
        얼굴 검출 및 크롭.

        Returns:
            [(cropped_face, region_info), ...]
        """
        if self._cascade is None or not CV2_AVAILABLE:
            h, w = image.shape[:2]
            cx, cy = w // 2, h // 2
            size = min(h, w) // 2
            crop = image[max(0, cy - size):cy + size, max(0, cx - size):cx + size]
            if CV2_AVAILABLE:
                crop = cv2.resize(crop, (target_size, target_size))
            return [(crop, {'x': max(0, cx - size), 'y': max(0, cy - size),
                            'w': size * 2, 'h': size * 2})]

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        faces = self._cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

        if len(faces) == 0:
            logger.debug("No faces found, using center crop")
            h, w = image.shape[:2]
            s = min(h, w) // 2
            crop = image[h // 4:h * 3 // 4, w // 4:w * 3 // 4]
            crop = cv2.resize(crop, (target_size, target_size))
            return [(crop, {'x': w // 4, 'y': h // 4,
                            'w': w // 2, 'h': h // 2})]

        results = []
        for (x, y, w, h) in faces:
            # 마진 추가 (25%)
            margin = int(max(w, h) * 0.25)
            x1 = max(0, x - margin)
            y1 = max(0, y - margin)
            x2 = min(image.shape[1], x + w + margin)
            y2 = min(image.shape[0], y + h + margin)

            crop = image[y1:y2, x1:x2]
            crop = cv2.resize(crop, (target_size, target_size))

            region = {'x': x1, 'y': y1, 'w': x2 - x1, 'h': y2 - y1}
            results.append((crop, region))

        return results


# ─────────────────────────────────────────────
# 익명화 처리기
# ─────────────────────────────────────────────
class AnonymizationProcessor:
    """복원 이미지의 프라이버시 보호 익명화"""

    @staticmethod
    def blur_face(image: np.ndarray, blur_strength: int = 31) -> np.ndarray:
        """가우시안 블러 익명화"""
        if CV2_AVAILABLE:
            return cv2.GaussianBlur(image, (blur_strength, blur_strength), 0)
        if SCIPY_AVAILABLE:
            blurred = np.stack([
                gaussian_filter(image[:, :, ch], sigma=blur_strength / 6.0)
                for ch in range(image.shape[2])
            ], axis=-1)
            return blurred.astype(np.uint8)
        return image

    @staticmethod
    def pixelate_face(image: np.ndarray, pixel_size: int = 16) -> np.ndarray:
        """픽셀화 익명화"""
        if not CV2_AVAILABLE:
            return image

        h, w = image.shape[:2]
        small = cv2.resize(image, (w // pixel_size, h // pixel_size),
                           interpolation=cv2.INTER_LINEAR)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)

    @staticmethod
    def apply_anonymization(image: np.ndarray,
                            method: str = "blur") -> np.ndarray:
        """
        익명화 적용.

        Args:
            image: 복원된 얼굴 이미지
            method: 'blur', 'pixelate'

        Returns:
            익명화된 이미지
        """
        if method == "pixelate":
            return AnonymizationProcessor.pixelate_face(image)
        return AnonymizationProcessor.blur_face(image)


# ─────────────────────────────────────────────
# 메인 역추적 시스템
# ─────────────────────────────────────────────
class DeepReversionSystem:
    """
    TruthLens 딥페이크 역추적 시스템.

    딥페이크 이미지에서 원본 얼굴을 복원하고,
    소스 인물의 ID를 추정합니다.

    사용 흐름:
        1. 딥페이크 이미지 입력
        2. 얼굴 영역 검출 및 크롭
        3. UNet 역추적 (얼굴 복원)
        4. 복원 품질 평가 (PSNR/SSIM)
        5. 소스 ID 추정 (특징 벡터 → 해시)
        6. 프라이버시 처리 (익명화/삭제)
        7. 감사 로그 기록

    예시::

        system = DeepReversionSystem(privacy_mode=PrivacyMode.HASH_ONLY)
        result = await system.analyze(deepfake_image)
    """

    def __init__(self, device: str = "auto",
                 privacy_mode: PrivacyMode = PrivacyMode.HASH_ONLY,
                 face_size: int = 256):
        """
        Args:
            device: 'cuda', 'cpu', or 'auto'
            privacy_mode: 프라이버시 보호 레벨
            face_size: 복원 얼굴 크기 (픽셀)
        """
        # 디바이스 자동 감지
        if device == "auto":
            if TORCH_AVAILABLE and torch.cuda.is_available():
                self.device = "cuda"
            else:
                self.device = "cpu"
        else:
            self.device = device

        self.privacy_mode = privacy_mode
        self.face_size = face_size

        # 컴포넌트 초기화
        self.face_extractor = FaceExtractor()
        self.identity_estimator = SourceIdentityEstimator(
            privacy_mode=privacy_mode
        )
        self.quality_evaluator = ReversionQualityEvaluator()
        self.audit_manager = AuditLogManager()
        self.anonymizer = AnonymizationProcessor()

        # UNet 역추적 모델
        self._reversion_model = None
        if TORCH_AVAILABLE:
            self._build_model()

        logger.info(
            f"DeepReversionSystem initialized "
            f"(device={self.device}, privacy={privacy_mode.value}, "
            f"face_size={face_size})"
        )

    def _build_model(self):
        """UNet 역추적 모델 초기화"""
        try:
            self._reversion_model = DeepReversionUNet(
                in_channels=3, out_channels=3,
                features=[64, 128, 256, 512],
            )
            self._reversion_model.eval()

            if self.device == "cuda" and torch.cuda.is_available():
                self._reversion_model = self._reversion_model.cuda()

            total_params = sum(p.numel() for p in self._reversion_model.parameters())
            logger.info(f"DeepReversion UNet loaded ({total_params:,} params)")

        except Exception as e:
            logger.warning(f"Failed to build reversion model: {e}")
            self._reversion_model = None

    def _revert_face_with_model(self, face_image: np.ndarray) -> Optional[np.ndarray]:
        """UNet 기반 얼굴 복원"""
        if self._reversion_model is None:
            return None

        try:
            # 전처리
            if CV2_AVAILABLE:
                face_resized = cv2.resize(face_image, (self.face_size, self.face_size))
            else:
                face_resized = face_image

            img_tensor = torch.from_numpy(
                face_resized.transpose(2, 0, 1).astype(np.float32) / 255.0
            ).unsqueeze(0)

            if self.device == "cuda" and torch.cuda.is_available():
                img_tensor = img_tensor.cuda()

            # 복원
            with torch.no_grad():
                reverted_tensor = self._reversion_model(img_tensor)

            # 후처리
            reverted = reverted_tensor.cpu().numpy()[0].transpose(1, 2, 0)
            reverted = np.clip(reverted * 255.0, 0, 255).astype(np.uint8)

            return reverted

        except Exception as e:
            logger.warning(f"Model-based reversion failed: {e}")
            return None

    def _revert_face_fallback(self, face_image: np.ndarray) -> np.ndarray:
        """
        폴백 복원: 주파수 도메인 기반 근사 복원.
        딥페이크 특유의 고주파 아티팩트를 제거하여 원본에 가까운 이미지 생성.
        """
        if not CV2_AVAILABLE:
            return face_image.copy()

        face_f = face_image.astype(np.float64)
        restored = np.zeros_like(face_f)

        for ch in range(3):
            # FFT
            fft = np.fft.fft2(face_f[:, :, ch])
            fft_shift = np.fft.fftshift(fft)

            h, w = face_f.shape[:2]
            cy, cx = h // 2, w // 2

            # 딥페이크 아티팩트 주파수 대역 감쇠
            # 중고주파 영역의 비자연적 패턴 약화
            y_coords, x_coords = np.ogrid[:h, :w]
            distance = np.sqrt((y_coords - cy) ** 2 + (x_coords - cx) ** 2)
            max_r = min(cy, cx)

            # 적응적 필터: 중주파는 약간 감쇠, 고주파 아티팩트 영역은 강하게 감쇠
            filter_mask = np.ones((h, w))
            artifact_band = (distance / max_r > 0.4) & (distance / max_r < 0.7)
            filter_mask[artifact_band] *= 0.7  # 아티팩트 대역 감쇠

            fft_filtered = fft_shift * filter_mask
            restored[:, :, ch] = np.abs(np.fft.ifft2(np.fft.ifftshift(fft_filtered)))

        # 약간의 블렌딩 (원본 보존 + 복원)
        alpha = 0.6
        blended = alpha * restored + (1.0 - alpha) * face_f
        return np.clip(blended, 0, 255).astype(np.uint8)

    async def revert_face(self, face_image: np.ndarray) -> Tuple[Optional[np.ndarray], str]:
        """
        단일 얼굴 복원.

        Returns:
            (복원 이미지, 사용 방법)
        """
        # 모델 기반 복원 시도
        reverted = await asyncio.to_thread(self._revert_face_with_model, face_image)
        if reverted is not None:
            return reverted, "unet_model"

        # 폴백
        logger.debug("Using fallback reversion method")
        reverted = await asyncio.to_thread(self._revert_face_fallback, face_image)
        return reverted, "frequency_fallback"

    async def analyze(self, image: np.ndarray,
                      options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        딥페이크 역추적 분석 수행.

        Args:
            image: 딥페이크 의심 BGR 이미지
            options: 분석 옵션
                - privacy_mode: 프라이버시 모드 오버라이드
                - operator_id: 작업자 ID
                - ground_truth: 원본 이미지 (품질 평가용)
                - anonymization_method: 'blur' | 'pixelate'

        Returns:
            표준 결과 딕셔너리 (score, verdict, confidence, detector)
        """
        start = time.time()
        options = options or {}

        privacy = self.privacy_mode
        privacy_override = options.get("privacy_mode")
        if privacy_override:
            try:
                privacy = PrivacyMode(privacy_override)
            except ValueError:
                logger.warning(f"Invalid privacy mode: {privacy_override}")

        operator_id = options.get("operator_id", "system")
        ground_truth = options.get("ground_truth")
        anon_method = options.get("anonymization_method", "blur")

        logger.info(
            f"Starting deep reversion: "
            f"image_shape={image.shape}, privacy={privacy.value}"
        )

        # 1. 얼굴 검출 및 크롭
        face_crops = await asyncio.to_thread(
            self.face_extractor.detect_and_crop, image, self.face_size
        )
        logger.debug(f"Found {len(face_crops)} face(s)")

        if not face_crops:
            elapsed = (time.time() - start) * 1000
            return {
                "score": 0.0,
                "verdict": "NO_FACE",
                "confidence": 0.0,
                "faces_found": 0,
                "processing_time_ms": elapsed,
                "detector": "deep_reversion_v1",
            }

        # 2. 각 얼굴에 대해 역추적
        all_results: List[Dict[str, Any]] = []
        best_result = None
        best_confidence = 0.0

        for i, (face_crop, region) in enumerate(face_crops):
            # 2a. 얼굴 복원
            reverted, method_used = await self.revert_face(face_crop)

            if reverted is None:
                logger.warning(f"Face {i}: reversion failed")
                continue

            # 2b. 품질 평가
            quality = self.quality_evaluator.evaluate(
                ground_truth, reverted, feature_distance=0.0
            )

            # 자기 일관성 평가
            if self._reversion_model is not None:
                consistency = ReversionQualityEvaluator.compute_self_consistency(
                    self._revert_face_with_model, face_crop
                )
                quality.self_consistency = consistency

            # 2c. 소스 ID 추정
            source_id = await asyncio.to_thread(
                self.identity_estimator.extract_identity, reverted
            )

            # 2d. 특징 거리 계산 (입력 vs 복원)
            input_features = self.identity_estimator._extract_features(face_crop)
            output_features = self.identity_estimator._extract_features(reverted)
            feature_dist = float(1.0 - np.dot(input_features, output_features))
            quality.feature_distance = feature_dist

            # 품질 등급 재평가 (feature distance 포함)
            if ground_truth is None:
                if feature_dist < 0.3:
                    quality.quality_grade = ReversionQuality.GOOD.value
                    quality.is_reliable = True
                elif feature_dist < 0.6:
                    quality.quality_grade = ReversionQuality.MODERATE.value
                    quality.is_reliable = True
                else:
                    quality.quality_grade = ReversionQuality.POOR.value
                    quality.is_reliable = False

            # 2e. 프라이버시 처리
            display_image = None
            if privacy == PrivacyMode.FULL_ACCESS:
                display_image = reverted
            elif privacy == PrivacyMode.ANONYMIZED:
                display_image = await asyncio.to_thread(
                    self.anonymizer.apply_anonymization, reverted, anon_method
                )
            # HASH_ONLY, AUDIT_ONLY: 이미지 미저장

            face_result = {
                "face_index": i,
                "region": region,
                "quality": {
                    "psnr": quality.psnr,
                    "ssim": quality.ssim,
                    "self_consistency": quality.self_consistency,
                    "feature_distance": quality.feature_distance,
                    "quality_grade": quality.quality_grade,
                    "is_reliable": quality.is_reliable,
                },
                "source_identity": {
                    "identity_hash": source_id.identity_hash,
                    "confidence": source_id.confidence,
                    "cluster_id": source_id.cluster_id,
                    "cluster_similarity": source_id.cluster_similarity,
                    "anonymized": source_id.anonymized,
                },
                "method_used": method_used,
                "has_display_image": display_image is not None,
            }
            all_results.append(face_result)

            if source_id.confidence > best_confidence:
                best_confidence = source_id.confidence
                best_result = face_result

        # 3. 감사 로그 기록
        best_identity_hash = ""
        best_quality_grade = ReversionQuality.FAILED.value
        if best_result:
            best_identity_hash = best_result["source_identity"]["identity_hash"]
            best_quality_grade = best_result["quality"]["quality_grade"]

        audit_record = self.audit_manager.create_record(
            input_image=image,
            output_image=None,  # 프라이버시 모드에 따라 미저장 가능
            identity_hash=best_identity_hash,
            privacy_mode=privacy,
            quality_grade=best_quality_grade,
            processing_time_ms=(time.time() - start) * 1000,
            operator_id=operator_id,
        )

        # 4. 결과 집계
        elapsed = (time.time() - start) * 1000

        # 역추적 성공 여부
        success = any(
            r["quality"]["is_reliable"] for r in all_results
        )

        # 종합 점수 (복원 품질 + ID 신뢰도)
        if all_results:
            avg_feature_dist = np.mean([
                r["quality"]["feature_distance"] for r in all_results
            ])
            score = float(1.0 - avg_feature_dist)
            confidence = float(np.mean([
                r["source_identity"]["confidence"] for r in all_results
            ]))
        else:
            score = 0.0
            confidence = 0.0

        verdict = "REVERTED" if success else "REVERSION_UNCERTAIN"

        logger.info(
            f"Deep reversion complete: "
            f"verdict={verdict}, score={score:.3f}, "
            f"faces={len(all_results)}/{len(face_crops)}, "
            f"quality={best_quality_grade}, "
            f"time={elapsed:.0f}ms"
        )

        return {
            "score": score,
            "verdict": verdict,
            "confidence": confidence,
            "success": success,
            # 얼굴별 결과
            "face_results": all_results,
            "faces_found": len(face_crops),
            "faces_processed": len(all_results),
            # 최우선 결과
            "best_identity_hash": best_identity_hash,
            "best_quality_grade": best_quality_grade,
            # 클러스터 정보
            "cluster_stats": self.identity_estimator.get_cluster_statistics(),
            # 감사
            "audit_record_id": audit_record.record_id,
            "audit_chain_hash": audit_record.record_hash[:16],
            # 프라이버시
            "privacy_mode": privacy.value,
            # 메타
            "processing_time_ms": elapsed,
            "detector": "deep_reversion_v1",
        }

    async def verify_audit_integrity(self) -> Dict[str, Any]:
        """감사 로그 무결성 검증"""
        is_valid, verified_count = self.audit_manager.verify_chain_integrity()
        return {
            "integrity_valid": is_valid,
            "records_verified": verified_count,
            "total_records": len(self.audit_manager._records),
        }

    async def get_audit_records(self, limit: int = 100) -> List[Dict[str, Any]]:
        """감사 기록 조회"""
        return self.audit_manager.get_records(limit=limit)


# ─────────────────────────────────────────────
# 팩토리 함수
# ─────────────────────────────────────────────
async def create_deep_reversion(
    device: str = "auto",
    privacy_mode: str = "hash_only",
    face_size: int = 256,
) -> DeepReversionSystem:
    """
    DeepReversionSystem 팩토리 함수.

    Args:
        device: 'cuda', 'cpu', or 'auto'
        privacy_mode: 'full_access', 'hash_only', 'anonymized', 'audit_only'
        face_size: 복원 얼굴 크기 (픽셀)

    Returns:
        초기화된 DeepReversionSystem 인스턴스
    """
    privacy = PrivacyMode(privacy_mode)

    system = DeepReversionSystem(
        device=device,
        privacy_mode=privacy,
        face_size=face_size,
    )

    logger.info(
        f"DeepReversionSystem created "
        f"(device={system.device}, privacy={privacy_mode}, "
        f"face_size={face_size})"
    )
    return system
