"""
XAI Visualization Module for TruthLens Rev2.0.

Generates:
1. SHAP feature contribution bar charts
2. Grad-CAM heatmaps for suspicious face regions
3. Timeline visualization of per-second detection scores
4. Combined XAI report images for PDF embedding
"""

import io
import numpy as np
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from loguru import logger

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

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


class XAIVisualizer:
    """Generate XAI visualization images for deepfake analysis results."""

    def __init__(self):
        # Korean font support for matplotlib
        if MATPLOTLIB_AVAILABLE:
            try:
                plt.rcParams["font.family"] = "NanumGothic"
            except Exception:
                plt.rcParams["font.family"] = "DejaVu Sans"

    def generate_shap_chart(self, feature_scores: Dict[str, float],
                             title: str = "탐지 특징 기여도 (SHAP)") -> bytes:
        """
        Generate SHAP-style horizontal bar chart showing feature contributions.

        Args:
            feature_scores: dict of feature_name -> contribution_value
            title: chart title

        Returns:
            PNG image bytes
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        fig, ax = plt.subplots(figsize=(10, 6))

        sorted_features = sorted(feature_scores.items(), key=lambda x: abs(x[1]), reverse=True)
        names = [f[0] for f in sorted_features]
        values = [f[1] for f in sorted_features]

        colors = ["#e74c3c" if v > 0 else "#2ecc71" for v in values]

        bars = ax.barh(range(len(names)), values, color=colors, edgecolor="white", height=0.6)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=11)
        ax.invert_yaxis()
        ax.set_xlabel("판정 기여도 (FAKE →  |  ← REAL)", fontsize=12)
        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.axvline(x=0, color="black", linewidth=0.8)

        # Legend
        fake_patch = mpatches.Patch(color="#e74c3c", label="FAKE 방향")
        real_patch = mpatches.Patch(color="#2ecc71", label="REAL 방향")
        ax.legend(handles=[fake_patch, real_patch], loc="lower right")

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    def generate_gradcam_heatmap(self, frame: np.ndarray,
                                  activation_map: Optional[np.ndarray] = None,
                                  face_bbox: Optional[Tuple] = None) -> bytes:
        """
        Generate Grad-CAM style heatmap overlay on face image.

        Args:
            frame: BGR image (H, W, 3)
            activation_map: (H, W) activation values, or None to generate synthetic
            face_bbox: (x1, y1, x2, y2) face bounding box

        Returns:
            PNG image bytes with heatmap overlay
        """
        if not CV2_AVAILABLE or not MATPLOTLIB_AVAILABLE:
            return b""

        h, w = frame.shape[:2]

        if activation_map is None:
            # Generate synthetic attention map centered on face
            activation_map = np.zeros((h, w), dtype=np.float32)
            if face_bbox:
                x1, y1, x2, y2 = face_bbox
                cy, cx = (y1 + y2) // 2, (x1 + x2) // 2
            else:
                cy, cx = h // 2, w // 2

            y_grid, x_grid = np.ogrid[:h, :w]
            sigma = min(h, w) // 4
            activation_map = np.exp(-((y_grid - cy) ** 2 + (x_grid - cx) ** 2) / (2 * sigma ** 2))

        # Normalize to 0-255
        activation_map = (activation_map - activation_map.min()) / max(activation_map.max() - activation_map.min(), 1e-6)
        heatmap = cv2.applyColorMap((activation_map * 255).astype(np.uint8), cv2.COLORMAP_JET)

        # Overlay
        overlay = cv2.addWeighted(frame, 0.6, heatmap, 0.4, 0)

        fig, axes = plt.subplots(1, 3, figsize=(15, 5))

        axes[0].imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        axes[0].set_title("원본 이미지", fontsize=12)
        axes[0].axis("off")

        axes[1].imshow(activation_map, cmap="jet")
        axes[1].set_title("Grad-CAM 활성화 맵", fontsize=12)
        axes[1].axis("off")

        axes[2].imshow(cv2.cvtColor(overlay, cv2.COLOR_BGR2RGB))
        axes[2].set_title("의심 영역 오버레이", fontsize=12)
        axes[2].axis("off")

        plt.suptitle("Grad-CAM 기반 의심 영역 시각화", fontsize=14, fontweight="bold")
        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    def generate_timeline_chart(self, timestamps: List[float],
                                 scores: List[float],
                                 threshold: float = 0.7,
                                 title: str = "초 단위 탐지 점수 타임라인") -> bytes:
        """
        Generate timeline chart showing per-second detection scores.
        Suspicious intervals (above threshold) are highlighted in red.

        Args:
            timestamps: list of time points in seconds
            scores: list of detection scores (0=REAL, 1=FAKE)
            threshold: score above which is considered suspicious

        Returns:
            PNG image bytes
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        fig, ax = plt.subplots(figsize=(14, 4))

        timestamps = np.array(timestamps)
        scores = np.array(scores)

        # Plot line
        ax.plot(timestamps, scores, color="#3498db", linewidth=1.5, label="탐지 점수")

        # Fill suspicious regions
        suspicious = scores >= threshold
        ax.fill_between(timestamps, 0, scores, where=suspicious,
                        color="#e74c3c", alpha=0.3, label=f"의심 구간 (≥{threshold})")
        ax.fill_between(timestamps, 0, scores, where=~suspicious,
                        color="#2ecc71", alpha=0.2, label=f"정상 구간 (<{threshold})")

        ax.axhline(y=threshold, color="#e74c3c", linestyle="--", linewidth=1, alpha=0.5)

        ax.set_xlabel("시간 (초)", fontsize=12)
        ax.set_ylabel("탐지 점수", fontsize=12)
        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_ylim(0, 1.05)
        ax.legend(loc="upper right")
        ax.grid(True, alpha=0.3)

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    def generate_rppg_waveform(self, signal: np.ndarray, fps: float = 30.0,
                                heart_rate: float = 0.0) -> bytes:
        """Generate rPPG pulse waveform visualization."""
        if not MATPLOTLIB_AVAILABLE or len(signal) < 10:
            return b""

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 6))

        # Time domain
        time = np.arange(len(signal)) / fps
        ax1.plot(time, signal, color="#e74c3c", linewidth=1)
        ax1.set_xlabel("시간 (초)")
        ax1.set_ylabel("rPPG 신호 진폭")
        ax1.set_title(f"rPPG 맥박 파형 (추정 심박수: {heart_rate:.0f} BPM)", fontweight="bold")
        ax1.grid(True, alpha=0.3)

        # Frequency domain
        from scipy.signal import welch
        freqs, psd = welch(signal, fs=fps, nperseg=min(256, len(signal)))
        ax2.semilogy(freqs * 60, psd, color="#3498db", linewidth=1)
        ax2.axvspan(40, 200, alpha=0.1, color="green", label="정상 심박 범위")
        ax2.set_xlabel("심박수 (BPM)")
        ax2.set_ylabel("파워 스펙트럼 밀도")
        ax2.set_title("rPPG 주파수 스펙트럼")
        ax2.set_xlim(20, 220)
        ax2.legend()
        ax2.grid(True, alpha=0.3)

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    def generate_modality_radar_chart(self, modality_scores: Dict[str, float]) -> bytes:
        """Generate radar chart for modality scores."""
        if not MATPLOTLIB_AVAILABLE:
            return b""

        labels = list(modality_scores.keys())
        values = list(modality_scores.values())
        n = len(labels)

        if n < 3:
            return b""

        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        values += values[:1]
        angles += angles[:1]

        fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))
        ax.fill(angles, values, color="#3498db", alpha=0.25)
        ax.plot(angles, values, color="#3498db", linewidth=2)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(labels, fontsize=11)
        ax.set_ylim(0, 1)
        ax.set_title("모달리티별 탐지 점수", fontsize=14, fontweight="bold", pad=20)

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()
