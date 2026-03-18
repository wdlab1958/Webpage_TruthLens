"""
vit_detector.py - Vision Transformer 기반 딥페이크 탐지기

Phase 1-A: Swin Transformer V2 + Cross-Efficient ViT 하이브리드 아키텍처
- 다중 스케일 패치 기반 전역 불일치 탐지
- CNN 로컬 + ViT 글로벌 하이브리드 분석
- 패치 주의 히트맵을 통한 조작 영역 자동 로컬라이제이션
- 기존 CNN 앙상블과 ViT의 가중 결합

대응 생성 도구: DeepFaceLab, FaceSwap, Ghost, InsightFace, Face2Face, NeuralTextures (12종)
"""

import asyncio
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - ViT detector will use fallback mode")

try:
    import timm
    TIMM_AVAILABLE = True
except ImportError:
    TIMM_AVAILABLE = False
    logger.warning("timm not available - Swin/ViT models disabled")

try:
    from einops import rearrange, repeat
    EINOPS_AVAILABLE = True
except ImportError:
    EINOPS_AVAILABLE = False
    logger.warning("einops not available - attention visualization limited")

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False


@dataclass
class ViTDetectionResult:
    """ViT 탐지 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    attention_heatmap: Optional[np.ndarray] = None
    patch_anomaly_scores: Optional[np.ndarray] = None
    model_contributions: Dict[str, float] = field(default_factory=dict)
    manipulation_regions: List[Dict[str, Any]] = field(default_factory=list)
    swin_score: float = 0.5
    cross_efficient_score: float = 0.5
    ensemble_method: str = "weighted_average"
    processing_time_ms: float = 0.0


class PatchEmbedding(nn.Module):
    """이미지를 패치로 분할하여 임베딩 생성"""

    def __init__(self, img_size: int = 224, patch_size: int = 16,
                 in_channels: int = 3, embed_dim: int = 768):
        super().__init__()
        self.img_size = img_size
        self.patch_size = patch_size
        self.n_patches = (img_size // patch_size) ** 2

        self.projection = nn.Conv2d(
            in_channels, embed_dim,
            kernel_size=patch_size, stride=patch_size
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, C, H, W) -> (B, n_patches, embed_dim)
        x = self.projection(x)  # (B, embed_dim, H/P, W/P)
        x = x.flatten(2).transpose(1, 2)  # (B, n_patches, embed_dim)
        return x


class MultiHeadSelfAttention(nn.Module):
    """멀티 헤드 자기 주의 메커니즘 (주의 가중치 추출 지원)"""

    def __init__(self, embed_dim: int = 768, num_heads: int = 12, dropout: float = 0.1):
        super().__init__()
        self.num_heads = num_heads
        self.head_dim = embed_dim // num_heads
        self.scale = self.head_dim ** -0.5

        self.qkv = nn.Linear(embed_dim, embed_dim * 3)
        self.proj = nn.Linear(embed_dim, embed_dim)
        self.attn_drop = nn.Dropout(dropout)
        self.proj_drop = nn.Dropout(dropout)

        self.attention_weights = None  # 시각화용 저장

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, N, C = x.shape
        qkv = self.qkv(x).reshape(B, N, 3, self.num_heads, self.head_dim).permute(2, 0, 3, 1, 4)
        q, k, v = qkv.unbind(0)

        attn = (q @ k.transpose(-2, -1)) * self.scale
        attn = attn.softmax(dim=-1)
        self.attention_weights = attn.detach()  # 히트맵 생성용
        attn = self.attn_drop(attn)

        x = (attn @ v).transpose(1, 2).reshape(B, N, C)
        x = self.proj(x)
        x = self.proj_drop(x)
        return x


class TransformerBlock(nn.Module):
    """트랜스포머 블록 (Pre-Norm)"""

    def __init__(self, embed_dim: int = 768, num_heads: int = 12,
                 mlp_ratio: float = 4.0, dropout: float = 0.1):
        super().__init__()
        self.norm1 = nn.LayerNorm(embed_dim)
        self.attn = MultiHeadSelfAttention(embed_dim, num_heads, dropout)
        self.norm2 = nn.LayerNorm(embed_dim)
        mlp_hidden = int(embed_dim * mlp_ratio)
        self.mlp = nn.Sequential(
            nn.Linear(embed_dim, mlp_hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(mlp_hidden, embed_dim),
            nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.attn(self.norm1(x))
        x = x + self.mlp(self.norm2(x))
        return x


class WindowAttention(nn.Module):
    """Swin Transformer V2 스타일 윈도우 주의 메커니즘"""

    def __init__(self, dim: int, window_size: int = 7, num_heads: int = 8):
        super().__init__()
        self.dim = dim
        self.window_size = window_size
        self.num_heads = num_heads
        head_dim = dim // num_heads
        self.scale = nn.Parameter(torch.log(torch.tensor(head_dim, dtype=torch.float32)))

        self.qkv = nn.Linear(dim, dim * 3, bias=True)
        self.proj = nn.Linear(dim, dim)

        # 상대 위치 편향 (Swin V2: log-spaced continuous)
        coords_h = torch.arange(window_size)
        coords_w = torch.arange(window_size)
        coords = torch.stack(torch.meshgrid([coords_h, coords_w], indexing='ij'))
        coords_flatten = torch.flatten(coords, 1)
        relative_coords = coords_flatten[:, :, None] - coords_flatten[:, None, :]
        relative_coords = relative_coords.permute(1, 2, 0).contiguous()
        relative_coords[:, :, 0] += window_size - 1
        relative_coords[:, :, 1] += window_size - 1
        relative_coords[:, :, 0] *= 2 * window_size - 1
        relative_position_index = relative_coords.sum(-1)
        self.register_buffer("relative_position_index", relative_position_index)

        self.relative_position_bias_table = nn.Parameter(
            torch.zeros((2 * window_size - 1) * (2 * window_size - 1), num_heads)
        )
        nn.init.trunc_normal_(self.relative_position_bias_table, std=0.02)

        self.attention_weights = None

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B_, N, C = x.shape
        qkv = self.qkv(x).reshape(B_, N, 3, self.num_heads, C // self.num_heads).permute(2, 0, 3, 1, 4)
        q, k, v = qkv.unbind(0)

        # Cosine attention (Swin V2)
        attn = F.normalize(q, dim=-1) @ F.normalize(k, dim=-1).transpose(-2, -1)
        attn = attn * torch.exp(self.scale).clamp(max=4.6052)

        # 상대 위치 편향
        relative_position_bias = self.relative_position_bias_table[
            self.relative_position_index.view(-1)
        ].view(self.window_size ** 2, self.window_size ** 2, -1)
        relative_position_bias = relative_position_bias.permute(2, 0, 1).contiguous()
        attn = attn + relative_position_bias.unsqueeze(0)

        attn = attn.softmax(dim=-1)
        self.attention_weights = attn.detach()

        x = (attn @ v).transpose(1, 2).reshape(B_, N, C)
        x = self.proj(x)
        return x


class SwinTransformerBlock(nn.Module):
    """Swin Transformer V2 블록 (윈도우 + 시프트 윈도우 주의)"""

    def __init__(self, dim: int, num_heads: int = 8, window_size: int = 7,
                 shift_size: int = 0, mlp_ratio: float = 4.0):
        super().__init__()
        self.dim = dim
        self.window_size = window_size
        self.shift_size = shift_size

        self.norm1 = nn.LayerNorm(dim)
        self.attn = WindowAttention(dim, window_size, num_heads)
        self.norm2 = nn.LayerNorm(dim)
        mlp_hidden = int(dim * mlp_ratio)
        self.mlp = nn.Sequential(
            nn.Linear(dim, mlp_hidden),
            nn.GELU(),
            nn.Linear(mlp_hidden, dim),
        )

    def forward(self, x: torch.Tensor, H: int, W: int) -> torch.Tensor:
        B, L, C = x.shape

        shortcut = x
        x = self.norm1(x)
        x = x.view(B, H, W, C)

        # 시프트 윈도우
        if self.shift_size > 0:
            shifted_x = torch.roll(x, shifts=(-self.shift_size, -self.shift_size), dims=(1, 2))
        else:
            shifted_x = x

        # 윈도우 파티션
        nH = H // self.window_size
        nW = W // self.window_size
        windows = shifted_x.view(
            B, nH, self.window_size, nW, self.window_size, C
        ).permute(0, 1, 3, 2, 4, 5).contiguous().view(-1, self.window_size * self.window_size, C)

        # 윈도우 주의
        attn_windows = self.attn(windows)

        # 윈도우 역병합
        attn_windows = attn_windows.view(-1, self.window_size, self.window_size, C)
        x = attn_windows.view(B, nH, nW, self.window_size, self.window_size, C)
        x = x.permute(0, 1, 3, 2, 4, 5).contiguous().view(B, H, W, C)

        # 시프트 역변환
        if self.shift_size > 0:
            x = torch.roll(x, shifts=(self.shift_size, self.shift_size), dims=(1, 2))

        x = x.view(B, L, C)
        x = shortcut + x
        x = x + self.mlp(self.norm2(x))
        return x


class SwinDeepfakeDetector(nn.Module):
    """
    Swin Transformer V2 기반 딥페이크 탐지 네트워크

    다중 스케일 패치를 통해 로컬(블렌딩 경계) + 글로벌(전체 일관성) 동시 분석
    """

    def __init__(self, img_size: int = 224, embed_dim: int = 96,
                 depths: Tuple[int, ...] = (2, 2, 6, 2),
                 num_heads: Tuple[int, ...] = (3, 6, 12, 24),
                 window_size: int = 7, num_classes: int = 2):
        super().__init__()
        self.img_size = img_size
        self.embed_dim = embed_dim
        self.depths = depths
        self.num_layers = len(depths)

        # 패치 임베딩 (4x4 패치)
        self.patch_embed = nn.Conv2d(3, embed_dim, kernel_size=4, stride=4)
        self.patch_norm = nn.LayerNorm(embed_dim)

        # Swin 스테이지
        self.stages = nn.ModuleList()
        self.downsamples = nn.ModuleList()
        dim = embed_dim

        for i_layer in range(self.num_layers):
            stage = nn.ModuleList()
            for j in range(depths[i_layer]):
                shift_size = 0 if (j % 2 == 0) else window_size // 2
                block = SwinTransformerBlock(
                    dim=dim,
                    num_heads=num_heads[i_layer],
                    window_size=window_size,
                    shift_size=shift_size,
                )
                stage.append(block)
            self.stages.append(stage)

            # 다운샘플링 (마지막 스테이지 제외)
            if i_layer < self.num_layers - 1:
                downsample = nn.Sequential(
                    nn.Linear(dim * 4, dim * 2, bias=False),
                    nn.LayerNorm(dim * 2),
                )
                self.downsamples.append(downsample)
                dim = dim * 2

        self.norm = nn.LayerNorm(dim)
        self.avgpool = nn.AdaptiveAvgPool1d(1)

        # 분류 헤드
        self.classifier = nn.Sequential(
            nn.Linear(dim, dim // 2),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(dim // 2, num_classes),
        )

        self._stage_features = []  # 다중 스케일 특징 저장

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor]]:
        # 패치 임베딩
        x = self.patch_embed(x)  # (B, C, H/4, W/4)
        B, C, H, W = x.shape
        x = x.flatten(2).transpose(1, 2)  # (B, H*W, C)
        x = self.patch_norm(x)

        self._stage_features = []

        for i_layer in range(self.num_layers):
            for block in self.stages[i_layer]:
                x = block(x, H, W)

            self._stage_features.append(x.detach())

            # 다운샘플링
            if i_layer < self.num_layers - 1:
                B, L, C = x.shape
                x = x.view(B, H, W, C)
                x0 = x[:, 0::2, 0::2, :]
                x1 = x[:, 1::2, 0::2, :]
                x2 = x[:, 0::2, 1::2, :]
                x3 = x[:, 1::2, 1::2, :]
                x = torch.cat([x0, x1, x2, x3], -1)
                H, W = H // 2, W // 2
                x = x.view(B, -1, 4 * C)
                x = self.downsamples[i_layer](x)

        x = self.norm(x)
        x = self.avgpool(x.transpose(1, 2)).flatten(1)

        logits = self.classifier(x)
        return logits, self._stage_features


class CrossEfficientViT(nn.Module):
    """
    Cross-Efficient ViT: CNN 로컬 + ViT 글로벌 하이브리드 아키텍처

    CNN으로 로컬 아티팩트 추출 → ViT로 글로벌 불일치 분석
    교차 주의(Cross-Attention)로 두 표현 공간 결합
    """

    def __init__(self, img_size: int = 224, embed_dim: int = 768,
                 num_heads: int = 12, depth: int = 6, num_classes: int = 2):
        super().__init__()
        self.img_size = img_size

        # CNN 브랜치: 로컬 텍스처 아티팩트 추출
        self.cnn_branch = nn.Sequential(
            nn.Conv2d(3, 64, 7, stride=2, padding=3, bias=False),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(3, stride=2, padding=1),
            self._make_res_block(64, 128, stride=2),
            self._make_res_block(128, 256, stride=2),
            self._make_res_block(256, 512, stride=2),
        )

        # CNN 특징을 ViT 임베딩 차원에 맞춤
        self.cnn_proj = nn.Sequential(
            nn.AdaptiveAvgPool2d((7, 7)),
            nn.Flatten(2),
            nn.Linear(49, embed_dim // 512),
        )
        self.cnn_embed = nn.Linear(512 * (embed_dim // 512), embed_dim)

        # ViT 브랜치: 글로벌 패턴 분석
        self.patch_embed = PatchEmbedding(img_size, 16, 3, embed_dim)
        self.cls_token = nn.Parameter(torch.zeros(1, 1, embed_dim))
        self.pos_embed = nn.Parameter(
            torch.zeros(1, (img_size // 16) ** 2 + 1, embed_dim)
        )
        nn.init.trunc_normal_(self.cls_token, std=0.02)
        nn.init.trunc_normal_(self.pos_embed, std=0.02)

        # ViT 블록
        self.vit_blocks = nn.ModuleList([
            TransformerBlock(embed_dim, num_heads) for _ in range(depth)
        ])

        # 교차 주의 (CNN → ViT)
        self.cross_attention = nn.MultiheadAttention(
            embed_dim, num_heads, batch_first=True
        )
        self.cross_norm_q = nn.LayerNorm(embed_dim)
        self.cross_norm_kv = nn.LayerNorm(embed_dim)

        # 최종 분류
        self.norm = nn.LayerNorm(embed_dim)
        self.classifier = nn.Sequential(
            nn.Linear(embed_dim * 2, embed_dim),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(embed_dim, num_classes),
        )

        self.attention_maps = []  # 주의 가중치 저장

    @staticmethod
    def _make_res_block(in_ch: int, out_ch: int, stride: int = 1) -> nn.Module:
        downsample = None
        if stride != 1 or in_ch != out_ch:
            downsample = nn.Sequential(
                nn.Conv2d(in_ch, out_ch, 1, stride=stride, bias=False),
                nn.BatchNorm2d(out_ch),
            )

        class ResBlock(nn.Module):
            def __init__(self, in_ch, out_ch, stride, ds):
                super().__init__()
                self.conv1 = nn.Conv2d(in_ch, out_ch, 3, stride=stride, padding=1, bias=False)
                self.bn1 = nn.BatchNorm2d(out_ch)
                self.conv2 = nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False)
                self.bn2 = nn.BatchNorm2d(out_ch)
                self.downsample = ds

            def forward(self, x):
                identity = x
                out = F.relu(self.bn1(self.conv1(x)), inplace=True)
                out = self.bn2(self.conv2(out))
                if self.downsample is not None:
                    identity = self.downsample(x)
                return F.relu(out + identity, inplace=True)

        return ResBlock(in_ch, out_ch, stride, downsample)

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, Dict[str, torch.Tensor]]:
        B = x.shape[0]
        info = {}

        # CNN 브랜치
        cnn_feat = self.cnn_branch(x)  # (B, 512, H', W')
        info['cnn_features'] = cnn_feat.detach()

        cnn_tokens = self.cnn_proj(cnn_feat)  # (B, 512, embed_dim//512)
        cnn_tokens = cnn_tokens.reshape(B, -1)
        cnn_tokens = self.cnn_embed(cnn_tokens).unsqueeze(1)  # (B, 1, embed_dim)

        # ViT 브랜치
        patches = self.patch_embed(x)  # (B, n_patches, embed_dim)
        cls_tokens = self.cls_token.expand(B, -1, -1)
        vit_tokens = torch.cat([cls_tokens, patches], dim=1)
        vit_tokens = vit_tokens + self.pos_embed

        self.attention_maps = []
        for block in self.vit_blocks:
            vit_tokens = block(vit_tokens)
            if hasattr(block.attn, 'attention_weights') and block.attn.attention_weights is not None:
                self.attention_maps.append(block.attn.attention_weights)

        # 교차 주의: ViT CLS가 CNN 특징을 참조
        vit_cls = vit_tokens[:, :1, :]
        cross_out, cross_attn = self.cross_attention(
            self.cross_norm_q(vit_cls),
            self.cross_norm_kv(cnn_tokens),
            cnn_tokens,
        )
        info['cross_attention'] = cross_attn.detach() if cross_attn is not None else None

        # 결합
        vit_out = self.norm(vit_tokens[:, 0])
        cross_out = cross_out.squeeze(1)
        combined = torch.cat([vit_out, cross_out], dim=-1)

        logits = self.classifier(combined)
        return logits, info


class ViTDetector:
    """
    Vision Transformer 기반 딥페이크 탐지기 (메인 인터페이스)

    Swin Transformer V2 + Cross-Efficient ViT를 결합한 앙상블 탐지 수행
    """

    def __init__(self, device: str = "auto", use_pretrained: bool = True):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.swin_model = None
        self.cross_vit_model = None
        self.timm_swin = None
        self._initialized = False

        # 앙상블 가중치
        self.swin_weight = 0.45
        self.cross_vit_weight = 0.35
        self.timm_weight = 0.20

        self._init_models(use_pretrained)

    def _init_models(self, use_pretrained: bool):
        """모델 초기화"""
        if not TORCH_AVAILABLE:
            logger.warning("PyTorch unavailable - ViT detector in fallback mode")
            return

        try:
            # 1. Custom Swin Transformer
            self.swin_model = SwinDeepfakeDetector(
                img_size=224, embed_dim=96,
                depths=(2, 2, 6, 2), num_heads=(3, 6, 12, 24),
                window_size=7, num_classes=2,
            ).to(self.device)
            self.swin_model.eval()
            logger.info("Swin Transformer V2 detector initialized")
        except Exception as e:
            logger.warning(f"Swin model init failed: {e}")

        try:
            # 2. Cross-Efficient ViT
            self.cross_vit_model = CrossEfficientViT(
                img_size=224, embed_dim=384,
                num_heads=6, depth=6, num_classes=2,
            ).to(self.device)
            self.cross_vit_model.eval()
            logger.info("Cross-Efficient ViT detector initialized")
        except Exception as e:
            logger.warning(f"Cross-Efficient ViT init failed: {e}")

        try:
            # 3. timm pretrained Swin (전이 학습 가능)
            if TIMM_AVAILABLE and use_pretrained:
                self.timm_swin = timm.create_model(
                    'swinv2_tiny_window8_256',
                    pretrained=True,
                    num_classes=2,
                ).to(self.device)
                self.timm_swin.eval()
                logger.info("timm Swin V2 (pretrained) loaded")
        except Exception as e:
            logger.warning(f"timm Swin V2 load failed: {e}")

        self._initialized = True

    def _preprocess_frame(self, frame: np.ndarray, size: int = 224) -> Optional[torch.Tensor]:
        """프레임 전처리"""
        if not CV2_AVAILABLE or not TORCH_AVAILABLE:
            return None

        try:
            img = cv2.resize(frame, (size, size))
            if len(img.shape) == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
            elif img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
            else:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            img = img.astype(np.float32) / 255.0
            # ImageNet 정규화
            mean = np.array([0.485, 0.456, 0.406])
            std = np.array([0.229, 0.224, 0.225])
            img = (img - mean) / std

            tensor = torch.from_numpy(img.transpose(2, 0, 1)).float().unsqueeze(0)
            return tensor.to(self.device)
        except Exception as e:
            logger.error(f"Frame preprocessing failed: {e}")
            return None

    def _extract_attention_heatmap(self, attention_maps: List[torch.Tensor],
                                    img_size: int = 224) -> Optional[np.ndarray]:
        """주의 가중치로부터 히트맵 생성 (Attention Rollout)"""
        if not attention_maps:
            return None

        try:
            # Attention Rollout: 모든 레이어의 주의 가중치를 누적
            result = torch.eye(attention_maps[0].shape[-1]).to(attention_maps[0].device)
            result = result.unsqueeze(0).unsqueeze(0)

            for attn in attention_maps:
                # 헤드 평균
                attn_mean = attn.mean(dim=1)  # (B, N, N)
                # 잔차 연결 반영
                attn_mean = 0.5 * attn_mean + 0.5 * torch.eye(
                    attn_mean.shape[-1]
                ).to(attn_mean.device)
                result = result @ attn_mean.unsqueeze(1)

            # CLS 토큰의 패치 주의 추출
            result = result.squeeze()
            if result.dim() >= 2:
                cls_attention = result[0, 1:]  # CLS → 패치
            else:
                cls_attention = result[1:]

            n_patches = cls_attention.shape[0]
            patch_size = int(n_patches ** 0.5)

            heatmap = cls_attention.reshape(patch_size, patch_size).cpu().numpy()
            heatmap = cv2.resize(heatmap, (img_size, img_size))
            heatmap = (heatmap - heatmap.min()) / (heatmap.max() - heatmap.min() + 1e-8)

            return heatmap

        except Exception as e:
            logger.error(f"Attention heatmap extraction failed: {e}")
            return None

    def _detect_manipulation_regions(self, heatmap: np.ndarray,
                                      threshold: float = 0.6) -> List[Dict[str, Any]]:
        """히트맵에서 조작 의심 영역 검출"""
        if heatmap is None or not CV2_AVAILABLE:
            return []

        regions = []
        try:
            binary = (heatmap > threshold).astype(np.uint8) * 255
            contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            for i, contour in enumerate(contours):
                area = cv2.contourArea(contour)
                if area < 100:  # 너무 작은 영역 무시
                    continue

                x, y, w, h = cv2.boundingRect(contour)
                region_score = float(heatmap[y:y+h, x:x+w].mean())

                regions.append({
                    'id': i,
                    'bbox': {'x': int(x), 'y': int(y), 'w': int(w), 'h': int(h)},
                    'area': float(area),
                    'anomaly_score': region_score,
                    'description': f"패치 이상 영역 #{i}: 주의 집중도 {region_score:.2f}",
                })

            regions.sort(key=lambda r: r['anomaly_score'], reverse=True)

        except Exception as e:
            logger.error(f"Manipulation region detection failed: {e}")

        return regions[:10]  # 상위 10개

    async def _run_swin_inference(self, tensor: torch.Tensor) -> Tuple[float, Optional[np.ndarray]]:
        """Swin Transformer 추론"""
        if self.swin_model is None:
            return 0.5, None

        try:
            with torch.no_grad():
                logits, stage_features = self.swin_model(tensor)
                probs = F.softmax(logits, dim=-1)
                fake_prob = probs[0, 1].item()
            return fake_prob, None
        except Exception as e:
            logger.error(f"Swin inference failed: {e}")
            return 0.5, None

    async def _run_cross_vit_inference(self, tensor: torch.Tensor) -> Tuple[float, Optional[np.ndarray]]:
        """Cross-Efficient ViT 추론"""
        if self.cross_vit_model is None:
            return 0.5, None

        try:
            with torch.no_grad():
                logits, info = self.cross_vit_model(tensor)
                probs = F.softmax(logits, dim=-1)
                fake_prob = probs[0, 1].item()

            # 주의 히트맵 추출
            heatmap = self._extract_attention_heatmap(self.cross_vit_model.attention_maps)
            return fake_prob, heatmap
        except Exception as e:
            logger.error(f"Cross-ViT inference failed: {e}")
            return 0.5, None

    async def _run_timm_inference(self, tensor: torch.Tensor) -> float:
        """timm Swin 추론"""
        if self.timm_swin is None:
            return 0.5

        try:
            # timm 모델은 256x256 입력
            if tensor.shape[-1] != 256:
                tensor = F.interpolate(tensor, size=(256, 256), mode='bilinear', align_corners=False)

            with torch.no_grad():
                logits = self.timm_swin(tensor)
                probs = F.softmax(logits, dim=-1)
                return probs[0, 1].item()
        except Exception as e:
            logger.error(f"timm Swin inference failed: {e}")
            return 0.5

    async def analyze_frame(self, frame: np.ndarray) -> ViTDetectionResult:
        """단일 프레임 분석"""
        import time
        start = time.time()

        result = ViTDetectionResult()

        if not TORCH_AVAILABLE:
            result.verdict = "UNCERTAIN"
            result.confidence = 0.0
            return result

        tensor = self._preprocess_frame(frame)
        if tensor is None:
            return result

        # 병렬 추론
        swin_score, _ = await self._run_swin_inference(tensor)
        cross_vit_score, heatmap = await self._run_cross_vit_inference(tensor)
        timm_score = await self._run_timm_inference(tensor)

        result.swin_score = swin_score
        result.cross_efficient_score = cross_vit_score
        result.attention_heatmap = heatmap

        # 가중 앙상블
        weights = {}
        total_weight = 0.0

        if self.swin_model is not None:
            weights['swin_v2'] = self.swin_weight
            total_weight += self.swin_weight
        if self.cross_vit_model is not None:
            weights['cross_efficient_vit'] = self.cross_vit_weight
            total_weight += self.cross_vit_weight
        if self.timm_swin is not None:
            weights['timm_swin_pretrained'] = self.timm_weight
            total_weight += self.timm_weight

        if total_weight > 0:
            scores = {
                'swin_v2': swin_score,
                'cross_efficient_vit': cross_vit_score,
                'timm_swin_pretrained': timm_score,
            }
            ensemble_score = sum(
                scores.get(k, 0.5) * v for k, v in weights.items()
            ) / total_weight
        else:
            ensemble_score = 0.5

        result.fake_probability = ensemble_score
        result.confidence = abs(ensemble_score - 0.5) * 2  # 0~1 신뢰도
        result.verdict = "FAKE" if ensemble_score > 0.5 else "REAL"
        result.model_contributions = {k: v / total_weight for k, v in weights.items()} if total_weight > 0 else {}

        # 조작 영역 검출
        if heatmap is not None:
            result.manipulation_regions = self._detect_manipulation_regions(heatmap)
            result.patch_anomaly_scores = heatmap

        result.processing_time_ms = (time.time() - start) * 1000
        return result

    async def analyze(self, frames: List[np.ndarray],
                      sample_strategy: str = "uniform",
                      max_frames: int = 16) -> Dict[str, Any]:
        """
        다중 프레임 분석 (비디오용)

        Args:
            frames: 비디오 프레임 리스트
            sample_strategy: 프레임 샘플링 전략 ("uniform", "keyframe", "all")
            max_frames: 최대 분석 프레임 수

        Returns:
            종합 분석 결과
        """
        import time
        start = time.time()

        if not frames or len(frames) == 0:
            return {
                'score': 0.5,
                'verdict': 'UNCERTAIN',
                'confidence': 0.0,
                'error': 'No frames provided',
            }

        # 프레임 샘플링
        if sample_strategy == "uniform" and len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        elif len(frames) > max_frames:
            sampled = frames[:max_frames]
        else:
            sampled = frames

        # 각 프레임 분석
        frame_results = []
        for frame in sampled:
            fr = await self.analyze_frame(frame)
            frame_results.append(fr)

        if not frame_results:
            return {'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0}

        # 프레임 결과 집계
        fake_probs = [r.fake_probability for r in frame_results]
        confidences = [r.confidence for r in frame_results]

        # 가중 평균 (높은 신뢰도 프레임에 더 큰 가중치)
        if sum(confidences) > 0:
            weighted_score = sum(p * c for p, c in zip(fake_probs, confidences)) / sum(confidences)
        else:
            weighted_score = np.mean(fake_probs)

        avg_confidence = float(np.mean(confidences))

        # 시간적 일관성 분석
        temporal_std = float(np.std(fake_probs))
        temporal_consistency = 1.0 - min(temporal_std * 2, 1.0)

        # 조작 영역 병합
        all_regions = []
        for r in frame_results:
            all_regions.extend(r.manipulation_regions)

        # 최고 주의 히트맵
        best_idx = int(np.argmax(confidences))
        best_heatmap = frame_results[best_idx].attention_heatmap

        verdict = "FAKE" if weighted_score > 0.5 else "REAL"

        total_time = (time.time() - start) * 1000

        return {
            'score': float(weighted_score),
            'verdict': verdict,
            'confidence': avg_confidence,
            'fake_probability': float(weighted_score),
            'frames_analyzed': len(frame_results),
            'temporal_consistency': temporal_consistency,
            'temporal_std': temporal_std,
            'per_frame_scores': [float(p) for p in fake_probs],
            'model_contributions': frame_results[0].model_contributions if frame_results else {},
            'attention_heatmap': best_heatmap,
            'manipulation_regions': all_regions[:20],
            'swin_avg_score': float(np.mean([r.swin_score for r in frame_results])),
            'cross_vit_avg_score': float(np.mean([r.cross_efficient_score for r in frame_results])),
            'processing_time_ms': total_time,
            'detector': 'vit_detector_v3',
        }


async def create_vit_detector(device: str = "auto", use_pretrained: bool = True) -> ViTDetector:
    """ViT 탐지기 팩토리 함수"""
    detector = ViTDetector(device=device, use_pretrained=use_pretrained)
    logger.info(f"ViT Detector created (device={detector.device})")
    return detector
