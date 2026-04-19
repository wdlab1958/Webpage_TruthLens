"""
Module #39 — NoisePrint Extractor (§3.3)

v4.4.2 Phase 2: 3-stream 앙상블 노이즈 추출기

Stream A: DnCNN (cszn/KAIR) — 일반 Gaussian-like 잔차, GAN 지문 감지
Stream B: SRM 30-kernel — 압축 후 생존 고주파 패턴 (고정 필터, 학습 불필요)
Stream C: Edge/Gradient — 구조적 경계 잔차 (DIRE 대체, 추가 모델 불필요)

3 스트림의 통계를 concat하여 causal fingerprint의 변별력을 향상시킨다.
VRAM 사용: 0 (모두 CPU 전용)
"""

import hashlib
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional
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

_WEIGHTS_DIR = Path(__file__).resolve().parents[2] / "models" / "weights"
_DNCNN_WEIGHTS = _WEIGHTS_DIR / "dncnn_color_blind.pth"


class NoisePrintExtractor:
    """3-stream 앙상블 노이즈 잔차 추출기.

    Stream A: DnCNN residual (model fingerprint 핵심)
    Stream B: SRM 30-kernel (압축 강건성)
    Stream C: Edge gradient residual (구조 경계 패턴)
    """

    def __init__(self, weights_path: str = None, device: str = "cpu"):
        self.device = device
        weights = Path(weights_path) if weights_path else _DNCNN_WEIGHTS

        # Stream A: DnCNN
        self.dncnn = self._load_dncnn(weights)
        self._has_dncnn = self.dncnn is not None

        # Stream B: SRM
        self.srm = None
        try:
            from detectors.fingerprinter.srm_extractor import SRMExtractor
            self.srm = SRMExtractor()
            self._has_srm = True
        except Exception as e:
            self._has_srm = False
            logger.debug(f"SRM load failed: {e}")

        # Stream C: Edge/Gradient (always available — numpy only)
        self._has_edge = True

        self._use_fallback = not self._has_dncnn

        streams = []
        if self._has_dncnn: streams.append("DnCNN")
        if self._has_srm: streams.append("SRM-30")
        if self._has_edge: streams.append("Edge")

        if not streams:
            logger.info("NoisePrintExtractor: no streams — gaussian_filter fallback")
        else:
            logger.info(f"NoisePrintExtractor: {len(streams)}-stream ensemble [{', '.join(streams)}]")

    def extract(self, frames: List[np.ndarray]) -> np.ndarray:
        """프레임 리스트에서 앙상블 노이즈 잔차를 추출한다.

        Returns:
            np.ndarray: 다중 스트림 잔차 (shape varies by stream availability)
        """
        if not frames:
            return np.zeros((64, 64, 3), dtype=np.float32)

        # Collect per-frame residuals from each stream
        dncnn_residuals = []
        srm_residuals = []
        edge_residuals = []

        for frame in frames:
            # Stream A: DnCNN
            if self._has_dncnn:
                dncnn_res = self._extract_dncnn(frame)
                dncnn_residuals.append(dncnn_res)

            # Stream B: SRM
            if self._has_srm:
                srm_res = self.srm._extract_single(frame)
                srm_residuals.append(srm_res)

            # Stream C: Edge gradient
            if self._has_edge:
                edge_res = self._extract_edge(frame)
                edge_residuals.append(edge_res)

        # Average across frames per stream
        result_channels = []

        if dncnn_residuals:
            dncnn_avg = np.mean(dncnn_residuals, axis=0)  # (H, W, 3)
            result_channels.append(dncnn_avg)

        if srm_residuals:
            srm_avg = np.mean(srm_residuals, axis=0)  # (H, W, 30)
            # Reduce SRM 30 channels to 3 via PCA-like compression
            srm_compressed = self._compress_srm(srm_avg)  # (H, W, 3)
            result_channels.append(srm_compressed)

        if edge_residuals:
            edge_avg = np.mean(edge_residuals, axis=0)  # (H, W, 3)
            result_channels.append(edge_avg)

        if not result_channels:
            return self._fallback_extract(frames)

        # Resize all channels to match the first stream's shape
        target_h, target_w = result_channels[0].shape[:2]
        aligned = []
        for ch in result_channels:
            if ch.shape[:2] != (target_h, target_w):
                import cv2
                ch = cv2.resize(ch, (target_w, target_h))
                if ch.ndim == 2:
                    ch = ch[:, :, np.newaxis].repeat(3, axis=2)
            aligned.append(ch)

        combined = np.mean(aligned, axis=0)
        return combined

    def extract_multi_stream(self, frames: List[np.ndarray]) -> Dict[str, np.ndarray]:
        """각 스트림별 잔차를 개별 반환 (디버깅/분석용).

        Returns:
            Dict with keys 'dncnn', 'srm', 'edge' → np.ndarray
        """
        result = {}
        if self._has_dncnn:
            residuals = [self._extract_dncnn(f) for f in frames]
            result['dncnn'] = np.mean(residuals, axis=0)
        if self._has_srm:
            residuals = [self.srm._extract_single(f) for f in frames]
            result['srm'] = np.mean(residuals, axis=0)
        if self._has_edge:
            residuals = [self._extract_edge(f) for f in frames]
            result['edge'] = np.mean(residuals, axis=0)
        return result

    def compute_hash(self, residual: np.ndarray) -> str:
        """재현성 검증을 위한 잔차 해시."""
        small = np.mean(residual, axis=2) if residual.ndim == 3 else residual
        h, w = small.shape
        if h > 32 or w > 32:
            bh, bw = max(1, h // 32), max(1, w // 32)
            small = small[:bh * 32, :bw * 32].reshape(32, bh, 32, bw).mean(axis=(1, 3))
        binary = (small > np.median(small)).astype(np.uint8).flatten()
        return hashlib.sha256(binary.tobytes()).hexdigest()[:32]

    # ── Stream A: DnCNN ──────────────────────────────────────

    def _load_dncnn(self, weights_path: Path):
        if not _HAS_TORCH:
            return None
        if not weights_path.exists():
            return None
        try:
            from models.network_dncnn import DnCNN
            model = DnCNN(in_nc=3, out_nc=3, nc=64, nb=20)
            state_dict = torch.load(str(weights_path), map_location=self.device,
                                     weights_only=True)
            model.load_state_dict(state_dict, strict=True)
            model.eval()
            for p in model.parameters():
                p.requires_grad = False
            params = sum(p.numel() for p in model.parameters())
            logger.info(f"DnCNN loaded: {params:,} params, device={self.device}")
            return model
        except Exception as e:
            logger.warning(f"DnCNN load failed: {e}")
            return None

    def _extract_dncnn(self, frame: np.ndarray) -> np.ndarray:
        """DnCNN residual extraction."""
        try:
            h, w = frame.shape[:2]
            if max(h, w) > 512:
                import cv2
                scale = 512 / max(h, w)
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

            img = frame.astype(np.float32) / 255.0
            tensor = torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0)
            with torch.no_grad():
                noise = self.dncnn(tensor)
            result = noise.squeeze(0).permute(1, 2, 0).numpy()

            if result.shape[:2] != (h, w):
                import cv2
                result = cv2.resize(result, (w, h))
            return result
        except Exception:
            return self._fallback_residual(frame)

    # ── Stream C: Edge/Gradient ──────────────────────────────

    def _extract_edge(self, frame: np.ndarray) -> np.ndarray:
        """Edge gradient residual — Sobel + Laplacian 기반 구조 경계 패턴.

        DIRE(Diffusion Reconstruction Error) 대체:
        원본 - 재구성의 경계 차이로 모델별 디코더 아티팩트를 포착.
        """
        h, w = frame.shape[:2]
        if max(h, w) > 512:
            import cv2
            scale = 512 / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

        img = frame.astype(np.float32) / 255.0

        # Sobel X
        sobel_x = np.zeros_like(img)
        for c in range(3):
            padded = np.pad(img[:, :, c], 1, mode='edge')
            sx = (padded[1:-1, 2:] - padded[1:-1, :-2]) / 2.0
            sobel_x[:, :, c] = sx

        # Sobel Y
        sobel_y = np.zeros_like(img)
        for c in range(3):
            padded = np.pad(img[:, :, c], 1, mode='edge')
            sy = (padded[2:, 1:-1] - padded[:-2, 1:-1]) / 2.0
            sobel_y[:, :, c] = sy

        # Gradient magnitude
        grad_mag = np.sqrt(sobel_x ** 2 + sobel_y ** 2)

        # Edge residual: 원본 - smoothed gradient (모델별 경계 처리 차이)
        if _HAS_SCIPY:
            smooth_grad = gaussian_filter(grad_mag, sigma=2.0)
        else:
            smooth_grad = grad_mag  # no smoothing fallback
        edge_residual = grad_mag - smooth_grad

        oh, ow = frame.shape[:2]
        if edge_residual.shape[:2] != (oh, ow):
            import cv2
            edge_residual = cv2.resize(edge_residual, (ow, oh))

        return edge_residual

    # ── SRM Compression ──────────────────────────────────────

    @staticmethod
    def _compress_srm(srm_30ch: np.ndarray) -> np.ndarray:
        """SRM 30채널 → 3채널 압축.

        6 카테고리 × 5 커널 → 카테고리별 평균 → 6채널 → 상위 3 PCA축.
        간이 구현: 6카테고리를 3쌍으로 묶어 평균.
        """
        h, w, c = srm_30ch.shape
        if c < 30:
            # pad if fewer channels
            pad = np.zeros((h, w, 30 - c), dtype=np.float32)
            srm_30ch = np.concatenate([srm_30ch, pad], axis=2)

        # 30 channels → 6 category means (5 kernels each)
        cat_means = []
        for i in range(0, 30, 5):
            cat_means.append(np.mean(srm_30ch[:, :, i:i+5], axis=2))

        # 6 categories → 3 channels (pair-wise average)
        ch1 = (cat_means[0] + cat_means[1]) / 2.0  # 1st+2nd order
        ch2 = (cat_means[2] + cat_means[3]) / 2.0  # 3rd order + MINMAX
        ch3 = (cat_means[4] + cat_means[5]) / 2.0  # SQUARE

        return np.stack([ch1, ch2, ch3], axis=2)

    # ── Fallback ─────────────────────────────────────────────

    def _fallback_extract(self, frames: List[np.ndarray]) -> np.ndarray:
        residuals = [self._fallback_residual(f) for f in frames]
        return np.mean(residuals, axis=0)

    def _fallback_residual(self, frame: np.ndarray) -> np.ndarray:
        if _HAS_SCIPY:
            denoised = gaussian_filter(frame.astype(np.float32), sigma=1.5)
            return (frame.astype(np.float32) - denoised) / 255.0
        return np.zeros_like(frame, dtype=np.float32)
