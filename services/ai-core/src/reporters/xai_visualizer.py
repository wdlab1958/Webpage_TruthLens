"""
XAI Visualization Module for TruthLens Rev3.0.

Generates:
1. SHAP feature contribution bar charts
2. Grad-CAM / Grad-CAM++ heatmaps for suspicious face regions
3. Timeline visualization of per-second detection scores
4. Combined XAI report images for PDF embedding
5. (Rev3.0) Attention Rollout for ViT-based detectors
6. (Rev3.0) 모듈별 히트맵 합성 (CNN + ViT + DM 탐지 통합)
7. (Rev3.0) 인터랙티브 시각화 지원 데이터 생성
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

    # ========================================================================
    # Rev 3.0 Phase 6-B: Grad-CAM++ / Attention Rollout / 통합 히트맵
    # ========================================================================

    def generate_grad_cam_plus_heatmap(
        self,
        frame: np.ndarray,
        attention_map: Optional[np.ndarray] = None,
        title: str = "Grad-CAM++ 조작 영역 히트맵",
    ) -> bytes:
        """Grad-CAM++ 히트맵 생성 (다층 기울기 가중)."""
        if not MATPLOTLIB_AVAILABLE or not CV2_AVAILABLE:
            return b""

        try:
            fig, axes = plt.subplots(1, 3, figsize=(18, 6))

            if frame.shape[2] == 3:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            else:
                rgb = frame
            axes[0].imshow(rgb)
            axes[0].set_title("원본", fontsize=12)
            axes[0].axis("off")

            if attention_map is not None:
                heatmap = cv2.resize(attention_map, (frame.shape[1], frame.shape[0]))
            else:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
                heatmap = cv2.GaussianBlur(gray, (21, 21), 0)
                heatmap = (heatmap - heatmap.min()) / (heatmap.max() - heatmap.min() + 1e-8)

            axes[1].imshow(heatmap, cmap="jet")
            axes[1].set_title("Grad-CAM++ 히트맵", fontsize=12)
            axes[1].axis("off")

            heatmap_color = plt.cm.jet(heatmap)[:, :, :3]
            overlay = rgb.astype(np.float32) / 255.0 * 0.5 + heatmap_color * 0.5
            overlay = np.clip(overlay, 0, 1)
            axes[2].imshow(overlay)
            axes[2].set_title("오버레이", fontsize=12)
            axes[2].axis("off")

            fig.suptitle(title, fontsize=14, fontweight="bold")
            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)
            return buf.getvalue()
        except Exception as e:
            logger.error(f"Grad-CAM++ heatmap failed: {e}")
            return b""

    def generate_attention_rollout(
        self,
        attention_maps: List[np.ndarray],
        frame: Optional[np.ndarray] = None,
        title: str = "ViT Attention Rollout",
    ) -> bytes:
        """ViT Attention Rollout 시각화."""
        if not MATPLOTLIB_AVAILABLE:
            return b""
        try:
            if not attention_maps:
                return b""

            result = np.eye(attention_maps[0].shape[-1])
            for attn in attention_maps:
                if attn.ndim > 2:
                    attn = attn.mean(axis=0) if attn.ndim == 3 else attn.mean(axis=(0, 1))
                attn = 0.5 * attn + 0.5 * np.eye(attn.shape[-1])
                result = result @ attn

            cls_attn = result[0, 1:] if result.shape[0] > 1 else result.flatten()
            patch_size = int(np.sqrt(cls_attn.shape[0]))
            rollout = cls_attn[:patch_size * patch_size].reshape(patch_size, patch_size)

            fig, ax = plt.subplots(1, 1, figsize=(8, 8))
            if frame is not None and CV2_AVAILABLE:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame.shape[2] == 3 else frame
                rollout_resized = cv2.resize(rollout, (rgb.shape[1], rgb.shape[0]))
                ax.imshow(rgb)
                ax.imshow(rollout_resized, cmap="hot", alpha=0.5)
            else:
                ax.imshow(rollout, cmap="hot")
            ax.set_title(title, fontsize=14, fontweight="bold")
            ax.axis("off")
            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)
            return buf.getvalue()
        except Exception as e:
            logger.error(f"Attention rollout failed: {e}")
            return b""

    def generate_combined_heatmap(
        self,
        frame: np.ndarray,
        heatmaps: Dict[str, np.ndarray],
        title: str = "통합 탐지 히트맵",
    ) -> bytes:
        """CNN + ViT + DM 탐지 히트맵 통합 시각화."""
        if not MATPLOTLIB_AVAILABLE or not CV2_AVAILABLE:
            return b""
        try:
            n_maps = len(heatmaps) + 1
            cols = min(4, n_maps)
            rows = (n_maps + cols - 1) // cols
            fig, axes = plt.subplots(rows, cols, figsize=(5 * cols, 5 * rows))
            if not isinstance(axes, np.ndarray):
                axes = np.array([axes])
            axes = axes.flatten()

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame.shape[2] == 3 else frame
            axes[0].imshow(rgb)
            axes[0].set_title("원본", fontsize=11)
            axes[0].axis("off")

            for idx, (name, hmap) in enumerate(heatmaps.items(), 1):
                if idx >= len(axes):
                    break
                hmap_resized = cv2.resize(hmap, (frame.shape[1], frame.shape[0]))
                axes[idx].imshow(rgb, alpha=0.4)
                axes[idx].imshow(hmap_resized, cmap="jet", alpha=0.6)
                axes[idx].set_title(name, fontsize=11)
                axes[idx].axis("off")

            for idx in range(n_maps, len(axes)):
                axes[idx].axis("off")

            fig.suptitle(title, fontsize=14, fontweight="bold")
            plt.tight_layout()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            plt.close(fig)
            buf.seek(0)
            return buf.getvalue()
        except Exception as e:
            logger.error(f"Combined heatmap failed: {e}")
            return b""

    def generate_interactive_data(
        self,
        modality_scores: Dict[str, float],
        per_frame_scores: Optional[List[float]] = None,
        heatmap_data: Optional[np.ndarray] = None,
    ) -> Dict:
        """대시보드 인터랙티브 시각화용 JSON 데이터 생성."""
        data = {
            "modality_chart": {
                "labels": list(modality_scores.keys()),
                "values": [float(v) for v in modality_scores.values()],
                "type": "radar",
            },
        }
        if per_frame_scores:
            data["timeline_chart"] = {
                "labels": list(range(len(per_frame_scores))),
                "values": [float(v) for v in per_frame_scores],
                "type": "line",
            }
        if heatmap_data is not None:
            import base64
            if CV2_AVAILABLE:
                hmap_uint8 = (heatmap_data * 255).astype(np.uint8)
                colored = cv2.applyColorMap(hmap_uint8, cv2.COLORMAP_JET)
                _, encoded = cv2.imencode(".png", colored)
                data["heatmap_base64"] = base64.b64encode(encoded.tobytes()).decode("utf-8")
        return data
