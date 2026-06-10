"""
micro_expression_analyzer.py - 미세 표정 분석기

Phase 3: 시간·생체 도메인 확장
- FACS (Facial Action Coding System): 46개 AU (Action Unit) 기반 표정 코딩
- AU 일관성 분석: 자연스러운 AU 조합 패턴 vs 합성 평면적 표현
- 감정 전이 분석: 표정 변화의 시간적 자연스러움 검증
- 미세 표정 탐지: 0.04-0.2초 지속 미세 표정 포착

대응: 표정 기반 딥페이크 전반 (Face Reenactment, Talking Head)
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

try:
    from scipy import signal, stats
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

# ImageNet normalization constants
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

# FACS Action Unit 정의 (46개 중 주요 AU)
AU_DEFINITIONS = {
    'AU1': 'Inner Brow Raiser',
    'AU2': 'Outer Brow Raiser',
    'AU4': 'Brow Lowerer',
    'AU5': 'Upper Lid Raiser',
    'AU6': 'Cheek Raiser',
    'AU7': 'Lid Tightener',
    'AU9': 'Nose Wrinkler',
    'AU10': 'Upper Lip Raiser',
    'AU12': 'Lip Corner Puller',
    'AU14': 'Dimpler',
    'AU15': 'Lip Corner Depressor',
    'AU17': 'Chin Raiser',
    'AU20': 'Lip Stretcher',
    'AU23': 'Lip Tightener',
    'AU24': 'Lip Pressor',
    'AU25': 'Lips Part',
    'AU26': 'Jaw Drop',
    'AU27': 'Mouth Stretch',
    'AU28': 'Lip Suck',
    'AU43': 'Eyes Closed',
    'AU45': 'Blink',
    'AU46': 'Wink',
}

# 자연스러운 AU 조합 패턴 (Ekman 기본 감정)
NATURAL_AU_COMBINATIONS = {
    'happiness': {'AU6', 'AU12'},
    'sadness': {'AU1', 'AU4', 'AU15'},
    'surprise': {'AU1', 'AU2', 'AU5', 'AU26'},
    'fear': {'AU1', 'AU2', 'AU4', 'AU5', 'AU20', 'AU26'},
    'anger': {'AU4', 'AU5', 'AU7', 'AU23', 'AU24'},
    'disgust': {'AU9', 'AU15', 'AU17'},
    'contempt': {'AU12', 'AU14'},
}

# 물리적으로 불가능한 AU 조합
IMPOSSIBLE_AU_PAIRS = [
    ('AU1', 'AU4'),   # Inner brow raise + lower (극단적 동시 발생 불가)
    ('AU25', 'AU24'),  # Lips part + lip press (모순)
    ('AU26', 'AU24'),  # Jaw drop + lip press (모순)
    ('AU12', 'AU15'),  # Lip corner pull + depress (동시 불가)
]


@dataclass
class MicroExpressionResult:
    """미세 표정 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    au_consistency_score: float = 0.5
    emotion_transition_score: float = 0.5
    micro_expression_score: float = 0.5
    temporal_naturalness_score: float = 0.5
    # AU 분석 세부
    detected_aus: List[str] = field(default_factory=list)
    au_intensities: Dict[str, float] = field(default_factory=dict)
    emotion_labels: List[str] = field(default_factory=list)
    # 미세 표정 세부
    micro_expression_count: int = 0
    micro_expression_duration_ms: float = 0.0
    # 이상 정보
    impossible_au_violations: List[Dict[str, Any]] = field(default_factory=list)
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    per_frame_scores: List[float] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─── 얼굴 랜드마크 기반 AU 추정기 ─────────────────────────────────

class ActionUnitEstimator:
    """
    FACS Action Unit 추정기

    얼굴 영역의 기하학적/텍스처 특징으로 AU 활성도 추정
    딥러닝 기반 AU 인식 (폴백: 규칙 기반)
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.n_aus = len(AU_DEFINITIONS)
        self._init_model()

    def _init_model(self):
        """AU 인식 네트워크 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 얼굴 특징 추출기
            self.face_encoder = nn.Sequential(
                nn.Conv2d(3, 32, 3, stride=2, padding=1),
                nn.BatchNorm2d(32),
                nn.ReLU(),
                nn.Conv2d(32, 64, 3, stride=2, padding=1),
                nn.BatchNorm2d(64),
                nn.ReLU(),
                nn.Conv2d(64, 128, 3, stride=2, padding=1),
                nn.BatchNorm2d(128),
                nn.ReLU(),
                nn.Conv2d(128, 256, 3, stride=2, padding=1),
                nn.BatchNorm2d(256),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((2, 2)),
            )

            # AU 분류기 (멀티라벨)
            self.au_classifier = nn.Sequential(
                nn.Linear(256 * 4, 256),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(256, self.n_aus),
                nn.Sigmoid(),
            )

            self.face_encoder.to(self.device).eval()
            self.au_classifier.to(self.device).eval()
            # G-6 fix: random-weight AU classifier must not produce AU intensities.
            # Enable the NN path only when real trained weights are present;
            # otherwise the texture-based _fallback_au_estimation is primary.
            import os as _os
            ckpt = _os.getenv("MICROEXPR_CKPT", "models/micro_expression_au.pt")
            if _os.path.exists(ckpt):
                try:
                    state = torch.load(ckpt, map_location=self.device)
                    self.face_encoder.load_state_dict(state["encoder"])
                    self.au_classifier.load_state_dict(state["classifier"])
                    self.model = True
                    logger.info(f"AU estimator weights loaded from {ckpt}")
                except Exception as e:
                    logger.warning(f"AU checkpoint load failed ({e}) — using texture-based AU estimation")
                    self.model = None
            else:
                logger.info("AU estimator has no trained checkpoint — using texture-based AU estimation (NN disabled)")
                self.model = None
        except Exception as e:
            logger.warning(f"AU estimator init failed: {e}")
            self.model = None

    def estimate_aus(self, face_crop: np.ndarray) -> Dict[str, float]:
        """
        얼굴 크롭에서 AU 활성도 추정

        Returns:
            {AU_name: intensity (0.0-1.0)}
        """
        if self.model is None:
            return self._fallback_au_estimation(face_crop)

        if not CV2_AVAILABLE:
            return {}

        try:
            img = cv2.resize(face_crop, (128, 128))
            if len(img.shape) == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            else:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            img = img.astype(np.float32) / 255.0
            for c in range(3):
                img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

            tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

            with torch.no_grad():
                features = self.face_encoder(tensor)
                features_flat = features.view(1, -1)
                au_probs = self.au_classifier(features_flat).squeeze().cpu().numpy()

            au_names = list(AU_DEFINITIONS.keys())
            result = {}
            for i, au_name in enumerate(au_names):
                if i < len(au_probs):
                    result[au_name] = float(au_probs[i])

            return result
        except Exception as e:
            logger.error(f"AU estimation failed: {e}")
            return self._fallback_au_estimation(face_crop)

    def _fallback_au_estimation(self, face_crop: np.ndarray) -> Dict[str, float]:
        """AU 추정 폴백: 영역별 텍스처 분석 기반"""
        if not CV2_AVAILABLE:
            return {}

        try:
            gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY) \
                if len(face_crop.shape) == 3 else face_crop
            gray = cv2.resize(gray, (128, 128))

            h, w = gray.shape

            # 영역별 활동 지표 (라플라시안 분산)
            # 이마 (AU1, AU2, AU4)
            forehead = gray[:h // 4, w // 4:3 * w // 4]
            forehead_activity = float(cv2.Laplacian(forehead, cv2.CV_64F).var()) / 500.0

            # 눈 주변 (AU5, AU6, AU7, AU43, AU45, AU46)
            eyes = gray[h // 5:2 * h // 5, :]
            eyes_activity = float(cv2.Laplacian(eyes, cv2.CV_64F).var()) / 500.0

            # 코 (AU9)
            nose = gray[2 * h // 5:3 * h // 5, w // 3:2 * w // 3]
            nose_activity = float(cv2.Laplacian(nose, cv2.CV_64F).var()) / 500.0

            # 입 (AU10, AU12, AU14, AU15, AU17, AU20, AU23-28)
            mouth = gray[3 * h // 5:, w // 4:3 * w // 4]
            mouth_activity = float(cv2.Laplacian(mouth, cv2.CV_64F).var()) / 500.0

            result = {}
            # 이마 기반 AU
            for au in ['AU1', 'AU2', 'AU4']:
                result[au] = float(np.clip(forehead_activity, 0, 1))

            # 눈 기반 AU
            for au in ['AU5', 'AU6', 'AU7', 'AU43', 'AU45', 'AU46']:
                result[au] = float(np.clip(eyes_activity, 0, 1))

            # 코 기반 AU
            result['AU9'] = float(np.clip(nose_activity, 0, 1))

            # 입 기반 AU
            for au in ['AU10', 'AU12', 'AU14', 'AU15', 'AU17', 'AU20',
                       'AU23', 'AU24', 'AU25', 'AU26', 'AU27', 'AU28']:
                result[au] = float(np.clip(mouth_activity, 0, 1))

            return result
        except Exception:
            return {}


# ─── AU 일관성 분석기 ──────────────────────────────────────────────

class AUConsistencyAnalyzer:
    """
    AU 일관성 분석기

    자연스러운 AU 조합 패턴과 합성 표현의 차이 분석
    물리적으로 불가능한 AU 동시 발생 탐지
    """

    def analyze_consistency(self, au_intensities: Dict[str, float],
                             threshold: float = 0.3) -> Dict[str, Any]:
        """AU 조합 일관성 분석"""
        active_aus = {au for au, intensity in au_intensities.items() if intensity > threshold}

        # 1. 알려진 감정 패턴 매칭
        emotion_matches = {}
        for emotion, required_aus in NATURAL_AU_COMBINATIONS.items():
            overlap = len(active_aus & required_aus)
            total = len(required_aus)
            match_ratio = overlap / total if total > 0 else 0
            emotion_matches[emotion] = float(match_ratio)

        best_emotion = max(emotion_matches, key=emotion_matches.get) if emotion_matches else 'neutral'
        best_match = emotion_matches.get(best_emotion, 0.0)

        # 자연스러운 표현: 특정 감정 패턴에 높은 매칭
        # 합성 표현: 어떤 감정에도 잘 매칭되지 않는 "평면적" 표현
        emotion_coherence = best_match

        # 2. 물리적 불가능 조합 탐지
        impossible_violations = []
        for au_a, au_b in IMPOSSIBLE_AU_PAIRS:
            if au_a in au_intensities and au_b in au_intensities:
                int_a = au_intensities[au_a]
                int_b = au_intensities[au_b]
                if int_a > threshold and int_b > threshold:
                    impossible_violations.append({
                        'au_pair': (au_a, au_b),
                        'intensities': (float(int_a), float(int_b)),
                        'description': f'{AU_DEFINITIONS.get(au_a, au_a)} + '
                                       f'{AU_DEFINITIONS.get(au_b, au_b)}',
                    })

        violation_penalty = min(len(impossible_violations) * 0.3, 1.0)

        # 3. AU 활성도 분포 분석
        intensities = list(au_intensities.values())
        if intensities:
            # 합성 표현: 모든 AU가 비슷한 강도 (평면적)
            intensity_std = float(np.std(intensities))
            intensity_mean = float(np.mean(intensities))
            flatness = 1.0 / (1.0 + intensity_std * 5) if intensity_mean > 0.1 else 0.5
        else:
            flatness = 0.5

        # 종합 점수 (비일관적일수록 딥페이크 의심)
        score = (
            (1.0 - emotion_coherence) * 0.35 +
            violation_penalty * 0.35 +
            flatness * 0.30
        )

        return {
            'score': float(np.clip(score, 0, 1)),
            'emotion_coherence': float(emotion_coherence),
            'best_emotion': best_emotion,
            'emotion_matches': emotion_matches,
            'impossible_violations': impossible_violations,
            'au_flatness': float(flatness),
            'active_au_count': len(active_aus),
        }


# ─── 감정 전이 분석기 ─────────────────────────────────────────────

class EmotionTransitionAnalyzer:
    """
    감정 전이 분석기

    표정 변화의 시간적 자연스러움 검증
    자연스러운 감정 전이 vs 비자연적 급변
    """

    # 자연스러운 감정 전이 확률 (간소화)
    NATURAL_TRANSITIONS = {
        ('neutral', 'happiness'): 0.9,
        ('neutral', 'surprise'): 0.8,
        ('neutral', 'sadness'): 0.7,
        ('happiness', 'neutral'): 0.9,
        ('happiness', 'surprise'): 0.6,
        ('surprise', 'fear'): 0.7,
        ('surprise', 'neutral'): 0.8,
        ('anger', 'neutral'): 0.5,
        ('sadness', 'neutral'): 0.8,
        ('disgust', 'anger'): 0.5,
    }
    DEFAULT_TRANSITION_PROB = 0.3

    def analyze_transitions(self, emotion_sequence: List[str],
                              au_sequence: List[Dict[str, float]],
                              fps: float = 25.0) -> Dict[str, Any]:
        """감정 전이의 시간적 자연스러움 분석"""
        if len(emotion_sequence) < 3:
            return {'score': 0.5, 'error': 'insufficient sequence'}

        try:
            # 1. 감정 전이 확률 분석
            transition_scores = []
            transitions = []
            for i in range(1, len(emotion_sequence)):
                prev_emotion = emotion_sequence[i - 1]
                curr_emotion = emotion_sequence[i]

                if prev_emotion != curr_emotion:
                    pair = (prev_emotion, curr_emotion)
                    prob = self.NATURAL_TRANSITIONS.get(pair, self.DEFAULT_TRANSITION_PROB)
                    transition_scores.append(prob)
                    transitions.append({
                        'from': prev_emotion,
                        'to': curr_emotion,
                        'frame': i,
                        'naturalness': float(prob),
                    })

            if transition_scores:
                transition_naturalness = float(np.mean(transition_scores))
            else:
                transition_naturalness = 0.8  # 전이 없음 → 자연스러움

            # 2. 감정 전이 속도 분석
            transition_speed = self._analyze_transition_speed(
                au_sequence, fps
            )

            # 3. AU 강도 변화의 부드러움
            au_smoothness = self._analyze_au_smoothness(au_sequence)

            # 4. 급격한 감정 변화 (깜빡이는 표정)
            flicker_score = self._detect_emotion_flicker(emotion_sequence)

            # 종합 점수
            score = (
                (1.0 - transition_naturalness) * 0.30 +
                (1.0 - transition_speed) * 0.25 +
                (1.0 - au_smoothness) * 0.25 +
                flicker_score * 0.20
            )

            return {
                'score': float(np.clip(score, 0, 1)),
                'transition_naturalness': float(transition_naturalness),
                'transition_speed': float(transition_speed),
                'au_smoothness': float(au_smoothness),
                'flicker_score': float(flicker_score),
                'transitions': transitions,
                'unique_emotions': list(set(emotion_sequence)),
            }
        except Exception as e:
            logger.error(f"Emotion transition analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _analyze_transition_speed(self, au_sequence: List[Dict[str, float]],
                                    fps: float) -> float:
        """AU 강도 변화 속도 분석"""
        try:
            if len(au_sequence) < 2:
                return 0.5

            # 각 AU의 시간 변화율
            all_aus = set()
            for aus in au_sequence:
                all_aus.update(aus.keys())

            speed_scores = []
            for au in all_aus:
                values = [aus.get(au, 0.0) for aus in au_sequence]
                diffs = np.diff(values)

                if len(diffs) > 0:
                    max_change_per_frame = float(np.max(np.abs(diffs)))
                    # 자연스러운 변화: 초당 0.5 이하
                    max_change_per_sec = max_change_per_frame * fps
                    speed = 1.0 / (1.0 + max_change_per_sec * 2)
                    speed_scores.append(speed)

            return float(np.mean(speed_scores)) if speed_scores else 0.5
        except Exception:
            return 0.5

    def _analyze_au_smoothness(self, au_sequence: List[Dict[str, float]]) -> float:
        """AU 강도 시계열의 부드러움"""
        try:
            if len(au_sequence) < 3:
                return 0.5

            all_aus = set()
            for aus in au_sequence:
                all_aus.update(aus.keys())

            smoothness_scores = []
            for au in all_aus:
                values = np.array([aus.get(au, 0.0) for aus in au_sequence])
                if np.std(values) < 0.01:
                    continue  # 거의 변화 없음

                # 2차 미분 (jerk)
                if len(values) >= 3:
                    second_diff = np.diff(values, n=2)
                    jerk = float(np.mean(np.abs(second_diff)))
                    mean_val = float(np.mean(np.abs(values))) + 1e-8
                    normalized_jerk = jerk / mean_val
                    smoothness = 1.0 / (1.0 + normalized_jerk * 10)
                    smoothness_scores.append(smoothness)

            return float(np.mean(smoothness_scores)) if smoothness_scores else 0.5
        except Exception:
            return 0.5

    def _detect_emotion_flicker(self, emotion_sequence: List[str]) -> float:
        """감정 깜빡임 탐지 (A→B→A 반복 패턴)"""
        if len(emotion_sequence) < 3:
            return 0.0

        flicker_count = 0
        for i in range(2, len(emotion_sequence)):
            if (emotion_sequence[i] == emotion_sequence[i - 2] and
                    emotion_sequence[i] != emotion_sequence[i - 1]):
                flicker_count += 1

        flicker_ratio = flicker_count / max(len(emotion_sequence) - 2, 1)
        return float(np.clip(flicker_ratio * 3, 0, 1))


# ─── 미세 표정 탐지기 ─────────────────────────────────────────────

class MicroExpressionDetector:
    """
    미세 표정 탐지기

    0.04-0.2초 (1-5프레임 @25fps) 지속되는 미세 표정 포착
    미세 표정의 유무와 자연스러움으로 딥페이크 판별
    """

    # 미세 표정 시간 범위 (초)
    MICRO_DURATION_MIN = 0.04   # 40ms
    MICRO_DURATION_MAX = 0.2    # 200ms

    def __init__(self, device: str = "cpu"):
        self.device = device

    def detect_micro_expressions(self, au_sequence: List[Dict[str, float]],
                                   fps: float = 25.0,
                                   threshold: float = 0.2) -> Dict[str, Any]:
        """미세 표정 탐지"""
        if len(au_sequence) < 3:
            return {'score': 0.5, 'micro_expressions': [], 'error': 'insufficient data'}

        try:
            frame_duration = 1.0 / fps
            min_frames = max(1, int(self.MICRO_DURATION_MIN * fps))
            max_frames = max(2, int(self.MICRO_DURATION_MAX * fps))

            # 각 AU의 시간 변화에서 미세 표정 후보 탐지
            micro_expressions = []

            all_aus = set()
            for aus in au_sequence:
                all_aus.update(aus.keys())

            for au in all_aus:
                values = np.array([aus.get(au, 0.0) for aus in au_sequence])
                if np.std(values) < 0.05:
                    continue

                # 급격한 상승+하강 패턴 탐지
                candidates = self._find_spike_patterns(
                    values, min_frames, max_frames, threshold
                )

                for start, end, peak_val in candidates:
                    duration_ms = (end - start) * frame_duration * 1000
                    micro_expressions.append({
                        'au': au,
                        'au_name': AU_DEFINITIONS.get(au, au),
                        'start_frame': start,
                        'end_frame': end,
                        'duration_ms': float(duration_ms),
                        'peak_intensity': float(peak_val),
                    })

            # 미세 표정 수 평가
            # 자연 영상: 적절한 수의 미세 표정
            # 딥페이크: 미세 표정 부재 또는 비자연적 패턴
            micro_count = len(micro_expressions)
            total_duration_s = len(au_sequence) / fps

            if total_duration_s > 0:
                micro_rate = micro_count / total_duration_s  # 초당 미세 표정 수
            else:
                micro_rate = 0.0

            # 정상: 약 0.5-3.0 /초, 이상: 0 또는 과다
            if micro_rate < 0.1:
                # 미세 표정 부재 → 합성 의심
                absence_score = 0.7
            elif micro_rate > 5.0:
                # 과다 → 합성 아티팩트
                absence_score = 0.6
            else:
                absence_score = 0.2

            # 미세 표정 지속 시간 분포 자연스러움
            if micro_expressions:
                durations = [me['duration_ms'] for me in micro_expressions]
                mean_duration = float(np.mean(durations))
                # 정상: 40-200ms, 비정상: 범위 이탈
                duration_normal = 1.0 if 40 <= mean_duration <= 200 else 0.3
            else:
                mean_duration = 0.0
                duration_normal = 0.3

            score = absence_score * 0.6 + (1.0 - duration_normal) * 0.4

            return {
                'score': float(np.clip(score, 0, 1)),
                'micro_expressions': micro_expressions,
                'micro_count': micro_count,
                'micro_rate_per_sec': float(micro_rate),
                'mean_duration_ms': float(mean_duration),
                'duration_naturalness': float(duration_normal),
            }
        except Exception as e:
            logger.error(f"Micro expression detection failed: {e}")
            return {'score': 0.5, 'micro_expressions': [], 'error': str(e)}

    def _find_spike_patterns(self, values: np.ndarray,
                               min_frames: int, max_frames: int,
                               threshold: float) -> List[Tuple[int, int, float]]:
        """시계열에서 급격한 상승+하강 스파이크 패턴 탐지"""
        spikes = []
        i = 0
        baseline = np.median(values)

        while i < len(values) - min_frames:
            # 기준선 이상 급상승 탐지
            if values[i] - baseline > threshold:
                # 스파이크 종료점 탐색
                peak_val = values[i]
                end = i + 1
                while end < min(i + max_frames + 1, len(values)):
                    if values[end] > peak_val:
                        peak_val = values[end]
                    if values[end] - baseline < threshold * 0.5:
                        break
                    end += 1

                duration = end - i
                if min_frames <= duration <= max_frames:
                    spikes.append((i, end, float(peak_val)))
                    i = end
                    continue

            i += 1

        return spikes


# ─── 메인 인터페이스 ───────────────────────────────────────────────

class MicroExpressionAnalyzer:
    """
    미세 표정 종합 분석기 (메인 인터페이스)

    FACS AU 추정 + AU 일관성 + 감정 전이 + 미세 표정 탐지 결합
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.au_estimator = ActionUnitEstimator(device=self.device)
        self.au_consistency = AUConsistencyAnalyzer()
        self.emotion_transition = EmotionTransitionAnalyzer()
        self.micro_detector = MicroExpressionDetector(device=self.device)

        # 얼굴 탐지기
        self.face_cascade = None
        if CV2_AVAILABLE:
            try:
                self.face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
            except Exception as e:
                logger.warning(f"Haar cascade load failed: {e}")

        logger.info(f"MicroExpressionAnalyzer initialized (device={self.device})")

    def _extract_face(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """프레임에서 얼굴 영역 추출"""
        if not CV2_AVAILABLE or self.face_cascade is None:
            return None

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
            faces = self.face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

            if len(faces) == 0:
                return None

            face = max(faces, key=lambda f: f[2] * f[3])
            fx, fy, fw, fh = face
            return frame[fy:fy + fh, fx:fx + fw]
        except Exception:
            return None

    async def analyze_frame(self, frame: np.ndarray) -> MicroExpressionResult:
        """단일 프레임 분석"""
        start = time.time()
        result = MicroExpressionResult()

        face_crop = self._extract_face(frame)
        if face_crop is None:
            result.confidence = 0.0
            result.processing_time_ms = (time.time() - start) * 1000
            return result

        # AU 추정
        au_intensities = self.au_estimator.estimate_aus(face_crop)
        result.au_intensities = au_intensities
        result.detected_aus = [au for au, v in au_intensities.items() if v > 0.3]

        # AU 일관성
        consistency = self.au_consistency.analyze_consistency(au_intensities)
        result.au_consistency_score = consistency.get('score', 0.5)
        result.impossible_au_violations = consistency.get('impossible_violations', [])
        result.emotion_labels = [consistency.get('best_emotion', 'neutral')]

        result.fake_probability = result.au_consistency_score
        result.confidence = abs(result.fake_probability - 0.5) * 2
        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"
        result.processing_time_ms = (time.time() - start) * 1000

        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16,
                      fps: float = 25.0) -> Dict[str, Any]:
        """
        다중 프레임 미세 표정 종합 분석

        Args:
            frames: 비디오 프레임 리스트
            max_frames: 최대 분석 프레임 수
            fps: 비디오 FPS

        Returns:
            종합 분석 결과 dict
        """
        start = time.time()

        if not frames:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'detector': 'micro_expression_v3',
            }

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        # 1. 프레임별 AU 추정
        au_sequence = []
        emotion_sequence = []
        per_frame_scores = []
        face_detected_count = 0

        for frame in sampled:
            face_crop = self._extract_face(frame)
            if face_crop is None:
                au_sequence.append({})
                emotion_sequence.append('neutral')
                per_frame_scores.append(0.5)
                continue

            face_detected_count += 1
            aus = self.au_estimator.estimate_aus(face_crop)
            au_sequence.append(aus)

            # 프레임별 AU 일관성 점수
            consistency = self.au_consistency.analyze_consistency(aus)
            per_frame_scores.append(consistency.get('score', 0.5))
            emotion_sequence.append(consistency.get('best_emotion', 'neutral'))

        if face_detected_count < 3:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'error': 'insufficient face detections',
                'face_detections': face_detected_count,
                'detector': 'micro_expression_v3',
            }

        # 2. 감정 전이 분석
        transition_result = self.emotion_transition.analyze_transitions(
            emotion_sequence, au_sequence, fps
        )

        # 3. 미세 표정 탐지
        micro_result = self.micro_detector.detect_micro_expressions(
            au_sequence, fps
        )

        # 4. AU 시간적 자연스러움
        au_smoothness = self.emotion_transition._analyze_au_smoothness(au_sequence)

        # 세부 점수
        au_consistency_score = float(np.mean(per_frame_scores))
        emotion_score = transition_result.get('score', 0.5)
        micro_score = micro_result.get('score', 0.5)
        temporal_score = 1.0 - au_smoothness

        # 가중 합산
        weighted_score = (
            au_consistency_score * 0.30 +
            emotion_score * 0.25 +
            micro_score * 0.25 +
            temporal_score * 0.20
        )

        confidence = abs(weighted_score - 0.5) * 2
        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        # 이상 수집
        anomalies = []
        if au_consistency_score > 0.6:
            anomalies.append({
                'type': 'au_inconsistency',
                'severity': 'HIGH',
                'score': float(au_consistency_score),
            })
        if emotion_score > 0.6:
            anomalies.append({
                'type': 'emotion_transition_anomaly',
                'severity': 'MEDIUM',
                'score': float(emotion_score),
                'flicker_score': transition_result.get('flicker_score', 0.0),
            })
        if micro_score > 0.6:
            anomalies.append({
                'type': 'micro_expression_anomaly',
                'severity': 'MEDIUM',
                'score': float(micro_score),
                'micro_count': micro_result.get('micro_count', 0),
            })

        processing_time = (time.time() - start) * 1000

        return {
            'score': float(np.clip(weighted_score, 0, 1)),
            'verdict': verdict,
            'confidence': float(confidence),
            'fake_probability': float(weighted_score),
            # 세부 점수
            'au_consistency_score': float(au_consistency_score),
            'emotion_transition_score': float(emotion_score),
            'micro_expression_score': float(micro_score),
            'temporal_naturalness_score': float(1.0 - temporal_score),
            # AU 세부
            'detected_aus': list(set(
                au for aus in au_sequence for au, v in aus.items() if v > 0.3
            )),
            'emotion_labels': list(set(emotion_sequence)),
            # 미세 표정 세부
            'micro_expression_count': micro_result.get('micro_count', 0),
            'micro_expression_rate': micro_result.get('micro_rate_per_sec', 0.0),
            'mean_micro_duration_ms': micro_result.get('mean_duration_ms', 0.0),
            # AU 위반
            'impossible_au_violations': [
                v for s in per_frame_scores
                for v in self.au_consistency.analyze_consistency(
                    au_sequence[0] if au_sequence else {}
                ).get('impossible_violations', [])
            ][:5],  # 상위 5개만
            # 이상
            'anomalies': anomalies,
            'per_frame_scores': [float(s) for s in per_frame_scores],
            # 메타
            'face_detections': face_detected_count,
            'frames_analyzed': len(sampled),
            'processing_time_ms': float(processing_time),
            'detector': 'micro_expression_v3',
        }


async def create_micro_expression_analyzer(
    device: str = "auto",
) -> MicroExpressionAnalyzer:
    """미세 표정 분석기 팩토리 함수"""
    analyzer = MicroExpressionAnalyzer(device=device)
    logger.info(f"MicroExpressionAnalyzer created (device={analyzer.device})")
    return analyzer
