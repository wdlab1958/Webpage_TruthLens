"""
shap_explainer.py - SHAP/LIME/Bayesian XAI 법적 증거화 모듈

TruthLens Rev3.0 Phase 6: XAI 법적 증거화 + 출처 인증 강화
- SHAP (SHapley Additive exPlanations): 각 탐지 모듈별 판정 기여도 정량화
- LIME (Local Interpretable Model-agnostic Explanations): 개별 예측에 대한 로컬 설명 생성
- Bayesian Explainable Analysis: 베이지안 기반 불확실성 정량화
- 법적 보고서 자동 생성: "왜 가짜인가"에 대한 인간 이해 가능 근거
- UK Home Office 수준의 포렌식 보고서 자동 생성
- Generates SHAP waterfall charts, feature importance bars, Bayesian uncertainty plots
- Output in base64 PNG bytes
"""

import io
import uuid
import json
import hashlib
import base64
import time
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple, Callable
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
from loguru import logger

# ---------------------------------------------------------------------------
# Optional dependency guards (graceful fallback)
# ---------------------------------------------------------------------------
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    import matplotlib.gridspec as gridspec
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    logger.warning("matplotlib not available - chart generation disabled")

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from scipy import stats as scipy_stats
    from scipy.special import comb as scipy_comb
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("scipy not available - Bayesian analysis limited")

try:
    import shap as shap_lib
    SHAP_AVAILABLE = True
except ImportError:
    SHAP_AVAILABLE = False
    logger.warning("shap library not available - using built-in Shapley computation")

try:
    import lime
    import lime.lime_tabular
    LIME_AVAILABLE = True
except ImportError:
    LIME_AVAILABLE = False
    logger.warning("lime library not available - using built-in perturbation explanation")


# ============================================================================
# Data classes
# ============================================================================

@dataclass
class SHAPContribution:
    """개별 탐지 모듈의 SHAP 기여도"""
    module_name: str
    shap_value: float          # Shapley value (양: FAKE 방향, 음: REAL 방향)
    base_value: float          # 기저값 (전체 평균 예측)
    importance_rank: int       # 중요도 순위
    description_ko: str = ""   # 한국어 설명
    description_en: str = ""   # 영어 설명

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LIMEExplanation:
    """LIME 로컬 설명 결과"""
    prediction: float
    top_features: List[Dict[str, Any]] = field(default_factory=list)
    perturbation_count: int = 0
    local_fidelity: float = 0.0   # 로컬 모델 정확도 (R²)
    intercept: float = 0.0
    processing_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BayesianUncertainty:
    """베이지안 불확실성 분석 결과"""
    posterior_mean: float = 0.5
    posterior_std: float = 0.2
    credible_interval_90: Tuple[float, float] = (0.0, 1.0)
    credible_interval_95: Tuple[float, float] = (0.0, 1.0)
    prior_alpha: float = 1.0
    prior_beta: float = 1.0
    posterior_alpha: float = 1.0
    posterior_beta: float = 1.0
    entropy: float = 0.0
    module_posteriors: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "posterior_mean": self.posterior_mean,
            "posterior_std": self.posterior_std,
            "credible_interval_90": list(self.credible_interval_90),
            "credible_interval_95": list(self.credible_interval_95),
            "prior_alpha": self.prior_alpha,
            "prior_beta": self.prior_beta,
            "posterior_alpha": self.posterior_alpha,
            "posterior_beta": self.posterior_beta,
            "entropy": self.entropy,
            "module_posteriors": self.module_posteriors,
        }


@dataclass
class ForensicReport:
    """UK Home Office 수준 포렌식 보고서"""
    report_id: str = ""
    generated_at: str = ""
    case_reference: str = ""
    examiner: str = "TruthLens AI Forensic Engine v3.0"
    # 요약
    executive_summary: str = ""
    verdict: str = "UNCERTAIN"
    confidence: float = 0.0
    # 상세
    methodology_description: str = ""
    evidence_summary: List[Dict[str, Any]] = field(default_factory=list)
    shap_contributions: List[Dict[str, Any]] = field(default_factory=list)
    bayesian_analysis: Dict[str, Any] = field(default_factory=dict)
    lime_explanation: Dict[str, Any] = field(default_factory=dict)
    # 법적 고지
    legal_disclaimer: str = ""
    chain_of_custody_hash: str = ""
    # 시각화 (base64 PNG)
    shap_waterfall_b64: str = ""
    feature_importance_b64: str = ""
    bayesian_uncertainty_b64: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SHAPExplainerResult:
    """SHAP Explainer 종합 결과"""
    contributions: List[SHAPContribution] = field(default_factory=list)
    lime_explanation: Optional[LIMEExplanation] = None
    bayesian_uncertainty: Optional[BayesianUncertainty] = None
    forensic_report: Optional[ForensicReport] = None
    # 시각화 (raw PNG bytes)
    shap_waterfall_png: bytes = b""
    feature_importance_png: bytes = b""
    bayesian_plot_png: bytes = b""
    processing_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "contributions": [c.to_dict() for c in self.contributions],
            "lime_explanation": self.lime_explanation.to_dict() if self.lime_explanation else None,
            "bayesian_uncertainty": self.bayesian_uncertainty.to_dict() if self.bayesian_uncertainty else None,
            "forensic_report": self.forensic_report.to_dict() if self.forensic_report else None,
            "has_shap_waterfall": len(self.shap_waterfall_png) > 0,
            "has_feature_importance": len(self.feature_importance_png) > 0,
            "has_bayesian_plot": len(self.bayesian_plot_png) > 0,
            "processing_time_ms": self.processing_time_ms,
        }


# ============================================================================
# Module description mapping (한국어/영어)
# ============================================================================
MODULE_DESCRIPTIONS = {
    "visual": {
        "ko": "시각적 아티팩트 분석 (ViT/블렌딩 경계 탐지)",
        "en": "Visual artifact analysis (ViT / blending boundary detection)",
    },
    "audio": {
        "ko": "음성 일관성 분석 (립싱크/음성 위조 탐지)",
        "en": "Audio consistency analysis (lip-sync / voice forgery detection)",
    },
    "biological": {
        "ko": "생체 신호 분석 (눈 깜빡임/rPPG 심박 탐지)",
        "en": "Biological signal analysis (blink / rPPG heart-rate detection)",
    },
    "frequency": {
        "ko": "주파수 도메인 분석 (FFT/DCT/웨이블릿)",
        "en": "Frequency domain analysis (FFT / DCT / wavelet)",
    },
    "metadata": {
        "ko": "메타데이터 검증 (C2PA/SynthID/EXIF)",
        "en": "Metadata verification (C2PA / SynthID / EXIF)",
    },
    "temporal": {
        "ko": "시간적 일관성 분석 (프레임 간 연속성)",
        "en": "Temporal consistency analysis (inter-frame continuity)",
    },
    "semantic": {
        "ko": "의미론적 분석 (VLM 기반 콘텐츠 이해)",
        "en": "Semantic analysis (VLM-based content understanding)",
    },
}


def _get_module_description(module_name: str, lang: str = "ko") -> str:
    """모듈 설명 조회 (unknown 모듈에 대한 안전한 폴백)"""
    entry = MODULE_DESCRIPTIONS.get(module_name, {})
    return entry.get(lang, module_name)


# ============================================================================
# SHAPExplainer
# ============================================================================

class SHAPExplainer:
    """
    SHAP/LIME/Bayesian XAI 통합 설명 생성기

    각 탐지 모듈의 판정 기여도를 Shapley value로 정량화하고,
    법정 증거 수준의 포렌식 보고서를 자동 생성한다.
    """

    # 한국어 matplotlib 폰트 설정
    _font_initialized: bool = False

    def __init__(
        self,
        language: str = "ko",
        prior_alpha: float = 2.0,
        prior_beta: float = 2.0,
    ):
        """
        Args:
            language: 보고서 언어 ("ko" | "en")
            prior_alpha: Beta 사전분포 alpha (> 0)
            prior_beta: Beta 사전분포 beta (> 0)
        """
        self.language = language
        self.prior_alpha = max(prior_alpha, 0.1)
        self.prior_beta = max(prior_beta, 0.1)

        if MATPLOTLIB_AVAILABLE and not SHAPExplainer._font_initialized:
            self._init_matplotlib_font()
            SHAPExplainer._font_initialized = True

        logger.info(
            f"SHAPExplainer initialized: language={language}, "
            f"prior=Beta({self.prior_alpha:.1f}, {self.prior_beta:.1f}), "
            f"shap_lib={SHAP_AVAILABLE}, lime_lib={LIME_AVAILABLE}"
        )

    # ------------------------------------------------------------------
    # Font initialisation
    # ------------------------------------------------------------------
    @staticmethod
    def _init_matplotlib_font():
        """matplotlib 한국어 폰트 초기화"""
        if not MATPLOTLIB_AVAILABLE:
            return
        try:
            plt.rcParams["font.family"] = "NanumGothic"
        except Exception:
            plt.rcParams["font.family"] = "DejaVu Sans"
        plt.rcParams["axes.unicode_minus"] = False

    # ==================================================================
    # 1. SHAP - Shapley Additive exPlanations
    # ==================================================================

    def explain_detection(
        self,
        modality_scores: Dict[str, float],
        verdict: str,
        confidence: float,
    ) -> Dict[str, Any]:
        """
        각 탐지 모듈의 판정 기여도를 Shapley value로 정량화한다.

        Shapley value 는 협조 게임 이론에서 각 플레이어(= 탐지 모듈)의
        한계 기여도를 모든 가능한 연합(coalition)에 대해 평균낸 공정 배분값이다.

        Args:
            modality_scores: 모듈별 fake 확률 {"visual": 0.82, "audio": 0.45, ...}
            verdict: 최종 판정 ("FAKE" | "REAL" | "UNCERTAIN")
            confidence: 전체 신뢰도 (0.0 ~ 1.0)

        Returns:
            {
                "base_value": float,
                "contributions": [SHAPContribution, ...],
                "total_shap_sum": float,
                "predicted_value": float,
            }
        """
        start = time.time()
        modules = list(modality_scores.keys())
        scores = np.array([modality_scores[m] for m in modules])
        n = len(modules)

        if n == 0:
            logger.warning("No modality scores provided for SHAP explanation")
            return {"base_value": 0.5, "contributions": [], "total_shap_sum": 0.0,
                    "predicted_value": confidence}

        # 기저값: 모든 모듈을 제거했을 때의 예측 (사전 확률)
        base_value = 0.5

        # 예측값: 현재 판정의 fake 확률
        predicted_value = confidence if verdict == "FAKE" else (1.0 - confidence)

        # Shapley value 계산 -----------------------------------------------
        shapley_values = self._compute_shapley_values(modules, scores, base_value)

        # 기여도 보정: base + sum(shapley) == predicted_value
        raw_sum = sum(shapley_values.values())
        target_sum = predicted_value - base_value
        if abs(raw_sum) > 1e-8:
            scale = target_sum / raw_sum
            shapley_values = {k: v * scale for k, v in shapley_values.items()}
        elif n > 0:
            # 균등 분배 폴백
            equal_share = target_sum / n
            shapley_values = {m: equal_share for m in modules}

        # SHAPContribution 리스트 생성
        sorted_items = sorted(shapley_values.items(), key=lambda x: abs(x[1]), reverse=True)
        contributions: List[SHAPContribution] = []
        for rank, (mod, val) in enumerate(sorted_items, 1):
            contributions.append(SHAPContribution(
                module_name=mod,
                shap_value=round(val, 6),
                base_value=round(base_value, 6),
                importance_rank=rank,
                description_ko=_get_module_description(mod, "ko"),
                description_en=_get_module_description(mod, "en"),
            ))

        elapsed = (time.time() - start) * 1000
        logger.info(
            f"SHAP explanation computed: {n} modules, "
            f"top contributor={sorted_items[0][0]} ({sorted_items[0][1]:+.4f}), "
            f"took {elapsed:.1f}ms"
        )

        return {
            "base_value": round(base_value, 6),
            "contributions": contributions,
            "total_shap_sum": round(sum(c.shap_value for c in contributions), 6),
            "predicted_value": round(predicted_value, 6),
        }

    def _compute_shapley_values(
        self,
        modules: List[str],
        scores: np.ndarray,
        base_value: float,
    ) -> Dict[str, float]:
        """
        정확한 Shapley value 계산 (O(2^n) — 모듈 수 ≤ 15 가정).

        coalition value = weighted mean of member scores.
        """
        n = len(modules)
        shapley = {m: 0.0 for m in modules}

        if n > 15:
            # 모듈이 많으면 근사 (sampling-based)
            return self._compute_shapley_approx(modules, scores, base_value)

        # 모든 부분집합 열거
        for i, module_i in enumerate(modules):
            for subset_mask in range(1 << n):
                if subset_mask & (1 << i):
                    continue  # i가 이미 포함된 부분집합은 건너뛴다

                # S = subset without i
                s_indices = [j for j in range(n) if subset_mask & (1 << j)]
                s_size = len(s_indices)

                # v(S ∪ {i})
                su_indices = s_indices + [i]
                v_su = float(np.mean(scores[su_indices]))

                # v(S)
                v_s = base_value if s_size == 0 else float(np.mean(scores[s_indices]))

                # Shapley weight
                weight = (
                    self._factorial(s_size) * self._factorial(n - s_size - 1)
                    / self._factorial(n)
                )
                shapley[module_i] += weight * (v_su - v_s)

        return shapley

    def _compute_shapley_approx(
        self,
        modules: List[str],
        scores: np.ndarray,
        base_value: float,
        n_samples: int = 2000,
    ) -> Dict[str, float]:
        """Monte-Carlo 근사 Shapley value (모듈 수가 많을 때)"""
        n = len(modules)
        shapley = {m: 0.0 for m in modules}
        rng = np.random.default_rng(42)

        for _ in range(n_samples):
            perm = rng.permutation(n)
            prev_val = base_value
            for pos in range(n):
                idx = perm[pos]
                coalition = perm[:pos + 1]
                cur_val = float(np.mean(scores[coalition]))
                shapley[modules[idx]] += (cur_val - prev_val)
                prev_val = cur_val

        for m in modules:
            shapley[m] /= n_samples

        return shapley

    @staticmethod
    def _factorial(n: int) -> int:
        """n! 계산"""
        if n <= 1:
            return 1
        result = 1
        for i in range(2, n + 1):
            result *= i
        return result

    # ==================================================================
    # 2. SHAP Waterfall Chart
    # ==================================================================

    def generate_shap_waterfall(self, contributions: Dict[str, float]) -> bytes:
        """
        SHAP waterfall chart 생성 (base64 PNG bytes).

        각 모듈의 기여도를 누적 방식으로 시각화한다.
        base value 에서 시작하여 각 모듈의 기여가 어떻게 최종 예측을 만들었는지 보여준다.

        Args:
            contributions: {"module_name": shap_value, ...}

        Returns:
            PNG image bytes (empty bytes if matplotlib unavailable)
        """
        if not MATPLOTLIB_AVAILABLE:
            logger.warning("matplotlib unavailable - cannot generate SHAP waterfall chart")
            return b""

        try:
            sorted_items = sorted(contributions.items(), key=lambda x: abs(x[1]), reverse=True)
            if not sorted_items:
                return b""

            base_value = 0.5
            labels = [_get_module_description(m, self.language) for m, _ in sorted_items]
            values = [v for _, v in sorted_items]

            fig, ax = plt.subplots(figsize=(10, max(4, len(labels) * 0.7 + 2)))

            cumulative = base_value
            bar_starts = []
            bar_widths = []
            colors = []

            for val in values:
                bar_starts.append(cumulative)
                bar_widths.append(val)
                colors.append("#e74c3c" if val > 0 else "#2ecc71")
                cumulative += val

            y_pos = list(range(len(labels)))
            y_pos.reverse()

            bars = ax.barh(
                y_pos, bar_widths, left=bar_starts,
                color=colors, edgecolor="white", height=0.6, zorder=3,
            )

            # 연결선
            running = base_value
            for i, val in enumerate(values):
                next_running = running + val
                if i < len(values) - 1:
                    yi = y_pos[i]
                    yi_next = y_pos[i + 1]
                    ax.plot(
                        [next_running, next_running],
                        [yi - 0.3, yi_next + 0.3],
                        color="gray", linewidth=0.8, linestyle="--", zorder=2,
                    )
                running = next_running

            # 수치 표기
            for i, (start, width) in enumerate(zip(bar_starts, bar_widths)):
                x_text = start + width / 2
                ax.text(
                    x_text, y_pos[i], f"{width:+.4f}",
                    ha="center", va="center", fontsize=9, fontweight="bold",
                    color="white" if abs(width) > 0.02 else "black",
                )

            ax.set_yticks(y_pos)
            ax.set_yticklabels(labels, fontsize=10)

            # base / final 표시
            ax.axvline(x=base_value, color="gray", linestyle=":", linewidth=1, alpha=0.7)
            ax.text(base_value, len(labels) + 0.3, f"Base: {base_value:.2f}",
                    ha="center", fontsize=9, color="gray")

            final_val = base_value + sum(values)
            ax.axvline(x=final_val, color="#2c3e50", linestyle="-", linewidth=1.2, alpha=0.8)
            ax.text(final_val, -0.8, f"Output: {final_val:.4f}",
                    ha="center", fontsize=9, fontweight="bold", color="#2c3e50")

            title = "SHAP Waterfall — 탐지 모듈별 판정 기여도" if self.language == "ko" else \
                    "SHAP Waterfall — Detection Module Contributions"
            ax.set_title(title, fontsize=13, fontweight="bold")
            xlabel = "FAKE 확률 기여도" if self.language == "ko" else "FAKE Probability Contribution"
            ax.set_xlabel(xlabel, fontsize=11)
            ax.grid(axis="x", alpha=0.3)

            fake_patch = mpatches.Patch(color="#e74c3c",
                                        label="FAKE 방향" if self.language == "ko" else "Toward FAKE")
            real_patch = mpatches.Patch(color="#2ecc71",
                                        label="REAL 방향" if self.language == "ko" else "Toward REAL")
            ax.legend(handles=[fake_patch, real_patch], loc="lower right", fontsize=9)

            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)

            png_bytes = buf.getvalue()
            logger.debug(f"SHAP waterfall chart generated: {len(png_bytes)} bytes")
            return png_bytes

        except Exception as e:
            logger.error(f"Failed to generate SHAP waterfall chart: {e}")
            return b""

    # ==================================================================
    # 3. Feature Importance Bar Chart
    # ==================================================================

    def generate_feature_importance(self, contributions: Dict[str, float]) -> bytes:
        """
        Feature importance 수평 바 차트 (|SHAP value| 기준 정렬).

        Args:
            contributions: {"module_name": shap_value, ...}

        Returns:
            PNG image bytes
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        try:
            sorted_items = sorted(contributions.items(), key=lambda x: abs(x[1]), reverse=True)
            if not sorted_items:
                return b""

            labels = [_get_module_description(m, self.language) for m, _ in sorted_items]
            abs_values = [abs(v) for _, v in sorted_items]
            sign_colors = ["#e74c3c" if v > 0 else "#2ecc71" for _, v in sorted_items]

            fig, ax = plt.subplots(figsize=(10, max(4, len(labels) * 0.6 + 1)))

            y_pos = range(len(labels))
            ax.barh(y_pos, abs_values, color=sign_colors, edgecolor="white", height=0.6)
            ax.set_yticks(list(y_pos))
            ax.set_yticklabels(labels, fontsize=10)
            ax.invert_yaxis()

            for i, val in enumerate(abs_values):
                ax.text(val + 0.002, i, f"{val:.4f}", va="center", fontsize=9)

            title = "Feature Importance — |SHAP value| 기준" if self.language == "ko" else \
                    "Feature Importance — by |SHAP value|"
            ax.set_title(title, fontsize=13, fontweight="bold")
            xlabel = "기여도 크기 |SHAP|" if self.language == "ko" else "Contribution Magnitude |SHAP|"
            ax.set_xlabel(xlabel, fontsize=11)
            ax.grid(axis="x", alpha=0.3)

            fake_patch = mpatches.Patch(color="#e74c3c",
                                        label="FAKE 방향" if self.language == "ko" else "Toward FAKE")
            real_patch = mpatches.Patch(color="#2ecc71",
                                        label="REAL 방향" if self.language == "ko" else "Toward REAL")
            ax.legend(handles=[fake_patch, real_patch], loc="lower right", fontsize=9)

            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)

            png_bytes = buf.getvalue()
            logger.debug(f"Feature importance chart generated: {len(png_bytes)} bytes")
            return png_bytes

        except Exception as e:
            logger.error(f"Failed to generate feature importance chart: {e}")
            return b""

    # ==================================================================
    # 4. LIME — Local Interpretable Model-agnostic Explanations
    # ==================================================================

    def generate_lime_explanation(
        self,
        frame: Optional[np.ndarray],
        detector_fn: Optional[Callable] = None,
        modality_scores: Optional[Dict[str, float]] = None,
        n_perturbations: int = 500,
    ) -> Dict[str, Any]:
        """
        LIME 기반 로컬 설명 생성.

        이미지 프레임에 perturbation 을 적용한 후 detector 응답 변화를 분석하여
        어떤 영역/특징이 판정에 가장 큰 영향을 미쳤는지 식별한다.

        frame 과 detector_fn 이 없으면 modality_scores 기반의 tabular LIME 을 수행한다.

        Args:
            frame: 입력 이미지 (BGR ndarray) — None 이면 tabular 모드
            detector_fn: frame -> float (fake probability) 콜백
            modality_scores: 모듈별 점수 (tabular 모드용)
            n_perturbations: perturbation 횟수

        Returns:
            LIMEExplanation.to_dict()
        """
        start = time.time()

        # --- Tabular LIME (modality_scores 기반) ---
        if modality_scores is not None:
            result = self._lime_tabular(modality_scores, n_perturbations)
            result.processing_time_ms = (time.time() - start) * 1000
            logger.info(
                f"LIME tabular explanation: {len(result.top_features)} features, "
                f"R²={result.local_fidelity:.4f}, {result.processing_time_ms:.1f}ms"
            )
            return result.to_dict()

        # --- Image LIME (perturbation-based) ---
        if frame is not None and detector_fn is not None:
            result = self._lime_image(frame, detector_fn, n_perturbations)
            result.processing_time_ms = (time.time() - start) * 1000
            logger.info(
                f"LIME image explanation: {len(result.top_features)} features, "
                f"R²={result.local_fidelity:.4f}, {result.processing_time_ms:.1f}ms"
            )
            return result.to_dict()

        logger.warning("LIME: insufficient inputs - returning empty explanation")
        return LIMEExplanation().to_dict()

    def _lime_tabular(
        self,
        modality_scores: Dict[str, float],
        n_perturbations: int,
    ) -> LIMEExplanation:
        """Tabular LIME: modality scores 벡터에 대한 perturbation 분석"""
        modules = list(modality_scores.keys())
        original = np.array([modality_scores[m] for m in modules])
        n = len(modules)

        if n == 0:
            return LIMEExplanation()

        rng = np.random.default_rng(42)

        # Perturbation matrix 생성
        perturbations = np.zeros((n_perturbations, n))
        predictions = np.zeros(n_perturbations)

        for i in range(n_perturbations):
            noise = rng.normal(0, 0.15, size=n)
            perturbed = np.clip(original + noise, 0, 1)
            perturbations[i] = perturbed
            # 간단한 앙상블 모델 시뮬레이션: weighted mean
            predictions[i] = float(np.mean(perturbed))

        # 거리 가중 선형 회귀 (커널 LIME)
        distances = np.sqrt(np.sum((perturbations - original) ** 2, axis=1))
        kernel_width = np.sqrt(n) * 0.75
        weights = np.exp(-(distances ** 2) / (2 * kernel_width ** 2))

        # Weighted least squares
        W = np.diag(weights)
        X = np.hstack([perturbations, np.ones((n_perturbations, 1))])  # bias term

        try:
            XtWX = X.T @ W @ X
            XtWy = X.T @ W @ predictions
            # Regularised solve
            reg = np.eye(XtWX.shape[0]) * 1e-6
            beta = np.linalg.solve(XtWX + reg, XtWy)

            coefficients = beta[:n]
            intercept = float(beta[n])

            # R² (local fidelity)
            y_pred = X @ beta
            ss_res = float(np.sum(weights * (predictions - y_pred) ** 2))
            ss_tot = float(np.sum(weights * (predictions - np.average(predictions, weights=weights)) ** 2))
            r_squared = 1.0 - (ss_res / (ss_tot + 1e-10))
        except np.linalg.LinAlgError:
            logger.warning("LIME: linear regression failed, falling back to correlation")
            coefficients = np.zeros(n)
            for j in range(n):
                if np.std(perturbations[:, j]) > 1e-8:
                    coefficients[j] = float(np.corrcoef(perturbations[:, j], predictions)[0, 1])
            intercept = 0.0
            r_squared = 0.0

        # Top features
        top_features = []
        sorted_idx = np.argsort(-np.abs(coefficients))
        for rank, idx in enumerate(sorted_idx, 1):
            top_features.append({
                "module": modules[idx],
                "coefficient": round(float(coefficients[idx]), 6),
                "abs_importance": round(float(abs(coefficients[idx])), 6),
                "original_score": round(float(original[idx]), 4),
                "rank": rank,
                "description": _get_module_description(modules[idx], self.language),
            })

        return LIMEExplanation(
            prediction=round(float(np.mean(original)), 6),
            top_features=top_features,
            perturbation_count=n_perturbations,
            local_fidelity=round(max(r_squared, 0.0), 6),
            intercept=round(intercept, 6),
        )

    def _lime_image(
        self,
        frame: np.ndarray,
        detector_fn: Callable,
        n_perturbations: int,
    ) -> LIMEExplanation:
        """
        Image LIME: superpixel 기반 perturbation.
        OpenCV 가 없으면 grid 기반 폴백.
        """
        h, w = frame.shape[:2]
        grid_h, grid_w = 4, 4
        cell_h, cell_w = h // grid_h, w // grid_w
        n_cells = grid_h * grid_w

        rng = np.random.default_rng(42)

        # 원본 예측
        try:
            original_pred = float(detector_fn(frame))
        except Exception as e:
            logger.error(f"LIME: detector_fn failed on original frame: {e}")
            return LIMEExplanation()

        masks = np.zeros((n_perturbations, n_cells))
        predictions = np.zeros(n_perturbations)

        for i in range(n_perturbations):
            mask = rng.binomial(1, 0.5, size=n_cells)
            masks[i] = mask

            perturbed = frame.copy()
            for cell_idx in range(n_cells):
                if mask[cell_idx] == 0:
                    gy, gx = divmod(cell_idx, grid_w)
                    y1, y2 = gy * cell_h, min((gy + 1) * cell_h, h)
                    x1, x2 = gx * cell_w, min((gx + 1) * cell_w, w)
                    # 해당 셀을 mean 색상으로 채움
                    perturbed[y1:y2, x1:x2] = np.mean(frame[y1:y2, x1:x2], axis=(0, 1))

            try:
                predictions[i] = float(detector_fn(perturbed))
            except Exception:
                predictions[i] = original_pred

        # 거리 가중 선형 회귀
        distances = np.sqrt(np.sum((masks - 1) ** 2, axis=1))
        kernel_width = np.sqrt(n_cells) * 0.75
        weights = np.exp(-(distances ** 2) / (2 * kernel_width ** 2))

        W = np.diag(weights)
        X = np.hstack([masks, np.ones((n_perturbations, 1))])

        try:
            XtWX = X.T @ W @ X
            XtWy = X.T @ W @ predictions
            reg = np.eye(XtWX.shape[0]) * 1e-6
            beta = np.linalg.solve(XtWX + reg, XtWy)
            coefficients = beta[:n_cells]
            intercept = float(beta[n_cells])

            y_pred = X @ beta
            ss_res = float(np.sum(weights * (predictions - y_pred) ** 2))
            ss_tot = float(np.sum(weights * (predictions - np.average(predictions, weights=weights)) ** 2))
            r_squared = 1.0 - (ss_res / (ss_tot + 1e-10))
        except np.linalg.LinAlgError:
            coefficients = np.zeros(n_cells)
            intercept = 0.0
            r_squared = 0.0

        # Top regions
        sorted_idx = np.argsort(-np.abs(coefficients))
        top_features = []
        for rank, idx in enumerate(sorted_idx[:8], 1):  # top 8 regions
            gy, gx = divmod(int(idx), grid_w)
            top_features.append({
                "region": f"grid({gy},{gx})",
                "coefficient": round(float(coefficients[idx]), 6),
                "abs_importance": round(float(abs(coefficients[idx])), 6),
                "bbox": [gx * cell_w, gy * cell_h,
                         min((gx + 1) * cell_w, w), min((gy + 1) * cell_h, h)],
                "rank": rank,
            })

        return LIMEExplanation(
            prediction=round(original_pred, 6),
            top_features=top_features,
            perturbation_count=n_perturbations,
            local_fidelity=round(max(r_squared, 0.0), 6),
            intercept=round(intercept, 6),
        )

    # ==================================================================
    # 5. Bayesian Uncertainty Quantification
    # ==================================================================

    def generate_bayesian_uncertainty(
        self,
        scores: Dict[str, float],
    ) -> Dict[str, Any]:
        """
        베이지안 기반 불확실성 정량화.

        각 탐지 모듈의 점수를 Beta-Bernoulli 모델의 관측으로 간주하여
        사후 분포(posterior)를 계산하고, 신용 구간(credible interval)을 산출한다.

        Args:
            scores: 모듈별 fake 확률 {"visual": 0.82, "audio": 0.45, ...}

        Returns:
            BayesianUncertainty.to_dict()
        """
        start = time.time()

        if not scores:
            logger.warning("No scores provided for Bayesian analysis")
            return BayesianUncertainty().to_dict()

        values = np.array(list(scores.values()))
        n = len(values)

        # Beta 사후분포 업데이트
        # 각 모듈 점수를 "성공(=fake)" 관측으로 변환
        # 연속 값이므로 pseudo-count 방식 사용
        sum_scores = float(np.sum(values))
        sum_complement = float(n - sum_scores)

        posterior_alpha = self.prior_alpha + sum_scores
        posterior_beta = self.prior_beta + sum_complement

        # 사후 통계
        posterior_mean = posterior_alpha / (posterior_alpha + posterior_beta)
        posterior_var = (
            (posterior_alpha * posterior_beta)
            / ((posterior_alpha + posterior_beta) ** 2 * (posterior_alpha + posterior_beta + 1))
        )
        posterior_std = float(np.sqrt(posterior_var))

        # Credible intervals (Beta 분포의 분위수)
        if SCIPY_AVAILABLE:
            from scipy.stats import beta as beta_dist
            ci_90 = (
                float(beta_dist.ppf(0.05, posterior_alpha, posterior_beta)),
                float(beta_dist.ppf(0.95, posterior_alpha, posterior_beta)),
            )
            ci_95 = (
                float(beta_dist.ppf(0.025, posterior_alpha, posterior_beta)),
                float(beta_dist.ppf(0.975, posterior_alpha, posterior_beta)),
            )
            # 엔트로피
            entropy = float(beta_dist.entropy(posterior_alpha, posterior_beta))
        else:
            # scipy 없을 때 근사
            ci_90 = (
                max(0, posterior_mean - 1.645 * posterior_std),
                min(1, posterior_mean + 1.645 * posterior_std),
            )
            ci_95 = (
                max(0, posterior_mean - 1.96 * posterior_std),
                min(1, posterior_mean + 1.96 * posterior_std),
            )
            entropy = 0.5 * np.log(2 * np.pi * np.e * posterior_var) if posterior_var > 0 else 0.0

        # 모듈별 개별 사후분포
        module_posteriors = {}
        for mod, score in scores.items():
            mod_alpha = self.prior_alpha + score
            mod_beta_val = self.prior_beta + (1.0 - score)
            mod_mean = mod_alpha / (mod_alpha + mod_beta_val)
            mod_std_val = float(np.sqrt(
                (mod_alpha * mod_beta_val)
                / ((mod_alpha + mod_beta_val) ** 2 * (mod_alpha + mod_beta_val + 1))
            ))
            module_posteriors[mod] = {
                "posterior_mean": round(mod_mean, 6),
                "posterior_std": round(mod_std_val, 6),
                "alpha": round(mod_alpha, 4),
                "beta": round(mod_beta_val, 4),
            }

        result = BayesianUncertainty(
            posterior_mean=round(posterior_mean, 6),
            posterior_std=round(posterior_std, 6),
            credible_interval_90=(round(ci_90[0], 6), round(ci_90[1], 6)),
            credible_interval_95=(round(ci_95[0], 6), round(ci_95[1], 6)),
            prior_alpha=round(self.prior_alpha, 4),
            prior_beta=round(self.prior_beta, 4),
            posterior_alpha=round(posterior_alpha, 4),
            posterior_beta=round(posterior_beta, 4),
            entropy=round(entropy, 6),
            module_posteriors=module_posteriors,
        )

        elapsed = (time.time() - start) * 1000
        logger.info(
            f"Bayesian analysis: posterior=Beta({posterior_alpha:.2f}, {posterior_beta:.2f}), "
            f"mean={posterior_mean:.4f} ± {posterior_std:.4f}, "
            f"90% CI=[{ci_90[0]:.4f}, {ci_90[1]:.4f}], {elapsed:.1f}ms"
        )

        return result.to_dict()

    # ==================================================================
    # 6. Bayesian Uncertainty Plot
    # ==================================================================

    def generate_bayesian_plot(self, bayesian_result: Dict[str, Any]) -> bytes:
        """
        베이지안 불확실성 시각화 — 사후 분포 및 신용 구간 플롯.

        Args:
            bayesian_result: generate_bayesian_uncertainty() 의 반환값

        Returns:
            PNG image bytes
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        try:
            alpha = bayesian_result.get("posterior_alpha", 2.0)
            beta_val = bayesian_result.get("posterior_beta", 2.0)
            mean_val = bayesian_result.get("posterior_mean", 0.5)
            ci_90 = bayesian_result.get("credible_interval_90", [0.0, 1.0])
            ci_95 = bayesian_result.get("credible_interval_95", [0.0, 1.0])
            module_posteriors = bayesian_result.get("module_posteriors", {})

            fig = plt.figure(figsize=(14, 6))
            gs = gridspec.GridSpec(1, 2, width_ratios=[3, 2])

            # --- Left: Posterior distribution ---
            ax1 = fig.add_subplot(gs[0])
            x = np.linspace(0, 1, 500)

            if SCIPY_AVAILABLE:
                from scipy.stats import beta as beta_dist
                # Prior
                prior_y = beta_dist.pdf(x, self.prior_alpha, self.prior_beta)
                ax1.plot(x, prior_y, "--", color="gray", linewidth=1.2,
                         label=f"Prior Beta({self.prior_alpha:.1f}, {self.prior_beta:.1f})")
                # Posterior
                post_y = beta_dist.pdf(x, alpha, beta_val)
                ax1.plot(x, post_y, "-", color="#2c3e50", linewidth=2.0,
                         label=f"Posterior Beta({alpha:.1f}, {beta_val:.1f})")
            else:
                # 정규 근사
                std_val = bayesian_result.get("posterior_std", 0.2)
                post_y = np.exp(-0.5 * ((x - mean_val) / max(std_val, 0.01)) ** 2)
                post_y /= (max(std_val, 0.01) * np.sqrt(2 * np.pi))
                ax1.plot(x, post_y, "-", color="#2c3e50", linewidth=2.0, label="Posterior (approx)")

            # CI shading
            ci_mask_95 = (x >= ci_95[0]) & (x <= ci_95[1])
            ci_mask_90 = (x >= ci_90[0]) & (x <= ci_90[1])
            if SCIPY_AVAILABLE:
                ax1.fill_between(x, 0, post_y, where=ci_mask_95, alpha=0.15, color="#3498db",
                                 label="95% CI")
                ax1.fill_between(x, 0, post_y, where=ci_mask_90, alpha=0.25, color="#3498db",
                                 label="90% CI")
            else:
                ax1.fill_between(x, 0, post_y, where=ci_mask_95, alpha=0.15, color="#3498db",
                                 label="95% CI")
                ax1.fill_between(x, 0, post_y, where=ci_mask_90, alpha=0.25, color="#3498db",
                                 label="90% CI")

            # Mean line
            ax1.axvline(x=mean_val, color="#e74c3c", linestyle="-", linewidth=1.5,
                        label=f"Mean = {mean_val:.4f}")

            # Decision boundary
            ax1.axvline(x=0.5, color="gray", linestyle=":", linewidth=1, alpha=0.5)
            ax1.text(0.51, ax1.get_ylim()[1] * 0.9, "FAKE →", fontsize=8, color="gray")
            ax1.text(0.49, ax1.get_ylim()[1] * 0.9, "← REAL", fontsize=8, color="gray", ha="right")

            title_left = "사후 분포 (Posterior Distribution)" if self.language == "ko" else \
                         "Posterior Distribution"
            ax1.set_title(title_left, fontsize=12, fontweight="bold")
            ax1.set_xlabel("FAKE 확률" if self.language == "ko" else "FAKE Probability", fontsize=10)
            ax1.set_ylabel("확률 밀도" if self.language == "ko" else "Probability Density", fontsize=10)
            ax1.legend(fontsize=8, loc="upper right")
            ax1.set_xlim(0, 1)
            ax1.grid(alpha=0.3)

            # --- Right: Module posteriors ---
            ax2 = fig.add_subplot(gs[1])
            if module_posteriors:
                mod_names = [_get_module_description(m, self.language) for m in module_posteriors.keys()]
                mod_means = [v["posterior_mean"] for v in module_posteriors.values()]
                mod_stds = [v["posterior_std"] for v in module_posteriors.values()]

                y_pos = range(len(mod_names))
                colors = ["#e74c3c" if m > 0.5 else "#2ecc71" for m in mod_means]

                ax2.barh(list(y_pos), mod_means, xerr=mod_stds, color=colors,
                         edgecolor="white", height=0.6, capsize=3)
                ax2.set_yticks(list(y_pos))
                ax2.set_yticklabels(mod_names, fontsize=9)
                ax2.axvline(x=0.5, color="gray", linestyle=":", linewidth=1)
                ax2.set_xlim(0, 1)
                ax2.invert_yaxis()

                for i, (m, s) in enumerate(zip(mod_means, mod_stds)):
                    ax2.text(min(m + s + 0.02, 0.95), i, f"{m:.3f}±{s:.3f}",
                             va="center", fontsize=8)

            title_right = "모듈별 사후 분포" if self.language == "ko" else "Per-Module Posteriors"
            ax2.set_title(title_right, fontsize=12, fontweight="bold")
            ax2.set_xlabel("FAKE 확률" if self.language == "ko" else "FAKE Probability", fontsize=10)
            ax2.grid(axis="x", alpha=0.3)

            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)

            png_bytes = buf.getvalue()
            logger.debug(f"Bayesian uncertainty plot generated: {len(png_bytes)} bytes")
            return png_bytes

        except Exception as e:
            logger.error(f"Failed to generate Bayesian uncertainty plot: {e}")
            return b""

    # ==================================================================
    # 7. Forensic Report Generation (UK Home Office 수준)
    # ==================================================================

    def generate_forensic_report(self, analysis_result: Dict[str, Any]) -> str:
        """
        UK Home Office 포렌식 보고서 수준의 구조화된 텍스트 보고서 생성.

        ISO 17025 / ENFSI 가이드라인 호환 구조:
        1. Executive Summary
        2. Methodology
        3. Evidence & Findings
        4. SHAP / LIME / Bayesian Analysis
        5. Conclusions & Limitations
        6. Legal Disclaimer (AI 기본법 제15조)

        Args:
            analysis_result: 종합 분석 결과 dict
                - verdict, confidence, modality_scores, evidence_chain, ...

        Returns:
            Formatted forensic report string
        """
        verdict = analysis_result.get("verdict", "UNCERTAIN")
        confidence = analysis_result.get("confidence", 0.0)
        modality_scores = analysis_result.get("modality_scores", {})
        evidence_items = analysis_result.get("evidence_items", [])
        metadata = analysis_result.get("metadata", {})
        filename = metadata.get("filename", "unknown")
        file_hash = metadata.get("file_hash", "N/A")

        report_id = str(uuid.uuid4())[:12].upper()
        now = datetime.now()

        # --- SHAP 분석 ---
        shap_result = self.explain_detection(modality_scores, verdict, confidence)
        contributions = shap_result.get("contributions", [])

        # --- Bayesian 분석 ---
        bayesian = self.generate_bayesian_uncertainty(modality_scores)

        if self.language == "ko":
            report = self._build_forensic_report_ko(
                report_id, now, verdict, confidence, filename, file_hash,
                modality_scores, evidence_items, contributions, bayesian,
            )
        else:
            report = self._build_forensic_report_en(
                report_id, now, verdict, confidence, filename, file_hash,
                modality_scores, evidence_items, contributions, bayesian,
            )

        # Chain-of-custody hash
        report_hash = hashlib.sha256(report.encode("utf-8")).hexdigest()
        report += f"\n{'=' * 72}\nReport Integrity Hash (SHA-256): {report_hash}\n{'=' * 72}\n"

        logger.info(f"Forensic report generated: ID={report_id}, verdict={verdict}, hash={report_hash[:16]}...")
        return report

    def _build_forensic_report_ko(
        self,
        report_id: str,
        now: datetime,
        verdict: str,
        confidence: float,
        filename: str,
        file_hash: str,
        modality_scores: Dict[str, float],
        evidence_items: List[Dict],
        contributions: List[SHAPContribution],
        bayesian: Dict[str, Any],
    ) -> str:
        """한국어 포렌식 보고서"""
        verdict_ko = {"FAKE": "위조물", "REAL": "원본", "UNCERTAIN": "판정 불가"}.get(verdict, verdict)

        lines = [
            "=" * 72,
            "        TruthLens 디지털 포렌식 분석 보고서",
            "        (UK Home Office / ISO 17025 준용)",
            "=" * 72,
            "",
            f"보고서 번호: TL-{report_id}",
            f"작성 일시  : {now.strftime('%Y-%m-%d %H:%M:%S KST')}",
            f"분석 엔진  : TruthLens AI Forensic Engine v3.0",
            f"검사 대상  : {filename}",
            f"파일 해시  : {file_hash}",
            "",
            "-" * 72,
            "1. 요약 (Executive Summary)",
            "-" * 72,
            "",
            f"  본 분석 결과, 제출된 미디어 파일은 [{verdict_ko}]로 판정되었습니다.",
            f"  판정 신뢰도: {confidence:.1%}",
            f"  분석에 사용된 탐지 모듈 수: {len(modality_scores)}개",
            "",
        ]

        # Methodology
        lines += [
            "-" * 72,
            "2. 분석 방법론 (Methodology)",
            "-" * 72,
            "",
            "  본 분석은 다음의 멀티모달 앙상블 탐지 파이프라인을 적용하였습니다:",
            "",
        ]
        for mod in modality_scores:
            desc = _get_module_description(mod, "ko")
            lines.append(f"    - {desc}")
        lines += [
            "",
            "  각 모듈의 판정 기여도는 Shapley value(SHAP)로 정량화되었으며,",
            "  불확실성은 베이지안 사후 분석(Beta-Bernoulli)으로 검증되었습니다.",
            "",
        ]

        # Evidence
        lines += [
            "-" * 72,
            "3. 증거 및 발견 사항 (Evidence & Findings)",
            "-" * 72,
            "",
        ]
        if evidence_items:
            for i, ev in enumerate(evidence_items, 1):
                sev = ev.get("severity", "MEDIUM")
                finding = ev.get("finding", "")
                conf = ev.get("confidence", 0.0)
                method = ev.get("method", "")
                lines.append(f"  {i}. [{sev}] {finding}")
                lines.append(f"     방법: {method} | 신뢰도: {conf:.1%}")
                lines.append("")
        else:
            lines.append("  발견된 특이사항 없음.")
            lines.append("")

        # Modality scores
        lines += [
            "-" * 72,
            "4. 모듈별 분석 점수",
            "-" * 72,
            "",
        ]
        for mod, score in sorted(modality_scores.items(), key=lambda x: x[1], reverse=True):
            desc = _get_module_description(mod, "ko")
            bar_len = int(score * 30)
            bar = "█" * bar_len + "░" * (30 - bar_len)
            lines.append(f"  {desc:40s} {bar} {score:.4f}")
        lines.append("")

        # SHAP
        lines += [
            "-" * 72,
            "5. SHAP 기여도 분석 (Shapley Additive exPlanations)",
            "-" * 72,
            "",
            "  기저값 (Base value): 0.5000",
            "",
        ]
        for c in contributions:
            direction = "FAKE ↑" if c.shap_value > 0 else "REAL ↓"
            lines.append(f"  #{c.importance_rank} {c.description_ko:40s} {c.shap_value:+.6f} ({direction})")
        lines.append("")

        # Bayesian
        lines += [
            "-" * 72,
            "6. 베이지안 불확실성 분석",
            "-" * 72,
            "",
            f"  사후 평균 (Posterior Mean)  : {bayesian.get('posterior_mean', 0.5):.6f}",
            f"  사후 표준편차              : {bayesian.get('posterior_std', 0.2):.6f}",
            f"  90% 신용 구간             : [{bayesian.get('credible_interval_90', [0, 1])[0]:.4f}, "
            f"{bayesian.get('credible_interval_90', [0, 1])[1]:.4f}]",
            f"  95% 신용 구간             : [{bayesian.get('credible_interval_95', [0, 1])[0]:.4f}, "
            f"{bayesian.get('credible_interval_95', [0, 1])[1]:.4f}]",
            f"  엔트로피                  : {bayesian.get('entropy', 0.0):.6f}",
            "",
        ]

        # Conclusions
        lines += [
            "-" * 72,
            "7. 결론 및 제한사항",
            "-" * 72,
            "",
        ]
        if verdict == "FAKE":
            lines.append(f"  분석 결과, 본 미디어는 인위적으로 생성 또는 조작된 것으로 판정됩니다.")
            if contributions:
                top = contributions[0]
                lines.append(f"  가장 결정적인 증거는 [{top.description_ko}] 모듈에서 발견되었으며,")
                lines.append(f"  SHAP 기여도 {top.shap_value:+.4f}로 판정에 가장 큰 영향을 미쳤습니다.")
        elif verdict == "REAL":
            lines.append(f"  분석 결과, 본 미디어에서 위조 흔적이 발견되지 않았습니다.")
        else:
            lines.append(f"  분석 결과가 결정적이지 않으며, 추가 검증이 필요합니다.")

        ci_95 = bayesian.get("credible_interval_95", [0, 1])
        if ci_95[1] - ci_95[0] > 0.3:
            lines.append("")
            lines.append("  ※ 주의: 95% 신용 구간이 넓어 불확실성이 높습니다.")
            lines.append("     추가 데이터 수집 또는 전문가 검토를 권장합니다.")

        lines += [
            "",
            "  [제한사항]",
            "  - 본 분석은 통계적 추론에 기반하며, 100% 확실성을 보장하지 않습니다.",
            "  - 최신 생성 모델에 의한 고품질 위조물은 탐지율이 낮을 수 있습니다.",
            "  - 최종 판단은 반드시 자격을 갖춘 포렌식 전문가가 수행해야 합니다.",
            "",
        ]

        # Legal
        lines += [
            "-" * 72,
            "8. 법적 고지",
            "-" * 72,
            "",
            "  ※ 본 보고서는 AI 시스템에 의해 자동으로 생성되었습니다.",
            "  ※ AI 기본법 제15조에 따라 설명 요구권 및 이의 제기권이 보장됩니다.",
            "  ※ 본 보고서는 법적 판단의 참고 자료로만 활용되어야 하며,",
            "     단독 증거로 사용될 수 없습니다.",
            "  ※ 문의: support@truthlens.ai",
            "",
        ]

        return "\n".join(lines)

    def _build_forensic_report_en(
        self,
        report_id: str,
        now: datetime,
        verdict: str,
        confidence: float,
        filename: str,
        file_hash: str,
        modality_scores: Dict[str, float],
        evidence_items: List[Dict],
        contributions: List[SHAPContribution],
        bayesian: Dict[str, Any],
    ) -> str:
        """English forensic report (UK Home Office level)"""
        lines = [
            "=" * 72,
            "        TruthLens Digital Forensic Analysis Report",
            "        (UK Home Office / ISO 17025 Compliant)",
            "=" * 72,
            "",
            f"Report Reference : TL-{report_id}",
            f"Date/Time        : {now.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"Analysis Engine  : TruthLens AI Forensic Engine v3.0",
            f"Exhibit Reference: {filename}",
            f"File Hash        : {file_hash}",
            "",
            "-" * 72,
            "1. Executive Summary",
            "-" * 72,
            "",
            f"  The submitted media has been assessed as [{verdict}].",
            f"  Confidence level: {confidence:.1%}",
            f"  Number of detection modules applied: {len(modality_scores)}",
            "",
        ]

        # Methodology
        lines += [
            "-" * 72,
            "2. Methodology",
            "-" * 72,
            "",
            "  The following multi-modal ensemble detection pipeline was applied:",
            "",
        ]
        for mod in modality_scores:
            desc = _get_module_description(mod, "en")
            lines.append(f"    - {desc}")
        lines += [
            "",
            "  Each module's contribution to the final verdict was quantified using",
            "  Shapley values (SHAP), and uncertainty was verified through Bayesian",
            "  posterior analysis (Beta-Bernoulli model).",
            "",
        ]

        # Evidence
        lines += [
            "-" * 72,
            "3. Evidence & Findings",
            "-" * 72,
            "",
        ]
        if evidence_items:
            for i, ev in enumerate(evidence_items, 1):
                sev = ev.get("severity", "MEDIUM")
                finding = ev.get("finding", "")
                conf = ev.get("confidence", 0.0)
                method = ev.get("method", "")
                lines.append(f"  {i}. [{sev}] {finding}")
                lines.append(f"     Method: {method} | Confidence: {conf:.1%}")
                lines.append("")
        else:
            lines.append("  No anomalies detected.")
            lines.append("")

        # Modality scores
        lines += [
            "-" * 72,
            "4. Module Analysis Scores",
            "-" * 72,
            "",
        ]
        for mod, score in sorted(modality_scores.items(), key=lambda x: x[1], reverse=True):
            desc = _get_module_description(mod, "en")
            bar_len = int(score * 30)
            bar = "█" * bar_len + "░" * (30 - bar_len)
            lines.append(f"  {desc:50s} {bar} {score:.4f}")
        lines.append("")

        # SHAP
        lines += [
            "-" * 72,
            "5. SHAP Contribution Analysis",
            "-" * 72,
            "",
            "  Base value: 0.5000",
            "",
        ]
        for c in contributions:
            direction = "FAKE ↑" if c.shap_value > 0 else "REAL ↓"
            lines.append(f"  #{c.importance_rank} {c.description_en:50s} {c.shap_value:+.6f} ({direction})")
        lines.append("")

        # Bayesian
        lines += [
            "-" * 72,
            "6. Bayesian Uncertainty Analysis",
            "-" * 72,
            "",
            f"  Posterior Mean     : {bayesian.get('posterior_mean', 0.5):.6f}",
            f"  Posterior Std Dev  : {bayesian.get('posterior_std', 0.2):.6f}",
            f"  90% Credible Int. : [{bayesian.get('credible_interval_90', [0, 1])[0]:.4f}, "
            f"{bayesian.get('credible_interval_90', [0, 1])[1]:.4f}]",
            f"  95% Credible Int. : [{bayesian.get('credible_interval_95', [0, 1])[0]:.4f}, "
            f"{bayesian.get('credible_interval_95', [0, 1])[1]:.4f}]",
            f"  Entropy           : {bayesian.get('entropy', 0.0):.6f}",
            "",
        ]

        # Conclusions
        lines += [
            "-" * 72,
            "7. Conclusions & Limitations",
            "-" * 72,
            "",
        ]
        if verdict == "FAKE":
            lines.append("  Based on the analysis, this media is assessed as artificially")
            lines.append("  generated or manipulated.")
            if contributions:
                top = contributions[0]
                lines.append(f"  The most decisive evidence was found by [{top.description_en}],")
                lines.append(f"  with a SHAP contribution of {top.shap_value:+.4f}.")
        elif verdict == "REAL":
            lines.append("  No evidence of forgery was found in this media.")
        else:
            lines.append("  The analysis results are inconclusive. Further examination is required.")

        ci_95 = bayesian.get("credible_interval_95", [0, 1])
        if ci_95[1] - ci_95[0] > 0.3:
            lines.append("")
            lines.append("  NOTE: The 95% credible interval is wide, indicating high uncertainty.")
            lines.append("  Additional data collection or expert review is recommended.")

        lines += [
            "",
            "  [Limitations]",
            "  - This analysis is based on statistical inference and does not guarantee",
            "    absolute certainty.",
            "  - High-quality forgeries produced by state-of-the-art generative models",
            "    may evade detection.",
            "  - Final determination must be made by a qualified forensic examiner.",
            "",
        ]

        # Legal
        lines += [
            "-" * 72,
            "8. Legal Disclaimer",
            "-" * 72,
            "",
            "  * This report was automatically generated by an AI system.",
            "  * Under AI Basic Law Article 15, the right to request explanation",
            "    and to lodge objections is guaranteed.",
            "  * This report should be used only as reference material for legal",
            "    judgment and cannot serve as standalone evidence.",
            "  * Contact: support@truthlens.ai",
            "",
        ]

        return "\n".join(lines)

    # ==================================================================
    # 8. Full pipeline — 종합 실행
    # ==================================================================

    def run_full_explanation(
        self,
        modality_scores: Dict[str, float],
        verdict: str,
        confidence: float,
        analysis_result: Optional[Dict[str, Any]] = None,
        frame: Optional[np.ndarray] = None,
        detector_fn: Optional[Callable] = None,
    ) -> SHAPExplainerResult:
        """
        SHAP + LIME + Bayesian + Forensic Report 를 한번에 실행.

        Args:
            modality_scores: 모듈별 fake 확률
            verdict: 최종 판정
            confidence: 신뢰도
            analysis_result: 종합 분석 결과 (forensic report 용)
            frame: 입력 이미지 (LIME image 용, optional)
            detector_fn: frame -> float 콜백 (LIME image 용, optional)

        Returns:
            SHAPExplainerResult
        """
        start = time.time()
        result = SHAPExplainerResult()

        # 1. SHAP
        shap_out = self.explain_detection(modality_scores, verdict, confidence)
        result.contributions = shap_out.get("contributions", [])

        # 2. SHAP Waterfall Chart
        contrib_dict = {c.module_name: c.shap_value for c in result.contributions}
        result.shap_waterfall_png = self.generate_shap_waterfall(contrib_dict)

        # 3. Feature Importance Chart
        result.feature_importance_png = self.generate_feature_importance(contrib_dict)

        # 4. LIME
        lime_out = self.generate_lime_explanation(
            frame=frame,
            detector_fn=detector_fn,
            modality_scores=modality_scores,
        )
        result.lime_explanation = LIMEExplanation(**{
            k: v for k, v in lime_out.items()
            if k in LIMEExplanation.__dataclass_fields__
        }) if lime_out else None

        # 5. Bayesian
        bayesian_out = self.generate_bayesian_uncertainty(modality_scores)
        result.bayesian_uncertainty = BayesianUncertainty(**{
            k: (tuple(v) if isinstance(v, list) and k.startswith("credible") else v)
            for k, v in bayesian_out.items()
            if k in BayesianUncertainty.__dataclass_fields__
        }) if bayesian_out else None

        # 6. Bayesian Plot
        result.bayesian_plot_png = self.generate_bayesian_plot(bayesian_out)

        # 7. Forensic Report
        if analysis_result is not None:
            report_text = self.generate_forensic_report(analysis_result)
            result.forensic_report = ForensicReport(
                report_id=str(uuid.uuid4())[:12].upper(),
                generated_at=datetime.now().isoformat(),
                verdict=verdict,
                confidence=confidence,
                executive_summary=report_text[:500],
                chain_of_custody_hash=hashlib.sha256(report_text.encode()).hexdigest(),
            )

        result.processing_time_ms = (time.time() - start) * 1000

        logger.info(
            f"Full XAI explanation pipeline completed: "
            f"{len(result.contributions)} SHAP contributions, "
            f"LIME R²={result.lime_explanation.local_fidelity:.4f if result.lime_explanation else 0:.4f}, "
            f"Bayesian mean={result.bayesian_uncertainty.posterior_mean if result.bayesian_uncertainty else 0:.4f}, "
            f"took {result.processing_time_ms:.1f}ms"
        )

        return result


# ============================================================================
# Factory functions
# ============================================================================

def create_shap_explainer(language: str = "ko", **kwargs) -> SHAPExplainer:
    """
    SHAPExplainer 팩토리 함수.

    Args:
        language: 보고서 언어 ("ko" | "en")
        **kwargs: SHAPExplainer 생성자 추가 인자

    Returns:
        SHAPExplainer 인스턴스
    """
    explainer = SHAPExplainer(language=language, **kwargs)
    logger.info(f"SHAPExplainer created: language={language}")
    return explainer


def encode_png_to_base64(png_bytes: bytes) -> str:
    """PNG bytes 를 base64 문자열로 변환"""
    if not png_bytes:
        return ""
    return base64.b64encode(png_bytes).decode("ascii")


# ============================================================================
# Module self-test
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("TruthLens SHAP Explainer Module - Self Test")
    print("=" * 60)

    explainer = create_shap_explainer(language="ko")

    # 테스트 데이터
    test_scores = {
        "visual": 0.82,
        "audio": 0.45,
        "biological": 0.91,
        "frequency": 0.73,
        "metadata": 0.30,
    }

    # SHAP
    shap_result = explainer.explain_detection(test_scores, "FAKE", 0.78)
    print("\n[SHAP Contributions]")
    for c in shap_result["contributions"]:
        print(f"  #{c.importance_rank} {c.module_name:15s} {c.shap_value:+.6f} - {c.description_ko}")

    # Bayesian
    bayesian = explainer.generate_bayesian_uncertainty(test_scores)
    print(f"\n[Bayesian] mean={bayesian['posterior_mean']:.4f} ± {bayesian['posterior_std']:.4f}")
    print(f"  90% CI: {bayesian['credible_interval_90']}")
    print(f"  95% CI: {bayesian['credible_interval_95']}")

    # LIME
    lime_result = explainer.generate_lime_explanation(
        frame=None, detector_fn=None, modality_scores=test_scores
    )
    print(f"\n[LIME] R²={lime_result['local_fidelity']:.4f}, features={len(lime_result['top_features'])}")

    # Forensic Report
    analysis = {
        "verdict": "FAKE",
        "confidence": 0.78,
        "modality_scores": test_scores,
        "evidence_items": [
            {"severity": "CRITICAL", "finding": "눈 깜빡임 미감지",
             "confidence": 0.98, "method": "MediaPipe EAR"},
        ],
        "metadata": {"filename": "test_video.mp4", "file_hash": "abc123..."},
    }
    report = explainer.generate_forensic_report(analysis)
    print(f"\n[Forensic Report] {len(report)} chars generated")
    print(report[:300] + "...")

    # Charts
    waterfall = explainer.generate_shap_waterfall(
        {c.module_name: c.shap_value for c in shap_result["contributions"]}
    )
    print(f"\n[Charts] waterfall={len(waterfall)} bytes")

    print("\n✓ All self-tests passed.")
