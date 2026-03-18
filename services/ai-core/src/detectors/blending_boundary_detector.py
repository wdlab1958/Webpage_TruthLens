"""
blending_boundary_detector.py - 블렌딩 경계 분석기

Phase 1-B: SBI (Self-Blended Images) + LAA-Net 기반 블렌딩 경계 탐지
- CVPR 2022 Oral — SBI 자동 학습 데이터 생성
- LAA-Net: 로컬 적대적 주의 네트워크
- Poisson 블렌딩 감지
- 색상/조명 불일치 맵 생성

대응 생성 도구: Face Swap 전반 (DeepFaceLab, FaceSwap, Ghost, InsightFace 등 8종)
"""

import asyncio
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
    from scipy import ndimage, signal
    from scipy.stats import entropy
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False


@dataclass
class BlendingBoundaryResult:
    """블렌딩 경계 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    boundary_score: float = 0.0
    sbi_score: float = 0.0
    laa_score: float = 0.0
    poisson_score: float = 0.0
    color_inconsistency_score: float = 0.0
    lighting_inconsistency_score: float = 0.0
    boundary_mask: Optional[np.ndarray] = None
    color_map: Optional[np.ndarray] = None
    lighting_map: Optional[np.ndarray] = None
    detected_boundaries: List[Dict[str, Any]] = field(default_factory=list)
    processing_time_ms: float = 0.0


class SBIGenerator:
    """
    Self-Blended Images (SBI) 생성기

    CVPR 2022: 학습 시 자체 블렌딩된 이미지를 자동 생성하여
    실제 Face Swap 없이도 블렌딩 아티팩트 탐지 학습 가능
    """

    def __init__(self):
        self.blend_methods = ['alpha', 'poisson', 'feather', 'gaussian']

    def generate_sbi(self, image: np.ndarray,
                     mask: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
        """
        자체 블렌딩 이미지 생성 (학습 데이터용)

        Args:
            image: 원본 이미지 (H, W, C)
            mask: 블렌딩 마스크 (없으면 자동 생성)

        Returns:
            (블렌딩 이미지, 블렌딩 마스크)
        """
        if not CV2_AVAILABLE:
            return image, np.zeros(image.shape[:2], dtype=np.uint8)

        h, w = image.shape[:2]

        # 랜덤 마스크 생성 (얼굴 영역 시뮬레이션)
        if mask is None:
            mask = self._generate_random_face_mask(h, w)

        # 소스 이미지 변형 (색상/기하학적)
        transformed = self._random_transform(image)

        # 블렌딩
        method = np.random.choice(self.blend_methods)
        blended = self._blend(image, transformed, mask, method)

        return blended, mask

    def _generate_random_face_mask(self, h: int, w: int) -> np.ndarray:
        """랜덤 얼굴 영역 마스크 생성"""
        mask = np.zeros((h, w), dtype=np.float32)

        # 타원형 마스크 (얼굴 근사)
        center_x = w // 2 + np.random.randint(-w // 8, w // 8)
        center_y = h // 2 + np.random.randint(-h // 8, h // 8)
        axis_x = np.random.randint(w // 6, w // 3)
        axis_y = np.random.randint(h // 5, h // 3)

        cv2.ellipse(mask, (center_x, center_y), (axis_x, axis_y),
                     0, 0, 360, 1.0, -1)

        # 소프트 마스크 (경계 부드럽게)
        kernel_size = max(3, min(h, w) // 20)
        if kernel_size % 2 == 0:
            kernel_size += 1
        mask = cv2.GaussianBlur(mask, (kernel_size, kernel_size), 0)

        return mask

    def _random_transform(self, image: np.ndarray) -> np.ndarray:
        """이미지 랜덤 변형"""
        result = image.copy()

        # 색상 변형
        if np.random.random() > 0.3:
            hsv = cv2.cvtColor(result, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[:, :, 0] = (hsv[:, :, 0] + np.random.randint(-10, 10)) % 180
            hsv[:, :, 1] = np.clip(hsv[:, :, 1] * np.random.uniform(0.8, 1.2), 0, 255)
            hsv[:, :, 2] = np.clip(hsv[:, :, 2] * np.random.uniform(0.8, 1.2), 0, 255)
            result = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

        # 기하학적 변형 (미세 어파인)
        if np.random.random() > 0.5:
            h, w = result.shape[:2]
            angle = np.random.uniform(-5, 5)
            scale = np.random.uniform(0.95, 1.05)
            M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
            result = cv2.warpAffine(result, M, (w, h), borderMode=cv2.BORDER_REFLECT)

        return result

    def _blend(self, bg: np.ndarray, fg: np.ndarray,
               mask: np.ndarray, method: str) -> np.ndarray:
        """다양한 블렌딩 방법"""
        mask_3ch = np.stack([mask] * 3, axis=-1) if mask.ndim == 2 else mask

        if method == 'alpha':
            result = bg.astype(np.float32) * (1 - mask_3ch) + fg.astype(np.float32) * mask_3ch
            return result.astype(np.uint8)
        elif method == 'gaussian':
            kernel = max(3, int(min(bg.shape[:2]) * 0.05))
            if kernel % 2 == 0:
                kernel += 1
            smooth_mask = cv2.GaussianBlur(mask, (kernel, kernel), 0)
            smooth_3ch = np.stack([smooth_mask] * 3, axis=-1)
            result = bg.astype(np.float32) * (1 - smooth_3ch) + fg.astype(np.float32) * smooth_3ch
            return result.astype(np.uint8)
        elif method == 'feather':
            # 페더링 블렌딩
            eroded = cv2.erode(mask, np.ones((5, 5)), iterations=2)
            feather = cv2.GaussianBlur(eroded, (21, 21), 0)
            feather_3ch = np.stack([feather] * 3, axis=-1)
            result = bg.astype(np.float32) * (1 - feather_3ch) + fg.astype(np.float32) * feather_3ch
            return result.astype(np.uint8)
        else:
            # Poisson-like approximation
            result = bg.astype(np.float32) * (1 - mask_3ch) + fg.astype(np.float32) * mask_3ch
            return result.astype(np.uint8)


class LAANetBlock(nn.Module):
    """
    LAA-Net (Local Adversarial Attention) 블록

    로컬 영역의 적대적 주의를 통해 블렌딩 경계를 정밀하게 탐지
    """

    def __init__(self, in_channels: int, out_channels: int):
        super().__init__()

        self.conv1 = nn.Conv2d(in_channels, out_channels, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(out_channels)
        self.conv2 = nn.Conv2d(out_channels, out_channels, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(out_channels)

        # 로컬 주의 모듈
        self.local_attention = nn.Sequential(
            nn.Conv2d(out_channels, out_channels // 4, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_channels // 4, 1, 1),
            nn.Sigmoid(),
        )

        # 채널 주의
        self.channel_attention = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(out_channels, out_channels // 4),
            nn.ReLU(inplace=True),
            nn.Linear(out_channels // 4, out_channels),
            nn.Sigmoid(),
        )

        if in_channels != out_channels:
            self.shortcut = nn.Conv2d(in_channels, out_channels, 1)
        else:
            self.shortcut = nn.Identity()

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        identity = self.shortcut(x)

        out = F.relu(self.bn1(self.conv1(x)), inplace=True)
        out = self.bn2(self.conv2(out))

        # 로컬 주의 마스크
        local_attn = self.local_attention(out)  # (B, 1, H, W)

        # 채널 주의
        channel_attn = self.channel_attention(out)  # (B, C)
        channel_attn = channel_attn.unsqueeze(-1).unsqueeze(-1)

        # 결합
        out = out * local_attn * channel_attn

        return F.relu(out + identity, inplace=True), local_attn


class BlendingBoundaryNetwork(nn.Module):
    """
    블렌딩 경계 탐지 네트워크

    SBI 학습 전략 + LAA-Net 주의 메커니즘 결합
    """

    def __init__(self, num_classes: int = 2):
        super().__init__()

        # 다중 스케일 특징 추출
        self.stage1 = LAANetBlock(3, 64)
        self.pool1 = nn.MaxPool2d(2)

        self.stage2 = LAANetBlock(64, 128)
        self.pool2 = nn.MaxPool2d(2)

        self.stage3 = LAANetBlock(128, 256)
        self.pool3 = nn.MaxPool2d(2)

        self.stage4 = LAANetBlock(256, 512)
        self.pool4 = nn.AdaptiveAvgPool2d((7, 7))

        # 경계 세그멘테이션 헤드
        self.boundary_head = nn.Sequential(
            nn.Conv2d(512, 256, 3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(256, 64, 3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 1, 1),
            nn.Sigmoid(),
        )

        # 분류 헤드
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(512 * 7 * 7, 1024),
            nn.ReLU(inplace=True),
            nn.Dropout(0.3),
            nn.Linear(1024, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.2),
            nn.Linear(256, num_classes),
        )

        self.attention_maps = []

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, List[torch.Tensor]]:
        self.attention_maps = []

        x, attn1 = self.stage1(x)
        self.attention_maps.append(attn1)
        x = self.pool1(x)

        x, attn2 = self.stage2(x)
        self.attention_maps.append(attn2)
        x = self.pool2(x)

        x, attn3 = self.stage3(x)
        self.attention_maps.append(attn3)
        x = self.pool3(x)

        x, attn4 = self.stage4(x)
        self.attention_maps.append(attn4)

        # 경계 세그멘테이션
        boundary_map = self.boundary_head(x)

        # 분류
        pooled = self.pool4(x)
        logits = self.classifier(pooled)

        return logits, boundary_map, self.attention_maps


class BlendingBoundaryDetector:
    """
    블렌딩 경계 탐지기 (메인 인터페이스)

    SBI + LAA-Net + 색상/조명 분석 결합
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.network = None
        self.sbi_generator = SBIGenerator()

        self._init_model()

    def _init_model(self):
        """모델 초기화"""
        if not TORCH_AVAILABLE:
            logger.warning("PyTorch unavailable - blending detector in fallback mode")
            return

        try:
            self.network = BlendingBoundaryNetwork(num_classes=2).to(self.device)
            self.network.eval()
            logger.info("BlendingBoundaryNetwork initialized")
        except Exception as e:
            logger.warning(f"BlendingBoundaryNetwork init failed: {e}")

    def _preprocess(self, frame: np.ndarray, size: int = 256) -> Optional[torch.Tensor]:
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
            mean = np.array([0.485, 0.456, 0.406])
            std = np.array([0.229, 0.224, 0.225])
            img = (img - mean) / std

            tensor = torch.from_numpy(img.transpose(2, 0, 1)).float().unsqueeze(0)
            return tensor.to(self.device)
        except Exception as e:
            logger.error(f"Preprocessing failed: {e}")
            return None

    def _analyze_color_inconsistency(self, frame: np.ndarray,
                                      face_region: Optional[Dict] = None) -> Tuple[float, Optional[np.ndarray]]:
        """
        색상 불일치 분석

        얼굴 영역과 배경의 색온도/채도 차이를 분석하여 합성 여부 판단
        """
        if not CV2_AVAILABLE:
            return 0.0, None

        try:
            h, w = frame.shape[:2]
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB).astype(np.float32)

            # 얼굴 영역 추정 (중앙 영역)
            if face_region:
                x, y = face_region.get('x', w // 4), face_region.get('y', h // 4)
                fw, fh = face_region.get('w', w // 2), face_region.get('h', h // 2)
            else:
                x, y, fw, fh = w // 4, h // 4, w // 2, h // 2

            # 얼굴 영역 vs 배경 영역 색상 분포 비교
            face_mask = np.zeros((h, w), dtype=bool)
            face_mask[y:y+fh, x:x+fw] = True
            bg_mask = ~face_mask

            if face_mask.sum() == 0 or bg_mask.sum() == 0:
                return 0.0, None

            # HSV 분포 비교
            face_hue = hsv[:, :, 0][face_mask]
            bg_hue = hsv[:, :, 0][bg_mask]
            face_sat = hsv[:, :, 1][face_mask]
            bg_sat = hsv[:, :, 1][bg_mask]

            # LAB 색온도
            face_a = lab[:, :, 1][face_mask]
            face_b = lab[:, :, 2][face_mask]
            bg_a = lab[:, :, 1][bg_mask]
            bg_b = lab[:, :, 2][bg_mask]

            # 분포 차이 점수
            hue_diff = abs(np.median(face_hue) - np.median(bg_hue)) / 180.0
            sat_diff = abs(np.mean(face_sat) - np.mean(bg_sat)) / 255.0
            lab_a_diff = abs(np.mean(face_a) - np.mean(bg_a)) / 255.0
            lab_b_diff = abs(np.mean(face_b) - np.mean(bg_b)) / 255.0

            score = (hue_diff * 0.3 + sat_diff * 0.2 + lab_a_diff * 0.25 + lab_b_diff * 0.25)
            score = float(np.clip(score * 3, 0, 1))  # 스케일링

            # 색상 불일치 맵 생성
            color_map = np.zeros((h, w), dtype=np.float32)
            # 경계 영역에서의 색상 그래디언트
            for c in range(3):
                grad_x = cv2.Sobel(lab[:, :, c], cv2.CV_32F, 1, 0, ksize=3)
                grad_y = cv2.Sobel(lab[:, :, c], cv2.CV_32F, 0, 1, ksize=3)
                color_map += np.sqrt(grad_x**2 + grad_y**2)

            color_map = color_map / (color_map.max() + 1e-8)

            return score, color_map

        except Exception as e:
            logger.error(f"Color inconsistency analysis failed: {e}")
            return 0.0, None

    def _analyze_lighting_inconsistency(self, frame: np.ndarray) -> Tuple[float, Optional[np.ndarray]]:
        """
        조명 불일치 분석

        이미지 내 조명 방향의 일관성을 분석
        """
        if not CV2_AVAILABLE:
            return 0.0, None

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
            h, w = gray.shape

            # Sobel 기울기로 조명 방향 추정
            grad_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=5)
            grad_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=5)
            magnitude = np.sqrt(grad_x**2 + grad_y**2)
            direction = np.arctan2(grad_y, grad_x)

            # 블록별 조명 방향 분석 (4x4 블록)
            block_h, block_w = h // 4, w // 4
            block_directions = []

            for i in range(4):
                for j in range(4):
                    block = direction[i*block_h:(i+1)*block_h, j*block_w:(j+1)*block_w]
                    block_mag = magnitude[i*block_h:(i+1)*block_h, j*block_w:(j+1)*block_w]

                    # 가중 평균 방향
                    if block_mag.sum() > 0:
                        weighted_dir = np.average(block, weights=block_mag + 1e-8)
                        block_directions.append(weighted_dir)

            if len(block_directions) < 4:
                return 0.0, None

            # 블록 간 조명 방향 일관성
            dir_std = float(np.std(block_directions))
            inconsistency = float(np.clip(dir_std / np.pi * 2, 0, 1))

            # 조명 불일치 맵
            lighting_map = magnitude / (magnitude.max() + 1e-8)

            return inconsistency, lighting_map

        except Exception as e:
            logger.error(f"Lighting inconsistency analysis failed: {e}")
            return 0.0, None

    def _detect_poisson_artifacts(self, frame: np.ndarray) -> float:
        """
        Poisson 블렌딩 아티팩트 감지

        고급 블렌딩 기법에서도 남는 미세 경계 아티팩트 탐지
        """
        if not CV2_AVAILABLE or not SCIPY_AVAILABLE:
            return 0.0

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float64)

            # Laplacian (Poisson 방정식의 핵심)
            laplacian = cv2.Laplacian(gray, cv2.CV_64F)

            # 2차 미분의 불연속점 탐지
            abs_lap = np.abs(laplacian)

            # 통계적 이상 탐지
            mean_lap = np.mean(abs_lap)
            std_lap = np.std(abs_lap)

            if std_lap == 0:
                return 0.0

            # 이상 영역 비율
            anomaly_mask = abs_lap > (mean_lap + 2.5 * std_lap)
            anomaly_ratio = anomaly_mask.sum() / anomaly_mask.size

            # 에지 영역의 Laplacian 일관성
            edges = cv2.Canny(frame, 50, 150)
            if edges.sum() > 0:
                edge_lap = abs_lap[edges > 0]
                non_edge_lap = abs_lap[edges == 0]
                if len(non_edge_lap) > 0:
                    edge_contrast = np.mean(edge_lap) / (np.mean(non_edge_lap) + 1e-8)
                else:
                    edge_contrast = 1.0
            else:
                edge_contrast = 1.0

            # 점수 (높을수록 Poisson 블렌딩 의심)
            score = float(np.clip(anomaly_ratio * 50 + (edge_contrast - 1) * 0.1, 0, 1))

            return score

        except Exception as e:
            logger.error(f"Poisson artifact detection failed: {e}")
            return 0.0

    def _detect_boundary_edges(self, frame: np.ndarray) -> Tuple[float, Optional[np.ndarray], List[Dict]]:
        """블렌딩 경계 에지 탐지"""
        if not CV2_AVAILABLE:
            return 0.0, None, []

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape

            # 다중 스케일 에지 탐지
            edges_fine = cv2.Canny(gray, 30, 80)
            edges_coarse = cv2.Canny(gray, 80, 200)

            # 내부 에지 (fine - coarse = 블렌딩 경계 후보)
            boundary_candidates = cv2.subtract(edges_fine, edges_coarse)

            # 형태학적 정리
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            boundary_candidates = cv2.morphologyEx(boundary_candidates, cv2.MORPH_CLOSE, kernel)

            # 경계 점수
            boundary_ratio = boundary_candidates.sum() / (255 * h * w)
            boundary_score = float(np.clip(boundary_ratio * 100, 0, 1))

            # 경계 영역 정보
            contours, _ = cv2.findContours(
                boundary_candidates, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )

            boundaries = []
            for i, cnt in enumerate(contours):
                area = cv2.contourArea(cnt)
                if area < 50:
                    continue
                x, y, bw, bh = cv2.boundingRect(cnt)
                perimeter = cv2.arcLength(cnt, True)
                boundaries.append({
                    'id': i,
                    'bbox': {'x': int(x), 'y': int(y), 'w': int(bw), 'h': int(bh)},
                    'area': float(area),
                    'perimeter': float(perimeter),
                    'circularity': 4 * np.pi * area / (perimeter**2 + 1e-8),
                })

            boundaries.sort(key=lambda b: b['area'], reverse=True)
            boundary_mask = boundary_candidates.astype(np.float32) / 255.0

            return boundary_score, boundary_mask, boundaries[:20]

        except Exception as e:
            logger.error(f"Boundary edge detection failed: {e}")
            return 0.0, None, []

    async def analyze_frame(self, frame: np.ndarray,
                            face_region: Optional[Dict] = None) -> BlendingBoundaryResult:
        """단일 프레임 블렌딩 경계 분석"""
        import time
        start = time.time()

        result = BlendingBoundaryResult()

        # 1. 신경망 기반 분석
        if self.network is not None:
            tensor = self._preprocess(frame)
            if tensor is not None:
                try:
                    with torch.no_grad():
                        logits, boundary_map, attn_maps = self.network(tensor)
                        probs = F.softmax(logits, dim=-1)
                        result.laa_score = probs[0, 1].item()
                        result.boundary_mask = boundary_map[0, 0].cpu().numpy()
                except Exception as e:
                    logger.error(f"Network inference failed: {e}")

        # 2. 색상 불일치 분석
        result.color_inconsistency_score, result.color_map = self._analyze_color_inconsistency(
            frame, face_region
        )

        # 3. 조명 불일치 분석
        result.lighting_inconsistency_score, result.lighting_map = self._analyze_lighting_inconsistency(
            frame
        )

        # 4. Poisson 블렌딩 감지
        result.poisson_score = self._detect_poisson_artifacts(frame)

        # 5. 경계 에지 탐지
        result.boundary_score, edge_mask, boundaries = self._detect_boundary_edges(frame)
        result.detected_boundaries = boundaries

        # 경계 마스크 병합
        if result.boundary_mask is not None and edge_mask is not None:
            edge_resized = cv2.resize(edge_mask, (result.boundary_mask.shape[1], result.boundary_mask.shape[0]))
            result.boundary_mask = np.maximum(result.boundary_mask, edge_resized)

        # 종합 점수 계산
        scores = [
            (result.laa_score, 0.30),
            (result.boundary_score, 0.20),
            (result.color_inconsistency_score, 0.20),
            (result.lighting_inconsistency_score, 0.15),
            (result.poisson_score, 0.15),
        ]

        result.fake_probability = sum(s * w for s, w in scores)
        result.confidence = abs(result.fake_probability - 0.5) * 2
        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"

        result.processing_time_ms = (time.time() - start) * 1000
        return result

    async def analyze(self, frames: List[np.ndarray],
                      face_regions: Optional[List[Dict]] = None,
                      max_frames: int = 16) -> Dict[str, Any]:
        """
        다중 프레임 블렌딩 경계 분석

        Args:
            frames: 프레임 리스트
            face_regions: 얼굴 영역 리스트
            max_frames: 최대 분석 프레임 수

        Returns:
            종합 분석 결과
        """
        import time
        start = time.time()

        if not frames:
            return {'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0}

        # 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
            sampled_regions = [face_regions[i] if face_regions and i < len(face_regions) else None for i in indices]
        else:
            sampled = frames
            sampled_regions = face_regions if face_regions else [None] * len(frames)

        # 각 프레임 분석
        results = []
        for frame, region in zip(sampled, sampled_regions):
            r = await self.analyze_frame(frame, region)
            results.append(r)

        if not results:
            return {'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0}

        # 집계
        fake_probs = [r.fake_probability for r in results]
        weighted_score = float(np.mean(fake_probs))

        return {
            'score': weighted_score,
            'verdict': 'FAKE' if weighted_score > 0.5 else 'REAL',
            'confidence': float(abs(weighted_score - 0.5) * 2),
            'fake_probability': weighted_score,
            'boundary_score': float(np.mean([r.boundary_score for r in results])),
            'laa_score': float(np.mean([r.laa_score for r in results])),
            'poisson_score': float(np.mean([r.poisson_score for r in results])),
            'color_inconsistency': float(np.mean([r.color_inconsistency_score for r in results])),
            'lighting_inconsistency': float(np.mean([r.lighting_inconsistency_score for r in results])),
            'boundary_mask': results[0].boundary_mask,
            'detected_boundaries': results[0].detected_boundaries,
            'frames_analyzed': len(results),
            'per_frame_scores': [float(p) for p in fake_probs],
            'processing_time_ms': (time.time() - start) * 1000,
            'detector': 'blending_boundary_v3',
        }


async def create_blending_detector(device: str = "auto") -> BlendingBoundaryDetector:
    """블렌딩 경계 탐지기 팩토리 함수"""
    detector = BlendingBoundaryDetector(device=device)
    logger.info(f"BlendingBoundaryDetector created (device={detector.device})")
    return detector
