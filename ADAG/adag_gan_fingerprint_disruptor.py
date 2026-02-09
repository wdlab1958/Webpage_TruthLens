"""
TruthLens ADAG - GANFingerprintDisruptor Module
================================================

GAN으로 생성된 이미지/영상의 고유 주파수 패턴(Fingerprint)을 교란하여
TruthLens의 Visual Forensics Agent를 우회합니다.

연구 목적: Red Team 테스트를 통한 주파수 기반 탐지 강화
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
from scipy.fft import fft2, ifft2, fftshift, ifftshift
from dataclasses import dataclass
from typing import Tuple, Optional
from enum import Enum


class DisruptionMethod(Enum):
    """교란 방식"""
    FFT_MASKING = "fft_masking"           # FFT 기반 마스킹
    CAMERA_ISP = "camera_isp"             # 카메라 ISP 시뮬레이션
    JPEG_NATURALIZATION = "jpeg_natural"   # JPEG 아티팩트 자연화
    COMBINED = "combined"                  # 복합 적용


@dataclass
class DisruptorConfig:
    """GAN Fingerprint Disruptor 설정"""
    # FFT 마스킹 파라미터
    intensity: float = 0.3                # 교란 강도 (0.1-0.5)
    high_freq_threshold: float = 0.7      # 고주파 영역 임계값 (0-1)
    
    # 카메라 ISP 파라미터
    bayer_strength: float = 0.02          # Bayer 패턴 강도
    lens_distortion: float = 0.01         # 렌즈 왜곡 계수
    vignette_strength: float = 0.1        # 비네팅 강도
    
    # JPEG 시뮬레이션
    jpeg_quality_range: Tuple[int, int] = (85, 95)  # JPEG 품질 범위
    
    # 센서 노이즈
    read_noise_std: float = 2.0           # 읽기 노이즈
    shot_noise_factor: float = 0.02       # 샷 노이즈 계수
    
    # 일반
    method: DisruptionMethod = DisruptionMethod.COMBINED


class NaturalFrequencyDistribution:
    """
    실제 카메라로 촬영된 자연 이미지의 주파수 분포 모델
    
    자연 이미지는 1/f 노이즈 특성을 가지며, GAN 이미지와 구별됩니다.
    """
    
    @staticmethod
    def sample_distribution(shape: Tuple[int, int]) -> np.ndarray:
        """자연 이미지 주파수 분포 샘플링"""
        h, w = shape
        
        # 주파수 좌표 생성
        fy = np.fft.fftfreq(h).reshape(-1, 1)
        fx = np.fft.fftfreq(w).reshape(1, -1)
        
        # 주파수 크기
        freq_magnitude = np.sqrt(fx**2 + fy**2) + 1e-10
        
        # 1/f 분포 (핑크 노이즈)
        pink_noise = 1.0 / (freq_magnitude ** 0.8)
        
        # 랜덤 위상
        random_phase = np.random.uniform(0, 2*np.pi, shape)
        
        # 복소수 스펙트럼
        spectrum = pink_noise * np.exp(1j * random_phase)
        
        # DC 성분 조정
        spectrum[0, 0] = 0
        
        return fftshift(spectrum)
    
    @staticmethod
    def get_natural_falloff_curve(size: int) -> np.ndarray:
        """자연 이미지의 주파수별 에너지 감쇠 곡선"""
        freq = np.linspace(0, 1, size)
        
        # 자연 이미지 특성: 저주파 우세, 고주파 급격한 감쇠
        # 약간의 불규칙성 추가
        falloff = np.exp(-3 * freq) + 0.1 * np.random.normal(0, 0.05, size)
        
        return np.clip(falloff, 0, 1)


class GANFingerprintDetector:
    """
    GAN Fingerprint 탐지기 (분석 용도)
    
    입력 이미지에서 GAN 고유의 주파수 패턴을 탐지합니다.
    """
    
    @staticmethod
    def detect_gan_pattern(image: np.ndarray) -> Tuple[np.ndarray, float]:
        """
        GAN fingerprint 패턴 탐지
        
        Args:
            image: 입력 이미지 (BGR 또는 그레이스케일)
            
        Returns:
            Tuple[np.ndarray, float]: (fingerprint 마스크, GAN 확률)
        """
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image
            
        # FFT 변환
        f_transform = fft2(gray.astype(float))
        f_shift = fftshift(f_transform)
        magnitude = np.log(np.abs(f_shift) + 1)
        
        # GAN 특유의 격자 패턴 탐지
        # GAN은 고주파 영역에서 주기적인 피크를 생성
        h, w = magnitude.shape
        center_h, center_w = h // 2, w // 2
        
        # 고주파 영역 마스크
        y, x = np.ogrid[:h, :w]
        dist_from_center = np.sqrt((y - center_h)**2 + (x - center_w)**2)
        high_freq_mask = dist_from_center > min(h, w) * 0.3
        
        # 고주파 영역에서 이상 피크 탐지
        high_freq_region = magnitude * high_freq_mask
        mean_energy = np.mean(high_freq_region[high_freq_mask])
        std_energy = np.std(high_freq_region[high_freq_mask])
        
        # 이상치 탐지 (평균 + 2σ 이상)
        threshold = mean_energy + 2 * std_energy
        anomaly_mask = (high_freq_region > threshold).astype(float)
        
        # GAN 확률 계산
        anomaly_ratio = np.sum(anomaly_mask) / np.sum(high_freq_mask)
        gan_probability = min(1.0, anomaly_ratio * 100)  # 스케일 조정
        
        return anomaly_mask, gan_probability


class GANFingerprintDisruptor:
    """
    GAN Fingerprint 교란기
    
    GAN으로 생성된 이미지의 고유 주파수 패턴을 교란하여
    탐지를 우회합니다.
    """
    
    def __init__(self, config: DisruptorConfig = None):
        self.config = config or DisruptorConfig()
        self.natural_freq = NaturalFrequencyDistribution()
        self.detector = GANFingerprintDetector()
        
    def disrupt(self, image: np.ndarray) -> np.ndarray:
        """
        GAN fingerprint 교란 적용
        
        Args:
            image: 입력 이미지 (BGR)
            
        Returns:
            np.ndarray: fingerprint가 교란된 이미지
        """
        method = self.config.method
        
        if method == DisruptionMethod.FFT_MASKING:
            return self.frequency_domain_perturbation(image)
        elif method == DisruptionMethod.CAMERA_ISP:
            return self.add_camera_pipeline_simulation(image)
        elif method == DisruptionMethod.JPEG_NATURALIZATION:
            return self.jpeg_artifact_naturalization(image)
        elif method == DisruptionMethod.COMBINED:
            # 복합 적용
            result = self.frequency_domain_perturbation(image)
            result = self.add_camera_pipeline_simulation(result)
            result = self.jpeg_artifact_naturalization(result)
            return result
        
        return image
    
    def frequency_domain_perturbation(self, image: np.ndarray) -> np.ndarray:
        """
        FFT 영역에서 GAN 특유의 주파수 패턴 제거
        
        Args:
            image: 입력 이미지 (BGR)
            
        Returns:
            np.ndarray: 주파수 교란된 이미지
        """
        output = np.zeros_like(image, dtype=np.float32)
        
        for c in range(3):  # BGR 각 채널
            channel = image[:, :, c].astype(np.float32)
            
            # FFT 변환
            f_transform = fft2(channel)
            f_shift = fftshift(f_transform)
            
            # GAN fingerprint 영역 탐지
            gan_mask, _ = self.detector.detect_gan_pattern(channel.astype(np.uint8))
            
            # GAN 패턴 감쇠
            attenuation = 1 - gan_mask * self.config.intensity
            f_shift_masked = f_shift * attenuation
            
            # 자연 이미지 주파수 분포로 블렌딩
            h, w = channel.shape
            natural_spectrum = self.natural_freq.sample_distribution((h, w))
            
            # 고주파 영역만 자연 스펙트럼으로 보완
            center_h, center_w = h // 2, w // 2
            y, x = np.ogrid[:h, :w]
            dist = np.sqrt((y - center_h)**2 + (x - center_w)**2)
            high_freq_weight = np.clip((dist / (min(h, w) / 2) - self.config.high_freq_threshold) / 0.3, 0, 1)
            
            # 블렌딩
            blend_strength = high_freq_weight * self.config.intensity * 0.3
            f_shift_natural = f_shift_masked + natural_spectrum * blend_strength * np.abs(f_shift_masked).mean()
            
            # 역변환
            f_ishift = ifftshift(f_shift_natural)
            channel_perturbed = np.real(ifft2(f_ishift))
            
            output[:, :, c] = channel_perturbed
        
        return np.clip(output, 0, 255).astype(np.uint8)
    
    def add_camera_pipeline_simulation(self, image: np.ndarray) -> np.ndarray:
        """
        실제 카메라 파이프라인 효과 시뮬레이션
        
        Bayer 패턴, 렌즈 왜곡, 비네팅, 센서 노이즈 등을 추가하여
        실제 카메라로 촬영한 것처럼 보이게 합니다.
        """
        result = image.astype(np.float32)
        h, w = image.shape[:2]
        
        # 1. Bayer 패턴 아티팩트
        result = self._add_bayer_artifact(result)
        
        # 2. 렌즈 왜곡 (미세한 barrel distortion)
        result = self._add_lens_distortion(result)
        
        # 3. 비네팅 효과
        result = self._add_vignette(result, h, w)
        
        # 4. 센서 노이즈
        result = self._add_sensor_noise(result)
        
        return np.clip(result, 0, 255).astype(np.uint8)
    
    def _add_bayer_artifact(self, image: np.ndarray) -> np.ndarray:
        """Bayer 패턴 아티팩트 추가"""
        h, w = image.shape[:2]
        
        # 2x2 Bayer 패턴 생성 (RGGB)
        bayer_pattern = np.zeros((h, w, 3), dtype=np.float32)
        
        # R 채널: (0,0), (0,2), (2,0), ...
        bayer_pattern[0::2, 0::2, 2] = 1
        # G 채널: (0,1), (1,0), ...
        bayer_pattern[0::2, 1::2, 1] = 1
        bayer_pattern[1::2, 0::2, 1] = 1
        # B 채널: (1,1), (1,3), ...
        bayer_pattern[1::2, 1::2, 0] = 1
        
        # 약한 패턴 노이즈
        noise = np.random.normal(0, self.config.bayer_strength * 255, (h, w, 3))
        bayer_noise = noise * bayer_pattern
        
        return image + bayer_noise
    
    def _add_lens_distortion(self, image: np.ndarray) -> np.ndarray:
        """미세한 렌즈 왜곡 추가"""
        h, w = image.shape[:2]
        
        # 왜곡 계수
        k1 = self.config.lens_distortion
        
        # 카메라 매트릭스
        cx, cy = w / 2, h / 2
        fx = fy = max(w, h)
        camera_matrix = np.array([
            [fx, 0, cx],
            [0, fy, cy],
            [0, 0, 1]
        ], dtype=np.float32)
        
        # 왜곡 계수
        dist_coeffs = np.array([k1, 0, 0, 0, 0], dtype=np.float32)
        
        # undistort의 역 (distort)을 시뮬레이션
        # 실제로는 undistort를 살짝 적용하여 "덜 완벽한" 이미지 생성
        return cv2.undistort(image.astype(np.uint8), camera_matrix, dist_coeffs * -0.5).astype(np.float32)
    
    def _add_vignette(self, image: np.ndarray, h: int, w: int) -> np.ndarray:
        """비네팅 효과 추가"""
        # 중심으로부터의 거리
        y, x = np.ogrid[:h, :w]
        center_y, center_x = h / 2, w / 2
        
        # 정규화된 거리
        dist = np.sqrt((y - center_y)**2 + (x - center_x)**2)
        max_dist = np.sqrt(center_y**2 + center_x**2)
        norm_dist = dist / max_dist
        
        # 비네팅 마스크 (가장자리가 어두워짐)
        vignette = 1 - self.config.vignette_strength * (norm_dist ** 2)
        vignette = vignette[:, :, np.newaxis]
        
        return image * vignette
    
    def _add_sensor_noise(self, image: np.ndarray) -> np.ndarray:
        """센서 노이즈 추가"""
        h, w, c = image.shape
        
        # 읽기 노이즈 (가우시안)
        read_noise = np.random.normal(0, self.config.read_noise_std, (h, w, c))
        
        # 샷 노이즈 (포아송 - 밝기에 비례)
        shot_noise_std = np.sqrt(np.maximum(image, 0)) * self.config.shot_noise_factor
        shot_noise = np.random.normal(0, shot_noise_std)
        
        return image + read_noise + shot_noise
    
    def jpeg_artifact_naturalization(self, image: np.ndarray) -> np.ndarray:
        """
        자연스러운 JPEG 압축 아티팩트 패턴 주입
        
        GAN 이미지는 균일한 압축 패턴을 가지는 반면,
        실제 이미지는 여러 번의 압축을 거쳐 불규칙한 패턴을 가집니다.
        """
        # 랜덤 품질로 JPEG 압축/해제 시뮬레이션
        quality = np.random.randint(*self.config.jpeg_quality_range)
        
        # 메모리 내 JPEG 압축
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), quality]
        _, encoded = cv2.imencode('.jpg', image, encode_param)
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        
        # 약간의 블렌딩으로 자연스러움 유지
        blend_factor = 0.8
        result = (decoded.astype(float) * blend_factor + 
                  image.astype(float) * (1 - blend_factor))
        
        return np.clip(result, 0, 255).astype(np.uint8)


class DisruptorEvaluator:
    """교란 효과 평가 도구"""
    
    def __init__(self):
        self.detector = GANFingerprintDetector()
    
    def evaluate(
        self, 
        original: np.ndarray, 
        disrupted: np.ndarray
    ) -> dict:
        """
        교란 효과 평가
        
        Returns:
            dict: 평가 지표
        """
        # GAN 확률 비교
        _, gan_prob_before = self.detector.detect_gan_pattern(original)
        _, gan_prob_after = self.detector.detect_gan_pattern(disrupted)
        
        # 품질 지표
        ssim = self._calculate_ssim(original, disrupted)
        psnr = self._calculate_psnr(original, disrupted)
        
        # Detection Evasion Rate
        der = (gan_prob_before - gan_prob_after) / max(gan_prob_before, 0.01) * 100
        
        return {
            "gan_probability_before": gan_prob_before,
            "gan_probability_after": gan_prob_after,
            "detection_evasion_rate": der,
            "ssim": ssim,
            "psnr": psnr,
            "quality_score": 0.5 * ssim + 0.5 * min(psnr / 50, 1.0)
        }
    
    def _calculate_ssim(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """SSIM 계산"""
        gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        
        C1 = (0.01 * 255) ** 2
        C2 = (0.03 * 255) ** 2
        
        mu1 = cv2.GaussianBlur(gray1.astype(float), (11, 11), 1.5)
        mu2 = cv2.GaussianBlur(gray2.astype(float), (11, 11), 1.5)
        
        mu1_sq = mu1 ** 2
        mu2_sq = mu2 ** 2
        mu1_mu2 = mu1 * mu2
        
        sigma1_sq = cv2.GaussianBlur(gray1.astype(float) ** 2, (11, 11), 1.5) - mu1_sq
        sigma2_sq = cv2.GaussianBlur(gray2.astype(float) ** 2, (11, 11), 1.5) - mu2_sq
        sigma12 = cv2.GaussianBlur(gray1.astype(float) * gray2.astype(float), (11, 11), 1.5) - mu1_mu2
        
        ssim_map = ((2 * mu1_mu2 + C1) * (2 * sigma12 + C2)) / ((mu1_sq + mu2_sq + C1) * (sigma1_sq + sigma2_sq + C2))
        
        return float(np.mean(ssim_map))
    
    def _calculate_psnr(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """PSNR 계산"""
        mse = np.mean((img1.astype(float) - img2.astype(float)) ** 2)
        if mse == 0:
            return float('inf')
        return 20 * np.log10(255.0 / np.sqrt(mse))


# ========================================
# 사용 예시
# ========================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="ADAG GANFingerprintDisruptor")
    parser.add_argument("--input", "-i", required=True, help="입력 이미지 경로")
    parser.add_argument("--output", "-o", required=True, help="출력 이미지 경로")
    parser.add_argument("--intensity", type=float, default=0.3, help="교란 강도 (0.1-0.5)")
    parser.add_argument("--method", choices=["fft", "camera", "jpeg", "combined"], 
                        default="combined", help="교란 방식")
    args = parser.parse_args()
    
    # 방식 매핑
    method_map = {
        "fft": DisruptionMethod.FFT_MASKING,
        "camera": DisruptionMethod.CAMERA_ISP,
        "jpeg": DisruptionMethod.JPEG_NATURALIZATION,
        "combined": DisruptionMethod.COMBINED
    }
    
    # 설정
    config = DisruptorConfig(
        intensity=args.intensity,
        method=method_map[args.method]
    )
    
    # 이미지 로드
    image = cv2.imread(args.input)
    if image is None:
        print(f"Error: Cannot load image from {args.input}")
        exit(1)
    
    print(f"Loaded image: {image.shape}")
    
    # GAN fingerprint 교란
    disruptor = GANFingerprintDisruptor(config)
    output_image = disruptor.disrupt(image)
    
    # 효과 평가
    evaluator = DisruptorEvaluator()
    results = evaluator.evaluate(image, output_image)
    
    print("\n=== Disruption Results ===")
    print(f"GAN Probability (Before): {results['gan_probability_before']:.2f}%")
    print(f"GAN Probability (After):  {results['gan_probability_after']:.2f}%")
    print(f"Detection Evasion Rate:   {results['detection_evasion_rate']:.1f}%")
    print(f"SSIM:                     {results['ssim']:.4f}")
    print(f"PSNR:                     {results['psnr']:.2f} dB")
    print(f"Quality Score:            {results['quality_score']:.4f}")
    
    # 저장
    cv2.imwrite(args.output, output_image)
    print(f"\nOutput saved to {args.output}")
