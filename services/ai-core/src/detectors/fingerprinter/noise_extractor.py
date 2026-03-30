"""
Module #39 — NoisePrint Extractor (§3.3)

DnCNN 기반 노이즈 잔차 추출기. 씬 콘텐츠를 억제하고
생성 모델의 아티팩트 패턴을 강화한다.
참조: Marra 2019, Noiseprint IEEE 8713484

필수 제약(§10): DnCNN 가중치 미존재 시 scipy gaussian_filter 폴백으로 무중단 동작.
"""

import hashlib
import numpy as np
from typing import List
from loguru import logger

try:
    from scipy.ndimage import gaussian_filter
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False

try:
    import torch
    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False


class NoisePrintExtractor:
    """DnCNN 디노이즈 잔차로 모델 핑거프린트를 추출한다."""

    def __init__(self, weights_path: str = "weights/dncnn_noiseprint.pth",
                 device: str = "cpu"):
        self.device = device
        self.model = self._load_dncnn(weights_path)
        self._use_fallback = self.model is None

        if self._use_fallback:
            logger.info("NoisePrintExtractor: DnCNN 가중치 없음 — scipy gaussian_filter 폴백 사용")

    def extract(self, frames: List[np.ndarray]) -> np.ndarray:
        """프레임 리스트에서 평균 노이즈 잔차를 추출한다."""
        if not frames:
            return np.zeros((64, 64, 3), dtype=np.float32)

        residuals = []
        for frame in frames:
            denoised = self._denoise(frame)
            residual = frame.astype(np.float32) - denoised.astype(np.float32)
            residuals.append(residual)

        return np.mean(residuals, axis=0)

    def compute_hash(self, residual: np.ndarray) -> str:
        """재현성 검증을 위한 잔차 해시 (perceptual hash)."""
        # 간이 pHash: 다운스케일 → DCT → 상위 비트
        small = np.mean(residual, axis=2) if residual.ndim == 3 else residual
        h, w = small.shape
        if h > 32 or w > 32:
            # 블록 평균으로 32x32 다운스케일
            bh, bw = max(1, h // 32), max(1, w // 32)
            small = small[:bh * 32, :bw * 32].reshape(32, bh, 32, bw).mean(axis=(1, 3))
        binary = (small > np.median(small)).astype(np.uint8).flatten()
        return hashlib.sha256(binary.tobytes()).hexdigest()[:32]

    def _load_dncnn(self, path: str):
        """PyTorch DnCNN 모델 로드 — 실패 시 None 반환."""
        if not _HAS_TORCH:
            return None
        try:
            from pathlib import Path
            if not Path(path).exists():
                return None
            model = torch.load(path, map_location=self.device, weights_only=False)
            model.eval()
            return model
        except Exception as e:
            logger.debug(f"DnCNN load failed: {e}")
            return None

    def _denoise(self, frame: np.ndarray) -> np.ndarray:
        """프레임 디노이즈 — DnCNN 또는 gaussian_filter 폴백."""
        if self._use_fallback:
            if _HAS_SCIPY:
                return gaussian_filter(frame.astype(np.float32), sigma=1.5).astype(np.float32)
            # scipy도 없으면 단순 블러
            kernel = np.ones((3, 3)) / 9.0
            channels = []
            for c in range(frame.shape[2] if frame.ndim == 3 else 1):
                ch = frame[:, :, c] if frame.ndim == 3 else frame
                from numpy.lib.stride_tricks import sliding_window_view
                padded = np.pad(ch.astype(np.float32), 1, mode='edge')
                windows = sliding_window_view(padded, (3, 3))
                channels.append(np.mean(windows * kernel, axis=(2, 3)))
            return np.stack(channels, axis=-1) if frame.ndim == 3 else channels[0]

        # DnCNN 추론
        try:
            import torch
            with torch.no_grad():
                tensor = torch.from_numpy(frame.astype(np.float32) / 255.0)
                tensor = tensor.permute(2, 0, 1).unsqueeze(0).to(self.device)
                denoised = self.model(tensor)
                return (denoised.squeeze(0).permute(1, 2, 0).cpu().numpy() * 255).astype(np.float32)
        except Exception:
            return gaussian_filter(frame.astype(np.float32), sigma=1.5).astype(np.float32)
