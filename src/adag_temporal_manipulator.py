"""
TruthLens ADAG - TemporalConsistencyManipulator Module
======================================================

비디오의 프레임 간 시간적 일관성을 조작하여
TruthLens의 Temporal Agent 탐지를 우회합니다.

연구 목적: Red Team 테스트를 통한 시간적 일관성 분석 강화
주의: 본 모듈은 내부 테스트 용도로만 사용됩니다.

Dependencies:
    pip install numpy opencv-python scipy

Author: TruthLens ADAG Team
Version: 1.0.0
Date: 2026-01-28
"""

import numpy as np
import cv2
from scipy import ndimage
from scipy.ndimage import gaussian_filter
from dataclasses import dataclass
from typing import List, Tuple, Optional
from enum import Enum


class ManipulationStrategy(Enum):
    """시간적 일관성 조작 전략"""
    MICRO_MOTION = "micro_motion"
    MOTION_BLUR = "motion_blur"
    LIGHTING_SYNC = "lighting_sync"
    EDGE_COHERENCE = "edge_coherence"
    COMBINED = "combined"


@dataclass
class TemporalConfig:
    """시간적 일관성 조작 설정"""
    # 마이크로 모션 파라미터
    micro_motion_amplitude: float = 0.3      # 미세 움직임 진폭 (픽셀, 0.1-0.5)
    micro_motion_frequency: float = 2.0      # 움직임 주파수 (Hz)

    # 모션 블러 파라미터
    motion_blur_kernel_range: Tuple[int, int] = (3, 7)  # 블러 커널 범위
    motion_blur_probability: float = 0.3     # 프레임별 모션 블러 적용 확률

    # 조명 반응 동기화 파라미터
    lighting_response_strength: float = 0.02  # 조명 변화 반응 강도
    lighting_smoothing_sigma: float = 3.0     # 시간적 조명 변화 평활화

    # 경계 일관성 파라미터
    edge_blend_radius: int = 5               # 경계 블렌딩 반경 (픽셀)
    edge_smoothing_sigma: float = 1.5        # 경계 평활화 시그마

    # 일반 파라미터
    fps: float = 30.0
    intensity: float = 0.5                    # 전체 강도 (0.0-1.0)
    strategy: ManipulationStrategy = ManipulationStrategy.COMBINED


class MicroMotionInjector:
    """
    프레임 간 미세 움직임 주입기

    Deepfake는 프레임 간 비정상적으로 일정한 위치를 보이는 반면,
    실제 영상은 미세한 떨림(micro-tremor)이 존재합니다.
    """

    def __init__(self, config: TemporalConfig):
        self.config = config

    def inject(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        프레임 시퀀스에 미세 움직임 주입

        Args:
            frames: 입력 프레임 리스트 (BGR)

        Returns:
            미세 움직임이 주입된 프레임 리스트
        """
        num_frames = len(frames)
        if num_frames == 0:
            return frames

        output = []
        duration = num_frames / self.config.fps
        t = np.linspace(0, duration, num_frames)

        # 자연스러운 떨림 궤적 생성
        dx, dy = self._generate_tremor_trajectory(t)

        for i, frame in enumerate(frames):
            shifted = self._subpixel_shift(frame, dx[i], dy[i])
            output.append(shifted)

        return output

    def _generate_tremor_trajectory(self, t: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        자연스러운 미세 떨림 궤적 생성

        실제 카메라/사람의 미세 떨림은 여러 주파수 성분이 혼합됨
        """
        amplitude = self.config.micro_motion_amplitude
        freq = self.config.micro_motion_frequency

        # 여러 주파수 성분 조합 (자연스러운 떨림)
        dx = (amplitude * 0.5 * np.sin(2 * np.pi * freq * t + np.random.uniform(0, 2*np.pi)) +
              amplitude * 0.3 * np.sin(2 * np.pi * freq * 2.7 * t + np.random.uniform(0, 2*np.pi)) +
              amplitude * 0.2 * np.sin(2 * np.pi * freq * 0.3 * t + np.random.uniform(0, 2*np.pi)))

        dy = (amplitude * 0.5 * np.sin(2 * np.pi * freq * 1.1 * t + np.random.uniform(0, 2*np.pi)) +
              amplitude * 0.3 * np.sin(2 * np.pi * freq * 3.1 * t + np.random.uniform(0, 2*np.pi)) +
              amplitude * 0.2 * np.sin(2 * np.pi * freq * 0.5 * t + np.random.uniform(0, 2*np.pi)))

        # 랜덤 노이즈 추가
        noise_x = gaussian_filter(np.random.normal(0, amplitude * 0.1, len(t)), sigma=2)
        noise_y = gaussian_filter(np.random.normal(0, amplitude * 0.1, len(t)), sigma=2)

        return dx + noise_x, dy + noise_y

    def _subpixel_shift(self, frame: np.ndarray, dx: float, dy: float) -> np.ndarray:
        """서브픽셀 정밀도의 프레임 이동"""
        h, w = frame.shape[:2]
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        return cv2.warpAffine(
            frame, M, (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101
        )


class NaturalMotionBlurSimulator:
    """
    물리적으로 정확한 모션 블러 시뮬레이션

    Deepfake는 모션 블러가 없거나 인위적인 반면,
    실제 영상은 카메라 셔터 동안의 물리적 움직임에 의한 자연스러운 블러를 가짐
    """

    def __init__(self, config: TemporalConfig):
        self.config = config

    def apply(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        프레임 시퀀스에 자연스러운 모션 블러 적용

        Args:
            frames: 입력 프레임 리스트

        Returns:
            모션 블러가 적용된 프레임 리스트
        """
        if len(frames) < 3:
            return frames

        output = [frames[0].copy()]

        for i in range(1, len(frames) - 1):
            # 프레임 간 움직임 벡터 추정
            motion = self._estimate_motion(frames[i-1], frames[i])
            motion_magnitude = np.sqrt(motion[0]**2 + motion[1]**2)

            # 움직임이 클 때만 블러 적용
            if motion_magnitude > 1.0 and np.random.random() < self.config.motion_blur_probability:
                kernel = self._create_motion_blur_kernel(motion)
                blurred = cv2.filter2D(frames[i], -1, kernel)

                # 원본과 블렌딩 (자연스러움 유지)
                blend = min(0.5, motion_magnitude / 20.0) * self.config.intensity
                result = cv2.addWeighted(frames[i], 1 - blend, blurred, blend, 0)
                output.append(result)
            else:
                output.append(frames[i].copy())

        output.append(frames[-1].copy())
        return output

    def _estimate_motion(self, prev: np.ndarray, curr: np.ndarray) -> Tuple[float, float]:
        """프레임 간 전체 모션 벡터 추정 (광학 흐름 기반)"""
        prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
        curr_gray = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)

        # Farneback 광학 흐름
        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, curr_gray, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0
        )

        mean_dx = float(np.mean(flow[..., 0]))
        mean_dy = float(np.mean(flow[..., 1]))

        return (mean_dx, mean_dy)

    def _create_motion_blur_kernel(self, motion: Tuple[float, float]) -> np.ndarray:
        """모션 방향과 크기에 따른 블러 커널 생성"""
        dx, dy = motion
        magnitude = np.sqrt(dx**2 + dy**2)

        # 커널 크기 결정
        kmin, kmax = self.config.motion_blur_kernel_range
        kernel_size = int(np.clip(magnitude, kmin, kmax))
        if kernel_size % 2 == 0:
            kernel_size += 1

        # 방향에 따른 모션 블러 커널
        kernel = np.zeros((kernel_size, kernel_size), dtype=np.float32)
        angle = np.arctan2(dy, dx)

        center = kernel_size // 2
        for i in range(kernel_size):
            x = int(center + (i - center) * np.cos(angle))
            y = int(center + (i - center) * np.sin(angle))
            if 0 <= x < kernel_size and 0 <= y < kernel_size:
                kernel[y, x] = 1.0

        kernel /= kernel.sum() if kernel.sum() > 0 else 1.0
        return kernel


class LightingResponseSynchronizer:
    """
    프레임 간 조명 반응 동기화

    Deepfake는 조명 변화에 대한 얼굴 반응이 지연되거나 불일치하는 반면,
    실제 영상은 즉각적이고 일관된 조명 반응을 보임
    """

    def __init__(self, config: TemporalConfig):
        self.config = config

    def synchronize(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        프레임 간 조명 반응을 동기화

        Args:
            frames: 입력 프레임 리스트

        Returns:
            조명 반응이 동기화된 프레임 리스트
        """
        if len(frames) < 3:
            return frames

        # 프레임별 전역 밝기 추출
        brightness = self._extract_brightness_curve(frames)

        # 밝기 변화 평활화 (자연스러운 전이)
        smoothed = gaussian_filter(brightness, sigma=self.config.lighting_smoothing_sigma)

        # 밝기 차이 보정
        output = []
        for i, frame in enumerate(frames):
            correction = (smoothed[i] - brightness[i]) * self.config.lighting_response_strength
            corrected = frame.astype(np.float32) + correction
            output.append(np.clip(corrected, 0, 255).astype(np.uint8))

        return output

    def _extract_brightness_curve(self, frames: List[np.ndarray]) -> np.ndarray:
        """프레임 시퀀스의 밝기 곡선 추출"""
        brightness = []
        for frame in frames:
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
            brightness.append(float(np.mean(lab[:, :, 0])))
        return np.array(brightness)


class EdgeCoherenceEnhancer:
    """
    얼굴 경계 일관성 강화

    Deepfake의 얼굴 경계에서 발생하는 미세한 불연속성을
    자연스러운 전이로 처리
    """

    def __init__(self, config: TemporalConfig):
        self.config = config
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )

    def enhance(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        프레임 시퀀스의 얼굴 경계 일관성 강화

        Args:
            frames: 입력 프레임 리스트

        Returns:
            경계가 강화된 프레임 리스트
        """
        output = []
        prev_face_rect = None

        for frame in frames:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

            if len(faces) > 0:
                x, y, w, h = faces[0]
                face_rect = (x, y, w, h)

                # 경계 영역 평활화
                result = self._smooth_face_boundary(frame, face_rect)

                # 이전 프레임과의 경계 일관성
                if prev_face_rect is not None:
                    result = self._temporal_boundary_blend(result, face_rect, prev_face_rect)

                prev_face_rect = face_rect
                output.append(result)
            else:
                output.append(frame.copy())

        return output

    def _smooth_face_boundary(self, frame: np.ndarray, rect: Tuple[int, int, int, int]) -> np.ndarray:
        """얼굴 경계 영역 평활화"""
        x, y, w, h = rect
        result = frame.copy()
        radius = self.config.edge_blend_radius

        # 경계 마스크 생성 (얼굴 영역 주변)
        h_f, w_f = frame.shape[:2]
        mask = np.zeros((h_f, w_f), dtype=np.float32)
        cv2.rectangle(mask, (x, y), (x+w, y+h), 1.0, thickness=radius*2)

        # 가우시안 블러로 경계 부드럽게
        mask = gaussian_filter(mask, sigma=self.config.edge_smoothing_sigma)
        mask = np.clip(mask, 0, 1)

        # 블러 적용
        blurred = cv2.GaussianBlur(frame, (radius*2+1, radius*2+1), 0)
        mask_3d = mask[:, :, np.newaxis]
        result = (frame.astype(float) * (1 - mask_3d * 0.3 * self.config.intensity) +
                  blurred.astype(float) * mask_3d * 0.3 * self.config.intensity)

        return np.clip(result, 0, 255).astype(np.uint8)

    def _temporal_boundary_blend(
        self,
        frame: np.ndarray,
        curr_rect: Tuple[int, int, int, int],
        prev_rect: Tuple[int, int, int, int]
    ) -> np.ndarray:
        """이전 프레임과의 경계 시간적 블렌딩"""
        # 얼굴 위치 변화 계산
        dx = abs(curr_rect[0] - prev_rect[0])
        dy = abs(curr_rect[1] - prev_rect[1])

        # 큰 위치 변화 시 추가 평활화
        if dx > 5 or dy > 5:
            x, y, w, h = curr_rect
            roi = frame[max(0, y-5):min(frame.shape[0], y+h+5),
                        max(0, x-5):min(frame.shape[1], x+w+5)]
            if roi.size > 0:
                smoothed_roi = cv2.GaussianBlur(roi, (3, 3), 0)
                blend = 0.15 * self.config.intensity
                roi_result = cv2.addWeighted(roi, 1-blend, smoothed_roi, blend, 0)
                frame[max(0, y-5):min(frame.shape[0], y+h+5),
                      max(0, x-5):min(frame.shape[1], x+w+5)] = roi_result

        return frame


class TemporalConsistencyManipulator:
    """
    시간적 일관성 조작 메인 클래스

    Deepfake 영상의 시간적 특성을 조작하여
    TruthLens의 Temporal Agent 탐지를 우회합니다.
    """

    def __init__(self, config: TemporalConfig = None):
        self.config = config or TemporalConfig()
        self.micro_motion = MicroMotionInjector(self.config)
        self.motion_blur = NaturalMotionBlurSimulator(self.config)
        self.lighting_sync = LightingResponseSynchronizer(self.config)
        self.edge_enhancer = EdgeCoherenceEnhancer(self.config)

    def manipulate(self, frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        시간적 일관성 조작 적용

        Args:
            frames: 입력 프레임 리스트 (BGR)

        Returns:
            조작된 프레임 리스트
        """
        strategy = self.config.strategy

        if strategy == ManipulationStrategy.MICRO_MOTION:
            return self.micro_motion.inject(frames)
        elif strategy == ManipulationStrategy.MOTION_BLUR:
            return self.motion_blur.apply(frames)
        elif strategy == ManipulationStrategy.LIGHTING_SYNC:
            return self.lighting_sync.synchronize(frames)
        elif strategy == ManipulationStrategy.EDGE_COHERENCE:
            return self.edge_enhancer.enhance(frames)
        elif strategy == ManipulationStrategy.COMBINED:
            result = self.micro_motion.inject(frames)
            result = self.motion_blur.apply(result)
            result = self.lighting_sync.synchronize(result)
            result = self.edge_enhancer.enhance(result)
            return result

        return frames

    def manipulate_single_strategy(
        self,
        frames: List[np.ndarray],
        strategy: ManipulationStrategy
    ) -> List[np.ndarray]:
        """특정 전략만 적용"""
        if strategy == ManipulationStrategy.MICRO_MOTION:
            return self.micro_motion.inject(frames)
        elif strategy == ManipulationStrategy.MOTION_BLUR:
            return self.motion_blur.apply(frames)
        elif strategy == ManipulationStrategy.LIGHTING_SYNC:
            return self.lighting_sync.synchronize(frames)
        elif strategy == ManipulationStrategy.EDGE_COHERENCE:
            return self.edge_enhancer.enhance(frames)
        return frames


class TemporalEvaluator:
    """시간적 일관성 조작 효과 평가"""

    @staticmethod
    def evaluate_temporal_consistency(
        original_frames: List[np.ndarray],
        manipulated_frames: List[np.ndarray]
    ) -> dict:
        """
        시간적 일관성 조작 효과 평가

        Returns:
            dict: 평가 지표
        """
        # 프레임 간 차이 분석
        orig_diffs = TemporalEvaluator._frame_differences(original_frames)
        manip_diffs = TemporalEvaluator._frame_differences(manipulated_frames)

        # 원본 대비 시간적 변동성 증가율
        orig_var = float(np.std(orig_diffs)) if len(orig_diffs) > 0 else 0
        manip_var = float(np.std(manip_diffs)) if len(manip_diffs) > 0 else 0

        variability_increase = (manip_var - orig_var) / max(orig_var, 1e-6) * 100

        # 품질 지표
        ssim_scores = []
        psnr_scores = []
        for i in range(min(len(original_frames), len(manipulated_frames))):
            ssim_scores.append(TemporalEvaluator._calculate_ssim(
                original_frames[i], manipulated_frames[i]))
            psnr_scores.append(TemporalEvaluator._calculate_psnr(
                original_frames[i], manipulated_frames[i]))

        avg_ssim = float(np.mean(ssim_scores)) if ssim_scores else 0
        avg_psnr = float(np.mean(psnr_scores)) if psnr_scores else 0

        return {
            "original_temporal_variance": orig_var,
            "manipulated_temporal_variance": manip_var,
            "variability_increase_pct": variability_increase,
            "avg_ssim": avg_ssim,
            "avg_psnr": avg_psnr,
            "quality_score": 0.5 * avg_ssim + 0.5 * min(avg_psnr / 50, 1.0)
        }

    @staticmethod
    def _frame_differences(frames: List[np.ndarray]) -> List[float]:
        """프레임 간 차이값 계산"""
        diffs = []
        for i in range(1, len(frames)):
            diff = np.mean(np.abs(
                frames[i].astype(float) - frames[i-1].astype(float)
            ))
            diffs.append(float(diff))
        return diffs

    @staticmethod
    def _calculate_ssim(img1: np.ndarray, img2: np.ndarray) -> float:
        """SSIM 계산"""
        gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)

        C1 = (0.01 * 255) ** 2
        C2 = (0.03 * 255) ** 2

        mu1 = cv2.GaussianBlur(gray1.astype(float), (11, 11), 1.5)
        mu2 = cv2.GaussianBlur(gray2.astype(float), (11, 11), 1.5)

        mu1_sq, mu2_sq = mu1**2, mu2**2
        mu1_mu2 = mu1 * mu2

        sigma1_sq = cv2.GaussianBlur(gray1.astype(float)**2, (11, 11), 1.5) - mu1_sq
        sigma2_sq = cv2.GaussianBlur(gray2.astype(float)**2, (11, 11), 1.5) - mu2_sq
        sigma12 = cv2.GaussianBlur(
            gray1.astype(float) * gray2.astype(float), (11, 11), 1.5) - mu1_mu2

        ssim_map = ((2*mu1_mu2 + C1) * (2*sigma12 + C2)) / \
                   ((mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2))

        return float(np.mean(ssim_map))

    @staticmethod
    def _calculate_psnr(img1: np.ndarray, img2: np.ndarray) -> float:
        """PSNR 계산"""
        mse = np.mean((img1.astype(float) - img2.astype(float))**2)
        if mse == 0:
            return float('inf')
        return 20 * np.log10(255.0 / np.sqrt(mse))


# ========================================
# CLI
# ========================================
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ADAG TemporalConsistencyManipulator")
    parser.add_argument("--input", "-i", required=True, help="입력 영상 경로")
    parser.add_argument("--output", "-o", required=True, help="출력 영상 경로")
    parser.add_argument("--intensity", type=float, default=0.5, help="조작 강도 (0.1-1.0)")
    parser.add_argument("--strategy", choices=["micro_motion", "motion_blur", "lighting_sync",
                                                "edge_coherence", "combined"],
                        default="combined", help="조작 전략")
    args = parser.parse_args()

    strategy_map = {
        "micro_motion": ManipulationStrategy.MICRO_MOTION,
        "motion_blur": ManipulationStrategy.MOTION_BLUR,
        "lighting_sync": ManipulationStrategy.LIGHTING_SYNC,
        "edge_coherence": ManipulationStrategy.EDGE_COHERENCE,
        "combined": ManipulationStrategy.COMBINED
    }

    config = TemporalConfig(
        intensity=args.intensity,
        strategy=strategy_map[args.strategy]
    )

    # 영상 로드
    cap = cv2.VideoCapture(args.input)
    fps = cap.get(cv2.CAP_PROP_FPS)
    config.fps = fps

    frames = []
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
    cap.release()

    print(f"Loaded {len(frames)} frames at {fps} FPS")

    # 시간적 일관성 조작
    manipulator = TemporalConsistencyManipulator(config)
    output_frames = manipulator.manipulate(frames)

    # 효과 평가
    evaluator = TemporalEvaluator()
    results = evaluator.evaluate_temporal_consistency(frames, output_frames)

    print("\n=== Temporal Manipulation Results ===")
    print(f"Temporal Variability Increase: {results['variability_increase_pct']:.1f}%")
    print(f"Avg SSIM: {results['avg_ssim']:.4f}")
    print(f"Avg PSNR: {results['avg_psnr']:.2f} dB")
    print(f"Quality Score: {results['quality_score']:.4f}")

    # 출력 저장
    h, w = frames[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(args.output, fourcc, fps, (w, h))
    for frame in output_frames:
        out.write(frame)
    out.release()

    print(f"\nOutput saved to {args.output}")
