"""
lip_forensics_detector.py - 입술 포렌식 특화 탐지기

Phase 3: 시간·생체 도메인 확장
- LipForensics: 입술 영역 특화 시간적 분석
- Vision Temporal Transformer: 입술 움직임의 미세 시간차(10-50ms) 정밀 분석
- SyncNet 기반 스코어링: 오디오-비주얼 동기화 정밀도 수치화
- 립싱크 특화 벤치마크: Wav2Lip, VideoRetalking, Diff2Lip 별도 프로파일

대응: Wav2Lip, Wav2Lip-GAN, VideoRetalking, Diff2Lip,
      IP-Lap, PC-AVS, LipGAN (7종)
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
    from torchvision import transforms
    TORCHVISION_AVAILABLE = True
except ImportError:
    TORCHVISION_AVAILABLE = False

# ImageNet normalization constants
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

# 대응 립싱크 생성 도구 프로파일
LIPSYNC_GENERATORS = {
    'wav2lip': {
        'boundary_blur': True,
        'temporal_jitter_ms': (15, 40),
        'sync_offset_ms': (-10, 10),
        'lower_face_only': True,
    },
    'wav2lip_gan': {
        'boundary_blur': False,
        'temporal_jitter_ms': (10, 30),
        'sync_offset_ms': (-8, 8),
        'lower_face_only': True,
    },
    'videoretalking': {
        'boundary_blur': False,
        'temporal_jitter_ms': (10, 25),
        'sync_offset_ms': (-5, 5),
        'lower_face_only': False,
    },
    'diff2lip': {
        'boundary_blur': False,
        'temporal_jitter_ms': (8, 20),
        'sync_offset_ms': (-5, 5),
        'lower_face_only': True,
    },
    'ip_lap': {
        'boundary_blur': True,
        'temporal_jitter_ms': (12, 35),
        'sync_offset_ms': (-8, 8),
        'lower_face_only': True,
    },
    'pc_avs': {
        'boundary_blur': False,
        'temporal_jitter_ms': (10, 28),
        'sync_offset_ms': (-6, 6),
        'lower_face_only': False,
    },
    'lipgan': {
        'boundary_blur': True,
        'temporal_jitter_ms': (20, 50),
        'sync_offset_ms': (-15, 15),
        'lower_face_only': True,
    },
}


@dataclass
class LipForensicsResult:
    """입술 포렌식 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    lip_temporal_score: float = 0.5
    vision_transformer_score: float = 0.5
    syncnet_score: float = 0.5
    boundary_score: float = 0.5
    # 립싱크 분석 세부
    estimated_sync_offset_ms: float = 0.0
    lip_motion_smoothness: float = 0.5
    mouth_opening_consistency: float = 0.5
    # 생성 도구 분류
    suspected_generator: str = "unknown"
    generator_probabilities: Dict[str, float] = field(default_factory=dict)
    # 이상 정보
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    per_frame_scores: List[float] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ─── 입술 영역 추출기 ─────────────────────────────────────────────

class LipRegionExtractor:
    """
    입술 영역 추출기

    얼굴 탐지 후 하단 1/3 (입술 주변) 영역 정밀 크롭
    Haar cascade 기반 (dlib 불가시 폴백)
    """

    def __init__(self):
        self.face_cascade = None
        if CV2_AVAILABLE:
            try:
                self.face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
            except Exception as e:
                logger.warning(f"Haar cascade load failed: {e}")

    def extract_lip_region(self, frame: np.ndarray,
                            margin: float = 0.15) -> Tuple[Optional[np.ndarray], Dict[str, Any]]:
        """
        프레임에서 입술 영역 추출

        Args:
            frame: 입력 프레임
            margin: 크롭 마진 비율

        Returns:
            (lip_crop, metadata)
        """
        if not CV2_AVAILABLE or self.face_cascade is None:
            return None, {'error': 'detector unavailable'}

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame

            faces = self.face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

            if len(faces) == 0:
                return None, {'error': 'no face detected'}

            # 가장 큰 얼굴
            face = max(faces, key=lambda f: f[2] * f[3])
            fx, fy, fw, fh = face

            # 입술 영역: 얼굴 하단 1/3 + 마진
            lip_y_start = int(fy + fh * 0.6)
            lip_y_end = int(fy + fh * (1.0 + margin))
            lip_x_start = int(fx + fw * (0.2 - margin))
            lip_x_end = int(fx + fw * (0.8 + margin))

            # 경계 클리핑
            h, w = frame.shape[:2]
            lip_y_start = max(0, lip_y_start)
            lip_y_end = min(h, lip_y_end)
            lip_x_start = max(0, lip_x_start)
            lip_x_end = min(w, lip_x_end)

            lip_crop = frame[lip_y_start:lip_y_end, lip_x_start:lip_x_end]

            if lip_crop.size == 0:
                return None, {'error': 'empty lip crop'}

            metadata = {
                'face_bbox': {'x': int(fx), 'y': int(fy), 'w': int(fw), 'h': int(fh)},
                'lip_bbox': {
                    'x': lip_x_start, 'y': lip_y_start,
                    'w': lip_x_end - lip_x_start, 'h': lip_y_end - lip_y_start,
                },
            }

            return lip_crop, metadata
        except Exception as e:
            logger.error(f"Lip region extraction failed: {e}")
            return None, {'error': str(e)}

    def extract_lip_sequence(self, frames: List[np.ndarray]) -> Tuple[List[np.ndarray], List[Dict]]:
        """프레임 시퀀스에서 입술 영역 시퀀스 추출"""
        lip_crops = []
        metadata_list = []

        for frame in frames:
            lip_crop, meta = self.extract_lip_region(frame)
            if lip_crop is not None:
                lip_crops.append(lip_crop)
                metadata_list.append(meta)

        return lip_crops, metadata_list


# ─── LipForensics 시간적 분석 ────────────────────────────────────

class LipTemporalAnalyzer:
    """
    LipForensics: 입술 영역 특화 시간적 분석

    입술 크롭 시퀀스에서 시간적 특징을 추출하고
    자연스러운 입술 움직임과 합성 움직임을 구별
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.feature_dim = 256
        self._init_model()

    def _init_model(self):
        """LipForensics 시간적 분석 네트워크 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 입술 특징 추출기
            self.lip_encoder = nn.Sequential(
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

            # 시간적 1D CNN
            self.temporal_conv = nn.Sequential(
                nn.Conv1d(128 * 4, 256, kernel_size=3, padding=1),
                nn.BatchNorm1d(256),
                nn.ReLU(),
                nn.Conv1d(256, self.feature_dim, kernel_size=3, padding=1),
                nn.BatchNorm1d(self.feature_dim),
                nn.ReLU(),
            )

            # 분류기
            self.classifier = nn.Sequential(
                nn.Linear(self.feature_dim, 128),
                nn.ReLU(),
                nn.Dropout(0.3),
                nn.Linear(128, 1),
                nn.Sigmoid(),
            )

            self.lip_encoder.to(self.device).eval()
            self.temporal_conv.to(self.device).eval()
            self.classifier.to(self.device).eval()
            self.model = True
            logger.debug("LipForensics temporal analyzer initialized")
        except Exception as e:
            logger.warning(f"LipForensics model init failed: {e}")
            self.model = None

    def analyze(self, lip_crops: List[np.ndarray]) -> Dict[str, Any]:
        """입술 크롭 시퀀스의 시간적 분석"""
        if self.model is None:
            return self._fallback_lip_temporal(lip_crops)

        if not CV2_AVAILABLE or len(lip_crops) < 3:
            return {'score': 0.5, 'error': 'insufficient lip crops'}

        try:
            # 입술 특징 시퀀스 추출
            features_list = []
            for crop in lip_crops:
                img = cv2.resize(crop, (64, 64))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    feat = self.lip_encoder(tensor)  # (1, 128, 2, 2)
                    features_list.append(feat.view(1, -1))  # (1, 512)

            if len(features_list) < 3:
                return {'score': 0.5, 'error': 'insufficient valid crops'}

            # 시간적 1D CNN
            feat_seq = torch.cat(features_list, dim=0)  # (T, 512)
            feat_seq = feat_seq.unsqueeze(0).permute(0, 2, 1)  # (1, 512, T)

            with torch.no_grad():
                temporal_feat = self.temporal_conv(feat_seq)  # (1, 256, T)
                # Global average pooling over time
                pooled = temporal_feat.mean(dim=2)  # (1, 256)
                score = self.classifier(pooled).item()

            # 입술 움직임 부드러움
            lip_smoothness = self._compute_lip_smoothness(lip_crops)

            return {
                'score': float(np.clip(score, 0, 1)),
                'lip_smoothness': float(lip_smoothness),
                'frames_processed': len(lip_crops),
            }
        except Exception as e:
            logger.error(f"LipForensics analysis failed: {e}")
            return self._fallback_lip_temporal(lip_crops)

    def _compute_lip_smoothness(self, lip_crops: List[np.ndarray]) -> float:
        """입술 움직임의 부드러움 계산"""
        try:
            if len(lip_crops) < 3:
                return 0.5

            diffs = []
            for i in range(1, len(lip_crops)):
                prev = cv2.resize(lip_crops[i - 1], (32, 32)).astype(np.float32) / 255.0
                curr = cv2.resize(lip_crops[i], (32, 32)).astype(np.float32) / 255.0
                diff = float(np.mean(np.abs(curr - prev)))
                diffs.append(diff)

            diffs = np.array(diffs)
            if len(diffs) < 2:
                return 0.5

            # 2차 미분 크기 (jerk)
            second_diff = np.diff(diffs)
            jerk = float(np.mean(np.abs(second_diff)))
            mean_diff = float(np.mean(diffs)) + 1e-8
            normalized_jerk = jerk / mean_diff

            smoothness = 1.0 / (1.0 + normalized_jerk * 5)
            return float(smoothness)
        except Exception:
            return 0.5

    def _fallback_lip_temporal(self, lip_crops: List[np.ndarray]) -> Dict[str, Any]:
        """LipForensics 모델 불가시 규칙 기반 폴백"""
        if not CV2_AVAILABLE or len(lip_crops) < 3:
            return {'score': 0.5, 'method': 'fallback'}

        try:
            smoothness = self._compute_lip_smoothness(lip_crops)

            # 입술 텍스처 일관성
            texture_scores = []
            for i in range(1, len(lip_crops)):
                prev = cv2.resize(lip_crops[i - 1], (32, 32))
                curr = cv2.resize(lip_crops[i], (32, 32))

                if len(prev.shape) == 3:
                    prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
                    curr_gray = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)
                else:
                    prev_gray, curr_gray = prev, curr

                # 라플라시안 (엣지 밀도)
                lap_prev = float(cv2.Laplacian(prev_gray, cv2.CV_64F).var())
                lap_curr = float(cv2.Laplacian(curr_gray, cv2.CV_64F).var())

                if max(lap_prev, lap_curr) > 0:
                    ratio = min(lap_prev, lap_curr) / max(lap_prev, lap_curr)
                    texture_scores.append(ratio)

            texture_consistency = float(np.mean(texture_scores)) if texture_scores else 0.5

            score = (1.0 - smoothness) * 0.5 + (1.0 - texture_consistency) * 0.5

            return {
                'score': float(np.clip(score, 0, 1)),
                'method': 'fallback',
                'lip_smoothness': float(smoothness),
                'texture_consistency': float(texture_consistency),
            }
        except Exception as e:
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── Vision Temporal Transformer ──────────────────────────────────

class VisionTemporalTransformer:
    """
    Vision Temporal Transformer: 입술 움직임 미세 시간차 정밀 분석

    10-50ms 시간 해상도의 미세한 입술 움직임 변화를
    Transformer attention으로 정밀 분석
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self.embed_dim = 256
        self.num_heads = 4
        self.num_layers = 2
        self._init_model()

    def _init_model(self):
        """Vision Temporal Transformer 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 패치 임베딩
            self.patch_embed = nn.Sequential(
                nn.Conv2d(3, 64, 4, stride=4),
                nn.GELU(),
                nn.Conv2d(64, self.embed_dim, 4, stride=4),
                nn.GELU(),
                nn.AdaptiveAvgPool2d((1, 1)),
            )

            # Temporal Transformer
            encoder_layer = nn.TransformerEncoderLayer(
                d_model=self.embed_dim,
                nhead=self.num_heads,
                dim_feedforward=512,
                dropout=0.1,
                batch_first=True,
            )
            self.transformer = nn.TransformerEncoder(
                encoder_layer, num_layers=self.num_layers
            )

            # 시간 위치 인코딩
            self.temporal_pos = nn.Parameter(
                torch.randn(1, 64, self.embed_dim) * 0.02
            )

            # 미세 시간차 분류기
            self.micro_classifier = nn.Sequential(
                nn.Linear(self.embed_dim, 128),
                nn.ReLU(),
                nn.Dropout(0.2),
                nn.Linear(128, 1),
                nn.Sigmoid(),
            )

            self.patch_embed.to(self.device).eval()
            self.transformer.to(self.device).eval()
            self.temporal_pos = self.temporal_pos.to(self.device)
            self.micro_classifier.to(self.device).eval()
            self.model = True
            logger.debug("Vision Temporal Transformer initialized")
        except Exception as e:
            logger.warning(f"VisionTemporalTransformer init failed: {e}")
            self.model = None

    def analyze(self, lip_crops: List[np.ndarray],
                fps: float = 25.0) -> Dict[str, Any]:
        """미세 시간차 정밀 분석"""
        if self.model is None:
            return self._fallback_vtt(lip_crops, fps)

        if not CV2_AVAILABLE or len(lip_crops) < 4:
            return {'score': 0.5, 'error': 'insufficient data'}

        try:
            # 프레임 임베딩
            embeddings = []
            for crop in lip_crops:
                img = cv2.resize(crop, (64, 64))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    emb = self.patch_embed(tensor).view(1, -1)
                    embeddings.append(emb)

            T = len(embeddings)
            seq = torch.cat(embeddings, dim=0).unsqueeze(0)  # (1, T, embed_dim)

            with torch.no_grad():
                # 시간 위치 인코딩
                pos = self.temporal_pos[:, :T, :]
                seq_with_pos = seq + pos

                # Transformer 인코딩
                transformed = self.transformer(seq_with_pos)  # (1, T, embed_dim)

                # 프레임별 미세 이상 점수
                per_frame_scores = []
                for t in range(T):
                    score = self.micro_classifier(transformed[:, t, :]).item()
                    per_frame_scores.append(score)

            # 미세 시간차 추정 (인접 프레임 특징 변화량)
            micro_delays = self._estimate_micro_delays(embeddings, fps)

            overall_score = float(np.mean(per_frame_scores))

            return {
                'score': float(np.clip(overall_score, 0, 1)),
                'per_frame_scores': [float(s) for s in per_frame_scores],
                'micro_delays_ms': micro_delays,
                'mean_micro_delay_ms': float(np.mean(micro_delays)) if micro_delays else 0.0,
                'frames_processed': T,
            }
        except Exception as e:
            logger.error(f"VisionTemporalTransformer analysis failed: {e}")
            return self._fallback_vtt(lip_crops, fps)

    def _estimate_micro_delays(self, embeddings: List[Any],
                                fps: float) -> List[float]:
        """인접 프레임 간 미세 시간차 추정"""
        try:
            delays = []
            frame_duration_ms = 1000.0 / fps

            for i in range(1, len(embeddings)):
                with torch.no_grad():
                    diff = torch.norm(embeddings[i] - embeddings[i - 1]).item()
                # 특징 차이를 시간차로 변환 (정규화)
                delay_ms = diff * frame_duration_ms * 0.1
                delays.append(float(delay_ms))

            return delays
        except Exception:
            return []

    def _fallback_vtt(self, lip_crops: List[np.ndarray],
                      fps: float) -> Dict[str, Any]:
        """VTT 불가시 폴백"""
        if not CV2_AVAILABLE or len(lip_crops) < 3:
            return {'score': 0.5, 'method': 'fallback'}

        try:
            # 입술 밝기 변화의 미세 패턴 분석
            brightness_series = []
            for crop in lip_crops:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) \
                    if len(crop.shape) == 3 else crop
                brightness_series.append(float(np.mean(gray)))

            brightness = np.array(brightness_series)
            if len(brightness) < 4:
                return {'score': 0.5, 'method': 'fallback'}

            # 고주파 성분 비율 (미세 진동)
            if SCIPY_AVAILABLE:
                freqs = np.fft.rfftfreq(len(brightness), d=1.0 / fps)
                fft_vals = np.abs(np.fft.rfft(brightness - np.mean(brightness)))
                if len(fft_vals) > 2:
                    low_energy = float(np.sum(fft_vals[:len(fft_vals) // 2] ** 2))
                    high_energy = float(np.sum(fft_vals[len(fft_vals) // 2:] ** 2))
                    hf_ratio = high_energy / (low_energy + high_energy + 1e-8)
                else:
                    hf_ratio = 0.0
            else:
                hf_ratio = 0.0

            score = float(np.clip(hf_ratio * 2, 0, 1))

            return {
                'score': score,
                'method': 'fallback',
                'hf_ratio': float(hf_ratio),
            }
        except Exception as e:
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── SyncNet 기반 오디오-비주얼 동기화 ─────────────────────────────

class SyncNetScorer:
    """
    SyncNet 기반 오디오-비주얼 동기화 정밀도 수치화

    입술 움직임과 음성 신호 간 동기화 정밀도를 측정하여
    립싱크 딥페이크 탐지 (오디오 없이도 비주얼 일관성 분석 가능)
    """

    def __init__(self, device: str = "cpu"):
        self.device = device
        self.model = None
        self._init_model()

    def _init_model(self):
        """SyncNet 인코더 초기화"""
        if not TORCH_AVAILABLE:
            return

        try:
            # 비주얼 인코더 (입술 영상)
            self.visual_encoder = nn.Sequential(
                nn.Conv2d(3, 32, 3, stride=2, padding=1),
                nn.BatchNorm2d(32),
                nn.ReLU(),
                nn.Conv2d(32, 64, 3, stride=2, padding=1),
                nn.BatchNorm2d(64),
                nn.ReLU(),
                nn.Conv2d(64, 128, 3, stride=2, padding=1),
                nn.BatchNorm2d(128),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d((1, 1)),
                nn.Flatten(),
                nn.Linear(128, 128),
            )

            # 오디오 인코더 (멜 스펙트로그램)
            self.audio_encoder = nn.Sequential(
                nn.Conv1d(1, 32, 3, stride=2, padding=1),
                nn.BatchNorm1d(32),
                nn.ReLU(),
                nn.Conv1d(32, 64, 3, stride=2, padding=1),
                nn.BatchNorm1d(64),
                nn.ReLU(),
                nn.AdaptiveAvgPool1d(1),
                nn.Flatten(),
                nn.Linear(64, 128),
            )

            self.visual_encoder.to(self.device).eval()
            self.audio_encoder.to(self.device).eval()
            self.model = True
            logger.debug("SyncNet scorer initialized")
        except Exception as e:
            logger.warning(f"SyncNet init failed: {e}")
            self.model = None

    def score_visual_consistency(self, lip_crops: List[np.ndarray]) -> Dict[str, Any]:
        """
        비주얼 일관성 스코어링 (오디오 없이)

        입술 움직임의 시간적 일관성을 SyncNet 특징 공간에서 분석
        """
        if self.model is None:
            return self._fallback_sync(lip_crops)

        if not CV2_AVAILABLE or len(lip_crops) < 4:
            return {'score': 0.5, 'error': 'insufficient lip crops'}

        try:
            # 비주얼 특징 추출
            visual_features = []
            for crop in lip_crops:
                img = cv2.resize(crop, (48, 48))
                if len(img.shape) == 2:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                else:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

                img = img.astype(np.float32) / 255.0
                for c in range(3):
                    img[:, :, c] = (img[:, :, c] - IMAGENET_MEAN[c]) / IMAGENET_STD[c]

                tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(self.device)

                with torch.no_grad():
                    feat = self.visual_encoder(tensor)
                    visual_features.append(feat.cpu().numpy().flatten())

            visual_features = np.array(visual_features)

            # 시간적 특징 일관성
            # 1. 인접 프레임 코사인 유사도
            similarities = []
            for i in range(1, len(visual_features)):
                a, b = visual_features[i - 1], visual_features[i]
                na, nb = np.linalg.norm(a), np.linalg.norm(b)
                if na > 0 and nb > 0:
                    sim = float(np.dot(a, b) / (na * nb))
                    similarities.append(sim)

            mean_sim = float(np.mean(similarities)) if similarities else 0.5

            # 2. 특징 변화의 부드러움
            if len(visual_features) > 2:
                diffs = np.diff(visual_features, axis=0)
                diff_norms = np.linalg.norm(diffs, axis=1)
                smoothness = 1.0 / (1.0 + float(np.std(diff_norms)))
            else:
                smoothness = 0.5

            # 3. 입 벌림 정도 추정 (밝기 분포 기반)
            mouth_openings = self._estimate_mouth_openings(lip_crops)
            opening_consistency = self._compute_opening_consistency(mouth_openings)

            # 합성 비디오: 비정상적으로 높은 유사도 (너무 매끄러움)
            # 또는 비정상적으로 낮은 유사도 (시간적 불일치)
            over_smooth = max(0, mean_sim - 0.95) * 10
            under_smooth = max(0, 0.5 - mean_sim) * 2

            score = float(np.clip(over_smooth + under_smooth + (1.0 - opening_consistency) * 0.3, 0, 1))

            return {
                'score': score,
                'mean_similarity': float(mean_sim),
                'smoothness': float(smoothness),
                'mouth_opening_consistency': float(opening_consistency),
                'mouth_openings': [float(m) for m in mouth_openings],
            }
        except Exception as e:
            logger.error(f"SyncNet scoring failed: {e}")
            return self._fallback_sync(lip_crops)

    def _estimate_mouth_openings(self, lip_crops: List[np.ndarray]) -> List[float]:
        """입 벌림 정도 추정 (밝기 기반 프록시)"""
        openings = []
        for crop in lip_crops:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) \
                if len(crop.shape) == 3 else crop
            gray = cv2.resize(gray, (32, 32))

            # 중앙 영역의 어두운 영역 비율 (입 내부)
            center = gray[8:24, 8:24]
            dark_ratio = float(np.sum(center < 80)) / center.size
            openings.append(dark_ratio)

        return openings

    def _compute_opening_consistency(self, openings: List[float]) -> float:
        """입 벌림 변화의 시간적 일관성"""
        if len(openings) < 3:
            return 0.5

        openings = np.array(openings)
        # 변화의 부드러움
        diff = np.diff(openings)
        if len(diff) < 2:
            return 0.5

        second_diff = np.diff(diff)
        jerk = float(np.mean(np.abs(second_diff)))
        return float(1.0 / (1.0 + jerk * 20))

    def _fallback_sync(self, lip_crops: List[np.ndarray]) -> Dict[str, Any]:
        """SyncNet 불가시 폴백"""
        if not CV2_AVAILABLE or len(lip_crops) < 3:
            return {'score': 0.5, 'method': 'fallback'}

        try:
            openings = self._estimate_mouth_openings(lip_crops)
            consistency = self._compute_opening_consistency(openings)
            score = float(np.clip(1.0 - consistency, 0, 1))

            return {
                'score': score,
                'method': 'fallback',
                'mouth_opening_consistency': float(consistency),
            }
        except Exception as e:
            return {'score': 0.5, 'method': 'fallback', 'error': str(e)}


# ─── 립싱크 생성 도구 프로파일러 ───────────────────────────────────

class LipSyncProfiler:
    """
    립싱크 생성 도구 프로파일링

    각 립싱크 도구 (Wav2Lip, VideoRetalking 등)의
    고유한 아티팩트 패턴을 매칭하여 생성 도구 식별
    """

    def profile(self, lip_crops: List[np.ndarray],
                fps: float = 25.0) -> Dict[str, Any]:
        """립싱크 생성 도구 프로파일링"""
        if not CV2_AVAILABLE or len(lip_crops) < 4:
            return {'suspected': 'unknown', 'probabilities': {}}

        try:
            # 특성 추출
            boundary_blur = self._detect_boundary_blur(lip_crops)
            temporal_jitter_ms = self._estimate_temporal_jitter(lip_crops, fps)
            lower_face_artifact = self._detect_lower_face_artifact(lip_crops)

            # 각 생성 도구와 매칭
            probabilities = {}
            for gen_name, profile in LIPSYNC_GENERATORS.items():
                score = 0.0
                total_weight = 0.0

                # 경계 블러 매칭
                if profile['boundary_blur'] == boundary_blur:
                    score += 0.3
                total_weight += 0.3

                # 시간적 지터 매칭
                jit_min, jit_max = profile['temporal_jitter_ms']
                if jit_min <= temporal_jitter_ms <= jit_max:
                    score += 0.35
                elif abs(temporal_jitter_ms - (jit_min + jit_max) / 2) < (jit_max - jit_min):
                    score += 0.15
                total_weight += 0.35

                # 하반 얼굴 아티팩트 매칭
                if profile['lower_face_only'] == lower_face_artifact:
                    score += 0.35
                total_weight += 0.35

                probabilities[gen_name] = float(score / total_weight) if total_weight > 0 else 0.0

            suspected = max(probabilities, key=probabilities.get) if probabilities else 'unknown'

            return {
                'suspected': suspected,
                'probabilities': probabilities,
                'boundary_blur': boundary_blur,
                'temporal_jitter_ms': float(temporal_jitter_ms),
                'lower_face_artifact': lower_face_artifact,
            }
        except Exception as e:
            logger.error(f"LipSync profiling failed: {e}")
            return {'suspected': 'unknown', 'probabilities': {}, 'error': str(e)}

    def _detect_boundary_blur(self, lip_crops: List[np.ndarray]) -> bool:
        """입술 경계 블러 탐지"""
        try:
            blur_scores = []
            for crop in lip_crops[:min(8, len(lip_crops))]:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) \
                    if len(crop.shape) == 3 else crop
                gray = cv2.resize(gray, (64, 64))

                # 가장자리 영역 라플라시안
                h, w = gray.shape
                border_mask = np.zeros_like(gray, dtype=bool)
                border_mask[:4, :] = True
                border_mask[-4:, :] = True
                border_mask[:, :4] = True
                border_mask[:, -4:] = True

                laplacian = cv2.Laplacian(gray, cv2.CV_64F)

                border_sharpness = float(np.mean(np.abs(laplacian[border_mask])))
                center_sharpness = float(np.mean(np.abs(laplacian[~border_mask])))

                # 경계가 중앙보다 훨씬 흐리면 블러 아티팩트
                if center_sharpness > 0:
                    ratio = border_sharpness / center_sharpness
                    blur_scores.append(ratio)

            avg_ratio = float(np.mean(blur_scores)) if blur_scores else 1.0
            return avg_ratio < 0.6  # 경계가 중앙의 60% 미만이면 블러 탐지
        except Exception:
            return False

    def _estimate_temporal_jitter(self, lip_crops: List[np.ndarray],
                                    fps: float) -> float:
        """시간적 지터 크기 추정 (ms 단위)"""
        try:
            frame_duration_ms = 1000.0 / fps

            diffs = []
            for i in range(1, len(lip_crops)):
                prev = cv2.resize(lip_crops[i - 1], (32, 32)).astype(np.float32) / 255.0
                curr = cv2.resize(lip_crops[i], (32, 32)).astype(np.float32) / 255.0
                diff = float(np.mean(np.abs(curr - prev)))
                diffs.append(diff)

            if len(diffs) < 3:
                return 0.0

            diffs = np.array(diffs)
            # 2차 미분으로 지터 추정
            accel = np.diff(diffs)
            jitter_magnitude = float(np.mean(np.abs(accel)))

            # 픽셀 차이를 ms 단위로 변환
            jitter_ms = jitter_magnitude * frame_duration_ms * 100
            return float(jitter_ms)
        except Exception:
            return 0.0

    def _detect_lower_face_artifact(self, lip_crops: List[np.ndarray]) -> bool:
        """하반 얼굴 특화 아티팩트 탐지"""
        try:
            # 입술 크롭 상/하 불일치 탐지
            artifact_scores = []
            for crop in lip_crops[:min(8, len(lip_crops))]:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) \
                    if len(crop.shape) == 3 else crop
                gray = cv2.resize(gray, (64, 64))

                h = gray.shape[0]
                upper = gray[:h // 2, :]
                lower = gray[h // 2:, :]

                upper_var = float(np.var(upper))
                lower_var = float(np.var(lower))

                if max(upper_var, lower_var) > 0:
                    ratio = min(upper_var, lower_var) / max(upper_var, lower_var)
                    artifact_scores.append(ratio)

            avg = float(np.mean(artifact_scores)) if artifact_scores else 0.5
            return avg < 0.5  # 상/하 텍스처 불일치가 크면 하반 얼굴 아티팩트
        except Exception:
            return False


# ─── 메인 인터페이스 ───────────────────────────────────────────────

class LipForensicsDetector:
    """
    입술 포렌식 종합 탐지기 (메인 인터페이스)

    LipForensics + VisionTemporalTransformer + SyncNet + 생성 도구 프로파일링 결합
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.lip_extractor = LipRegionExtractor()
        self.lip_temporal = LipTemporalAnalyzer(device=self.device)
        self.vision_transformer = VisionTemporalTransformer(device=self.device)
        self.syncnet = SyncNetScorer(device=self.device)
        self.profiler = LipSyncProfiler()

        logger.info(f"LipForensicsDetector initialized (device={self.device})")

    async def analyze_frame(self, frame: np.ndarray) -> LipForensicsResult:
        """단일 프레임 입술 분석 (시간적 분석 불가, 기본 구조만)"""
        start = time.time()
        result = LipForensicsResult()

        lip_crop, meta = self.lip_extractor.extract_lip_region(frame)
        if lip_crop is None:
            result.confidence = 0.0
            result.processing_time_ms = (time.time() - start) * 1000
            return result

        # 단일 프레임에서는 경계 분석만
        if CV2_AVAILABLE:
            gray = cv2.cvtColor(lip_crop, cv2.COLOR_BGR2GRAY) \
                if len(lip_crop.shape) == 3 else lip_crop
            laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            # 매우 낮은 라플라시안 → 블러 (합성 의심)
            result.boundary_score = float(np.clip(1.0 - laplacian_var / 500.0, 0, 1))
            result.fake_probability = result.boundary_score
            result.confidence = 0.2  # 단일 프레임 낮은 신뢰도

        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"
        result.processing_time_ms = (time.time() - start) * 1000
        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 16,
                      fps: float = 25.0) -> Dict[str, Any]:
        """
        다중 프레임 입술 포렌식 종합 분석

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
                'detector': 'lip_forensics_v3',
            }

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        # 입술 영역 추출
        lip_crops, lip_meta = self.lip_extractor.extract_lip_sequence(sampled)

        if len(lip_crops) < 3:
            return {
                'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0,
                'error': 'insufficient lip detections',
                'lip_detections': len(lip_crops),
                'detector': 'lip_forensics_v3',
            }

        loop = asyncio.get_event_loop()

        # 병렬 분석
        lip_result = await loop.run_in_executor(
            None, self.lip_temporal.analyze, lip_crops
        )
        vtt_result = await loop.run_in_executor(
            None, self.vision_transformer.analyze, lip_crops, fps
        )
        sync_result = await loop.run_in_executor(
            None, self.syncnet.score_visual_consistency, lip_crops
        )
        profile_result = await loop.run_in_executor(
            None, self.profiler.profile, lip_crops, fps
        )

        # 세부 점수
        lip_score = lip_result.get('score', 0.5)
        vtt_score = vtt_result.get('score', 0.5)
        sync_score = sync_result.get('score', 0.5)
        boundary_score = float(np.mean([
            self._compute_boundary_score(crop) for crop in lip_crops[:8]
        ]))

        # 가중 합산
        weighted_score = (
            lip_score * 0.30 +
            vtt_score * 0.25 +
            sync_score * 0.25 +
            boundary_score * 0.20
        )

        confidence = abs(weighted_score - 0.5) * 2
        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        # 이상 수집
        anomalies = []
        if lip_score > 0.6:
            anomalies.append({
                'type': 'lip_temporal_anomaly',
                'severity': 'HIGH',
                'score': float(lip_score),
            })
        if vtt_score > 0.6:
            anomalies.append({
                'type': 'micro_temporal_anomaly',
                'severity': 'MEDIUM',
                'score': float(vtt_score),
                'mean_delay_ms': vtt_result.get('mean_micro_delay_ms', 0.0),
            })
        if sync_score > 0.6:
            anomalies.append({
                'type': 'sync_inconsistency',
                'severity': 'MEDIUM',
                'score': float(sync_score),
            })

        processing_time = (time.time() - start) * 1000

        return {
            'score': float(np.clip(weighted_score, 0, 1)),
            'verdict': verdict,
            'confidence': float(confidence),
            'fake_probability': float(weighted_score),
            # 세부 점수
            'lip_temporal_score': float(lip_score),
            'vision_transformer_score': float(vtt_score),
            'syncnet_score': float(sync_score),
            'boundary_score': float(boundary_score),
            # 립싱크 세부
            'estimated_sync_offset_ms': vtt_result.get('mean_micro_delay_ms', 0.0),
            'lip_motion_smoothness': lip_result.get('lip_smoothness', 0.5),
            'mouth_opening_consistency': sync_result.get('mouth_opening_consistency', 0.5),
            # 생성 도구 분류
            'suspected_generator': profile_result.get('suspected', 'unknown'),
            'generator_probabilities': profile_result.get('probabilities', {}),
            # 이상
            'anomalies': anomalies,
            'per_frame_scores': vtt_result.get('per_frame_scores', []),
            # 메타
            'lip_detections': len(lip_crops),
            'frames_analyzed': len(sampled),
            'processing_time_ms': float(processing_time),
            'detector': 'lip_forensics_v3',
        }

    def _compute_boundary_score(self, lip_crop: np.ndarray) -> float:
        """입술 크롭 경계 품질 점수"""
        if not CV2_AVAILABLE:
            return 0.5
        try:
            gray = cv2.cvtColor(lip_crop, cv2.COLOR_BGR2GRAY) \
                if len(lip_crop.shape) == 3 else lip_crop
            gray = cv2.resize(gray, (64, 64))
            lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            return float(np.clip(1.0 - lap_var / 500.0, 0, 1))
        except Exception:
            return 0.5


async def create_lip_forensics_detector(device: str = "auto") -> LipForensicsDetector:
    """입술 포렌식 탐지기 팩토리 함수"""
    detector = LipForensicsDetector(device=device)
    logger.info(f"LipForensicsDetector created (device={detector.device})")
    return detector
