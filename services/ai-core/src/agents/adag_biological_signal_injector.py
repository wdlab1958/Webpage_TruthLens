"""
TruthLens ADAG - BiologicalSignalInjector Module
=================================================

Deepfake 영상에 가짜 생체신호(rPPG, 눈깜빡임)를 주입하여
TruthLens의 생체신호 기반 탐지 시스템의 견고성을 테스트합니다.

연구 목적: Red Team 테스트를 통한 탐지 시스템 강화
주의: 본 모듈은 내부 테스트 용도로만 사용됩니다.

Dependencies:
    pip install numpy opencv-python mediapipe scipy

Author: TruthLens ADAG Team
Version: 1.0.0
Date: 2026-01-28
"""

import numpy as np
import cv2
from scipy import signal
from scipy.ndimage import gaussian_filter
from dataclasses import dataclass
from typing import List, Tuple, Optional
from enum import Enum
try:
    import mediapipe as mp
    MEDIAPIPE_AVAILABLE = True
except ImportError:
    MEDIAPIPE_AVAILABLE = False
    mp = None


class ROIType(Enum):
    """생체신호 주입 대상 영역"""
    FOREHEAD = "forehead"
    LEFT_CHEEK = "left_cheek"
    RIGHT_CHEEK = "right_cheek"
    FULL_FACE = "full_face"


@dataclass
class BiologicalConfig:
    """생체신호 주입 설정"""
    # rPPG 파라미터
    heart_rate_bpm: float = 72.0        # 심박수 (60-100 BPM)
    hrv_variance: float = 0.05          # 심박 변이도 (자연스러움)
    respiratory_rate: float = 15.0      # 호흡수 (/분)
    skin_tone_amplitude: float = 0.005  # RGB 변화 진폭 (0.003-0.008)
    
    # 눈깜빡임 파라미터
    blink_frequency: float = 17.0       # 깜빡임 빈도 (15-20/분)
    blink_interval_std: float = 1.5     # 간격 표준편차 (> 0.5초)
    blink_duration_ms: float = 150.0    # 지속시간 (100-400ms)
    
    # 일반 파라미터
    fps: float = 30.0                   # 프레임 레이트
    roi_types: List[ROIType] = None     # 주입 대상 영역
    blend_sigma: float = 5.0            # 가우시안 블렌딩 강도
    
    def __post_init__(self):
        if self.roi_types is None:
            self.roi_types = [ROIType.FOREHEAD, ROIType.LEFT_CHEEK, ROIType.RIGHT_CHEEK]


class SyntheticRPPGGenerator:
    """
    합성 rPPG 신호 생성기
    
    실제 심박 신호를 시뮬레이션하여 Deepfake 영상에 주입할
    피부 색상 변조 신호를 생성합니다.
    """
    
    def __init__(self, config: BiologicalConfig):
        self.config = config
        
    def generate(self, num_frames: int) -> np.ndarray:
        """
        rPPG 신호 생성
        
        Args:
            num_frames: 생성할 프레임 수
            
        Returns:
            np.ndarray: 프레임별 심박 기반 신호 (shape: num_frames)
        """
        duration = num_frames / self.config.fps
        t = np.linspace(0, duration, num_frames)
        
        # 기본 심박 주파수 (Hz)
        hr_hz = self.config.heart_rate_bpm / 60.0
        
        # 심박 변이도 (HRV) 시뮬레이션
        hrv_modulation = self._generate_hrv(t)
        
        # 호흡에 의한 변조 (Respiratory Sinus Arrhythmia)
        resp_hz = self.config.respiratory_rate / 60.0
        resp_modulation = 0.1 * np.sin(2 * np.pi * resp_hz * t)
        
        # 주파수 변조된 심박 신호
        instantaneous_freq = hr_hz * (1 + hrv_modulation + resp_modulation)
        phase = np.cumsum(instantaneous_freq) / self.config.fps * 2 * np.pi
        
        # PPG 파형 생성 (실제 PPG와 유사한 파형)
        ppg_signal = self._generate_ppg_waveform(phase)
        
        # 진폭 정규화
        ppg_signal = ppg_signal * self.config.skin_tone_amplitude
        
        return ppg_signal
    
    def _generate_hrv(self, t: np.ndarray) -> np.ndarray:
        """심박 변이도 시뮬레이션"""
        # LF (Low Frequency) 성분: 0.04-0.15 Hz
        lf = 0.3 * np.sin(2 * np.pi * 0.1 * t + np.random.uniform(0, 2*np.pi))
        
        # HF (High Frequency) 성분: 0.15-0.4 Hz
        hf = 0.2 * np.sin(2 * np.pi * 0.25 * t + np.random.uniform(0, 2*np.pi))
        
        # 랜덤 변동
        noise = np.random.normal(0, self.config.hrv_variance, len(t))
        noise = gaussian_filter(noise, sigma=5)
        
        return lf + hf + noise
    
    def _generate_ppg_waveform(self, phase: np.ndarray) -> np.ndarray:
        """
        실제 PPG 파형과 유사한 신호 생성
        
        실제 PPG는 단순 사인파가 아닌 비대칭적 파형을 가집니다.
        """
        # 기본 사인파
        fundamental = np.sin(phase)
        
        # 2차 고조파 (Dicrotic notch 시뮬레이션)
        harmonic2 = 0.3 * np.sin(2 * phase + 0.5)
        
        # 3차 고조파
        harmonic3 = 0.1 * np.sin(3 * phase)
        
        # 합성
        ppg = fundamental + harmonic2 + harmonic3
        
        # 정규화
        ppg = (ppg - ppg.min()) / (ppg.max() - ppg.min()) * 2 - 1
        
        return ppg


class NaturalBlinkGenerator:
    """
    자연스러운 눈깜빡임 패턴 생성기
    
    Deepfake의 가장 흔한 결함인 비정상적 눈깜빡임 패턴을
    자연스러운 패턴으로 교체합니다.
    """
    
    def __init__(self, config: BiologicalConfig):
        self.config = config
        
    def generate_blink_schedule(self, num_frames: int) -> List[Tuple[int, int]]:
        """
        눈깜빡임 스케줄 생성
        
        Args:
            num_frames: 총 프레임 수
            
        Returns:
            List[Tuple[int, int]]: (시작 프레임, 종료 프레임) 리스트
        """
        duration = num_frames / self.config.fps
        
        # 평균 깜빡임 간격
        mean_interval = 60.0 / self.config.blink_frequency
        
        blinks = []
        current_time = np.random.uniform(1, 3)  # 첫 깜빡임까지 랜덤 대기
        
        while current_time < duration - 1:
            # 깜빡임 시작 프레임
            start_frame = int(current_time * self.config.fps)
            
            # 깜빡임 지속시간 (약간의 변동 추가)
            blink_duration = self.config.blink_duration_ms / 1000.0
            blink_duration *= np.random.uniform(0.8, 1.2)
            
            # 깜빡임 종료 프레임
            end_frame = min(start_frame + int(blink_duration * self.config.fps), num_frames - 1)
            
            blinks.append((start_frame, end_frame))
            
            # 다음 깜빡임까지 간격 (자연스러운 변동 포함)
            interval = np.random.normal(mean_interval, self.config.blink_interval_std)
            interval = max(2.0, interval)  # 최소 2초 간격
            
            current_time += interval
            
        return blinks
    
    def generate_blink_curve(self, duration_frames: int) -> np.ndarray:
        """
        단일 깜빡임의 EAR(Eye Aspect Ratio) 곡선 생성
        
        자연스러운 깜빡임은 빠른 닫힘 → 느린 열림 패턴을 가집니다.
        """
        t = np.linspace(0, 1, duration_frames)
        
        # 비대칭 가우시안 (빠른 닫힘, 느린 열림)
        close_phase = np.exp(-((t - 0.3) / 0.15) ** 2)  # 빠른 닫힘
        open_phase = np.exp(-((t - 0.7) / 0.25) ** 2)   # 느린 열림
        
        # 합성 (1 = 열림, 0 = 닫힘)
        blink_curve = 1 - 0.95 * (close_phase + open_phase) / 2
        blink_curve = np.clip(blink_curve, 0.05, 1.0)
        
        return blink_curve


class BiologicalSignalInjector:
    """
    Deepfake 영상에 생체신호를 주입하는 메인 클래스
    
    TruthLens의 rPPG 및 눈깜빡임 분석 에이전트를 우회하기 위한
    가짜 생체신호를 주입합니다.
    """
    
    def __init__(self, config: BiologicalConfig = None):
        self.config = config or BiologicalConfig()
        self.face_mesh = None
        if MEDIAPIPE_AVAILABLE:
            try:
                self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=False,
                    max_num_faces=1,
                    refine_landmarks=True,
                    min_detection_confidence=0.5
                )
            except Exception:
                self.face_mesh = None
        self.rppg_generator = SyntheticRPPGGenerator(self.config)
        self.blink_generator = NaturalBlinkGenerator(self.config)
        
        # MediaPipe 얼굴 랜드마크 인덱스
        self.FOREHEAD_INDICES = [10, 67, 69, 104, 108, 109, 151, 299, 337, 338]
        self.LEFT_CHEEK_INDICES = [50, 101, 116, 117, 118, 119, 123, 147, 187, 205, 206, 207, 216]
        self.RIGHT_CHEEK_INDICES = [280, 330, 345, 346, 347, 348, 352, 376, 411, 425, 426, 427, 436]
        self.LEFT_EYE_INDICES = [33, 133, 160, 159, 158, 144, 145, 153]
        self.RIGHT_EYE_INDICES = [362, 263, 387, 386, 385, 373, 374, 380]
        
    def inject_rppg_signal(self, frames: np.ndarray) -> np.ndarray:
        """
        영상 프레임에 rPPG 신호 주입

        Args:
            frames: 입력 영상 프레임 (shape: N x H x W x 3, BGR)

        Returns:
            np.ndarray: rPPG 신호가 주입된 프레임
        """
        if self.face_mesh is None:
            return frames.copy()

        num_frames = len(frames)

        # rPPG 신호 생성
        ppg_signal = self.rppg_generator.generate(num_frames)

        # 출력 배열
        output_frames = frames.copy().astype(np.float32)

        for i, frame in enumerate(frames):
            # 얼굴 랜드마크 검출
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.face_mesh.process(rgb_frame)
            
            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0]
                h, w = frame.shape[:2]
                
                # ROI 마스크 생성
                roi_mask = self._create_roi_mask(landmarks, h, w)
                
                # PPG 신호에 따른 RGB 변조
                ppg_value = ppg_signal[i]
                rgb_modulation = self._inverse_chrom_transform(ppg_value)
                
                # 마스크를 이용한 블렌딩
                output_frames[i] = self._apply_with_gaussian_blend(
                    output_frames[i], roi_mask, rgb_modulation
                )
        
        return np.clip(output_frames, 0, 255).astype(np.uint8)
    
    def inject_blink_patterns(self, frames: np.ndarray) -> np.ndarray:
        """
        자연스러운 눈깜빡임 패턴 주입

        Args:
            frames: 입력 영상 프레임

        Returns:
            np.ndarray: 눈깜빡임이 자연화된 프레임
        """
        if self.face_mesh is None:
            return frames.copy()

        num_frames = len(frames)
        output_frames = frames.copy()
        
        # 깜빡임 스케줄 생성
        blink_schedule = self.blink_generator.generate_blink_schedule(num_frames)
        
        for start_frame, end_frame in blink_schedule:
            duration = end_frame - start_frame + 1
            blink_curve = self.blink_generator.generate_blink_curve(duration)
            
            for j, frame_idx in enumerate(range(start_frame, end_frame + 1)):
                if frame_idx >= num_frames:
                    break
                    
                frame = output_frames[frame_idx]
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = self.face_mesh.process(rgb_frame)
                
                if results.multi_face_landmarks:
                    landmarks = results.multi_face_landmarks[0]
                    h, w = frame.shape[:2]
                    
                    # 눈 영역에 깜빡임 효과 적용
                    eye_openness = blink_curve[j]
                    output_frames[frame_idx] = self._apply_blink_effect(
                        frame, landmarks, h, w, eye_openness
                    )
        
        return output_frames
    
    def inject_all_signals(self, frames: np.ndarray) -> np.ndarray:
        """
        모든 생체신호 주입 (rPPG + 눈깜빡임)
        
        Args:
            frames: 입력 영상 프레임
            
        Returns:
            np.ndarray: 생체신호가 주입된 프레임
        """
        # 1단계: rPPG 신호 주입
        frames_with_rppg = self.inject_rppg_signal(frames)
        
        # 2단계: 눈깜빡임 패턴 자연화
        frames_with_blink = self.inject_blink_patterns(frames_with_rppg)
        
        return frames_with_blink
    
    def _create_roi_mask(self, landmarks, h: int, w: int) -> np.ndarray:
        """ROI 영역 마스크 생성"""
        mask = np.zeros((h, w), dtype=np.float32)
        
        for roi_type in self.config.roi_types:
            if roi_type == ROIType.FOREHEAD:
                indices = self.FOREHEAD_INDICES
            elif roi_type == ROIType.LEFT_CHEEK:
                indices = self.LEFT_CHEEK_INDICES
            elif roi_type == ROIType.RIGHT_CHEEK:
                indices = self.RIGHT_CHEEK_INDICES
            else:
                continue
                
            points = []
            for idx in indices:
                lm = landmarks.landmark[idx]
                x, y = int(lm.x * w), int(lm.y * h)
                points.append([x, y])
            
            if len(points) >= 3:
                hull = cv2.convexHull(np.array(points))
                cv2.fillConvexPoly(mask, hull, 1.0)
        
        # 가우시안 블러로 경계 부드럽게
        mask = gaussian_filter(mask, sigma=self.config.blend_sigma)
        
        return mask
    
    def _inverse_chrom_transform(self, ppg_value: float) -> np.ndarray:
        """
        CHROM 역변환을 통한 RGB 변조값 계산
        
        CHROM 알고리즘의 역변환을 통해 PPG 신호를 
        RGB 색상 변화로 변환합니다.
        """
        # CHROM 기반 색상 변조 (녹색 채널 강조)
        # 실제 혈류 변화는 주로 녹색 채널에서 관측됨
        rgb_mod = np.array([
            ppg_value * 0.3,   # B (약한 변조)
            ppg_value * 1.0,   # G (강한 변조)
            ppg_value * 0.5    # R (중간 변조)
        ])
        
        return rgb_mod * 255  # 0-255 스케일로 변환
    
    def _apply_with_gaussian_blend(
        self, 
        frame: np.ndarray, 
        mask: np.ndarray, 
        rgb_modulation: np.ndarray
    ) -> np.ndarray:
        """가우시안 블렌딩으로 자연스럽게 적용"""
        mask_3d = np.stack([mask] * 3, axis=-1)
        modulation = rgb_modulation.reshape(1, 1, 3)
        
        return frame + mask_3d * modulation
    
    def _apply_blink_effect(
        self,
        frame: np.ndarray,
        landmarks,
        h: int,
        w: int,
        eye_openness: float
    ) -> np.ndarray:
        """눈깜빡임 효과 적용"""
        output = frame.copy()
        
        # 눈 영역 마스크 생성
        for eye_indices in [self.LEFT_EYE_INDICES, self.RIGHT_EYE_INDICES]:
            points = []
            for idx in eye_indices:
                lm = landmarks.landmark[idx]
                x, y = int(lm.x * w), int(lm.y * h)
                points.append([x, y])
            
            if len(points) >= 3:
                hull = cv2.convexHull(np.array(points))
                mask = np.zeros((h, w), dtype=np.uint8)
                cv2.fillConvexPoly(mask, hull, 255)
                
                # 눈 닫힘 시뮬레이션 (어두워짐)
                darkness = 1.0 - (1.0 - eye_openness) * 0.5
                output[mask > 0] = (output[mask > 0] * darkness).astype(np.uint8)
        
        return output
    
    def close(self):
        """리소스 해제"""
        if self.face_mesh is not None:
            self.face_mesh.close()


# ========================================
# 평가 유틸리티
# ========================================

class ADAGEvaluator:
    """ADAG 효과 평가 도구"""
    
    @staticmethod
    def calculate_ssim(original: np.ndarray, perturbed: np.ndarray) -> float:
        """구조적 유사도 계산"""
        from skimage.metrics import structural_similarity
        
        # 그레이스케일 변환
        orig_gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
        pert_gray = cv2.cvtColor(perturbed, cv2.COLOR_BGR2GRAY)
        
        return structural_similarity(orig_gray, pert_gray)
    
    @staticmethod
    def calculate_psnr(original: np.ndarray, perturbed: np.ndarray) -> float:
        """PSNR 계산"""
        mse = np.mean((original.astype(float) - perturbed.astype(float)) ** 2)
        if mse == 0:
            return float('inf')
        return 20 * np.log10(255.0 / np.sqrt(mse))
    
    @staticmethod
    def calculate_qdi(original: np.ndarray, perturbed: np.ndarray) -> float:
        """Quality Degradation Index 계산"""
        ssim = ADAGEvaluator.calculate_ssim(original, perturbed)
        psnr = ADAGEvaluator.calculate_psnr(original, perturbed)
        
        # 정규화된 QDI (0-1, 높을수록 품질 좋음)
        qdi = 0.5 * ssim + 0.5 * min(psnr / 50, 1.0)
        
        return qdi


# ========================================
# 사용 예시
# ========================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="ADAG BiologicalSignalInjector")
    parser.add_argument("--input", "-i", required=True, help="입력 영상 경로")
    parser.add_argument("--output", "-o", required=True, help="출력 영상 경로")
    parser.add_argument("--heart-rate", type=float, default=72.0, help="심박수 (BPM)")
    parser.add_argument("--amplitude", type=float, default=0.005, help="신호 강도")
    args = parser.parse_args()
    
    # 설정
    config = BiologicalConfig(
        heart_rate_bpm=args.heart_rate,
        skin_tone_amplitude=args.amplitude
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
    
    frames = np.array(frames)
    print(f"Loaded {len(frames)} frames at {fps} FPS")
    
    # 생체신호 주입
    injector = BiologicalSignalInjector(config)
    output_frames = injector.inject_all_signals(frames)
    injector.close()
    
    # 품질 평가
    sample_idx = len(frames) // 2
    qdi = ADAGEvaluator.calculate_qdi(frames[sample_idx], output_frames[sample_idx])
    print(f"Quality Degradation Index: {qdi:.4f}")
    
    # 출력 저장
    h, w = frames[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(args.output, fourcc, fps, (w, h))
    
    for frame in output_frames:
        out.write(frame)
    out.release()
    
    print(f"Output saved to {args.output}")
