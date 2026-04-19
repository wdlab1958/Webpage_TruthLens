"""
Module #39 — SRM (Spatial Rich Model) Noise Extractor

Fridrich & Kodovsky, "Rich Models for Steganalysis of Digital Images," 2012.

30개 고정 high-pass 필터 커널로 이미지의 스테가노그래피/조작 잔차를 추출한다.
학습이 전혀 필요 없으며, DnCNN이 놓치는 압축 후 생존 패턴을 보완한다.

- MISLnet, ManTraNet 등 주요 포렌식 모델이 SRM을 전처리로 채택
- 각 커널은 5x5 고정 가중치, 출력을 TLU(Truncated Linear Unit)로 클램핑
- VRAM 사용: 0 (CPU 전용, Conv2d 고정 파라미터)
"""

import numpy as np
from typing import List
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False


# ============================================================
# 30 SRM Filter Kernels (5x5)
# ============================================================
# 6 categories × 5 kernels each = 30 total
# Reference: Table 1 in Fridrich & Kodovsky 2012

def _build_srm_kernels():
    """Build 30 SRM 5x5 filter kernels as numpy array (30, 5, 5)."""
    kernels = []

    # --- Category 1: 1st-order edge residuals (6 kernels) ---
    # Horizontal
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 1], k[2, 2] = -1, 1
    kernels.append(k)
    # Vertical
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 2], k[2, 2] = -1, 1
    kernels.append(k)
    # Diagonal
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 1], k[2, 2] = -1, 1
    kernels.append(k)
    # Anti-diagonal
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 3], k[2, 2] = -1, 1
    kernels.append(k)
    # 3x3 edge horizontal
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 1], k[2, 2], k[2, 3] = 1, -2, 1
    kernels.append(k)
    # 3x3 edge vertical
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 2], k[2, 2], k[3, 2] = 1, -2, 1
    kernels.append(k)

    # --- Category 2: 2nd-order residuals (6 kernels) ---
    # Laplacian-like
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 2], k[2, 1], k[2, 2], k[2, 3], k[3, 2] = -1, -1, 4, -1, -1
    kernels.append(k / 4.0)
    # Cross Laplacian
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 1], k[1, 3], k[2, 2], k[3, 1], k[3, 3] = -1, -1, 4, -1, -1
    kernels.append(k / 4.0)
    # Horizontal 2nd derivative
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 0], k[2, 1], k[2, 2], k[2, 3], k[2, 4] = -1, 2, -2, 2, -1
    kernels.append(k / 2.0)
    # Vertical 2nd derivative
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 2], k[1, 2], k[2, 2], k[3, 2], k[4, 2] = -1, 2, -2, 2, -1
    kernels.append(k / 2.0)
    # Square 3x3
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 1:4] = [-1, 2, -1]
    k[2, 1:4] = [2, -4, 2]
    k[3, 1:4] = [-1, 2, -1]
    kernels.append(k / 4.0)
    # KB5x5 (Zhang et al. constrained)
    k = np.array([
        [-1, 2, -2, 2, -1],
        [2, -6, 8, -6, 2],
        [-2, 8, -12, 8, -2],
        [2, -6, 8, -6, 2],
        [-1, 2, -2, 2, -1]
    ], dtype=np.float32) / 12.0
    kernels.append(k)

    # --- Category 3: 3rd-order residuals (6 kernels) ---
    # SPAM-like horizontal
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 0], k[2, 1], k[2, 2], k[2, 3] = -1, 3, -3, 1
    kernels.append(k)
    # SPAM-like vertical
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 2], k[1, 2], k[2, 2], k[3, 2] = -1, 3, -3, 1
    kernels.append(k)
    # Diagonal 3rd order
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 0], k[1, 1], k[2, 2], k[3, 3] = -1, 3, -3, 1
    kernels.append(k)
    # Anti-diagonal 3rd order
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 4], k[1, 3], k[2, 2], k[3, 1] = -1, 3, -3, 1
    kernels.append(k)
    # Mixed horizontal
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 1:4] = [1, -2, 1]
    k[2, 1:4] = [-2, 4, -2]
    k[3, 1:4] = [1, -2, 1]
    kernels.append(k / 4.0)
    # 5x5 star
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 2], k[2, 0], k[2, 2], k[2, 4], k[4, 2] = 1, 1, -4, 1, 1
    kernels.append(k / 4.0)

    # --- Category 4: MINMAX residuals (6 kernels) ---
    # Horizontal min-max
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 1:4] = [1, -1, 0]
    kernels.append(k)
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 1:4] = [0, -1, 1]
    kernels.append(k)
    # Vertical min-max
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 2], k[2, 2] = 1, -1
    kernels.append(k)
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 2], k[3, 2] = -1, 1
    kernels.append(k)
    # Cross min-max
    k = np.zeros((5, 5), dtype=np.float32)
    k[1, 1], k[2, 2] = 1, -1
    kernels.append(k)
    k = np.zeros((5, 5), dtype=np.float32)
    k[2, 2], k[3, 3] = -1, 1
    kernels.append(k)

    # --- Category 5: SQUARE residuals (6 kernels) ---
    # 5x5 averaging residual
    k = np.ones((5, 5), dtype=np.float32) / -24.0
    k[2, 2] = 1.0
    kernels.append(k)
    # 3x3 averaging residual
    k = np.zeros((5, 5), dtype=np.float32)
    k[1:4, 1:4] = -1.0 / 8.0
    k[2, 2] = 1.0
    kernels.append(k)
    # Plus sign
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 2], k[1, 2], k[2, :], k[3, 2], k[4, 2] = -1/8, -1/8, [-1/8, -1/8, 1, -1/8, -1/8], -1/8, -1/8
    kernels.append(k)
    # X pattern
    k = np.zeros((5, 5), dtype=np.float32)
    for i in range(5):
        k[i, i] = -1/8 if i != 2 else 1.0
        k[i, 4-i] = -1/8 if i != 2 else 1.0
    k[2, 2] = 1.0
    kernels.append(k)
    # Diamond
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 2] = -1/8; k[1, 1] = -1/8; k[1, 3] = -1/8
    k[2, 0] = -1/8; k[2, 2] = 1; k[2, 4] = -1/8
    k[3, 1] = -1/8; k[3, 3] = -1/8; k[4, 2] = -1/8
    kernels.append(k)
    # Ring
    k = np.zeros((5, 5), dtype=np.float32)
    k[0, 1:4] = -1/12; k[1, 0] = -1/12; k[1, 4] = -1/12
    k[2, 0] = -1/12; k[2, 2] = 1; k[2, 4] = -1/12
    k[3, 0] = -1/12; k[3, 4] = -1/12; k[4, 1:4] = -1/12
    kernels.append(k)

    return np.array(kernels[:30], dtype=np.float32)  # Ensure exactly 30


SRM_KERNELS = _build_srm_kernels()


class SRMExtractor:
    """SRM 고정 필터 기반 노이즈 잔차 추출기.

    30개 고정 5x5 커널 → 30채널 잔차 맵 → TLU 클램핑.
    학습 파라미터 0개, CPU 전용.
    """

    def __init__(self, trunc_value: float = 3.0):
        self.trunc_value = trunc_value
        self._torch_mode = _HAS_TORCH
        if self._torch_mode:
            self._build_torch_conv()
        logger.info(f"SRMExtractor: {len(SRM_KERNELS)} kernels, "
                    f"mode={'torch' if self._torch_mode else 'numpy'}")

    def _build_torch_conv(self):
        """PyTorch Conv2d with fixed SRM weights."""
        n_kernels = len(SRM_KERNELS)
        self.conv = nn.Conv2d(3, n_kernels * 3, kernel_size=5, padding=2,
                              bias=False, groups=3)
        # Repeat each kernel for 3 channels (grouped conv)
        weight = np.zeros((n_kernels * 3, 1, 5, 5), dtype=np.float32)
        for ch in range(3):
            for i, k in enumerate(SRM_KERNELS):
                weight[ch * n_kernels + i, 0] = k
        self.conv.weight = nn.Parameter(torch.from_numpy(weight), requires_grad=False)

    def extract(self, frames: List[np.ndarray]) -> np.ndarray:
        """프레임 리스트에서 SRM 잔차 추출 (평균).

        Returns:
            np.ndarray: shape (H, W, 30) — 30채널 SRM 잔차 맵
        """
        if not frames:
            return np.zeros((64, 64, 30), dtype=np.float32)

        residuals = []
        for frame in frames:
            res = self._extract_single(frame)
            residuals.append(res)

        return np.mean(residuals, axis=0)

    def _extract_single(self, frame: np.ndarray) -> np.ndarray:
        """단일 프레임에서 SRM 30채널 잔차 추출."""
        if self._torch_mode:
            return self._extract_torch(frame)
        return self._extract_numpy(frame)

    def _extract_torch(self, frame: np.ndarray) -> np.ndarray:
        """PyTorch grouped conv → TLU 클램핑."""
        # Resize for consistency
        h, w = frame.shape[:2]
        if max(h, w) > 512:
            import cv2
            scale = 512 / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

        img = frame.astype(np.float32) / 255.0
        tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0)

        with torch.no_grad():
            out = self.conv(tensor)  # (1, 90, H, W) — 30 kernels × 3 channels
            # Average across RGB channels → (1, 30, H, W)
            n_k = len(SRM_KERNELS)
            out = out.reshape(1, 3, n_k, out.shape[2], out.shape[3]).mean(dim=1)
            # TLU (Truncated Linear Unit)
            out = torch.clamp(out, -self.trunc_value, self.trunc_value)

        # (30, H, W) → (H, W, 30)
        return out.squeeze(0).permute(1, 2, 0).numpy()

    def _extract_numpy(self, frame: np.ndarray) -> np.ndarray:
        """NumPy 폴백 — scipy convolve2d."""
        from scipy.signal import convolve2d

        h, w = frame.shape[:2]
        if max(h, w) > 512:
            import cv2
            scale = 512 / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

        gray = np.mean(frame.astype(np.float32) / 255.0, axis=2)
        channels = []
        for k in SRM_KERNELS:
            res = convolve2d(gray, k, mode='same', boundary='symm')
            res = np.clip(res, -self.trunc_value, self.trunc_value)
            channels.append(res)

        return np.stack(channels, axis=-1)
