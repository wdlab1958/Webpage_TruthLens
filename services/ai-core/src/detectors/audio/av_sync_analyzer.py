"""
av_sync_analyzer.py - Audio-Visual Synchronization Analyzer

Detects deepfakes through:
1. Lip-sync analysis (lip movement vs. audio energy correlation)
2. Speaker consistency (voice embedding similarity over time)
"""

import numpy as np
from typing import List, Dict, Any, Optional, Tuple
import cv2
from scipy.signal import correlate, resample as scipy_resample
from scipy.spatial.distance import cosine
from loguru import logger

try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa not available — speaker resampling will use scipy fallback")

try:
    from core.mediapipe_compat import create_face_mesh
    MEDIAPIPE_AVAILABLE = True
except ImportError:
    MEDIAPIPE_AVAILABLE = False
    logger.warning("MediaPipe not available - lip sync analysis will be limited")

try:
    from resemblyzer import VoiceEncoder
    RESEMBLYZER_AVAILABLE = True
except ImportError:
    RESEMBLYZER_AVAILABLE = False
    logger.warning("Resemblyzer not available - speaker consistency analysis will be disabled")


class AVSyncAnalyzer:
    """Audio-Visual 동기화 분석기"""

    SUSPICIOUS_THRESHOLD = 0.6  # Phase 1-7: single A/V decision threshold

    def __init__(self):
        """Initialize A/V Sync Analyzer"""

        # MediaPipe Face Mesh for lip tracking
        self.mp_face_mesh = None
        if MEDIAPIPE_AVAILABLE:
            try:
                self.mp_face_mesh = create_face_mesh(
                    static_image_mode=False,
                    max_num_faces=1,
                    refine_landmarks=True,
                    min_detection_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
            except Exception as e:
                logger.warning(f"MediaPipe FaceMesh initialization failed: {e}. Lip sync analysis will be disabled.")
                self.mp_face_mesh = None

        # Resemblyzer Voice Encoder for speaker consistency
        if RESEMBLYZER_AVAILABLE:
            self.voice_encoder = VoiceEncoder()
        else:
            self.voice_encoder = None

        # Lip landmark indices (MediaPipe 468 landmarks)
        # Upper lip: outer contour
        self.UPPER_LIP = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291]
        # Lower lip: outer contour
        self.LOWER_LIP = [146, 91, 181, 84, 17, 314, 405, 321, 375, 291]

        # Inner lip landmarks for EAR-style calculation
        self.LIP_VERTICAL = [(13, 14), (312, 311)]  # Top-bottom pairs
        self.LIP_HORIZONTAL = [(61, 291)]  # Left-right

        logger.info(
            f"A/V Sync Analyzer initialized "
            f"(MediaPipe: {MEDIAPIPE_AVAILABLE}, Resemblyzer: {RESEMBLYZER_AVAILABLE})"
        )

    def extract_lip_opening(self, frames: List[np.ndarray]) -> np.ndarray:
        """
        Extract lip opening degree for each frame (EAR-based)

        Args:
            frames: List of video frames (BGR)

        Returns:
            Array of lip opening values (normalized 0-1)
        """
        if not MEDIAPIPE_AVAILABLE or self.mp_face_mesh is None:
            logger.warning("MediaPipe not available - returning zeros for lip opening")
            return np.zeros(len(frames))

        lip_openings = []

        for frame_idx, frame in enumerate(frames):
            try:
                # Convert to RGB
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                # Detect face mesh
                results = self.mp_face_mesh.process(frame_rgb)

                if results.multi_face_landmarks:
                    landmarks = results.multi_face_landmarks[0]

                    # Calculate lip opening (similar to Eye Aspect Ratio)
                    opening = self._calculate_lip_opening(landmarks, frame.shape)
                    lip_openings.append(opening)
                else:
                    # No face detected - use previous value or 0
                    lip_openings.append(lip_openings[-1] if lip_openings else 0.0)

            except Exception as e:
                logger.debug(f"Failed to process frame {frame_idx} for lip opening: {e}")
                lip_openings.append(lip_openings[-1] if lip_openings else 0.0)

        return np.array(lip_openings)

    def _calculate_lip_opening(self, landmarks, frame_shape: Tuple[int, int, int]) -> float:
        """
        Calculate lip opening degree from landmarks

        Args:
            landmarks: MediaPipe face landmarks
            frame_shape: Shape of the frame (H, W, C)

        Returns:
            Lip opening value (0-1, normalized)
        """
        h, w = frame_shape[:2]

        # Get landmark coordinates
        def get_coord(idx):
            lm = landmarks.landmark[idx]
            return (lm.x * w, lm.y * h)

        # Calculate vertical distances (mouth height)
        vertical_dists = []
        for top_idx, bottom_idx in self.LIP_VERTICAL:
            top = get_coord(top_idx)
            bottom = get_coord(bottom_idx)
            dist = np.sqrt((top[0] - bottom[0])**2 + (top[1] - bottom[1])**2)
            vertical_dists.append(dist)

        # Calculate horizontal distance (mouth width)
        left_idx, right_idx = self.LIP_HORIZONTAL[0]
        left = get_coord(left_idx)
        right = get_coord(right_idx)
        horizontal_dist = np.sqrt((left[0] - right[0])**2 + (left[1] - right[1])**2)

        # Lip opening ratio (similar to EAR)
        if horizontal_dist > 0:
            opening = np.mean(vertical_dists) / horizontal_dist
        else:
            opening = 0.0

        return opening

    def extract_audio_energy(
        self,
        audio: np.ndarray,
        sr: int,
        fps: float,
        num_frames: int
    ) -> np.ndarray:
        """
        Extract frame-aligned audio energy (RMS)

        Args:
            audio: Audio waveform
            sr: Sample rate
            fps: Frames per second of video
            num_frames: Number of video frames

        Returns:
            Array of audio energy values per frame
        """
        samples_per_frame = int(sr / fps)
        energies = []

        for i in range(num_frames):
            start_sample = int(i * samples_per_frame)
            end_sample = int((i + 1) * samples_per_frame)

            if start_sample >= len(audio):
                energies.append(0.0)
                continue

            frame_audio = audio[start_sample:min(end_sample, len(audio))]

            # RMS energy
            if len(frame_audio) > 0:
                energy = np.sqrt(np.mean(frame_audio ** 2))
            else:
                energy = 0.0

            energies.append(energy)

        return np.array(energies)

    def analyze_lip_sync(
        self,
        frames: List[np.ndarray],
        audio_data: Dict[str, Any],
        fps: float
    ) -> Dict[str, Any]:
        """
        Analyze lip-sync (correlation between lip movement and audio energy)

        Args:
            frames: List of video frames
            audio_data: Audio data dictionary with 'waveform' and 'sr'
            fps: Frames per second

        Returns:
            Lip-sync analysis result
        """
        if not audio_data.get('has_audio', False):
            logger.info("No audio available - skipping lip-sync analysis")
            return {
                'correlation': 0.0,
                'delay_ms': 0.0,
                'is_synced': True,
                'fake_probability': 0.0,
                'status': 'no_audio',
                'message': 'No audio track available'
            }

        try:
            # If MediaPipe is unavailable, lip sync analysis is unreliable — skip it
            if not MEDIAPIPE_AVAILABLE or self.mp_face_mesh is None:
                logger.info("MediaPipe not available - skipping lip-sync analysis (would produce unreliable results)")
                return {
                    'correlation': 0.0,
                    'delay_ms': 0.0,
                    'is_synced': True,
                    'fake_probability': 0.0,
                    'status': 'mediapipe_unavailable',
                    'message': 'MediaPipe not available - lip sync analysis skipped'
                }

            # Extract lip openings
            lip_openings = self.extract_lip_opening(frames)

            # Extract audio energies — defensive type check
            audio = audio_data['waveform']
            if not isinstance(audio, np.ndarray):
                audio = np.asarray(audio, dtype=np.float32)
            sr = int(audio_data['sr'])
            audio_energies = self.extract_audio_energy(audio, sr, fps, len(frames))

            # Normalize both signals
            lip_norm = self._normalize_signal(lip_openings)
            audio_norm = self._normalize_signal(audio_energies)

            # Cross-correlation
            correlation_result = correlate(audio_norm, lip_norm, mode='same')
            max_corr_idx = np.argmax(np.abs(correlation_result))
            max_corr = correlation_result[max_corr_idx] / max(len(lip_norm), 1)

            # Calculate delay (in milliseconds)
            center_idx = len(correlation_result) // 2
            delay_frames = max_corr_idx - center_idx
            delay_ms = (delay_frames / fps) * 1000

            # === 다중 특징 기반 연속 스코어링 (F1 정밀도 향상) ===

            # Feature 1: Correlation strength (0~1, higher = more synced)
            corr_score = min(1.0, abs(max_corr))

            # Feature 2: Delay penalty — sigmoid curve (smooth transition)
            delay_abs = abs(delay_ms)
            delay_penalty = 1.0 / (1.0 + np.exp(-0.02 * (delay_abs - 150)))  # 150ms center

            # Feature 3: Lip activity — 무음 구간에서 입이 움직이면 의심
            lip_active = np.sum(lip_openings > 0.05) / max(len(lip_openings), 1)
            audio_active = np.sum(audio_energies > np.mean(audio_energies) * 0.3) / max(len(audio_energies), 1)
            activity_mismatch = abs(lip_active - audio_active)

            # Feature 4: Windowed correlation consistency (구간별 일관성)
            window_size = max(int(fps * 2), 10)  # 2초 윈도우
            window_corrs = []
            for w_start in range(0, len(lip_norm) - window_size, window_size // 2):
                w_end = w_start + window_size
                w_lip = lip_norm[w_start:w_end]
                w_audio = audio_norm[w_start:w_end]
                if np.std(w_lip) > 1e-6 and np.std(w_audio) > 1e-6:
                    w_corr = float(np.corrcoef(w_lip, w_audio)[0, 1])
                    if not np.isnan(w_corr):
                        window_corrs.append(abs(w_corr))
            corr_consistency = float(np.std(window_corrs)) if len(window_corrs) > 2 else 0.0
            avg_window_corr = float(np.mean(window_corrs)) if window_corrs else 0.0

            # === 다중 특징 융합 → fake_probability ===

            # 립 활동도가 매우 낮으면(얼굴 감지 실패, 뉴스 자막 구간 등)
            # 상관도 분석의 신뢰도가 낮으므로 전체 점수를 중립으로 감쇄
            lip_reliability = min(1.0, lip_active / 0.3)  # lip_active<30%이면 신뢰도 감소

            raw_score = (
                (1.0 - corr_score) * 0.30 +      # 상관도 낮을수록 FAKE
                delay_penalty * 0.25 +             # 딜레이 클수록 FAKE
                activity_mismatch * 0.15 +          # 활동 불일치 클수록 FAKE
                corr_consistency * 0.15 +            # 구간별 상관도 편차 클수록 FAKE
                (1.0 - avg_window_corr) * 0.15       # 평균 구간 상관도 낮을수록 FAKE
            )

            # 신뢰도 기반 감쇄: 립 활동도 낮으면 중립(0.35)으로 당김
            fake_probability = np.clip(
                raw_score * lip_reliability + 0.35 * (1.0 - lip_reliability),
                0.05, 0.95
            )

            is_synced = fake_probability < 0.5

            result = {
                'correlation': float(max_corr),
                'delay_ms': float(delay_ms),
                'is_synced': bool(is_synced),
                'fake_probability': float(fake_probability),
                'status': 'success',
                'avg_offset_ms': float(delay_abs),
                'corr_consistency': float(corr_consistency),
                'lip_activity': float(lip_active),
                'audio_activity': float(audio_active),
                'avg_window_corr': float(avg_window_corr),
                'message': f"Corr: {max_corr:.3f}, Delay: {delay_ms:.1f}ms, WindowCorr: {avg_window_corr:.3f}"
            }

            logger.info(
                f"Lip-sync analysis: correlation={max_corr:.3f}, "
                f"delay={delay_ms:.1f}ms, synced={is_synced}"
            )

            return result

        except Exception as e:
            logger.error(f"Lip-sync analysis failed: {e}")
            return {
                'correlation': 0.0,
                'delay_ms': 0.0,
                'is_synced': True,
                'fake_probability': 0.5,
                'status': 'error',
                'message': f'Analysis failed: {str(e)}'
            }

    def analyze_speaker_consistency(
        self,
        audio_data: Dict[str, Any],
        segment_duration: float = 1.0
    ) -> Dict[str, Any]:
        """
        Analyze speaker consistency using voice embeddings

        Args:
            audio_data: Audio data dictionary with 'waveform' and 'sr'
            segment_duration: Duration of each segment in seconds

        Returns:
            Speaker consistency analysis result
        """
        if not RESEMBLYZER_AVAILABLE or self.voice_encoder is None:
            logger.warning("Resemblyzer not available - skipping speaker consistency analysis")
            return {
                'avg_distance': 0.0,
                'max_distance': 0.0,
                'is_consistent': True,
                'fake_probability': 0.0,
                'status': 'unavailable',
                'message': 'Resemblyzer not installed'
            }

        if not audio_data.get('has_audio', False):
            return {
                'avg_distance': 0.0,
                'max_distance': 0.0,
                'is_consistent': True,
                'fake_probability': 0.0,
                'status': 'no_audio',
                'message': 'No audio track available'
            }

        try:
            audio = audio_data['waveform']
            if not isinstance(audio, np.ndarray):
                audio = np.asarray(audio, dtype=np.float32)
            sr = int(audio_data['sr'])

            # Resample to 16kHz (required by Resemblyzer) — librosa → scipy 폴백
            if sr != 16000:
                if LIBROSA_AVAILABLE:
                    audio = librosa.resample(audio, orig_sr=sr, target_sr=16000)
                else:
                    num_samples = int(len(audio) * 16000 / sr)
                    audio = scipy_resample(audio, num_samples).astype(np.float32)
                sr = 16000

            # Split into segments
            segment_samples = int(segment_duration * sr)
            num_segments = len(audio) // segment_samples

            if num_segments < 2:
                logger.warning("Audio too short for speaker consistency analysis")
                return {
                    'avg_distance': 0.0,
                    'max_distance': 0.0,
                    'is_consistent': True,
                    'fake_probability': 0.0,
                    'status': 'too_short',
                    'message': 'Audio duration too short (< 2 seconds)'
                }

            # Extract embeddings for each segment
            embeddings = []
            for i in range(num_segments):
                start = i * segment_samples
                end = (i + 1) * segment_samples
                segment = audio[start:end]

                # Get voice embedding
                embedding = self.voice_encoder.embed_utterance(segment)
                embeddings.append(embedding)

            # Calculate pairwise cosine distances
            distances = []
            for i in range(len(embeddings) - 1):
                dist = cosine(embeddings[i], embeddings[i + 1])
                distances.append(dist)

            avg_distance = np.mean(distances)
            max_distance = np.max(distances)

            # Thresholds (empirically determined)
            AVG_DISTANCE_THRESHOLD = 0.3
            MAX_DISTANCE_THRESHOLD = 0.5

            is_consistent = (avg_distance < AVG_DISTANCE_THRESHOLD) and (max_distance < MAX_DISTANCE_THRESHOLD)

            # Calculate fake probability
            if not is_consistent:
                fake_probability = 0.9
            else:
                fake_probability = min(0.9, avg_distance * 2)  # Scale up distance to probability

            result = {
                'avg_distance': float(avg_distance),
                'max_distance': float(max_distance),
                'num_segments': num_segments,
                'is_consistent': bool(is_consistent),
                'fake_probability': float(fake_probability),
                'status': 'success',
                'message': f"Avg distance: {avg_distance:.3f}, Max distance: {max_distance:.3f}"
            }

            logger.info(
                f"Speaker consistency: avg_dist={avg_distance:.3f}, "
                f"max_dist={max_distance:.3f}, consistent={is_consistent}"
            )

            return result

        except Exception as e:
            logger.error(f"Speaker consistency analysis failed: {e}")
            return {
                'avg_distance': 0.0,
                'max_distance': 0.0,
                'is_consistent': True,
                'fake_probability': 0.5,
                'status': 'error',
                'message': f'Analysis failed: {str(e)}'
            }

    def _normalize_signal(self, signal: np.ndarray) -> np.ndarray:
        """
        Normalize signal to zero mean and unit variance

        Args:
            signal: Input signal

        Returns:
            Normalized signal
        """
        if len(signal) == 0:
            return signal

        mean = np.mean(signal)
        std = np.std(signal)

        if std > 0:
            return (signal - mean) / std
        else:
            return signal - mean

    def analyze(
        self,
        frames: List[np.ndarray],
        audio_data: Dict[str, Any],
        fps: float
    ) -> Dict[str, Any]:
        """
        Comprehensive A/V synchronization analysis

        Args:
            frames: List of video frames
            audio_data: Audio data dictionary
            fps: Frames per second

        Returns:
            Combined A/V sync analysis result
        """
        # Lip-sync analysis
        lip_sync_result = self.analyze_lip_sync(frames, audio_data, fps)

        # Speaker consistency analysis
        speaker_result = self.analyze_speaker_consistency(audio_data)

        # Combine results - if speaker analysis unavailable, rely on lip sync alone
        lip_status = lip_sync_result.get('status', '')
        speaker_available = speaker_result.get('status') != 'unavailable'
        lip_available = lip_status == 'success'

        # If BOTH lip sync and speaker are unavailable, mark entire AV sync as skipped
        # so it doesn't bias fusion scoring (0.0 would pull score toward REAL)
        if not lip_available and not speaker_available:
            return {
                'lip_sync': lip_sync_result,
                'speaker_consistency': speaker_result,
                'fake_probability': 0.0,
                'is_suspicious': False,
                'skipped': True,
                'reason': f'Both lip-sync ({lip_status}) and speaker analysis unavailable',
                'summary': self._generate_summary(lip_sync_result, speaker_result)
            }

        if speaker_available and lip_available:
            combined_fake_prob = (
                lip_sync_result['fake_probability'] * 0.6 +
                speaker_result['fake_probability'] * 0.4
            )
        elif lip_available:
            combined_fake_prob = lip_sync_result['fake_probability']
        else:
            combined_fake_prob = speaker_result['fake_probability']

        # Phase 1-7 (H-05): ONE decision rule. `is_suspicious` is the only verdict flag and
        # the summary/severity are derived from it — no more "issue detected" text with
        # is_suspicious=false. Delay sign convention is explicit: positive = audio leads video.
        is_suspicious = bool(combined_fake_prob > self.SUSPICIOUS_THRESHOLD)
        delay_ms = float(lip_sync_result.get('delay_ms', 0.0) or 0.0)
        overall_result = {
            'lip_sync': lip_sync_result,
            'speaker_consistency': speaker_result,
            'fake_probability': float(combined_fake_prob),
            'is_suspicious': is_suspicious,
            'severity': 'HIGH' if combined_fake_prob > 0.8 else ('MEDIUM' if is_suspicious else 'LOW'),
            'decision_rule': f'is_suspicious = fake_probability > {self.SUSPICIOUS_THRESHOLD}',
            'delay_ms': delay_ms,
            'delay_abs_ms': abs(delay_ms),
            'delay_direction': 'audio_leads' if delay_ms > 0 else ('video_leads' if delay_ms < 0 else 'aligned'),
            'delay_sign_convention': '+ms = audio leads video, -ms = video leads audio',
            'summary': self._generate_summary(lip_sync_result, speaker_result, is_suspicious)
        }

        return overall_result

    def _generate_summary(
        self,
        lip_sync_result: Dict[str, Any],
        speaker_result: Dict[str, Any],
        is_suspicious: Optional[bool] = None,
    ) -> str:
        """Generate human-readable summary of A/V sync analysis (consistent with is_suspicious)"""
        messages = []

        if lip_sync_result['status'] == 'success':
            corr = lip_sync_result.get('correlation', 0.0)
            delay = lip_sync_result.get('delay_ms', 0.0)
            flagged = is_suspicious if is_suspicious is not None else (not lip_sync_result['is_synced'])
            if flagged:
                messages.append(
                    f"Lip-sync issue detected (correlation: {corr:.2f}, delay: {delay:+.0f}ms; "
                    f"+ = audio leads)"
                )
            elif not lip_sync_result['is_synced']:
                messages.append(
                    f"Lip-sync weak but below suspicion threshold (correlation: {corr:.2f}, delay: {delay:+.0f}ms)"
                )
            else:
                messages.append("Lip-sync appears normal")
        elif lip_sync_result['status'] != 'no_audio':
            messages.append(f"Lip-sync analysis: {lip_sync_result['message']}")

        if speaker_result['status'] == 'success':
            if not speaker_result['is_consistent']:
                messages.append(
                    f"Speaker inconsistency detected (avg distance: {speaker_result['avg_distance']:.3f})"
                )
            else:
                messages.append("Speaker voice appears consistent")
        elif speaker_result['status'] not in ['no_audio', 'unavailable']:
            messages.append(f"Speaker analysis: {speaker_result['message']}")

        return '; '.join(messages) if messages else 'A/V sync analysis completed'


# ============================================================================
# Rev 3.0 Phase 4-D: SAFF 멀티모달 정합성 분석기 확장
# ============================================================================


class SAFFAnalyzer:
    """
    SAFF (Speech-Audio Fusion Framework) 분석기

    음성-영상 시간적 정합성 정밀 분석 (98%+ 정확도 목표)
    AVTS Framework 통합, 임계값 적응 조정 (더빙 영상 오탐 방지)
    """

    def __init__(self, fps: float = 30.0, hop_length: int = 512):
        self.fps = fps
        self.hop_length = hop_length
        self.base_analyzer = AVSyncAnalyzer()

        # 적응형 임계값 (더빙 영상 오탐 방지)
        self.sync_thresholds = {
            'strict': 0.75,      # 정밀 모드
            'standard': 0.60,    # 표준 모드
            'dubbing_tolerant': 0.40,  # 더빙 영상 허용
        }

    async def analyze_saff(self, audio_path: str, frames: np.ndarray,
                           mode: str = 'standard') -> Dict[str, Any]:
        """
        SAFF 정합성 분석

        Args:
            audio_path: 오디오 파일 경로
            frames: 비디오 프레임 배열
            mode: 분석 모드 ('strict', 'standard', 'dubbing_tolerant')

        Returns:
            정합성 분석 결과
        """
        results = {}

        try:
            # 1. 프레임별 입술 개구도
            lip_openings = []
            for frame in frames[:300]:  # 최대 10초
                opening = self.base_analyzer.extract_lip_opening([frame])
                if len(opening) > 0:
                    lip_openings.append(float(opening[0]))

            lip_signal = np.array(lip_openings) if lip_openings else np.array([])

            # 2. 오디오 에너지 추출
            try:
                y, sr = librosa.load(audio_path, sr=16000)
                audio_energy = librosa.feature.rms(y=y, hop_length=self.hop_length)[0]

                # 프레임 레이트에 맞춰 리샘플링
                if len(audio_energy) > 0 and len(lip_signal) > 0:
                    target_len = min(len(lip_signal), len(audio_energy))
                    lip_resampled = np.interp(
                        np.linspace(0, 1, target_len),
                        np.linspace(0, 1, len(lip_signal)),
                        lip_signal
                    )
                    audio_resampled = np.interp(
                        np.linspace(0, 1, target_len),
                        np.linspace(0, 1, len(audio_energy)),
                        audio_energy
                    )
                else:
                    return {'score': 0.5, 'status': 'insufficient_data'}

            except Exception as e:
                logger.error(f"Audio processing failed: {e}")
                return {'score': 0.5, 'status': 'audio_error', 'error': str(e)}

            # 3. 다중 시간 해상도 교차 상관 분석
            correlations = []
            for window_ms in [50, 100, 200, 500]:
                window_frames = max(1, int(window_ms * self.fps / 1000))
                if len(lip_resampled) > window_frames * 2:
                    corr = np.correlate(
                        lip_resampled - np.mean(lip_resampled),
                        audio_resampled - np.mean(audio_resampled),
                        mode='same'
                    )
                    max_corr = float(np.max(np.abs(corr)) / (np.std(lip_resampled) * np.std(audio_resampled) * len(lip_resampled) + 1e-8))
                    correlations.append(max_corr)

            avg_correlation = float(np.mean(correlations)) if correlations else 0.5

            # 4. 시간 지연 추정 (ms)
            full_corr = np.correlate(
                lip_resampled - np.mean(lip_resampled),
                audio_resampled - np.mean(audio_resampled),
                mode='full'
            )
            delay_idx = np.argmax(np.abs(full_corr)) - len(lip_resampled) + 1
            delay_ms = float(delay_idx / self.fps * 1000)

            # 5. 적응형 임계값 적용
            threshold = self.sync_thresholds.get(mode, 0.60)

            # 더빙 감지 (지연이 크지만 상관관계가 있는 경우)
            is_dubbing = abs(delay_ms) > 200 and avg_correlation > 0.3
            if is_dubbing and mode != 'dubbing_tolerant':
                threshold = self.sync_thresholds['dubbing_tolerant']

            is_synced = avg_correlation > threshold
            fake_score = 1.0 - avg_correlation if not is_synced else avg_correlation * 0.3

            # 6. 청크 기반 점진적 스코어링 (실시간 대응)
            chunk_scores = []
            chunk_size = max(1, target_len // 10)
            for i in range(0, target_len - chunk_size, chunk_size):
                lip_chunk = lip_resampled[i:i+chunk_size]
                audio_chunk = audio_resampled[i:i+chunk_size]
                if np.std(lip_chunk) > 0 and np.std(audio_chunk) > 0:
                    chunk_corr = float(np.corrcoef(lip_chunk, audio_chunk)[0, 1])
                    if not np.isnan(chunk_corr):
                        chunk_scores.append(chunk_corr)

            temporal_consistency = float(np.std(chunk_scores)) if chunk_scores else 0.5

            results = {
                'score': float(np.clip(fake_score, 0, 1)),
                'verdict': 'FAKE' if fake_score > 0.5 else 'REAL',
                'confidence': float(abs(fake_score - 0.5) * 2),
                'correlation': avg_correlation,
                'delay_ms': delay_ms,
                'is_synced': is_synced,
                'is_dubbing': is_dubbing,
                'threshold_used': threshold,
                'mode': mode,
                'temporal_consistency': temporal_consistency,
                'chunk_scores': chunk_scores[:20],
                'multi_resolution_correlations': correlations,
                'detector': 'saff_analyzer_v3',
            }

        except Exception as e:
            logger.error(f"SAFF analysis failed: {e}")
            results = {'score': 0.5, 'verdict': 'UNCERTAIN', 'error': str(e)}

        return results
