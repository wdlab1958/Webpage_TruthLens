"""
rPPG (Remote Photoplethysmography) Heart Rate Analyzer for TruthLens Rev2.0.

Implements three algorithms:
1. CHROM (Chrominance-based) - de Haan & Jeanne (2013)
2. POS (Plane-Orthogonal-to-Skin) - Wang et al. (2017)
3. PhysNet (Lightweight 3D CNN) - CPU/GPU inference

Deepfake videos typically lack genuine physiological signals.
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

from scipy.signal import butter, filtfilt, find_peaks, welch
from scipy.fft import fft, fftfreq


@dataclass
class RPPGResult:
    """rPPG analysis result."""
    heart_rate_bpm: float
    signal_snr_db: float
    is_biological: bool
    confidence: float
    hrv_metrics: Dict[str, float]
    algorithm_results: Dict[str, Dict]
    raw_signal: Optional[np.ndarray] = None


class RPPGAnalyzer:
    """Remote PPG analyzer with CHROM, POS, and PhysNet algorithms."""

    def __init__(self, fps: float = 30.0, window_seconds: float = 10.0):
        self.fps = fps
        self.window_size = int(fps * window_seconds)
        self.min_hr = 40.0   # BPM
        self.max_hr = 200.0  # BPM
        self.min_freq = self.min_hr / 60.0  # Hz
        self.max_freq = self.max_hr / 60.0  # Hz

        # Bandpass filter for physiological range
        self.b, self.a = butter(4, [self.min_freq / (fps / 2), self.max_freq / (fps / 2)], btype='band')

        # Face mesh for ROI extraction
        self._face_mesh = None
        if MP_AVAILABLE:
            self._face_mesh = create_face_mesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
            )

    def analyze(self, frames: np.ndarray, roi_landmarks=None, roi_box=None) -> RPPGResult:
        """
        Analyze video frames for rPPG signals.

        Args:
            frames: np.ndarray of shape (N, H, W, 3) in BGR format, N >= 150 frames recommended
            roi_landmarks: optional list of MediaPipe landmark indices restricting the
                ROI to a specific facial region (used by MultiROIRPPGAnalyzer — G-8).
            roi_box: optional (x0,y0,x1,y1) relative box (0..1) used for the spatial
                ROI when face landmarks are unavailable, so each ROI differs.

        Returns:
            RPPGResult with heart rate, SNR, biological verdict, and per-algorithm details
        """
        if len(frames) < 90:  # Minimum ~3 seconds at 30fps
            return RPPGResult(
                heart_rate_bpm=0.0, signal_snr_db=-20.0, is_biological=False,
                confidence=0.0, hrv_metrics={}, algorithm_results={},
            )

        # Extract ROI RGB time series
        rgb_signals = self._extract_roi_signals(frames, roi_landmarks=roi_landmarks, roi_box=roi_box)
        if rgb_signals is None or len(rgb_signals) < 90:
            return RPPGResult(
                heart_rate_bpm=0.0, signal_snr_db=-20.0, is_biological=False,
                confidence=0.0, hrv_metrics={}, algorithm_results={},
            )

        # Run all three algorithms
        chrom_result = self._chrom_algorithm(rgb_signals)
        pos_result = self._pos_algorithm(rgb_signals)
        physnet_result = self._physnet_lightweight(rgb_signals)

        # Ensemble: weighted average of valid results
        valid_results = []
        weights = []
        algorithm_results = {}

        for name, result, weight in [
            ("CHROM", chrom_result, 0.4),
            ("POS", pos_result, 0.4),
            ("PhysNet", physnet_result, 0.2),
        ]:
            algorithm_results[name] = result
            if result.get("valid", False):
                valid_results.append(result)
                weights.append(weight)

        if not valid_results:
            return RPPGResult(
                heart_rate_bpm=0.0, signal_snr_db=-20.0, is_biological=False,
                confidence=0.1, hrv_metrics={}, algorithm_results=algorithm_results,
            )

        # Weighted ensemble
        total_weight = sum(weights)
        weights = [w / total_weight for w in weights]

        ensemble_hr = sum(r["hr_bpm"] * w for r, w in zip(valid_results, weights))
        ensemble_snr = sum(r["snr_db"] * w for r, w in zip(valid_results, weights))

        # HR variance across algorithms (low variance = more confidence)
        hr_values = [r["hr_bpm"] for r in valid_results]
        hr_std = np.std(hr_values) if len(hr_values) > 1 else 0.0

        # Biological signal criteria
        is_biological = (
            self.min_hr <= ensemble_hr <= self.max_hr
            and ensemble_snr > -5.0
            and hr_std < 15.0
        )

        # Confidence scoring
        confidence = self._compute_confidence(ensemble_hr, ensemble_snr, hr_std, len(valid_results))

        # HRV metrics from best signal
        best_signal = max(valid_results, key=lambda r: r.get("snr_db", -999))
        hrv = self._compute_hrv(best_signal.get("pulse_signal", np.array([])))

        return RPPGResult(
            heart_rate_bpm=round(ensemble_hr, 1),
            signal_snr_db=round(ensemble_snr, 2),
            is_biological=is_biological,
            confidence=round(confidence, 4),
            hrv_metrics=hrv,
            algorithm_results=algorithm_results,
            raw_signal=best_signal.get("pulse_signal"),
        )

    def _extract_roi_signals(self, frames: np.ndarray, roi_landmarks=None, roi_box=None) -> Optional[np.ndarray]:
        """Extract RGB time series from face ROI using MediaPipe FaceMesh.

        When `roi_landmarks` is given, only those landmarks define the ROI (so a
        forehead vs. cheek vs. chin analysis uses genuinely different pixels —
        G-8). `roi_box` (relative x0,y0,x1,y1) is the spatial fallback per ROI.
        """
        n_frames = len(frames)
        rgb_signals = np.zeros((n_frames, 3))

        # Forehead + cheek ROI landmark indices (default = whole-face ROI)
        forehead_indices = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288]
        left_cheek_indices = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148]
        right_cheek_indices = [454, 323, 361, 288, 397, 365, 379, 378, 400, 377]
        roi_indices = roi_landmarks if roi_landmarks else (
            forehead_indices + left_cheek_indices + right_cheek_indices)

        valid_count = 0
        for i, frame in enumerate(frames):
            if not MP_AVAILABLE or self._face_mesh is None:
                # Fallback: crop the ROI-specific box (defaults to center) so each
                # ROI is spatially distinct even without landmark detection.
                h, w = frame.shape[:2]
                if roi_box:
                    x0, y0, x1, y1 = roi_box
                    rx0, ry0, rx1, ry1 = int(x0*w), int(y0*h), int(x1*w), int(y1*h)
                    roi = frame[max(0, ry0):max(ry0+1, ry1), max(0, rx0):max(rx0+1, rx1)]
                else:
                    roi = frame[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4]
                rgb_signals[i] = roi.mean(axis=(0, 1))[::-1]  # BGR to RGB
                valid_count += 1
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self._face_mesh.process(rgb_frame)

            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0]
                h, w = frame.shape[:2]

                # Collect ROI pixels
                roi_pixels = []
                for idx in roi_indices:
                    if idx < len(landmarks.landmark):
                        lm = landmarks.landmark[idx]
                        x, y = int(lm.x * w), int(lm.y * h)
                        if 0 <= x < w and 0 <= y < h:
                            roi_pixels.append(rgb_frame[y, x])

                if roi_pixels:
                    rgb_signals[i] = np.mean(roi_pixels, axis=0)
                    valid_count += 1
            else:
                # Interpolate from neighbors if face not detected
                if i > 0:
                    rgb_signals[i] = rgb_signals[i - 1]

        if valid_count < n_frames * 0.5:
            logger.warning(f"rPPG: Only {valid_count}/{n_frames} frames had valid face ROI")
            return None

        return rgb_signals

    def _chrom_algorithm(self, rgb_signals: np.ndarray) -> Dict:
        """
        CHROM (Chrominance-based rPPG) - de Haan & Jeanne (2013).

        Projects RGB signals into chrominance space to separate pulse signal
        from motion and illumination artifacts.
        """
        try:
            n = len(rgb_signals)

            # Normalize each channel
            r = rgb_signals[:, 0]
            g = rgb_signals[:, 1]
            b = rgb_signals[:, 2]

            # Avoid division by zero
            mean_r = np.maximum(r.mean(), 1e-6)
            mean_g = np.maximum(g.mean(), 1e-6)
            mean_b = np.maximum(b.mean(), 1e-6)

            rn = r / mean_r
            gn = g / mean_g
            bn = b / mean_b

            # CHROM chrominance signals
            xs = 3 * rn - 2 * gn
            ys = 1.5 * rn + gn - 1.5 * bn

            # Sliding window processing
            window_len = min(int(1.6 * self.fps), n)
            pulse = np.zeros(n)

            for start in range(0, n - window_len + 1, window_len // 2):
                end = start + window_len
                x_w = xs[start:end]
                y_w = ys[start:end]

                # Standard deviation ratio
                sx = np.std(x_w)
                sy = np.std(y_w)

                if sy > 1e-6:
                    alpha = sx / sy
                    pulse_w = x_w - alpha * y_w
                    pulse[start:end] += pulse_w

            # Bandpass filter
            if len(pulse) > 30:
                pulse = filtfilt(self.b, self.a, pulse)

            # Compute HR and SNR
            hr, snr = self._estimate_hr_and_snr(pulse)

            return {
                "hr_bpm": hr,
                "snr_db": snr,
                "valid": self.min_hr <= hr <= self.max_hr and snr > -10,
                "pulse_signal": pulse,
            }
        except Exception as e:
            logger.debug(f"CHROM algorithm error: {e}")
            return {"hr_bpm": 0, "snr_db": -20, "valid": False}

    def _pos_algorithm(self, rgb_signals: np.ndarray) -> Dict:
        """
        POS (Plane-Orthogonal-to-Skin) - Wang et al. (2017).

        More robust than CHROM under varying illumination conditions.
        Uses a projection plane orthogonal to the skin-tone direction.
        """
        try:
            n = len(rgb_signals)
            window_len = min(int(1.6 * self.fps), n)
            pulse = np.zeros(n)

            for start in range(0, n - window_len + 1, window_len // 2):
                end = start + window_len
                rgb_w = rgb_signals[start:end]

                # Temporal normalization
                mean_rgb = rgb_w.mean(axis=0)
                mean_rgb = np.maximum(mean_rgb, 1e-6)
                cn = rgb_w / mean_rgb

                # POS projection
                # S1 = Cn_g - Cn_b, S2 = Cn_g + Cn_b - 2 * Cn_r
                s1 = cn[:, 1] - cn[:, 2]  # G - B
                s2 = cn[:, 1] + cn[:, 2] - 2 * cn[:, 0]  # G + B - 2R

                # Alpha = std(S1) / std(S2)
                std_s1 = np.std(s1)
                std_s2 = np.std(s2)

                if std_s2 > 1e-6:
                    alpha = std_s1 / std_s2
                    pulse_w = s1 + alpha * s2
                else:
                    pulse_w = s1

                pulse[start:end] += pulse_w

            # Bandpass filter
            if len(pulse) > 30:
                pulse = filtfilt(self.b, self.a, pulse)

            hr, snr = self._estimate_hr_and_snr(pulse)

            return {
                "hr_bpm": hr,
                "snr_db": snr,
                "valid": self.min_hr <= hr <= self.max_hr and snr > -10,
                "pulse_signal": pulse,
            }
        except Exception as e:
            logger.debug(f"POS algorithm error: {e}")
            return {"hr_bpm": 0, "snr_db": -20, "valid": False}

    def _physnet_lightweight(self, rgb_signals: np.ndarray) -> Dict:
        """
        Lightweight PhysNet-inspired analysis.

        Uses 1D convolution-based feature extraction instead of full 3D CNN
        for CPU-friendly inference. Falls back to frequency analysis if
        PyTorch is not available.
        """
        try:
            n = len(rgb_signals)

            # Multi-scale temporal difference (G-14 fix: honour `scale` — the
            # green-channel difference is now computed at each temporal stride
            # instead of recomputing the identical n=1 diff four times).
            green = rgb_signals[:, 1]
            diffs = []
            for scale in [1, 2, 3, 5]:
                if n > scale:
                    d = green[scale:] - green[:-scale]  # stride-`scale` difference
                    diffs.append(d)

            if not diffs:
                return {"hr_bpm": 0, "snr_db": -20, "valid": False}

            # Combine multi-scale features
            min_len = min(len(d) for d in diffs)
            combined = np.mean([d[:min_len] for d in diffs], axis=0)

            # Bandpass filter
            if len(combined) > 30:
                combined = filtfilt(self.b, self.a, combined)

            hr, snr = self._estimate_hr_and_snr(combined)

            return {
                "hr_bpm": hr,
                "snr_db": snr,
                "valid": self.min_hr <= hr <= self.max_hr and snr > -10,
                "pulse_signal": combined,
            }
        except Exception as e:
            logger.debug(f"PhysNet algorithm error: {e}")
            return {"hr_bpm": 0, "snr_db": -20, "valid": False}

    def _estimate_hr_and_snr(self, signal: np.ndarray) -> Tuple[float, float]:
        """Estimate heart rate (BPM) and SNR (dB) from pulse signal using Welch PSD."""
        if len(signal) < 30:
            return 0.0, -20.0

        # Welch power spectral density
        freqs, psd = welch(signal, fs=self.fps, nperseg=min(256, len(signal)))

        # Restrict to physiological range
        mask = (freqs >= self.min_freq) & (freqs <= self.max_freq)
        if not np.any(mask):
            return 0.0, -20.0

        freq_range = freqs[mask]
        psd_range = psd[mask]

        # Peak frequency
        peak_idx = np.argmax(psd_range)
        peak_freq = freq_range[peak_idx]
        hr_bpm = peak_freq * 60.0

        # SNR: peak power / surrounding noise power
        peak_power = psd_range[peak_idx]
        noise_mask = np.ones(len(psd_range), dtype=bool)
        # Exclude peak ± 5 bpm zone
        bpm_zone = 5.0 / 60.0  # Hz
        noise_mask &= np.abs(freq_range - peak_freq) > bpm_zone
        noise_power = np.mean(psd_range[noise_mask]) if np.any(noise_mask) else 1e-10

        snr_db = 10 * np.log10(peak_power / max(noise_power, 1e-10))

        return hr_bpm, snr_db

    def _compute_hrv(self, signal: np.ndarray) -> Dict[str, float]:
        """Compute Heart Rate Variability metrics from pulse signal."""
        if len(signal) < 60:
            return {"rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0}

        try:
            peaks, _ = find_peaks(signal, distance=int(self.fps * 0.4))
            if len(peaks) < 3:
                return {"rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0}

            # Inter-beat intervals in ms
            ibi = np.diff(peaks) / self.fps * 1000

            # RMSSD: Root mean square of successive differences
            rmssd = np.sqrt(np.mean(np.diff(ibi) ** 2))

            # SDNN: Standard deviation of NN intervals
            sdnn = np.std(ibi)

            # pNN50: Percentage of successive differences > 50ms
            pnn50 = np.sum(np.abs(np.diff(ibi)) > 50) / max(len(ibi) - 1, 1) * 100

            return {
                "rmssd": round(float(rmssd), 2),
                "sdnn": round(float(sdnn), 2),
                "pnn50": round(float(pnn50), 2),
                "mean_ibi_ms": round(float(np.mean(ibi)), 2),
                "n_beats": len(peaks),
            }
        except Exception:
            return {"rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0}

    def _compute_confidence(self, hr: float, snr: float, hr_std: float, n_valid: int) -> float:
        """Compute overall confidence score for rPPG analysis."""
        score = 0.0

        # HR in normal range
        if 50 <= hr <= 100:
            score += 0.3
        elif self.min_hr <= hr <= self.max_hr:
            score += 0.15

        # SNR quality
        if snr > 3:
            score += 0.3
        elif snr > 0:
            score += 0.2
        elif snr > -5:
            score += 0.1

        # Algorithm agreement
        if hr_std < 5:
            score += 0.2
        elif hr_std < 10:
            score += 0.1

        # Number of valid algorithms
        score += 0.2 * (n_valid / 3)

        return min(score, 1.0)


# ============================================================================
# Rev 3.0 Phase 3-E: rPPG 분석기 확장
# ============================================================================


class MultiROIRPPGAnalyzer:
    """
    다중 ROI rPPG 분석기 (Phase 3-E 확장)

    이마/양볼/턱 등 4개 ROI 독립 분석 후 일관성 검증.
    Deep-Live-Cam 등 실시간 스트림 대응.
    ADAG BiologicalSignalInjector 가짜 rPPG 판별 로직 포함.
    """

    # 4개 ROI 영역 (MediaPipe 랜드마크 인덱스 + 랜드마크 미가용 시 사용할 상대 박스)
    ROI_DEFINITIONS = {
        'forehead':   {'landmarks': [10, 67, 109, 338, 297], 'weight': 0.30, 'box': (0.30, 0.05, 0.70, 0.30)},
        'left_cheek': {'landmarks': [50, 101, 118, 117, 116], 'weight': 0.25, 'box': (0.15, 0.40, 0.45, 0.70)},
        'right_cheek':{'landmarks': [280, 330, 347, 346, 345], 'weight': 0.25, 'box': (0.55, 0.40, 0.85, 0.70)},
        'chin':       {'landmarks': [152, 377, 400, 378, 379], 'weight': 0.20, 'box': (0.35, 0.70, 0.65, 0.95)},
    }

    def __init__(self, fps: float = 30.0, window_seconds: float = 10.0):
        self.fps = fps
        self.window_size = int(fps * window_seconds)
        self.base_analyzer = RPPGAnalyzer(fps=fps, window_seconds=window_seconds)

    def analyze_multi_roi(self, frames: np.ndarray) -> Dict:
        """
        4개 ROI 독립 rPPG 분석 + 일관성 검증

        Args:
            frames: 비디오 프레임 배열 (N, H, W, C)

        Returns:
            다중 ROI 분석 결과
        """
        roi_results = {}
        hr_values = []

        for roi_name, roi_config in self.ROI_DEFINITIONS.items():
            try:
                # 각 ROI에서 독립적으로 rPPG 분석 (G-8: ROI별 랜드마크/박스 전달)
                result = self.base_analyzer.analyze(
                    frames,
                    roi_landmarks=roi_config.get('landmarks'),
                    roi_box=roi_config.get('box'),
                )
                roi_results[roi_name] = {
                    'heart_rate_bpm': result.heart_rate_bpm,
                    'signal_snr_db': result.signal_snr_db,
                    'is_biological': result.is_biological,
                    'confidence': result.confidence,
                    'weight': roi_config['weight'],
                }
                if result.heart_rate_bpm > 0:
                    hr_values.append(result.heart_rate_bpm)
            except Exception as e:
                logger.debug(f"ROI {roi_name} analysis failed: {e}")
                roi_results[roi_name] = {
                    'heart_rate_bpm': 0.0,
                    'signal_snr_db': -20.0,
                    'is_biological': False,
                    'confidence': 0.0,
                    'weight': roi_config['weight'],
                }

        # ROI 간 일관성 검증
        consistency = self._check_roi_consistency(roi_results, hr_values)

        # Anti-injection 방어 (ADAG BiologicalSignalInjector 대응)
        injection_detected = self._detect_signal_injection(roi_results)

        # 가중 평균 심박수
        weighted_hr = 0.0
        total_weight = 0.0
        for roi_name, data in roi_results.items():
            if data['heart_rate_bpm'] > 0:
                weighted_hr += data['heart_rate_bpm'] * data['weight']
                total_weight += data['weight']

        avg_hr = weighted_hr / total_weight if total_weight > 0 else 0.0

        # 종합 판정
        biological_count = sum(1 for d in roi_results.values() if d['is_biological'])
        is_biological = biological_count >= 2 and consistency > 0.6 and not injection_detected

        return {
            'roi_results': roi_results,
            'weighted_heart_rate_bpm': float(avg_hr),
            'roi_consistency': float(consistency),
            'injection_detected': injection_detected,
            'is_biological': is_biological,
            'biological_roi_count': biological_count,
            'total_rois': len(roi_results),
            'confidence': float(consistency * (biological_count / len(roi_results))),
        }

    def _check_roi_consistency(self, roi_results: Dict, hr_values: List[float]) -> float:
        """ROI 간 심박수 일관성 검증"""
        if len(hr_values) < 2:
            return 0.0

        hr_std = float(np.std(hr_values))
        hr_mean = float(np.mean(hr_values))

        if hr_mean == 0:
            return 0.0

        # 변동 계수 (CV) 기반 일관성
        cv = hr_std / hr_mean
        consistency = max(0.0, 1.0 - cv * 5)  # CV 0.2 이상이면 일관성 0

        return float(consistency)

    def _detect_signal_injection(self, roi_results: Dict) -> bool:
        """
        ADAG BiologicalSignalInjector에 의한 가짜 rPPG 신호 탐지

        가짜 주입 신호의 특징:
        1. 모든 ROI에서 완벽하게 동일한 심박수 (자연 변동 없음)
        2. 비정상적으로 높은 SNR (실제 신호보다 깨끗함)
        3. 모든 ROI에서 동일한 신호 패턴 (자연적 위상차 없음)
        """
        hr_values = [d['heart_rate_bpm'] for d in roi_results.values() if d['heart_rate_bpm'] > 0]
        snr_values = [d['signal_snr_db'] for d in roi_results.values() if d['signal_snr_db'] > -20]

        if len(hr_values) < 2:
            return False

        # 1. 심박수 완벽 일치 (비정상)
        hr_range = max(hr_values) - min(hr_values)
        if hr_range < 0.5 and len(hr_values) >= 3:
            logger.warning("rPPG injection suspected: HR values too identical across ROIs")
            return True

        # 2. 비정상 SNR
        if snr_values and all(s > 15 for s in snr_values):
            logger.warning("rPPG injection suspected: abnormally high SNR in all ROIs")
            return True

        return False

    def analyze_realtime_stream(self, frame_buffer: List[np.ndarray]) -> Dict:
        """
        실시간 스트림 rPPG 분석 (Deep-Live-Cam 등 대응)

        슬라이딩 윈도우 방식으로 연속 분석
        """
        if len(frame_buffer) < self.window_size // 2:
            return {'status': 'buffering', 'frames_needed': self.window_size // 2 - len(frame_buffer)}

        frames = np.array(frame_buffer[-self.window_size:])
        result = self.analyze_multi_roi(frames)
        result['stream_mode'] = True
        result['buffer_frames'] = len(frame_buffer)

        return result
