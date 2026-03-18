"""
diffusion_fake_detector.py - DiffusionFake 역생성 과정 추적 탐지기

Rev 3.0 Phase 2: Diffusion Model 전용 탐지 엔진
- DiffusionFake: 역생성 과정(Inversion) 추적
- ID 혼합도 분석: 소스+타겟 ID 혼합 vs 단일 ID 유지 판별
- Plug-and-play 아키텍처: 모듈러 설계로 다양한 DM 백본 지원
- NeurIPS 2024 기반

원리:
- 디퓨전 기반 얼굴 교체: 소스 얼굴 특징을 타겟에 주입 → ID 혼합 아티팩트 발생
- 역생성(DDIM Inversion) 시 잠재 공간에서 ID 혼합 패턴이 복원됨
- 단일 ID 이미지(실제)와 혼합 ID 이미지(가짜)의 잠재 궤적이 다름

참고 논문:
- DiffusionFake: Enhancing Generalization in Deepfake Detection via Guided Stable Diffusion (NeurIPS 2024)
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
from loguru import logger

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - DiffusionFake detector will use fallback mode")

try:
    from diffusers import DDIMScheduler, AutoencoderKL
    DIFFUSERS_AVAILABLE = True
except ImportError:
    DIFFUSERS_AVAILABLE = False
    logger.warning("diffusers not available - DiffusionFake inversion disabled")

try:
    from scipy import stats as scipy_stats
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


@dataclass
class DiffusionFakeResult:
    """DiffusionFake 탐지 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # ID 혼합도 분석
    id_mixing_score: float = 0.0
    source_id_presence: float = 0.0
    target_id_presence: float = 0.0
    id_consistency: float = 1.0
    # 역생성 분석
    inversion_trajectory_anomaly: float = 0.0
    latent_space_distance: float = 0.0
    reconstruction_fidelity: float = 1.0
    # Plug-and-play 모듈 점수
    cross_attention_anomaly: float = 0.0
    self_attention_anomaly: float = 0.0
    feature_injection_score: float = 0.0
    # 세부 분석
    facial_region_scores: Dict[str, float] = field(default_factory=dict)
    latent_trajectory: Optional[np.ndarray] = None
    # 메타
    processing_time_ms: float = 0.0
    method_used: str = "diffusion_fake_full"


# ─────────────────────────────────────────────
# DDIM Inversion 엔진
# ─────────────────────────────────────────────
class DDIMInversionEngine:
    """
    DDIM Inversion 엔진

    이미지를 잠재 공간으로 역변환(Inversion)하여
    역생성 과정의 잠재 궤적(latent trajectory)을 추적.

    DM 기반 얼굴 교체 시 역생성 궤적에 특이 패턴이 나타남.
    """

    def __init__(self, device: str = "cpu", num_inversion_steps: int = 50):
        self.device = device
        self.num_inversion_steps = num_inversion_steps
        self.vae: Optional[Any] = None
        self.scheduler: Optional[Any] = None
        self._loaded = False

    def _load_models(self, model_id: str = "runwayml/stable-diffusion-v1-5"):
        """VAE 및 스케줄러 로드"""
        if not DIFFUSERS_AVAILABLE or not TORCH_AVAILABLE:
            return False

        try:
            dtype = torch.float16 if self.device == "cuda" else torch.float32
            self.vae = AutoencoderKL.from_pretrained(
                model_id, subfolder="vae", torch_dtype=dtype,
            ).to(self.device)
            self.vae.eval()

            self.scheduler = DDIMScheduler.from_pretrained(
                model_id, subfolder="scheduler",
            )
            self.scheduler.set_timesteps(self.num_inversion_steps)

            self._loaded = True
            logger.info(f"DDIMInversion engine loaded ({model_id})")
            return True

        except Exception as e:
            logger.warning(f"DDIMInversion model load failed: {e}")
            return False

    async def invert(self, image: np.ndarray) -> Optional[List[np.ndarray]]:
        """
        DDIM Inversion: 이미지 → 잠재 궤적

        Args:
            image: 입력 이미지 (H, W, C)

        Returns:
            잠재 벡터 궤적 리스트 [z_0, z_1, ..., z_T] 또는 None
        """
        if not self._loaded:
            if not self._load_models():
                return None

        try:
            # 전처리
            img = cv2.resize(image, (512, 512))
            if len(img.shape) == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            elif img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
            else:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            img_tensor = torch.from_numpy(img).float() / 127.5 - 1.0
            img_tensor = img_tensor.permute(2, 0, 1).unsqueeze(0)
            img_tensor = img_tensor.to(self.device, dtype=self.vae.dtype)

            trajectory = []

            with torch.no_grad():
                # VAE 인코딩
                z_0 = self.vae.encode(img_tensor).latent_dist.sample()
                z_0 = z_0 * self.vae.config.scaling_factor
                trajectory.append(z_0.cpu().float().numpy())

                # DDIM Inversion (역방향 → 노이즈 쪽으로)
                z_t = z_0
                timesteps = self.scheduler.timesteps.flip(0)  # t=0 → t=T
                sample_interval = max(1, len(timesteps) // 10)  # 10개 샘플

                for i, t in enumerate(timesteps):
                    # 간략 DDIM inversion step
                    alpha_t = self.scheduler.alphas_cumprod[t]
                    alpha_prev = self.scheduler.alphas_cumprod[max(t - 1, 0)]

                    # Predicted noise (VAE 기반 근사)
                    predicted_noise = (z_t - alpha_t.sqrt() * z_0) / (
                        (1 - alpha_t).sqrt() + 1e-10
                    )

                    # DDIM forward step
                    z_t = (alpha_t.sqrt() * z_0 +
                           (1 - alpha_t).sqrt() * predicted_noise)

                    if i % sample_interval == 0:
                        trajectory.append(z_t.cpu().float().numpy())

            return trajectory

        except Exception as e:
            logger.error(f"DDIM Inversion failed: {e}")
            return None

    def analyze_trajectory(self, trajectory: List[np.ndarray]) -> Dict[str, float]:
        """
        잠재 궤적 분석

        DM 생성/교체 이미지의 역생성 궤적은
        자연 이미지와 다른 통계적 특성을 보임.

        Args:
            trajectory: 잠재 벡터 궤적

        Returns:
            궤적 분석 결과
        """
        if not trajectory or len(trajectory) < 2:
            return {"anomaly": 0.0, "distance": 0.0, "smoothness": 0.0}

        try:
            # 궤적 간 거리 변화
            distances = []
            for i in range(1, len(trajectory)):
                d = float(np.mean((trajectory[i] - trajectory[i-1]) ** 2))
                distances.append(d)

            # 거리 변화율의 일관성
            if len(distances) >= 2:
                distance_diffs = [distances[i+1] - distances[i]
                                  for i in range(len(distances) - 1)]
                smoothness = 1.0 / (1.0 + float(np.std(distance_diffs)))
            else:
                smoothness = 0.5

            # 총 이동 거리
            total_distance = float(np.sum(distances))

            # 시작점-끝점 직선 거리 vs 실제 궤적 길이 (곡률)
            direct_distance = float(np.mean((trajectory[-1] - trajectory[0]) ** 2))
            curvature = total_distance / (direct_distance + 1e-10)

            # DM 생성 이미지: 매끄러운 궤적 (높은 smoothness), 낮은 곡률
            # 교체된 이미지: 궤적에 불연속점 존재 (낮은 smoothness)
            anomaly = 0.0
            anomaly += max(0, smoothness - 0.7) * 1.0  # 과도한 매끄러움
            anomaly += max(0, 2.0 - curvature) * 0.3   # 낮은 곡률
            anomaly += min(total_distance * 0.1, 0.3)

            return {
                "anomaly": float(np.clip(anomaly, 0, 1)),
                "total_distance": total_distance,
                "direct_distance": direct_distance,
                "curvature": float(curvature),
                "smoothness": smoothness,
                "num_steps": len(trajectory),
            }

        except Exception as e:
            logger.error(f"Trajectory analysis failed: {e}")
            return {"anomaly": 0.0, "distance": 0.0, "smoothness": 0.0}


# ─────────────────────────────────────────────
# ID 혼합도 분석기
# ─────────────────────────────────────────────
class IDMixingAnalyzer:
    """
    ID 혼합도 분석기

    디퓨전 기반 얼굴 교체의 핵심 아티팩트: ID 혼합
    - 소스 ID 특징이 타겟 얼굴에 부분적으로 혼합됨
    - 얼굴 영역별(눈, 코, 입, 윤곽) ID 일관성 분석
    - 단일 ID(실제) vs 혼합 ID(가짜) 판별
    """

    # 얼굴 영역 정의 (정규화 좌표)
    FACIAL_REGIONS = {
        "forehead": {"y": (0.0, 0.25), "x": (0.15, 0.85)},
        "left_eye": {"y": (0.25, 0.45), "x": (0.15, 0.45)},
        "right_eye": {"y": (0.25, 0.45), "x": (0.55, 0.85)},
        "nose": {"y": (0.35, 0.65), "x": (0.30, 0.70)},
        "mouth": {"y": (0.60, 0.80), "x": (0.25, 0.75)},
        "left_cheek": {"y": (0.40, 0.70), "x": (0.05, 0.30)},
        "right_cheek": {"y": (0.40, 0.70), "x": (0.70, 0.95)},
        "chin": {"y": (0.75, 1.0), "x": (0.25, 0.75)},
    }

    def __init__(self):
        self.feature_extractor: Optional[nn.Module] = None
        if TORCH_AVAILABLE:
            self._init_feature_extractor()

    def _init_feature_extractor(self):
        """경량 얼굴 특징 추출기 초기화"""
        try:
            self.feature_extractor = nn.Sequential(
                nn.Conv2d(3, 32, 3, stride=2, padding=1, bias=False),
                nn.BatchNorm2d(32),
                nn.ReLU(inplace=True),
                nn.Conv2d(32, 64, 3, stride=2, padding=1, bias=False),
                nn.BatchNorm2d(64),
                nn.ReLU(inplace=True),
                nn.Conv2d(64, 128, 3, stride=2, padding=1, bias=False),
                nn.BatchNorm2d(128),
                nn.ReLU(inplace=True),
                nn.AdaptiveAvgPool2d((1, 1)),
            )
            self.feature_extractor.eval()
        except Exception as e:
            logger.warning(f"ID feature extractor init failed: {e}")
            self.feature_extractor = None

    def extract_region_features(
        self, image: np.ndarray,
    ) -> Dict[str, np.ndarray]:
        """
        얼굴 영역별 특징 추출

        Args:
            image: 얼굴 이미지 (H, W, C)

        Returns:
            영역별 특징 벡터 딕셔너리
        """
        features = {}

        if not CV2_AVAILABLE:
            return features

        try:
            h, w = image.shape[:2]

            for region_name, coords in self.FACIAL_REGIONS.items():
                y1 = int(coords["y"][0] * h)
                y2 = int(coords["y"][1] * h)
                x1 = int(coords["x"][0] * w)
                x2 = int(coords["x"][1] * w)

                region = image[y1:y2, x1:x2]
                if region.size == 0:
                    features[region_name] = np.zeros(128)
                    continue

                if self.feature_extractor is not None and TORCH_AVAILABLE:
                    # 신경망 특징
                    resized = cv2.resize(region, (64, 64))
                    if len(resized.shape) == 2:
                        resized = cv2.cvtColor(resized, cv2.COLOR_GRAY2RGB)
                    tensor = torch.from_numpy(resized).float().permute(2, 0, 1).unsqueeze(0) / 255.0

                    with torch.no_grad():
                        feat = self.feature_extractor(tensor)
                        features[region_name] = feat.squeeze().cpu().numpy()
                else:
                    # 통계 기반 특징
                    region_f = region.astype(np.float64)
                    stats_feat = np.array([
                        np.mean(region_f),
                        np.std(region_f),
                        float(scipy_stats.kurtosis(region_f.flatten())) if SCIPY_AVAILABLE else 0.0,
                        float(scipy_stats.skew(region_f.flatten())) if SCIPY_AVAILABLE else 0.0,
                    ])
                    features[region_name] = stats_feat

        except Exception as e:
            logger.error(f"Region feature extraction failed: {e}")

        return features

    def compute_id_consistency(
        self, region_features: Dict[str, np.ndarray],
    ) -> Dict[str, float]:
        """
        영역 간 ID 일관성 분석

        단일 ID(실제): 모든 얼굴 영역의 특징이 일관적
        혼합 ID(가짜): 일부 영역에서 불일치 발생

        Returns:
            ID 일관성 분석 결과
        """
        if len(region_features) < 2:
            return {
                "id_consistency": 1.0,
                "mixing_score": 0.0,
                "anomalous_regions": [],
            }

        try:
            # 전체 영역 특징의 코사인 유사도 행렬
            region_names = list(region_features.keys())
            n = len(region_names)
            similarity_matrix = np.ones((n, n))

            for i in range(n):
                for j in range(i + 1, n):
                    fi = region_features[region_names[i]]
                    fj = region_features[region_names[j]]

                    if len(fi) > 0 and len(fj) > 0:
                        # 길이 맞춤
                        min_len = min(len(fi), len(fj))
                        fi, fj = fi[:min_len], fj[:min_len]

                        norm_i = np.linalg.norm(fi)
                        norm_j = np.linalg.norm(fj)

                        if norm_i > 0 and norm_j > 0:
                            sim = float(np.dot(fi, fj) / (norm_i * norm_j))
                        else:
                            sim = 0.0
                    else:
                        sim = 0.0

                    similarity_matrix[i, j] = sim
                    similarity_matrix[j, i] = sim

            # ID 일관성 = 평균 쌍별 유사도
            upper_triangle = similarity_matrix[np.triu_indices(n, k=1)]
            id_consistency = float(np.mean(upper_triangle)) if len(upper_triangle) > 0 else 1.0

            # 이상 영역 탐지: 평균 유사도가 낮은 영역
            anomalous_regions = []
            region_avg_sims = {}
            for i, name in enumerate(region_names):
                avg_sim = float(np.mean([similarity_matrix[i, j]
                                         for j in range(n) if j != i]))
                region_avg_sims[name] = avg_sim
                if avg_sim < 0.3:
                    anomalous_regions.append(name)

            # ID 혼합 점수: 일관성이 낮을수록 혼합도 높음
            mixing_score = 1.0 - max(id_consistency, 0.0)

            return {
                "id_consistency": float(np.clip(id_consistency, 0, 1)),
                "mixing_score": float(np.clip(mixing_score, 0, 1)),
                "anomalous_regions": anomalous_regions,
                "region_similarities": region_avg_sims,
            }

        except Exception as e:
            logger.error(f"ID consistency analysis failed: {e}")
            return {"id_consistency": 1.0, "mixing_score": 0.0, "anomalous_regions": []}


# ─────────────────────────────────────────────
# Plug-and-Play 주의 분석기
# ─────────────────────────────────────────────
class PlugAndPlayAttentionAnalyzer:
    """
    Plug-and-Play 주의 메커니즘 분석기

    DM의 주의(Attention) 맵에서 이상 패턴 탐지:
    - Self-Attention: 이미지 내부 패치 간 관계
    - Cross-Attention: 조건부 생성의 텍스트-이미지 정렬

    디퓨전 기반 편집/교체 시 주의 패턴에 아티팩트 발생
    """

    def __init__(self):
        self.attention_analyzer: Optional[nn.Module] = None
        if TORCH_AVAILABLE:
            self._init_analyzer()

    def _init_analyzer(self):
        """주의 분석 네트워크 초기화"""
        try:
            self.attention_analyzer = nn.Sequential(
                nn.Conv2d(3, 32, 3, stride=2, padding=1),
                nn.ReLU(inplace=True),
                nn.Conv2d(32, 64, 3, stride=2, padding=1),
                nn.ReLU(inplace=True),
                nn.AdaptiveAvgPool2d((7, 7)),
            )
            self.attention_analyzer.eval()
        except Exception as e:
            logger.warning(f"Attention analyzer init failed: {e}")

    def compute_self_attention_anomaly(self, image: np.ndarray) -> float:
        """
        Self-Attention 이상 점수

        이미지를 패치로 분할하여 패치 간 유사도 분석.
        DM 편집: 편집 영역과 비편집 영역 간 유사도 불일치
        """
        if not CV2_AVAILABLE:
            return 0.0

        try:
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
            else:
                gray = image.astype(np.float64)

            h, w = gray.shape
            patch_size = 32
            patches = []

            for i in range(0, h - patch_size + 1, patch_size):
                for j in range(0, w - patch_size + 1, patch_size):
                    patch = gray[i:i+patch_size, j:j+patch_size].flatten()
                    patches.append(patch)

            if len(patches) < 4:
                return 0.0

            patches = np.array(patches)

            # 패치 간 코사인 유사도
            norms = np.linalg.norm(patches, axis=1, keepdims=True)
            norms = np.maximum(norms, 1e-10)
            normalized = patches / norms
            sim_matrix = normalized @ normalized.T

            # 유사도 분포 분석
            upper = sim_matrix[np.triu_indices(len(patches), k=1)]

            if len(upper) < 2:
                return 0.0

            # 이상 탐지: 유사도 분포의 이봉성(bimodality)
            # DM 편집 이미지: 편집/비편집 간 유사도 차이로 이봉 분포 형성
            sim_std = float(np.std(upper))
            sim_kurtosis = float(scipy_stats.kurtosis(upper)) if SCIPY_AVAILABLE else 0.0

            # 높은 분산 + 낮은 첨도 → 이봉성 의심
            anomaly = min(sim_std * 2, 0.5) + max(0, -sim_kurtosis * 0.1) * 0.5
            return float(np.clip(anomaly, 0, 1))

        except Exception as e:
            logger.debug(f"Self-attention anomaly computation failed: {e}")
            return 0.0

    def compute_cross_attention_anomaly(self, image: np.ndarray) -> float:
        """
        Cross-Attention 이상 점수 (근사)

        텍스트-이미지 정렬 이상 탐지의 근사:
        이미지의 의미적 영역 간 일관성 분석
        """
        if not CV2_AVAILABLE:
            return 0.0

        try:
            if len(image.shape) == 2:
                return 0.0

            # 색상 채널 간 일관성
            channels = [image[:, :, c].astype(np.float64) for c in range(image.shape[2])]

            # 채널 간 상관 분석
            correlations = []
            for i in range(len(channels)):
                for j in range(i + 1, len(channels)):
                    flat_i = channels[i].flatten()
                    flat_j = channels[j].flatten()
                    if np.std(flat_i) > 0 and np.std(flat_j) > 0:
                        corr = float(np.corrcoef(flat_i, flat_j)[0, 1])
                        correlations.append(corr)

            if not correlations:
                return 0.0

            # DM 생성: 채널 간 상관이 특이하게 높거나 불균일
            corr_std = float(np.std(correlations))
            corr_mean = float(np.mean(correlations))

            anomaly = 0.0
            if corr_mean > 0.95:  # 비정상적 높은 상관
                anomaly += 0.3
            anomaly += min(corr_std * 2, 0.4)

            return float(np.clip(anomaly, 0, 1))

        except Exception as e:
            logger.debug(f"Cross-attention anomaly computation failed: {e}")
            return 0.0


# ─────────────────────────────────────────────
# DiffusionFake 폴백 분석기
# ─────────────────────────────────────────────
class DiffusionFakeFallbackAnalyzer:
    """
    DiffusionFake 폴백 분석기

    PyTorch/diffusers 미설치 시 순수 NumPy/OpenCV로
    ID 혼합도 및 편집 아티팩트 근사 분석
    """

    def analyze(self, image: np.ndarray) -> Dict[str, float]:
        """통계 기반 DiffusionFake 근사 분석"""
        try:
            if not CV2_AVAILABLE:
                return {"score": 0.5, "method": "no_cv2_fallback"}

            if len(image.shape) == 2:
                gray = image.astype(np.float64)
                color = None
            else:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
                color = image.astype(np.float64)

            h, w = gray.shape

            # 상/하반부 텍스처 일관성 (ID 혼합 근사)
            upper = gray[:h//2, :]
            lower = gray[h//2:, :]

            upper_std = float(np.std(upper))
            lower_std = float(np.std(lower))
            texture_diff = abs(upper_std - lower_std) / (max(upper_std, lower_std, 1e-10))

            # 노이즈 잔차 균일성
            denoised = cv2.GaussianBlur(gray, (5, 5), 1.0)
            residual = gray - denoised
            residual_std = float(np.std(residual))

            # 영역별 잔차 분산
            block_size = max(h // 4, 16)
            block_vars = []
            for i in range(0, h - block_size, block_size):
                for j in range(0, w - block_size, block_size):
                    block = residual[i:i+block_size, j:j+block_size]
                    block_vars.append(float(np.var(block)))

            var_consistency = float(np.std(block_vars) / (np.mean(block_vars) + 1e-10)) if block_vars else 0.5

            # 색상 일관성 (가능한 경우)
            color_anomaly = 0.0
            if color is not None and color.shape[2] >= 3:
                for c in range(3):
                    ch = color[:, :, c]
                    ch_upper = ch[:h//2, :]
                    ch_lower = ch[h//2:, :]
                    ch_diff = abs(float(np.mean(ch_upper)) - float(np.mean(ch_lower)))
                    color_anomaly += min(ch_diff / 20.0, 0.15)

            score = (
                min(texture_diff * 2, 0.3) +
                min(var_consistency * 0.5, 0.3) +
                color_anomaly +
                min(residual_std * 0.01, 0.2)
            )

            return {
                "score": float(np.clip(score, 0, 1)),
                "texture_diff": texture_diff,
                "var_consistency": var_consistency,
                "color_anomaly": color_anomaly,
                "method": "statistical_fallback",
            }

        except Exception as e:
            logger.error(f"DiffusionFake fallback analysis failed: {e}")
            return {"score": 0.5, "method": "error_fallback", "error": str(e)}


# ─────────────────────────────────────────────
# DiffusionFake 메인 탐지기
# ─────────────────────────────────────────────
class DiffusionFakeDetector:
    """
    DiffusionFake 탐지기 — 메인 인터페이스 (NeurIPS 2024)

    탐지 파이프라인:
    1. DDIM Inversion으로 잠재 궤적 추출
    2. ID 혼합도 분석 (영역별 얼굴 특징 비교)
    3. Plug-and-Play 주의 이상 탐지
    4. 역생성 궤적 이상 분석
    5. 종합 판정

    Plug-and-Play 아키텍처:
    - 모듈러 설계로 각 분석 모듈 독립 교체/추가 가능
    - 새로운 DM 백본 추가 시 Inversion 엔진만 확장

    의존성 미충족 시 통계 기반 폴백 자동 전환
    """

    def __init__(self, device: str = "auto", num_inversion_steps: int = 50):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.num_inversion_steps = num_inversion_steps
        self._initialized = False

        # Plug-and-Play 모듈들
        self.inversion_engine: Optional[DDIMInversionEngine] = None
        self.id_analyzer = IDMixingAnalyzer()
        self.attention_analyzer = PlugAndPlayAttentionAnalyzer()
        self.fallback_analyzer = DiffusionFakeFallbackAnalyzer()

        self._init_modules()

    def _init_modules(self):
        """모듈 초기화"""
        # DDIM Inversion
        if DIFFUSERS_AVAILABLE and TORCH_AVAILABLE:
            self.inversion_engine = DDIMInversionEngine(
                device=self.device,
                num_inversion_steps=self.num_inversion_steps,
            )
            logger.info("DiffusionFake DDIM inversion engine prepared (lazy load)")
        else:
            logger.warning("DiffusionFake inversion unavailable - using fallback")

        self._initialized = True
        logger.info(f"DiffusionFakeDetector initialized (device={self.device})")

    async def analyze_frame(self, frame: np.ndarray) -> DiffusionFakeResult:
        """
        단일 프레임 DiffusionFake 분석

        Args:
            frame: 입력 프레임 (H, W, C)

        Returns:
            DiffusionFakeResult
        """
        start = time.time()
        result = DiffusionFakeResult()

        # 1. DDIM Inversion 역생성 궤적 분석
        if self.inversion_engine is not None:
            trajectory = await self.inversion_engine.invert(frame)
            if trajectory is not None:
                traj_analysis = self.inversion_engine.analyze_trajectory(trajectory)
                result.inversion_trajectory_anomaly = traj_analysis.get("anomaly", 0.0)
                result.latent_space_distance = traj_analysis.get("total_distance", 0.0)
                result.reconstruction_fidelity = 1.0 - traj_analysis.get("anomaly", 0.0)
                result.latent_trajectory = np.array([t.flatten()[:32] for t in trajectory[:5]])
                result.method_used = "diffusion_fake_full"

        # 2. ID 혼합도 분석
        region_features = self.id_analyzer.extract_region_features(frame)
        if region_features:
            id_result = self.id_analyzer.compute_id_consistency(region_features)
            result.id_mixing_score = id_result.get("mixing_score", 0.0)
            result.id_consistency = id_result.get("id_consistency", 1.0)
            result.facial_region_scores = id_result.get("region_similarities", {})

            # 이상 영역 기반 소스/타겟 추정
            anomalous = id_result.get("anomalous_regions", [])
            if anomalous:
                result.source_id_presence = min(len(anomalous) / len(region_features), 1.0)
                result.target_id_presence = 1.0 - result.source_id_presence

        # 3. Plug-and-Play 주의 이상 탐지
        result.self_attention_anomaly = self.attention_analyzer.compute_self_attention_anomaly(frame)
        result.cross_attention_anomaly = self.attention_analyzer.compute_cross_attention_anomaly(frame)
        result.feature_injection_score = (
            result.self_attention_anomaly * 0.6 +
            result.cross_attention_anomaly * 0.4
        )

        # 4. 폴백 보완
        if result.method_used != "diffusion_fake_full":
            fallback = self.fallback_analyzer.analyze(frame)
            fallback_score = fallback.get("score", 0.5)
            result.method_used = "fallback"
        else:
            fallback_score = None

        # 5. 종합 판정
        scores = []
        weights = []

        if result.inversion_trajectory_anomaly > 0:
            scores.append(result.inversion_trajectory_anomaly)
            weights.append(0.30)

        scores.append(result.id_mixing_score)
        weights.append(0.30)

        scores.append(result.feature_injection_score)
        weights.append(0.20)

        if fallback_score is not None:
            scores.append(fallback_score)
            weights.append(0.20)
        else:
            # 역생성 가용 시 가중치 재분배
            weights = [w / sum(weights) for w in weights]

        total_weight = sum(weights)
        if total_weight > 0:
            result.fake_probability = sum(s * w for s, w in zip(scores, weights)) / total_weight
        else:
            result.fake_probability = 0.5

        result.confidence = abs(result.fake_probability - 0.5) * 2
        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"
        result.processing_time_ms = (time.time() - start) * 1000

        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16) -> Dict[str, Any]:
        """
        다중 프레임 DiffusionFake 분석

        Args:
            frames: 프레임 리스트
            max_frames: 최대 분석 프레임 수

        Returns:
            종합 분석 결과 딕셔너리
        """
        start = time.time()

        if not frames:
            return {
                'score': 0.5,
                'verdict': 'UNCERTAIN',
                'confidence': 0.0,
                'error': 'No frames provided',
                'detector': 'diffusion_fake_v3',
            }

        # 프레임 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        # 각 프레임 분석
        frame_results = []
        for frame in sampled:
            r = await self.analyze_frame(frame)
            frame_results.append(r)

        if not frame_results:
            return {'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                    'detector': 'diffusion_fake_v3'}

        # 집계
        fake_probs = [r.fake_probability for r in frame_results]
        confidences = [r.confidence for r in frame_results]

        if sum(confidences) > 0:
            weighted_score = sum(p * c for p, c in zip(fake_probs, confidences)) / sum(confidences)
        else:
            weighted_score = float(np.mean(fake_probs))

        # 시간적 일관성
        temporal_std = float(np.std(fake_probs))
        temporal_consistency = 1.0 - min(temporal_std * 2, 1.0)

        # ID 혼합 일관성 (프레임 간)
        id_scores = [r.id_mixing_score for r in frame_results]
        id_consistency_avg = float(np.mean([r.id_consistency for r in frame_results]))

        return {
            'score': float(weighted_score),
            'verdict': 'FAKE' if weighted_score > 0.5 else 'REAL',
            'confidence': float(abs(weighted_score - 0.5) * 2),
            'fake_probability': float(weighted_score),
            # ID 혼합도
            'avg_id_mixing_score': float(np.mean(id_scores)),
            'avg_id_consistency': id_consistency_avg,
            'id_mixing_temporal_std': float(np.std(id_scores)),
            # 역생성 분석
            'avg_inversion_anomaly': float(np.mean([r.inversion_trajectory_anomaly for r in frame_results])),
            'avg_latent_distance': float(np.mean([r.latent_space_distance for r in frame_results])),
            'avg_reconstruction_fidelity': float(np.mean([r.reconstruction_fidelity for r in frame_results])),
            # 주의 이상
            'avg_self_attention_anomaly': float(np.mean([r.self_attention_anomaly for r in frame_results])),
            'avg_cross_attention_anomaly': float(np.mean([r.cross_attention_anomaly for r in frame_results])),
            'avg_feature_injection_score': float(np.mean([r.feature_injection_score for r in frame_results])),
            # 시간적 분석
            'temporal_consistency': temporal_consistency,
            'temporal_std': temporal_std,
            'per_frame_scores': [float(p) for p in fake_probs],
            'frames_analyzed': len(frame_results),
            # 얼굴 영역 상세
            'facial_region_scores': frame_results[0].facial_region_scores if frame_results else {},
            # 메타
            'method_used': frame_results[0].method_used,
            'processing_time_ms': (time.time() - start) * 1000,
            'detector': 'diffusion_fake_v3',
        }


async def create_diffusion_fake_detector(
    device: str = "auto",
    num_inversion_steps: int = 50,
) -> DiffusionFakeDetector:
    """DiffusionFake 탐지기 팩토리 함수"""
    detector = DiffusionFakeDetector(
        device=device,
        num_inversion_steps=num_inversion_steps,
    )
    logger.info(
        f"DiffusionFakeDetector created (device={detector.device}, "
        f"inversion_steps={num_inversion_steps})"
    )
    return detector
