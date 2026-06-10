"""
head_pose_dynamics.py - 머리 자세 동역학 분석기

Phase 3: 시간·생체 도메인 확장
- 3D 포즈 추정: 머리 움직임의 6DoF (yaw, pitch, roll + x, y, z) 추적
- 물리적 관성 검증: 가속/감속 패턴의 물리 법칙 준수 여부
- 포즈-표정 상관관계: 머리 움직임과 표정 변화의 자연스러운 상관성

대응: Face Reenactment, Talking Head, Motion Transfer 전반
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

# 물리적 제약 상수 (degrees/second)
HEAD_MAX_ANGULAR_VELOCITY = 500.0     # 최대 각속도
HEAD_MAX_ANGULAR_ACCELERATION = 2000.0  # 최대 각가속도
HEAD_NATURAL_VELOCITY_RANGE = (0.5, 120.0)  # 자연스러운 각속도 범위


@dataclass
class HeadPoseDynamicsResult:
    """머리 자세 동역학 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    pose_smoothness_score: float = 0.5
    inertia_compliance_score: float = 0.5
    pose_expression_correlation: float = 0.5
    # 6DoF 추적 세부
    yaw_range: float = 0.0
    pitch_range: float = 0.0
    roll_range: float = 0.0
    mean_angular_velocity: float = 0.0
    # 물리 검증 세부
    inertia_violations: int = 0
    jerk_anomaly_ratio: float = 0.0
    # 이상 정보
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    per_frame_scores: List[float] = field(default_factory=list)
    pose_timeline: List[Dict[str, float]] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─── 3D 머리 포즈 추정기 ──────────────────────────────────────────

class HeadPoseEstimator:
    """
    3D 머리 포즈 추정기

    얼굴 영역에서 yaw(좌우), pitch(상하), roll(기울임) 추정
    solvePnP 기반 (얼굴 랜드마크 → 3D 회전) + CNN 폴백
    """

    # 3D 얼굴 모델 포인트 (일반적인 얼굴 비율 기반)
    MODEL_POINTS_3D = np.array([
        (0.0, 0.0, 0.0),         # 코끝
        (0.0, -330.0, -65.0),    # 턱
        (-225.0, 170.0, -135.0), # 왼쪽 눈 외곽
        (225.0, 170.0, -135.0),  # 오른쪽 눈 외곽
        (-150.0, -150.0, -125.0), # 왼쪽 입꼬리
        (150.0, -150.0, -125.0),  # 오른쪽 입꼬리
    ], dtype=np.float64)

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.face_cascade = None
        self._init_detector()
        self._init_model()

    def _init_detector(self):
        """얼굴 탐지기 초기화"""
        if CV2_AVAILABLE:
            try:
                self.face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
            except Exception as e:
                logger.warning(f"Haar cascade load failed: {e}")

    def _init_model(self):
        """CNN 기반 포즈 추정 네트워크 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            self.model = nn.Sequential(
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
                nn.AdaptiveAvgPool2d((1, 1)),
                nn.Flatten(),
                nn.Linear(256, 128),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(128, 6),  # yaw, pitch, roll, tx, ty, tz
            )
            self.model.to(self.device).eval()
            # G-5 fix: random-weight CNN must not drive 6DoF angles. Load real
            # weights or disable the CNN path (geometric estimator is primary).
            import os as _os
            ckpt = _os.getenv("HEADPOSE_CKPT", "models/head_pose_cnn.pt")
            self._model_trained = False
            if _os.path.exists(ckpt):
                try:
                    self.model.load_state_dict(torch.load(ckpt, map_location=self.device))
                    self._model_trained = True
                    logger.info(f"Head pose CNN weights loaded from {ckpt}")
                except Exception as e:
                    logger.warning(f"Head pose checkpoint load failed ({e}) — using geometric estimator")
            else:
                logger.info("Head pose CNN has no trained checkpoint — using geometric estimator (CNN disabled)")
        except Exception as e:
            logger.warning(f"Head pose model init failed: {e}")
            self.model = None
            self._model_trained = False

    def estimate_pose(self, frame: np.ndarray) -> Optional[Dict[str, float]]:
        """
        프레임에서 머리 포즈 추정 (6DoF)

        Returns:
            {'yaw': deg, 'pitch': deg, 'roll': deg, 'tx': px, 'ty': px, 'tz': px}
        """
        if not CV2_AVAILABLE:
            return None

        # CNN 기반 추정 시도 (G-5: 학습 가중치가 있을 때만)
        if self.model is not None and getattr(self, "_model_trained", False):
            cnn_result = self._estimate_pose_cnn(frame)
            if cnn_result is not None:
                return cnn_result

        # 폴백(기본): 기하학 기반 추정
        return self._estimate_pose_geometric(frame)

    def _estimate_pose_cnn(self, frame: np.ndarray) -> Optional[Dict[str, float]]:
        """CNN 기반 포즈 추정"""
        if not TORCH_AVAILABLE or self.model is None:
            return None

        try:
            face_crop = self._extract_face_crop(frame)
            if face_crop is None:
                return None

            img = cv2.resize(face_crop, (96, 96))
            if len(img.shape) == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            else:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            img = img.astype(np.float32) / 255.0
            for c in range(3):
                img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

            tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

            with torch.no_grad():
                output = self.model(tensor).squeeze().cpu().numpy()

            # 출력을 각도로 스케일링 (tanh 범위 가정)
            return {
                'yaw': float(output[0]) * 90,    # -90 ~ 90
                'pitch': float(output[1]) * 60,   # -60 ~ 60
                'roll': float(output[2]) * 45,    # -45 ~ 45
                'tx': float(output[3]) * 100,
                'ty': float(output[4]) * 100,
                'tz': float(output[5]) * 200,
            }
        except Exception as e:
            logger.debug(f"CNN pose estimation failed: {e}")
            return None

    def _estimate_pose_geometric(self, frame: np.ndarray) -> Optional[Dict[str, float]]:
        """기하학 기반 포즈 추정 (얼굴 대칭성 분석)"""
        try:
            face_crop = self._extract_face_crop(frame)
            if face_crop is None:
                return None

            gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY) \
                if len(face_crop.shape) == 3 else face_crop
            h, w = gray.shape

            # 좌우 대칭 분석으로 yaw 추정
            left_half = gray[:, :w // 2]
            right_half = gray[:, w // 2:]
            right_flipped = cv2.flip(right_half, 1)

            # 크기 맞추기
            min_w = min(left_half.shape[1], right_flipped.shape[1])
            left_half = left_half[:, :min_w]
            right_flipped = right_flipped[:, :min_w]

            asymmetry = float(np.mean(np.abs(
                left_half.astype(np.float32) - right_flipped.astype(np.float32)
            )))
            # 비대칭도를 yaw 각도로 변환 (경험적)
            yaw = (asymmetry / 255.0) * 90.0

            # 밝기 분포로 방향 결정
            left_mean = float(np.mean(left_half))
            right_mean = float(np.mean(right_half))
            if right_mean > left_mean:
                yaw = -yaw

            # 상하 비율로 pitch 추정
            upper_mean = float(np.mean(gray[:h // 2, :]))
            lower_mean = float(np.mean(gray[h // 2:, :]))
            pitch_ratio = (upper_mean - lower_mean) / (upper_mean + lower_mean + 1e-8)
            pitch = pitch_ratio * 30.0

            # Sobel 기반 기울기로 roll 추정
            sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=5)
            sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=5)
            angle_map = np.arctan2(sobel_y, sobel_x + 1e-10)
            dominant_angle = float(np.median(angle_map))
            roll = np.degrees(dominant_angle) - 90.0
            roll = float(np.clip(roll, -45, 45))

            return {
                'yaw': float(np.clip(yaw, -90, 90)),
                'pitch': float(np.clip(pitch, -60, 60)),
                'roll': roll,
                'tx': 0.0, 'ty': 0.0, 'tz': 0.0,
            }
        except Exception:
            return None

    def _extract_face_crop(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """프레임에서 얼굴 크롭"""
        if self.face_cascade is None:
            # 전체 프레임을 얼굴로 간주 (폴백)
            return frame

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

    def estimate_pose_sequence(self, frames: List[np.ndarray]) -> List[Optional[Dict[str, float]]]:
        """프레임 시퀀스의 포즈 추정"""
        return [self.estimate_pose(frame) for frame in frames]


# ─── 물리적 관성 검증기 ───────────────────────────────────────────

class HeadInertiaVerifier:
    """
    머리 움직임의 물리적 관성 검증

    각속도, 각가속도, jerk의 물리적 합리성 판정
    자연스러운 머리 움직임은 관성 법칙을 따름
    """

    def verify_inertia(self, pose_sequence: List[Dict[str, float]],
                       fps: float = 25.0) -> Dict[str, Any]:
        """포즈 시퀀스의 물리적 관성 검증"""
        if len(pose_sequence) < 3:
            return {'score': 0.5, 'error': 'insufficient poses'}

        try:
            dt = 1.0 / fps

            # 각도 시계열 추출
            yaw = np.array([p['yaw'] for p in pose_sequence])
            pitch = np.array([p['pitch'] for p in pose_sequence])
            roll = np.array([p['roll'] for p in pose_sequence])

            # 1. 각속도 (degrees/second)
            angular_velocity = {
                'yaw': np.diff(yaw) / dt,
                'pitch': np.diff(pitch) / dt,
                'roll': np.diff(roll) / dt,
            }

            # 총 각속도
            total_velocity = np.sqrt(
                angular_velocity['yaw'] ** 2 +
                angular_velocity['pitch'] ** 2 +
                angular_velocity['roll'] ** 2
            )

            # 2. 각가속도 (degrees/second^2)
            angular_acceleration = {
                axis: np.diff(vel) / dt
                for axis, vel in angular_velocity.items()
            }

            total_acceleration = np.sqrt(
                angular_acceleration['yaw'] ** 2 +
                angular_acceleration['pitch'] ** 2 +
                angular_acceleration['roll'] ** 2
            )

            # 3. 물리적 제약 검증

            # 최대 속도 위반
            velocity_violations = int(np.sum(total_velocity > HEAD_MAX_ANGULAR_VELOCITY))
            velocity_compliance = 1.0 - velocity_violations / max(len(total_velocity), 1)

            # 최대 가속도 위반
            accel_violations = int(np.sum(total_acceleration > HEAD_MAX_ANGULAR_ACCELERATION))
            accel_compliance = 1.0 - accel_violations / max(len(total_acceleration), 1)

            # 4. 관성 일관성 (급격한 방향 전환)
            direction_changes = 0
            for axis_vel in angular_velocity.values():
                for i in range(1, len(axis_vel)):
                    if axis_vel[i] * axis_vel[i - 1] < 0:  # 부호 변환
                        change_magnitude = abs(axis_vel[i] - axis_vel[i - 1])
                        if change_magnitude > 100:  # 급격한 전환
                            direction_changes += 1

            direction_compliance = 1.0 - min(direction_changes / max(len(total_velocity), 1), 1.0)

            # 5. Jerk 분석 (가속도의 미분)
            jerk_scores = []
            for axis_acc in angular_acceleration.values():
                if len(axis_acc) > 1:
                    jerk = np.diff(axis_acc) / dt
                    jerk_magnitude = float(np.mean(np.abs(jerk)))
                    # 자연스러운 jerk 범위
                    jerk_normal = 1.0 / (1.0 + jerk_magnitude / 5000.0)
                    jerk_scores.append(jerk_normal)

            jerk_compliance = float(np.mean(jerk_scores)) if jerk_scores else 0.5

            # 6. 부드러움 분석
            smoothness = self._compute_smoothness(yaw, pitch, roll)

            # 종합 점수 (위반이 많을수록 딥페이크 의심)
            score = (
                (1.0 - velocity_compliance) * 0.20 +
                (1.0 - accel_compliance) * 0.20 +
                (1.0 - direction_compliance) * 0.25 +
                (1.0 - jerk_compliance) * 0.20 +
                (1.0 - smoothness) * 0.15
            )

            anomalies = []
            if velocity_violations > 0:
                anomalies.append({
                    'type': 'velocity_violation',
                    'severity': 'HIGH',
                    'count': velocity_violations,
                })
            if accel_violations > 0:
                anomalies.append({
                    'type': 'acceleration_violation',
                    'severity': 'MEDIUM',
                    'count': accel_violations,
                })
            if direction_changes > len(total_velocity) * 0.3:
                anomalies.append({
                    'type': 'excessive_direction_changes',
                    'severity': 'MEDIUM',
                    'count': direction_changes,
                })

            return {
                'score': float(np.clip(score, 0, 1)),
                'velocity_compliance': float(velocity_compliance),
                'acceleration_compliance': float(accel_compliance),
                'direction_compliance': float(direction_compliance),
                'jerk_compliance': float(jerk_compliance),
                'smoothness': float(smoothness),
                'mean_angular_velocity': float(np.mean(total_velocity)),
                'max_angular_velocity': float(np.max(total_velocity)),
                'velocity_violations': velocity_violations,
                'acceleration_violations': accel_violations,
                'direction_changes': direction_changes,
                'anomalies': anomalies,
            }
        except Exception as e:
            logger.error(f"Head inertia verification failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _compute_smoothness(self, yaw: np.ndarray, pitch: np.ndarray,
                              roll: np.ndarray) -> float:
        """포즈 궤적 부드러움 측정"""
        try:
            smoothness_scores = []
            for series in [yaw, pitch, roll]:
                if len(series) < 3 or np.std(series) < 0.01:
                    continue
                # 2차 미분 크기
                second_diff = np.diff(series, n=2)
                jerk = float(np.mean(np.abs(second_diff)))
                range_val = float(np.ptp(series)) + 1e-8
                normalized = jerk / range_val
                smoothness = 1.0 / (1.0 + normalized * 10)
                smoothness_scores.append(smoothness)

            return float(np.mean(smoothness_scores)) if smoothness_scores else 0.5
        except Exception:
            return 0.5


# ─── 포즈-표정 상관관계 분석기 ─────────────────────────────────────

class PoseExpressionCorrelator:
    """
    머리 움직임과 표정 변화의 상관성 분석

    자연스러운 의사소통에서는 머리 움직임(nodding, shaking)과
    표정 변화가 상관관계를 보이지만,
    합성 비디오에서는 이 상관성이 약하거나 비자연적
    """

    def analyze_correlation(self, pose_sequence: List[Dict[str, float]],
                              frames: List[np.ndarray]) -> Dict[str, Any]:
        """포즈-표정 상관관계 분석"""
        if len(pose_sequence) < 4 or not CV2_AVAILABLE:
            return {'score': 0.5, 'error': 'insufficient data'}

        try:
            # 포즈 변화량 시계열
            pose_changes = []
            for i in range(1, len(pose_sequence)):
                dy = abs(pose_sequence[i]['yaw'] - pose_sequence[i - 1]['yaw'])
                dp = abs(pose_sequence[i]['pitch'] - pose_sequence[i - 1]['pitch'])
                dr = abs(pose_sequence[i]['roll'] - pose_sequence[i - 1]['roll'])
                pose_changes.append(dy + dp + dr)

            # 표정 변화량 시계열 (프레임 차이 기반 프록시)
            expression_changes = []
            for i in range(1, min(len(frames), len(pose_sequence))):
                prev = cv2.resize(frames[i - 1], (64, 64)).astype(np.float32) / 255.0
                curr = cv2.resize(frames[i], (64, 64)).astype(np.float32) / 255.0

                # 얼굴 중앙 영역 변화 (표정 프록시)
                h, w = prev.shape[:2]
                center_prev = prev[h // 4:3 * h // 4, w // 4:3 * w // 4]
                center_curr = curr[h // 4:3 * h // 4, w // 4:3 * w // 4]
                diff = float(np.mean(np.abs(center_curr - center_prev)))
                expression_changes.append(diff)

            # 시계열 길이 맞추기
            min_len = min(len(pose_changes), len(expression_changes))
            if min_len < 3:
                return {'score': 0.5, 'error': 'insufficient paired data'}

            pose_arr = np.array(pose_changes[:min_len])
            expr_arr = np.array(expression_changes[:min_len])

            # 1. 피어슨 상관계수
            if np.std(pose_arr) > 1e-6 and np.std(expr_arr) > 1e-6:
                correlation = float(np.corrcoef(pose_arr, expr_arr)[0, 1])
                if np.isnan(correlation):
                    correlation = 0.0
            else:
                correlation = 0.0

            # 자연스러운 영상: 양의 상관관계 (0.3~0.8)
            # 합성 영상: 낮은 상관관계 or 비자연적 높은 상관관계
            if 0.2 <= correlation <= 0.9:
                correlation_naturalness = 1.0
            elif correlation < 0.2:
                correlation_naturalness = correlation / 0.2
            else:
                correlation_naturalness = 1.0 - (correlation - 0.9) * 5

            # 2. 시간 지연 상관관계 (표정은 포즈보다 약간 뒤따름)
            lag_correlation = self._compute_lag_correlation(pose_arr, expr_arr)

            # 3. 상호 정보량
            mutual_info = self._compute_mutual_information(pose_arr, expr_arr)

            # 종합 점수
            score = (
                (1.0 - correlation_naturalness) * 0.40 +
                (1.0 - lag_correlation) * 0.30 +
                (1.0 - mutual_info) * 0.30
            )

            return {
                'score': float(np.clip(score, 0, 1)),
                'correlation': float(correlation),
                'correlation_naturalness': float(correlation_naturalness),
                'lag_correlation': float(lag_correlation),
                'mutual_information': float(mutual_info),
            }
        except Exception as e:
            logger.error(f"Pose-expression correlation analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _compute_lag_correlation(self, pose_arr: np.ndarray,
                                   expr_arr: np.ndarray,
                                   max_lag: int = 3) -> float:
        """시간 지연 상관관계 분석"""
        try:
            best_corr = 0.0
            for lag in range(0, min(max_lag + 1, len(pose_arr) - 2)):
                if lag == 0:
                    p, e = pose_arr, expr_arr
                else:
                    p = pose_arr[:-lag]
                    e = expr_arr[lag:]

                if len(p) < 3 or np.std(p) < 1e-6 or np.std(e) < 1e-6:
                    continue

                corr = float(np.corrcoef(p, e)[0, 1])
                if not np.isnan(corr):
                    best_corr = max(best_corr, abs(corr))

            return float(best_corr)
        except Exception:
            return 0.0

    def _compute_mutual_information(self, x: np.ndarray, y: np.ndarray,
                                      bins: int = 10) -> float:
        """상호 정보량 계산"""
        try:
            hist_2d, _, _ = np.histogram2d(x, y, bins=bins, density=True)
            hist_x = np.sum(hist_2d, axis=1)
            hist_y = np.sum(hist_2d, axis=0)

            mi = 0.0
            for i in range(bins):
                for j in range(bins):
                    if hist_2d[i, j] > 1e-10 and hist_x[i] > 1e-10 and hist_y[j] > 1e-10:
                        mi += hist_2d[i, j] * np.log2(
                            hist_2d[i, j] / (hist_x[i] * hist_y[j] + 1e-10)
                        )

            # 정규화 (0~1)
            max_mi = np.log2(bins)
            return float(np.clip(mi / (max_mi + 1e-10), 0, 1))
        except Exception:
            return 0.0


# ─── 메인 인터페이스 ───────────────────────────────────────────────

class HeadPoseDynamicsAnalyzer:
    """
    머리 자세 동역학 종합 분석기 (메인 인터페이스)

    3D 포즈 추정 + 물리적 관성 검증 + 포즈-표정 상관관계 결합
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.pose_estimator = HeadPoseEstimator(device=self.device)
        self.inertia_verifier = HeadInertiaVerifier()
        self.pose_expression = PoseExpressionCorrelator()

        logger.info(f"HeadPoseDynamicsAnalyzer initialized (device={self.device})")

    async def analyze_frame(self, frame: np.ndarray) -> HeadPoseDynamicsResult:
        """단일 프레임 분석 (포즈 추정만)"""
        start = time.time()
        result = HeadPoseDynamicsResult()

        pose = self.pose_estimator.estimate_pose(frame)
        if pose is not None:
            result.yaw_range = abs(pose['yaw'])
            result.pitch_range = abs(pose['pitch'])
            result.roll_range = abs(pose['roll'])
            result.pose_timeline = [pose]
            result.confidence = 0.2  # 단일 프레임 낮은 신뢰도
        else:
            result.confidence = 0.0

        result.processing_time_ms = (time.time() - start) * 1000
        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16,
                      fps: float = 25.0) -> Dict[str, Any]:
        """
        다중 프레임 머리 자세 동역학 종합 분석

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
                'detector': 'head_pose_dynamics_v3',
            }

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        loop = asyncio.get_event_loop()

        # 1. 포즈 시퀀스 추정
        pose_results = await loop.run_in_executor(
            None, self.pose_estimator.estimate_pose_sequence, sampled
        )

        # 유효한 포즈만 필터링
        valid_poses = [p for p in pose_results if p is not None]
        valid_frames = [
            sampled[i] for i, p in enumerate(pose_results) if p is not None
        ]

        if len(valid_poses) < 3:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'error': 'insufficient pose detections',
                'pose_detections': len(valid_poses),
                'detector': 'head_pose_dynamics_v3',
            }

        # 2. 물리적 관성 검증
        inertia_result = await loop.run_in_executor(
            None, self.inertia_verifier.verify_inertia, valid_poses, fps
        )

        # 3. 포즈-표정 상관관계
        correlation_result = await loop.run_in_executor(
            None, self.pose_expression.analyze_correlation, valid_poses, valid_frames
        )

        # 세부 점수
        smoothness_score = inertia_result.get('smoothness', 0.5)
        inertia_score = inertia_result.get('score', 0.5)
        correlation_score = correlation_result.get('score', 0.5)

        # 가중 합산
        weighted_score = (
            (1.0 - smoothness_score) * 0.30 +
            inertia_score * 0.40 +
            correlation_score * 0.30
        )

        confidence = abs(weighted_score - 0.5) * 2
        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        # 포즈 범위 계산
        yaws = [p['yaw'] for p in valid_poses]
        pitches = [p['pitch'] for p in valid_poses]
        rolls = [p['roll'] for p in valid_poses]

        # 이상 수집
        anomalies = inertia_result.get('anomalies', [])
        if correlation_score > 0.6:
            anomalies.append({
                'type': 'pose_expression_decorrelation',
                'severity': 'MEDIUM',
                'correlation': correlation_result.get('correlation', 0.0),
            })

        # 프레임별 점수
        per_frame_scores = []
        if len(valid_poses) > 1:
            for i in range(1, len(valid_poses)):
                dy = abs(valid_poses[i]['yaw'] - valid_poses[i - 1]['yaw'])
                dp = abs(valid_poses[i]['pitch'] - valid_poses[i - 1]['pitch'])
                dr = abs(valid_poses[i]['roll'] - valid_poses[i - 1]['roll'])
                total_change = dy + dp + dr
                # 급격한 변화 → 높은 점수
                frame_score = float(np.clip(total_change / 30.0, 0, 1))
                per_frame_scores.append(frame_score)

        processing_time = (time.time() - start) * 1000

        return {
            'score': float(np.clip(weighted_score, 0, 1)),
            'verdict': verdict,
            'confidence': float(confidence),
            'fake_probability': float(weighted_score),
            # 세부 점수
            'pose_smoothness_score': float(smoothness_score),
            'inertia_compliance_score': float(1.0 - inertia_score),
            'pose_expression_correlation': correlation_result.get('correlation', 0.0),
            # 6DoF 범위
            'yaw_range': float(np.ptp(yaws)),
            'pitch_range': float(np.ptp(pitches)),
            'roll_range': float(np.ptp(rolls)),
            'mean_angular_velocity': inertia_result.get('mean_angular_velocity', 0.0),
            # 물리 검증 세부
            'inertia_violations': inertia_result.get('velocity_violations', 0) +
                                  inertia_result.get('acceleration_violations', 0),
            'jerk_anomaly_ratio': 1.0 - inertia_result.get('jerk_compliance', 0.5),
            # 이상
            'anomalies': anomalies,
            'per_frame_scores': per_frame_scores,
            'pose_timeline': valid_poses,
            # 메타
            'pose_detections': len(valid_poses),
            'frames_analyzed': len(sampled),
            'processing_time_ms': float(processing_time),
            'detector': 'head_pose_dynamics_v3',
        }


async def create_head_pose_dynamics_analyzer(
    device: str = "auto",
) -> HeadPoseDynamicsAnalyzer:
    """머리 자세 동역학 분석기 팩토리 함수"""
    analyzer = HeadPoseDynamicsAnalyzer(device=device)
    logger.info(f"HeadPoseDynamicsAnalyzer created (device={analyzer.device})")
    return analyzer
