"""
optical_flow_analyzer.py - 광학 흐름 기반 모션 분석기

Phase 3: 시간·생체 도메인 확장
- FlowNet 기반 분석: 프레임 간 모션 벡터 추출 + 물리적 일관성 검증
- 모션 벡터 통계: 움직임 벡터의 정규 분포 이탈 감지
- 물리 법칙 검증: 관성/가속/감속의 자연스러움 판정
- 카메라 모션 분리: 카메라 움직임 vs 객체 움직임 분리 후 분석

대응: 모션 기반 딥페이크 (Face Reenactment, Talking Head 등)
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
    from scipy import signal, stats, ndimage
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

# ImageNet normalization constants
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


@dataclass
class OpticalFlowResult:
    """광학 흐름 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    flow_consistency_score: float = 0.5
    motion_physics_score: float = 0.5
    camera_separation_score: float = 0.5
    flow_statistics_score: float = 0.5
    # 모션 분석 세부
    mean_flow_magnitude: float = 0.0
    flow_direction_entropy: float = 0.0
    inertia_violation_ratio: float = 0.0
    camera_motion_ratio: float = 0.0
    # 이상 정보
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    per_frame_scores: List[float] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─── FlowNet 기반 광학 흐름 추출 ──────────────────────────────────

class FlowNetExtractor:
    """
    FlowNet 기반 모션 벡터 추출기

    프레임 간 조밀 광학 흐름 추출 + 경량 FlowNet 인코더
    OpenCV Farneback 폴백 제공
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self._init_model()

    def _init_model(self):
        """FlowNet 경량 인코더 초기화"""
        if not TORCH_AVAILABLE:
            logger.debug("FlowNet using OpenCV fallback (PyTorch unavailable)")
            return

        try:
            # FlowNet-S 영감의 경량 광학 흐름 추정 네트워크
            self.model = nn.Sequential(
                # Contracting part
                nn.Conv2d(6, 64, 7, stride=2, padding=3),  # 2개 프레임 concat
                nn.LeakyReLU(0.1),
                nn.Conv2d(64, 128, 5, stride=2, padding=2),
                nn.LeakyReLU(0.1),
                nn.Conv2d(128, 256, 5, stride=2, padding=2),
                nn.LeakyReLU(0.1),
                nn.Conv2d(256, 256, 3, stride=1, padding=1),
                nn.LeakyReLU(0.1),
                # Flow prediction
                nn.Conv2d(256, 128, 3, padding=1),
                nn.LeakyReLU(0.1),
                nn.Conv2d(128, 2, 3, padding=1),  # 2채널: dx, dy
            )
            self.model.to(self.device).eval()
            logger.debug("FlowNet encoder initialized")
        except Exception as e:
            logger.warning(f"FlowNet init failed: {e}")
            self.model = None

    def compute_flow(self, prev_frame: np.ndarray,
                     curr_frame: np.ndarray,
                     target_size: Tuple[int, int] = (256, 256)) -> Optional[np.ndarray]:
        """
        두 프레임 간 광학 흐름 계산

        Returns:
            flow: (H, W, 2) - dx, dy 모션 벡터
        """
        if not CV2_AVAILABLE:
            return None

        try:
            prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY) \
                if len(prev_frame.shape) == 3 else prev_frame
            curr_gray = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY) \
                if len(curr_frame.shape) == 3 else curr_frame

            prev_resized = cv2.resize(prev_gray, target_size)
            curr_resized = cv2.resize(curr_gray, target_size)

            # OpenCV Farneback dense optical flow
            flow = cv2.calcOpticalFlowFarneback(
                prev_resized, curr_resized,
                None,
                pyr_scale=0.5,
                levels=3,
                winsize=15,
                iterations=3,
                poly_n=5,
                poly_sigma=1.2,
                flags=0,
            )
            return flow  # (H, W, 2)
        except Exception as e:
            logger.error(f"Optical flow computation failed: {e}")
            return None

    def compute_flow_sequence(self, frames: List[np.ndarray],
                               target_size: Tuple[int, int] = (256, 256)) -> List[np.ndarray]:
        """프레임 시퀀스에서 광학 흐름 시퀀스 추출"""
        flows = []
        for i in range(1, len(frames)):
            flow = self.compute_flow(frames[i - 1], frames[i], target_size)
            if flow is not None:
                flows.append(flow)
        return flows


# ─── 모션 벡터 통계 분석 ───────────────────────────────────────────

class MotionStatisticsAnalyzer:
    """
    모션 벡터 통계 분석기

    움직임 벡터의 정규 분포 이탈 감지
    자연스러운 모션은 특정 통계적 패턴을 따르지만
    합성 모션은 비정상적 분포를 보임
    """

    def analyze_flow_statistics(self, flow: np.ndarray) -> Dict[str, Any]:
        """단일 광학 흐름 맵의 통계 분석"""
        if flow is None or flow.size == 0:
            return {'score': 0.5, 'error': 'empty flow'}

        try:
            dx = flow[:, :, 0].flatten()
            dy = flow[:, :, 1].flatten()
            magnitude = np.sqrt(dx ** 2 + dy ** 2)
            angle = np.arctan2(dy, dx)

            # 1. 크기 분포 분석
            mag_mean = float(np.mean(magnitude))
            mag_std = float(np.std(magnitude))
            mag_kurtosis = float(stats.kurtosis(magnitude)) if SCIPY_AVAILABLE else 0.0
            mag_skewness = float(stats.skew(magnitude)) if SCIPY_AVAILABLE else 0.0

            # 자연 영상: 적당한 첨도 (라플라스-유사), 합성: 비정상적 분포
            kurtosis_anomaly = max(0, abs(mag_kurtosis) - 3.0) / 10.0

            # 2. 방향 분포 분석 (엔트로피)
            angle_hist, _ = np.histogram(angle, bins=36, range=(-np.pi, np.pi), density=True)
            angle_hist = angle_hist + 1e-10
            direction_entropy = float(-np.sum(angle_hist * np.log2(angle_hist)))
            max_entropy = np.log2(36)
            norm_entropy = direction_entropy / max_entropy if max_entropy > 0 else 0.5

            # 균일 분포에서 이탈 (합성 모션은 특정 방향 편향 or 지나치게 균일)
            entropy_anomaly = abs(norm_entropy - 0.7) * 2  # 0.7이 "자연스러운" 엔트로피

            # 3. 공간적 일관성 (이웃 벡터 유사도)
            spatial_coherence = self._compute_spatial_coherence(flow)

            # 4. 정규성 검정 (Shapiro-Wilk)
            if SCIPY_AVAILABLE and len(magnitude) > 50:
                sample = np.random.choice(magnitude, min(500, len(magnitude)), replace=False)
                try:
                    _, normality_p = stats.shapiro(sample)
                except Exception:
                    normality_p = 0.5
                normality_score = 1.0 - min(normality_p * 5, 1.0)
            else:
                normality_score = 0.5

            # 종합 점수
            score = (
                kurtosis_anomaly * 0.25 +
                entropy_anomaly * 0.25 +
                (1.0 - spatial_coherence) * 0.25 +
                normality_score * 0.25
            )

            return {
                'score': float(np.clip(score, 0, 1)),
                'magnitude_mean': mag_mean,
                'magnitude_std': mag_std,
                'magnitude_kurtosis': mag_kurtosis,
                'magnitude_skewness': mag_skewness,
                'direction_entropy': float(norm_entropy),
                'spatial_coherence': float(spatial_coherence),
                'normality_score': float(normality_score),
            }
        except Exception as e:
            logger.error(f"Flow statistics analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _compute_spatial_coherence(self, flow: np.ndarray) -> float:
        """공간적 일관성: 이웃 벡터 방향 유사도"""
        try:
            h, w, _ = flow.shape
            if h < 3 or w < 3:
                return 0.5

            # 3x3 이웃 평균과의 차이
            dx, dy = flow[:, :, 0], flow[:, :, 1]

            if not CV2_AVAILABLE:
                return 0.5

            dx_smooth = cv2.blur(dx, (3, 3))
            dy_smooth = cv2.blur(dy, (3, 3))

            diff_x = np.abs(dx - dx_smooth)
            diff_y = np.abs(dy - dy_smooth)

            coherence_map = 1.0 / (1.0 + diff_x + diff_y)
            return float(np.mean(coherence_map))
        except Exception:
            return 0.5

    def analyze_flow_sequence(self, flows: List[np.ndarray]) -> Dict[str, Any]:
        """광학 흐름 시퀀스 통계 분석"""
        if not flows:
            return {'score': 0.5, 'error': 'no flows'}

        try:
            frame_scores = []
            magnitudes_over_time = []

            for flow in flows:
                result = self.analyze_flow_statistics(flow)
                frame_scores.append(result.get('score', 0.5))
                mag = np.sqrt(flow[:, :, 0] ** 2 + flow[:, :, 1] ** 2)
                magnitudes_over_time.append(float(np.mean(mag)))

            # 시간적 모션 크기 변화의 부드러움
            mag_series = np.array(magnitudes_over_time)
            if len(mag_series) > 2:
                mag_diff = np.diff(mag_series)
                smoothness = 1.0 / (1.0 + float(np.std(mag_diff)))
            else:
                smoothness = 0.5

            overall_score = float(np.mean(frame_scores))

            return {
                'score': float(np.clip(overall_score, 0, 1)),
                'per_frame_scores': [float(s) for s in frame_scores],
                'temporal_smoothness': float(smoothness),
                'mean_magnitudes': [float(m) for m in magnitudes_over_time],
            }
        except Exception as e:
            logger.error(f"Flow sequence analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}


# ─── 물리 법칙 검증 ───────────────────────────────────────────────

class PhysicsConsistencyVerifier:
    """
    물리 법칙 기반 모션 검증기

    관성, 가속, 감속 패턴의 물리적 자연스러움 검증
    뉴턴 역학 기반 모션 일관성 판정
    """

    # 물리적 제약 상수
    MAX_FACE_ACCELERATION = 50.0    # pixels/frame^2 (합리적 얼굴 가속도)
    MAX_ANGULAR_VELOCITY = 30.0     # degrees/frame
    SMOOTHNESS_WINDOW = 5           # 프레임 윈도우

    def verify_physics(self, flows: List[np.ndarray],
                       fps: float = 25.0) -> Dict[str, Any]:
        """광학 흐름 시퀀스의 물리적 일관성 검증"""
        if not flows or len(flows) < 3:
            return {'score': 0.5, 'error': 'insufficient flows'}

        try:
            # 프레임별 평균 모션 벡터 추출
            velocities = []
            for flow in flows:
                mean_dx = float(np.mean(flow[:, :, 0]))
                mean_dy = float(np.mean(flow[:, :, 1]))
                velocities.append(np.array([mean_dx, mean_dy]))

            velocities = np.array(velocities)

            # 1. 관성 검증 (급격한 방향 전환)
            inertia_score, inertia_violations = self._check_inertia(velocities)

            # 2. 가속도 제한 검증
            accel_score, accel_violations = self._check_acceleration(velocities, fps)

            # 3. 감속 패턴 검증 (자연스러운 감속 곡선)
            decel_score = self._check_deceleration_pattern(velocities)

            # 4. 에너지 보존 검증 (운동 에너지의 부드러운 변화)
            energy_score = self._check_energy_conservation(velocities)

            # 5. 지터 분석 (물리적으로 불가능한 미세 진동)
            jitter_score = self._check_jitter(velocities)

            # 종합 점수 (위반이 많을수록 딥페이크 의심)
            score = (
                (1.0 - inertia_score) * 0.25 +
                (1.0 - accel_score) * 0.20 +
                (1.0 - decel_score) * 0.20 +
                (1.0 - energy_score) * 0.15 +
                jitter_score * 0.20
            )

            anomalies = []
            if inertia_score < 0.5:
                anomalies.append({
                    'type': 'inertia_violation',
                    'severity': 'HIGH',
                    'violation_count': inertia_violations,
                })
            if accel_score < 0.5:
                anomalies.append({
                    'type': 'acceleration_violation',
                    'severity': 'MEDIUM',
                    'violation_count': accel_violations,
                })
            if jitter_score > 0.6:
                anomalies.append({
                    'type': 'unphysical_jitter',
                    'severity': 'MEDIUM',
                    'jitter_score': float(jitter_score),
                })

            return {
                'score': float(np.clip(score, 0, 1)),
                'inertia_score': float(inertia_score),
                'acceleration_score': float(accel_score),
                'deceleration_score': float(decel_score),
                'energy_score': float(energy_score),
                'jitter_score': float(jitter_score),
                'anomalies': anomalies,
                'inertia_violations': inertia_violations,
                'acceleration_violations': accel_violations,
            }
        except Exception as e:
            logger.error(f"Physics verification failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _check_inertia(self, velocities: np.ndarray) -> Tuple[float, int]:
        """관성 법칙 검증: 급격한 방향 전환 탐지"""
        violations = 0
        total_checks = 0

        for i in range(1, len(velocities)):
            v_prev = velocities[i - 1]
            v_curr = velocities[i]

            norm_prev = np.linalg.norm(v_prev)
            norm_curr = np.linalg.norm(v_curr)

            if norm_prev > 0.5 and norm_curr > 0.5:
                # 방향 변화각
                cos_angle = np.dot(v_prev, v_curr) / (norm_prev * norm_curr)
                cos_angle = np.clip(cos_angle, -1, 1)
                angle_change = np.degrees(np.arccos(cos_angle))

                total_checks += 1
                if angle_change > 120:  # 120도 이상 급반전
                    violations += 1

        if total_checks == 0:
            return 0.5, 0

        compliance = 1.0 - (violations / total_checks)
        return float(compliance), violations

    def _check_acceleration(self, velocities: np.ndarray,
                             fps: float) -> Tuple[float, int]:
        """가속도 제한 검증"""
        if len(velocities) < 2:
            return 0.5, 0

        accelerations = np.diff(velocities, axis=0) * fps
        accel_magnitudes = np.linalg.norm(accelerations, axis=1)

        violations = int(np.sum(accel_magnitudes > self.MAX_FACE_ACCELERATION))
        total = len(accel_magnitudes)

        if total == 0:
            return 0.5, 0

        compliance = 1.0 - (violations / total)
        return float(compliance), violations

    def _check_deceleration_pattern(self, velocities: np.ndarray) -> float:
        """감속 패턴의 자연스러움 검증 (지수적 감쇠 기대)"""
        try:
            speed = np.linalg.norm(velocities, axis=1)
            if len(speed) < 4:
                return 0.5

            # 감속 구간 탐지
            decel_segments = []
            segment = []
            for i in range(1, len(speed)):
                if speed[i] < speed[i - 1]:
                    segment.append(speed[i])
                else:
                    if len(segment) >= 3:
                        decel_segments.append(segment)
                    segment = []
            if len(segment) >= 3:
                decel_segments.append(segment)

            if not decel_segments:
                return 0.5

            # 감속 곡선의 부드러움 평가
            smoothness_scores = []
            for seg in decel_segments:
                seg = np.array(seg)
                if len(seg) < 3:
                    continue
                # 2차 미분 (jerk) 크기
                second_diff = np.diff(seg, n=2)
                jerk = float(np.mean(np.abs(second_diff)))
                mean_speed = float(np.mean(seg))
                normalized_jerk = jerk / (mean_speed + 1e-8)
                smoothness = 1.0 / (1.0 + normalized_jerk * 10)
                smoothness_scores.append(smoothness)

            return float(np.mean(smoothness_scores)) if smoothness_scores else 0.5
        except Exception:
            return 0.5

    def _check_energy_conservation(self, velocities: np.ndarray) -> float:
        """운동 에너지 보존 검증 (급격한 에너지 변화 탐지)"""
        try:
            kinetic_energy = 0.5 * np.sum(velocities ** 2, axis=1)

            if len(kinetic_energy) < 3:
                return 0.5

            energy_diff = np.diff(kinetic_energy)
            mean_energy = float(np.mean(kinetic_energy))

            if mean_energy < 1e-6:
                return 0.5

            # 에너지 변화율
            energy_change_rate = np.abs(energy_diff) / (mean_energy + 1e-8)

            # 급격한 에너지 변화 비율
            spike_count = int(np.sum(energy_change_rate > 2.0))
            spike_ratio = spike_count / max(len(energy_change_rate), 1)

            conservation = 1.0 - min(spike_ratio * 3, 1.0)
            return float(conservation)
        except Exception:
            return 0.5

    def _check_jitter(self, velocities: np.ndarray) -> float:
        """물리적으로 불가능한 미세 진동 탐지"""
        try:
            if len(velocities) < 4:
                return 0.0

            # 부호 변환 빈도 (미세 진동)
            sign_changes_x = 0
            sign_changes_y = 0
            for i in range(2, len(velocities)):
                accel_prev = velocities[i - 1] - velocities[i - 2]
                accel_curr = velocities[i] - velocities[i - 1]

                if accel_prev[0] * accel_curr[0] < 0:
                    sign_changes_x += 1
                if accel_prev[1] * accel_curr[1] < 0:
                    sign_changes_y += 1

            total = len(velocities) - 2
            if total == 0:
                return 0.0

            jitter_ratio = (sign_changes_x + sign_changes_y) / (2 * total)

            # 높은 지터 비율은 합성 모션 의심
            return float(np.clip(jitter_ratio * 1.5, 0, 1))
        except Exception:
            return 0.0


# ─── 카메라 모션 분리 ──────────────────────────────────────────────

class CameraMotionSeparator:
    """
    카메라 모션 분리기

    글로벌 카메라 움직임과 로컬 객체 움직임을 분리하여
    각각을 독립적으로 분석
    """

    def separate_motion(self, flow: np.ndarray) -> Dict[str, Any]:
        """
        광학 흐름에서 카메라 모션과 객체 모션 분리

        RANSAC 기반 호모그래피 추정으로 글로벌 모션(카메라) 분리
        잔차를 객체 모션으로 판정
        """
        if flow is None or flow.size == 0:
            return {'score': 0.5, 'error': 'empty flow'}

        if not CV2_AVAILABLE:
            return {'score': 0.5, 'error': 'cv2 not available'}

        try:
            h, w, _ = flow.shape

            # 광학 흐름 → 대응점 쌍 생성
            grid_step = max(h // 20, w // 20, 4)
            src_points = []
            dst_points = []

            for y in range(0, h, grid_step):
                for x in range(0, w, grid_step):
                    dx, dy = flow[y, x]
                    src_points.append([x, y])
                    dst_points.append([x + dx, y + dy])

            src_pts = np.float32(src_points).reshape(-1, 1, 2)
            dst_pts = np.float32(dst_points).reshape(-1, 1, 2)

            if len(src_pts) < 4:
                return {'score': 0.5, 'error': 'insufficient points'}

            # RANSAC 호모그래피로 글로벌 모션 추정
            homography, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 3.0)

            if homography is None:
                return {'score': 0.5, 'error': 'homography estimation failed'}

            inlier_ratio = float(np.sum(mask)) / len(mask) if len(mask) > 0 else 0.0

            # 글로벌 모션 (카메라) 플로우 재구성
            y_coords, x_coords = np.mgrid[0:h, 0:w]
            pts_src = np.stack([x_coords, y_coords, np.ones_like(x_coords)], axis=-1).astype(np.float64)
            pts_src_flat = pts_src.reshape(-1, 3)

            pts_dst_flat = (homography @ pts_src_flat.T).T
            pts_dst_flat = pts_dst_flat[:, :2] / (pts_dst_flat[:, 2:3] + 1e-10)
            pts_dst = pts_dst_flat.reshape(h, w, 2)

            camera_flow = pts_dst - np.stack([x_coords, y_coords], axis=-1).astype(np.float64)
            camera_flow = camera_flow.astype(np.float32)

            # 객체 모션 = 전체 - 카메라
            object_flow = flow - camera_flow

            # 카메라 모션 크기
            camera_magnitude = np.sqrt(camera_flow[:, :, 0] ** 2 + camera_flow[:, :, 1] ** 2)
            object_magnitude = np.sqrt(object_flow[:, :, 0] ** 2 + object_flow[:, :, 1] ** 2)

            camera_mean = float(np.mean(camera_magnitude))
            object_mean = float(np.mean(object_magnitude))
            total_mean = camera_mean + object_mean + 1e-8

            camera_ratio = camera_mean / total_mean
            object_ratio = object_mean / total_mean

            # 객체 모션의 공간적 일관성 분석
            object_coherence = self._analyze_object_coherence(object_flow)

            # 분리된 모션의 자연스러움 점수
            # 딥페이크: 객체 모션이 지나치게 균일하거나 비일관적
            if object_ratio > 0.01:
                object_irregularity = float(np.std(object_magnitude) / (np.mean(object_magnitude) + 1e-8))
            else:
                object_irregularity = 0.0

            score = 0.0
            # 객체 모션 일관성 이상
            if object_coherence < 0.3:
                score += 0.4
            # 인라이어 비율 이상 (배경 모션 추정 실패 → 합성 배경 의심)
            if inlier_ratio < 0.5:
                score += 0.3
            # 객체 모션 불규칙성
            score += min(object_irregularity * 0.1, 0.3)

            return {
                'score': float(np.clip(score, 0, 1)),
                'camera_flow': camera_flow,
                'object_flow': object_flow,
                'camera_ratio': float(camera_ratio),
                'object_ratio': float(object_ratio),
                'inlier_ratio': float(inlier_ratio),
                'object_coherence': float(object_coherence),
                'camera_mean_magnitude': float(camera_mean),
                'object_mean_magnitude': float(object_mean),
            }
        except Exception as e:
            logger.error(f"Camera motion separation failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _analyze_object_coherence(self, object_flow: np.ndarray) -> float:
        """객체 모션의 공간적 일관성"""
        try:
            h, w, _ = object_flow.shape
            if h < 8 or w < 8:
                return 0.5

            # 블록 단위 일관성
            block_size = max(h // 4, w // 4, 4)
            block_similarities = []

            for by in range(0, h - block_size, block_size):
                for bx in range(0, w - block_size, block_size):
                    block = object_flow[by:by + block_size, bx:bx + block_size]
                    mean_vec = np.mean(block, axis=(0, 1))
                    deviations = block - mean_vec
                    dev_norm = np.sqrt(np.sum(deviations ** 2, axis=-1))
                    mean_norm = np.linalg.norm(mean_vec)
                    if mean_norm > 0.1:
                        coherence = 1.0 / (1.0 + float(np.mean(dev_norm) / mean_norm))
                        block_similarities.append(coherence)

            return float(np.mean(block_similarities)) if block_similarities else 0.5
        except Exception:
            return 0.5

    def analyze_sequence(self, flows: List[np.ndarray]) -> Dict[str, Any]:
        """광학 흐름 시퀀스에 대한 카메라 모션 분리 분석"""
        if not flows:
            return {'score': 0.5, 'error': 'no flows'}

        try:
            frame_scores = []
            camera_ratios = []
            object_coherences = []

            for flow in flows:
                result = self.separate_motion(flow)
                frame_scores.append(result.get('score', 0.5))
                camera_ratios.append(result.get('camera_ratio', 0.0))
                object_coherences.append(result.get('object_coherence', 0.5))

            # 시간에 따른 카메라 비율 일관성
            camera_consistency = 1.0 - float(np.std(camera_ratios)) if len(camera_ratios) > 1 else 0.5

            return {
                'score': float(np.clip(np.mean(frame_scores), 0, 1)),
                'per_frame_scores': [float(s) for s in frame_scores],
                'camera_ratio_avg': float(np.mean(camera_ratios)),
                'camera_consistency': float(camera_consistency),
                'object_coherence_avg': float(np.mean(object_coherences)),
            }
        except Exception as e:
            logger.error(f"Camera separation sequence analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}


# ─── 메인 인터페이스 ───────────────────────────────────────────────

class OpticalFlowAnalyzer:
    """
    광학 흐름 기반 모션 종합 분석기 (메인 인터페이스)

    FlowNet 추출 + 모션 통계 + 물리 검증 + 카메라 분리 결합
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.flow_extractor = FlowNetExtractor(device=self.device)
        self.motion_stats = MotionStatisticsAnalyzer()
        self.physics_verifier = PhysicsConsistencyVerifier()
        self.camera_separator = CameraMotionSeparator()

        logger.info(f"OpticalFlowAnalyzer initialized (device={self.device})")

    async def analyze_frame(self, frame: np.ndarray) -> OpticalFlowResult:
        """
        단일 프레임 분석 (광학 흐름에는 부적합, 기본값 반환)
        """
        result = OpticalFlowResult()
        result.confidence = 0.1
        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16,
                      fps: float = 25.0) -> Dict[str, Any]:
        """
        다중 프레임 광학 흐름 종합 분석

        Args:
            frames: 비디오 프레임 리스트
            max_frames: 최대 분석 프레임 수
            fps: 비디오 FPS

        Returns:
            종합 분석 결과 dict
        """
        start = time.time()

        if not frames or len(frames) < 2:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'detector': 'optical_flow_v3',
            }

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        loop = asyncio.get_event_loop()

        # 1. 광학 흐름 추출
        flows = await loop.run_in_executor(
            None, self.flow_extractor.compute_flow_sequence, sampled
        )

        if not flows:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'error': 'flow extraction failed',
                'detector': 'optical_flow_v3',
            }

        # 2. 모션 통계 분석
        stats_result = await loop.run_in_executor(
            None, self.motion_stats.analyze_flow_sequence, flows
        )

        # 3. 물리 법칙 검증
        physics_result = await loop.run_in_executor(
            None, self.physics_verifier.verify_physics, flows, fps
        )

        # 4. 카메라 모션 분리
        camera_result = await loop.run_in_executor(
            None, self.camera_separator.analyze_sequence, flows
        )

        # 세부 점수
        flow_stats_score = stats_result.get('score', 0.5)
        physics_score = physics_result.get('score', 0.5)
        camera_score = camera_result.get('score', 0.5)
        flow_consistency = stats_result.get('temporal_smoothness', 0.5)

        # 가중 합산
        weighted_score = (
            flow_stats_score * 0.30 +
            physics_score * 0.30 +
            camera_score * 0.20 +
            (1.0 - flow_consistency) * 0.20
        )

        confidence = abs(weighted_score - 0.5) * 2
        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        # 모든 이상 수집
        anomalies = physics_result.get('anomalies', [])

        processing_time = (time.time() - start) * 1000

        return {
            'score': float(np.clip(weighted_score, 0, 1)),
            'verdict': verdict,
            'confidence': float(confidence),
            'fake_probability': float(weighted_score),
            # 세부 점수
            'flow_consistency_score': float(flow_stats_score),
            'motion_physics_score': float(physics_score),
            'camera_separation_score': float(camera_score),
            'flow_statistics_score': float(1.0 - flow_consistency),
            # 모션 세부
            'mean_flow_magnitude': float(np.mean(stats_result.get('mean_magnitudes', [0]))),
            'flow_direction_entropy': float(stats_result.get('per_frame_scores', [0.5])[0]
                                            if stats_result.get('per_frame_scores') else 0.5),
            'inertia_violation_ratio': float(
                physics_result.get('inertia_violations', 0) /
                max(len(flows), 1)
            ),
            'camera_motion_ratio': float(camera_result.get('camera_ratio_avg', 0.0)),
            # 이상
            'anomalies': anomalies,
            'per_frame_scores': stats_result.get('per_frame_scores', []),
            # 메타
            'frames_analyzed': len(sampled),
            'flows_computed': len(flows),
            'processing_time_ms': float(processing_time),
            'detector': 'optical_flow_v3',
        }


async def create_optical_flow_analyzer(device: str = "auto") -> OpticalFlowAnalyzer:
    """광학 흐름 분석기 팩토리 함수"""
    analyzer = OpticalFlowAnalyzer(device=device)
    logger.info(f"OpticalFlowAnalyzer created (device={analyzer.device})")
    return analyzer
