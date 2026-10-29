"""
biological_signal_detector.py - 생체 신호 기반 딥페이크 탐지

이 모듈은 눈 깜빡임, 심박(rPPG), 시선 추적 등 인간의 생리학적 특성을
분석하여 딥페이크를 탐지합니다.
"""
import cv2
import numpy as np
from scipy import signal
from scipy.fft import fft, fftfreq
from dataclasses import dataclass
from typing import List, Tuple, Optional
from loguru import logger
from core.serialization_utils import deep_convert_numpy_types
from core.mediapipe_compat import create_face_mesh


@dataclass
class BlinkEvent:
    """눈 깜빡임 이벤트"""
    frame_start: int
    frame_end: int
    duration_ms: float
    eye: str  # 'left', 'right', 'both'


@dataclass
class HeartbeatSignal:
    """심박 신호"""
    signal: np.ndarray
    heart_rate: float
    hrv: float
    snr: float
    is_valid: bool


class BiologicalSignalDetector:
    """생체 신호 기반 딥페이크 탐지기"""
    
    # 생리학적 정상 범위 상수
    NORMAL_BLINK_RATE = (15, 20)  # 분당 깜빡임 횟수
    NORMAL_BLINK_INTERVAL = (2, 10)  # 깜빡임 간격 (초)
    NORMAL_BLINK_DURATION = (100, 400)  # 깜빡임 지속시간 (ms)
    NORMAL_HEART_RATE = (50, 100)  # 분당 심박수
    NORMAL_HRV_RANGE = (20, 100)  # 심박 변이도 (ms)
    MIN_SNR_THRESHOLD = -2.0  # 최소 신호대잡음비
    MIN_BLINK_OBSERVATION_SEC = 30.0  # Phase 1-7: 깜빡임 판정 최소 관측 길이
    MIN_BLINK_EVENTS = 5             # Phase 1-7: 깜빡임 판정 최소 이벤트 수
    
    def __init__(self):
        try:
            self.mp_face_mesh = create_face_mesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            logger.info("MediaPipe Face Mesh initialized successfully")
        except Exception as e:
            logger.warning(f"MediaPipe initialization failed: {e}. Biological analysis will be disabled.")
            self.mp_face_mesh = None

        # 눈 랜드마크 인덱스 (MediaPipe Face Mesh)
        self.LEFT_EYE_INDICES = [362, 385, 387, 263, 373, 380]
        self.RIGHT_EYE_INDICES = [33, 160, 158, 133, 153, 144]

        if self.mp_face_mesh is None:
            logger.warning("BiologicalSignalDetector initialized without MediaPipe (disabled)")
        else:
            logger.info("BiologicalSignalDetector initialized")
    
    def analyze_eye_blinks(
        self,
        frames: List[np.ndarray],
        fps: float = 30.0
    ) -> dict:
        """눈 깜빡임 패턴 분석

        Args:
            frames: 비디오 프레임 리스트
            fps: 프레임 레이트

        Returns:
            깜빡임 분석 결과 딕셔너리
        """
        if self.mp_face_mesh is None:
            logger.warning("MediaPipe not available, skipping eye blink analysis")
            return {
                "blink_count": 0,
                "blink_rate_per_minute": 0.0,
                "average_interval_seconds": 0.0,
                "average_duration_ms": 0.0,
                "interval_std": 0.0,
                "is_rate_normal": False,
                "is_interval_normal": False,
                "is_duration_normal": False,
                "overall_validity": False,
                "anomalies": [{"type": "MEDIAPIPE_UNAVAILABLE", "description": "MediaPipe not available", "severity": "LOW"}],
                "blink_events": []
            }

        logger.info(f"Analyzing eye blinks for {len(frames)} frames at {fps} fps")
        
        ear_values = []  # Eye Aspect Ratio
        
        # Optimized: Sample every 5th frame instead of all frames
        frame_sample_rate = 5  # Process 1 out of every 5 frames
        for frame_idx in range(0, len(frames), frame_sample_rate):
            frame = frames[frame_idx]
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.mp_face_mesh.process(rgb_frame)
            
            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0]
                
                # EAR 계산
                left_ear = self._calculate_ear(
                    landmarks, self.LEFT_EYE_INDICES, frame.shape
                )
                right_ear = self._calculate_ear(
                    landmarks, self.RIGHT_EYE_INDICES, frame.shape
                )
                avg_ear = (left_ear + right_ear) / 2
                ear_values.append(avg_ear)
            else:
                ear_values.append(np.nan)
        
        # 깜빡임 이벤트 탐지
        # G-9 fix: ear_array is sampled every `frame_sample_rate` frames, so one
        # array index spans `frame_sample_rate` real frames. Use the effective
        # (down-sampled) fps for all index→time conversions, otherwise blink
        # durations/intervals are understated by ~frame_sample_rate×.
        effective_fps = fps / frame_sample_rate if fps else fps
        ear_array = np.array(ear_values)
        blink_events = self._detect_blinks(ear_array, effective_fps)

        # 통계 분석
        video_duration_min = len(frames) / fps / 60
        blink_rate = len(blink_events) / video_duration_min if video_duration_min > 0 else 0
        intervals = self._calculate_blink_intervals(blink_events, effective_fps)
        durations = [e.duration_ms for e in blink_events]
        
        # 정상 범위 검증
        is_rate_normal = self.NORMAL_BLINK_RATE[0] <= blink_rate <= self.NORMAL_BLINK_RATE[1]
        
        avg_interval = np.mean(intervals) if intervals else 0
        is_interval_normal = (
            self.NORMAL_BLINK_INTERVAL[0] <= avg_interval <= self.NORMAL_BLINK_INTERVAL[1]
            if intervals else False
        )
        
        avg_duration = np.mean(durations) if durations else 0
        is_duration_normal = (
            self.NORMAL_BLINK_DURATION[0] <= avg_duration <= self.NORMAL_BLINK_DURATION[1]
            if durations else False
        )
        
        # Phase 1-7 (H-04): a blink-rate verdict needs a minimum observation window and
        # a minimum number of events; otherwise 2 blinks in 8 s would be extrapolated to
        # 15/min and flagged "abnormal". Below the floor the module reports INSUFFICIENT
        # and emits no anomalies (it is excluded from fusion/evidence upstream).
        observation_seconds = len(frames) / fps if fps else 0.0
        face_coverage = float(np.mean(~np.isnan(ear_array))) if len(ear_array) else 0.0
        insufficient_reasons = []
        if observation_seconds < self.MIN_BLINK_OBSERVATION_SEC:
            insufficient_reasons.append(f"observation {observation_seconds:.1f}s < {self.MIN_BLINK_OBSERVATION_SEC}s")
        if len(blink_events) < self.MIN_BLINK_EVENTS:
            insufficient_reasons.append(f"events {len(blink_events)} < {self.MIN_BLINK_EVENTS}")
        if face_coverage < 0.5:
            insufficient_reasons.append(f"face coverage {face_coverage:.0%} < 50%")
        insufficient = bool(insufficient_reasons)

        result = {
            "blink_count": int(len(blink_events)),
            "blink_rate_per_minute": float(blink_rate),
            "average_interval_seconds": float(avg_interval),
            "average_duration_ms": float(avg_duration),
            "interval_std": float(np.std(intervals)) if intervals else 0.0,
            "is_rate_normal": bool(is_rate_normal) if not insufficient else None,
            "is_interval_normal": bool(is_interval_normal) if not insufficient else None,
            "is_duration_normal": bool(is_duration_normal) if not insufficient else None,
            "overall_validity": bool(is_rate_normal and is_interval_normal and is_duration_normal) if not insufficient else None,
            "anomalies": [] if insufficient else self._identify_blink_anomalies(
                blink_rate, avg_interval, avg_duration, intervals
            ),
            "status": "INSUFFICIENT" if insufficient else "OK",
            "insufficient": insufficient,
            "insufficient_reasons": insufficient_reasons,
            "observation_seconds": float(observation_seconds),
            "face_coverage": face_coverage,
            "min_observation_seconds": self.MIN_BLINK_OBSERVATION_SEC,
            "min_events": self.MIN_BLINK_EVENTS,
            "blink_events": blink_events
        }

        # numpy 타입을 Python 기본 타입으로 변환 (재귀적으로)
        result = deep_convert_numpy_types(result)

        logger.info(f"Eye blink analysis complete: {len(blink_events)} blinks detected, "
                   f"rate={blink_rate:.1f}/min, valid={result['overall_validity']}")

        return result
    
    def _calculate_ear(
        self, 
        landmarks, 
        eye_indices: List[int], 
        frame_shape: Tuple[int, int, int]
    ) -> float:
        """Eye Aspect Ratio (EAR) 계산
        
        EAR = (||p2-p6|| + ||p3-p5||) / (2 * ||p1-p4||)
        """
        h, w = frame_shape[:2]
        
        points = []
        for idx in eye_indices:
            lm = landmarks.landmark[idx]
            points.append((lm.x * w, lm.y * h))
        
        p1, p2, p3, p4, p5, p6 = points
        
        vertical_1 = np.linalg.norm(np.array(p2) - np.array(p6))
        vertical_2 = np.linalg.norm(np.array(p3) - np.array(p5))
        horizontal = np.linalg.norm(np.array(p1) - np.array(p4))
        
        ear = (vertical_1 + vertical_2) / (2.0 * horizontal + 1e-6)
        return ear
    
    def _detect_blinks(
        self, 
        ear_values: np.ndarray, 
        fps: float,
        threshold: float = 0.2
    ) -> List[BlinkEvent]:
        """EAR 값에서 깜빡임 이벤트 탐지"""
        
        # NaN 보간
        valid_mask = ~np.isnan(ear_values)
        if not np.any(valid_mask):
            return []
            
        ear_clean = np.interp(
            np.arange(len(ear_values)),
            np.where(valid_mask)[0],
            ear_values[valid_mask]
        )
        
        # 스무딩
        if len(ear_clean) >= 5:
            ear_smooth = signal.savgol_filter(ear_clean, window_length=5, polyorder=2)
        else:
            ear_smooth = ear_clean
        
        # 임계값 이하 구간 탐지
        below_threshold = ear_smooth < threshold
        
        blinks = []
        in_blink = False
        blink_start = 0
        
        for i, is_below in enumerate(below_threshold):
            if is_below and not in_blink:
                in_blink = True
                blink_start = i
            elif not is_below and in_blink:
                in_blink = False
                duration_ms = (i - blink_start) / fps * 1000
                
                # 유효한 깜빡임만 기록 (너무 짧거나 긴 것 제외)
                if 50 < duration_ms < 1000:
                    blinks.append(BlinkEvent(
                        frame_start=blink_start,
                        frame_end=i,
                        duration_ms=duration_ms,
                        eye='both'
                    ))
        
        return blinks
    
    def _calculate_blink_intervals(
        self, 
        blink_events: List[BlinkEvent], 
        fps: float
    ) -> List[float]:
        """깜빡임 간 간격 계산"""
        if len(blink_events) < 2:
            return []
        
        intervals = []
        for i in range(1, len(blink_events)):
            prev_end = blink_events[i-1].frame_end
            curr_start = blink_events[i].frame_start
            interval_sec = (curr_start - prev_end) / fps
            intervals.append(interval_sec)
        
        return intervals
    
    def _identify_blink_anomalies(
        self,
        blink_rate: float,
        avg_interval: float,
        avg_duration: float,
        intervals: List[float]
    ) -> List[dict]:
        """깜빡임 이상 징후 식별"""
        anomalies = []
        
        # 1. 깜빡임 없음 (가장 강력한 딥페이크 지표)
        if blink_rate < 1:
            anomalies.append({
                "type": "NO_BLINKS",
                "severity": "CRITICAL",
                "description": "영상에서 눈 깜빡임이 거의 탐지되지 않음",
                "expected": f"{self.NORMAL_BLINK_RATE[0]}-{self.NORMAL_BLINK_RATE[1]}회/분",
                "actual": f"{blink_rate:.1f}회/분"
            })
        
        # 2. 비정상적으로 규칙적인 간격 (기계적 생성 징후)
        if intervals and float(np.std(intervals)) < 0.5:
            anomalies.append({
                "type": "MECHANICAL_REGULARITY",
                "severity": "HIGH",
                "description": "깜빡임 간격이 비정상적으로 규칙적임",
                "expected": "자연스러운 변동성",
                "actual": f"표준편차 {float(np.std(intervals)):.2f}초"
            })

        # 3. 비정상적인 지속시간
        if avg_duration and (avg_duration < 100 or avg_duration > 400):
            anomalies.append({
                "type": "ABNORMAL_DURATION",
                "severity": "MEDIUM",
                "description": "깜빡임 지속시간이 생리학적 범위를 벗어남",
                "expected": f"{self.NORMAL_BLINK_DURATION[0]}-{self.NORMAL_BLINK_DURATION[1]}ms",
                "actual": f"{float(avg_duration):.1f}ms"
            })

        return deep_convert_numpy_types(anomalies)
    
    def extract_rppg_signal(
        self,
        frames: List[np.ndarray],
        fps: float = 30.0
    ) -> HeartbeatSignal:
        """원격 광혈류측정(rPPG)으로 심박 신호 추출

        원리: 혈류에 의한 피부색의 미세한 변화를 감지
        """
        if self.mp_face_mesh is None:
            logger.warning("MediaPipe not available, skipping rPPG analysis")
            return HeartbeatSignal(
                signal=np.array([]),
                heart_rate=0,
                hrv=0,
                snr=-999,
                is_valid=False
            )

        logger.info(f"Extracting rPPG signal from {len(frames)} frames")
        
        if len(frames) < int(fps * 10):  # 최소 10초 필요 (경계값 포함)
            logger.warning("Insufficient frames for rPPG analysis (need at least 10 seconds)")
            return HeartbeatSignal(
                signal=np.array([]),
                heart_rate=0,
                hrv=0,
                snr=-100,
                is_valid=False
            )
        
        # ROI에서 RGB 평균 추출
        rgb_signals = []
        
        for frame in frames:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.mp_face_mesh.process(rgb_frame)
            
            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0]
                h, w = frame.shape[:2]
                
                # 이마 영역 추출 (가장 신뢰도 높은 rPPG ROI)
                forehead_landmarks = [10, 67, 69, 104, 108, 109, 151, 299, 337, 338]
                forehead_points = []
                for idx in forehead_landmarks:
                    lm = landmarks.landmark[idx]
                    forehead_points.append([int(lm.x * w), int(lm.y * h)])
                
                if forehead_points:
                    # 이마 영역 마스크 생성
                    mask = np.zeros((h, w), dtype=np.uint8)
                    points = np.array(forehead_points)
                    cv2.fillConvexPoly(mask, points, 255)
                    
                    # 마스크된 영역의 평균 RGB
                    mean_rgb = cv2.mean(rgb_frame, mask=mask)[:3]
                    rgb_signals.append(mean_rgb)
                else:
                    rgb_signals.append([np.nan, np.nan, np.nan])
            else:
                rgb_signals.append([np.nan, np.nan, np.nan])
        
        rgb_array = np.array(rgb_signals)
        
        # CHROM (Chrominance-based) 방법으로 펄스 신호 추출
        pulse_signal = self._chrom_extraction(rgb_array)
        
        # 밴드패스 필터 (0.7-3 Hz = 42-180 BPM)
        nyquist = fps / 2
        low, high = 0.7 / nyquist, min(3.0 / nyquist, 0.99)
        b, a = signal.butter(2, [low, high], btype='band')
        pulse_filtered = signal.filtfilt(b, a, pulse_signal)
        
        # FFT로 심박수 추출
        n = len(pulse_filtered)
        freqs = fftfreq(n, 1/fps)
        fft_values = np.abs(fft(pulse_filtered))
        
        # 심박 범위 내 피크 찾기
        valid_mask = (freqs >= 0.7) & (freqs <= 3.0)
        if not np.any(valid_mask):
            return HeartbeatSignal(
                signal=pulse_filtered,
                heart_rate=0,
                hrv=0,
                snr=-100,
                is_valid=False
            )
        
        peak_idx = np.argmax(fft_values[valid_mask])
        heart_rate_hz = freqs[valid_mask][peak_idx]
        heart_rate_bpm = heart_rate_hz * 60
        
        # SNR 계산
        signal_power = fft_values[valid_mask][peak_idx] ** 2
        noise_power = np.mean(fft_values[valid_mask] ** 2)
        snr = 10 * np.log10(signal_power / (noise_power + 1e-10))
        
        # HRV 계산 (피크 간격 변동성)
        peaks, _ = signal.find_peaks(pulse_filtered, distance=int(fps*0.5))
        if len(peaks) > 2:
            rr_intervals = np.diff(peaks) / fps * 1000  # ms
            hrv = np.std(rr_intervals)
        else:
            hrv = 0
        
        # 신호 지속성 검증: 전체 구간에서 맥박이 유지되는지 확인
        # AI 생성 영상은 초기 프레임에서만 진동하고 이후 평탄해지는 패턴을 보임
        n_quarters = 4
        quarter_len = len(pulse_filtered) // n_quarters
        quarter_energies = []
        for q in range(n_quarters):
            seg = pulse_filtered[q * quarter_len:(q + 1) * quarter_len]
            quarter_energies.append(float(np.std(seg)))
        max_energy = max(quarter_energies) if quarter_energies else 0
        min_energy = min(quarter_energies) if quarter_energies else 0
        # 최대 구간 에너지 대비 최소 구간이 10% 미만이면 신호가 지속되지 않는 것
        signal_sustained = min_energy > max_energy * 0.10 if max_energy > 0 else False

        # 유효성 검증
        is_valid = (
            snr > self.MIN_SNR_THRESHOLD and
            self.NORMAL_HEART_RATE[0] <= heart_rate_bpm <= self.NORMAL_HEART_RATE[1] and
            signal_sustained
        )

        if not signal_sustained:
            logger.warning(f"rPPG signal not sustained across video "
                          f"(quarter energies: {[f'{e:.5f}' for e in quarter_energies]})")
        
        result = HeartbeatSignal(
            signal=pulse_filtered,
            heart_rate=heart_rate_bpm,
            hrv=hrv,
            snr=snr,
            is_valid=is_valid
        )
        
        logger.info(f"rPPG extraction complete: HR={heart_rate_bpm:.1f}bpm, "
                   f"SNR={snr:.2f}dB, valid={is_valid}")
        
        return result
    
    def _chrom_extraction(self, rgb_signals: np.ndarray) -> np.ndarray:
        """CHROM 알고리즘으로 펄스 신호 추출"""
        
        # NaN 보간
        for i in range(3):
            mask = ~np.isnan(rgb_signals[:, i])
            if not np.any(mask):
                return np.zeros(len(rgb_signals))
            rgb_signals[:, i] = np.interp(
                np.arange(len(rgb_signals)),
                np.where(mask)[0],
                rgb_signals[mask, i]
            )
        
        # 정규화
        mean_vals = np.mean(rgb_signals, axis=0, keepdims=True)
        rgb_norm = rgb_signals / (mean_vals + 1e-10)
        
        # CHROM 변환
        # S1 = 3R - 2G, S2 = 1.5R + G - 1.5B
        s1 = 3 * rgb_norm[:, 0] - 2 * rgb_norm[:, 1]
        s2 = 1.5 * rgb_norm[:, 0] + rgb_norm[:, 1] - 1.5 * rgb_norm[:, 2]
        
        # 표준편차 기반 가중치
        alpha = np.std(s1) / (np.std(s2) + 1e-10)
        pulse = s1 - alpha * s2
        
        return pulse
    
    def verify_physiological_norms(self, all_results: dict) -> dict:
        """모든 생체 신호의 생리학적 정상 범위 종합 검증"""
        
        validations = []
        overall_score = 0.0
        max_score = 0.0
        
        # 눈 깜빡임 검증
        if blink := all_results.get('eye_blink'):
            max_score += 3.0
            if blink['is_rate_normal']:
                overall_score += 1.0
            if blink['is_interval_normal']:
                overall_score += 1.0
            if blink['is_duration_normal']:
                overall_score += 1.0
            validations.append({
                "signal": "eye_blink",
                "valid": blink['overall_validity'],
                "anomalies": blink.get('anomalies', [])
            })
        
        # rPPG 심박 검증
        if rppg := all_results.get('rppg_analysis'):
            max_score += 2.0
            if rppg.is_valid:
                overall_score += 2.0
            validations.append({
                "signal": "rppg_heartbeat",
                "valid": bool(rppg.is_valid),
                "snr": float(rppg.snr),
                "heart_rate": float(rppg.heart_rate)
            })

        # 최종 점수 계산
        normalized_score = float(overall_score / max_score) if max_score > 0 else 0.0

        result = {
            "is_valid": bool(normalized_score >= 0.6),
            "confidence": float(normalized_score),
            "validations": validations,
            "anomalies": [v['anomalies'] for v in validations if v.get('anomalies')]
        }

        return deep_convert_numpy_types(result)


# 사용 예시
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python biological_signal_detector.py <video_path>")
        sys.exit(1)
    
    video_path = sys.argv[1]
    
    # 비디오 로드
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
    
    cap.release()
    
    print(f"Loaded {len(frames)} frames at {fps} fps")
    
    # 탐지 실행
    detector = BiologicalSignalDetector()
    
    blink_result = detector.analyze_eye_blinks(frames, fps)
    print(f"\n=== Eye Blink Analysis ===")
    print(f"Blink count: {blink_result['blink_count']}")
    print(f"Blink rate: {blink_result['blink_rate_per_minute']:.1f}/min")
    print(f"Valid: {blink_result['overall_validity']}")
    
    rppg_result = detector.extract_rppg_signal(frames, fps)
    print(f"\n=== rPPG Analysis ===")
    print(f"Heart rate: {rppg_result.heart_rate:.1f} BPM")
    print(f"SNR: {rppg_result.snr:.2f} dB")
    print(f"Valid: {rppg_result.is_valid}")
