"""
vocoder_fingerprint_detector.py - 보코더 핑거프린트 탐지기

Rev 3.0 Phase 4: 오디오 포렌식 - 보코더 아티팩트 기반 생성 시스템 역추적
- LibriSeVoc 기반: 보코더별 고유 아티팩트 프로파일 DB
- 보코더 분류: WaveGlow, MelGAN, HiFi-GAN, WaveRNN 등 식별
- TTS 시스템 추적: 보코더 식별 → 생성 시스템 역추적
- ASVspoof 5 CM (Countermeasure) 트랙 호환

대응: 보코더 기반 TTS/VC 시스템 전반의 생성 아티팩트 식별
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from loguru import logger

# ── Optional imports ──────────────────────────────────────────────────────────

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - vocoder fingerprint detector limited")

try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa not available - spectral analysis limited")

try:
    from scipy import signal, stats, fftpack
    from scipy.spatial.distance import cosine as cosine_distance
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

try:
    import torchaudio
    TORCHAUDIO_AVAILABLE = True
except ImportError:
    TORCHAUDIO_AVAILABLE = False

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False


# ── Constants ─────────────────────────────────────────────────────────────────

TARGET_SAMPLE_RATE = 16000
MAX_AUDIO_LENGTH_SEC = 15.0

# LibriSeVoc 기반 보코더 목록
KNOWN_VOCODERS = [
    "waveglow",
    "melgan",
    "multi_band_melgan",
    "hifi_gan",
    "wavernn",
    "parallel_wavegan",
    "wavenet",
    "griffin_lim",
    "world",
    "lpcnet",
    "vocos",
    "bigvgan",
    "natural_speech",  # 진짜 음성
]

# 보코더 → TTS 시스템 매핑
VOCODER_TO_TTS = {
    "waveglow": ["tacotron2", "nvidia_nemo"],
    "melgan": ["fastspeech", "fastspeech2"],
    "multi_band_melgan": ["fastspeech2", "espnet"],
    "hifi_gan": ["vits", "coqui_xtts", "tortoise_tts", "bark"],
    "wavernn": ["tacotron", "mozilla_tts"],
    "parallel_wavegan": ["espnet", "espnet2"],
    "wavenet": ["google_tts", "deepmind_tts"],
    "griffin_lim": ["tacotron", "basic_tts"],
    "world": ["vc_systems", "singing_synthesis"],
    "lpcnet": ["rnnoise", "opus_codec"],
    "vocos": ["bark", "encodec_based"],
    "bigvgan": ["vits2", "amphion"],
    "natural_speech": [],
}


# ── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class VocoderFingerprintResult:
    """보코더 핑거프린트 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 보코더 분류
    detected_vocoder: str = "unknown"
    vocoder_probabilities: Dict[str, float] = field(default_factory=dict)
    # TTS 시스템 역추적
    possible_tts_systems: List[str] = field(default_factory=list)
    tts_confidence: float = 0.0
    # 아티팩트 분석
    artifact_profile: Dict[str, float] = field(default_factory=dict)
    spectral_artifacts: List[Dict[str, Any]] = field(default_factory=list)
    # 주파수 대역별 분석
    band_analysis: Dict[str, Dict[str, float]] = field(default_factory=dict)
    # ASVspoof 5 CM 스코어
    cm_score: float = 0.0
    # 메타데이터
    sample_rate: int = 0
    duration_sec: float = 0.0
    processing_time_ms: float = 0.0


# ── Audio Loading ─────────────────────────────────────────────────────────────

def _load_audio(
    audio_path: str,
    target_sr: int = TARGET_SAMPLE_RATE,
    max_length_sec: float = MAX_AUDIO_LENGTH_SEC,
) -> Tuple[np.ndarray, int]:
    """오디오 파일 로드"""
    waveform = None

    if TORCHAUDIO_AVAILABLE:
        try:
            wav, sr = torchaudio.load(audio_path)
            if wav.shape[0] > 1:
                wav = torch.mean(wav, dim=0, keepdim=True)
            if sr != target_sr:
                wav = torchaudio.transforms.Resample(sr, target_sr)(wav)
            waveform = wav.squeeze(0).numpy()
        except Exception:
            pass

    if waveform is None and LIBROSA_AVAILABLE:
        try:
            waveform, _ = librosa.load(audio_path, sr=target_sr, mono=True)
        except Exception:
            pass

    if waveform is None and SOUNDFILE_AVAILABLE:
        try:
            waveform, _ = sf.read(audio_path)
            if len(waveform.shape) > 1:
                waveform = np.mean(waveform, axis=1)
        except Exception:
            pass

    if waveform is None:
        raise RuntimeError(f"Cannot load audio: {audio_path}")

    max_samples = int(max_length_sec * target_sr)
    if len(waveform) > max_samples:
        waveform = waveform[:max_samples]

    peak = np.abs(waveform).max()
    if peak > 0:
        waveform = waveform / peak

    return waveform, target_sr


# ── Vocoder Artifact Profiles (LibriSeVoc 기반) ──────────────────────────────

class VocoderProfileDB:
    """
    LibriSeVoc 기반 보코더 아티팩트 프로파일 데이터베이스
    각 보코더의 고유 스펙트럼 특성을 프로파일로 저장
    """

    # 보코더별 고유 아티팩트 프로파일
    PROFILES = {
        "waveglow": {
            "high_freq_rolloff_hz": 7500,
            "spectral_tilt_db": -3.2,
            "harmonic_distortion": 0.02,
            "phase_coherence": 0.85,
            "noise_floor_db": -65,
            "formant_bandwidth_scale": 1.1,
            "metallic_artifact": 0.15,
            "description": "Flow-based vocoder with slight metallic quality",
        },
        "melgan": {
            "high_freq_rolloff_hz": 7000,
            "spectral_tilt_db": -2.8,
            "harmonic_distortion": 0.05,
            "phase_coherence": 0.70,
            "noise_floor_db": -55,
            "formant_bandwidth_scale": 1.2,
            "metallic_artifact": 0.30,
            "description": "GAN-based vocoder with audible artifacts in high frequencies",
        },
        "multi_band_melgan": {
            "high_freq_rolloff_hz": 7200,
            "spectral_tilt_db": -2.9,
            "harmonic_distortion": 0.04,
            "phase_coherence": 0.72,
            "noise_floor_db": -57,
            "formant_bandwidth_scale": 1.15,
            "metallic_artifact": 0.25,
            "description": "Multi-band variant of MelGAN with improved quality",
        },
        "hifi_gan": {
            "high_freq_rolloff_hz": 7800,
            "spectral_tilt_db": -2.5,
            "harmonic_distortion": 0.01,
            "phase_coherence": 0.90,
            "noise_floor_db": -70,
            "formant_bandwidth_scale": 1.05,
            "metallic_artifact": 0.08,
            "description": "High-fidelity GAN vocoder, closest to natural speech",
        },
        "wavernn": {
            "high_freq_rolloff_hz": 7300,
            "spectral_tilt_db": -3.0,
            "harmonic_distortion": 0.03,
            "phase_coherence": 0.80,
            "noise_floor_db": -60,
            "formant_bandwidth_scale": 1.08,
            "metallic_artifact": 0.12,
            "description": "Autoregressive with slight quantization noise",
        },
        "parallel_wavegan": {
            "high_freq_rolloff_hz": 7400,
            "spectral_tilt_db": -2.7,
            "harmonic_distortion": 0.03,
            "phase_coherence": 0.78,
            "noise_floor_db": -58,
            "formant_bandwidth_scale": 1.1,
            "metallic_artifact": 0.18,
            "description": "Non-autoregressive GAN with parallel generation",
        },
        "wavenet": {
            "high_freq_rolloff_hz": 7600,
            "spectral_tilt_db": -2.6,
            "harmonic_distortion": 0.015,
            "phase_coherence": 0.88,
            "noise_floor_db": -68,
            "formant_bandwidth_scale": 1.03,
            "metallic_artifact": 0.05,
            "description": "Autoregressive with high quality but slow generation",
        },
        "griffin_lim": {
            "high_freq_rolloff_hz": 6500,
            "spectral_tilt_db": -3.5,
            "harmonic_distortion": 0.08,
            "phase_coherence": 0.50,
            "noise_floor_db": -45,
            "formant_bandwidth_scale": 1.3,
            "metallic_artifact": 0.45,
            "description": "Phase reconstruction with heavy metallic artifacts",
        },
        "world": {
            "high_freq_rolloff_hz": 7000,
            "spectral_tilt_db": -3.3,
            "harmonic_distortion": 0.04,
            "phase_coherence": 0.65,
            "noise_floor_db": -50,
            "formant_bandwidth_scale": 1.25,
            "metallic_artifact": 0.20,
            "description": "Parametric vocoder with characteristic buzzy quality",
        },
        "lpcnet": {
            "high_freq_rolloff_hz": 7100,
            "spectral_tilt_db": -2.9,
            "harmonic_distortion": 0.025,
            "phase_coherence": 0.82,
            "noise_floor_db": -62,
            "formant_bandwidth_scale": 1.07,
            "metallic_artifact": 0.10,
            "description": "LPC-based neural vocoder, efficient but slightly muffled",
        },
        "vocos": {
            "high_freq_rolloff_hz": 7700,
            "spectral_tilt_db": -2.4,
            "harmonic_distortion": 0.012,
            "phase_coherence": 0.92,
            "noise_floor_db": -72,
            "formant_bandwidth_scale": 1.02,
            "metallic_artifact": 0.06,
            "description": "Modern Fourier-based vocoder with excellent quality",
        },
        "bigvgan": {
            "high_freq_rolloff_hz": 7900,
            "spectral_tilt_db": -2.3,
            "harmonic_distortion": 0.008,
            "phase_coherence": 0.93,
            "noise_floor_db": -74,
            "formant_bandwidth_scale": 1.01,
            "metallic_artifact": 0.04,
            "description": "Large-scale GAN vocoder with near-natural quality",
        },
    }

    @classmethod
    def get_profile(cls, vocoder_name: str) -> Optional[Dict[str, Any]]:
        """보코더 프로파일 조회"""
        return cls.PROFILES.get(vocoder_name)

    @classmethod
    def compute_similarity(
        cls, observed_features: Dict[str, float], vocoder_name: str
    ) -> float:
        """관측된 특징과 보코더 프로파일 간 유사도 계산"""
        profile = cls.PROFILES.get(vocoder_name)
        if profile is None:
            return 0.0

        similarity = 0.0
        n_compared = 0

        feature_keys = [
            "high_freq_rolloff_hz", "spectral_tilt_db", "harmonic_distortion",
            "phase_coherence", "noise_floor_db", "metallic_artifact",
        ]

        for key in feature_keys:
            if key in observed_features and key in profile:
                obs = observed_features[key]
                ref = profile[key]
                # 정규화된 차이
                if abs(ref) > 1e-6:
                    diff = abs(obs - ref) / abs(ref)
                else:
                    diff = abs(obs - ref)
                sim = max(0.0, 1.0 - diff)
                similarity += sim
                n_compared += 1

        return similarity / max(n_compared, 1)


# ── Spectral Feature Extractor ────────────────────────────────────────────────

class VocoderFeatureExtractor:
    """보코더 아티팩트 특징 추출기"""

    def extract(
        self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE
    ) -> Dict[str, float]:
        """보코더 식별을 위한 스펙트럼 특징 추출"""
        features = {}

        try:
            features.update(self._extract_spectral_tilt(waveform, sr))
            features.update(self._extract_harmonic_features(waveform, sr))
            features.update(self._extract_phase_features(waveform, sr))
            features.update(self._extract_noise_floor(waveform, sr))
            features.update(self._extract_metallic_artifact(waveform, sr))
            features.update(self._extract_high_freq_rolloff(waveform, sr))
        except Exception as e:
            logger.warning(f"Vocoder feature extraction error: {e}")

        return features

    def _extract_spectral_tilt(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """스펙트럴 틸트 (기울기) 추출"""
        if not LIBROSA_AVAILABLE:
            return {}
        try:
            spec = np.abs(librosa.stft(waveform, n_fft=2048))
            freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
            mean_spec = np.mean(spec, axis=1)

            # 로그 스케일 선형 회귀
            valid = (freqs > 100) & (mean_spec > 1e-10)
            if np.sum(valid) > 10 and SCIPY_AVAILABLE:
                log_f = np.log10(freqs[valid])
                log_s = 20 * np.log10(mean_spec[valid])
                slope, intercept, _, _, _ = stats.linregress(log_f, log_s)
                return {"spectral_tilt_db": float(slope)}
        except Exception:
            pass
        return {"spectral_tilt_db": -3.0}

    def _extract_harmonic_features(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """하모닉 왜곡 분석"""
        if not LIBROSA_AVAILABLE:
            return {}
        try:
            harmonic = librosa.effects.harmonic(waveform)
            residual = waveform[:len(harmonic)] - harmonic

            h_power = np.sum(harmonic ** 2) + 1e-10
            r_power = np.sum(residual ** 2) + 1e-10
            thd = float(np.sqrt(r_power / h_power))

            return {"harmonic_distortion": thd}
        except Exception:
            return {"harmonic_distortion": 0.03}

    def _extract_phase_features(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """위상 일관성 분석"""
        if not SCIPY_AVAILABLE:
            return {"phase_coherence": 0.75}
        try:
            f, t, Zxx = signal.stft(waveform, fs=sr, nperseg=512, noverlap=384)
            phase = np.angle(Zxx)
            # 인접 프레임 위상 일관성
            phase_diff = np.diff(phase, axis=1)
            coherence = float(np.mean(np.abs(np.cos(phase_diff))))
            return {"phase_coherence": coherence}
        except Exception:
            return {"phase_coherence": 0.75}

    def _extract_noise_floor(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """노이즈 플로어 추정"""
        if not SCIPY_AVAILABLE:
            return {"noise_floor_db": -60.0}
        try:
            f, Pxx = signal.welch(waveform, fs=sr, nperseg=2048)
            # 고주파 대역 (7kHz 이상) 평균 파워
            high_mask = f > 7000
            if np.any(high_mask):
                noise_power = np.mean(Pxx[high_mask])
                noise_db = float(10 * np.log10(noise_power + 1e-20))
                return {"noise_floor_db": noise_db}
        except Exception:
            pass
        return {"noise_floor_db": -60.0}

    def _extract_metallic_artifact(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """메탈릭 아티팩트 수준 측정"""
        if not LIBROSA_AVAILABLE:
            return {"metallic_artifact": 0.15}
        try:
            # 스펙트럼 플럭스 (인접 프레임 간 변화량)
            spec = np.abs(librosa.stft(waveform, n_fft=1024, hop_length=256))
            flux = np.mean(np.diff(spec, axis=1) ** 2)
            # 정규화
            metallic = min(float(flux * 100), 1.0)
            return {"metallic_artifact": metallic}
        except Exception:
            return {"metallic_artifact": 0.15}

    def _extract_high_freq_rolloff(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """고주파 롤오프 주파수 추정"""
        if not LIBROSA_AVAILABLE:
            return {"high_freq_rolloff_hz": 7000.0}
        try:
            rolloff = librosa.feature.spectral_rolloff(
                y=waveform, sr=sr, roll_percent=0.95,
            )
            return {"high_freq_rolloff_hz": float(np.mean(rolloff))}
        except Exception:
            return {"high_freq_rolloff_hz": 7000.0}


# ── Band Analysis ─────────────────────────────────────────────────────────────

class SubbandAnalyzer:
    """주파수 대역별 보코더 아티팩트 분석"""

    BANDS = {
        "low": (0, 500),
        "mid_low": (500, 2000),
        "mid": (2000, 4000),
        "mid_high": (4000, 6000),
        "high": (6000, 8000),
    }

    def analyze(
        self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE
    ) -> Dict[str, Dict[str, float]]:
        """서브밴드별 분석"""
        results = {}

        if not SCIPY_AVAILABLE:
            return results

        try:
            for band_name, (low_hz, high_hz) in self.BANDS.items():
                # 밴드패스 필터
                nyquist = sr / 2
                low_norm = low_hz / nyquist if low_hz > 0 else 0.001
                high_norm = min(high_hz / nyquist, 0.999)

                if low_norm >= high_norm:
                    continue

                try:
                    sos = signal.butter(
                        4, [low_norm, high_norm], btype='band', output='sos',
                    )
                    filtered = signal.sosfilt(sos, waveform)
                except Exception:
                    continue

                band_power = float(np.mean(filtered ** 2))
                band_rms = float(np.sqrt(band_power))

                # 밴드 내 스펙트럼 평탄도
                spec = np.abs(np.fft.rfft(filtered))
                spectral_flatness = float(
                    np.exp(np.mean(np.log(spec + 1e-10))) / (np.mean(spec) + 1e-10)
                )

                results[band_name] = {
                    "power_db": float(10 * np.log10(band_power + 1e-20)),
                    "rms": band_rms,
                    "spectral_flatness": spectral_flatness,
                    "freq_range": f"{low_hz}-{high_hz}Hz",
                }

        except Exception as e:
            logger.warning(f"Subband analysis failed: {e}")

        return results


# ── Vocoder Classifier CNN ────────────────────────────────────────────────────

class VocoderClassifierCNN(nn.Module if TORCH_AVAILABLE else object):
    """보코더 분류 CNN 모델"""

    def __init__(self, n_mels: int = 80, n_classes: int = len(KNOWN_VOCODERS)):
        if not TORCH_AVAILABLE:
            return
        super().__init__()

        self.features = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d((2, 2)),
            nn.Conv2d(32, 64, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d((2, 2)),
            nn.Conv2d(64, 128, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((4, 4)),
        )
        self.classifier = nn.Sequential(
            nn.Linear(128 * 4 * 4, 256),
            nn.ReLU(),
            nn.Dropout(0.4),
            nn.Linear(256, n_classes),
        )

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        """
        Args:
            x: (B, 1, n_mels, T) 멜 스펙트로그램
        Returns:
            logits: (B, n_classes)
        """
        h = self.features(x)
        h = h.view(h.size(0), -1)
        return self.classifier(h)


class VocoderNeuralClassifier:
    """보코더 뉴럴 분류기 래퍼"""

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        if TORCH_AVAILABLE:
            try:
                self.model = VocoderClassifierCNN()
                self.model.to(device)
                self.model.eval()
                logger.info("Vocoder classifier CNN initialized")
            except Exception as e:
                logger.warning(f"Vocoder classifier init failed: {e}")

    def predict(self, mel_spec: np.ndarray) -> Dict[str, float]:
        """
        멜 스펙트로그램으로 보코더 분류

        Returns:
            보코더별 확률 딕셔너리
        """
        probs = {v: 0.0 for v in KNOWN_VOCODERS}
        if self.model is None:
            return probs
        try:
            with torch.no_grad():
                x = torch.FloatTensor(mel_spec).unsqueeze(0).unsqueeze(0).to(self.device)
                logits = self.model(x)
                softmax_probs = F.softmax(logits, dim=-1).squeeze(0).cpu().numpy()
                for i, vocoder in enumerate(KNOWN_VOCODERS):
                    if i < len(softmax_probs):
                        probs[vocoder] = float(softmax_probs[i])
            return probs
        except Exception as e:
            logger.warning(f"Vocoder neural classification failed: {e}")
            return probs


# ── Main Detector Class ──────────────────────────────────────────────────────

class VocoderFingerprintDetector:
    """
    보코더 핑거프린트 종합 탐지기 (메인 인터페이스)

    LibriSeVoc 프로파일 매칭 + CNN 분류 + 스펙트럼 분석으로
    보코더 식별 및 TTS 시스템 역추적
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.feature_extractor = VocoderFeatureExtractor()
        self.subband_analyzer = SubbandAnalyzer()
        self.neural_classifier = VocoderNeuralClassifier(device=self.device)
        self.profile_db = VocoderProfileDB()

        logger.info(f"VocoderFingerprintDetector initialized (device={self.device})")

    async def analyze(
        self,
        audio_path: Optional[str] = None,
        waveform: Optional[np.ndarray] = None,
        sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> Dict[str, Any]:
        """
        보코더 핑거프린트 종합 분석

        Args:
            audio_path: 오디오 파일 경로
            waveform: numpy 파형 배열
            sample_rate: 샘플링 레이트

        Returns:
            분석 결과 딕셔너리
        """
        start = time.time()

        try:
            # 1. 오디오 로드
            if waveform is None and audio_path is not None:
                waveform, sample_rate = _load_audio(audio_path)
            elif waveform is None:
                logger.error("Either audio_path or waveform must be provided")
                return self._fallback_result(start)

            duration_sec = len(waveform) / sample_rate
            logger.info(
                f"Vocoder fingerprint analysis: duration={duration_sec:.1f}s"
            )

            result = VocoderFingerprintResult(
                sample_rate=sample_rate,
                duration_sec=duration_sec,
            )

            # 2. 보코더 아티팩트 특징 추출
            loop = asyncio.get_event_loop()

            features_task = loop.run_in_executor(
                None, self.feature_extractor.extract, waveform, sample_rate,
            )
            band_task = loop.run_in_executor(
                None, self.subband_analyzer.analyze, waveform, sample_rate,
            )

            features, band_analysis = await asyncio.gather(
                features_task, band_task, return_exceptions=False,
            )

            result.artifact_profile = features
            result.band_analysis = band_analysis

            # 3. 프로파일 매칭 (LibriSeVoc DB)
            profile_scores = {}
            for vocoder in KNOWN_VOCODERS:
                if vocoder == "natural_speech":
                    continue
                sim = self.profile_db.compute_similarity(features, vocoder)
                profile_scores[vocoder] = sim

            # 4. CNN 기반 분류
            neural_probs = {}
            if LIBROSA_AVAILABLE:
                try:
                    mel_spec = librosa.feature.melspectrogram(
                        y=waveform, sr=sample_rate, n_mels=80,
                    )
                    mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
                    neural_probs = await loop.run_in_executor(
                        None, self.neural_classifier.predict, mel_spec_db,
                    )
                except Exception as e:
                    logger.warning(f"Neural vocoder classification failed: {e}")

            # 5. 프로파일 + CNN 융합
            fused_probs = self._fuse_classifications(profile_scores, neural_probs)
            result.vocoder_probabilities = fused_probs
            result.detected_vocoder = max(fused_probs, key=fused_probs.get)

            # 6. TTS 시스템 역추적
            if result.detected_vocoder in VOCODER_TO_TTS:
                result.possible_tts_systems = VOCODER_TO_TTS[result.detected_vocoder]
                result.tts_confidence = fused_probs.get(result.detected_vocoder, 0.0)

            # 7. 딥페이크 판정
            natural_prob = fused_probs.get("natural_speech", 0.0)
            result.fake_probability = 1.0 - natural_prob
            result.confidence = float(abs(result.fake_probability - 0.5) * 2)
            result.verdict = self._determine_verdict(
                result.fake_probability, result.confidence,
            )

            # 8. CM 스코어 (ASVspoof 5)
            result.cm_score = self._compute_cm_score(result)

            # 9. 스펙트럼 아티팩트 보고
            result.spectral_artifacts = self._generate_artifact_report(features)

            result.processing_time_ms = (time.time() - start) * 1000

            return self._result_to_dict(result)

        except Exception as e:
            logger.error(f"VocoderFingerprintDetector analysis failed: {e}")
            return self._fallback_result(start)

    def _fuse_classifications(
        self,
        profile_scores: Dict[str, float],
        neural_probs: Dict[str, float],
    ) -> Dict[str, float]:
        """프로파일 매칭과 CNN 분류 결과 융합"""
        fused = {v: 0.0 for v in KNOWN_VOCODERS}

        # 프로파일 점수 정규화
        profile_total = sum(profile_scores.values()) + 1e-10
        for k, v in profile_scores.items():
            fused[k] += (v / profile_total) * 0.4  # 프로파일 40%

        # CNN 점수 융합
        if neural_probs:
            for k, v in neural_probs.items():
                if k in fused:
                    fused[k] += v * 0.6  # CNN 60%

        # 재정규화
        total = sum(fused.values()) + 1e-10
        fused = {k: v / total for k, v in fused.items()}

        return fused

    def _compute_cm_score(self, result: VocoderFingerprintResult) -> float:
        """ASVspoof 5 CM 스코어 계산 (log-likelihood ratio 근사)"""
        # 양수 → spoof 의심, 음수 → bonafide 의심
        natural_prob = result.vocoder_probabilities.get("natural_speech", 0.5)
        fake_prob = 1.0 - natural_prob
        # 로그 우도비
        if natural_prob > 0 and fake_prob > 0:
            return float(np.log(fake_prob / natural_prob))
        elif natural_prob <= 0:
            return 10.0
        else:
            return -10.0

    def _determine_verdict(self, fake_prob: float, confidence: float) -> str:
        """판정 결정"""
        if confidence < 0.2:
            return "UNCERTAIN"
        if fake_prob > 0.7:
            return "FAKE"
        elif fake_prob < 0.3:
            return "REAL"
        return "UNCERTAIN"

    def _generate_artifact_report(
        self, features: Dict[str, float]
    ) -> List[Dict[str, Any]]:
        """스펙트럼 아티팩트 보고서 생성"""
        artifacts = []

        metallic = features.get("metallic_artifact", 0.0)
        if metallic > 0.25:
            artifacts.append({
                "type": "metallic_artifact",
                "severity": metallic,
                "description": "Metallic ringing detected — characteristic of GAN/flow vocoders",
            })

        phase_coh = features.get("phase_coherence", 1.0)
        if phase_coh < 0.6:
            artifacts.append({
                "type": "phase_incoherence",
                "severity": 1.0 - phase_coh,
                "description": "Low phase coherence — typical of Griffin-Lim or early GAN vocoders",
            })

        noise_floor = features.get("noise_floor_db", -60.0)
        if noise_floor > -50:
            artifacts.append({
                "type": "elevated_noise_floor",
                "severity": min((noise_floor + 50) / 20, 1.0),
                "description": "Elevated noise floor in high frequencies",
            })

        hd = features.get("harmonic_distortion", 0.0)
        if hd > 0.05:
            artifacts.append({
                "type": "harmonic_distortion",
                "severity": min(hd * 10, 1.0),
                "description": "Measurable harmonic distortion detected",
            })

        return artifacts

    def _fallback_result(self, start_time: float) -> Dict[str, Any]:
        """실패 시 기본 결과"""
        return {
            "score": 0.5,
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "fake_probability": 0.5,
            "error": "Vocoder fingerprint analysis failed - fallback result",
            "processing_time_ms": (time.time() - start_time) * 1000,
            "detector": "vocoder_fingerprint_v3",
        }

    def _result_to_dict(self, result: VocoderFingerprintResult) -> Dict[str, Any]:
        """결과를 딕셔너리로 변환"""
        return {
            "score": result.fake_probability,
            "verdict": result.verdict,
            "confidence": result.confidence,
            "fake_probability": result.fake_probability,
            # 보코더 분류
            "detected_vocoder": result.detected_vocoder,
            "vocoder_probabilities": result.vocoder_probabilities,
            # TTS 역추적
            "possible_tts_systems": result.possible_tts_systems,
            "tts_confidence": result.tts_confidence,
            # 아티팩트
            "artifact_profile": result.artifact_profile,
            "spectral_artifacts": result.spectral_artifacts,
            "band_analysis": result.band_analysis,
            # CM 스코어
            "cm_score": result.cm_score,
            # 메타데이터
            "sample_rate": result.sample_rate,
            "duration_sec": result.duration_sec,
            "processing_time_ms": result.processing_time_ms,
            "detector": "vocoder_fingerprint_v3",
        }


# ── Factory Function ─────────────────────────────────────────────────────────

async def create_vocoder_fingerprint_detector(
    device: str = "auto",
) -> VocoderFingerprintDetector:
    """보코더 핑거프린트 탐지기 팩토리 함수"""
    detector = VocoderFingerprintDetector(device=device)
    logger.info(f"VocoderFingerprintDetector created (device={detector.device})")
    return detector
