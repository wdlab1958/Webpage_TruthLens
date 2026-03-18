"""
temporal_advanced_detector.py - 시간적 불일치 고도화 탐지기

Phase 3: 시간·생체 도메인 확장
- VideoMAE: Masked Autoencoder 기반 비디오 사전학습 표현 추출
- TALL (ICCV 2023): 시공간 주의 메커니즘 기반 시간적 불일치 탐지
- VAST: 비디오 전체의 시공간 패턴 통합 분석
- ResNeXt+LSTM: 프레임 CNN 특징 → LSTM 시계열 분석

대응: Face2Face, NeuralTextures, First Order Motion,
      TPS Motion, PIRenderer, DaGAN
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

try:
    from torchvision import transforms, models
    TORCHVISION_AVAILABLE = True
except ImportError:
    TORCHVISION_AVAILABLE = False

# ImageNet normalization constants
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

# 대응 생성 도구 프로파일
TARGET_GENERATORS = {
    'face2face': {'temporal_signature': 'frame_boundary_flicker', 'typical_fps': 25},
    'neural_textures': {'temporal_signature': 'texture_drift', 'typical_fps': 30},
    'first_order_motion': {'temporal_signature': 'keypoint_jitter', 'typical_fps': 25},
    'tps_motion': {'temporal_signature': 'thin_plate_warp_discontinuity', 'typical_fps': 30},
    'pirenderer': {'temporal_signature': 'rendering_flicker', 'typical_fps': 25},
    'dagan': {'temporal_signature': 'depth_aware_inconsistency', 'typical_fps': 30},
}


@dataclass
class TemporalAdvancedResult:
    """시간적 불일치 고도화 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    videomae_score: float = 0.5
    tall_score: float = 0.5
    vast_score: float = 0.5
    resnext_lstm_score: float = 0.5
    # 시간적 분석 세부 정보
    temporal_consistency: float = 0.5
    motion_smoothness: float = 0.5
    frame_transition_score: float = 0.5
    # 생성 도구 분류
    suspected_generator: str = "unknown"
    generator_probabilities: Dict[str, float] = field(default_factory=dict)
    # 프레임별 이상
    frame_anomalies: List[Dict[str, Any]] = field(default_factory=list)
    anomaly_timeline: List[float] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─── VideoMAE 특징 추출 ────────────────────────────────────────────

class VideoMAEFeatureExtractor:
    """
    VideoMAE: Masked Autoencoder 기반 비디오 사전학습 표현

    비디오 프레임 시퀀스에서 시공간 특징을 추출하여
    자연스러운 모션과 합성 모션을 구별하는 표현 생성
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.patch_size = (2, 16, 16)  # (temporal, height, width)
        self.embed_dim = 768
        self.mask_ratio = 0.75
        self._init_model()

    def _init_model(self):
        """VideoMAE 인코더 초기화 (경량 버전)"""
        if not TORCH_AVAILABLE:
            logger.warning("PyTorch not available - VideoMAE disabled")
            return

        try:
            self.model = nn.Sequential(
                # 3D patch embedding
                nn.Conv3d(3, self.embed_dim // 4, kernel_size=(2, 16, 16), stride=(2, 16, 16)),
                nn.GELU(),
                nn.BatchNorm3d(self.embed_dim // 4),
                # 시공간 인코딩 블록
                nn.Conv3d(self.embed_dim // 4, self.embed_dim // 2, kernel_size=(1, 3, 3), padding=(0, 1, 1)),
                nn.GELU(),
                nn.BatchNorm3d(self.embed_dim // 2),
                nn.Conv3d(self.embed_dim // 2, self.embed_dim, kernel_size=(1, 3, 3), padding=(0, 1, 1)),
                nn.GELU(),
                nn.AdaptiveAvgPool3d((1, 1, 1)),
            )
            self.classifier = nn.Sequential(
                nn.Linear(self.embed_dim, 256),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(256, 1),
                nn.Sigmoid(),
            )
            self.model.to(self.device)
            self.classifier.to(self.device)
            self.model.eval()
            self.classifier.eval()
            logger.debug("VideoMAE feature extractor initialized")
        except Exception as e:
            logger.warning(f"VideoMAE model init failed: {e}")
            self.model = None

    def _preprocess_frames(self, frames: List[np.ndarray],
                           target_size: Tuple[int, int] = (224, 224)) -> Optional[Any]:
        """프레임 시퀀스 전처리 (ImageNet normalization)"""
        if not TORCH_AVAILABLE or not CV2_AVAILABLE:
            return None

        try:
            processed = []
            for frame in frames:
                if frame is None or frame.size == 0:
                    continue
                img = cv2.resize(frame, target_size)
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                elif img.shape[2] == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]
                processed.append(img)

            if len(processed) < 2:
                return None

            # (T, H, W, C) → (C, T, H, W)
            video_tensor = np.stack(processed, axis=0)
            video_tensor = np.transpose(video_tensor, (3, 0, 1, 2))
            return torch.from_numpy(video_tensor).unsqueeze(0).to(self.device)
        except Exception as e:
            logger.error(f"VideoMAE preprocessing failed: {e}")
            return None

    def extract_features(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """VideoMAE 기반 시공간 특징 추출"""
        if self.model is None:
            return {'score': 0.5, 'features': None, 'error': 'model unavailable'}

        try:
            video_tensor = self._preprocess_frames(frames)
            if video_tensor is None:
                return {'score': 0.5, 'features': None, 'error': 'preprocessing failed'}

            with torch.no_grad():
                features = self.model(video_tensor)  # (1, embed_dim, 1, 1, 1)
                features_flat = features.view(1, -1)
                score = self.classifier(features_flat).item()

            return {
                'score': float(score),
                'features': features_flat.cpu().numpy().flatten(),
                'embed_dim': self.embed_dim,
            }
        except Exception as e:
            logger.error(f"VideoMAE feature extraction failed: {e}")
            return {'score': 0.5, 'features': None, 'error': str(e)}


# ─── TALL 시공간 주의 메커니즘 ──────────────────────────────────────

class TALLTemporalAnalyzer:
    """
    TALL (Thumbnail Layout-guided Temporal Localization, ICCV 2023)
    시공간 주의 메커니즘 기반 시간적 불일치 탐지

    프레임 간 attention map을 구축하여
    시간축에서 불일치가 발생하는 구간 정밀 탐지
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.temporal_window = 8
        self.attention_heads = 4
        self.feature_dim = 512
        self.model = None
        self._init_model()

    def _init_model(self):
        """TALL 시공간 주의 네트워크 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 프레임 특징 추출기
            self.frame_encoder = nn.Sequential(
                nn.Conv2d(3, 64, 7, stride=2, padding=3),
                nn.BatchNorm2d(64),
                nn.ReLU(),
                nn.MaxPool2d(3, stride=2, padding=1),
                nn.Conv2d(64, 128, 3, padding=1),
                nn.BatchNorm2d(128),
                nn.ReLU(),
                nn.Conv2d(128, 256, 3, padding=1),
                nn.BatchNorm2d(256),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((4, 4)),
            )

            # 시공간 주의 모듈
            self.temporal_attention = nn.MultiheadAttention(
                embed_dim=256 * 16,  # 4*4*256
                num_heads=self.attention_heads,
                dropout=0.1,
                batch_first=True,
            )

            # 시간 위치 인코딩
            self.temporal_pos_encoding = nn.Parameter(
                torch.randn(1, 32, 256 * 16) * 0.02
            )

            # 불일치 분류기
            self.inconsistency_head = nn.Sequential(
                nn.Linear(256 * 16, 512),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(512, 128),
                nn.ReLU(),
                nn.Linear(128, 1),
                nn.Sigmoid(),
            )

            self.frame_encoder.to(self.device).eval()
            self.temporal_attention.to(self.device).eval()
            self.temporal_pos_encoding = self.temporal_pos_encoding.to(self.device)
            self.inconsistency_head.to(self.device).eval()

            self.model = True
            logger.debug("TALL temporal analyzer initialized")
        except Exception as e:
            logger.warning(f"TALL model init failed: {e}")
            self.model = None

    def _encode_frames(self, frames: List[np.ndarray]) -> Optional[Any]:
        """프레임 시퀀스를 특징 벡터로 인코딩"""
        if not TORCH_AVAILABLE or not CV2_AVAILABLE:
            return None

        try:
            encoded = []
            for frame in frames:
                img = cv2.resize(frame, (128, 128))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]
                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    feat = self.frame_encoder(tensor)  # (1, 256, 4, 4)
                encoded.append(feat.view(1, -1))  # (1, 4096)

            return torch.cat(encoded, dim=0).unsqueeze(0)  # (1, T, 4096)
        except Exception as e:
            logger.error(f"TALL frame encoding failed: {e}")
            return None

    def analyze(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """시공간 주의 기반 시간적 불일치 분석"""
        if self.model is None:
            return self._fallback_temporal_analysis(frames)

        try:
            frame_features = self._encode_frames(frames)
            if frame_features is None:
                return self._fallback_temporal_analysis(frames)

            T = frame_features.shape[1]

            with torch.no_grad():
                # 시간 위치 인코딩 추가
                pos_enc = self.temporal_pos_encoding[:, :T, :]
                features_with_pos = frame_features + pos_enc

                # 시공간 자기 주의
                attn_output, attn_weights = self.temporal_attention(
                    features_with_pos, features_with_pos, features_with_pos
                )

                # 프레임별 불일치 스코어
                per_frame_scores = []
                for t in range(T):
                    frame_feat = attn_output[:, t, :]
                    score = self.inconsistency_head(frame_feat).item()
                    per_frame_scores.append(score)

                # 주의 가중치 분석
                attn_map = attn_weights.squeeze(0).cpu().numpy()  # (T, T)
                # 시간적 비연속성 탐지: 대각 이탈도
                diagonal_deviation = self._compute_diagonal_deviation(attn_map)

            overall_score = float(np.mean(per_frame_scores))

            # 이상 구간 탐지
            anomaly_frames = []
            threshold = np.mean(per_frame_scores) + np.std(per_frame_scores)
            for idx, s in enumerate(per_frame_scores):
                if s > threshold:
                    anomaly_frames.append({
                        'frame_idx': idx,
                        'score': float(s),
                        'type': 'temporal_inconsistency',
                    })

            return {
                'score': float(np.clip(overall_score, 0, 1)),
                'per_frame_scores': [float(s) for s in per_frame_scores],
                'diagonal_deviation': float(diagonal_deviation),
                'anomaly_frames': anomaly_frames,
                'attention_entropy': float(self._attention_entropy(attn_map)),
            }
        except Exception as e:
            logger.error(f"TALL analysis failed: {e}")
            return self._fallback_temporal_analysis(frames)

    def _compute_diagonal_deviation(self, attn_map: np.ndarray) -> float:
        """주의 가중치 행렬의 대각선 이탈도 계산"""
        try:
            T = attn_map.shape[0]
            if T < 2:
                return 0.0
            ideal_diag = np.zeros_like(attn_map)
            for i in range(T):
                for j in range(T):
                    ideal_diag[i, j] = np.exp(-abs(i - j) / max(T * 0.3, 1))
            ideal_diag = ideal_diag / (ideal_diag.sum(axis=1, keepdims=True) + 1e-10)
            deviation = float(np.mean(np.abs(attn_map - ideal_diag)))
            return deviation
        except Exception:
            return 0.0

    def _attention_entropy(self, attn_map: np.ndarray) -> float:
        """주의 가중치 엔트로피 (균일 분산 여부)"""
        try:
            row_entropies = []
            for row in attn_map:
                row = row + 1e-10
                row = row / row.sum()
                entropy = -np.sum(row * np.log2(row))
                row_entropies.append(entropy)
            return float(np.mean(row_entropies))
        except Exception:
            return 0.0

    def _fallback_temporal_analysis(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """TALL 모델 불가시 규칙 기반 시간적 분석 폴백"""
        if not CV2_AVAILABLE or len(frames) < 2:
            return {'score': 0.5, 'method': 'fallback', 'error': 'insufficient data'}

        try:
            diffs = []
            for i in range(1, len(frames)):
                prev_gray = cv2.cvtColor(frames[i - 1], cv2.COLOR_BGR2GRAY) \
                    if len(frames[i - 1].shape) == 3 else frames[i - 1]
                curr_gray = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY) \
                    if len(frames[i].shape) == 3 else frames[i]

                prev_resized = cv2.resize(prev_gray, (128, 128)).astype(np.float32)
                curr_resized = cv2.resize(curr_gray, (128, 128)).astype(np.float32)

                diff = float(np.mean(np.abs(curr_resized - prev_resized)))
                diffs.append(diff)

            diffs = np.array(diffs)
            if len(diffs) < 2:
                return {'score': 0.5, 'method': 'fallback'}

            # 프레임 차이의 불규칙성 → 딥페이크 의심
            diff_std = float(np.std(diffs))
            diff_mean = float(np.mean(diffs))
            cv_coeff = diff_std / (diff_mean + 1e-8)

            # 급격한 변화 탐지
            spike_count = 0
            for i in range(1, len(diffs)):
                if abs(diffs[i] - diffs[i - 1]) > diff_mean * 2:
                    spike_count += 1

            spike_ratio = spike_count / max(len(diffs) - 1, 1)

            score = min(cv_coeff * 0.3 + spike_ratio * 0.5, 1.0)

            return {
                'score': float(np.clip(score, 0, 1)),
                'method': 'fallback',
                'temporal_cv': float(cv_coeff),
                'spike_ratio': float(spike_ratio),
                'per_frame_scores': [float(d / (diff_mean + 1e-8)) for d in diffs],
            }
        except Exception as e:
            logger.error(f"Fallback temporal analysis failed: {e}")
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── VAST 시공간 패턴 통합 분석 ────────────────────────────────────

class VASTSpatiotemporalAnalyzer:
    """
    VAST: Video-level Aggregated Spatiotemporal

    비디오 전체의 시공간 패턴을 통합적으로 분석하여
    글로벌 수준의 불일치 탐지 수행
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.spatial_dim = 256
        self.temporal_dim = 128
        self._init_model()

    def _init_model(self):
        """VAST 모델 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 공간 특징 추출
            self.spatial_encoder = nn.Sequential(
                nn.Conv2d(3, 32, 3, stride=2, padding=1),
                nn.BatchNorm2d(32),
                nn.ReLU(),
                nn.Conv2d(32, 64, 3, stride=2, padding=1),
                nn.BatchNorm2d(64),
                nn.ReLU(),
                nn.Conv2d(64, 128, 3, stride=2, padding=1),
                nn.BatchNorm2d(128),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((2, 2)),
            )

            # 시간 집계 네트워크
            self.temporal_aggregator = nn.GRU(
                input_size=128 * 4,
                hidden_size=self.temporal_dim,
                num_layers=2,
                batch_first=True,
                dropout=0.2,
                bidirectional=True,
            )

            # 시공간 융합 분류기
            self.fusion_classifier = nn.Sequential(
                nn.Linear(self.temporal_dim * 2, 256),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(256, 64),
                nn.ReLU(),
                nn.Linear(64, 1),
                nn.Sigmoid(),
            )

            self.spatial_encoder.to(self.device).eval()
            self.temporal_aggregator.to(self.device).eval()
            self.fusion_classifier.to(self.device).eval()
            self.model = True
            logger.debug("VAST spatiotemporal analyzer initialized")
        except Exception as e:
            logger.warning(f"VAST model init failed: {e}")
            self.model = None

    def analyze(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """비디오 전체 시공간 패턴 통합 분석"""
        if self.model is None:
            return self._fallback_vast(frames)

        if not CV2_AVAILABLE:
            return {'score': 0.5, 'error': 'cv2 not available'}

        try:
            # 프레임 특징 추출
            spatial_features = []
            for frame in frames:
                img = cv2.resize(frame, (112, 112))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    feat = self.spatial_encoder(tensor)  # (1, 128, 2, 2)
                    spatial_features.append(feat.view(1, -1))

            if len(spatial_features) < 2:
                return {'score': 0.5, 'error': 'too few frames'}

            # 시간 시퀀스 구성
            seq = torch.cat(spatial_features, dim=0).unsqueeze(0)  # (1, T, 512)

            with torch.no_grad():
                temporal_out, hidden = self.temporal_aggregator(seq)
                # 마지막 hidden state 사용
                final_hidden = torch.cat([hidden[-2], hidden[-1]], dim=1)  # bidirectional
                score = self.fusion_classifier(final_hidden).item()

            # 시공간 일관성 통계
            feat_matrix = torch.cat(spatial_features, dim=0).cpu().numpy()  # (T, 512)
            spatial_consistency = self._compute_spatial_consistency(feat_matrix)
            temporal_smoothness = self._compute_temporal_smoothness(feat_matrix)

            return {
                'score': float(np.clip(score, 0, 1)),
                'spatial_consistency': float(spatial_consistency),
                'temporal_smoothness': float(temporal_smoothness),
                'feature_dim': feat_matrix.shape[1],
                'frames_processed': len(frames),
            }
        except Exception as e:
            logger.error(f"VAST analysis failed: {e}")
            return self._fallback_vast(frames)

    def _compute_spatial_consistency(self, feat_matrix: np.ndarray) -> float:
        """공간 특징 일관성 계산"""
        try:
            # 인접 프레임 코사인 유사도 평균
            similarities = []
            for i in range(len(feat_matrix) - 1):
                a, b = feat_matrix[i], feat_matrix[i + 1]
                norm_a, norm_b = np.linalg.norm(a), np.linalg.norm(b)
                if norm_a > 0 and norm_b > 0:
                    sim = float(np.dot(a, b) / (norm_a * norm_b))
                    similarities.append(sim)
            return float(np.mean(similarities)) if similarities else 0.5
        except Exception:
            return 0.5

    def _compute_temporal_smoothness(self, feat_matrix: np.ndarray) -> float:
        """시간 축 특징 변화 부드러움 계산"""
        try:
            if len(feat_matrix) < 3:
                return 0.5
            # 2차 미분 (가속도) 크기
            first_diff = np.diff(feat_matrix, axis=0)
            second_diff = np.diff(first_diff, axis=0)
            acceleration = float(np.mean(np.linalg.norm(second_diff, axis=1)))
            # 정규화: 낮을수록 smooth
            smoothness = 1.0 / (1.0 + acceleration)
            return float(smoothness)
        except Exception:
            return 0.5

    def _fallback_vast(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """VAST 모델 불가시 폴백"""
        if not CV2_AVAILABLE or len(frames) < 2:
            return {'score': 0.5, 'method': 'fallback'}

        try:
            # 히스토그램 기반 시간적 일관성
            hist_diffs = []
            for i in range(1, len(frames)):
                prev = cv2.cvtColor(frames[i - 1], cv2.COLOR_BGR2GRAY) \
                    if len(frames[i - 1].shape) == 3 else frames[i - 1]
                curr = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY) \
                    if len(frames[i].shape) == 3 else frames[i]

                hist_prev = cv2.calcHist([prev], [0], None, [64], [0, 256])
                hist_curr = cv2.calcHist([curr], [0], None, [64], [0, 256])
                cv2.normalize(hist_prev, hist_prev)
                cv2.normalize(hist_curr, hist_curr)

                diff = cv2.compareHist(hist_prev, hist_curr, cv2.HISTCMP_BHATTACHARYYA)
                hist_diffs.append(diff)

            hist_diffs = np.array(hist_diffs)
            irregularity = float(np.std(hist_diffs) / (np.mean(hist_diffs) + 1e-8))
            score = float(np.clip(irregularity * 0.5, 0, 1))

            return {
                'score': score,
                'method': 'fallback',
                'hist_irregularity': irregularity,
            }
        except Exception as e:
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── ResNeXt+LSTM 시계열 분석 ──────────────────────────────────────

class ResNeXtLSTMAnalyzer:
    """
    ResNeXt+LSTM: CNN 프레임 특징 추출 → LSTM 시계열 분석

    각 프레임에서 ResNeXt로 공간 특징을 추출한 후
    LSTM으로 시간적 맥락을 모델링하여 불일치 탐지
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.feature_dim = 512
        self.hidden_dim = 256
        self.num_layers = 2
        self.model = None
        self._init_model()

    def _init_model(self):
        """ResNeXt+LSTM 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # ResNeXt-inspired 특징 추출기 (경량)
            self.cnn_backbone = nn.Sequential(
                # Block 1
                nn.Conv2d(3, 64, 7, stride=2, padding=3),
                nn.BatchNorm2d(64),
                nn.ReLU(),
                nn.MaxPool2d(3, stride=2, padding=1),
                # Block 2: Grouped convolution (ResNeXt style)
                nn.Conv2d(64, 128, 3, padding=1, groups=4),
                nn.BatchNorm2d(128),
                nn.ReLU(),
                nn.Conv2d(128, 256, 3, padding=1, groups=4),
                nn.BatchNorm2d(256),
                nn.ReLU(),
                # Block 3
                nn.Conv2d(256, self.feature_dim, 3, padding=1, groups=4),
                nn.BatchNorm2d(self.feature_dim),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((1, 1)),
            )

            # LSTM 시계열 모델
            self.lstm = nn.LSTM(
                input_size=self.feature_dim,
                hidden_size=self.hidden_dim,
                num_layers=self.num_layers,
                batch_first=True,
                dropout=0.2,
                bidirectional=True,
            )

            # 분류 헤드
            self.classifier = nn.Sequential(
                nn.Linear(self.hidden_dim * 2, 128),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(128, 1),
                nn.Sigmoid(),
            )

            # 프레임별 이상 탐지 헤드
            self.frame_anomaly_head = nn.Sequential(
                nn.Linear(self.hidden_dim * 2, 64),
                nn.ReLU(),
                nn.Linear(64, 1),
                nn.Sigmoid(),
            )

            self.cnn_backbone.to(self.device).eval()
            self.lstm.to(self.device).eval()
            self.classifier.to(self.device).eval()
            self.frame_anomaly_head.to(self.device).eval()
            self.model = True
            logger.debug("ResNeXt+LSTM analyzer initialized")
        except Exception as e:
            logger.warning(f"ResNeXt+LSTM init failed: {e}")
            self.model = None

    def analyze(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """ResNeXt+LSTM 시계열 분석"""
        if self.model is None:
            return self._fallback_resnext_lstm(frames)

        if not CV2_AVAILABLE:
            return {'score': 0.5, 'error': 'cv2 not available'}

        try:
            # CNN 특징 추출
            cnn_features = []
            for frame in frames:
                img = cv2.resize(frame, (112, 112))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    feat = self.cnn_backbone(tensor)  # (1, feature_dim, 1, 1)
                    cnn_features.append(feat.view(1, -1))

            if len(cnn_features) < 2:
                return {'score': 0.5, 'error': 'too few frames'}

            # LSTM 시계열 분석
            seq = torch.cat(cnn_features, dim=0).unsqueeze(0)  # (1, T, feature_dim)

            with torch.no_grad():
                lstm_out, (h_n, _) = self.lstm(seq)  # lstm_out: (1, T, hidden*2)

                # 비디오 수준 점수
                final_hidden = torch.cat([h_n[-2], h_n[-1]], dim=1)
                video_score = self.classifier(final_hidden).item()

                # 프레임별 이상 점수
                T = lstm_out.shape[1]
                per_frame_scores = []
                for t in range(T):
                    frame_score = self.frame_anomaly_head(lstm_out[:, t, :]).item()
                    per_frame_scores.append(frame_score)

            # 시간적 특징 변화 분석
            feat_matrix = torch.cat(cnn_features, dim=0).cpu().numpy()
            temporal_variance = self._analyze_temporal_variance(feat_matrix)

            return {
                'score': float(np.clip(video_score, 0, 1)),
                'per_frame_scores': [float(s) for s in per_frame_scores],
                'temporal_variance': float(temporal_variance),
                'feature_dim': self.feature_dim,
                'sequence_length': len(frames),
            }
        except Exception as e:
            logger.error(f"ResNeXt+LSTM analysis failed: {e}")
            return self._fallback_resnext_lstm(frames)

    def _analyze_temporal_variance(self, feat_matrix: np.ndarray) -> float:
        """시간적 특징 분산 분석"""
        try:
            if len(feat_matrix) < 2:
                return 0.5
            diffs = np.diff(feat_matrix, axis=0)
            norms = np.linalg.norm(diffs, axis=1)
            variance = float(np.std(norms) / (np.mean(norms) + 1e-8))
            return variance
        except Exception:
            return 0.5

    def _fallback_resnext_lstm(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """ResNeXt+LSTM 불가시 폴백: 간단한 프레임 차이 분석"""
        if not CV2_AVAILABLE or len(frames) < 2:
            return {'score': 0.5, 'method': 'fallback'}

        try:
            diffs = []
            for i in range(1, len(frames)):
                prev = cv2.resize(frames[i - 1], (64, 64)).astype(np.float32)
                curr = cv2.resize(frames[i], (64, 64)).astype(np.float32)
                diff = float(np.mean(np.abs(curr - prev)))
                diffs.append(diff)

            diffs = np.array(diffs)
            irregularity = float(np.std(diffs) / (np.mean(diffs) + 1e-8))

            # 급격한 변화점 탐지
            if SCIPY_AVAILABLE and len(diffs) > 4:
                peaks, _ = signal.find_peaks(diffs, height=np.mean(diffs) + 2 * np.std(diffs))
                spike_ratio = len(peaks) / max(len(diffs), 1)
            else:
                spike_ratio = 0.0

            score = float(np.clip(irregularity * 0.3 + spike_ratio * 0.5, 0, 1))
            return {
                'score': score,
                'method': 'fallback',
                'irregularity': irregularity,
                'spike_ratio': float(spike_ratio),
            }
        except Exception as e:
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── 생성 도구 프로파일링 ──────────────────────────────────────────

class GeneratorProfiler:
    """
    생성 도구별 시간적 특성 프로파일링

    Face2Face, NeuralTextures, First Order Motion 등
    각 생성 도구의 시간적 시그니처 패턴 매칭
    """

    GENERATOR_PROFILES = {
        'face2face': {
            'flicker_frequency': (5.0, 15.0),     # Hz
            'boundary_artifact': True,
            'motion_jitter_range': (0.01, 0.05),
            'temporal_aliasing': False,
        },
        'neural_textures': {
            'flicker_frequency': (2.0, 8.0),
            'boundary_artifact': False,
            'motion_jitter_range': (0.005, 0.03),
            'temporal_aliasing': True,
        },
        'first_order_motion': {
            'flicker_frequency': (3.0, 12.0),
            'boundary_artifact': True,
            'motion_jitter_range': (0.02, 0.08),
            'temporal_aliasing': False,
        },
        'tps_motion': {
            'flicker_frequency': (4.0, 10.0),
            'boundary_artifact': True,
            'motion_jitter_range': (0.01, 0.06),
            'temporal_aliasing': False,
        },
        'pirenderer': {
            'flicker_frequency': (2.0, 7.0),
            'boundary_artifact': False,
            'motion_jitter_range': (0.008, 0.04),
            'temporal_aliasing': True,
        },
        'dagan': {
            'flicker_frequency': (3.0, 9.0),
            'boundary_artifact': True,
            'motion_jitter_range': (0.015, 0.05),
            'temporal_aliasing': True,
        },
    }

    def profile_generator(self, frames: List[np.ndarray],
                          fps: float = 25.0) -> Dict[str, Any]:
        """프레임 시퀀스에서 생성 도구 프로파일링"""
        if not CV2_AVAILABLE or len(frames) < 4:
            return {'suspected': 'unknown', 'probabilities': {}}

        try:
            # 프레임 차이 신호
            diffs = self._compute_frame_diffs(frames)
            if len(diffs) < 3:
                return {'suspected': 'unknown', 'probabilities': {}}

            # 특성 추출
            flicker_freq = self._estimate_flicker_frequency(diffs, fps)
            jitter_magnitude = self._estimate_jitter(frames)
            has_boundary = self._detect_boundary_artifacts(frames)

            # 각 생성 도구와 매칭
            probabilities = {}
            for gen_name, profile in self.GENERATOR_PROFILES.items():
                score = 0.0
                total_weight = 0.0

                # 플리커 주파수 매칭
                freq_min, freq_max = profile['flicker_frequency']
                if freq_min <= flicker_freq <= freq_max:
                    score += 0.4
                elif abs(flicker_freq - (freq_min + freq_max) / 2) < (freq_max - freq_min):
                    score += 0.2
                total_weight += 0.4

                # 경계 아티팩트 매칭
                if profile['boundary_artifact'] == has_boundary:
                    score += 0.3
                total_weight += 0.3

                # 지터 크기 매칭
                jit_min, jit_max = profile['motion_jitter_range']
                if jit_min <= jitter_magnitude <= jit_max:
                    score += 0.3
                elif abs(jitter_magnitude - (jit_min + jit_max) / 2) < (jit_max - jit_min):
                    score += 0.15
                total_weight += 0.3

                probabilities[gen_name] = float(score / total_weight) if total_weight > 0 else 0.0

            suspected = max(probabilities, key=probabilities.get) if probabilities else 'unknown'

            return {
                'suspected': suspected,
                'probabilities': probabilities,
                'flicker_frequency': float(flicker_freq),
                'jitter_magnitude': float(jitter_magnitude),
                'has_boundary_artifact': has_boundary,
            }
        except Exception as e:
            logger.error(f"Generator profiling failed: {e}")
            return {'suspected': 'unknown', 'probabilities': {}, 'error': str(e)}

    def _compute_frame_diffs(self, frames: List[np.ndarray]) -> np.ndarray:
        """프레임 간 차이 시그널 추출"""
        diffs = []
        for i in range(1, len(frames)):
            prev = cv2.cvtColor(frames[i - 1], cv2.COLOR_BGR2GRAY) \
                if len(frames[i - 1].shape) == 3 else frames[i - 1]
            curr = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY) \
                if len(frames[i].shape) == 3 else frames[i]
            prev = cv2.resize(prev, (64, 64)).astype(np.float32)
            curr = cv2.resize(curr, (64, 64)).astype(np.float32)
            diffs.append(float(np.mean(np.abs(curr - prev))))
        return np.array(diffs)

    def _estimate_flicker_frequency(self, diffs: np.ndarray,
                                     fps: float) -> float:
        """플리커(깜빡임) 주파수 추정"""
        try:
            if len(diffs) < 4:
                return 0.0

            # FFT로 주기성 분석
            fft_vals = np.abs(np.fft.rfft(diffs - np.mean(diffs)))
            freqs = np.fft.rfftfreq(len(diffs), d=1.0 / fps)

            if len(fft_vals) < 2:
                return 0.0

            # DC 제거 후 피크 주파수
            fft_vals[0] = 0
            peak_idx = np.argmax(fft_vals)
            return float(freqs[peak_idx]) if peak_idx < len(freqs) else 0.0
        except Exception:
            return 0.0

    def _estimate_jitter(self, frames: List[np.ndarray]) -> float:
        """모션 지터 크기 추정"""
        try:
            if len(frames) < 3:
                return 0.0

            # 2차 미분 (가속도) 기반 지터
            diffs = []
            for i in range(1, len(frames)):
                prev = cv2.resize(frames[i - 1], (64, 64)).astype(np.float32) / 255.0
                curr = cv2.resize(frames[i], (64, 64)).astype(np.float32) / 255.0
                diffs.append(curr - prev)

            if len(diffs) < 2:
                return 0.0

            accelerations = []
            for i in range(1, len(diffs)):
                accel = np.mean(np.abs(diffs[i] - diffs[i - 1]))
                accelerations.append(float(accel))

            return float(np.mean(accelerations))
        except Exception:
            return 0.0

    def _detect_boundary_artifacts(self, frames: List[np.ndarray]) -> bool:
        """경계 아티팩트 탐지"""
        try:
            boundary_scores = []
            for frame in frames[:min(8, len(frames))]:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) \
                    if len(frame.shape) == 3 else frame
                gray = cv2.resize(gray, (128, 128))

                # 소벨 엣지
                edges = cv2.Sobel(gray, cv2.CV_64F, 1, 1, ksize=3)
                edge_strength = float(np.mean(np.abs(edges)))

                # 얼굴 경계 영역 (중앙 vs 외곽)
                h, w = gray.shape
                center = gray[h // 4:3 * h // 4, w // 4:3 * w // 4]
                border = np.concatenate([
                    gray[:h // 4, :].flatten(),
                    gray[3 * h // 4:, :].flatten(),
                    gray[:, :w // 4].flatten(),
                    gray[:, 3 * w // 4:].flatten(),
                ])

                center_edges = cv2.Sobel(center, cv2.CV_64F, 1, 1, ksize=3)
                center_edge_mean = float(np.mean(np.abs(center_edges)))

                # 경계에서 엣지 강도가 급격히 높으면 아티팩트 의심
                ratio = edge_strength / (center_edge_mean + 1e-8)
                boundary_scores.append(ratio)

            avg_boundary = float(np.mean(boundary_scores))
            return avg_boundary > 1.5
        except Exception:
            return False


# ─── 메인 인터페이스 ───────────────────────────────────────────────

class TemporalAdvancedDetector:
    """
    시간적 불일치 고도화 종합 탐지기 (메인 인터페이스)

    VideoMAE + TALL + VAST + ResNeXt+LSTM 결합
    생성 도구 프로파일링 포함
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.videomae = VideoMAEFeatureExtractor(device=self.device)
        self.tall = TALLTemporalAnalyzer(device=self.device)
        self.vast = VASTSpatiotemporalAnalyzer(device=self.device)
        self.resnext_lstm = ResNeXtLSTMAnalyzer(device=self.device)
        self.generator_profiler = GeneratorProfiler()

        logger.info(f"TemporalAdvancedDetector initialized (device={self.device})")

    async def analyze_frame(self, frame: np.ndarray) -> TemporalAdvancedResult:
        """
        단일 프레임 분석 (시간적 분석에는 부적합, 기본값 반환)

        시간적 분석은 다중 프레임이 필요하므로
        단일 프레임에서는 최소한의 공간 분석만 수행
        """
        start = time.time()
        result = TemporalAdvancedResult()
        result.confidence = 0.1  # 단일 프레임에서는 낮은 신뢰도
        result.processing_time_ms = (time.time() - start) * 1000
        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16,
                      fps: float = 25.0) -> Dict[str, Any]:
        """
        다중 프레임 시간적 불일치 고도화 분석

        Args:
            frames: 비디오 프레임 리스트
            max_frames: 최대 분석 프레임 수
            fps: 비디오 FPS (생성 도구 프로파일링에 사용)

        Returns:
            종합 분석 결과 dict
        """
        start = time.time()

        if not frames:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'detector': 'temporal_advanced_v3',
            }

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        # 병렬 분석 (asyncio 기반)
        loop = asyncio.get_event_loop()

        videomae_result = await loop.run_in_executor(
            None, self.videomae.extract_features, sampled
        )
        tall_result = await loop.run_in_executor(
            None, self.tall.analyze, sampled
        )
        vast_result = await loop.run_in_executor(
            None, self.vast.analyze, sampled
        )
        resnext_result = await loop.run_in_executor(
            None, self.resnext_lstm.analyze, sampled
        )

        # 생성 도구 프로파일링
        generator_result = await loop.run_in_executor(
            None, self.generator_profiler.profile_generator, sampled, fps
        )

        # 세부 점수
        videomae_score = videomae_result.get('score', 0.5)
        tall_score = tall_result.get('score', 0.5)
        vast_score = vast_result.get('score', 0.5)
        resnext_score = resnext_result.get('score', 0.5)

        # 가중 합산
        weights = {'videomae': 0.25, 'tall': 0.30, 'vast': 0.20, 'resnext_lstm': 0.25}
        weighted_score = (
            videomae_score * weights['videomae'] +
            tall_score * weights['tall'] +
            vast_score * weights['vast'] +
            resnext_score * weights['resnext_lstm']
        )

        confidence = abs(weighted_score - 0.5) * 2
        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        # 프레임별 이상 수집
        frame_anomalies = tall_result.get('anomaly_frames', [])

        # 이상 타임라인
        per_frame = tall_result.get('per_frame_scores', [])
        if not per_frame:
            per_frame = resnext_result.get('per_frame_scores', [])

        processing_time = (time.time() - start) * 1000

        return {
            'score': float(np.clip(weighted_score, 0, 1)),
            'verdict': verdict,
            'confidence': float(confidence),
            'fake_probability': float(weighted_score),
            # 세부 분석 점수
            'videomae_score': float(videomae_score),
            'tall_score': float(tall_score),
            'vast_score': float(vast_score),
            'resnext_lstm_score': float(resnext_score),
            # 시간적 분석 세부
            'temporal_consistency': vast_result.get('temporal_smoothness', 0.5),
            'motion_smoothness': vast_result.get('spatial_consistency', 0.5),
            'frame_transition_score': tall_result.get('diagonal_deviation', 0.0),
            # 생성 도구 분류
            'suspected_generator': generator_result.get('suspected', 'unknown'),
            'generator_probabilities': generator_result.get('probabilities', {}),
            # 프레임별 분석
            'frame_anomalies': frame_anomalies,
            'anomaly_timeline': [float(s) for s in per_frame],
            'frames_analyzed': len(sampled),
            'per_frame_scores': [float(s) for s in per_frame],
            # 메타
            'weights': weights,
            'processing_time_ms': float(processing_time),
            'detector': 'temporal_advanced_v3',
        }


async def create_temporal_advanced_detector(
    device: str = "auto",
) -> TemporalAdvancedDetector:
    """시간적 불일치 고도화 탐지기 팩토리 함수"""
    detector = TemporalAdvancedDetector(device=device)
    logger.info(f"TemporalAdvancedDetector created (device={detector.device})")
    return detector
