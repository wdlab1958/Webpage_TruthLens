"""
synthid_detector.py - SynthID 유사 워터마크 탐지 시스템

Rev2.0 enhancements:
1. Audio watermark detection (>18kHz ultrasonic band analysis)
2. Text watermark detection (token bias / distribution anomaly)
3. Invisible image watermark detection (improved spectral analysis)

Google SynthID와 유사한 방식으로 AI 생성 콘텐츠의 워터마크를 탐지
DCT, frequency domain 분석, 스테가노그래피 탐지 등을 활용
"""
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List
from loguru import logger
from scipy import fftpack
from scipy.stats import entropy, ks_2samp, chi2_contingency


class SynthIDDetector:
    """
    SynthID 유사 워터마크 탐지기

    AI 생성 이미지/비디오에 삽입된 보이지 않는 워터마크를 탐지하여
    콘텐츠 출처 추적 및 AI 생성 여부 판별에 활용
    """

    def __init__(self):
        """SynthID 탐지기 초기화"""
        self.watermark_patterns = []
        self._initialize_detection_patterns()
        logger.info("SynthID Detector initialized")

    def _initialize_detection_patterns(self):
        """알려진 워터마크 패턴 초기화"""
        # 주파수 도메인에서 특정 패턴 감지
        self.watermark_patterns = [
            'stable_diffusion',  # Stable Diffusion 워터마크
            'midjourney',        # Midjourney 워터마크
            'dall_e',           # DALL-E 워터마크
            'synthid',          # SynthID 워터마크
            'generic_ai'        # 일반 AI 생성 패턴
        ]

    def detect(self, file_path: str, frame_idx: int = 0) -> Dict[str, Any]:
        """
        워터마크 탐지 수행

        Args:
            file_path: 분석할 이미지/비디오 파일 경로
            frame_idx: 비디오인 경우 분석할 프레임 인덱스

        Returns:
            탐지 결과 딕셔너리
        """
        result = {
            'has_watermark': False,
            'confidence': 0.0,
            'watermark_type': None,
            'detection_methods': {},
            'frequency_analysis': {},
            'tracking_info': {},
            # 2026-11-26: this module does NOT decode Google SynthID (no official detector is integrated).
            # It runs generic DCT/FFT/LSB/statistical heuristics. `has_watermark` therefore means
            # "statistical watermark-like pattern suspected", never "SynthID verified".
            'verification': 'HEURISTIC_NOT_SYNTHID',
            'is_synthid_verified': False,
            'verification_note': ("Google SynthID 공식 디코더 미연동 — 통계적 워터마크 휴리스틱(DCT/FFT/LSB) 결과이며 "
                                  "SynthID 검증 결과가 아닙니다. 판정 융합에 사용되지 않습니다."),
            'used_in_verdict': False,
        }

        if not Path(file_path).exists():
            logger.warning(f"File not found: {file_path}")
            return result

        try:
            # 이미지 로드
            image = self._load_image(file_path, frame_idx)
            if image is None:
                return result

            # 다중 탐지 방법 적용
            result['detection_methods']['dct'] = self._detect_dct_watermark(image)
            result['detection_methods']['fft'] = self._detect_fft_watermark(image)
            result['detection_methods']['lsb'] = self._detect_lsb_steganography(image)
            result['detection_methods']['statistical'] = self._detect_statistical_anomaly(image)
            result['detection_methods']['noise_pattern'] = self._detect_noise_pattern(image)

            # 종합 판정
            result = self._aggregate_detection(result)

            # 주파수 분석 결과
            result['frequency_analysis'] = self._analyze_frequency_domain(image)

            # 추적 정보 추출
            if result['has_watermark']:
                result['tracking_info'] = self._extract_watermark_info(image, result)

            logger.info(f"SynthID detection complete: {file_path} (confidence: {result['confidence']:.2%})")

        except Exception as e:
            logger.error(f"SynthID detection failed: {e}")
            result['error'] = str(e)

        return result

    def _load_image(self, file_path: str, frame_idx: int = 0) -> Optional[np.ndarray]:
        """
        이미지 또는 비디오 프레임 로드

        Args:
            file_path: 파일 경로
            frame_idx: 비디오 프레임 인덱스

        Returns:
            이미지 배열 또는 None
        """
        ext = Path(file_path).suffix.lower()

        try:
            if ext in ['.mp4', '.avi', '.mov', '.mkv', '.webm']:
                # 비디오 파일
                cap = cv2.VideoCapture(file_path)
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, frame = cap.read()
                cap.release()
                return frame if ret else None
            else:
                # 이미지 파일
                return cv2.imread(file_path)

        except Exception as e:
            logger.error(f"Failed to load image: {e}")
            return None

    def _detect_dct_watermark(self, image: np.ndarray) -> Dict[str, Any]:
        """
        DCT (Discrete Cosine Transform) 기반 워터마크 탐지

        DCT 계수의 중간 주파수 대역에 삽입된 워터마크를 탐지

        Args:
            image: 입력 이미지

        Returns:
            탐지 결과
        """
        try:
            # Grayscale 변환
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # 8x8 블록으로 DCT 수행
            h, w = gray.shape
            block_size = 8
            dct_coeffs = []

            for i in range(0, h - block_size, block_size):
                for j in range(0, w - block_size, block_size):
                    block = gray[i:i+block_size, j:j+block_size].astype(float)
                    dct_block = fftpack.dct(fftpack.dct(block.T, norm='ortho').T, norm='ortho')

                    # 중간 주파수 계수 추출 (워터마크가 주로 삽입되는 영역)
                    mid_freq = dct_block[2:6, 2:6].flatten()
                    dct_coeffs.extend(mid_freq)

            dct_coeffs = np.array(dct_coeffs)

            # 통계적 분석
            mean_coeff = np.mean(np.abs(dct_coeffs))
            std_coeff = np.std(dct_coeffs)
            skewness = np.mean(((dct_coeffs - mean_coeff) / std_coeff) ** 3)

            # 워터마크 존재 시 특정 패턴 나타남
            confidence = 0.0
            if std_coeff > 15 and abs(skewness) < 0.5:  # 균일한 분포
                confidence = min(std_coeff / 30, 1.0)

            return {
                'detected': confidence > 0.5,
                'confidence': confidence,
                'mean': float(mean_coeff),
                'std': float(std_coeff),
                'skewness': float(skewness)
            }

        except Exception as e:
            logger.error(f"DCT watermark detection failed: {e}")
            return {'detected': False, 'confidence': 0.0, 'error': str(e)}

    def _detect_fft_watermark(self, image: np.ndarray) -> Dict[str, Any]:
        """
        FFT (Fast Fourier Transform) 기반 워터마크 탐지

        주파수 도메인에서 규칙적인 패턴 감지

        Args:
            image: 입력 이미지

        Returns:
            탐지 결과
        """
        try:
            # Grayscale 변환
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # FFT 수행
            f_transform = np.fft.fft2(gray)
            f_shift = np.fft.fftshift(f_transform)
            magnitude_spectrum = np.abs(f_shift)

            # 중심에서 특정 거리의 주파수 성분 분석
            h, w = magnitude_spectrum.shape
            center_y, center_x = h // 2, w // 2

            # 링 형태로 주파수 성분 추출 (워터마크 패턴 검출용)
            radius = min(h, w) // 4
            y, x = np.ogrid[:h, :w]
            mask = ((x - center_x)**2 + (y - center_y)**2 <= radius**2) & \
                   ((x - center_x)**2 + (y - center_y)**2 >= (radius-20)**2)

            ring_spectrum = magnitude_spectrum[mask]
            ring_mean = np.mean(ring_spectrum)
            ring_std = np.std(ring_spectrum)

            # 규칙적인 피크 탐지
            peaks = ring_spectrum > (ring_mean + 2 * ring_std)
            peak_count = np.sum(peaks)
            peak_ratio = peak_count / len(ring_spectrum) if len(ring_spectrum) > 0 else 0

            # 워터마크 판정
            confidence = 0.0
            if peak_ratio > 0.05 and peak_ratio < 0.3:  # 적당한 피크 비율
                confidence = min(peak_ratio * 5, 1.0)

            return {
                'detected': confidence > 0.5,
                'confidence': confidence,
                'peak_ratio': float(peak_ratio),
                'peak_count': int(peak_count)
            }

        except Exception as e:
            logger.error(f"FFT watermark detection failed: {e}")
            return {'detected': False, 'confidence': 0.0, 'error': str(e)}

    def _detect_lsb_steganography(self, image: np.ndarray) -> Dict[str, Any]:
        """
        LSB (Least Significant Bit) 스테가노그래피 탐지

        이미지의 최하위 비트에 숨겨진 정보 탐지

        Args:
            image: 입력 이미지

        Returns:
            탐지 결과
        """
        try:
            # 각 채널의 LSB 추출
            lsb_planes = []
            for channel in range(3):
                lsb = image[:, :, channel] & 1
                lsb_planes.append(lsb)

            # LSB 평면의 엔트로피 계산 (무작위성 측정)
            entropies = []
            for lsb in lsb_planes:
                hist, _ = np.histogram(lsb.flatten(), bins=2, range=(0, 2))
                hist = hist / hist.sum()  # 정규화
                ent = entropy(hist + 1e-10)  # 엔트로피 계산
                entropies.append(ent)

            mean_entropy = np.mean(entropies)

            # 높은 엔트로피 = 숨겨진 데이터 가능성
            confidence = 0.0
            if mean_entropy > 0.9:  # 거의 무작위 분포
                confidence = min((mean_entropy - 0.9) * 10, 1.0)

            return {
                'detected': confidence > 0.5,
                'confidence': confidence,
                'entropy': float(mean_entropy),
                'channel_entropies': [float(e) for e in entropies]
            }

        except Exception as e:
            logger.error(f"LSB steganography detection failed: {e}")
            return {'detected': False, 'confidence': 0.0, 'error': str(e)}

    def _detect_statistical_anomaly(self, image: np.ndarray) -> Dict[str, Any]:
        """
        통계적 이상 탐지

        AI 생성 이미지의 통계적 특성 분석

        Args:
            image: 입력 이미지

        Returns:
            탐지 결과
        """
        try:
            # Grayscale 변환
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # 픽셀 값 히스토그램 분석
            hist, _ = np.histogram(gray.flatten(), bins=256, range=(0, 256))
            hist = hist / hist.sum()

            # 엔트로피 계산
            img_entropy = entropy(hist + 1e-10)

            # 그래디언트 분석
            grad_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            grad_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
            grad_magnitude = np.sqrt(grad_x**2 + grad_y**2)
            grad_mean = np.mean(grad_magnitude)

            # AI 생성 이미지는 특정 엔트로피 및 그래디언트 패턴을 보임
            confidence = 0.0
            if 6.5 < img_entropy < 7.5 and 10 < grad_mean < 50:
                confidence = 0.6

            return {
                'detected': confidence > 0.5,
                'confidence': confidence,
                'entropy': float(img_entropy),
                'gradient_mean': float(grad_mean)
            }

        except Exception as e:
            logger.error(f"Statistical anomaly detection failed: {e}")
            return {'detected': False, 'confidence': 0.0, 'error': str(e)}

    def _detect_noise_pattern(self, image: np.ndarray) -> Dict[str, Any]:
        """
        노이즈 패턴 분석

        GAN 생성 이미지의 특징적인 노이즈 패턴 탐지

        Args:
            image: 입력 이미지

        Returns:
            탐지 결과
        """
        try:
            # Grayscale 변환
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # 고주파 노이즈 추출
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            noise = gray.astype(float) - blurred.astype(float)

            # 노이즈의 통계적 특성
            noise_std = np.std(noise)
            noise_mean = np.mean(np.abs(noise))

            # 자기상관 (autocorrelation) 분석
            noise_flat = noise.flatten()
            autocorr = np.correlate(noise_flat[:1000], noise_flat[:1000], mode='full')
            autocorr_peak = np.max(autocorr[len(autocorr)//2 + 10:])

            # GAN 생성 이미지는 특정 노이즈 패턴을 보임
            confidence = 0.0
            if 2 < noise_std < 8 and autocorr_peak > 500:
                confidence = min(noise_std / 10, 1.0)

            return {
                'detected': confidence > 0.5,
                'confidence': confidence,
                'noise_std': float(noise_std),
                'noise_mean': float(noise_mean),
                'autocorr_peak': float(autocorr_peak)
            }

        except Exception as e:
            logger.error(f"Noise pattern detection failed: {e}")
            return {'detected': False, 'confidence': 0.0, 'error': str(e)}

    def _aggregate_detection(self, result: Dict) -> Dict:
        """
        여러 탐지 방법의 결과를 종합

        Args:
            result: 탐지 결과 딕셔너리

        Returns:
            업데이트된 결과
        """
        methods = result['detection_methods']
        confidences = []
        detected_count = 0

        for method_name, method_result in methods.items():
            if isinstance(method_result, dict) and 'confidence' in method_result:
                confidences.append(method_result['confidence'])
                if method_result.get('detected', False):
                    detected_count += 1

        # 가중 평균 confidence
        if confidences:
            result['confidence'] = float(np.mean(confidences))
            result['has_watermark'] = detected_count >= 2  # 2개 이상 탐지 시 양성

            # 워터마크 타입 추정
            if result['has_watermark']:
                if methods['dct']['confidence'] > 0.7:
                    result['watermark_type'] = 'professional_watermark'
                elif methods['lsb']['confidence'] > 0.7:
                    result['watermark_type'] = 'steganographic_watermark'
                elif methods['statistical']['confidence'] > 0.6:
                    result['watermark_type'] = 'ai_generated_signature'
                else:
                    result['watermark_type'] = 'unknown_watermark'

        return result

    def _analyze_frequency_domain(self, image: np.ndarray) -> Dict[str, Any]:
        """
        주파수 도메인 상세 분석

        Args:
            image: 입력 이미지

        Returns:
            주파수 분석 결과
        """
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            f_transform = np.fft.fft2(gray)
            f_shift = np.fft.fftshift(f_transform)
            magnitude = np.abs(f_shift)

            # 주파수 대역별 에너지
            h, w = magnitude.shape
            low_freq = magnitude[h//2-h//8:h//2+h//8, w//2-w//8:w//2+w//8]
            high_freq_energy = np.sum(magnitude) - np.sum(low_freq)
            low_freq_energy = np.sum(low_freq)

            energy_ratio = high_freq_energy / (low_freq_energy + 1e-10)

            return {
                'high_freq_energy': float(high_freq_energy),
                'low_freq_energy': float(low_freq_energy),
                'energy_ratio': float(energy_ratio)
            }

        except Exception as e:
            logger.error(f"Frequency analysis failed: {e}")
            return {}

    def _extract_watermark_info(self, image: np.ndarray, result: Dict) -> Dict[str, Any]:
        """
        워터마크에서 추적 정보 추출 시도

        Args:
            image: 입력 이미지
            result: 탐지 결과

        Returns:
            추적 정보
        """
        tracking = {
            'generator_type': result.get('watermark_type', 'unknown'),
            'confidence_level': result.get('confidence', 0.0),
            'detection_methods_triggered': []
        }

        # 탐지된 방법 목록
        for method, method_result in result['detection_methods'].items():
            if isinstance(method_result, dict) and method_result.get('detected', False):
                tracking['detection_methods_triggered'].append(method)

        return tracking

    def detect_audio_watermark(self, file_path: str) -> Dict[str, Any]:
        """
        Detect ultrasonic audio watermarks (>18kHz band).

        AI-generated audio (e.g., Google SynthID for audio) embeds
        imperceptible watermarks in the ultrasonic frequency range.
        """
        result = {
            'has_watermark': False,
            'confidence': 0.0,
            'ultrasonic_energy': 0.0,
            'spectral_anomaly': False,
            'detection_band': '18-22kHz',
        }

        try:
            import librosa

            # Load audio at high sample rate to capture ultrasonics
            y, sr = librosa.load(file_path, sr=44100, mono=True)

            if sr < 44100:
                result['warnings'] = 'Sample rate too low for ultrasonic detection'
                return result

            # Compute spectrogram
            S = np.abs(librosa.stft(y, n_fft=4096, hop_length=512))
            freqs = librosa.fft_frequencies(sr=sr, n_fft=4096)

            # Ultrasonic band (18kHz - 22kHz)
            ultra_mask = (freqs >= 18000) & (freqs <= 22000)
            normal_mask = (freqs >= 1000) & (freqs <= 8000)

            ultra_energy = np.mean(S[ultra_mask, :]) if ultra_mask.any() else 0
            normal_energy = np.mean(S[normal_mask, :]) if normal_mask.any() else 1e-10

            # Energy ratio - watermarked audio has anomalous ultrasonic energy
            energy_ratio = ultra_energy / normal_energy
            result['ultrasonic_energy'] = float(energy_ratio)

            # Check for structured patterns in ultrasonic band
            if ultra_mask.any():
                ultra_spec = S[ultra_mask, :]
                # Temporal consistency of ultrasonic signal
                temporal_var = np.std(np.mean(ultra_spec, axis=0))
                temporal_mean = np.mean(ultra_spec)

                if temporal_mean > 0:
                    cv = temporal_var / temporal_mean
                    # Watermarks have consistent (low CV) ultrasonic energy
                    if cv < 0.5 and energy_ratio > 0.01:
                        result['spectral_anomaly'] = True
                        result['confidence'] = min(0.3 + (0.01 - cv) * 2 + energy_ratio * 10, 1.0)

            result['has_watermark'] = result['confidence'] > 0.5

        except ImportError:
            logger.debug("librosa not available for audio watermark detection")
        except Exception as e:
            logger.error(f"Audio watermark detection failed: {e}")

        return result

    def detect_text_watermark(self, text: str) -> Dict[str, Any]:
        """
        Detect statistical watermarks in AI-generated text.

        AI text watermarking works by biasing token selection during generation.
        This creates detectable statistical anomalies in token distribution.
        """
        result = {
            'has_watermark': False,
            'confidence': 0.0,
            'token_bias_score': 0.0,
            'entropy_score': 0.0,
            'repetition_score': 0.0,
        }

        try:
            if len(text) < 50:
                return result

            words = text.lower().split()
            if len(words) < 20:
                return result

            # 1. Token frequency distribution analysis
            from collections import Counter
            word_freq = Counter(words)
            freq_values = np.array(list(word_freq.values()), dtype=float)
            freq_values /= freq_values.sum()

            # Entropy of word distribution
            text_entropy = entropy(freq_values)
            # Natural text has entropy ~6-8, watermarked text often lower
            expected_entropy = np.log(len(word_freq)) * 0.7  # Rough expected
            entropy_deviation = abs(text_entropy - expected_entropy) / max(expected_entropy, 1)
            result['entropy_score'] = float(entropy_deviation)

            # 2. Bigram distribution anomaly
            bigrams = [f"{words[i]}_{words[i+1]}" for i in range(len(words)-1)]
            bigram_freq = Counter(bigrams)
            unique_bigram_ratio = len(bigram_freq) / len(bigrams) if bigrams else 1.0

            # 3. Token position bias (watermarks often bias odd/even positions)
            odd_words = [words[i] for i in range(1, len(words), 2)]
            even_words = [words[i] for i in range(0, len(words), 2)]
            odd_unique = len(set(odd_words)) / max(len(odd_words), 1)
            even_unique = len(set(even_words)) / max(len(even_words), 1)
            position_bias = abs(odd_unique - even_unique)
            result['token_bias_score'] = float(position_bias)

            # 4. Character-level distribution test
            chars = [c for c in text.lower() if c.isalpha()]
            char_freq = Counter(chars)
            if len(char_freq) > 10:
                observed = np.array([char_freq.get(chr(c), 0) for c in range(ord('a'), ord('z')+1)])
                # Expected English character frequencies
                expected_freq = np.array([8.2, 1.5, 2.8, 4.3, 12.7, 2.2, 2.0, 6.1, 7.0, 0.2,
                                          0.8, 4.0, 2.4, 6.7, 7.5, 1.9, 0.1, 6.0, 6.3, 9.1,
                                          2.8, 1.0, 2.4, 0.2, 2.0, 0.1])
                expected_freq = expected_freq / expected_freq.sum() * sum(observed)
                expected_freq = np.maximum(expected_freq, 1)

                chi2 = np.sum((observed - expected_freq)**2 / expected_freq)
                dof = len(observed) - 1
                # Normalize chi2 by degrees of freedom
                chi2_normalized = chi2 / dof if dof > 0 else 0

                # Watermarked text deviates from expected distribution
                if chi2_normalized > 3:
                    result['confidence'] += 0.3

            # 5. Repetition pattern score
            window = 5
            repetitions = 0
            for i in range(len(words) - window):
                segment = tuple(words[i:i+window])
                for j in range(i+window, len(words) - window):
                    if tuple(words[j:j+window]) == segment:
                        repetitions += 1
            result['repetition_score'] = float(repetitions / max(len(words), 1))

            # Aggregate confidence
            scores = [
                min(entropy_deviation * 2, 0.3),
                min(position_bias * 5, 0.3),
                0.2 if unique_bigram_ratio < 0.8 else 0,
                min(result['repetition_score'] * 10, 0.2),
            ]
            result['confidence'] = min(sum(scores) + result['confidence'], 1.0)
            result['has_watermark'] = result['confidence'] > 0.5

        except Exception as e:
            logger.error(f"Text watermark detection failed: {e}")

        return result

    def detect_invisible_watermark(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Enhanced invisible watermark detection combining multiple spectral methods.

        Detects watermarks embedded in the spatial frequency domain that are
        invisible to human eyes but persist through common image transformations.
        """
        result = {
            'has_watermark': False,
            'confidence': 0.0,
            'method_scores': {},
        }

        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(float)

            # Method 1: Wavelet-like multi-scale analysis
            scales = [2, 4, 8, 16]
            scale_energies = []
            for s in scales:
                blurred = cv2.GaussianBlur(gray, (s*2+1, s*2+1), s)
                detail = gray - blurred
                scale_energies.append(np.std(detail))

            # Watermarks create anomalous energy at specific scales
            energy_cv = np.std(scale_energies) / (np.mean(scale_energies) + 1e-10)
            result['method_scores']['multiscale'] = float(min(energy_cv, 1.0))

            # Method 2: Block-wise DCT consistency
            h, w = gray.shape
            block_size = 16
            block_stds = []
            for i in range(0, h - block_size, block_size):
                for j in range(0, w - block_size, block_size):
                    block = gray[i:i+block_size, j:j+block_size]
                    dct_block = fftpack.dct(fftpack.dct(block.T, norm='ortho').T, norm='ortho')
                    mid = dct_block[4:12, 4:12]
                    block_stds.append(np.std(mid))

            block_stds = np.array(block_stds)
            # Watermarked images have more uniform mid-frequency DCT energy
            uniformity = 1.0 - (np.std(block_stds) / (np.mean(block_stds) + 1e-10))
            result['method_scores']['dct_uniformity'] = float(max(uniformity, 0))

            # Method 3: Color channel correlation anomaly
            if len(image.shape) == 3 and image.shape[2] >= 3:
                b, g, r = image[:,:,0].astype(float), image[:,:,1].astype(float), image[:,:,2].astype(float)
                rg_corr = np.corrcoef(r.flatten(), g.flatten())[0,1]
                rb_corr = np.corrcoef(r.flatten(), b.flatten())[0,1]
                gb_corr = np.corrcoef(g.flatten(), b.flatten())[0,1]
                # Watermarks can decorrelate channels slightly
                corr_anomaly = max(0, 1.0 - min(abs(rg_corr), abs(rb_corr), abs(gb_corr)))
                result['method_scores']['color_corr'] = float(corr_anomaly)

            # Aggregate
            scores = list(result['method_scores'].values())
            result['confidence'] = float(np.mean(scores)) if scores else 0.0
            result['has_watermark'] = result['confidence'] > 0.4

        except Exception as e:
            logger.error(f"Invisible watermark detection failed: {e}")

        return result

    def generate_report(self, detection_result: Dict) -> str:
        """
        SynthID 탐지 결과를 리포트로 생성

        Args:
            detection_result: detect() 메서드 결과

        Returns:
            마크다운 형식의 리포트
        """
        report_lines = ["## 🔍 워터마크 휴리스틱 (SynthID 검증 아님)", ""]
        report_lines.extend([f"> ⚠️ {detection_result.get('verification_note', 'SynthID 공식 디코더 미연동 — 휴리스틱 결과입니다.')}", ""])

        if not detection_result['has_watermark']:
            report_lines.extend([
                "**상태**: ❌ 워터마크 미탐지",
                f"**신뢰도**: {detection_result['confidence']:.1%}",
                "",
                "이 콘텐츠에서 AI 생성 워터마크가 탐지되지 않았습니다.",
                ""
            ])
        else:
            report_lines.extend([
                "**상태**: ✅ 워터마크 탐지됨",
                f"**신뢰도**: {detection_result['confidence']:.1%}",
                f"**워터마크 유형**: {detection_result['watermark_type']}",
                ""
            ])

            # 탐지 방법
            report_lines.append("### 탐지 방법 결과")
            for method, result in detection_result['detection_methods'].items():
                if isinstance(result, dict):
                    status = "✅" if result.get('detected', False) else "❌"
                    conf = result.get('confidence', 0.0)
                    report_lines.append(f"- **{method.upper()}**: {status} (신뢰도: {conf:.1%})")
            report_lines.append("")

            # 추적 정보
            if detection_result['tracking_info']:
                report_lines.append("### 🎯 추적 정보")
                tracking = detection_result['tracking_info']
                report_lines.append(f"- **생성기 유형**: {tracking.get('generator_type', 'unknown')}")
                report_lines.append(f"- **탐지 신뢰도**: {tracking.get('confidence_level', 0):.1%}")
                if tracking.get('detection_methods_triggered'):
                    methods = ", ".join(tracking['detection_methods_triggered'])
                    report_lines.append(f"- **탐지된 방법**: {methods}")
                report_lines.append("")

        return "\n".join(report_lines)


# 전역 인스턴스
_synthid_detector = None


def get_synthid_detector() -> SynthIDDetector:
    """SynthID 탐지기 싱글톤 인스턴스 반환"""
    global _synthid_detector
    if _synthid_detector is None:
        _synthid_detector = SynthIDDetector()
    return _synthid_detector


if __name__ == "__main__":
    # 테스트
    detector = SynthIDDetector()

    test_file = "test_image.jpg"
    if Path(test_file).exists():
        result = detector.detect(test_file)
        print(detector.generate_report(result))
    else:
        print(f"Test file not found: {test_file}")
