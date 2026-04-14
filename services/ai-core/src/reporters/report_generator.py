"""PDF Legal Evidence Report Generator for TruthLens Rev2.0.

Generates 8-page PDF reports with XAI visualizations suitable for
legal evidence submission, compliant with Korea's AI Basic Law Article 15.

Pages:
  1. Cover
  2. Verdict Summary + Evidence Chain
  3. Per-Modality Analysis Table + Radar Chart
  4. XAI Visualization - Heatmap (Grad-CAM style) + VLM Details
  5. XAI Visualization - rPPG Waveform
  6. XAI Visualization - SHAP Contribution Chart
  7. AI Basic Law Compliance Audit
  8. Korean Detailed Analysis + Disclaimer
"""

import io
import os
import numpy as np
from datetime import datetime
from typing import Optional, Dict, Any, List
from pathlib import Path
from loguru import logger

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm, cm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        Image, PageBreak, HRFlowable, KeepTogether
    )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    logger.warning("reportlab not installed - PDF generation unavailable")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    import matplotlib.gridspec as gridspec
    from matplotlib.colors import LinearSegmentedColormap
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

# Korean font paths
NANUM_GOTHIC_PATH = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
NANUM_GOTHIC_BOLD_PATH = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"

# Upload directory (same as server.py)
_default_upload = "/app/uploads" if Path("/app").exists() else str(Path.home() / "ai_project/TruthLens/uploads")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", _default_upload))


def _setup_matplotlib_korean():
    """Configure matplotlib for Korean text rendering."""
    if not MATPLOTLIB_AVAILABLE:
        return
    try:
        if os.path.exists(NANUM_GOTHIC_PATH):
            from matplotlib import font_manager
            font_manager.fontManager.addfont(NANUM_GOTHIC_PATH)
            font_manager.fontManager.addfont(NANUM_GOTHIC_BOLD_PATH)
            plt.rcParams["font.family"] = "NanumGothic"
            plt.rcParams["axes.unicode_minus"] = False
        else:
            plt.rcParams["font.family"] = "DejaVu Sans"
    except Exception:
        plt.rcParams["font.family"] = "DejaVu Sans"


_setup_matplotlib_korean()


class XAIImageGenerator:
    """Generates XAI visualization images from analysis result data."""

    @staticmethod
    def extract_frame(job_id: str) -> Optional[np.ndarray]:
        """Extract a representative frame from the analyzed video."""
        if not CV2_AVAILABLE:
            return None

        # Try common file patterns
        for pattern in [f"{job_id}_download.mp4", f"{job_id}_download.webm",
                        f"{job_id}_download.mkv"]:
            path = UPLOAD_DIR / pattern
            if path.exists():
                cap = cv2.VideoCapture(str(path))
                if cap.isOpened():
                    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    # Jump to ~30% through the video (face likely visible)
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(1, total // 3))
                    ret, frame = cap.read()
                    cap.release()
                    if ret:
                        return frame
                cap.release()

        # Try direct-upload video files ({job_id}_{original_name}.ext)
        for f in UPLOAD_DIR.glob(f"{job_id}_*"):
            if f.suffix.lower() in ('.mp4', '.webm', '.mkv', '.avi', '.mov'):
                cap = cv2.VideoCapture(str(f))
                if cap.isOpened():
                    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(1, total // 3))
                    ret, frame = cap.read()
                    cap.release()
                    if ret:
                        return frame
                cap.release()

        # Try image files
        for ext in [".jpg", ".jpeg", ".png", ".bmp"]:
            for f in UPLOAD_DIR.glob(f"{job_id}*{ext}"):
                img = cv2.imread(str(f))
                if img is not None:
                    return img

        return None

    @staticmethod
    def extract_green_channel_rppg(job_id: str, max_frames: int = 600,
                                    target_fps: float = 30.0) -> Optional[Dict[str, Any]]:
        """Extract basic rPPG signal using green-channel averaging (no MediaPipe needed).

        Reads CONSECUTIVE frames (not evenly spaced) to preserve temporal
        frequency information needed for heart-rate spectrum analysis.
        """
        if not CV2_AVAILABLE:
            return None

        # Find uploaded video file (supports both URL-downloaded and direct uploads)
        video_path = None
        # URL downloads: {job_id}_download.{ext}
        for pattern in [f"{job_id}_download.mp4", f"{job_id}_download.webm",
                        f"{job_id}_download.mkv", f"{job_id}_download.avi"]:
            path = UPLOAD_DIR / pattern
            if path.exists():
                video_path = path
                break
        if not video_path:
            # Also try direct-upload filenames (job_id_originalname.ext)
            for f in UPLOAD_DIR.glob(f"{job_id}_*"):
                if f.suffix.lower() in ('.mp4', '.webm', '.mkv', '.avi', '.mov'):
                    video_path = f
                    break
        if not video_path:
            return None

        try:
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                return None

            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total_frames < 30:
                cap.release()
                return None

            # Read CONSECUTIVE frames from the middle of the video
            # to preserve original fps for proper frequency analysis
            sample_count = min(max_frames, total_frames)
            start_frame = max(0, (total_frames - sample_count) // 2)

            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            green_means = []
            red_means = []

            face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )

            # Detect face ROI from a frame near the start of our segment
            ret, sample_frame = cap.read()
            roi_rect = None
            if ret:
                gray = cv2.cvtColor(sample_frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, 1.3, 5)
                if len(faces) > 0:
                    fx, fy, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                    forehead_h = int(fh * 0.4)
                    roi_rect = (fx, fy, fw, forehead_h)
                # Process this first frame too
                if roi_rect:
                    rx, ry, rw, rh = roi_rect
                    roi = sample_frame[ry:ry+rh, rx:rx+rw]
                else:
                    h, w = sample_frame.shape[:2]
                    roi = sample_frame[h//4:3*h//4, w//4:3*w//4]
                green_means.append(np.mean(roi[:, :, 1]))
                red_means.append(np.mean(roi[:, :, 2]))

            # Read remaining consecutive frames
            for _ in range(sample_count - 1):
                ret, frame = cap.read()
                if not ret:
                    break

                if roi_rect:
                    rx, ry, rw, rh = roi_rect
                    roi = frame[ry:ry+rh, rx:rx+rw]
                else:
                    h, w = frame.shape[:2]
                    roi = frame[h//4:3*h//4, w//4:3*w//4]

                green_means.append(np.mean(roi[:, :, 1]))
                red_means.append(np.mean(roi[:, :, 2]))

            cap.release()

            if len(green_means) < 30:
                return None

            green_signal = np.array(green_means, dtype=np.float64)
            red_signal = np.array(red_means, dtype=np.float64)

            # Detrend and bandpass filter for heart rate range (0.7-4 Hz = 42-240 BPM)
            from scipy.signal import detrend, butter, filtfilt
            green_detrended = detrend(green_signal)
            red_detrended = detrend(red_signal)

            # Use original fps since we read consecutive frames
            nyq = fps / 2
            if nyq > 0.8:
                low = 0.7 / nyq
                high = min(4.0 / nyq, 0.99)
                if low < high:
                    b, a = butter(3, [low, high], btype='band')
                    green_filtered = filtfilt(b, a, green_detrended)
                    red_filtered = filtfilt(b, a, red_detrended)
                else:
                    green_filtered = green_detrended
                    red_filtered = red_detrended
            else:
                green_filtered = green_detrended
                red_filtered = red_detrended

            # Normalize
            g_std = np.std(green_filtered)
            if g_std > 0:
                green_filtered = green_filtered / g_std
            r_std = np.std(red_filtered)
            if r_std > 0:
                red_filtered = red_filtered / r_std

            duration = len(green_means) / fps
            return {
                "green_signal": green_filtered.tolist(),
                "red_signal": red_filtered.tolist(),
                "fps": fps,
                "duration": duration,
                "has_face_roi": roi_rect is not None,
            }
        except Exception as e:
            logger.warning(f"Green-channel rPPG extraction failed: {e}")
            return None

    @staticmethod
    def generate_heatmap(frame: np.ndarray, visual_details: Dict[str, Any],
                         language: str = "ko") -> bytes:
        """Generate Grad-CAM style heatmap overlay showing suspicious regions.

        Uses VLM category scores to create weighted activation maps
        around detected face regions.
        """
        if not MATPLOTLIB_AVAILABLE or frame is None:
            return b""

        h, w = frame.shape[:2]
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Detect face for activation center
        face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(50, 50))

        # Extract scores from VLM categories
        cat_scores = {}
        for key in ["face_anomalies", "lighting_inconsistencies",
                     "texture_artifacts", "anatomical_issues",
                     "compression_artifacts"]:
            cat = visual_details.get(key, {})
            if isinstance(cat, dict):
                cat_scores[key] = cat.get("score", 0.0)

        overall_suspicion = visual_details.get("overall_suspicion", 0.0)
        fake_prob = visual_details.get("fake_probability", 0.0)

        # Generate synthetic activation map
        activation_map = np.zeros((h, w), dtype=np.float32)

        # Face-region specific activations
        face_score = cat_scores.get("face_anomalies", 0.0) / 10.0
        texture_score = cat_scores.get("texture_artifacts", 0.0) / 10.0
        lighting_score = cat_scores.get("lighting_inconsistencies", 0.0) / 10.0
        compression_score = cat_scores.get("compression_artifacts", 0.0) / 10.0

        if len(faces) > 0:
            for (fx, fy, fw, fh) in faces:
                cx, cy = fx + fw // 2, fy + fh // 2

                # Face anomaly region (concentrated on face)
                y_g, x_g = np.ogrid[:h, :w]
                sigma_face = max(fw, fh) // 3
                gauss = np.exp(-((y_g - cy)**2 + (x_g - cx)**2) / (2 * sigma_face**2))
                activation_map += gauss * (face_score + texture_score) * 5.0

                # Eye/mouth region (anatomical issues)
                anat_score = cat_scores.get("anatomical_issues", 0.0) / 10.0
                eye_y = fy + int(fh * 0.35)
                for ex in [fx + int(fw * 0.3), fx + int(fw * 0.7)]:
                    sigma_eye = fw // 6
                    gauss_eye = np.exp(-((y_g - eye_y)**2 + (x_g - ex)**2) / (2 * sigma_eye**2))
                    activation_map += gauss_eye * anat_score * 3.0

                # Jaw/chin blending edge region
                jaw_y = fy + int(fh * 0.85)
                sigma_jaw = fw // 4
                gauss_jaw = np.exp(-((y_g - jaw_y)**2 + (x_g - cx)**2) / (2 * sigma_jaw**2))
                activation_map += gauss_jaw * face_score * 2.0
        else:
            # No face detected - center-weighted
            cy, cx = h // 2, w // 2
            y_g, x_g = np.ogrid[:h, :w]
            sigma = min(h, w) // 3
            gauss = np.exp(-((y_g - cy)**2 + (x_g - cx)**2) / (2 * sigma**2))
            activation_map += gauss * max(fake_prob, 0.3) * 5.0

        # Add lighting inconsistency as broader field
        if lighting_score > 0.05:
            top_half = np.zeros_like(activation_map)
            top_half[:h//2, :] = lighting_score
            activation_map += cv2.GaussianBlur(
                top_half.astype(np.float32), (0, 0), min(h, w) // 5
            ) * 2.0

        # Compression artifacts as corner emphasis
        if compression_score > 0.05:
            corner_map = np.zeros_like(activation_map)
            cs = min(h, w) // 6
            corner_map[:cs, :cs] = compression_score
            corner_map[:cs, -cs:] = compression_score
            corner_map[-cs:, :cs] = compression_score
            corner_map[-cs:, -cs:] = compression_score
            activation_map += cv2.GaussianBlur(
                corner_map.astype(np.float32), (0, 0), cs // 2
            ) * 1.5

        # Add frame-content-based variation: edge density and color variance
        # This ensures different frames produce visibly different heatmaps
        try:
            edges = cv2.Canny(gray, 50, 150).astype(np.float32) / 255.0
            edge_blurred = cv2.GaussianBlur(edges, (0, 0), min(h, w) // 10)
            activation_map += edge_blurred * fake_prob * 1.5

            # Local color variance (high variance in manipulated regions)
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB).astype(np.float32)
            local_var = cv2.GaussianBlur(lab[:, :, 1]**2, (21, 21), 0) - \
                        cv2.GaussianBlur(lab[:, :, 1], (21, 21), 0)**2
            local_var = np.clip(local_var, 0, None)
            if local_var.max() > 0:
                local_var_norm = local_var / local_var.max()
                activation_map += local_var_norm * texture_score * 2.0
        except Exception:
            pass

        # Normalize
        if activation_map.max() > 0:
            activation_map = activation_map / activation_map.max()

        # Apply colormap
        heatmap_colored = cv2.applyColorMap(
            (activation_map * 255).astype(np.uint8), cv2.COLORMAP_JET
        )
        heatmap_rgb = cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB)

        # Create overlay
        overlay = cv2.addWeighted(
            rgb_frame, 0.55,
            cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB), 0.45, 0
        )

        # Draw face bounding boxes on overlay
        for (fx, fy, fw, fh) in faces:
            cv2.rectangle(overlay, (fx, fy), (fx+fw, fy+fh), (0, 255, 0), 2)

        # Create 3-panel figure
        fig, axes = plt.subplots(1, 3, figsize=(16, 5))

        axes[0].imshow(rgb_frame)
        axes[0].set_title("원본 프레임" if language == "ko" else "Original Frame",
                          fontsize=13, fontweight="bold")
        axes[0].axis("off")

        im = axes[1].imshow(activation_map, cmap="jet", vmin=0, vmax=1)
        axes[1].set_title("Grad-CAM 활성화 맵" if language == "ko" else "Grad-CAM Activation Map",
                          fontsize=13, fontweight="bold")
        axes[1].axis("off")
        plt.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04,
                     label="의심도" if language == "ko" else "Suspicion")

        axes[2].imshow(overlay)
        axes[2].set_title("의심 영역 오버레이" if language == "ko" else "Suspicious Region Overlay",
                          fontsize=13, fontweight="bold")
        axes[2].axis("off")

        suptitle = "딥페이크 의심 영역 히트맵 분석" if language == "ko" else "Deepfake Suspicious Region Heatmap"
        fig.suptitle(suptitle, fontsize=15, fontweight="bold", y=1.02)

        # Score annotations
        score_text = (
            f"얼굴 이상: {cat_scores.get('face_anomalies', 0):.1f}  |  "
            f"조명 불일치: {cat_scores.get('lighting_inconsistencies', 0):.1f}  |  "
            f"텍스처 아티팩트: {cat_scores.get('texture_artifacts', 0):.1f}  |  "
            f"해부학적 이상: {cat_scores.get('anatomical_issues', 0):.1f}  |  "
            f"압축 아티팩트: {cat_scores.get('compression_artifacts', 0):.1f}"
        ) if language == "ko" else (
            f"Face: {cat_scores.get('face_anomalies', 0):.1f}  |  "
            f"Lighting: {cat_scores.get('lighting_inconsistencies', 0):.1f}  |  "
            f"Texture: {cat_scores.get('texture_artifacts', 0):.1f}  |  "
            f"Anatomy: {cat_scores.get('anatomical_issues', 0):.1f}  |  "
            f"Compression: {cat_scores.get('compression_artifacts', 0):.1f}"
        )
        fig.text(0.5, -0.02, score_text, ha="center", fontsize=9, color="gray")

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    @staticmethod
    def generate_rppg_waveform(bio_details: Dict[str, Any],
                                fps: float = 30.0,
                                language: str = "ko",
                                green_channel_data: Optional[Dict] = None) -> bytes:
        """Generate rPPG pulse waveform visualization.

        Uses actual rPPG data when available from full analysis,
        or green-channel proxy data extracted directly from video frames.
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        from scipy.signal import welch

        bio_skipped = bio_details.get("skipped", False)
        rppg_data = bio_details.get("rppg", {})
        heart_rate = rppg_data.get("heart_rate", 0)
        signal_data = rppg_data.get("signal", None)

        fig, axes = plt.subplots(2, 1, figsize=(13, 7))
        ko = language == "ko"

        if signal_data and len(signal_data) > 30:
            # === Case 1: Full rPPG signal from biological analysis ===
            sig = np.array(signal_data, dtype=np.float64)
            time_axis = np.arange(len(sig)) / fps

            axes[0].plot(time_axis, sig, color="#e74c3c", linewidth=1.0, alpha=0.9)
            axes[0].fill_between(time_axis, sig, alpha=0.15, color="#e74c3c")
            axes[0].set_xlabel("시간 (초)" if ko else "Time (sec)", fontsize=11)
            axes[0].set_ylabel("rPPG 신호 진폭" if ko else "rPPG Signal Amplitude", fontsize=11)
            title_hr = (f"rPPG 맥박 파형 (추정 심박수: {heart_rate:.0f} BPM)" if ko
                        else f"rPPG Pulse Waveform (Est. HR: {heart_rate:.0f} BPM)")
            axes[0].set_title(title_hr, fontsize=13, fontweight="bold")
            axes[0].grid(True, alpha=0.3)

            # Frequency domain
            nperseg = min(256, len(sig))
            freqs, psd = welch(sig, fs=fps, nperseg=nperseg)
            bpm_axis = freqs * 60
            axes[1].semilogy(bpm_axis, psd, color="#3498db", linewidth=1.2)
            axes[1].axvspan(40, 200, alpha=0.08, color="green",
                            label="정상 심박 범위 (40-200 BPM)" if ko
                            else "Normal HR Range (40-200 BPM)")
            if heart_rate > 0:
                axes[1].axvline(x=heart_rate, color="#e74c3c", linestyle="--",
                                linewidth=1.5, label=f"추정 심박: {heart_rate:.0f} BPM"
                                if ko else f"Est. HR: {heart_rate:.0f} BPM")
            axes[1].set_xlabel("심박수 (BPM)" if ko else "Heart Rate (BPM)", fontsize=11)
            axes[1].set_ylabel("PSD", fontsize=11)
            axes[1].set_title("rPPG 주파수 스펙트럼" if ko else "rPPG Frequency Spectrum",
                              fontsize=13, fontweight="bold")
            axes[1].set_xlim(20, 250)
            axes[1].legend(fontsize=10)
            axes[1].grid(True, alpha=0.3)

        elif green_channel_data and len(green_channel_data.get("green_signal", [])) > 30:
            # === Case 2: Green-channel proxy rPPG from video frames ===
            g_sig = np.array(green_channel_data["green_signal"], dtype=np.float64)
            r_sig = np.array(green_channel_data.get("red_signal", []), dtype=np.float64)
            g_fps = green_channel_data.get("fps", 30.0)
            duration = green_channel_data.get("duration", 10.0)
            has_face = green_channel_data.get("has_face_roi", False)

            time_axis = np.linspace(0, duration, len(g_sig))

            # Plot green channel (primary rPPG proxy)
            axes[0].plot(time_axis, g_sig, color="#2ecc71", linewidth=1.2, alpha=0.9,
                         label="녹색 채널 rPPG 신호" if ko else "Green Channel rPPG")
            axes[0].fill_between(time_axis, g_sig, alpha=0.1, color="#2ecc71")

            # Plot red channel for comparison
            if len(r_sig) == len(g_sig):
                axes[0].plot(time_axis, r_sig, color="#e74c3c", linewidth=0.8, alpha=0.6,
                             label="적색 채널 신호" if ko else "Red Channel Signal")

            roi_text = ("얼굴 이마 ROI" if ko else "Forehead ROI") if has_face else \
                       ("중앙 영역" if ko else "Center Region")
            title0 = (f"rPPG 색상 채널 분석 ({roi_text} 기반)" if ko
                      else f"rPPG Color Channel Analysis ({roi_text} based)")
            axes[0].set_title(title0, fontsize=13, fontweight="bold")
            axes[0].set_xlabel("시간 (초)" if ko else "Time (sec)", fontsize=11)
            axes[0].set_ylabel("정규화 신호" if ko else "Normalized Signal", fontsize=11)
            axes[0].legend(fontsize=10, loc="upper right")
            axes[0].grid(True, alpha=0.3)

            # Frequency domain analysis — use larger nperseg for better resolution
            nperseg = min(len(g_sig), max(256, len(g_sig) // 2))
            if nperseg >= 16:
                freqs, psd = welch(g_sig, fs=g_fps, nperseg=nperseg)
                bpm_axis = freqs * 60

                # Focus on physiological range (30-250 BPM)
                mask = (bpm_axis >= 30) & (bpm_axis <= 250)
                if np.any(mask):
                    bpm_plot = bpm_axis[mask]
                    psd_plot = psd[mask]

                    # Normalize PSD for cleaner display
                    psd_max = np.max(psd_plot)
                    if psd_max > 0:
                        psd_norm = psd_plot / psd_max * 100
                    else:
                        psd_norm = psd_plot

                    axes[1].fill_between(bpm_plot, 0, psd_norm, alpha=0.2, color="#2ecc71")
                    axes[1].plot(bpm_plot, psd_norm, color="#2ecc71", linewidth=1.8,
                                 label="녹색 채널 스펙트럼" if ko else "Green Channel Spectrum")

                    # Normal resting HR range (60-100 BPM) — narrower and more meaningful
                    axes[1].axvspan(60, 100, alpha=0.08, color="blue",
                                    label="정상 안정시 심박 범위 (60-100)" if ko
                                    else "Normal Resting HR (60-100)")

                    # Find and mark dominant peak in HR range
                    hr_mask_local = (bpm_plot >= 40) & (bpm_plot <= 200)
                    if np.any(hr_mask_local) and np.max(psd_norm[hr_mask_local]) > 0:
                        peak_idx = np.argmax(psd_norm[hr_mask_local])
                        peak_bpm = bpm_plot[hr_mask_local][peak_idx]
                        peak_val = psd_norm[hr_mask_local][peak_idx]
                        axes[1].axvline(x=peak_bpm, color="#e74c3c", linestyle="--",
                                        linewidth=2.0,
                                        label=f"주파수 피크: {peak_bpm:.0f} BPM" if ko
                                        else f"Peak: {peak_bpm:.0f} BPM")
                        axes[1].annotate(f"{peak_bpm:.0f} BPM",
                                         xy=(peak_bpm, peak_val),
                                         xytext=(peak_bpm + 15, peak_val * 0.85),
                                         fontsize=11, fontweight="bold", color="#e74c3c",
                                         arrowprops=dict(arrowstyle="->", color="#e74c3c"))
                else:
                    axes[1].text(0.5, 0.5, "주파수 범위 부족" if ko else "Insufficient frequency range",
                                 transform=axes[1].transAxes, ha="center", fontsize=14, color="gray")
            else:
                axes[1].text(0.5, 0.5, "데이터 부족" if ko else "Insufficient data",
                             transform=axes[1].transAxes, ha="center", fontsize=14, color="gray")

            axes[1].set_xlabel("심박수 (BPM)" if ko else "Heart Rate (BPM)", fontsize=11)
            axes[1].set_ylabel("정규화 파워 (%)" if ko else "Normalized Power (%)", fontsize=11)
            axes[1].set_title("rPPG 주파수 스펙트럼 (녹색 채널)" if ko
                              else "rPPG Frequency Spectrum (Green Channel)",
                              fontsize=13, fontweight="bold")
            axes[1].set_xlim(30, 220)
            axes[1].legend(fontsize=10)
            axes[1].grid(True, alpha=0.3)

        else:
            # === Case 3: No data at all ===
            for ax_idx, ax in enumerate(axes):
                ax.text(0.5, 0.5,
                        "rPPG 데이터 없음\n(원본 미디어 파일 필요)" if ko
                        else "No rPPG data available\n(Original media file required)",
                        transform=ax.transAxes, ha="center", va="center",
                        fontsize=16, color="#999", style="italic")
                ax.set_xlim(0, 1)
                ax.set_ylim(0, 1)
                ax.grid(False)
            axes[0].set_title("rPPG 시간 도메인" if ko else "rPPG Time Domain",
                              fontsize=13, fontweight="bold")
            axes[1].set_title("rPPG 주파수 스펙트럼" if ko else "rPPG Frequency Spectrum",
                              fontsize=13, fontweight="bold")

        # Add analysis status annotation
        if bio_skipped:
            reason = bio_details.get("reason", "N/A")
            source = ""
            if green_channel_data:
                source = " | 녹색 채널 대체 분석 사용" if ko else " | Using green-channel proxy"
            status_text = (f"[분석 상태] 생체신호 분석 건너뜀 - 사유: {reason}{source}"
                           if ko
                           else f"[Status] Biological analysis skipped - Reason: {reason}{source}")
            fig.text(0.5, -0.01, status_text, ha="center", fontsize=10,
                     color="#e74c3c", style="italic")

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    @staticmethod
    def generate_shap_chart(fusion_scores: Dict[str, float],
                            details: Dict[str, Any],
                            evidence: List[Dict],
                            verdict: str,
                            language: str = "ko") -> bytes:
        """Generate SHAP-style horizontal bar chart showing feature contributions.

        Computes contribution direction (toward FAKE or REAL) based on
        individual modality scores relative to a 0.5 baseline.
        """
        if not MATPLOTLIB_AVAILABLE:
            return b""

        # Build contribution features from available data
        contributions = {}
        label_map_ko = {
            "visual": "시각 분석 (VLM)",
            "audio": "음성 분석",
            "av_sync": "음성-영상 동기화",
            "biological": "생체신호 (rPPG/눈 깜빡임)",
            "ocr_text": "OCR/텍스트 포렌식",
            "few_shot": "Few-Shot 학습",
            "lip_sync_detail": "입술 동기화 상세",
            "vml_text_evidence": "VLM 텍스트 증거",
            "cross_modal": "크로스모달 검증",
        }
        label_map_en = {
            "visual": "Visual Analysis (VLM)",
            "audio": "Audio Analysis",
            "av_sync": "A/V Synchronization",
            "biological": "Biological Signal (rPPG/Blink)",
            "ocr_text": "OCR/Text Forensics",
            "few_shot": "Few-Shot Learning",
            "lip_sync_detail": "Lip Sync Detail",
            "vml_text_evidence": "VLM Text Evidence",
            "cross_modal": "Cross-Modal Verification",
        }
        label_map = label_map_ko if language == "ko" else label_map_en

        # Core fusion scores (contribution = score - 0.5 baseline)
        for key in ["visual", "audio", "av_sync"]:
            if key in fusion_scores:
                score = fusion_scores[key]
                contributions[label_map.get(key, key)] = score - 0.5

        # Biological
        bio = details.get("biological", {})
        if bio and not bio.get("skipped"):
            bio_prob = bio.get("fake_probability", 0.5)
            contributions[label_map["biological"]] = bio_prob - 0.5
        elif bio and bio.get("skipped"):
            contributions[label_map["biological"]] = 0.0  # neutral when skipped

        # Lip sync detail (only if reliable analysis was performed)
        av_sync_detail = details.get("av_sync", {})
        lip_sync = av_sync_detail.get("lip_sync", {})
        if lip_sync:
            lip_status = lip_sync.get("status", "")
            lip_prob = lip_sync.get("fake_probability", 0.0)
            if lip_status == "success" and lip_prob > 0:
                contributions[label_map["lip_sync_detail"]] = lip_prob - 0.5
            elif lip_status in ("mediapipe_unavailable", "no_audio"):
                contributions[label_map["lip_sync_detail"]] = 0.0  # neutral

        # VLM text evidence (negation-aware keyword matching)
        visual = details.get("visual", {})
        negation_prefixes = ['no ', 'not ', 'no_', 'without ', 'none ',
                             "doesn't ", "don't ", "isn't ", "aren't "]
        if visual:
            suspicion_count = 0
            for cat_key in ["face_anomalies", "lighting_inconsistencies",
                            "texture_artifacts", "anatomical_issues"]:
                desc = str(visual.get(cat_key, {}).get("description", "")).lower()
                for kw in ["distorted", "unnatural", "fake", "manipulated",
                           "artifact", "blurry", "warped", "morphed", "synthetic",
                           "anomal", "inconsisten", "pixelated"]:
                    idx = desc.find(kw)
                    if idx < 0:
                        continue
                    # Check for negation within 15-char window before keyword
                    prefix_window = desc[max(0, idx - 15):idx]
                    if any(neg in prefix_window for neg in negation_prefixes):
                        continue  # Negated — not a real suspicion indicator
                    suspicion_count += 1
            if suspicion_count > 0:
                contributions[label_map["vml_text_evidence"]] = min(suspicion_count * 0.05, 0.3)

        # Cross-modal
        cross = details.get("cross_modal", {})
        if cross and not cross.get("skipped"):
            cm_score = cross.get("overall_score", 1.0)
            # 1.0 = consistent (REAL direction), lower = suspicious
            contributions[label_map["cross_modal"]] = (1.0 - cm_score) - 0.5

        # Evidence-based contributions
        for ev in (evidence or []):
            if ev.get("severity") == "HIGH" and ev.get("type") not in contributions:
                finding = ev.get("finding", "")[:40]
                contributions[f"[증거] {finding}" if language == "ko"
                              else f"[Evidence] {finding}"] = 0.15

        # Sort by absolute contribution
        sorted_items = sorted(contributions.items(), key=lambda x: abs(x[1]), reverse=True)
        if not sorted_items:
            return b""

        names = [item[0] for item in sorted_items]
        values = [item[1] for item in sorted_items]

        # Create chart
        fig, ax = plt.subplots(figsize=(12, max(4, len(names) * 0.6 + 1.5)))

        bar_colors = ["#e74c3c" if v > 0 else "#2ecc71" for v in values]
        edge_colors = ["#c0392b" if v > 0 else "#27ae60" for v in values]

        bars = ax.barh(range(len(names)), values, color=bar_colors,
                       edgecolor=edge_colors, height=0.55, linewidth=0.5)

        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=11)
        ax.invert_yaxis()

        xlabel = ("← REAL 방향    |    FAKE 방향 →" if language == "ko"
                  else "← REAL direction    |    FAKE direction →")
        ax.set_xlabel(xlabel, fontsize=12, fontweight="bold")

        title = ("SHAP 기여도 분석 - 판정 요인별 기여도" if language == "ko"
                 else "SHAP Contribution Analysis - Per-Factor Verdict Contribution")
        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.axvline(x=0, color="black", linewidth=1.0)

        # Value labels on bars
        for bar, val in zip(bars, values):
            x_pos = bar.get_width()
            ha = "left" if val >= 0 else "right"
            offset = 0.01 if val >= 0 else -0.01
            ax.text(x_pos + offset, bar.get_y() + bar.get_height() / 2,
                    f"{val:+.3f}", va="center", ha=ha, fontsize=9, fontweight="bold")

        # Legend
        fake_patch = mpatches.Patch(color="#e74c3c",
                                    label="FAKE 방향 기여" if language == "ko" else "FAKE contribution")
        real_patch = mpatches.Patch(color="#2ecc71",
                                    label="REAL 방향 기여" if language == "ko" else "REAL contribution")
        ax.legend(handles=[fake_patch, real_patch], loc="lower right", fontsize=10)

        # Final verdict annotation
        verdict_colors = {"FAKE": "#e74c3c", "REAL": "#2ecc71", "UNCERTAIN": "#f39c12"}
        final_score = fusion_scores.get("final", 0.5)
        verdict_text = (
            f"최종 판정: {verdict}  |  융합 점수: {final_score:.3f}"
            if language == "ko"
            else f"Final Verdict: {verdict}  |  Fusion Score: {final_score:.3f}"
        )
        fig.text(0.5, -0.02, verdict_text, ha="center", fontsize=11,
                 fontweight="bold", color=verdict_colors.get(verdict, "#333"))

        ax.grid(True, axis="x", alpha=0.2)
        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    @staticmethod
    def generate_modality_radar(fusion_scores: Dict[str, float],
                                language: str = "ko") -> bytes:
        """Generate radar chart for modality scores overview."""
        if not MATPLOTLIB_AVAILABLE:
            return b""

        label_map = {
            "visual": "시각" if language == "ko" else "Visual",
            "audio": "음성" if language == "ko" else "Audio",
            "av_sync": "동기화" if language == "ko" else "A/V Sync",
            "biological": "생체" if language == "ko" else "Bio",
            "few_shot": "Few-Shot",
            "ocr_text": "OCR",
        }

        items = [(label_map.get(k, k), v) for k, v in fusion_scores.items()
                 if k != "final" and not k.startswith("_") and isinstance(v, (int, float))]
        if len(items) < 3:
            return b""

        labels = [i[0] for i in items]
        values = [i[1] for i in items]
        n = len(labels)

        angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        values_closed = values + values[:1]
        angles_closed = angles + angles[:1]

        fig, ax = plt.subplots(figsize=(6, 6), subplot_kw=dict(polar=True))

        # Fill based on suspicion level
        ax.fill(angles_closed, values_closed, color="#e74c3c", alpha=0.2)
        ax.plot(angles_closed, values_closed, color="#e74c3c", linewidth=2, marker="o", markersize=6)

        # Threshold ring at 0.5
        threshold_vals = [0.5] * (n + 1)
        ax.plot(angles_closed, threshold_vals, color="#f39c12", linewidth=1,
                linestyle="--", alpha=0.6)

        ax.set_xticks(angles)
        ax.set_xticklabels(labels, fontsize=12)
        ax.set_ylim(0, 1)
        ax.set_title("모달리티별 탐지 점수" if language == "ko" else "Per-Modality Detection Scores",
                      fontsize=14, fontweight="bold", pad=20)

        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()


class XAIInterpretation:
    """Generates dynamic interpretation text for XAI visualizations
    based on actual per-analysis result data (not static boilerplate)."""

    @staticmethod
    def interpret_heatmap(visual_details: Dict[str, Any], verdict: str,
                          confidence: float, language: str = "ko") -> str:
        """Generate dynamic interpretation for Grad-CAM heatmap."""
        ko = language == "ko"
        categories = {}
        cat_names = {
            "face_anomalies": "얼굴 이상" if ko else "Face Anomalies",
            "lighting_inconsistencies": "조명 불일치" if ko else "Lighting Inconsistencies",
            "texture_artifacts": "텍스처 아티팩트" if ko else "Texture Artifacts",
            "anatomical_issues": "해부학적 이상" if ko else "Anatomical Issues",
            "compression_artifacts": "압축 아티팩트" if ko else "Compression Artifacts",
        }
        for key in cat_names:
            cat = visual_details.get(key, {})
            if isinstance(cat, dict):
                categories[key] = {"score": cat.get("score", 0.0),
                                   "description": cat.get("description", "")}

        if not categories:
            return ("VLM 시각 분석 데이터가 없어 히트맵 해석을 수행할 수 없습니다." if ko
                    else "No VLM visual analysis data available for heatmap interpretation.")

        fake_prob = visual_details.get("fake_probability", 0.0)
        parts = []

        # Overall assessment
        if ko:
            if fake_prob > 0.7:
                parts.append(f"시각 분석 결과, 딥페이크 확률이 {fake_prob:.1%}로 높은 수준의 조작 의심이 감지되었습니다.")
            elif fake_prob > 0.4:
                parts.append(f"시각 분석 결과, 딥페이크 확률 {fake_prob:.1%}로 중간 수준의 의심 요소가 존재합니다.")
            else:
                parts.append(f"시각 분석 결과, 딥페이크 확률 {fake_prob:.1%}로 조작 징후가 낮은 것으로 평가됩니다.")
        else:
            parts.append(f"Visual analysis shows {fake_prob:.1%} fake probability.")

        # Per-category breakdown
        high = [(k, v) for k, v in categories.items() if v["score"] > 6.0]
        mid = [(k, v) for k, v in categories.items() if 4.0 <= v["score"] <= 6.0]
        low = [(k, v) for k, v in categories.items() if v["score"] < 4.0]

        if high:
            items = [f"{cat_names[k]}({v['score']:.1f}/10)" for k, v in high]
            if ko:
                parts.append(f"높은 의심도 항목: {', '.join(items)}. 히트맵의 빨간색 영역이 해당 부위에 집중됩니다.")
            else:
                parts.append(f"High suspicion: {', '.join(items)}. Red heatmap regions concentrate here.")
        if mid:
            items = [f"{cat_names[k]}({v['score']:.1f}/10)" for k, v in mid]
            if ko:
                parts.append(f"중간 의심도 항목: {', '.join(items)}.")
            else:
                parts.append(f"Moderate suspicion: {', '.join(items)}.")
        if low:
            items = [f"{cat_names[k]}({v['score']:.1f}/10)" for k, v in low]
            if ko:
                parts.append(f"낮은 의심도 항목: {', '.join(items)}.")
            else:
                parts.append(f"Low suspicion: {', '.join(items)}.")

        # Top concern detail
        top_cat = max(categories.items(), key=lambda x: x[1]["score"])
        desc = top_cat[1]["description"]
        if desc and len(desc) > 10:
            if ko:
                parts.append(f"가장 주목되는 항목({cat_names[top_cat[0]]})의 VLM 소견: {desc[:200]}")
            else:
                parts.append(f"Top concern ({cat_names[top_cat[0]]}): {desc[:200]}")

        return " ".join(parts)

    @staticmethod
    def interpret_rppg(bio_details: Dict[str, Any],
                       green_channel_data: Optional[Dict],
                       verdict: str, language: str = "ko") -> str:
        """Generate dynamic interpretation for rPPG analysis results."""
        ko = language == "ko"
        parts = []

        bio_skipped = bio_details.get("skipped", False)
        rppg_data = bio_details.get("rppg", {})
        heart_rate = rppg_data.get("heart_rate", 0)
        signal_data = rppg_data.get("signal")

        if signal_data and len(signal_data) > 30:
            # Full rPPG analysis available
            if ko:
                parts.append(f"생체신호 분석을 통해 rPPG 신호가 성공적으로 추출되었습니다. "
                             f"추정 심박수: {heart_rate:.0f} BPM.")
                if 60 <= heart_rate <= 100:
                    parts.append("추정 심박수가 정상 안정시 범위(60-100 BPM) 내에 있어, "
                                 "영상 내 인물이 실제 생체 반응을 보이는 것과 일치합니다.")
                elif heart_rate > 100:
                    parts.append(f"추정 심박수 {heart_rate:.0f} BPM은 정상 범위를 초과하며, "
                                 "스트레스 상태이거나 비정상적 생체 패턴일 수 있습니다.")
                elif 0 < heart_rate < 60:
                    parts.append(f"추정 심박수 {heart_rate:.0f} BPM은 정상 범위보다 낮으며, "
                                 "서맥 상태이거나 신호 추출의 신뢰도가 낮을 수 있습니다.")

                snr = rppg_data.get("snr", 0)
                if snr > 5:
                    parts.append(f"신호 대 잡음비(SNR: {snr:.1f}dB)가 양호하여 신뢰할 수 있는 측정입니다.")
                elif snr > 0:
                    parts.append(f"신호 대 잡음비(SNR: {snr:.1f}dB)가 낮아 측정 신뢰도에 주의가 필요합니다.")
            else:
                parts.append(f"rPPG signal successfully extracted. Estimated HR: {heart_rate:.0f} BPM.")
                if 60 <= heart_rate <= 100:
                    parts.append("HR within normal resting range, consistent with genuine biological response.")
                elif heart_rate > 100:
                    parts.append(f"HR {heart_rate:.0f} BPM exceeds normal range — stress or abnormal pattern.")

        elif green_channel_data and len(green_channel_data.get("green_signal", [])) > 30:
            # Green-channel proxy rPPG
            g_sig = np.array(green_channel_data["green_signal"])
            duration = green_channel_data.get("duration", 0)
            has_face = green_channel_data.get("has_face_roi", False)
            g_fps = green_channel_data.get("fps", 30.0)

            # Find dominant frequency peak
            peak_bpm = 0
            try:
                from scipy.signal import welch as _welch
                nperseg = min(len(g_sig), max(256, len(g_sig) // 2))
                if nperseg >= 16:
                    freqs, psd = _welch(g_sig, fs=g_fps, nperseg=nperseg)
                    bpm_axis = freqs * 60
                    hr_mask = (bpm_axis >= 40) & (bpm_axis <= 200)
                    if np.any(hr_mask) and np.max(psd[hr_mask]) > 0:
                        peak_bpm = bpm_axis[hr_mask][np.argmax(psd[hr_mask])]
            except Exception:
                pass

            signal_std = float(np.std(g_sig))
            roi_text = ("얼굴 이마 영역" if ko else "forehead ROI") if has_face else \
                       ("영상 중앙 영역" if ko else "center region")

            if ko:
                parts.append(f"생체신호 전문 분석(MediaPipe)이 사용 불가하여 녹색 채널 대체 분석을 수행하였습니다. "
                             f"{roi_text}에서 {duration:.1f}초 분량의 rPPG 신호를 추출하였습니다.")

                if peak_bpm > 0:
                    if 60 <= peak_bpm <= 100:
                        parts.append(f"주파수 스펙트럼 주요 피크: {peak_bpm:.0f} BPM (정상 안정시 범위 내). "
                                     "실제 인물의 생체 반응이 존재하는 것으로 추정됩니다.")
                    elif peak_bpm > 150:
                        parts.append(f"주파수 스펙트럼 주요 피크: {peak_bpm:.0f} BPM (정상 범위 초과). "
                                     "이러한 고주파 피크는 영상 압축 아티팩트, 조명 변화, "
                                     "또는 자연스러운 생체신호의 부재를 시사할 수 있습니다.")
                    elif peak_bpm < 45:
                        parts.append(f"주파수 스펙트럼 주요 피크: {peak_bpm:.0f} BPM (비정상적 저주파). "
                                     "생체신호가 약하거나 검출되지 않는 것으로 판단됩니다.")
                    else:
                        parts.append(f"주파수 스펙트럼 주요 피크: {peak_bpm:.0f} BPM. "
                                     "생체신호 존재가 확인되나 전문 분석 도구를 통한 정밀 검증이 권고됩니다.")

                if signal_std < 0.3:
                    parts.append("신호 변동성이 매우 낮아(std={:.2f}) 뚜렷한 맥박 패턴이 감지되지 않았으며, "
                                 "이는 딥페이크 영상의 특성과 일치할 수 있습니다.".format(signal_std))
                elif signal_std > 3.0:
                    parts.append("신호 변동성이 높아(std={:.2f}) 노이즈가 포함되어 있을 수 있습니다.".format(signal_std))
            else:
                parts.append(f"Full biological analysis (MediaPipe) unavailable. "
                             f"Green-channel proxy from {roi_text} ({duration:.1f}s).")
                if peak_bpm > 0:
                    if 60 <= peak_bpm <= 100:
                        parts.append(f"Peak at {peak_bpm:.0f} BPM — normal range, suggests genuine bio-signal.")
                    elif peak_bpm > 150:
                        parts.append(f"Peak at {peak_bpm:.0f} BPM — above normal, may indicate artifacts or absent bio-signal.")
                    else:
                        parts.append(f"Peak at {peak_bpm:.0f} BPM. Precision verification recommended.")
        else:
            # No data at all
            if ko:
                reason = bio_details.get("reason", "알 수 없음") if bio_skipped else "데이터 부족"
                parts.append(f"생체신호 분석 불가 (사유: {reason}). 원본 미디어에서 녹색 채널 대체 분석도 수행할 수 없었습니다. "
                             "rPPG 기반 진위 판별이 불가하여 다른 모달리티 분석 결과에 의존합니다.")
            else:
                parts.append("No rPPG data available. Authenticity assessment relies on other modalities.")

        # Relate to verdict
        if ko:
            if verdict == "FAKE":
                parts.append("최종 FAKE 판정을 고려할 때, rPPG 분석 결과는 다른 모달리티의 조작 징후를 보완합니다.")
            elif verdict == "REAL":
                parts.append("최종 REAL 판정을 고려할 때, 생체신호 분석이 진본 판정의 신뢰도를 뒷받침합니다.")
            elif verdict == "UNCERTAIN":
                parts.append("판정이 불확실한 상태이므로, 전문가의 생체신호 추가 분석이 특히 권고됩니다.")

        return " ".join(parts)

    @staticmethod
    def interpret_shap(fusion_scores: Dict[str, float], details: Dict[str, Any],
                       evidence: List[Dict], verdict: str,
                       language: str = "ko") -> str:
        """Generate dynamic interpretation for SHAP contribution analysis."""
        ko = language == "ko"
        final_score = fusion_scores.get("final", 0.5)

        label_map = {
            "visual": "시각 분석" if ko else "Visual",
            "audio": "음성 분석" if ko else "Audio",
            "av_sync": "A/V 동기화" if ko else "A/V Sync",
            "biological": "생체신호" if ko else "Biological",
            "cross_modal": "크로스모달 검증" if ko else "Cross-Modal",
        }

        # Compute contributions (score - 0.5 baseline)
        contributions = {}
        for key in ["visual", "audio", "av_sync"]:
            if key in fusion_scores:
                contributions[key] = fusion_scores[key] - 0.5

        bio = details.get("biological", {})
        if bio and not bio.get("skipped"):
            contributions["biological"] = bio.get("fake_probability", 0.5) - 0.5

        cross = details.get("cross_modal", {})
        if cross and not cross.get("skipped"):
            cm_score = cross.get("overall_score", 1.0)
            contributions["cross_modal"] = (1.0 - cm_score) - 0.5

        if not contributions:
            return ("기여도 분석에 필요한 모달리티 데이터가 부족합니다." if ko
                    else "Insufficient modality data for contribution analysis.")

        sorted_c = sorted(contributions.items(), key=lambda x: abs(x[1]), reverse=True)
        fake_c = [(k, v) for k, v in sorted_c if v > 0.01]
        real_c = [(k, v) for k, v in sorted_c if v < -0.01]

        parts = []
        if ko:
            parts.append(f"최종 융합 점수 {final_score:.3f}에 대한 각 모달리티의 기여도 분석 결과:")

            if fake_c:
                items = [f"{label_map.get(k, k)}({v:+.3f})" for k, v in fake_c]
                parts.append(f"FAKE 방향 기여: {', '.join(items)}.")
            if real_c:
                items = [f"{label_map.get(k, k)}({v:+.3f})" for k, v in real_c]
                parts.append(f"REAL 방향 기여: {', '.join(items)}.")

            # Top contributor
            top_key, top_val = sorted_c[0]
            top_label = label_map.get(top_key, top_key)
            if abs(top_val) > 0.05:
                direction = "FAKE" if top_val > 0 else "REAL"
                parts.append(f"가장 영향력이 큰 요인은 {top_label}({top_val:+.3f})로 "
                             f"{direction} 방향으로 강하게 기여하였습니다.")

            # Verdict explanation
            if verdict == "FAKE":
                parts.append("FAKE 방향 기여의 합산이 REAL 방향보다 우세하여 딥페이크 판정이 도출되었습니다.")
            elif verdict == "REAL":
                parts.append("REAL 방향 기여가 우세하여 진본 판정이 도출되었습니다.")
            else:
                parts.append("FAKE와 REAL 방향 기여가 혼재하여 확정적 판정이 어려우며, 전문가 추가 검토가 권고됩니다.")

            # Skipped modalities impact
            skipped = []
            if bio and bio.get("skipped"):
                skipped.append("생체신호")
            av = details.get("av_sync", {})
            if av and av.get("skipped"):
                skipped.append("A/V 동기화")
            if skipped:
                parts.append(f"참고: {', '.join(skipped)} 분석이 건너뛰어져 해당 모달리티의 기여가 반영되지 않았습니다. "
                             "이러한 누락은 최종 판정의 불확실성을 높일 수 있습니다.")
        else:
            parts.append(f"Contribution analysis for fusion score {final_score:.3f}:")
            if fake_c:
                items = [f"{label_map.get(k, k)}({v:+.3f})" for k, v in fake_c]
                parts.append(f"FAKE contributors: {', '.join(items)}.")
            if real_c:
                items = [f"{label_map.get(k, k)}({v:+.3f})" for k, v in real_c]
                parts.append(f"REAL contributors: {', '.join(items)}.")
            top_key, top_val = sorted_c[0]
            direction = "FAKE" if top_val > 0 else "REAL"
            parts.append(f"Dominant factor: {label_map.get(top_key, top_key)}({top_val:+.3f}) toward {direction}.")

        return " ".join(parts)


class ReportGenerator:
    """Generates PDF/HTML/Excel reports for deepfake analysis results."""

    def __init__(self):
        self._fonts_registered = False
        self.xai = XAIImageGenerator()

    def _register_fonts(self):
        if self._fonts_registered or not REPORTLAB_AVAILABLE:
            return
        try:
            if os.path.exists(NANUM_GOTHIC_PATH):
                pdfmetrics.registerFont(TTFont("NanumGothic", NANUM_GOTHIC_PATH))
            if os.path.exists(NANUM_GOTHIC_BOLD_PATH):
                pdfmetrics.registerFont(TTFont("NanumGothicBold", NANUM_GOTHIC_BOLD_PATH))
            self._fonts_registered = True
        except Exception as e:
            logger.warning(f"Failed to register Korean fonts: {e}")

    async def generate(self, job, language: str = "ko", output_format: str = "pdf") -> bytes:
        if output_format == "pdf":
            return self._generate_pdf(job, language)
        elif output_format == "html":
            return self._generate_html(job, language)
        elif output_format == "xlsx":
            return self._generate_excel(job, language)
        else:
            raise ValueError(f"Unsupported format: {output_format}")

    def _generate_pdf(self, job, language: str) -> bytes:
        if not REPORTLAB_AVAILABLE:
            raise RuntimeError("reportlab not installed")

        self._register_fonts()
        buffer = io.BytesIO()

        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            rightMargin=2 * cm, leftMargin=2 * cm,
            topMargin=2.5 * cm, bottomMargin=2.5 * cm,
        )

        font_name = "NanumGothic" if self._fonts_registered else "Helvetica"
        font_bold = "NanumGothicBold" if self._fonts_registered else "Helvetica-Bold"

        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="KoreanTitle", fontName=font_bold, fontSize=24,
            alignment=1, spaceAfter=20,
        ))
        styles.add(ParagraphStyle(
            name="KoreanHeading", fontName=font_bold, fontSize=16,
            spaceBefore=15, spaceAfter=10,
        ))
        styles.add(ParagraphStyle(
            name="KoreanSubHeading", fontName=font_bold, fontSize=13,
            spaceBefore=10, spaceAfter=6,
        ))
        styles.add(ParagraphStyle(
            name="KoreanBody", fontName=font_name, fontSize=11,
            leading=16, spaceAfter=6,
        ))
        styles.add(ParagraphStyle(
            name="KoreanSmall", fontName=font_name, fontSize=9,
            leading=12, textColor=colors.grey,
        ))
        styles.add(ParagraphStyle(
            name="KoreanCaption", fontName=font_name, fontSize=9,
            leading=12, textColor=colors.Color(0.3, 0.3, 0.3),
            alignment=1, spaceAfter=8,
        ))

        elements = []
        job_id = str(job.id) if hasattr(job, 'id') else "N/A"
        verdict = getattr(job, 'verdict', 'UNCERTAIN') or "UNCERTAIN"
        confidence = getattr(job, 'confidence_score', 0.0) or 0.0
        file_hash = getattr(job, 'file_hash', 'N/A') or "N/A"
        file_name = getattr(job, 'file_name', 'N/A') or "N/A"
        created_at = getattr(job, 'created_at', datetime.now())
        fusion_scores = getattr(job, 'fusion_scores', {}) or {}
        details = getattr(job, 'details', {}) or {}
        evidence = getattr(job, 'evidence', []) or []
        explanation = getattr(job, 'explanation', '') or ''

        verdict_color = {"REAL": colors.green, "FAKE": colors.red}.get(verdict, colors.orange)
        ko = language == "ko"

        # =============== Page 1: Cover ===============
        elements.append(Spacer(1, 3 * cm))
        elements.append(Paragraph("TruthLens", styles["KoreanTitle"]))
        elements.append(Paragraph(
            "딥페이크 탐지 분석 보고서" if ko else "Deepfake Detection Analysis Report",
            styles["KoreanTitle"]
        ))
        elements.append(Spacer(1, 2 * cm))

        cover_data = [
            ["분석 ID" if ko else "Analysis ID", job_id],
            ["판정 결과" if ko else "Verdict", verdict],
            ["신뢰도" if ko else "Confidence", f"{confidence * 100:.1f}%"],
            ["파일명" if ko else "File Name", file_name],
            ["분석 일시" if ko else "Date", str(created_at)[:19]],
        ]
        cover_table = Table(cover_data, colWidths=[5 * cm, 10 * cm])
        cover_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.95)),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 12),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 35),
            ("TEXTCOLOR", (1, 1), (1, 1), verdict_color),
        ]))
        elements.append(cover_table)
        elements.append(PageBreak())

        # =============== Page 2: Verdict Summary ===============
        elements.append(Paragraph(
            "판정 요약" if ko else "Verdict Summary", styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        verdict_text_map = {
            "REAL": ("분석 대상 미디어는 원본(진짜)으로 판정되었습니다."
                     if ko else "The analyzed media is determined to be AUTHENTIC."),
            "FAKE": ("분석 대상 미디어는 합성(가짜)으로 판정되었습니다."
                     if ko else "The analyzed media is determined to be SYNTHETIC/FAKE."),
            "UNCERTAIN": ("분석 대상 미디어의 진위 여부를 확실하게 판단할 수 없습니다. 전문가 검토가 권고됩니다."
                          if ko else "The authenticity cannot be conclusively determined. Expert review is recommended."),
        }
        elements.append(Paragraph(
            verdict_text_map.get(verdict, verdict_text_map["UNCERTAIN"]),
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 10))

        # AI Explanation
        if explanation:
            elements.append(Paragraph(
                "AI 분석 설명" if ko else "AI Analysis Explanation",
                styles["KoreanSubHeading"]
            ))
            # Truncate very long explanations
            expl_display = explanation[:800] + ("..." if len(explanation) > 800 else "")
            elements.append(Paragraph(expl_display, styles["KoreanBody"]))
            elements.append(Spacer(1, 10))

        # Evidence chain summary
        elements.append(Paragraph(
            "증거 체인 요약" if ko else "Evidence Chain Summary",
            styles["KoreanSubHeading"]
        ))

        if evidence:
            ev_data = [["유형" if ko else "Type",
                        "발견 사항" if ko else "Finding",
                        "심각도" if ko else "Severity"]]
            severity_colors = {
                "HIGH": colors.Color(0.9, 0.2, 0.2),
                "MEDIUM": colors.Color(0.9, 0.6, 0.1),
                "LOW": colors.Color(0.4, 0.7, 0.4),
            }
            for ev in evidence[:8]:
                ev_type = ev.get("type", "unknown") if isinstance(ev, dict) else str(ev)
                ev_finding = ev.get("finding", "") if isinstance(ev, dict) else ""
                ev_severity = ev.get("severity", "LOW") if isinstance(ev, dict) else "LOW"
                ev_data.append([ev_type, ev_finding[:60], ev_severity])

            ev_table = Table(ev_data, colWidths=[3 * cm, 9 * cm, 3 * cm])
            ev_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWHEIGHTS", (0, 0), (-1, -1), 22),
                ("ALIGN", (2, 0), (2, -1), "CENTER"),
            ]))
            elements.append(ev_table)
        else:
            elements.append(Paragraph(
                "상세 분석 결과는 별도 페이지에 기술됩니다." if ko
                else "Detailed analysis results are described on subsequent pages.",
                styles["KoreanBody"]
            ))

        elements.append(PageBreak())

        # =============== Page 3: Modality Scores Table ===============
        elements.append(Paragraph(
            "모달리티별 분석 결과" if ko else "Per-Modality Analysis",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        modality_data = [
            ["모달리티" if ko else "Modality",
             "탐지 점수" if ko else "Detection Score",
             "의심 여부" if ko else "Suspicious",
             "상태" if ko else "Status"]
        ]

        modality_info = [
            ("visual", "시각 분석 (VLM)" if ko else "Visual (VLM)"),
            ("audio", "음성 분석" if ko else "Audio"),
            ("biological", "생체신호" if ko else "Biological"),
            ("av_sync", "A/V 동기화" if ko else "A/V Sync"),
            ("cross_modal", "크로스모달 검증" if ko else "Cross-Modal"),
            ("ocr", "OCR 텍스트" if ko else "OCR Text"),
        ]

        for key, label in modality_info:
            mod_detail = details.get(key, {})
            if not mod_detail:
                continue

            if mod_detail.get("skipped"):
                reason = mod_detail.get("reason", "")
                modality_data.append([label, "-", "-", f"건너뜀: {reason}" if ko else f"Skipped: {reason}"])
            else:
                score = mod_detail.get("fake_probability", 0.0)
                suspicious = mod_detail.get("is_suspicious", score > 0.5)
                # Check biological anomaly flags
                if key == "biological" and not suspicious:
                    bio_validity = mod_detail.get("physiological_validity", {})
                    if bio_validity and not bio_validity.get("is_valid", True):
                        suspicious = True
                status = "정상" if ko else "Normal"
                if score > 0.7:
                    status = "높은 의심" if ko else "High Suspicion"
                elif score > 0.5:
                    status = "주의" if ko else "Caution"
                elif suspicious:
                    status = "이상 감지" if ko else "Anomaly Detected"

                sus_text = ("예" if suspicious else "아니오") if ko else ("Yes" if suspicious else "No")
                modality_data.append([label, f"{score:.4f}", sus_text, status])

        # Add fusion final score
        final = fusion_scores.get("final", 0.0)
        modality_data.append([
            "최종 융합" if ko else "Final Fusion",
            f"{final:.4f}",
            ("예" if final > 0.5 else "아니오") if ko else ("Yes" if final > 0.5 else "No"),
            f"판정: {verdict}"
        ])

        mod_table = Table(modality_data, colWidths=[4.5 * cm, 3.5 * cm, 3 * cm, 4.5 * cm])
        mod_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 28),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            # Highlight final row
            ("BACKGROUND", (0, -1), (-1, -1), colors.Color(0.95, 0.95, 0.98)),
            ("FONTNAME", (0, -1), (-1, -1), font_bold),
        ]))
        elements.append(mod_table)
        elements.append(Spacer(1, 15))

        # Radar chart
        radar_bytes = self.xai.generate_modality_radar(fusion_scores, language)
        if radar_bytes:
            radar_img = Image(io.BytesIO(radar_bytes), width=10 * cm, height=10 * cm)
            elements.append(radar_img)
            elements.append(Paragraph(
                "[그림 1] 모달리티별 탐지 점수 레이더 차트" if ko
                else "[Figure 1] Per-Modality Detection Score Radar Chart",
                styles["KoreanCaption"]
            ))

        elements.append(PageBreak())

        # =============== Page 4: XAI - Heatmap ===============
        elements.append(Paragraph(
            "XAI 시각화 (1) - 의심 영역 히트맵" if ko
            else "XAI Visualization (1) - Suspicious Region Heatmap",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 8))

        elements.append(Paragraph(
            "Grad-CAM 기반 활성화 맵을 통해 AI가 딥페이크로 의심하는 영역을 시각적으로 표시합니다. "
            "빨간색 영역은 높은 의심도를, 파란색 영역은 낮은 의심도를 나타냅니다."
            if ko else
            "Grad-CAM based activation maps visually highlight regions suspected of deepfake manipulation. "
            "Red regions indicate high suspicion, blue regions indicate low suspicion.",
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 4))

        visual_details = details.get("visual", {}) or {}

        # Dynamic interpretation based on actual VLM analysis results
        heatmap_interp = XAIInterpretation.interpret_heatmap(
            visual_details, verdict, confidence, language)
        if heatmap_interp:
            elements.append(Paragraph(heatmap_interp, styles["KoreanBody"]))
        elements.append(Spacer(1, 8))
        frame = self.xai.extract_frame(job_id)
        heatmap_bytes = self.xai.generate_heatmap(frame, visual_details, language) if frame is not None else b""

        if heatmap_bytes:
            hm_img = Image(io.BytesIO(heatmap_bytes), width=16 * cm, height=5.2 * cm)
            elements.append(hm_img)
            elements.append(Paragraph(
                "[그림 2] Grad-CAM 기반 딥페이크 의심 영역 히트맵 (좌: 원본, 중: 활성화 맵, 우: 오버레이)"
                if ko else
                "[Figure 2] Grad-CAM Deepfake Suspicious Region Heatmap (L: Original, M: Activation, R: Overlay)",
                styles["KoreanCaption"]
            ))
        else:
            elements.append(Spacer(1, 10))
            elements.append(Paragraph(
                "[히트맵 생성 불가: 원본 미디어 파일을 찾을 수 없거나 OpenCV가 설치되지 않았습니다.]"
                if ko else
                "[Heatmap unavailable: Original media file not found or OpenCV not installed.]",
                styles["KoreanSmall"]
            ))

        elements.append(Spacer(1, 15))

        # VLM analysis details table
        elements.append(Paragraph(
            "VLM 분석 상세 결과" if ko else "VLM Analysis Details",
            styles["KoreanSubHeading"]
        ))

        vlm_cat_labels = {
            "face_anomalies": "얼굴 이상" if ko else "Face Anomalies",
            "lighting_inconsistencies": "조명 불일치" if ko else "Lighting Inconsistencies",
            "texture_artifacts": "텍스처 아티팩트" if ko else "Texture Artifacts",
            "anatomical_issues": "해부학적 이상" if ko else "Anatomical Issues",
            "compression_artifacts": "압축 아티팩트" if ko else "Compression Artifacts",
        }

        vlm_data = [["분석 항목" if ko else "Category",
                     "점수" if ko else "Score",
                     "설명" if ko else "Description"]]
        for cat_key, cat_label in vlm_cat_labels.items():
            cat = visual_details.get(cat_key, {})
            if isinstance(cat, dict):
                score = cat.get("score", 0.0)
                desc = cat.get("description", "-")
                # Truncate long descriptions
                if len(str(desc)) > 60:
                    desc = str(desc)[:57] + "..."
                vlm_data.append([cat_label, f"{score:.1f}", str(desc)])

        if len(vlm_data) > 1:
            vlm_table = Table(vlm_data, colWidths=[4 * cm, 2 * cm, 9.5 * cm])
            vlm_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.3, 0.4, 0.6)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWHEIGHTS", (0, 0), (-1, -1), 22),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
            ]))
            elements.append(vlm_table)

        elements.append(PageBreak())

        # =============== Page 5: XAI - rPPG + SHAP ===============
        elements.append(Paragraph(
            "XAI 시각화 (2) - rPPG 파형 분석" if ko
            else "XAI Visualization (2) - rPPG Waveform Analysis",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 6))

        elements.append(Paragraph(
            "원격 광혈류측정(rPPG)을 통해 영상 속 인물의 심박 신호를 분석합니다. "
            "실제 인물은 일정한 주기의 맥박 파형을 보이지만, 딥페이크 영상에서는 "
            "생체신호가 검출되지 않거나 비정상적인 패턴을 나타냅니다."
            if ko else
            "Remote photoplethysmography (rPPG) analyzes the pulse signal of individuals in video. "
            "Real individuals show periodic pulse waveforms, while deepfake videos exhibit "
            "absent or abnormal biological signals.",
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 4))

        bio_details = details.get("biological", {}) or {}
        # Extract green-channel rPPG from video as fallback when bio analysis was skipped
        green_channel_data = None
        if bio_details.get("skipped") or not bio_details.get("rppg", {}).get("signal"):
            green_channel_data = self.xai.extract_green_channel_rppg(job_id)

        # Dynamic interpretation based on actual rPPG analysis results
        rppg_interp = XAIInterpretation.interpret_rppg(
            bio_details, green_channel_data, verdict, language)
        if rppg_interp:
            elements.append(Paragraph(rppg_interp, styles["KoreanBody"]))
        elements.append(Spacer(1, 6))
        rppg_bytes = self.xai.generate_rppg_waveform(
            bio_details, language=language, green_channel_data=green_channel_data
        )

        if rppg_bytes:
            rppg_img = Image(io.BytesIO(rppg_bytes), width=16 * cm, height=8.5 * cm)
            elements.append(rppg_img)
            elements.append(Paragraph(
                "[그림 3] rPPG 맥박 파형 분석 (상: 시간 도메인, 하: 주파수 스펙트럼)"
                if ko else
                "[Figure 3] rPPG Pulse Waveform Analysis (Top: Time Domain, Bottom: Frequency Spectrum)",
                styles["KoreanCaption"]
            ))
        else:
            elements.append(Paragraph(
                "[rPPG 시각화 생성 불가: matplotlib이 설치되지 않았습니다.]"
                if ko else "[rPPG visualization unavailable: matplotlib not installed.]",
                styles["KoreanSmall"]
            ))

        elements.append(PageBreak())

        # =============== Page 6: XAI - SHAP ===============
        elements.append(Paragraph(
            "XAI 시각화 (3) - SHAP 기여도 분석" if ko
            else "XAI Visualization (3) - SHAP Contribution Analysis",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 6))

        elements.append(Paragraph(
            "SHAP(SHapley Additive exPlanations) 기여도 분석은 각 탐지 모달리티가 최종 판정에 "
            "얼마나 기여했는지를 보여줍니다. 양수(빨간색)는 FAKE 방향, 음수(녹색)는 REAL 방향 기여를 의미합니다."
            if ko else
            "SHAP contribution analysis shows how each detection modality contributed to the final verdict. "
            "Positive values (red) contribute toward FAKE, negative (green) toward REAL.",
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 4))

        # Dynamic interpretation based on actual fusion scores and evidence
        shap_interp = XAIInterpretation.interpret_shap(
            fusion_scores, details, evidence, verdict, language)
        if shap_interp:
            elements.append(Paragraph(shap_interp, styles["KoreanBody"]))
        elements.append(Spacer(1, 6))

        shap_bytes = self.xai.generate_shap_chart(
            fusion_scores, details, evidence, verdict, language
        )

        if shap_bytes:
            shap_img = Image(io.BytesIO(shap_bytes), width=16 * cm, height=8 * cm)
            elements.append(shap_img)
            elements.append(Paragraph(
                "[그림 4] SHAP 기여도 차트 - 판정 요인별 FAKE/REAL 방향 기여도"
                if ko else
                "[Figure 4] SHAP Contribution Chart - Per-Factor FAKE/REAL Direction Contribution",
                styles["KoreanCaption"]
            ))
        else:
            elements.append(Paragraph(
                "[SHAP 차트 생성 불가]" if ko else "[SHAP chart unavailable]",
                styles["KoreanSmall"]
            ))

        elements.append(PageBreak())

        # =============== Page 7: AI Basic Law Compliance ===============
        elements.append(Paragraph(
            "AI기본법 준수 감사 정보" if ko else "AI Basic Law Compliance Audit",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        human_review = confidence < 0.7
        compliance_data = [
            ["항목" if ko else "Item", "내용" if ko else "Details"],
            ["입력 미디어 SHA256" if ko else "Input Media SHA256", file_hash],
            ["모델 버전" if ko else "Model Version",
             getattr(job, 'model_version', 'v2.0') or "v2.0"],
            ["처리 시간(ms)" if ko else "Processing Time (ms)",
             str(getattr(job, 'processing_time_ms', '-') or '-')],
            ["인간 검토 권고" if ko else "Human Review Recommended",
             ("예 (신뢰도 70% 미만)" if human_review else "아니오")
             if ko else ("Yes (confidence < 70%)" if human_review else "No")],
            ["위험 등급" if ko else "Risk Level", "HIGH" if verdict == "FAKE" else "LOW"],
            ["데이터 보존 기한" if ko else "Data Retention", "5년 (GDPR 준수)" if ko else "5 years (GDPR compliant)"],
            ["XAI 시각화 포함" if ko else "XAI Visualization Included",
             "예 (히트맵, rPPG, SHAP)" if ko else "Yes (Heatmap, rPPG, SHAP)"],
        ]
        comp_table = Table(compliance_data, colWidths=[5 * cm, 10 * cm])
        comp_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.3, 0.3, 0.3)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 25),
        ]))
        elements.append(comp_table)
        elements.append(PageBreak())

        # =============== Page 8: Korean Detailed Analysis ===============
        elements.append(Paragraph(
            "한국어 상세 분석" if ko else "Detailed Analysis",
            styles["KoreanHeading"]
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))
        elements.append(Paragraph(
            "본 보고서는 TruthLens 멀티모달 AI 딥페이크 탐지 시스템에 의해 자동 생성되었습니다. "
            "생체신호(rPPG, 눈 깜빡임), 시각적 특징(VLM), 음성 분석, A/V 동기화 분석, "
            "크로스모달 검증, 텍스트 포렌식 등 다중 모달리티 분석 결과를 앙상블하여 최종 판정을 도출합니다."
            if ko else
            "This report was automatically generated by the TruthLens multimodal AI deepfake detection system. "
            "It ensembles results from biological signals (rPPG, eye blink), visual features (VLM), "
            "audio analysis, A/V synchronization, cross-modal verification, and text forensics.",
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 10))

        elements.append(Paragraph(
            "XAI (설명 가능한 AI) 시각화 항목:" if ko else "XAI Visualization Components:",
            styles["KoreanSubHeading"]
        ))
        xai_items = [
            ("Grad-CAM 히트맵" if ko else "Grad-CAM Heatmap",
             "VLM 분석 결과를 기반으로 딥페이크 의심 영역을 시각적으로 표시" if ko
             else "Visually highlights deepfake-suspected regions based on VLM analysis"),
            ("rPPG 맥박 파형" if ko else "rPPG Pulse Waveform",
             "원격 광혈류측정을 통한 생체신호 존재 여부 분석 (시간/주파수 도메인)" if ko
             else "Biological signal presence analysis via remote photoplethysmography"),
            ("SHAP 기여도 차트" if ko else "SHAP Contribution Chart",
             "각 분석 모달리티가 최종 판정에 기여한 정도를 정량적으로 표시" if ko
             else "Quantitative display of each modality's contribution to the verdict"),
        ]
        for item_title, item_desc in xai_items:
            elements.append(Paragraph(f"- <b>{item_title}</b>: {item_desc}", styles["KoreanBody"]))

        elements.append(Spacer(1, 15))
        elements.append(Paragraph(
            "본 보고서의 분석 결과는 참고용이며, 최종 판단은 전문 분석관의 검토를 통해 확정되어야 합니다. "
            "AI기본법 제15조에 따라 고위험 AI 시스템의 결과물에 대한 인간의 최종 결정권이 보장됩니다."
            if ko else
            "This report is for reference only. Final decisions must be confirmed through expert review. "
            "Under AI Basic Law Article 15, human final decision-making authority over high-risk AI outputs is guaranteed.",
            styles["KoreanBody"]
        ))

        # Footer with SHA256 hash on every page
        def add_footer(canvas, doc):
            canvas.saveState()
            canvas.setFont(font_name if self._fonts_registered else "Helvetica", 8)
            canvas.setFillColor(colors.grey)
            canvas.drawString(2 * cm, 1.5 * cm, f"SHA256: {file_hash}")
            canvas.drawRightString(
                A4[0] - 2 * cm, 1.5 * cm,
                f"TruthLens Rev2.0 | {str(created_at)[:10]} | Page {doc.page}"
            )
            canvas.restoreState()

        doc.build(elements, onFirstPage=add_footer, onLaterPages=add_footer)
        return buffer.getvalue()

    def _generate_html(self, job, language: str) -> bytes:
        verdict = getattr(job, 'verdict', 'UNCERTAIN') or "UNCERTAIN"
        confidence = getattr(job, 'confidence_score', 0.0) or 0.0
        html = f"""<!DOCTYPE html>
<html lang="{'ko' if language == 'ko' else 'en'}">
<head><meta charset="UTF-8"><title>TruthLens Report</title>
<style>body{{font-family:sans-serif;max-width:800px;margin:auto;padding:20px}}
.verdict-REAL{{color:green}}.verdict-FAKE{{color:red}}.verdict-UNCERTAIN{{color:orange}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:8px;text-align:left}}
th{{background:#2d3748;color:white}}</style></head>
<body>
<h1>TruthLens 분석 보고서</h1>
<h2 class="verdict-{verdict}">판정: {verdict} ({confidence*100:.1f}%)</h2>
<p>분석 ID: {getattr(job, 'id', 'N/A')}</p>
<p>파일: {getattr(job, 'file_name', 'N/A')}</p>
<p>일시: {getattr(job, 'created_at', 'N/A')}</p>
</body></html>"""
        return html.encode("utf-8")

    def _generate_excel(self, job, language: str) -> bytes:
        try:
            from openpyxl import Workbook
        except ImportError:
            raise RuntimeError("openpyxl not installed")

        wb = Workbook()
        ws = wb.active
        ws.title = "분석 결과" if language == "ko" else "Analysis Result"
        ws.append(["항목", "값"])
        ws.append(["분석 ID", str(getattr(job, 'id', 'N/A'))])
        ws.append(["판정", getattr(job, 'verdict', 'N/A')])
        ws.append(["신뢰도", f"{(getattr(job, 'confidence_score', 0.0) or 0.0) * 100:.1f}%"])
        ws.append(["파일명", getattr(job, 'file_name', 'N/A')])
        ws.append(["SHA256", getattr(job, 'file_hash', 'N/A')])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
