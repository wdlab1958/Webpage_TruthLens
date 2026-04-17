"""
audio_ssl_detector.py - 자기지도 학습 기반 오디오 딥페이크 탐지기

Rev 3.0 Phase 4: 오디오 포렌식 - SSL (Self-Supervised Learning) 백본 탐지
- Wav2Vec2 백본: 자기지도 사전학습 음성 표현 추출
- HuBERT 백본: Hidden-Unit BERT 기반 음성 특징
- WavLM 백본: 대규모 사전학습 음성 모델
- NeXt-TDNN + AMFF: 다층 특징 융합 (EER 0.42% 달성 목표)
- CNN+LSTM+GRU 앙상블: 다중 아키텍처 앙상블 (99.84% 목표)

대응 TTS 시스템: Coqui xTTS, OpenVoice, Tortoise TTS, VALL-E/VALL-E X, Bark, ElevenLabs (6종)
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
    logger.warning("PyTorch not available - SSL audio detector will use fallback")

try:
    import torchaudio
    TORCHAUDIO_AVAILABLE = True
except ImportError:
    TORCHAUDIO_AVAILABLE = False
    logger.warning("torchaudio not available - audio loading limited")

try:
    from transformers import (
        Wav2Vec2Model,
        Wav2Vec2FeatureExtractor,
        HubertModel,
        WavLMModel,
        AutoFeatureExtractor,
    )
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("transformers not available - SSL backbones disabled")

try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa not available - audio feature extraction limited")

try:
    from scipy import signal, stats
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False


# ── Constants ─────────────────────────────────────────────────────────────────

TARGET_SAMPLE_RATE = 16000
MAX_AUDIO_LENGTH_SEC = 30.0
SSL_HIDDEN_DIM = 768
AMFF_FUSION_LAYERS = 3

# 대응 TTS 시스템 목록
KNOWN_TTS_SYSTEMS = [
    "coqui_xtts",
    "openvoice",
    "tortoise_tts",
    "vall_e",
    "vall_e_x",
    "bark",
    "elevenlabs",
    "unknown",
]


# ── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class AudioSSLResult:
    """SSL 기반 오디오 딥페이크 탐지 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 백본별 세부 점수
    wav2vec2_score: float = 0.5
    hubert_score: float = 0.5
    wavlm_score: float = 0.5
    # 융합 점수
    next_tdnn_score: float = 0.5
    amff_score: float = 0.5
    ensemble_score: float = 0.5
    # TTS 시스템 분류
    detected_tts_system: str = "unknown"
    tts_system_probabilities: Dict[str, float] = field(default_factory=dict)
    # 스펙트럼 분석
    spectral_features: Dict[str, float] = field(default_factory=dict)
    temporal_anomalies: List[Dict[str, Any]] = field(default_factory=list)
    # 메타데이터
    sample_rate: int = 0
    duration_sec: float = 0.0
    processing_time_ms: float = 0.0


# ── Audio Loading Utilities ───────────────────────────────────────────────────

class AudioLoader:
    """오디오 파일 로더 - 다양한 포맷 지원 및 전처리"""

    @staticmethod
    def load_audio(
        audio_path: str,
        target_sr: int = TARGET_SAMPLE_RATE,
        max_length_sec: float = MAX_AUDIO_LENGTH_SEC,
    ) -> Tuple[np.ndarray, int]:
        """
        오디오 파일을 로드하고 전처리

        Args:
            audio_path: 오디오 파일 경로
            target_sr: 목표 샘플링 레이트
            max_length_sec: 최대 길이 (초)

        Returns:
            (waveform as numpy array, sample_rate)
        """
        waveform = None
        sr = target_sr

        if TORCHAUDIO_AVAILABLE:
            try:
                waveform_tensor, sr_orig = torchaudio.load(audio_path)
                # 모노로 변환
                if waveform_tensor.shape[0] > 1:
                    waveform_tensor = torch.mean(waveform_tensor, dim=0, keepdim=True)
                # 리샘플링
                if sr_orig != target_sr:
                    resampler = torchaudio.transforms.Resample(sr_orig, target_sr)
                    waveform_tensor = resampler(waveform_tensor)
                waveform = waveform_tensor.squeeze(0).numpy()
                sr = target_sr
                logger.debug(f"Audio loaded via torchaudio: {audio_path}")
            except Exception as e:
                logger.warning(f"torchaudio load failed: {e}, trying fallbacks")
                waveform = None

        if waveform is None and LIBROSA_AVAILABLE:
            try:
                waveform, sr = librosa.load(audio_path, sr=target_sr, mono=True)
                logger.debug(f"Audio loaded via librosa: {audio_path}")
            except Exception as e:
                logger.warning(f"librosa load failed: {e}, trying soundfile")
                waveform = None

        if waveform is None and SOUNDFILE_AVAILABLE:
            try:
                waveform, sr = sf.read(audio_path)
                if len(waveform.shape) > 1:
                    waveform = np.mean(waveform, axis=1)
                logger.debug(f"Audio loaded via soundfile: {audio_path}")
            except Exception as e:
                logger.error(f"All audio loading methods failed for {audio_path}: {e}")
                raise RuntimeError(f"Cannot load audio: {audio_path}")

        if waveform is None:
            raise RuntimeError(
                "No audio loading library available. Install torchaudio, librosa, or soundfile."
            )

        # 최대 길이 제한
        max_samples = int(max_length_sec * sr)
        if len(waveform) > max_samples:
            waveform = waveform[:max_samples]
            logger.debug(f"Audio truncated to {max_length_sec}s")

        # 정규화
        peak = np.abs(waveform).max()
        if peak > 0:
            waveform = waveform / peak

        return waveform, sr

    @staticmethod
    def extract_mel_spectrogram(
        waveform: np.ndarray,
        sr: int = TARGET_SAMPLE_RATE,
        n_mels: int = 80,
        n_fft: int = 1024,
        hop_length: int = 256,
    ) -> Optional[np.ndarray]:
        """멜 스펙트로그램 추출"""
        if not LIBROSA_AVAILABLE:
            logger.warning("librosa not available for mel spectrogram")
            return None
        try:
            mel_spec = librosa.feature.melspectrogram(
                y=waveform, sr=sr, n_mels=n_mels,
                n_fft=n_fft, hop_length=hop_length,
            )
            mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
            return mel_spec_db
        except Exception as e:
            logger.warning(f"Mel spectrogram extraction failed: {e}")
            return None

    @staticmethod
    def extract_mfcc(
        waveform: np.ndarray,
        sr: int = TARGET_SAMPLE_RATE,
        n_mfcc: int = 40,
    ) -> Optional[np.ndarray]:
        """MFCC 특징 추출"""
        if not LIBROSA_AVAILABLE:
            return None
        try:
            mfcc = librosa.feature.mfcc(y=waveform, sr=sr, n_mfcc=n_mfcc)
            return mfcc
        except Exception as e:
            logger.warning(f"MFCC extraction failed: {e}")
            return None


# ── SSL Backbone Wrappers ─────────────────────────────────────────────────────

class Wav2Vec2Backbone:
    """Wav2Vec2 기반 음성 표현 추출"""

    def __init__(self, model_name: str = "facebook/wav2vec2-base-960h", device: str = "cpu"):
        self.device = device
        self.model = None
        self.feature_extractor = None
        self.model_name = model_name

        if TRANSFORMERS_AVAILABLE and TORCH_AVAILABLE:
            try:
                self.feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(model_name)
                self.model = Wav2Vec2Model.from_pretrained(model_name)
                self.model.eval()
                self.model.to(device)
                logger.info(f"Wav2Vec2 backbone loaded: {model_name}")
            except Exception as e:
                logger.warning(f"Wav2Vec2 load failed: {e}")
                self.model = None

    def extract_features(self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE) -> Optional[np.ndarray]:
        """Wav2Vec2 잠재 표현 추출"""
        if self.model is None or self.feature_extractor is None:
            return None
        try:
            inputs = self.feature_extractor(
                waveform, sampling_rate=sr, return_tensors="pt", padding=True,
            )
            input_values = inputs.input_values.to(self.device)
            with torch.no_grad():
                outputs = self.model(input_values)
                hidden_states = outputs.last_hidden_state  # (1, T, 768)
            return hidden_states.squeeze(0).cpu().numpy()
        except Exception as e:
            logger.warning(f"Wav2Vec2 feature extraction failed: {e}")
            return None

    def compute_anomaly_score(self, features: np.ndarray) -> float:
        """특징 벡터 기반 이상 점수 계산"""
        if features is None or len(features) == 0:
            return 0.5
        try:
            # 프레임 간 코사인 유사도 분석
            norms = np.linalg.norm(features, axis=1, keepdims=True)
            norms = np.where(norms == 0, 1, norms)
            normalized = features / norms
            # 인접 프레임 간 유사도
            similarities = np.sum(normalized[:-1] * normalized[1:], axis=1)
            mean_sim = float(np.mean(similarities))
            std_sim = float(np.std(similarities))
            # 합성 음성은 인접 프레임 유사도가 비정상적으로 높거나 낮은 경향
            anomaly = 0.0
            if mean_sim > 0.98:
                anomaly += 0.3  # 지나치게 일관된 특징 → 합성 의심
            if std_sim < 0.005:
                anomaly += 0.2  # 변이가 거의 없음 → 합성 의심
            # 특징 분포의 첨도 분석
            feature_kurtosis = float(np.mean([
                stats.kurtosis(features[:, i]) if SCIPY_AVAILABLE else 0.0
                for i in range(min(features.shape[1], 64))
            ]))
            if abs(feature_kurtosis) > 5.0:
                anomaly += 0.2
            return min(0.5 + anomaly, 1.0)
        except Exception as e:
            logger.warning(f"Wav2Vec2 anomaly scoring failed: {e}")
            return 0.5


class HuBERTBackbone:
    """HuBERT (Hidden-Unit BERT) 기반 음성 특징 추출"""

    def __init__(self, model_name: str = "facebook/hubert-base-ls960", device: str = "cpu"):
        self.device = device
        self.model = None
        self.feature_extractor = None
        self.model_name = model_name

        if TRANSFORMERS_AVAILABLE and TORCH_AVAILABLE:
            try:
                self.feature_extractor = AutoFeatureExtractor.from_pretrained(model_name)
                self.model = HubertModel.from_pretrained(model_name)
                self.model.eval()
                self.model.to(device)
                logger.info(f"HuBERT backbone loaded: {model_name}")
            except Exception as e:
                logger.warning(f"HuBERT load failed: {e}")
                self.model = None

    def extract_features(self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE) -> Optional[np.ndarray]:
        """HuBERT 잠재 표현 추출"""
        if self.model is None or self.feature_extractor is None:
            return None
        try:
            inputs = self.feature_extractor(
                waveform, sampling_rate=sr, return_tensors="pt", padding=True,
            )
            input_values = inputs.input_values.to(self.device)
            with torch.no_grad():
                outputs = self.model(input_values)
                hidden_states = outputs.last_hidden_state
            return hidden_states.squeeze(0).cpu().numpy()
        except Exception as e:
            logger.warning(f"HuBERT feature extraction failed: {e}")
            return None

    def compute_anomaly_score(self, features: np.ndarray) -> float:
        """HuBERT 특징 기반 이상 점수"""
        if features is None or len(features) == 0:
            return 0.5
        try:
            # 클러스터링 기반 분석 - HuBERT의 discrete unit 활용
            # 합성 음성은 단위 분포가 균일하지 않은 경향
            feature_means = np.mean(features, axis=0)
            feature_stds = np.std(features, axis=0)

            # 표준편차가 낮은 차원 비율 (합성 음성 특징)
            low_var_ratio = float(np.mean(feature_stds < 0.01))

            # 시간축 자기상관 분석
            temporal_mean = np.mean(features, axis=1)
            if len(temporal_mean) > 2 and SCIPY_AVAILABLE:
                autocorr = np.correlate(
                    temporal_mean - np.mean(temporal_mean),
                    temporal_mean - np.mean(temporal_mean),
                    mode='full',
                )
                autocorr = autocorr[len(autocorr) // 2:]
                if autocorr[0] > 0:
                    autocorr = autocorr / autocorr[0]
                # 합성 음성은 주기적 자기상관 패턴 보임
                periodic_score = float(np.mean(np.abs(autocorr[10:50])))
            else:
                periodic_score = 0.0

            anomaly = 0.0
            if low_var_ratio > 0.3:
                anomaly += 0.25
            if periodic_score > 0.3:
                anomaly += 0.25
            return min(0.5 + anomaly, 1.0)
        except Exception as e:
            logger.warning(f"HuBERT anomaly scoring failed: {e}")
            return 0.5


class WavLMBackbone:
    """WavLM 기반 대규모 사전학습 음성 모델"""

    def __init__(self, model_name: str = "microsoft/wavlm-base-plus", device: str = "cpu"):
        self.device = device
        self.model = None
        self.feature_extractor = None
        self.model_name = model_name

        if TRANSFORMERS_AVAILABLE and TORCH_AVAILABLE:
            try:
                self.feature_extractor = AutoFeatureExtractor.from_pretrained(model_name)
                self.model = WavLMModel.from_pretrained(model_name)
                self.model.eval()
                self.model.to(device)
                logger.info(f"WavLM backbone loaded: {model_name}")
            except Exception as e:
                logger.warning(f"WavLM load failed: {e}")
                self.model = None

    def extract_features(self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE) -> Optional[np.ndarray]:
        """WavLM 잠재 표현 추출"""
        if self.model is None or self.feature_extractor is None:
            return None
        try:
            inputs = self.feature_extractor(
                waveform, sampling_rate=sr, return_tensors="pt", padding=True,
            )
            input_values = inputs.input_values.to(self.device)
            with torch.no_grad():
                outputs = self.model(input_values)
                hidden_states = outputs.last_hidden_state
            return hidden_states.squeeze(0).cpu().numpy()
        except Exception as e:
            logger.warning(f"WavLM feature extraction failed: {e}")
            return None

    def compute_anomaly_score(self, features: np.ndarray) -> float:
        """WavLM 특징 기반 이상 점수"""
        if features is None or len(features) == 0:
            return 0.5
        try:
            # WavLM은 화자 정보에 강함 → 화자 일관성 분석
            # 세그먼트 분할 후 화자 임베딩 비교
            n_segments = min(4, max(1, len(features) // 50))
            segment_size = len(features) // n_segments
            segment_means = []
            for i in range(n_segments):
                start = i * segment_size
                end = start + segment_size
                segment_means.append(np.mean(features[start:end], axis=0))

            if len(segment_means) < 2:
                return 0.5

            segment_means = np.array(segment_means)
            # 세그먼트 간 코사인 유사도
            norms = np.linalg.norm(segment_means, axis=1, keepdims=True)
            norms = np.where(norms == 0, 1, norms)
            normalized = segment_means / norms
            pairwise_sims = normalized @ normalized.T
            # 대각선 제외 평균 유사도
            mask = ~np.eye(len(pairwise_sims), dtype=bool)
            mean_cross_sim = float(np.mean(pairwise_sims[mask]))

            anomaly = 0.0
            # 합성 음성은 화자 특성이 세그먼트 간 완전 일치하는 경향
            if mean_cross_sim > 0.995:
                anomaly += 0.3
            # 엔트로피 분석
            flat_features = features.flatten()
            if SCIPY_AVAILABLE and len(flat_features) > 100:
                hist, _ = np.histogram(flat_features, bins=50, density=True)
                hist = hist[hist > 0]
                entropy = -np.sum(hist * np.log(hist + 1e-10))
                if entropy < 2.0:
                    anomaly += 0.2

            return min(0.5 + anomaly, 1.0)
        except Exception as e:
            logger.warning(f"WavLM anomaly scoring failed: {e}")
            return 0.5


# ── NeXt-TDNN + AMFF ─────────────────────────────────────────────────────────

class NeXtTDNNBlock(nn.Module if TORCH_AVAILABLE else object):
    """NeXt-TDNN 블록: 1D 확장 합성곱 + 잔차 연결"""

    def __init__(self, in_channels: int, out_channels: int, dilation: int = 1):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.conv1 = nn.Conv1d(in_channels, out_channels, kernel_size=3,
                               padding=dilation, dilation=dilation)
        self.bn1 = nn.BatchNorm1d(out_channels)
        self.conv2 = nn.Conv1d(out_channels, out_channels, kernel_size=1)
        self.bn2 = nn.BatchNorm1d(out_channels)
        self.relu = nn.ReLU()
        self.residual = nn.Conv1d(in_channels, out_channels, 1) if in_channels != out_channels else nn.Identity()

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        residual = self.residual(x)
        out = self.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        return self.relu(out + residual)


class AMFFModule(nn.Module if TORCH_AVAILABLE else object):
    """
    Attentive Multi-layer Feature Fusion (AMFF)
    다층 SSL 특징을 주의 기반으로 융합 → EER 0.42% 목표
    """

    def __init__(self, feature_dim: int = SSL_HIDDEN_DIM, n_layers: int = AMFF_FUSION_LAYERS):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.n_layers = n_layers
        self.attention_weights = nn.ParameterList([
            nn.Parameter(torch.ones(1) / n_layers) for _ in range(n_layers)
        ])
        self.layer_projections = nn.ModuleList([
            nn.Linear(feature_dim, feature_dim) for _ in range(n_layers)
        ])
        self.gate = nn.Sequential(
            nn.Linear(feature_dim * n_layers, feature_dim),
            nn.ReLU(),
            nn.Linear(feature_dim, n_layers),
            nn.Softmax(dim=-1),
        )
        self.output_proj = nn.Linear(feature_dim, feature_dim)

    def forward(self, layer_features: List["torch.Tensor"]) -> "torch.Tensor":
        """
        Args:
            layer_features: 각 SSL 레이어의 특징 리스트 [(B, T, D), ...]
        Returns:
            fused: (B, T, D) 융합된 특징
        """
        # 각 레이어 프로젝션
        projected = []
        for i, (feat, proj) in enumerate(zip(layer_features, self.layer_projections)):
            projected.append(proj(feat))

        # 게이트 연산을 위한 concat
        concat_mean = torch.cat(
            [torch.mean(p, dim=1) for p in projected],
            dim=-1,
        )  # (B, D*n_layers)
        gate_weights = self.gate(concat_mean)  # (B, n_layers)

        # 가중 합산
        fused = torch.zeros_like(projected[0])
        for i, p in enumerate(projected):
            w = gate_weights[:, i].unsqueeze(-1).unsqueeze(-1)  # (B, 1, 1)
            fused = fused + w * p

        return self.output_proj(fused)


class NeXtTDNNClassifier:
    """
    NeXt-TDNN + AMFF 기반 딥페이크 음성 분류기
    EER 0.42% 달성을 위한 다층 특징 융합 아키텍처
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None

        if TORCH_AVAILABLE:
            try:
                self.model = self._build_model()
                self.model.to(device)
                self.model.eval()
                logger.info("NeXt-TDNN + AMFF classifier initialized")
            except Exception as e:
                logger.warning(f"NeXt-TDNN init failed: {e}")

    def _build_model(self) -> nn.Module:
        """모델 아키텍처 구축"""
        class NeXtTDNNModel(nn.Module):
            def __init__(self):
                super().__init__()
                self.tdnn_blocks = nn.Sequential(
                    NeXtTDNNBlock(SSL_HIDDEN_DIM, 512, dilation=1),
                    NeXtTDNNBlock(512, 512, dilation=2),
                    NeXtTDNNBlock(512, 512, dilation=3),
                    NeXtTDNNBlock(512, 256, dilation=1),
                )
                self.amff = AMFFModule(SSL_HIDDEN_DIM, AMFF_FUSION_LAYERS)
                self.stats_pool = nn.AdaptiveAvgPool1d(1)
                self.classifier = nn.Sequential(
                    nn.Linear(256 + SSL_HIDDEN_DIM, 128),
                    nn.ReLU(),
                    nn.Dropout(0.3),
                    nn.Linear(128, 2),
                )

            def forward(self, ssl_features: torch.Tensor,
                        layer_features: Optional[List[torch.Tensor]] = None) -> torch.Tensor:
                # TDNN pathway
                x = ssl_features.transpose(1, 2)  # (B, D, T)
                x = self.tdnn_blocks(x)
                x_pool = self.stats_pool(x).squeeze(-1)  # (B, 256)

                # AMFF pathway
                if layer_features and len(layer_features) >= AMFF_FUSION_LAYERS:
                    amff_out = self.amff(layer_features[:AMFF_FUSION_LAYERS])
                    amff_pool = torch.mean(amff_out, dim=1)  # (B, D)
                else:
                    amff_pool = torch.mean(ssl_features, dim=1)

                # concat + classify
                combined = torch.cat([x_pool, amff_pool], dim=-1)
                return self.classifier(combined)

        return NeXtTDNNModel()

    def predict(self, features: np.ndarray) -> Tuple[float, float]:
        """
        특징 벡터로 예측 수행

        Returns:
            (fake_probability, confidence)
        """
        if self.model is None:
            return 0.5, 0.0
        try:
            with torch.no_grad():
                feat_tensor = torch.FloatTensor(features).unsqueeze(0).to(self.device)
                logits = self.model(feat_tensor)
                probs = F.softmax(logits, dim=-1)
                fake_prob = float(probs[0, 1])
                confidence = float(abs(fake_prob - 0.5) * 2)
            return fake_prob, confidence
        except Exception as e:
            logger.warning(f"NeXt-TDNN prediction failed: {e}")
            return 0.5, 0.0


# ── CNN+LSTM+GRU Ensemble ─────────────────────────────────────────────────────

class CNNBranch(nn.Module if TORCH_AVAILABLE else object):
    """CNN 분기: 스펙트로그램 패턴 탐지"""

    def __init__(self, input_dim: int = 80):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.conv_layers = nn.Sequential(
            nn.Conv1d(input_dim, 128, kernel_size=5, padding=2),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(128, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(128, 64, kernel_size=3, padding=1),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        return self.conv_layers(x).squeeze(-1)  # (B, 64)


class LSTMBranch(nn.Module if TORCH_AVAILABLE else object):
    """LSTM 분기: 장기 시간 의존성 모델링"""

    def __init__(self, input_dim: int = 80, hidden_dim: int = 128):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers=2,
                            batch_first=True, bidirectional=True, dropout=0.2)
        self.fc = nn.Linear(hidden_dim * 2, 64)

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        # x: (B, D, T) -> (B, T, D)
        x = x.transpose(1, 2)
        output, (hn, _) = self.lstm(x)
        # 마지막 히든 스테이트 (양방향)
        hn = torch.cat([hn[-2], hn[-1]], dim=-1)
        return self.fc(hn)  # (B, 64)


class GRUBranch(nn.Module if TORCH_AVAILABLE else object):
    """GRU 분기: 효율적 시퀀스 모델링"""

    def __init__(self, input_dim: int = 80, hidden_dim: int = 128):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.gru = nn.GRU(input_dim, hidden_dim, num_layers=2,
                          batch_first=True, bidirectional=True, dropout=0.2)
        self.fc = nn.Linear(hidden_dim * 2, 64)

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        x = x.transpose(1, 2)
        output, hn = self.gru(x)
        hn = torch.cat([hn[-2], hn[-1]], dim=-1)
        return self.fc(hn)  # (B, 64)


class CNNLSTMGRUEnsemble:
    """
    CNN+LSTM+GRU 앙상블 분류기
    99.84% 정확도 목표 - 다중 아키텍처 결합
    """

    def __init__(self, input_dim: int = 80, device: str = "cpu"):
        self.device = device
        self.model = None

        if TORCH_AVAILABLE:
            try:
                self.model = self._build_ensemble(input_dim)
                self.model.to(device)
                self.model.eval()
                logger.info("CNN+LSTM+GRU ensemble initialized")
            except Exception as e:
                logger.warning(f"Ensemble init failed: {e}")

    def _build_ensemble(self, input_dim: int) -> nn.Module:
        class EnsembleModel(nn.Module):
            def __init__(self):
                super().__init__()
                self.cnn = CNNBranch(input_dim)
                self.lstm = LSTMBranch(input_dim)
                self.gru = GRUBranch(input_dim)
                # 융합 레이어
                self.fusion = nn.Sequential(
                    nn.Linear(64 * 3, 128),
                    nn.ReLU(),
                    nn.Dropout(0.3),
                    nn.Linear(128, 64),
                    nn.ReLU(),
                    nn.Dropout(0.2),
                    nn.Linear(64, 2),
                )

            def forward(self, x: torch.Tensor) -> torch.Tensor:
                cnn_out = self.cnn(x)
                lstm_out = self.lstm(x)
                gru_out = self.gru(x)
                combined = torch.cat([cnn_out, lstm_out, gru_out], dim=-1)
                return self.fusion(combined)

        return EnsembleModel()

    def predict_from_spectrogram(self, mel_spec: np.ndarray) -> Tuple[float, float]:
        """
        멜 스펙트로그램으로 예측

        Returns:
            (fake_probability, confidence)
        """
        if self.model is None:
            return 0.5, 0.0
        try:
            with torch.no_grad():
                x = torch.FloatTensor(mel_spec).unsqueeze(0).to(self.device)  # (1, n_mels, T)
                logits = self.model(x)
                probs = F.softmax(logits, dim=-1)
                fake_prob = float(probs[0, 1])
                confidence = float(abs(fake_prob - 0.5) * 2)
            return fake_prob, confidence
        except Exception as e:
            logger.warning(f"Ensemble prediction failed: {e}")
            return 0.5, 0.0


# ── TTS System Classifier ────────────────────────────────────────────────────

class TTSSystemClassifier:
    """TTS 시스템 역추적 분류기 - 6종 TTS 대응"""

    # 각 TTS 시스템의 특성 프로파일
    TTS_PROFILES = {
        "coqui_xtts": {
            "pitch_range": (80, 400),
            "spectral_tilt_mean": -2.5,
            "harmonic_noise_ratio": 15.0,
            "artifact_pattern": "periodic_glitch",
        },
        "openvoice": {
            "pitch_range": (75, 380),
            "spectral_tilt_mean": -3.0,
            "harmonic_noise_ratio": 18.0,
            "artifact_pattern": "tone_color_shift",
        },
        "tortoise_tts": {
            "pitch_range": (70, 350),
            "spectral_tilt_mean": -2.8,
            "harmonic_noise_ratio": 20.0,
            "artifact_pattern": "autoregressive_stutter",
        },
        "vall_e": {
            "pitch_range": (65, 420),
            "spectral_tilt_mean": -2.2,
            "harmonic_noise_ratio": 22.0,
            "artifact_pattern": "codec_quantization",
        },
        "vall_e_x": {
            "pitch_range": (65, 420),
            "spectral_tilt_mean": -2.3,
            "harmonic_noise_ratio": 21.0,
            "artifact_pattern": "cross_lingual_gap",
        },
        "bark": {
            "pitch_range": (60, 450),
            "spectral_tilt_mean": -1.8,
            "harmonic_noise_ratio": 14.0,
            "artifact_pattern": "semantic_token_break",
        },
        "elevenlabs": {
            "pitch_range": (75, 400),
            "spectral_tilt_mean": -2.0,
            "harmonic_noise_ratio": 25.0,
            "artifact_pattern": "smooth_transition",
        },
    }

    def __init__(self):
        logger.debug("TTSSystemClassifier initialized")

    def classify(
        self,
        waveform: np.ndarray,
        sr: int = TARGET_SAMPLE_RATE,
        spectral_features: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        """
        TTS 시스템 분류

        Returns:
            각 TTS 시스템에 대한 확률 딕셔너리
        """
        probabilities = {k: 0.0 for k in KNOWN_TTS_SYSTEMS}

        if spectral_features is None:
            spectral_features = self._extract_basic_features(waveform, sr)

        if not spectral_features:
            # v4.4.1: No spectral features (silent/empty audio) → return "unknown"
            # instead of uniform distribution that falsely selects a TTS system
            probabilities["unknown"] = 1.0
            return probabilities

        # 각 TTS 프로파일과 비교
        scores = {}
        for tts_name, profile in self.TTS_PROFILES.items():
            score = 0.0
            # 스펙트럴 틸트 비교
            tilt_diff = abs(
                spectral_features.get("spectral_tilt", -2.5) - profile["spectral_tilt_mean"]
            )
            score += max(0, 1.0 - tilt_diff / 3.0)
            # HNR 비교
            hnr_diff = abs(
                spectral_features.get("harmonic_noise_ratio", 15.0) - profile["harmonic_noise_ratio"]
            )
            score += max(0, 1.0 - hnr_diff / 10.0)
            # 피치 범위 비교
            pitch_mean = spectral_features.get("pitch_mean", 150.0)
            pr = profile["pitch_range"]
            if pr[0] <= pitch_mean <= pr[1]:
                score += 0.5
            scores[tts_name] = score

        # 정규화
        total = sum(scores.values()) + 1e-10
        for k, v in scores.items():
            probabilities[k] = v / total
        probabilities["unknown"] = max(0.0, 1.0 - sum(scores.values()) / (total * 1.5))

        # 재정규화
        total_prob = sum(probabilities.values())
        if total_prob > 0:
            probabilities = {k: v / total_prob for k, v in probabilities.items()}

        return probabilities

    def _extract_basic_features(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """기본 스펙트럼 특징 추출"""
        features = {}
        try:
            if LIBROSA_AVAILABLE:
                # 스펙트럴 틸트
                spec = np.abs(librosa.stft(waveform))
                freqs = librosa.fft_frequencies(sr=sr)
                if len(freqs) > 1 and spec.shape[0] == len(freqs):
                    mean_spec = np.mean(spec, axis=1)
                    log_freqs = np.log(freqs[1:] + 1e-10)
                    log_spec = np.log(mean_spec[1:] + 1e-10)
                    if SCIPY_AVAILABLE:
                        slope, _, _, _, _ = stats.linregress(log_freqs, log_spec)
                        features["spectral_tilt"] = float(slope)

                # 피치
                pitches, magnitudes = librosa.piptrack(y=waveform, sr=sr)
                pitch_values = pitches[magnitudes > np.median(magnitudes)]
                pitch_values = pitch_values[pitch_values > 0]
                if len(pitch_values) > 0:
                    features["pitch_mean"] = float(np.mean(pitch_values))
                    features["pitch_std"] = float(np.std(pitch_values))

                # HNR 근사
                harmonic = librosa.effects.harmonic(waveform)
                percussive = librosa.effects.percussive(waveform)
                h_power = np.sum(harmonic ** 2) + 1e-10
                p_power = np.sum(percussive ** 2) + 1e-10
                features["harmonic_noise_ratio"] = float(10 * np.log10(h_power / p_power))

                # 스펙트럼 중심
                spectral_centroids = librosa.feature.spectral_centroid(y=waveform, sr=sr)
                features["spectral_centroid_mean"] = float(np.mean(spectral_centroids))
                features["spectral_centroid_std"] = float(np.std(spectral_centroids))

                # 제로 크로싱 레이트
                zcr = librosa.feature.zero_crossing_rate(waveform)
                features["zcr_mean"] = float(np.mean(zcr))
                features["zcr_std"] = float(np.std(zcr))

        except Exception as e:
            logger.warning(f"Basic feature extraction failed: {e}")

        return features


# ── Spectral Artifact Analyzer ────────────────────────────────────────────────

class SpectralArtifactAnalyzer:
    """스펙트럼 아티팩트 분석 - 합성 음성의 미세 이상 탐지"""

    def analyze(
        self, waveform: np.ndarray, sr: int = TARGET_SAMPLE_RATE
    ) -> Dict[str, Any]:
        """
        스펙트럼 아티팩트 종합 분석

        Returns:
            분석 결과 딕셔너리
        """
        result = {
            "score": 0.5,
            "artifacts_found": [],
            "spectral_features": {},
        }

        try:
            # 1. 고주파 아티팩트 검출
            hf_score = self._check_high_frequency_artifacts(waveform, sr)
            result["spectral_features"]["high_freq_artifact"] = hf_score

            # 2. 위상 불연속성 검출
            phase_score = self._check_phase_discontinuity(waveform, sr)
            result["spectral_features"]["phase_discontinuity"] = phase_score

            # 3. 포먼트 일관성 검사
            formant_score = self._check_formant_consistency(waveform, sr)
            result["spectral_features"]["formant_consistency"] = formant_score

            # 4. 서브밴드 에너지 분포 분석
            subband_score = self._check_subband_energy(waveform, sr)
            result["spectral_features"]["subband_anomaly"] = subband_score

            # 종합 점수
            scores = [hf_score, phase_score, formant_score, subband_score]
            result["score"] = float(np.mean(scores))

            # 아티팩트 보고
            if hf_score > 0.6:
                result["artifacts_found"].append({
                    "type": "high_frequency_cutoff",
                    "severity": hf_score,
                    "description": "Unnatural high-frequency energy distribution",
                })
            if phase_score > 0.6:
                result["artifacts_found"].append({
                    "type": "phase_discontinuity",
                    "severity": phase_score,
                    "description": "Phase coherence break detected",
                })
            if formant_score > 0.6:
                result["artifacts_found"].append({
                    "type": "formant_anomaly",
                    "severity": formant_score,
                    "description": "Inconsistent formant transitions",
                })
            if subband_score > 0.6:
                result["artifacts_found"].append({
                    "type": "subband_energy_anomaly",
                    "severity": subband_score,
                    "description": "Abnormal sub-band energy distribution",
                })

        except Exception as e:
            logger.warning(f"Spectral artifact analysis failed: {e}")

        return result

    def _check_high_frequency_artifacts(
        self, waveform: np.ndarray, sr: int
    ) -> float:
        """고주파 아티팩트 검출 - 보코더 특성"""
        try:
            if not SCIPY_AVAILABLE:
                return 0.5
            # STFT
            f, t, Zxx = signal.stft(waveform, fs=sr, nperseg=1024, noverlap=768)
            magnitude = np.abs(Zxx)
            # 나이퀴스트 부근 에너지 비율
            nyquist_idx = len(f) - 1
            high_band = magnitude[int(nyquist_idx * 0.8):, :]
            low_band = magnitude[:int(nyquist_idx * 0.2), :]
            high_energy = np.mean(high_band ** 2) + 1e-10
            low_energy = np.mean(low_band ** 2) + 1e-10
            ratio = high_energy / low_energy
            # 합성 음성은 고주파가 급격히 감쇠하거나 비정상적
            if ratio < 1e-6:
                return 0.8  # 급격한 컷오프 → 합성 의심
            elif ratio > 0.1:
                return 0.3  # 자연스러운 고주파
            return 0.5
        except Exception:
            return 0.5

    def _check_phase_discontinuity(
        self, waveform: np.ndarray, sr: int
    ) -> float:
        """위상 불연속성 검출"""
        try:
            if not SCIPY_AVAILABLE:
                return 0.5
            f, t, Zxx = signal.stft(waveform, fs=sr, nperseg=512, noverlap=384)
            phase = np.angle(Zxx)
            # 프레임 간 위상 차이
            phase_diff = np.diff(phase, axis=1)
            # 위상 래핑 보정
            phase_diff = np.abs(np.mod(phase_diff + np.pi, 2 * np.pi) - np.pi)
            # 급격한 위상 변화 비율
            threshold = np.pi * 0.8
            discontinuity_ratio = float(np.mean(phase_diff > threshold))
            return min(discontinuity_ratio * 5.0, 1.0)
        except Exception:
            return 0.5

    def _check_formant_consistency(
        self, waveform: np.ndarray, sr: int
    ) -> float:
        """포먼트 전이 일관성 검사"""
        try:
            if not LIBROSA_AVAILABLE:
                return 0.5
            # LPC 기반 포먼트 근사
            frame_length = int(0.025 * sr)
            hop_length = int(0.010 * sr)
            n_frames = max(1, (len(waveform) - frame_length) // hop_length)
            formant_freqs = []
            for i in range(min(n_frames, 200)):  # 최대 200 프레임
                start = i * hop_length
                frame = waveform[start:start + frame_length]
                if len(frame) < frame_length:
                    break
                # 간단한 스펙트럼 피크 기반 포먼트 근사
                spec = np.abs(np.fft.rfft(frame * np.hanning(len(frame))))
                freqs = np.fft.rfftfreq(len(frame), 1.0 / sr)
                # 상위 피크 찾기
                if SCIPY_AVAILABLE and len(spec) > 10:
                    peaks, _ = signal.find_peaks(spec, height=np.max(spec) * 0.1)
                    if len(peaks) >= 2:
                        peak_freqs = sorted(freqs[peaks])[:3]
                        formant_freqs.append(peak_freqs)

            if len(formant_freqs) < 5:
                return 0.5

            # 포먼트 전이 부드러움 분석
            f1_values = [f[0] for f in formant_freqs if len(f) > 0]
            if len(f1_values) > 2:
                f1_diff = np.diff(f1_values)
                jitter = float(np.std(f1_diff) / (np.mean(np.abs(f1_diff)) + 1e-10))
                # 합성 음성은 포먼트 전이가 부자연스럽게 매끄럽거나 급격
                if jitter < 0.3:
                    return 0.7  # 지나치게 매끄러움
                elif jitter > 5.0:
                    return 0.8  # 급격한 전이
            return 0.4
        except Exception:
            return 0.5

    def _check_subband_energy(
        self, waveform: np.ndarray, sr: int
    ) -> float:
        """서브밴드 에너지 분포 분석"""
        try:
            if not SCIPY_AVAILABLE:
                return 0.5
            # 4개 서브밴드로 분할
            n_subbands = 4
            f, t, Zxx = signal.stft(waveform, fs=sr, nperseg=1024)
            magnitude = np.abs(Zxx)
            n_freq_bins = magnitude.shape[0]
            band_size = n_freq_bins // n_subbands

            band_energies = []
            for i in range(n_subbands):
                start = i * band_size
                end = start + band_size if i < n_subbands - 1 else n_freq_bins
                band_energy = np.mean(magnitude[start:end] ** 2, axis=0)
                band_energies.append(band_energy)

            # 밴드 간 에너지 상관관계
            correlations = []
            for i in range(n_subbands):
                for j in range(i + 1, n_subbands):
                    min_len = min(len(band_energies[i]), len(band_energies[j]))
                    if min_len > 2:
                        corr = float(np.corrcoef(
                            band_energies[i][:min_len],
                            band_energies[j][:min_len],
                        )[0, 1])
                        if not np.isnan(corr):
                            correlations.append(corr)

            if not correlations:
                return 0.5

            mean_corr = float(np.mean(correlations))
            # 합성 음성은 서브밴드 간 상관이 비정상적으로 높은 경향
            if mean_corr > 0.95:
                return 0.75
            elif mean_corr < 0.2:
                return 0.65
            return 0.4
        except Exception:
            return 0.5


# ── Main Detector Class ──────────────────────────────────────────────────────

class AudioSSLDetector:
    """
    SSL 기반 오디오 딥페이크 종합 탐지기 (메인 인터페이스)

    Wav2Vec2 + HuBERT + WavLM 멀티 백본 SSL 특징 추출,
    NeXt-TDNN + AMFF 융합, CNN+LSTM+GRU 앙상블을 결합한 종합 분석
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        # 오디오 로더
        self.audio_loader = AudioLoader()

        # SSL 백본
        self.wav2vec2 = Wav2Vec2Backbone(device=self.device)
        self.hubert = HuBERTBackbone(device=self.device)
        self.wavlm = WavLMBackbone(device=self.device)

        # 분류기
        self.next_tdnn = NeXtTDNNClassifier(device=self.device)
        self.ensemble = CNNLSTMGRUEnsemble(device=self.device)

        # TTS 분류기
        self.tts_classifier = TTSSystemClassifier()

        # 스펙트럼 아티팩트 분석기
        self.artifact_analyzer = SpectralArtifactAnalyzer()

        logger.info(f"AudioSSLDetector initialized (device={self.device})")

    async def analyze(
        self,
        audio_path: Optional[str] = None,
        waveform: Optional[np.ndarray] = None,
        sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> Dict[str, Any]:
        """
        오디오 딥페이크 종합 분석

        Args:
            audio_path: 오디오 파일 경로
            waveform: numpy 파형 배열 (audio_path 대신 사용 가능)
            sample_rate: 파형의 샘플링 레이트

        Returns:
            분석 결과 딕셔너리
        """
        start = time.time()

        try:
            # 1. 오디오 로드
            if waveform is None and audio_path is not None:
                waveform, sample_rate = self.audio_loader.load_audio(audio_path)
            elif waveform is None:
                logger.error("Either audio_path or waveform must be provided")
                return self._fallback_result(start)

            duration_sec = len(waveform) / sample_rate
            logger.info(
                f"Analyzing audio: duration={duration_sec:.1f}s, sr={sample_rate}"
            )

            result = AudioSSLResult(
                sample_rate=sample_rate,
                duration_sec=duration_sec,
            )

            # 2. SSL 백본 특징 추출 (병렬)
            ssl_tasks = await asyncio.gather(
                self._extract_ssl_features(waveform, sample_rate),
                self._analyze_spectral_artifacts(waveform, sample_rate),
                return_exceptions=True,
            )

            ssl_features = ssl_tasks[0] if not isinstance(ssl_tasks[0], Exception) else {}
            artifact_result = ssl_tasks[1] if not isinstance(ssl_tasks[1], Exception) else {}

            # 3. 백본별 이상 점수
            if "wav2vec2" in ssl_features and ssl_features["wav2vec2"] is not None:
                result.wav2vec2_score = self.wav2vec2.compute_anomaly_score(
                    ssl_features["wav2vec2"]
                )
            if "hubert" in ssl_features and ssl_features["hubert"] is not None:
                result.hubert_score = self.hubert.compute_anomaly_score(
                    ssl_features["hubert"]
                )
            if "wavlm" in ssl_features and ssl_features["wavlm"] is not None:
                result.wavlm_score = self.wavlm.compute_anomaly_score(
                    ssl_features["wavlm"]
                )

            # 4. NeXt-TDNN + AMFF 분류
            best_features = self._select_best_features(ssl_features)
            if best_features is not None:
                tdnn_prob, tdnn_conf = self.next_tdnn.predict(best_features)
                result.next_tdnn_score = tdnn_prob

            # 5. CNN+LSTM+GRU 앙상블
            mel_spec = self.audio_loader.extract_mel_spectrogram(waveform, sample_rate)
            if mel_spec is not None:
                ens_prob, ens_conf = self.ensemble.predict_from_spectrogram(mel_spec)
                result.ensemble_score = ens_prob

            # 6. 스펙트럼 아티팩트 통합
            if isinstance(artifact_result, dict):
                result.spectral_features = artifact_result.get("spectral_features", {})
                result.temporal_anomalies = artifact_result.get("artifacts_found", [])
                result.amff_score = artifact_result.get("score", 0.5)

            # 7. TTS 시스템 분류
            tts_probs = self.tts_classifier.classify(
                waveform, sample_rate, result.spectral_features
            )
            result.tts_system_probabilities = tts_probs
            result.detected_tts_system = max(tts_probs, key=tts_probs.get)

            # 8. 최종 종합 점수
            scores = [
                result.wav2vec2_score,
                result.hubert_score,
                result.wavlm_score,
                result.next_tdnn_score,
                result.ensemble_score,
                result.amff_score,
            ]
            # 가중 평균 (NeXt-TDNN과 앙상블에 더 높은 가중치)
            weights = [1.0, 1.0, 1.0, 2.0, 2.0, 1.5]
            weighted_sum = sum(s * w for s, w in zip(scores, weights))
            total_weight = sum(weights)
            result.fake_probability = float(weighted_sum / total_weight)
            result.confidence = float(abs(result.fake_probability - 0.5) * 2)
            result.verdict = self._determine_verdict(
                result.fake_probability, result.confidence
            )

            result.processing_time_ms = (time.time() - start) * 1000

            return self._result_to_dict(result)

        except Exception as e:
            logger.error(f"AudioSSLDetector analysis failed: {e}")
            return self._fallback_result(start)

    async def _extract_ssl_features(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, Optional[np.ndarray]]:
        """SSL 백본 특징 추출"""
        features = {}

        loop = asyncio.get_event_loop()
        tasks = [
            loop.run_in_executor(
                None, self.wav2vec2.extract_features, waveform, sr
            ),
            loop.run_in_executor(
                None, self.hubert.extract_features, waveform, sr
            ),
            loop.run_in_executor(
                None, self.wavlm.extract_features, waveform, sr
            ),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        features["wav2vec2"] = results[0] if not isinstance(results[0], Exception) else None
        features["hubert"] = results[1] if not isinstance(results[1], Exception) else None
        features["wavlm"] = results[2] if not isinstance(results[2], Exception) else None

        available = sum(1 for v in features.values() if v is not None)
        logger.info(f"SSL features extracted: {available}/3 backbones available")

        return features

    async def _analyze_spectral_artifacts(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, Any]:
        """스펙트럼 아티팩트 분석 (비동기 래핑)"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.artifact_analyzer.analyze, waveform, sr
        )

    def _select_best_features(
        self, ssl_features: Dict[str, Optional[np.ndarray]]
    ) -> Optional[np.ndarray]:
        """가장 품질 좋은 SSL 특징 선택"""
        # 우선순위: WavLM > HuBERT > Wav2Vec2
        for key in ["wavlm", "hubert", "wav2vec2"]:
            feat = ssl_features.get(key)
            if feat is not None and len(feat) > 0:
                return feat
        return None

    def _determine_verdict(self, fake_prob: float, confidence: float) -> str:
        """판정 결정"""
        if confidence < 0.2:
            return "UNCERTAIN"
        if fake_prob > 0.7:
            return "FAKE"
        elif fake_prob < 0.3:
            return "REAL"
        else:
            return "UNCERTAIN"

    def _fallback_result(self, start_time: float) -> Dict[str, Any]:
        """실패 시 기본 결과 반환"""
        return {
            "score": 0.5,
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "fake_probability": 0.5,
            "error": "Analysis failed - fallback result",
            "processing_time_ms": (time.time() - start_time) * 1000,
            "detector": "audio_ssl_v3",
        }

    def _result_to_dict(self, result: AudioSSLResult) -> Dict[str, Any]:
        """결과를 딕셔너리로 변환"""
        return {
            "score": result.fake_probability,
            "verdict": result.verdict,
            "confidence": result.confidence,
            "fake_probability": result.fake_probability,
            # 백본별 점수
            "wav2vec2_score": result.wav2vec2_score,
            "hubert_score": result.hubert_score,
            "wavlm_score": result.wavlm_score,
            # 융합 점수
            "next_tdnn_score": result.next_tdnn_score,
            "amff_score": result.amff_score,
            "ensemble_score": result.ensemble_score,
            # TTS 분류
            "detected_tts_system": result.detected_tts_system,
            "tts_system_probabilities": result.tts_system_probabilities,
            # 스펙트럼 분석
            "spectral_features": result.spectral_features,
            "temporal_anomalies": result.temporal_anomalies,
            # 메타데이터
            "sample_rate": result.sample_rate,
            "duration_sec": result.duration_sec,
            "processing_time_ms": result.processing_time_ms,
            "detector": "audio_ssl_v3",
        }


# ── Factory Function ─────────────────────────────────────────────────────────

async def create_audio_ssl_detector(device: str = "auto") -> AudioSSLDetector:
    """오디오 SSL 탐지기 팩토리 함수"""
    detector = AudioSSLDetector(device=device)
    logger.info(f"AudioSSLDetector created (device={detector.device})")
    return detector
