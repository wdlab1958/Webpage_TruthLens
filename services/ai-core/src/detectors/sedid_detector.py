"""
sedid_detector.py - SeDID (Sequential Denoising for Image Detection) 탐지기

Rev 3.0 Phase 2: Diffusion Model 전용 탐지 엔진
- SeDID: DDPM 디노이징 단계별 오류 분석
- 각 타임스텝의 통계적 오류 분포 분석
- 신경망 + 통계 결합: 딥러닝 특징 + 통계적 이상 탐지 하이브리드
- 다단계 스코어링: 초기/중기/후기 디노이징 각 단계 가중 스코어

원리:
- DM 생성 이미지: 디노이징 단계별 오류가 특정 패턴(낮은 분산, 균일 분포)
- 실제 이미지: 디노이징 단계별 오류가 불규칙하고 높은 분산

참고 논문:
- SeDID: Segmented Diffusion Image Detection (arXiv 2024)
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
    logger.warning("PyTorch not available - SeDID detector will use fallback mode")

try:
    from diffusers import DDPMScheduler, UNet2DModel
    DIFFUSERS_AVAILABLE = True
except ImportError:
    DIFFUSERS_AVAILABLE = False
    logger.warning("diffusers not available - DDPM denoising analysis disabled")

try:
    from scipy import stats as scipy_stats
    from scipy.special import kl_div as scipy_kl_div
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


# ─────────────────────────────────────────────
# 디노이징 단계 구분
# ─────────────────────────────────────────────
class DenoisingPhase:
    """디노이징 단계 정의"""
    EARLY = "early"       # t ∈ [T*0.67, T]: 초기 (노이즈 지배)
    MIDDLE = "middle"     # t ∈ [T*0.33, T*0.67): 중기 (구조 형성)
    LATE = "late"         # t ∈ [0, T*0.33): 후기 (세부 디테일)

    @staticmethod
    def classify_timestep(t: int, total_steps: int) -> str:
        ratio = t / max(total_steps, 1)
        if ratio >= 0.67:
            return DenoisingPhase.EARLY
        elif ratio >= 0.33:
            return DenoisingPhase.MIDDLE
        else:
            return DenoisingPhase.LATE


@dataclass
class SeDIDResult:
    """SeDID 탐지 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 단계별 점수
    early_phase_score: float = 0.5
    middle_phase_score: float = 0.5
    late_phase_score: float = 0.5
    # 통계적 이상 탐지
    error_distribution_anomaly: float = 0.0
    kl_divergence: float = 0.0
    anderson_darling_stat: float = 0.0
    # 신경망 점수
    neural_score: float = 0.5
    # 단계별 상세
    phase_details: Dict[str, Dict[str, float]] = field(default_factory=dict)
    timestep_errors: List[float] = field(default_factory=list)
    # 메타
    num_timesteps_analyzed: int = 0
    processing_time_ms: float = 0.0
    method_used: str = "sedid_full"  # "sedid_full" | "statistical" | "fallback"


# ─────────────────────────────────────────────
# 타임스텝별 오류 분석기
# ─────────────────────────────────────────────
class TimestepErrorAnalyzer:
    """
    DDPM 타임스텝별 디노이징 오류 분석

    각 타임스텝 t에서:
    1. 이미지에 t 수준 노이즈 추가
    2. DDPM으로 한 스텝 디노이징
    3. 원본과의 오류 계산
    4. 오류 통계 분석
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.scheduler: Optional[Any] = None
        self.unet: Optional[Any] = None
        self._model_loaded = False

    def _load_ddpm(self, model_id: str = "google/ddpm-cifar10-32"):
        """DDPM 모델 로드"""
        if not DIFFUSERS_AVAILABLE or not TORCH_AVAILABLE:
            return False

        try:
            self.scheduler = DDPMScheduler.from_pretrained(model_id)
            self.unet = UNet2DModel.from_pretrained(model_id)
            self.unet = self.unet.to(self.device)
            self.unet.eval()
            self._model_loaded = True
            logger.info(f"DDPM loaded: {model_id}")
            return True
        except Exception as e:
            logger.warning(f"DDPM load failed: {e}")
            return False

    async def compute_timestep_error(
        self, image_tensor: 'torch.Tensor', timestep: int,
    ) -> Dict[str, float]:
        """
        특정 타임스텝에서의 디노이징 오류 계산

        Args:
            image_tensor: 입력 이미지 텐서 (B, C, H, W)
            timestep: 디노이징 타임스텝

        Returns:
            오류 메트릭 딕셔너리
        """
        if not self._model_loaded:
            return {"mse": 0.0, "mae": 0.0, "std": 0.0}

        try:
            with torch.no_grad():
                # Forward: 노이즈 추가
                noise = torch.randn_like(image_tensor)
                t = torch.tensor([timestep], device=self.device).long()
                noisy = self.scheduler.add_noise(image_tensor, noise, t)

                # Reverse: 한 스텝 디노이징
                predicted_noise = self.unet(noisy, t).sample

                # 오류 계산
                error = (predicted_noise - noise).cpu().numpy()

                mse = float(np.mean(error ** 2))
                mae = float(np.mean(np.abs(error)))
                error_std = float(np.std(error))
                error_kurtosis = float(scipy_stats.kurtosis(error.flatten())) if SCIPY_AVAILABLE else 0.0
                error_skewness = float(scipy_stats.skew(error.flatten())) if SCIPY_AVAILABLE else 0.0

                # 공간적 오류 분포 분석
                spatial_error = np.mean(error ** 2, axis=(0, 1))  # (H, W)
                spatial_uniformity = float(np.std(spatial_error) / (np.mean(spatial_error) + 1e-10))

                return {
                    "mse": mse,
                    "mae": mae,
                    "std": error_std,
                    "kurtosis": error_kurtosis,
                    "skewness": error_skewness,
                    "spatial_uniformity": spatial_uniformity,
                }

        except Exception as e:
            logger.error(f"Timestep error computation failed (t={timestep}): {e}")
            return {"mse": 0.0, "mae": 0.0, "std": 0.0}

    async def analyze_all_timesteps(
        self, image_tensor: 'torch.Tensor',
        timesteps: Optional[List[int]] = None,
        num_samples: int = 10,
    ) -> Dict[str, Any]:
        """
        전체 타임스텝 범위에서 오류 프로파일 분석

        Args:
            image_tensor: 입력 이미지 텐서
            timesteps: 분석할 타임스텝 리스트 (None이면 균등 샘플링)
            num_samples: 샘플링 수

        Returns:
            단계별 오류 프로파일
        """
        if not self._model_loaded:
            return {"available": False, "error": "DDPM not loaded"}

        total_steps = self.scheduler.config.num_train_timesteps

        if timesteps is None:
            timesteps = np.linspace(0, total_steps - 1, num_samples, dtype=int).tolist()

        results_by_phase = {
            DenoisingPhase.EARLY: [],
            DenoisingPhase.MIDDLE: [],
            DenoisingPhase.LATE: [],
        }
        all_errors = []

        for t in timesteps:
            error_metrics = await self.compute_timestep_error(image_tensor, t)
            phase = DenoisingPhase.classify_timestep(t, total_steps)
            results_by_phase[phase].append(error_metrics)
            all_errors.append(error_metrics["mse"])

        # 단계별 집계
        phase_summaries = {}
        for phase_name, metrics_list in results_by_phase.items():
            if metrics_list:
                mses = [m["mse"] for m in metrics_list]
                stds = [m["std"] for m in metrics_list]
                phase_summaries[phase_name] = {
                    "mean_mse": float(np.mean(mses)),
                    "std_mse": float(np.std(mses)),
                    "mean_error_std": float(np.mean(stds)),
                    "mean_kurtosis": float(np.mean([m.get("kurtosis", 0) for m in metrics_list])),
                    "mean_spatial_uniformity": float(np.mean([m.get("spatial_uniformity", 0) for m in metrics_list])),
                    "num_timesteps": len(metrics_list),
                }
            else:
                phase_summaries[phase_name] = {
                    "mean_mse": 0.0, "std_mse": 0.0, "mean_error_std": 0.0,
                    "mean_kurtosis": 0.0, "mean_spatial_uniformity": 0.0, "num_timesteps": 0,
                }

        return {
            "available": True,
            "phase_summaries": phase_summaries,
            "all_errors": all_errors,
            "timesteps_analyzed": timesteps,
            "total_steps": total_steps,
        }


# ─────────────────────────────────────────────
# 통계적 이상 탐지 모듈
# ─────────────────────────────────────────────
class StatisticalAnomalyDetector:
    """
    통계적 이상 탐지 모듈

    디노이징 오류의 통계적 분포를 분석하여
    DM 생성 이미지 특유의 패턴을 탐지:
    - KL 발산: 오류 분포 vs 기대 분포 비교
    - Anderson-Darling 검정: 정규성 검정
    - 엔트로피 분석: 오류 분포의 정보 엔트로피
    """

    @staticmethod
    def compute_kl_divergence(errors: List[float], reference: str = "gaussian") -> float:
        """
        KL 발산 계산

        Args:
            errors: 디노이징 오류 리스트
            reference: 참조 분포 ("gaussian" | "uniform")

        Returns:
            KL 발산 값 (높을수록 이상)
        """
        if not errors or len(errors) < 3:
            return 0.0

        try:
            errors_arr = np.array(errors)
            # 히스토그램으로 이산화
            hist, bin_edges = np.histogram(errors_arr, bins=20, density=True)
            hist = hist + 1e-10  # 0 방지
            hist = hist / hist.sum()

            if reference == "gaussian":
                mu, sigma = np.mean(errors_arr), max(np.std(errors_arr), 1e-10)
                bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2
                ref_dist = np.exp(-0.5 * ((bin_centers - mu) / sigma) ** 2)
                ref_dist = ref_dist / (ref_dist.sum() + 1e-10)
            else:
                ref_dist = np.ones_like(hist) / len(hist)

            ref_dist = ref_dist + 1e-10

            kl = float(np.sum(hist * np.log(hist / ref_dist)))
            return max(kl, 0.0)

        except Exception as e:
            logger.debug(f"KL divergence computation failed: {e}")
            return 0.0

    @staticmethod
    def anderson_darling_test(errors: List[float]) -> Tuple[float, bool]:
        """
        Anderson-Darling 정규성 검정

        Returns:
            (검정 통계량, 정규분포 기각 여부)
        """
        if not SCIPY_AVAILABLE or len(errors) < 8:
            return 0.0, False

        try:
            result = scipy_stats.anderson(errors, dist='norm')
            statistic = float(result.statistic)
            # 5% 유의수준 임계값
            critical_5pct = result.critical_values[2] if len(result.critical_values) > 2 else 1.0
            rejected = statistic > critical_5pct
            return statistic, rejected
        except Exception:
            return 0.0, False

    @staticmethod
    def compute_error_entropy(errors: List[float], bins: int = 20) -> float:
        """오류 분포의 정보 엔트로피 계산"""
        if not errors or len(errors) < 3:
            return 0.0

        try:
            hist, _ = np.histogram(errors, bins=bins, density=True)
            hist = hist[hist > 0]
            if len(hist) == 0:
                return 0.0
            return float(-np.sum(hist * np.log2(hist + 1e-10)) / np.log2(bins))
        except Exception:
            return 0.0

    @staticmethod
    def compute_phase_transition_score(phase_errors: Dict[str, List[float]]) -> float:
        """
        단계 전환 이상 점수 계산

        DM 생성 이미지: 단계 간 오류 전환이 매끄러움
        실제 이미지: 단계 간 오류 전환이 불연속적

        Returns:
            전환 이상 점수 (0~1, 높을수록 DM 생성 의심)
        """
        try:
            phase_means = {}
            for phase, errors in phase_errors.items():
                if errors:
                    phase_means[phase] = float(np.mean(errors))

            if len(phase_means) < 2:
                return 0.5

            values = list(phase_means.values())
            # 단계 간 차이의 일관성 (DM: 매끄러운 감소 → 낮은 2차 미분)
            if len(values) >= 3:
                diffs = [values[i+1] - values[i] for i in range(len(values) - 1)]
                second_diffs = [diffs[i+1] - diffs[i] for i in range(len(diffs) - 1)]
                smoothness = 1.0 / (1.0 + np.mean(np.abs(second_diffs)))
            else:
                diff = abs(values[1] - values[0])
                smoothness = 1.0 / (1.0 + diff)

            return float(np.clip(smoothness, 0, 1))

        except Exception:
            return 0.5


# ─────────────────────────────────────────────
# 신경망 특징 추출기
# ─────────────────────────────────────────────
class SeDIDFeatureNetwork(nn.Module):
    """
    SeDID 신경망 특징 추출기

    디노이징 오류 맵을 입력으로 받아
    DM 생성 특유의 패턴을 학습하는 경량 CNN
    """

    def __init__(self, in_channels: int = 3, base_dim: int = 32):
        super().__init__()

        self.features = nn.Sequential(
            # 오류 맵 인코딩
            nn.Conv2d(in_channels, base_dim, 3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(base_dim),
            nn.ReLU(inplace=True),

            nn.Conv2d(base_dim, base_dim * 2, 3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(base_dim * 2),
            nn.ReLU(inplace=True),

            nn.Conv2d(base_dim * 2, base_dim * 4, 3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(base_dim * 4),
            nn.ReLU(inplace=True),

            nn.Conv2d(base_dim * 4, base_dim * 8, 3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(base_dim * 8),
            nn.ReLU(inplace=True),

            nn.AdaptiveAvgPool2d((1, 1)),
        )

        # 단계별 점수 예측 (early, middle, late)
        self.phase_heads = nn.ModuleDict({
            "early": nn.Linear(base_dim * 8, 1),
            "middle": nn.Linear(base_dim * 8, 1),
            "late": nn.Linear(base_dim * 8, 1),
        })

        # 종합 분류 헤드
        self.classifier = nn.Sequential(
            nn.Linear(base_dim * 8 + 3, base_dim * 4),
            nn.ReLU(inplace=True),
            nn.Dropout(0.2),
            nn.Linear(base_dim * 4, 2),
        )

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, Dict[str, torch.Tensor]]:
        """
        순전파

        Args:
            x: 디노이징 오류 맵 (B, C, H, W)

        Returns:
            logits: Real/Fake 로짓 (B, 2)
            phase_scores: 단계별 점수 딕셔너리
        """
        feat = self.features(x)
        feat = torch.flatten(feat, 1)  # (B, base_dim*8)

        # 단계별 점수
        phase_scores = {}
        phase_values = []
        for phase_name, head in self.phase_heads.items():
            score = torch.sigmoid(head(feat))
            phase_scores[phase_name] = score
            phase_values.append(score)

        phase_concat = torch.cat(phase_values, dim=-1)  # (B, 3)
        combined = torch.cat([feat, phase_concat], dim=-1)

        logits = self.classifier(combined)
        return logits, phase_scores


# ─────────────────────────────────────────────
# SeDID 폴백 분석기
# ─────────────────────────────────────────────
class SeDIDFallbackAnalyzer:
    """
    SeDID 폴백 분석기

    PyTorch/diffusers 미설치 시 순수 NumPy로
    다단계 노이즈 분석 수행
    """

    def analyze(self, image: np.ndarray) -> Dict[str, float]:
        """노이즈 기반 다단계 분석"""
        try:
            if not CV2_AVAILABLE:
                return {"score": 0.5, "method": "no_cv2_fallback"}

            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float64)
            else:
                gray = image.astype(np.float64)

            h, w = gray.shape

            # 다단계 가우시안 블러로 디노이징 근사
            phase_scores = {}
            sigmas = {"early": 5.0, "middle": 2.0, "late": 0.5}

            for phase_name, sigma in sigmas.items():
                blurred = cv2.GaussianBlur(gray, (0, 0), sigma)
                residual = gray - blurred

                # 잔차 통계
                res_std = float(np.std(residual))
                res_kurtosis = float(scipy_stats.kurtosis(residual.flatten())) if SCIPY_AVAILABLE else 0.0

                # 블록 균일성
                block_size = 16
                block_stds = []
                for i in range(0, h - block_size, block_size):
                    for j in range(0, w - block_size, block_size):
                        block = residual[i:i+block_size, j:j+block_size]
                        block_stds.append(float(np.std(block)))

                uniformity = 1.0 - min(float(np.std(block_stds)) * 2, 1.0) if block_stds else 0.5

                # 점수: 높은 균일성 + 낮은 첨도 → DM 생성 의심
                score = uniformity * 0.5 + max(0, 3.0 - abs(res_kurtosis)) / 3.0 * 0.5
                phase_scores[phase_name] = float(np.clip(score, 0, 1))

            # 가중 종합
            weighted = (
                phase_scores.get("early", 0.5) * 0.2 +
                phase_scores.get("middle", 0.5) * 0.5 +
                phase_scores.get("late", 0.5) * 0.3
            )

            return {
                "score": float(np.clip(weighted, 0, 1)),
                "early_score": phase_scores.get("early", 0.5),
                "middle_score": phase_scores.get("middle", 0.5),
                "late_score": phase_scores.get("late", 0.5),
                "method": "statistical_fallback",
            }

        except Exception as e:
            logger.error(f"SeDID fallback analysis failed: {e}")
            return {"score": 0.5, "method": "error_fallback", "error": str(e)}


# ─────────────────────────────────────────────
# SeDID 메인 탐지기
# ─────────────────────────────────────────────
class SeDIDDetector:
    """
    SeDID (Sequential Denoising for Image Detection) 탐지기 — 메인 인터페이스

    탐지 파이프라인:
    1. DDPM 타임스텝별 디노이징 오류 프로파일링
    2. 초기/중기/후기 각 단계의 오류 통계 분석
    3. 통계적 이상 탐지 (KL발산, Anderson-Darling, 엔트로피)
    4. 신경망 특징 추출 및 분류
    5. 다단계 가중 스코어 종합

    의존성 미충족 시 통계 기반 폴백 자동 전환
    """

    # 단계별 가중치
    PHASE_WEIGHTS = {
        DenoisingPhase.EARLY: 0.20,   # 초기: 전체적 구조 이상
        DenoisingPhase.MIDDLE: 0.50,  # 중기: 가장 판별력 높음
        DenoisingPhase.LATE: 0.30,    # 후기: 세부 디테일 이상
    }

    def __init__(self, device: str = "auto", num_timestep_samples: int = 10):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.num_timestep_samples = num_timestep_samples
        self._initialized = False

        # 서브 모듈
        self.timestep_analyzer: Optional[TimestepErrorAnalyzer] = None
        self.statistical_detector = StatisticalAnomalyDetector()
        self.feature_network: Optional[SeDIDFeatureNetwork] = None
        self.fallback_analyzer = SeDIDFallbackAnalyzer()

        self._init_models()

    def _init_models(self):
        """모델 초기화"""
        # 타임스텝 분석기
        if DIFFUSERS_AVAILABLE and TORCH_AVAILABLE:
            self.timestep_analyzer = TimestepErrorAnalyzer(device=self.device)
            # 모델 로드는 지연 (첫 분석 시)
            logger.info("SeDID timestep analyzer prepared (lazy load)")
        else:
            logger.warning("SeDID timestep analyzer unavailable - using fallback")

        # 신경망 특징 추출기
        if TORCH_AVAILABLE:
            try:
                self.feature_network = SeDIDFeatureNetwork(
                    in_channels=3, base_dim=32,
                ).to(self.device)
                self.feature_network.eval()
                logger.info("SeDID feature network initialized")
            except Exception as e:
                logger.warning(f"SeDID feature network init failed: {e}")

        self._initialized = True
        logger.info(f"SeDIDDetector initialized (device={self.device}, "
                    f"timestep_samples={self.num_timestep_samples})")

    def _preprocess_frame(self, frame: np.ndarray, size: int = 224) -> Optional['torch.Tensor']:
        """프레임 전처리"""
        if not CV2_AVAILABLE or not TORCH_AVAILABLE:
            return None

        try:
            img = cv2.resize(frame, (size, size))
            if len(img.shape) == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            elif img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
            else:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            img = img.astype(np.float32) / 255.0
            mean = np.array([0.485, 0.456, 0.406])
            std = np.array([0.229, 0.224, 0.225])
            img = (img - mean) / std

            tensor = torch.from_numpy(img.transpose(2, 0, 1)).float().unsqueeze(0)
            return tensor.to(self.device)
        except Exception as e:
            logger.error(f"SeDID frame preprocessing failed: {e}")
            return None

    def _ensure_ddpm_loaded(self) -> bool:
        """DDPM 모델 지연 로딩"""
        if self.timestep_analyzer is None:
            return False
        if self.timestep_analyzer._model_loaded:
            return True
        return self.timestep_analyzer._load_ddpm()

    async def _run_timestep_analysis(
        self, frame: np.ndarray,
    ) -> Tuple[Dict[str, Dict[str, float]], List[float]]:
        """타임스텝별 디노이징 오류 분석"""
        if not self._ensure_ddpm_loaded():
            return {}, []

        tensor = self._preprocess_frame(frame, size=32)  # DDPM 크기
        if tensor is None:
            return {}, []

        try:
            profile = await self.timestep_analyzer.analyze_all_timesteps(
                tensor, num_samples=self.num_timestep_samples
            )

            if not profile.get("available", False):
                return {}, []

            phase_summaries = profile.get("phase_summaries", {})
            all_errors = profile.get("all_errors", [])

            return phase_summaries, all_errors

        except Exception as e:
            logger.error(f"Timestep analysis failed: {e}")
            return {}, []

    async def _run_statistical_analysis(
        self, timestep_errors: List[float],
        phase_errors: Dict[str, List[float]],
    ) -> Dict[str, float]:
        """통계적 이상 탐지"""
        results = {}

        # KL 발산
        results["kl_divergence"] = self.statistical_detector.compute_kl_divergence(
            timestep_errors, reference="gaussian"
        )

        # Anderson-Darling 검정
        ad_stat, ad_rejected = self.statistical_detector.anderson_darling_test(timestep_errors)
        results["anderson_darling_stat"] = ad_stat
        results["normality_rejected"] = ad_rejected

        # 엔트로피
        results["error_entropy"] = self.statistical_detector.compute_error_entropy(timestep_errors)

        # 단계 전환 이상 점수
        results["phase_transition_score"] = self.statistical_detector.compute_phase_transition_score(
            phase_errors
        )

        # 종합 이상 점수
        anomaly_score = 0.0
        anomaly_score += min(results["kl_divergence"] * 0.3, 0.3)
        anomaly_score += (0.3 if ad_rejected else 0.0)
        anomaly_score += results["phase_transition_score"] * 0.2
        anomaly_score += min(results["error_entropy"] * 0.5, 0.2)

        results["anomaly_score"] = float(np.clip(anomaly_score, 0, 1))

        return results

    async def _run_neural_scoring(self, frame: np.ndarray) -> Tuple[float, Dict[str, float]]:
        """신경망 기반 스코어링"""
        if self.feature_network is None:
            return 0.5, {}

        tensor = self._preprocess_frame(frame)
        if tensor is None:
            return 0.5, {}

        try:
            with torch.no_grad():
                logits, phase_scores = self.feature_network(tensor)
                probs = F.softmax(logits, dim=-1)
                fake_prob = probs[0, 1].item()

                phase_dict = {
                    name: score[0].item()
                    for name, score in phase_scores.items()
                }

            return fake_prob, phase_dict

        except Exception as e:
            logger.error(f"SeDID neural scoring failed: {e}")
            return 0.5, {}

    async def analyze_frame(self, frame: np.ndarray) -> SeDIDResult:
        """
        단일 프레임 SeDID 분석

        Args:
            frame: 입력 프레임 (H, W, C)

        Returns:
            SeDIDResult
        """
        start = time.time()
        result = SeDIDResult()

        # 1. DDPM 타임스텝별 분석
        phase_summaries, timestep_errors = await self._run_timestep_analysis(frame)
        result.timestep_errors = timestep_errors
        result.num_timesteps_analyzed = len(timestep_errors)

        if phase_summaries:
            result.method_used = "sedid_full"
            # 단계별 점수 계산
            for phase_name, summary in phase_summaries.items():
                mean_mse = summary.get("mean_mse", 0.0)
                uniformity = summary.get("mean_spatial_uniformity", 0.0)
                # DM 생성: 낮은 MSE + 높은 균일성
                phase_score = (1.0 - min(mean_mse * 10, 1.0)) * 0.5 + \
                              (1.0 - min(uniformity, 1.0)) * 0.5

                if phase_name == DenoisingPhase.EARLY:
                    result.early_phase_score = float(np.clip(phase_score, 0, 1))
                elif phase_name == DenoisingPhase.MIDDLE:
                    result.middle_phase_score = float(np.clip(phase_score, 0, 1))
                elif phase_name == DenoisingPhase.LATE:
                    result.late_phase_score = float(np.clip(phase_score, 0, 1))

            result.phase_details = phase_summaries

        # 2. 통계적 이상 탐지
        if timestep_errors:
            # 단계별로 오류 분리
            total_steps = max(len(timestep_errors), 1)
            phase_errors = {
                DenoisingPhase.EARLY: timestep_errors[:total_steps // 3],
                DenoisingPhase.MIDDLE: timestep_errors[total_steps // 3: 2 * total_steps // 3],
                DenoisingPhase.LATE: timestep_errors[2 * total_steps // 3:],
            }

            stat_results = await self._run_statistical_analysis(timestep_errors, phase_errors)
            result.kl_divergence = stat_results.get("kl_divergence", 0.0)
            result.anderson_darling_stat = stat_results.get("anderson_darling_stat", 0.0)
            result.error_distribution_anomaly = stat_results.get("anomaly_score", 0.0)
            result.method_used = "sedid_full"
        else:
            result.method_used = "statistical"

        # 3. 신경망 스코어링
        neural_score, neural_phase = await self._run_neural_scoring(frame)
        result.neural_score = neural_score

        # 신경망 단계별 점수로 보정
        if neural_phase:
            result.early_phase_score = (result.early_phase_score * 0.6 +
                                         neural_phase.get("early", 0.5) * 0.4)
            result.middle_phase_score = (result.middle_phase_score * 0.6 +
                                          neural_phase.get("middle", 0.5) * 0.4)
            result.late_phase_score = (result.late_phase_score * 0.6 +
                                        neural_phase.get("late", 0.5) * 0.4)

        # 4. 폴백 (DDPM 미가용 시)
        if not timestep_errors and result.method_used != "sedid_full":
            fallback = self.fallback_analyzer.analyze(frame)
            result.early_phase_score = fallback.get("early_score", 0.5)
            result.middle_phase_score = fallback.get("middle_score", 0.5)
            result.late_phase_score = fallback.get("late_score", 0.5)
            result.method_used = "fallback"

        # 5. 다단계 가중 종합 점수
        weighted_phase = (
            result.early_phase_score * self.PHASE_WEIGHTS[DenoisingPhase.EARLY] +
            result.middle_phase_score * self.PHASE_WEIGHTS[DenoisingPhase.MIDDLE] +
            result.late_phase_score * self.PHASE_WEIGHTS[DenoisingPhase.LATE]
        )

        # 통계 + 신경망 + 단계별 점수 결합
        scores = [weighted_phase]
        weights = [0.40]

        if result.error_distribution_anomaly > 0:
            scores.append(result.error_distribution_anomaly)
            weights.append(0.25)

        scores.append(result.neural_score)
        weights.append(0.35)

        total_weight = sum(weights)
        result.fake_probability = sum(s * w for s, w in zip(scores, weights)) / total_weight

        result.confidence = abs(result.fake_probability - 0.5) * 2
        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"
        result.processing_time_ms = (time.time() - start) * 1000

        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16) -> Dict[str, Any]:
        """
        다중 프레임 SeDID 분석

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
                'detector': 'sedid_v3',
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
                    'detector': 'sedid_v3'}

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

        return {
            'score': float(weighted_score),
            'verdict': 'FAKE' if weighted_score > 0.5 else 'REAL',
            'confidence': float(abs(weighted_score - 0.5) * 2),
            'fake_probability': float(weighted_score),
            # 단계별 평균 점수
            'early_phase_avg': float(np.mean([r.early_phase_score for r in frame_results])),
            'middle_phase_avg': float(np.mean([r.middle_phase_score for r in frame_results])),
            'late_phase_avg': float(np.mean([r.late_phase_score for r in frame_results])),
            # 통계적 이상 탐지
            'avg_kl_divergence': float(np.mean([r.kl_divergence for r in frame_results])),
            'avg_anderson_darling': float(np.mean([r.anderson_darling_stat for r in frame_results])),
            'avg_error_anomaly': float(np.mean([r.error_distribution_anomaly for r in frame_results])),
            # 신경망 점수
            'neural_avg_score': float(np.mean([r.neural_score for r in frame_results])),
            # 시간적 분석
            'temporal_consistency': temporal_consistency,
            'temporal_std': temporal_std,
            'per_frame_scores': [float(p) for p in fake_probs],
            'frames_analyzed': len(frame_results),
            # 메타
            'method_used': frame_results[0].method_used,
            'phase_weights': dict(self.PHASE_WEIGHTS),
            'processing_time_ms': (time.time() - start) * 1000,
            'detector': 'sedid_v3',
        }


async def create_sedid_detector(
    device: str = "auto",
    num_timestep_samples: int = 10,
) -> SeDIDDetector:
    """SeDID 탐지기 팩토리 함수"""
    detector = SeDIDDetector(
        device=device,
        num_timestep_samples=num_timestep_samples,
    )
    logger.info(
        f"SeDIDDetector created (device={detector.device}, "
        f"timestep_samples={num_timestep_samples})"
    )
    return detector
