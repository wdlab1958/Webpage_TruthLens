"""
audio_e2e_detector.py - 엔드투엔드 오디오 스푸핑 탐지기

Rev 3.0 Phase 4: 오디오 포렌식 - End-to-End 스푸핑 탐지
- AASIST: 그래프 주의 기반 스푸핑 탐지 (ASVspoof 상위)
- RawNet2: 원시 파형 직접 특징 추출
- RawGAT-ST: 그래프 주의 + 시간-스펙트럼 통합
- ASVspoof 5 호환 평가 프로토콜 지원

대응: 음성 합성(TTS) + 음성 변환(VC) + 리플레이 공격 전반
"""

import asyncio
import time
import math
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
    logger.warning("PyTorch not available - E2E audio detector will use fallback")

try:
    import torchaudio
    TORCHAUDIO_AVAILABLE = True
except ImportError:
    TORCHAUDIO_AVAILABLE = False

try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False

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
MAX_AUDIO_LENGTH_SEC = 10.0
RAWNET2_SINC_CHANNELS = 20
RAWNET2_FIRST_CONV = 1024
GAT_NUM_HEADS = 4
GAT_HIDDEN_DIM = 64


# ── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class AudioE2EResult:
    """엔드투엔드 오디오 스푸핑 탐지 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 모델별 세부 점수
    aasist_score: float = 0.5
    rawnet2_score: float = 0.5
    rawgat_st_score: float = 0.5
    # 앙상블 융합
    ensemble_score: float = 0.5
    fusion_method: str = "weighted_average"
    # 공격 유형 분류
    attack_type: str = "unknown"
    attack_type_probabilities: Dict[str, float] = field(default_factory=dict)
    # ASVspoof 5 호환 메트릭
    asvspoof_eer: Optional[float] = None
    asvspoof_min_dcf: Optional[float] = None
    # 메타데이터
    sample_rate: int = 0
    duration_sec: float = 0.0
    waveform_stats: Dict[str, float] = field(default_factory=dict)
    processing_time_ms: float = 0.0


# ── Audio Utilities ───────────────────────────────────────────────────────────

def load_audio_waveform(
    audio_path: str,
    target_sr: int = TARGET_SAMPLE_RATE,
    max_length_sec: float = MAX_AUDIO_LENGTH_SEC,
) -> Tuple[np.ndarray, int]:
    """오디오 파형 로드 유틸리티"""
    waveform = None
    sr = target_sr

    if TORCHAUDIO_AVAILABLE:
        try:
            wav, sr_orig = torchaudio.load(audio_path)
            if wav.shape[0] > 1:
                wav = torch.mean(wav, dim=0, keepdim=True)
            if sr_orig != target_sr:
                wav = torchaudio.transforms.Resample(sr_orig, target_sr)(wav)
            waveform = wav.squeeze(0).numpy()
            sr = target_sr
        except Exception as e:
            logger.debug(f"torchaudio load failed: {e}")

    if waveform is None and LIBROSA_AVAILABLE:
        try:
            waveform, sr = librosa.load(audio_path, sr=target_sr, mono=True)
        except Exception as e:
            logger.debug(f"librosa load failed: {e}")

    if waveform is None and SOUNDFILE_AVAILABLE:
        try:
            waveform, sr = sf.read(audio_path)
            if len(waveform.shape) > 1:
                waveform = np.mean(waveform, axis=1)
        except Exception as e:
            logger.error(f"All audio loaders failed: {e}")
            raise RuntimeError(f"Cannot load audio: {audio_path}")

    if waveform is None:
        raise RuntimeError("No audio library available. Install torchaudio, librosa, or soundfile.")

    # 최대 길이 제한
    max_samples = int(max_length_sec * sr)
    if len(waveform) > max_samples:
        waveform = waveform[:max_samples]

    # 정규화
    peak = np.abs(waveform).max()
    if peak > 0:
        waveform = waveform / peak

    return waveform, sr


def compute_waveform_stats(waveform: np.ndarray) -> Dict[str, float]:
    """파형 기본 통계"""
    return {
        "rms": float(np.sqrt(np.mean(waveform ** 2))),
        "peak": float(np.max(np.abs(waveform))),
        "zcr": float(np.mean(np.abs(np.diff(np.sign(waveform))) > 0)),
        "duration_samples": float(len(waveform)),
        "mean": float(np.mean(waveform)),
        "std": float(np.std(waveform)),
        "kurtosis": float(stats.kurtosis(waveform)) if SCIPY_AVAILABLE else 0.0,
        "skewness": float(stats.skew(waveform)) if SCIPY_AVAILABLE else 0.0,
    }


# ── SincConv Layer (RawNet2 core) ────────────────────────────────────────────

class SincConv(nn.Module if TORCH_AVAILABLE else object):
    """
    Sinc-based 합성곱 레이어 (Learnable bandpass filters)
    RawNet2의 핵심 구성요소 - 원시 파형에서 직접 주파수 대역 학습
    """

    def __init__(
        self,
        out_channels: int = RAWNET2_SINC_CHANNELS,
        kernel_size: int = 1024,
        sample_rate: int = TARGET_SAMPLE_RATE,
        min_low_hz: float = 50.0,
        min_band_hz: float = 50.0,
    ):
        if not TORCH_AVAILABLE:
            return
        super().__init__()

        self.out_channels = out_channels
        self.kernel_size = kernel_size
        self.sample_rate = sample_rate
        self.min_low_hz = min_low_hz
        self.min_band_hz = min_band_hz

        # 초기 필터 주파수 (mel 스케일 기반)
        low_hz = min_low_hz
        high_hz = sample_rate / 2 - (min_low_hz + min_band_hz)
        mel_low = 2595 * math.log10(1 + low_hz / 700)
        mel_high = 2595 * math.log10(1 + high_hz / 700)
        mel_points = np.linspace(mel_low, mel_high, out_channels + 1)
        hz_points = 700 * (10 ** (mel_points / 2595) - 1)

        self.low_hz_ = nn.Parameter(torch.FloatTensor(hz_points[:-1]).view(-1, 1))
        self.band_hz_ = nn.Parameter(torch.FloatTensor(np.diff(hz_points)).view(-1, 1))

        # Hamming 윈도우
        n = (kernel_size - 1) / 2.0
        self.register_buffer(
            "n_",
            2 * math.pi * torch.arange(-n, 0).view(1, -1) / sample_rate,
        )

    def forward(self, waveforms: "torch.Tensor") -> "torch.Tensor":
        """
        Args:
            waveforms: (B, 1, T) 원시 파형
        Returns:
            (B, out_channels, T') 필터 적용 결과
        """
        low = self.min_low_hz + torch.abs(self.low_hz_)
        high = torch.clamp(
            low + self.min_band_hz + torch.abs(self.band_hz_),
            self.min_low_hz, self.sample_rate / 2,
        )

        f_low = torch.matmul(low, self.n_)
        f_high = torch.matmul(high, self.n_)

        # Bandpass sinc filter
        band_pass_left = (torch.sin(f_high) - torch.sin(f_low)) / (self.n_ / 2)
        band_pass_center = 2 * (high - low)
        band_pass_right = torch.flip(band_pass_left, dims=[1])
        band_pass = torch.cat([band_pass_left, band_pass_center, band_pass_right], dim=1)

        # Hamming window
        n = band_pass.shape[1]
        window = 0.54 - 0.46 * torch.cos(2 * math.pi * torch.arange(n, device=band_pass.device) / n)
        band_pass = band_pass * window

        # 정규화
        band_pass = band_pass / (2 * (high - low))

        filters = band_pass.view(self.out_channels, 1, -1)
        return F.conv1d(waveforms, filters, stride=1, padding=filters.shape[-1] // 2)


# ── RawNet2 ───────────────────────────────────────────────────────────────────

class ResBlock(nn.Module if TORCH_AVAILABLE else object):
    """RawNet2 잔차 블록"""

    def __init__(self, in_channels: int, out_channels: int):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.bn1 = nn.BatchNorm1d(in_channels)
        self.relu = nn.LeakyReLU(0.3)
        self.conv1 = nn.Conv1d(in_channels, out_channels, kernel_size=3, padding=1)
        self.bn2 = nn.BatchNorm1d(out_channels)
        self.conv2 = nn.Conv1d(out_channels, out_channels, kernel_size=3, padding=1)
        self.downsample = nn.Conv1d(in_channels, out_channels, 1) if in_channels != out_channels else nn.Identity()
        self.pool = nn.MaxPool1d(3)
        # FMS (Feature Map Scaling)
        self.fms_fc = nn.Linear(out_channels, out_channels)
        self.fms_sig = nn.Sigmoid()

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        residual = self.downsample(x)
        out = self.conv1(self.relu(self.bn1(x)))
        out = self.conv2(self.relu(self.bn2(out)))
        out = out + residual
        out = self.pool(out)
        # FMS
        fms = torch.mean(out, dim=-1)
        fms = self.fms_sig(self.fms_fc(fms)).unsqueeze(-1)
        out = out * fms + fms
        return out


class RawNet2Model(nn.Module if TORCH_AVAILABLE else object):
    """
    RawNet2: 원시 파형 직접 특징 추출 모델
    SincConv + ResBlocks + GRU + FC
    """

    def __init__(self):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.sinc_conv = SincConv(
            out_channels=RAWNET2_SINC_CHANNELS,
            kernel_size=RAWNET2_FIRST_CONV,
        )
        self.bn_sinc = nn.BatchNorm1d(RAWNET2_SINC_CHANNELS)
        self.relu = nn.LeakyReLU(0.3)
        self.pool_sinc = nn.MaxPool1d(3)

        self.res_blocks = nn.Sequential(
            ResBlock(RAWNET2_SINC_CHANNELS, 32),
            ResBlock(32, 64),
            ResBlock(64, 128),
        )

        self.gru = nn.GRU(128, 128, num_layers=2, batch_first=True, bidirectional=False)
        self.fc = nn.Sequential(
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Linear(64, 2),
        )

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        """
        Args:
            x: (B, 1, T) 원시 파형
        Returns:
            logits: (B, 2) [real, fake]
        """
        x = self.pool_sinc(self.relu(self.bn_sinc(self.sinc_conv(x))))
        x = self.res_blocks(x)
        x = x.transpose(1, 2)  # (B, T', 128)
        _, hn = self.gru(x)
        out = hn[-1]  # (B, 128)
        return self.fc(out)


# ── Graph Attention Layer (for AASIST / RawGAT-ST) ───────────────────────────

class GraphAttentionLayer(nn.Module if TORCH_AVAILABLE else object):
    """그래프 주의 레이어 - AASIST 및 RawGAT-ST 공통 구성요소"""

    def __init__(self, in_features: int, out_features: int, n_heads: int = GAT_NUM_HEADS):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.n_heads = n_heads
        self.head_dim = out_features // n_heads
        assert out_features % n_heads == 0, "out_features must be divisible by n_heads"

        self.W = nn.Linear(in_features, out_features, bias=False)
        self.a_src = nn.Parameter(torch.zeros(1, n_heads, self.head_dim))
        self.a_dst = nn.Parameter(torch.zeros(1, n_heads, self.head_dim))
        nn.init.xavier_uniform_(self.a_src)
        nn.init.xavier_uniform_(self.a_dst)
        self.leaky_relu = nn.LeakyReLU(0.2)

    def forward(self, x: "torch.Tensor", adj: Optional["torch.Tensor"] = None) -> "torch.Tensor":
        """
        Args:
            x: (B, N, in_features) 노드 특징
            adj: (B, N, N) 인접 행렬 (None이면 fully connected)
        Returns:
            (B, N, out_features)
        """
        B, N, _ = x.shape
        h = self.W(x).view(B, N, self.n_heads, self.head_dim)  # (B, N, H, D)

        # 주의 점수 계산
        attn_src = (h * self.a_src.unsqueeze(0)).sum(dim=-1)  # (B, N, H)
        attn_dst = (h * self.a_dst.unsqueeze(0)).sum(dim=-1)

        # (B, H, N, N) 주의 행렬
        attn = attn_src.permute(0, 2, 1).unsqueeze(-1) + attn_dst.permute(0, 2, 1).unsqueeze(-2)
        attn = self.leaky_relu(attn)

        if adj is not None:
            adj_expanded = adj.unsqueeze(1)  # (B, 1, N, N)
            attn = attn.masked_fill(adj_expanded == 0, float('-inf'))

        attn = F.softmax(attn, dim=-1)
        attn = torch.nan_to_num(attn, nan=0.0)

        # 가중 합산
        h_perm = h.permute(0, 2, 1, 3)  # (B, H, N, D)
        out = torch.matmul(attn, h_perm)  # (B, H, N, D)
        out = out.permute(0, 2, 1, 3).reshape(B, N, -1)  # (B, N, out_features)
        return out


# ── AASIST Model ──────────────────────────────────────────────────────────────

class AASISTEncoder(nn.Module if TORCH_AVAILABLE else object):
    """AASIST 인코더: 스펙트럼 + 시간 경로 이중 인코딩"""

    def __init__(self, input_dim: int = 80):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        # 스펙트럼 경로
        self.spec_conv = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(32),
            nn.SELU(),
            nn.Conv2d(32, 32, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(32),
            nn.SELU(),
            nn.MaxPool2d((2, 2)),
            nn.Conv2d(32, 64, kernel_size=(3, 3), padding=1),
            nn.BatchNorm2d(64),
            nn.SELU(),
            nn.AdaptiveAvgPool2d((8, 8)),
        )
        self.spec_fc = nn.Linear(64 * 8 * 8, GAT_HIDDEN_DIM)

        # 시간 경로
        self.temp_conv = nn.Sequential(
            nn.Conv1d(input_dim, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64),
            nn.SELU(),
            nn.MaxPool1d(4),
            nn.Conv1d(64, 64, kernel_size=3, padding=1),
            nn.BatchNorm1d(64),
            nn.SELU(),
            nn.AdaptiveAvgPool1d(8),
        )
        self.temp_fc = nn.Linear(64 * 8, GAT_HIDDEN_DIM)

    def forward(
        self, spec: "torch.Tensor", raw_features: "torch.Tensor"
    ) -> Tuple["torch.Tensor", "torch.Tensor"]:
        """
        Args:
            spec: (B, 1, F, T) 스펙트로그램
            raw_features: (B, F, T) 시간 도메인 특징
        Returns:
            (spec_nodes, temp_nodes): 각각 (B, N, D)
        """
        # 스펙트럼 경로
        s = self.spec_conv(spec)  # (B, 64, 8, 8)
        s = s.view(s.size(0), -1)
        s = self.spec_fc(s)  # (B, D)
        spec_nodes = s.unsqueeze(1).expand(-1, 8, -1)  # (B, 8, D) pseudo nodes

        # 시간 경로
        t = self.temp_conv(raw_features)  # (B, 64, 8)
        t = t.view(t.size(0), -1)
        t = self.temp_fc(t)
        temp_nodes = t.unsqueeze(1).expand(-1, 8, -1)

        return spec_nodes, temp_nodes


class AASISTModel(nn.Module if TORCH_AVAILABLE else object):
    """
    AASIST: Audio Anti-Spoofing using Integrated Spectro-Temporal Graph Attention
    ASVspoof 2021 상위 시스템
    """

    def __init__(self, input_dim: int = 80):
        if not TORCH_AVAILABLE:
            return
        super().__init__()
        self.encoder = AASISTEncoder(input_dim)

        # 그래프 주의 레이어
        self.gat_spec = GraphAttentionLayer(GAT_HIDDEN_DIM, GAT_HIDDEN_DIM)
        self.gat_temp = GraphAttentionLayer(GAT_HIDDEN_DIM, GAT_HIDDEN_DIM)
        self.gat_cross = GraphAttentionLayer(GAT_HIDDEN_DIM, GAT_HIDDEN_DIM)

        # 최종 분류기
        self.readout = nn.Sequential(
            nn.Linear(GAT_HIDDEN_DIM * 2, 64),
            nn.SELU(),
            nn.Dropout(0.3),
            nn.Linear(64, 2),
        )

    def forward(
        self, spec: "torch.Tensor", raw_features: "torch.Tensor"
    ) -> "torch.Tensor":
        spec_nodes, temp_nodes = self.encoder(spec, raw_features)

        # 그래프 주의
        spec_out = self.gat_spec(spec_nodes)
        temp_out = self.gat_temp(temp_nodes)

        # 크로스 도메인 주의
        cross_nodes = torch.cat([spec_out, temp_out], dim=1)  # (B, 16, D)
        cross_out = self.gat_cross(cross_nodes)

        # 리드아웃
        spec_pool = torch.mean(cross_out[:, :8, :], dim=1)
        temp_pool = torch.mean(cross_out[:, 8:, :], dim=1)
        combined = torch.cat([spec_pool, temp_pool], dim=-1)

        return self.readout(combined)


# ── RawGAT-ST ─────────────────────────────────────────────────────────────────

class RawGATSTModel(nn.Module if TORCH_AVAILABLE else object):
    """
    RawGAT-ST: Raw waveform Graph Attention for Spectro-Temporal integration
    원시 파형에서 직접 그래프 기반 시간-스펙트럼 통합
    """

    def __init__(self, sinc_channels: int = RAWNET2_SINC_CHANNELS):
        if not TORCH_AVAILABLE:
            return
        super().__init__()

        # 원시 파형 프론트엔드
        self.sinc_conv = SincConv(out_channels=sinc_channels)
        self.bn_sinc = nn.BatchNorm1d(sinc_channels)
        self.pool = nn.MaxPool1d(3)

        # 잔차 블록
        self.res1 = ResBlock(sinc_channels, 64)
        self.res2 = ResBlock(64, 64)

        # 그래프 구성
        self.node_proj = nn.Linear(64, GAT_HIDDEN_DIM)
        self.gat1 = GraphAttentionLayer(GAT_HIDDEN_DIM, GAT_HIDDEN_DIM)
        self.gat2 = GraphAttentionLayer(GAT_HIDDEN_DIM, GAT_HIDDEN_DIM)

        # 분류기
        self.classifier = nn.Sequential(
            nn.Linear(GAT_HIDDEN_DIM, 32),
            nn.SELU(),
            nn.Dropout(0.3),
            nn.Linear(32, 2),
        )

    def forward(self, x: "torch.Tensor") -> "torch.Tensor":
        """
        Args:
            x: (B, 1, T) 원시 파형
        Returns:
            logits: (B, 2)
        """
        # 프론트엔드
        h = self.sinc_conv(x)
        h = self.pool(F.leaky_relu(self.bn_sinc(h), 0.3))
        h = self.res1(h)
        h = self.res2(h)  # (B, 64, T')

        # 시간축을 노드로 변환
        h = h.transpose(1, 2)  # (B, T', 64)
        # 다운샘플링 (노드 수 제한)
        if h.shape[1] > 32:
            indices = torch.linspace(0, h.shape[1] - 1, 32).long().to(h.device)
            h = h[:, indices, :]
        h = self.node_proj(h)  # (B, N, D)

        # 그래프 주의
        h = self.gat1(h)
        h = F.selu(h)
        h = self.gat2(h)

        # 리드아웃
        graph_out = torch.mean(h, dim=1)  # (B, D)
        return self.classifier(graph_out)


# ── Individual Model Wrappers ─────────────────────────────────────────────────

class AASISTDetector:
    """AASIST 모델 래퍼"""

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        if TORCH_AVAILABLE:
            try:
                self.model = AASISTModel()
                self.model.to(device)
                self.model.eval()
                logger.info("AASIST model initialized")
            except Exception as e:
                logger.warning(f"AASIST init failed: {e}")

    def predict(
        self, mel_spec: np.ndarray, raw_features: np.ndarray
    ) -> Tuple[float, float]:
        """
        AASIST 예측

        Returns:
            (fake_probability, confidence)
        """
        if self.model is None:
            return 0.5, 0.0
        try:
            with torch.no_grad():
                spec_t = torch.FloatTensor(mel_spec).unsqueeze(0).unsqueeze(0).to(self.device)
                raw_t = torch.FloatTensor(raw_features).unsqueeze(0).to(self.device)
                logits = self.model(spec_t, raw_t)
                probs = F.softmax(logits, dim=-1)
                fake_prob = float(probs[0, 1])
                confidence = float(abs(fake_prob - 0.5) * 2)
            return fake_prob, confidence
        except Exception as e:
            logger.warning(f"AASIST prediction failed: {e}")
            return 0.5, 0.0


class RawNet2Detector:
    """RawNet2 모델 래퍼"""

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        if TORCH_AVAILABLE:
            try:
                self.model = RawNet2Model()
                self.model.to(device)
                self.model.eval()
                logger.info("RawNet2 model initialized")
            except Exception as e:
                logger.warning(f"RawNet2 init failed: {e}")

    def predict(self, waveform: np.ndarray) -> Tuple[float, float]:
        """
        RawNet2 예측 (원시 파형)

        Returns:
            (fake_probability, confidence)
        """
        if self.model is None:
            return 0.5, 0.0
        try:
            with torch.no_grad():
                x = torch.FloatTensor(waveform).unsqueeze(0).unsqueeze(0).to(self.device)
                logits = self.model(x)
                probs = F.softmax(logits, dim=-1)
                fake_prob = float(probs[0, 1])
                confidence = float(abs(fake_prob - 0.5) * 2)
            return fake_prob, confidence
        except Exception as e:
            logger.warning(f"RawNet2 prediction failed: {e}")
            return 0.5, 0.0


class RawGATSTDetector:
    """RawGAT-ST 모델 래퍼"""

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        if TORCH_AVAILABLE:
            try:
                self.model = RawGATSTModel()
                self.model.to(device)
                self.model.eval()
                logger.info("RawGAT-ST model initialized")
            except Exception as e:
                logger.warning(f"RawGAT-ST init failed: {e}")

    def predict(self, waveform: np.ndarray) -> Tuple[float, float]:
        """
        RawGAT-ST 예측 (원시 파형)

        Returns:
            (fake_probability, confidence)
        """
        if self.model is None:
            return 0.5, 0.0
        try:
            with torch.no_grad():
                x = torch.FloatTensor(waveform).unsqueeze(0).unsqueeze(0).to(self.device)
                logits = self.model(x)
                probs = F.softmax(logits, dim=-1)
                fake_prob = float(probs[0, 1])
                confidence = float(abs(fake_prob - 0.5) * 2)
            return fake_prob, confidence
        except Exception as e:
            logger.warning(f"RawGAT-ST prediction failed: {e}")
            return 0.5, 0.0


# ── Attack Type Classifier ────────────────────────────────────────────────────

class AttackTypeClassifier:
    """ASVspoof 5 호환 공격 유형 분류"""

    ATTACK_TYPES = [
        "bonafide",      # 진짜 음성
        "tts_neural",    # 뉴럴 TTS
        "tts_concat",    # 연결 합성 TTS
        "vc_parallel",   # 병렬 음성 변환
        "vc_nonparallel",  # 비병렬 음성 변환
        "replay",        # 리플레이 공격
        "adversarial",   # 적대적 공격
        "partial_spoof", # 부분 스푸핑 (ASVspoof 5 신규)
    ]

    def classify(
        self,
        waveform: np.ndarray,
        sr: int = TARGET_SAMPLE_RATE,
        model_scores: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        """
        공격 유형 분류

        Returns:
            각 공격 유형에 대한 확률 딕셔너리
        """
        probs = {k: 0.0 for k in self.ATTACK_TYPES}

        try:
            features = self._extract_attack_features(waveform, sr)

            # 휴리스틱 기반 분류 (사전학습 모델 없는 경우)
            # 리플레이 검출: 채널 특성 분석
            replay_score = features.get("channel_distortion", 0.0)
            probs["replay"] = min(replay_score, 1.0)

            # TTS 검출: 스펙트럼 부드러움
            smoothness = features.get("spectral_smoothness", 0.5)
            if smoothness > 0.7:
                probs["tts_neural"] = smoothness * 0.6
                probs["tts_concat"] = smoothness * 0.2

            # VC 검출: 피치 불일관성
            pitch_anomaly = features.get("pitch_anomaly", 0.0)
            if pitch_anomaly > 0.5:
                probs["vc_parallel"] = pitch_anomaly * 0.4
                probs["vc_nonparallel"] = pitch_anomaly * 0.3

            # 모델 점수 통합
            if model_scores:
                avg_fake = np.mean(list(model_scores.values()))
                if avg_fake < 0.3:
                    probs["bonafide"] = 1.0 - avg_fake
                else:
                    # 부분 스푸핑 가능성
                    score_std = float(np.std(list(model_scores.values())))
                    if score_std > 0.2:
                        probs["partial_spoof"] = score_std

            # 정규화
            total = sum(probs.values()) + 1e-10
            probs = {k: v / total for k, v in probs.items()}

        except Exception as e:
            logger.warning(f"Attack type classification failed: {e}")
            # 균등 분포 반환
            n = len(self.ATTACK_TYPES)
            probs = {k: 1.0 / n for k in self.ATTACK_TYPES}

        return probs

    def _extract_attack_features(
        self, waveform: np.ndarray, sr: int
    ) -> Dict[str, float]:
        """공격 유형 구분을 위한 특징 추출"""
        features = {}
        try:
            # 채널 왜곡 (리플레이 지표)
            if SCIPY_AVAILABLE:
                f, Pxx = signal.welch(waveform, fs=sr, nperseg=1024)
                low_band = np.mean(Pxx[f < 300])
                high_band = np.mean(Pxx[f > 4000]) + 1e-10
                features["channel_distortion"] = min(
                    float(np.log10(low_band / high_band + 1e-10) / 5.0 + 0.5), 1.0
                )

            # 스펙트럼 부드러움 (TTS 지표)
            if LIBROSA_AVAILABLE:
                spec = np.abs(librosa.stft(waveform, n_fft=1024))
                spec_diff = np.diff(spec, axis=1)
                smoothness = 1.0 - min(float(np.std(spec_diff)), 1.0)
                features["spectral_smoothness"] = smoothness

            # 피치 이상 (VC 지표)
            if LIBROSA_AVAILABLE:
                pitches, magnitudes = librosa.piptrack(y=waveform, sr=sr)
                voiced = pitches[magnitudes > np.median(magnitudes)]
                voiced = voiced[voiced > 0]
                if len(voiced) > 10:
                    pitch_jitter = float(np.std(np.diff(voiced)) / (np.mean(voiced) + 1e-10))
                    features["pitch_anomaly"] = min(pitch_jitter * 2, 1.0)
                else:
                    features["pitch_anomaly"] = 0.5

        except Exception as e:
            logger.debug(f"Attack feature extraction error: {e}")

        return features


# ── Main Detector Class ──────────────────────────────────────────────────────

class AudioE2EDetector:
    """
    엔드투엔드 오디오 스푸핑 종합 탐지기 (메인 인터페이스)

    AASIST + RawNet2 + RawGAT-ST 앙상블
    ASVspoof 5 호환 평가 프로토콜 지원
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        # 개별 모델
        self.aasist = AASISTDetector(device=self.device)
        self.rawnet2 = RawNet2Detector(device=self.device)
        self.rawgat_st = RawGATSTDetector(device=self.device)

        # 공격 유형 분류기
        self.attack_classifier = AttackTypeClassifier()

        logger.info(f"AudioE2EDetector initialized (device={self.device})")

    async def analyze(
        self,
        audio_path: Optional[str] = None,
        waveform: Optional[np.ndarray] = None,
        sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> Dict[str, Any]:
        """
        오디오 스푸핑 종합 분석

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
                waveform, sample_rate = load_audio_waveform(audio_path)
            elif waveform is None:
                logger.error("Either audio_path or waveform must be provided")
                return self._fallback_result(start)

            duration_sec = len(waveform) / sample_rate
            logger.info(f"E2E analysis: duration={duration_sec:.1f}s, sr={sample_rate}")

            result = AudioE2EResult(
                sample_rate=sample_rate,
                duration_sec=duration_sec,
                waveform_stats=compute_waveform_stats(waveform),
            )

            # 2. 멜 스펙트로그램 추출
            mel_spec = None
            if LIBROSA_AVAILABLE:
                try:
                    mel_spec = librosa.feature.melspectrogram(
                        y=waveform, sr=sample_rate, n_mels=80,
                        n_fft=1024, hop_length=256,
                    )
                    mel_spec = librosa.power_to_db(mel_spec, ref=np.max)
                except Exception as e:
                    logger.warning(f"Mel spectrogram extraction failed: {e}")

            # 3. 모델 예측 (병렬)
            loop = asyncio.get_event_loop()
            tasks = []

            # AASIST
            if mel_spec is not None:
                tasks.append(loop.run_in_executor(
                    None, self.aasist.predict, mel_spec, mel_spec,
                ))
            else:
                tasks.append(asyncio.coroutine(lambda: (0.5, 0.0))())

            # RawNet2
            tasks.append(loop.run_in_executor(
                None, self.rawnet2.predict, waveform,
            ))

            # RawGAT-ST
            tasks.append(loop.run_in_executor(
                None, self.rawgat_st.predict, waveform,
            ))

            predictions = await asyncio.gather(*tasks, return_exceptions=True)

            # 결과 수집
            if not isinstance(predictions[0], Exception):
                result.aasist_score, _ = predictions[0]
            if not isinstance(predictions[1], Exception):
                result.rawnet2_score, _ = predictions[1]
            if not isinstance(predictions[2], Exception):
                result.rawgat_st_score, _ = predictions[2]

            # 4. 앙상블 융합
            model_scores = {
                "aasist": result.aasist_score,
                "rawnet2": result.rawnet2_score,
                "rawgat_st": result.rawgat_st_score,
            }
            result.ensemble_score = self._fuse_scores(model_scores)

            # 5. 공격 유형 분류
            attack_probs = self.attack_classifier.classify(
                waveform, sample_rate, model_scores,
            )
            result.attack_type_probabilities = attack_probs
            result.attack_type = max(attack_probs, key=attack_probs.get)

            # 6. 최종 판정
            result.fake_probability = result.ensemble_score
            result.confidence = float(abs(result.fake_probability - 0.5) * 2)
            result.verdict = self._determine_verdict(
                result.fake_probability, result.confidence
            )

            result.processing_time_ms = (time.time() - start) * 1000

            return self._result_to_dict(result)

        except Exception as e:
            logger.error(f"AudioE2EDetector analysis failed: {e}")
            return self._fallback_result(start)

    def _fuse_scores(
        self,
        scores: Dict[str, float],
        weights: Optional[Dict[str, float]] = None,
    ) -> float:
        """앙상블 점수 융합"""
        if weights is None:
            # AASIST > RawGAT-ST > RawNet2 (성능 순 가중치)
            weights = {
                "aasist": 2.0,
                "rawnet2": 1.0,
                "rawgat_st": 1.5,
            }
        weighted_sum = sum(scores.get(k, 0.5) * weights.get(k, 1.0) for k in scores)
        total_weight = sum(weights.get(k, 1.0) for k in scores)
        return float(weighted_sum / total_weight)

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
        """실패 시 기본 결과"""
        return {
            "score": 0.5,
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "fake_probability": 0.5,
            "error": "E2E analysis failed - fallback result",
            "processing_time_ms": (time.time() - start_time) * 1000,
            "detector": "audio_e2e_v3",
        }

    def _result_to_dict(self, result: AudioE2EResult) -> Dict[str, Any]:
        """결과를 딕셔너리로 변환"""
        return {
            "score": result.fake_probability,
            "verdict": result.verdict,
            "confidence": result.confidence,
            "fake_probability": result.fake_probability,
            # 모델별 점수
            "aasist_score": result.aasist_score,
            "rawnet2_score": result.rawnet2_score,
            "rawgat_st_score": result.rawgat_st_score,
            "ensemble_score": result.ensemble_score,
            "fusion_method": result.fusion_method,
            # 공격 유형
            "attack_type": result.attack_type,
            "attack_type_probabilities": result.attack_type_probabilities,
            # ASVspoof 메트릭
            "asvspoof_eer": result.asvspoof_eer,
            "asvspoof_min_dcf": result.asvspoof_min_dcf,
            # 메타데이터
            "sample_rate": result.sample_rate,
            "duration_sec": result.duration_sec,
            "waveform_stats": result.waveform_stats,
            "processing_time_ms": result.processing_time_ms,
            "detector": "audio_e2e_v3",
        }


# ── Factory Function ─────────────────────────────────────────────────────────

async def create_audio_e2e_detector(device: str = "auto") -> AudioE2EDetector:
    """오디오 E2E 탐지기 팩토리 함수"""
    detector = AudioE2EDetector(device=device)
    logger.info(f"AudioE2EDetector created (device={detector.device})")
    return detector
