"""
Enhanced Blink and Micro-Expression Analyzer for TruthLens Rev2.0.

Features:
1. MediaPipe FaceMesh 468 landmark-based precise EAR calculation
2. Blink pattern statistics (frequency, duration, regularity)
3. Kolmogorov-Smirnov test for blink regularity detection
4. Micro-expression detection via Action Unit tracking
5. Left/right eye asymmetry analysis
"""

import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from loguru import logger

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from core.mediapipe_compat import create_face_mesh
    MP_AVAILABLE = True
except ImportError:
    MP_AVAILABLE = False

from scipy.stats import kstest, uniform
from scipy.signal import find_peaks


# MediaPipe FaceMesh eye landmark indices
LEFT_EYE_UPPER = [386, 374, 373, 390, 388, 387]
LEFT_EYE_LOWER = [263, 466, 388, 387, 386, 385]
LEFT_EYE_INDICES = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
RIGHT_EYE_INDICES = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]

# EAR landmark pairs (upper-lower for each eye)
LEFT_EAR_LANDMARKS = [(386, 374), (387, 373), (388, 390)]
LEFT_EAR_HORIZONTAL = (263, 362)
RIGHT_EAR_LANDMARKS = [(159, 145), (158, 153), (157, 154)]
RIGHT_EAR_HORIZONTAL = (33, 133)


@dataclass
class BlinkAnalysisResult:
    """Blink analysis result."""
    blink_rate: float           # blinks per minute
    blink_regularity_score: float  # KS-test based (0=irregular/natural, 1=too regular/fake)
    avg_blink_duration_ms: float
    asymmetry_score: float      # 0=symmetric, 1=highly asymmetric
    micro_expression_detected: bool
    micro_expression_count: int
    confidence: float
    verdict: str                # NATURAL, SUSPICIOUS, SYNTHETIC
    details: Dict


class BlinkAnalyzer:
    """Enhanced blink and micro-expression analyzer."""

    def __init__(self, fps: float = 30.0):
        self.fps = fps
        self.ear_threshold = 0.21  # EAR threshold for blink detection
        self.min_blink_frames = 2   # Minimum frames for a blink
        self.max_blink_frames = int(fps * 0.5)  # Maximum 500ms blink

        self._face_mesh = None
        if MP_AVAILABLE:
            self._face_mesh = create_face_mesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
            )

    def analyze(self, frames: np.ndarray) -> BlinkAnalysisResult:
        """
        Analyze video frames for blink patterns and micro-expressions.

        Args:
            frames: np.ndarray shape (N, H, W, 3) in BGR, N >= 150 recommended

        Returns:
            BlinkAnalysisResult with blink rate, regularity, asymmetry, micro-expressions
        """
        n_frames = len(frames)
        if n_frames < 60:
            return BlinkAnalysisResult(
                blink_rate=0.0, blink_regularity_score=0.0,
                avg_blink_duration_ms=0.0, asymmetry_score=0.0,
                micro_expression_detected=False, micro_expression_count=0,
                confidence=0.0, verdict="INSUFFICIENT_DATA", details={},
            )

        # Extract EAR time series for both eyes
        left_ears, right_ears, au_features = self._extract_eye_features(frames)

        if len(left_ears) < 60:
            return BlinkAnalysisResult(
                blink_rate=0.0, blink_regularity_score=0.0,
                avg_blink_duration_ms=0.0, asymmetry_score=0.0,
                micro_expression_detected=False, micro_expression_count=0,
                confidence=0.1, verdict="FACE_NOT_DETECTED", details={},
            )

        # Detect blinks
        avg_ears = (np.array(left_ears) + np.array(right_ears)) / 2
        blinks = self._detect_blinks(avg_ears)

        # Blink rate
        duration_seconds = n_frames / self.fps
        blink_rate = len(blinks) / duration_seconds * 60.0

        # Blink duration
        durations_ms = [b["duration_frames"] / self.fps * 1000 for b in blinks]
        avg_duration = np.mean(durations_ms) if durations_ms else 0.0

        # KS-test for regularity
        regularity_score = self._ks_regularity_test(blinks, duration_seconds)

        # Asymmetry analysis
        asymmetry = self._compute_asymmetry(left_ears, right_ears, blinks)

        # Micro-expression detection
        micro_count = self._detect_micro_expressions(au_features)

        # Verdict
        verdict, confidence = self._compute_verdict(
            blink_rate, regularity_score, avg_duration, asymmetry, micro_count
        )

        return BlinkAnalysisResult(
            blink_rate=round(blink_rate, 2),
            blink_regularity_score=round(regularity_score, 4),
            avg_blink_duration_ms=round(avg_duration, 1),
            asymmetry_score=round(asymmetry, 4),
            micro_expression_detected=micro_count > 0,
            micro_expression_count=micro_count,
            confidence=round(confidence, 4),
            verdict=verdict,
            details={
                "n_blinks": len(blinks),
                "duration_seconds": round(duration_seconds, 1),
                "blink_intervals_ms": [b.get("interval_ms", 0) for b in blinks[1:]],
                "normal_blink_rate_range": "15-20/min",
                "normal_duration_range": "100-400ms",
            },
        )

    def _extract_eye_features(self, frames: np.ndarray) -> Tuple[List[float], List[float], List[Dict]]:
        """Extract EAR values and AU-like features from each frame."""
        left_ears = []
        right_ears = []
        au_features = []

        for frame in frames:
            if not MP_AVAILABLE or self._face_mesh is None:
                # Simplified fallback
                left_ears.append(0.3)
                right_ears.append(0.3)
                au_features.append({})
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self._face_mesh.process(rgb)

            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0]
                h, w = frame.shape[:2]

                pts = {}
                for idx in range(468):
                    lm = landmarks.landmark[idx]
                    pts[idx] = (lm.x * w, lm.y * h, lm.z)

                # EAR calculation
                left_ear = self._compute_ear(pts, LEFT_EAR_LANDMARKS, LEFT_EAR_HORIZONTAL)
                right_ear = self._compute_ear(pts, RIGHT_EAR_LANDMARKS, RIGHT_EAR_HORIZONTAL)
                left_ears.append(left_ear)
                right_ears.append(right_ear)

                # AU-like features (mouth, eyebrow movements)
                au = self._extract_action_units(pts)
                au_features.append(au)
            else:
                # Interpolate
                left_ears.append(left_ears[-1] if left_ears else 0.3)
                right_ears.append(right_ears[-1] if right_ears else 0.3)
                au_features.append({})

        return left_ears, right_ears, au_features

    def _compute_ear(self, pts: Dict, vertical_pairs: List[Tuple], horizontal_pair: Tuple) -> float:
        """Compute Eye Aspect Ratio (EAR)."""
        try:
            vertical_dists = []
            for upper_idx, lower_idx in vertical_pairs:
                if upper_idx in pts and lower_idx in pts:
                    d = np.sqrt(
                        (pts[upper_idx][0] - pts[lower_idx][0]) ** 2 +
                        (pts[upper_idx][1] - pts[lower_idx][1]) ** 2
                    )
                    vertical_dists.append(d)

            h_idx1, h_idx2 = horizontal_pair
            if h_idx1 in pts and h_idx2 in pts:
                horizontal_dist = np.sqrt(
                    (pts[h_idx1][0] - pts[h_idx2][0]) ** 2 +
                    (pts[h_idx1][1] - pts[h_idx2][1]) ** 2
                )
            else:
                return 0.3

            if horizontal_dist < 1e-6 or not vertical_dists:
                return 0.3

            ear = np.mean(vertical_dists) / horizontal_dist
            return float(ear)
        except Exception:
            return 0.3

    def _extract_action_units(self, pts: Dict) -> Dict:
        """Extract simplified Action Unit features from face landmarks."""
        au = {}
        try:
            # AU1: Inner brow raise (distance between inner brow and eye)
            if 70 in pts and 159 in pts:
                au["AU1"] = abs(pts[70][1] - pts[159][1])
            # AU2: Outer brow raise
            if 46 in pts and 33 in pts:
                au["AU2"] = abs(pts[46][1] - pts[33][1])
            # AU25: Lips part (mouth openness)
            if 13 in pts and 14 in pts:
                au["AU25"] = abs(pts[13][1] - pts[14][1])
            # AU12: Lip corner puller (smile)
            if 61 in pts and 291 in pts and 0 in pts:
                left_corner_y = pts[61][1]
                right_corner_y = pts[291][1]
                nose_y = pts[0][1]
                au["AU12"] = nose_y - (left_corner_y + right_corner_y) / 2
        except Exception:
            pass
        return au

    def _detect_blinks(self, ear_values: np.ndarray) -> List[Dict]:
        """Detect blink events from EAR time series."""
        blinks = []
        in_blink = False
        blink_start = 0

        for i, ear in enumerate(ear_values):
            if ear < self.ear_threshold and not in_blink:
                in_blink = True
                blink_start = i
            elif ear >= self.ear_threshold and in_blink:
                in_blink = False
                duration = i - blink_start
                if self.min_blink_frames <= duration <= self.max_blink_frames:
                    blink = {
                        "start_frame": blink_start,
                        "end_frame": i,
                        "duration_frames": duration,
                        "min_ear": float(np.min(ear_values[blink_start:i])),
                    }
                    if blinks:
                        interval = (blink_start - blinks[-1]["end_frame"]) / self.fps * 1000
                        blink["interval_ms"] = interval
                    blinks.append(blink)

        return blinks

    def _ks_regularity_test(self, blinks: List[Dict], duration_seconds: float) -> float:
        """
        Kolmogorov-Smirnov test for blink regularity.

        Natural blinks follow a non-uniform distribution (slightly random).
        Synthetic/deepfake videos often have mechanically regular blinks.

        Returns: 0.0 (natural/irregular) to 1.0 (mechanical/regular)
        """
        if len(blinks) < 5:
            return 0.0

        # Normalize blink times to [0, 1]
        blink_times = np.array([b["start_frame"] / self.fps for b in blinks])
        normalized = (blink_times - blink_times[0]) / max(blink_times[-1] - blink_times[0], 1e-6)

        # KS test against uniform distribution
        # If blinks are perfectly regular, they'll match uniform distribution well
        stat, p_value = kstest(normalized, uniform(loc=0, scale=1).cdf)

        # Low KS statistic = regular (suspicious), High = irregular (natural)
        # Invert: 1 - stat gives us regularity score
        regularity = 1.0 - stat

        # Also check interval coefficient of variation
        intervals = [b.get("interval_ms", 0) for b in blinks[1:] if b.get("interval_ms", 0) > 0]
        if intervals:
            cv = np.std(intervals) / max(np.mean(intervals), 1e-6)
            # Low CV = regular (suspicious)
            cv_regularity = max(0, 1.0 - cv)
            regularity = 0.6 * regularity + 0.4 * cv_regularity

        return float(np.clip(regularity, 0, 1))

    def _compute_asymmetry(self, left_ears: List[float], right_ears: List[float],
                           blinks: List[Dict]) -> float:
        """
        Compute left-right eye asymmetry during blinks.

        Natural blinks are slightly asymmetric. Perfect symmetry is suspicious.
        """
        if not blinks:
            return 0.0

        asymmetries = []
        for blink in blinks:
            start = blink["start_frame"]
            end = blink["end_frame"]
            if end <= len(left_ears) and end <= len(right_ears):
                left_segment = np.array(left_ears[start:end])
                right_segment = np.array(right_ears[start:end])
                # Correlation between left and right eye during blink
                if len(left_segment) > 2 and np.std(left_segment) > 0 and np.std(right_segment) > 0:
                    corr = np.corrcoef(left_segment, right_segment)[0, 1]
                    # Perfect correlation (>0.99) is suspicious
                    asymmetries.append(1.0 - abs(corr))

        if not asymmetries:
            return 0.0

        # Average asymmetry: low value = suspiciously symmetric
        return float(np.mean(asymmetries))

    def _detect_micro_expressions(self, au_features: List[Dict]) -> int:
        """
        Detect micro-expressions using Action Unit temporal analysis.

        Micro-expressions last 40-200ms and involve involuntary facial movements.
        Their absence in videos may indicate synthetic generation.
        """
        if not au_features or not au_features[0]:
            return 0

        # Build AU time series
        au_keys = list(au_features[0].keys()) if au_features[0] else []
        if not au_keys:
            return 0

        micro_count = 0
        for key in au_keys:
            values = [f.get(key, 0) for f in au_features]
            if not values:
                continue

            arr = np.array(values, dtype=float)
            if np.std(arr) < 1e-6:
                continue

            # Detect rapid changes
            diff = np.abs(np.diff(arr))
            threshold = np.mean(diff) + 2 * np.std(diff)

            # Find peaks (rapid changes)
            peaks, properties = find_peaks(diff, height=threshold, distance=int(self.fps * 0.2))

            for peak in peaks:
                # Check if it's brief (40-200ms)
                onset = max(0, peak - int(self.fps * 0.1))
                offset = min(len(diff) - 1, peak + int(self.fps * 0.1))
                duration_ms = (offset - onset) / self.fps * 1000
                if 40 <= duration_ms <= 200:
                    micro_count += 1

        return micro_count

    def _compute_verdict(self, blink_rate: float, regularity: float,
                         avg_duration: float, asymmetry: float,
                         micro_count: int) -> Tuple[str, float]:
        """Compute verdict based on all blink analysis metrics."""
        score = 0.0

        # Blink rate assessment (normal: 15-20/min)
        if 12 <= blink_rate <= 25:
            score += 0.25
        elif 5 <= blink_rate <= 35:
            score += 0.1
        # Very low or absent blinks are suspicious
        elif blink_rate < 3:
            score -= 0.2

        # Regularity assessment (natural should be irregular)
        if regularity < 0.5:
            score += 0.25  # Good: irregular
        elif regularity > 0.85:
            score -= 0.2   # Suspicious: too regular

        # Duration assessment (natural: 100-400ms)
        if 100 <= avg_duration <= 400:
            score += 0.2
        elif avg_duration > 0:
            score += 0.05

        # Asymmetry (some natural asymmetry expected)
        if 0.02 < asymmetry < 0.3:
            score += 0.15  # Natural asymmetry
        elif asymmetry < 0.01:
            score -= 0.1   # Too symmetric (suspicious)

        # Micro-expressions
        if micro_count > 0:
            score += 0.15  # Natural human expressions

        # Normalize to 0-1
        confidence = np.clip((score + 0.3) / 1.0, 0.0, 1.0)

        if score > 0.5:
            verdict = "NATURAL"
        elif score > 0.1:
            verdict = "SUSPICIOUS"
        else:
            verdict = "SYNTHETIC"

        return verdict, confidence
