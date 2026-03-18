"""
environment_consistency_analyzer.py - 환경 일관성 분석기

Rev 3.0 Phase 4: 멀티모달 크로스 분석 - 환경 물리 일관성 검증
- 조명 방향 추정: 얼굴+배경 조명 벡터 일관성
- 그림자 일관성: 물리적 그림자 패턴 검증
- 배경 노이즈 분석: 합성 영역 vs 원본의 노이즈 레벨 차이
- 색온도 맵: 얼굴-배경 색온도 불일치 시각화

대응: Face Swap, Inpainting, 합성 배경 교체 등 합성 삽입 콘텐츠 탐지
"""

import asyncio
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
from loguru import logger

# ── Optional imports ──────────────────────────────────────────────────────────

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV not available - environment consistency analysis limited")

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

try:
    from scipy import signal, stats, ndimage
    from scipy.optimize import minimize
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("SciPy not available - statistical analysis limited")

try:
    from skimage import filters, morphology, measure, color as sk_color
    SKIMAGE_AVAILABLE = True
except ImportError:
    SKIMAGE_AVAILABLE = False
    logger.warning("scikit-image not available - image analysis limited")


# ── Constants ─────────────────────────────────────────────────────────────────

MIN_FACE_SIZE = 50
ILLUMINATION_GRID_SIZE = 8
SHADOW_EDGE_THRESHOLD = 30
NOISE_BLOCK_SIZE = 32
COLOR_TEMP_RANGE = (2000, 12000)  # Kelvin


# ── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class EnvironmentConsistencyResult:
    """환경 일관성 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    lighting_consistency_score: float = 0.5
    shadow_consistency_score: float = 0.5
    noise_consistency_score: float = 0.5
    color_temperature_score: float = 0.5
    # 조명 분석
    face_light_direction: Optional[Tuple[float, float, float]] = None
    background_light_direction: Optional[Tuple[float, float, float]] = None
    lighting_angle_diff_deg: float = 0.0
    # 그림자 분석
    shadow_regions: List[Dict[str, Any]] = field(default_factory=list)
    shadow_direction_consistency: float = 0.0
    # 노이즈 분석
    face_noise_level: float = 0.0
    background_noise_level: float = 0.0
    noise_ratio: float = 1.0
    noise_map: Optional[np.ndarray] = None
    # 색온도 분석
    face_color_temp_k: float = 6500.0
    background_color_temp_k: float = 6500.0
    color_temp_diff_k: float = 0.0
    # 메타데이터
    face_detected: bool = False
    face_bbox: Optional[Tuple[int, int, int, int]] = None
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    processing_time_ms: float = 0.0


# ── Face Detection Utility ────────────────────────────────────────────────────

class FaceRegionExtractor:
    """얼굴 영역 추출 (환경 분석용)"""

    def __init__(self):
        self.face_cascade = None
        if CV2_AVAILABLE:
            try:
                self.face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
            except Exception as e:
                logger.warning(f"Face cascade load failed: {e}")

    def detect_face(
        self, frame: np.ndarray
    ) -> Optional[Tuple[int, int, int, int]]:
        """
        얼굴 바운딩 박스 검출

        Returns:
            (x, y, w, h) 또는 None
        """
        if self.face_cascade is None or not CV2_AVAILABLE:
            return None

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
            faces = self.face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(MIN_FACE_SIZE, MIN_FACE_SIZE),
            )
            if len(faces) == 0:
                return None
            # 가장 큰 얼굴 선택
            areas = [w * h for (x, y, w, h) in faces]
            idx = int(np.argmax(areas))
            return tuple(int(v) for v in faces[idx])
        except Exception as e:
            logger.warning(f"Face detection failed: {e}")
            return None

    def extract_regions(
        self, frame: np.ndarray, face_bbox: Tuple[int, int, int, int]
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        얼굴, 배경, 마스크 영역 추출

        Returns:
            (face_region, background_region, face_mask)
        """
        h, w = frame.shape[:2]
        x, y, fw, fh = face_bbox

        # 얼굴 영역
        face_region = frame[max(0, y):min(h, y + fh), max(0, x):min(w, x + fw)]

        # 얼굴 마스크 생성
        mask = np.zeros((h, w), dtype=np.uint8)
        # 타원형 마스크 (얼굴 형태 근사)
        center = (x + fw // 2, y + fh // 2)
        axes = (fw // 2, fh // 2)
        if CV2_AVAILABLE:
            cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
        else:
            # 직사각형 폴백
            mask[y:y + fh, x:x + fw] = 255

        # 배경 영역 (얼굴 제외)
        bg_mask = cv2.bitwise_not(mask) if CV2_AVAILABLE else (255 - mask)
        background_region = frame.copy()
        if CV2_AVAILABLE:
            background_region = cv2.bitwise_and(frame, frame, mask=bg_mask)

        return face_region, background_region, mask


# ── Lighting Direction Estimator ──────────────────────────────────────────────

class LightingDirectionEstimator:
    """
    조명 방향 추정기
    얼굴과 배경의 조명 벡터를 독립적으로 추정하여 일관성 비교
    """

    def estimate_from_face(
        self, face_region: np.ndarray
    ) -> Optional[Tuple[float, float, float]]:
        """
        얼굴 영역에서 조명 방향 추정 (SfS 기반 근사)

        Returns:
            (lx, ly, lz) 정규화된 조명 방향 벡터
        """
        if not CV2_AVAILABLE:
            return None

        try:
            gray = cv2.cvtColor(face_region, cv2.COLOR_BGR2GRAY) if len(face_region.shape) == 3 else face_region
            gray = gray.astype(np.float64)

            h, w = gray.shape
            if h < MIN_FACE_SIZE or w < MIN_FACE_SIZE:
                return None

            # 수평/수직 그래디언트 (조명 방향 지표)
            grad_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=5)
            grad_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=5)

            # 밝은 영역 가중치
            brightness_weight = gray / (gray.max() + 1e-10)

            # 가중 평균 그래디언트 → 조명 방향
            weighted_gx = float(np.sum(grad_x * brightness_weight) / (np.sum(brightness_weight) + 1e-10))
            weighted_gy = float(np.sum(grad_y * brightness_weight) / (np.sum(brightness_weight) + 1e-10))

            # 좌우 밝기 비대칭 → x 성분
            left_half = gray[:, :w // 2]
            right_half = gray[:, w // 2:]
            lr_ratio = float(np.mean(right_half) - np.mean(left_half))

            # 상하 밝기 비대칭 → y 성분
            top_half = gray[:h // 2, :]
            bottom_half = gray[h // 2:, :]
            tb_ratio = float(np.mean(top_half) - np.mean(bottom_half))

            lx = weighted_gx + lr_ratio
            ly = weighted_gy + tb_ratio
            lz = float(np.mean(gray) / 255.0)

            # 정규화
            norm = np.sqrt(lx ** 2 + ly ** 2 + lz ** 2) + 1e-10
            return (lx / norm, ly / norm, lz / norm)

        except Exception as e:
            logger.warning(f"Face lighting estimation failed: {e}")
            return None

    def estimate_from_background(
        self, background: np.ndarray, mask: np.ndarray
    ) -> Optional[Tuple[float, float, float]]:
        """
        배경 영역에서 조명 방향 추정

        Returns:
            (lx, ly, lz) 정규화된 조명 방향 벡터
        """
        if not CV2_AVAILABLE:
            return None

        try:
            gray = cv2.cvtColor(background, cv2.COLOR_BGR2GRAY) if len(background.shape) == 3 else background
            gray = gray.astype(np.float64)

            # 배경 마스크 적용
            bg_mask = (mask == 0).astype(np.float64) if mask is not None else np.ones_like(gray)

            h, w = gray.shape
            if h < 10 or w < 10:
                return None

            # 그리드 기반 밝기 분석
            grid_h = max(1, h // ILLUMINATION_GRID_SIZE)
            grid_w = max(1, w // ILLUMINATION_GRID_SIZE)

            brightness_map = np.zeros((ILLUMINATION_GRID_SIZE, ILLUMINATION_GRID_SIZE))
            for i in range(ILLUMINATION_GRID_SIZE):
                for j in range(ILLUMINATION_GRID_SIZE):
                    y1, y2 = i * grid_h, min((i + 1) * grid_h, h)
                    x1, x2 = j * grid_w, min((j + 1) * grid_w, w)
                    patch = gray[y1:y2, x1:x2]
                    patch_mask = bg_mask[y1:y2, x1:x2]
                    if np.sum(patch_mask) > 0:
                        brightness_map[i, j] = np.sum(patch * patch_mask) / (np.sum(patch_mask) + 1e-10)

            # 밝기 그래디언트에서 조명 방향 추정
            if SCIPY_AVAILABLE:
                gy, gx = np.gradient(brightness_map)
            else:
                gy = np.diff(brightness_map, axis=0, prepend=brightness_map[:1])
                gx = np.diff(brightness_map, axis=1, prepend=brightness_map[:, :1])

            lx = float(np.mean(gx))
            ly = float(np.mean(gy))
            lz = float(np.mean(brightness_map) / 255.0)

            norm = np.sqrt(lx ** 2 + ly ** 2 + lz ** 2) + 1e-10
            return (lx / norm, ly / norm, lz / norm)

        except Exception as e:
            logger.warning(f"Background lighting estimation failed: {e}")
            return None

    @staticmethod
    def compute_angle_difference(
        v1: Tuple[float, float, float],
        v2: Tuple[float, float, float],
    ) -> float:
        """두 조명 벡터 간 각도 차이 (도)"""
        a = np.array(v1)
        b = np.array(v2)
        cos_angle = np.clip(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10), -1.0, 1.0)
        return float(np.degrees(np.arccos(cos_angle)))


# ── Shadow Consistency Analyzer ───────────────────────────────────────────────

class ShadowConsistencyAnalyzer:
    """
    그림자 일관성 분석기
    물리적 그림자 패턴이 단일 광원과 일치하는지 검증
    """

    def analyze(
        self, frame: np.ndarray, face_mask: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        그림자 일관성 분석

        Returns:
            분석 결과 딕셔너리
        """
        result = {
            "score": 0.5,
            "shadow_regions": [],
            "direction_consistency": 0.0,
        }

        if not CV2_AVAILABLE:
            return result

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame

            # 1. 그림자 영역 검출
            shadow_mask = self._detect_shadows(gray)

            # 2. 그림자 방향 추출
            shadow_directions = self._extract_shadow_directions(shadow_mask, gray)

            # 3. 방향 일관성 평가
            consistency = self._evaluate_direction_consistency(shadow_directions)
            result["direction_consistency"] = consistency

            # 4. 얼굴-배경 그림자 일관성
            if face_mask is not None:
                fb_consistency = self._face_background_shadow_consistency(
                    shadow_mask, face_mask, gray,
                )
                result["score"] = 1.0 - fb_consistency  # 불일치 → 높은 fake 확률
            else:
                result["score"] = 1.0 - consistency

            # 그림자 영역 정보
            if SKIMAGE_AVAILABLE:
                labeled = measure.label(shadow_mask)
                regions = measure.regionprops(labeled)
                for region in regions[:10]:  # 상위 10개
                    result["shadow_regions"].append({
                        "area": int(region.area),
                        "centroid": tuple(float(c) for c in region.centroid),
                        "orientation": float(region.orientation) if hasattr(region, 'orientation') else 0.0,
                    })

        except Exception as e:
            logger.warning(f"Shadow analysis failed: {e}")

        return result

    def _detect_shadows(self, gray: np.ndarray) -> np.ndarray:
        """그림자 영역 검출"""
        # 적응적 임계값 기반 그림자 검출
        if CV2_AVAILABLE:
            blurred = cv2.GaussianBlur(gray, (11, 11), 0)
            adaptive_thresh = cv2.adaptiveThreshold(
                blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY_INV, 51, 10,
            )
            # 어두운 영역 필터
            dark_mask = (gray < np.mean(gray) * 0.6).astype(np.uint8) * 255
            shadow_mask = cv2.bitwise_and(adaptive_thresh, dark_mask)
            # 노이즈 제거
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            shadow_mask = cv2.morphologyEx(shadow_mask, cv2.MORPH_CLOSE, kernel)
            shadow_mask = cv2.morphologyEx(shadow_mask, cv2.MORPH_OPEN, kernel)
            return shadow_mask
        else:
            threshold = np.mean(gray) * 0.5
            return (gray < threshold).astype(np.uint8) * 255

    def _extract_shadow_directions(
        self, shadow_mask: np.ndarray, gray: np.ndarray
    ) -> List[float]:
        """그림자 엣지에서 방향 추출"""
        directions = []
        if not CV2_AVAILABLE:
            return directions

        try:
            edges = cv2.Canny(shadow_mask, 50, 150)
            lines = cv2.HoughLinesP(
                edges, 1, np.pi / 180, threshold=30,
                minLineLength=20, maxLineGap=10,
            )
            if lines is not None:
                for line in lines[:50]:
                    x1, y1, x2, y2 = line[0]
                    angle = float(np.arctan2(y2 - y1, x2 - x1))
                    directions.append(angle)
        except Exception:
            pass

        return directions

    def _evaluate_direction_consistency(self, directions: List[float]) -> float:
        """그림자 방향 일관성 평가"""
        if len(directions) < 3:
            return 0.5

        # 순환 통계 (각도)
        sin_vals = np.sin(directions)
        cos_vals = np.cos(directions)
        mean_sin = float(np.mean(sin_vals))
        mean_cos = float(np.mean(cos_vals))
        R = np.sqrt(mean_sin ** 2 + mean_cos ** 2)
        return float(R)  # 0 = 무작위, 1 = 완전 일관

    def _face_background_shadow_consistency(
        self,
        shadow_mask: np.ndarray,
        face_mask: np.ndarray,
        gray: np.ndarray,
    ) -> float:
        """얼굴-배경 그림자 패턴 일관성"""
        try:
            face_area = face_mask > 128
            bg_area = face_mask <= 128

            face_shadow_ratio = float(
                np.sum((shadow_mask > 128) & face_area) / (np.sum(face_area) + 1e-10)
            )
            bg_shadow_ratio = float(
                np.sum((shadow_mask > 128) & bg_area) / (np.sum(bg_area) + 1e-10)
            )

            # 그림자 비율 차이가 크면 불일치
            ratio_diff = abs(face_shadow_ratio - bg_shadow_ratio)

            # 그림자 밝기 분석
            face_shadow_brightness = float(
                np.mean(gray[face_area & (shadow_mask > 128)]) if np.any(face_area & (shadow_mask > 128)) else 0
            )
            bg_shadow_brightness = float(
                np.mean(gray[bg_area & (shadow_mask > 128)]) if np.any(bg_area & (shadow_mask > 128)) else 0
            )
            brightness_diff = abs(face_shadow_brightness - bg_shadow_brightness) / 255.0

            consistency = max(0.0, 1.0 - ratio_diff * 2 - brightness_diff)
            return consistency

        except Exception:
            return 0.5


# ── Noise Level Analyzer ─────────────────────────────────────────────────────

class NoiseConsistencyAnalyzer:
    """
    노이즈 일관성 분석기
    합성 영역 vs 원본 영역의 노이즈 특성 차이 탐지
    """

    def analyze(
        self, frame: np.ndarray, face_mask: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        노이즈 일관성 분석

        Returns:
            분석 결과
        """
        result = {
            "score": 0.5,
            "face_noise_level": 0.0,
            "background_noise_level": 0.0,
            "noise_ratio": 1.0,
            "noise_map": None,
        }

        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float64) if (
                CV2_AVAILABLE and len(frame.shape) == 3
            ) else frame.astype(np.float64)

            # 1. 블록별 노이즈 추정
            noise_map = self._estimate_noise_map(gray)
            result["noise_map"] = noise_map

            # 2. 영역별 노이즈 비교
            if face_mask is not None:
                face_area = face_mask > 128
                bg_area = face_mask <= 128

                # 노이즈 맵 리사이즈
                nm_h, nm_w = noise_map.shape
                if CV2_AVAILABLE:
                    resized_mask = cv2.resize(
                        face_mask, (nm_w, nm_h), interpolation=cv2.INTER_NEAREST,
                    )
                else:
                    # 간단한 최근접 이웃 리사이즈
                    scale_y = face_mask.shape[0] / nm_h
                    scale_x = face_mask.shape[1] / nm_w
                    resized_mask = face_mask[
                        (np.arange(nm_h) * scale_y).astype(int)[:, None],
                        (np.arange(nm_w) * scale_x).astype(int)[None, :],
                    ]

                face_noise_mask = resized_mask > 128
                bg_noise_mask = resized_mask <= 128

                if np.any(face_noise_mask):
                    result["face_noise_level"] = float(np.mean(noise_map[face_noise_mask]))
                if np.any(bg_noise_mask):
                    result["background_noise_level"] = float(np.mean(noise_map[bg_noise_mask]))

                # 노이즈 비율
                if result["background_noise_level"] > 0:
                    result["noise_ratio"] = result["face_noise_level"] / (result["background_noise_level"] + 1e-10)
                else:
                    result["noise_ratio"] = 1.0

                # 점수: 비율이 1에서 크게 벗어나면 불일치
                deviation = abs(result["noise_ratio"] - 1.0)
                result["score"] = min(deviation * 2.0, 1.0)

            else:
                # 얼굴 마스크 없으면 전체 노이즈 불균일성 분석
                noise_std = float(np.std(noise_map))
                noise_mean = float(np.mean(noise_map)) + 1e-10
                cv = noise_std / noise_mean
                result["score"] = min(cv * 3.0, 1.0)

        except Exception as e:
            logger.warning(f"Noise analysis failed: {e}")

        return result

    def _estimate_noise_map(self, gray: np.ndarray) -> np.ndarray:
        """
        블록별 노이즈 레벨 추정 맵
        Median Absolute Deviation (MAD) 기반
        """
        h, w = gray.shape
        block = NOISE_BLOCK_SIZE
        n_rows = max(1, h // block)
        n_cols = max(1, w // block)
        noise_map = np.zeros((n_rows, n_cols))

        for i in range(n_rows):
            for j in range(n_cols):
                y1 = i * block
                y2 = min(y1 + block, h)
                x1 = j * block
                x2 = min(x1 + block, w)
                patch = gray[y1:y2, x1:x2]

                if patch.size < 4:
                    continue

                # 하이패스 필터로 노이즈 분리
                if CV2_AVAILABLE:
                    smoothed = cv2.GaussianBlur(patch, (3, 3), 0)
                    noise = patch - smoothed
                else:
                    noise = patch - np.mean(patch)

                # MAD 기반 노이즈 추정
                noise_map[i, j] = float(np.median(np.abs(noise - np.median(noise)))) * 1.4826

        return noise_map


# ── Color Temperature Analyzer ────────────────────────────────────────────────

class ColorTemperatureAnalyzer:
    """
    색온도 분석기
    얼굴-배경 색온도 불일치 검출
    """

    def analyze(
        self,
        frame: np.ndarray,
        face_mask: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        """
        색온도 일관성 분석

        Returns:
            분석 결과
        """
        result = {
            "score": 0.5,
            "face_color_temp_k": 6500.0,
            "background_color_temp_k": 6500.0,
            "color_temp_diff_k": 0.0,
        }

        if not CV2_AVAILABLE or len(frame.shape) < 3:
            return result

        try:
            # 1. 영역별 색온도 추정
            if face_mask is not None:
                face_area = face_mask > 128
                bg_area = face_mask <= 128

                face_pixels = frame[face_area]
                bg_pixels = frame[bg_area]

                if len(face_pixels) > 100:
                    result["face_color_temp_k"] = self._estimate_color_temperature(face_pixels)
                if len(bg_pixels) > 100:
                    result["background_color_temp_k"] = self._estimate_color_temperature(bg_pixels)
            else:
                # 중앙 vs 주변부 비교
                h, w = frame.shape[:2]
                cy, cx = h // 2, w // 2
                rh, rw = h // 4, w // 4
                center = frame[cy - rh:cy + rh, cx - rw:cx + rw]
                border_mask = np.ones((h, w), dtype=bool)
                border_mask[cy - rh:cy + rh, cx - rw:cx + rw] = False
                border_pixels = frame[border_mask]

                if center.size > 0:
                    result["face_color_temp_k"] = self._estimate_color_temperature(
                        center.reshape(-1, 3)
                    )
                if len(border_pixels) > 100:
                    result["background_color_temp_k"] = self._estimate_color_temperature(
                        border_pixels
                    )

            # 2. 차이 계산
            result["color_temp_diff_k"] = abs(
                result["face_color_temp_k"] - result["background_color_temp_k"]
            )

            # 3. 점수 (500K 이상 차이면 의심)
            diff = result["color_temp_diff_k"]
            if diff > 2000:
                result["score"] = 0.9
            elif diff > 1000:
                result["score"] = 0.7
            elif diff > 500:
                result["score"] = 0.5
            else:
                result["score"] = max(0.1, diff / 1000.0)

        except Exception as e:
            logger.warning(f"Color temperature analysis failed: {e}")

        return result

    def _estimate_color_temperature(self, pixels: np.ndarray) -> float:
        """
        픽셀 RGB 값에서 상관 색온도(CCT) 추정
        McCamy's approximation 사용
        """
        try:
            if len(pixels.shape) == 1:
                return 6500.0

            # 평균 RGB
            mean_rgb = np.mean(pixels.astype(np.float64), axis=0)
            if len(mean_rgb) < 3:
                return 6500.0

            b, g, r = mean_rgb[0], mean_rgb[1], mean_rgb[2]  # BGR 순서

            # sRGB → CIE XYZ 근사
            r_lin = self._srgb_to_linear(r / 255.0)
            g_lin = self._srgb_to_linear(g / 255.0)
            b_lin = self._srgb_to_linear(b / 255.0)

            X = 0.4124 * r_lin + 0.3576 * g_lin + 0.1805 * b_lin
            Y = 0.2126 * r_lin + 0.7152 * g_lin + 0.0722 * b_lin
            Z = 0.0193 * r_lin + 0.1192 * g_lin + 0.9505 * b_lin

            total = X + Y + Z
            if total < 1e-10:
                return 6500.0

            x_chrom = X / total
            y_chrom = Y / total

            # McCamy's formula
            n = (x_chrom - 0.3320) / (0.1858 - y_chrom + 1e-10)
            cct = 449.0 * n ** 3 + 3525.0 * n ** 2 + 6823.3 * n + 5520.33

            # 범위 클리핑
            return float(np.clip(cct, COLOR_TEMP_RANGE[0], COLOR_TEMP_RANGE[1]))

        except Exception:
            return 6500.0

    @staticmethod
    def _srgb_to_linear(c: float) -> float:
        """sRGB → linear RGB 변환"""
        if c <= 0.04045:
            return c / 12.92
        return ((c + 0.055) / 1.055) ** 2.4


# ── Main Analyzer Class ──────────────────────────────────────────────────────

class EnvironmentConsistencyAnalyzer:
    """
    환경 일관성 종합 분석기 (메인 인터페이스)

    조명 방향 + 그림자 + 노이즈 + 색온도를 결합한 종합 환경 일관성 분석
    """

    def __init__(self, device: str = "auto"):
        if device == "auto":
            self.device = "cuda" if (TORCH_AVAILABLE and torch.cuda.is_available()) else "cpu"
        else:
            self.device = device

        self.face_extractor = FaceRegionExtractor()
        self.lighting_estimator = LightingDirectionEstimator()
        self.shadow_analyzer = ShadowConsistencyAnalyzer()
        self.noise_analyzer = NoiseConsistencyAnalyzer()
        self.color_temp_analyzer = ColorTemperatureAnalyzer()

        logger.info(f"EnvironmentConsistencyAnalyzer initialized (device={self.device})")

    async def analyze(
        self,
        frame: np.ndarray,
        face_bbox: Optional[Tuple[int, int, int, int]] = None,
    ) -> Dict[str, Any]:
        """
        환경 일관성 종합 분석

        Args:
            frame: BGR 이미지 (numpy array)
            face_bbox: 미리 검출된 얼굴 바운딩 박스 (없으면 자동 검출)

        Returns:
            분석 결과 딕셔너리
        """
        start = time.time()

        try:
            result = EnvironmentConsistencyResult()

            # 1. 얼굴 검출
            if face_bbox is None:
                face_bbox = self.face_extractor.detect_face(frame)

            if face_bbox is not None:
                result.face_detected = True
                result.face_bbox = face_bbox
                face_region, bg_region, face_mask = self.face_extractor.extract_regions(
                    frame, face_bbox,
                )
            else:
                result.face_detected = False
                face_region = None
                bg_region = frame
                face_mask = None
                logger.info("No face detected - analyzing full frame environment")

            # 2. 병렬 분석 실행
            loop = asyncio.get_event_loop()
            tasks = []

            # 조명 방향 분석
            if face_region is not None:
                tasks.append(loop.run_in_executor(
                    None, self._analyze_lighting, face_region, bg_region, face_mask,
                ))
            else:
                tasks.append(asyncio.coroutine(lambda: {})())

            # 그림자 분석
            tasks.append(loop.run_in_executor(
                None, self.shadow_analyzer.analyze, frame, face_mask,
            ))

            # 노이즈 분석
            tasks.append(loop.run_in_executor(
                None, self.noise_analyzer.analyze, frame, face_mask,
            ))

            # 색온도 분석
            tasks.append(loop.run_in_executor(
                None, self.color_temp_analyzer.analyze, frame, face_mask,
            ))

            analysis_results = await asyncio.gather(*tasks, return_exceptions=True)

            # 3. 결과 통합 - 조명
            if not isinstance(analysis_results[0], Exception) and analysis_results[0]:
                lighting = analysis_results[0]
                result.face_light_direction = lighting.get("face_direction")
                result.background_light_direction = lighting.get("bg_direction")
                result.lighting_angle_diff_deg = lighting.get("angle_diff", 0.0)
                result.lighting_consistency_score = lighting.get("score", 0.5)

            # 그림자
            if not isinstance(analysis_results[1], Exception):
                shadow = analysis_results[1]
                result.shadow_consistency_score = shadow.get("score", 0.5)
                result.shadow_regions = shadow.get("shadow_regions", [])
                result.shadow_direction_consistency = shadow.get("direction_consistency", 0.0)

            # 노이즈
            if not isinstance(analysis_results[2], Exception):
                noise = analysis_results[2]
                result.noise_consistency_score = noise.get("score", 0.5)
                result.face_noise_level = noise.get("face_noise_level", 0.0)
                result.background_noise_level = noise.get("background_noise_level", 0.0)
                result.noise_ratio = noise.get("noise_ratio", 1.0)

            # 색온도
            if not isinstance(analysis_results[3], Exception):
                ct = analysis_results[3]
                result.color_temperature_score = ct.get("score", 0.5)
                result.face_color_temp_k = ct.get("face_color_temp_k", 6500.0)
                result.background_color_temp_k = ct.get("background_color_temp_k", 6500.0)
                result.color_temp_diff_k = ct.get("color_temp_diff_k", 0.0)

            # 4. 종합 판정
            scores = [
                result.lighting_consistency_score,
                result.shadow_consistency_score,
                result.noise_consistency_score,
                result.color_temperature_score,
            ]
            weights = [2.0, 1.5, 1.5, 1.0]
            weighted_sum = sum(s * w for s, w in zip(scores, weights))
            total_weight = sum(weights)
            result.fake_probability = float(weighted_sum / total_weight)
            result.confidence = float(abs(result.fake_probability - 0.5) * 2)
            result.verdict = self._determine_verdict(
                result.fake_probability, result.confidence,
            )

            # 이상 보고
            result.anomalies = self._generate_anomaly_report(result)

            result.processing_time_ms = (time.time() - start) * 1000

            return self._result_to_dict(result)

        except Exception as e:
            logger.error(f"EnvironmentConsistencyAnalyzer failed: {e}")
            return self._fallback_result(start)

    async def analyze_video(
        self,
        frames: List[np.ndarray],
        sample_interval: int = 5,
    ) -> Dict[str, Any]:
        """
        비디오 프레임 시퀀스 분석

        Args:
            frames: BGR 프레임 리스트
            sample_interval: 분석 프레임 간격

        Returns:
            종합 분석 결과
        """
        start = time.time()

        if not frames:
            return self._fallback_result(start)

        sampled = frames[::sample_interval]
        logger.info(f"Analyzing {len(sampled)} / {len(frames)} frames")

        results = []
        for frame in sampled:
            try:
                r = await self.analyze(frame)
                results.append(r)
            except Exception as e:
                logger.warning(f"Frame analysis failed: {e}")

        if not results:
            return self._fallback_result(start)

        # 프레임 결과 종합
        fake_probs = [r["fake_probability"] for r in results]
        weighted_score = float(np.mean(fake_probs))

        return {
            "score": weighted_score,
            "verdict": "FAKE" if weighted_score > 0.5 else "REAL",
            "confidence": float(abs(weighted_score - 0.5) * 2),
            "fake_probability": weighted_score,
            "lighting_consistency_avg": float(np.mean([
                r.get("lighting_consistency_score", 0.5) for r in results
            ])),
            "shadow_consistency_avg": float(np.mean([
                r.get("shadow_consistency_score", 0.5) for r in results
            ])),
            "noise_consistency_avg": float(np.mean([
                r.get("noise_consistency_score", 0.5) for r in results
            ])),
            "color_temperature_avg": float(np.mean([
                r.get("color_temperature_score", 0.5) for r in results
            ])),
            "frames_analyzed": len(results),
            "per_frame_scores": [float(p) for p in fake_probs],
            "temporal_stability": float(1.0 - min(np.std(fake_probs) * 2, 1.0)),
            "processing_time_ms": (time.time() - start) * 1000,
            "detector": "environment_consistency_v3",
        }

    def _analyze_lighting(
        self,
        face_region: np.ndarray,
        bg_region: np.ndarray,
        face_mask: np.ndarray,
    ) -> Dict[str, Any]:
        """조명 방향 분석"""
        result = {"score": 0.5, "face_direction": None, "bg_direction": None, "angle_diff": 0.0}

        face_dir = self.lighting_estimator.estimate_from_face(face_region)
        bg_dir = self.lighting_estimator.estimate_from_background(bg_region, face_mask)

        result["face_direction"] = face_dir
        result["bg_direction"] = bg_dir

        if face_dir is not None and bg_dir is not None:
            angle_diff = self.lighting_estimator.compute_angle_difference(face_dir, bg_dir)
            result["angle_diff"] = angle_diff
            # 30도 이상 차이면 의심
            if angle_diff > 60:
                result["score"] = 0.9
            elif angle_diff > 40:
                result["score"] = 0.7
            elif angle_diff > 20:
                result["score"] = 0.5
            else:
                result["score"] = max(0.1, angle_diff / 40.0)

        return result

    def _determine_verdict(self, fake_prob: float, confidence: float) -> str:
        """판정 결정"""
        if confidence < 0.2:
            return "UNCERTAIN"
        if fake_prob > 0.7:
            return "FAKE"
        elif fake_prob < 0.3:
            return "REAL"
        return "UNCERTAIN"

    def _generate_anomaly_report(
        self, result: EnvironmentConsistencyResult
    ) -> List[Dict[str, Any]]:
        """이상 보고서 생성"""
        anomalies = []

        if result.lighting_angle_diff_deg > 30:
            anomalies.append({
                "type": "lighting_inconsistency",
                "severity": min(result.lighting_angle_diff_deg / 90.0, 1.0),
                "description": f"Face-background lighting direction mismatch: {result.lighting_angle_diff_deg:.1f} degrees",
            })

        if result.noise_ratio < 0.5 or result.noise_ratio > 2.0:
            anomalies.append({
                "type": "noise_level_mismatch",
                "severity": min(abs(result.noise_ratio - 1.0), 1.0),
                "description": f"Face/background noise ratio: {result.noise_ratio:.2f}",
            })

        if result.color_temp_diff_k > 500:
            anomalies.append({
                "type": "color_temperature_mismatch",
                "severity": min(result.color_temp_diff_k / 3000.0, 1.0),
                "description": f"Color temperature difference: {result.color_temp_diff_k:.0f}K",
            })

        if result.shadow_consistency_score > 0.6:
            anomalies.append({
                "type": "shadow_inconsistency",
                "severity": result.shadow_consistency_score,
                "description": "Shadow pattern inconsistent with single light source",
            })

        return anomalies

    def _fallback_result(self, start_time: float) -> Dict[str, Any]:
        """실패 시 기본 결과"""
        return {
            "score": 0.5,
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "fake_probability": 0.5,
            "error": "Environment consistency analysis failed - fallback result",
            "processing_time_ms": (time.time() - start_time) * 1000,
            "detector": "environment_consistency_v3",
        }

    def _result_to_dict(self, result: EnvironmentConsistencyResult) -> Dict[str, Any]:
        """결과를 딕셔너리로 변환"""
        return {
            "score": result.fake_probability,
            "verdict": result.verdict,
            "confidence": result.confidence,
            "fake_probability": result.fake_probability,
            # 세부 점수
            "lighting_consistency_score": result.lighting_consistency_score,
            "shadow_consistency_score": result.shadow_consistency_score,
            "noise_consistency_score": result.noise_consistency_score,
            "color_temperature_score": result.color_temperature_score,
            # 조명
            "face_light_direction": result.face_light_direction,
            "background_light_direction": result.background_light_direction,
            "lighting_angle_diff_deg": result.lighting_angle_diff_deg,
            # 그림자
            "shadow_regions": result.shadow_regions,
            "shadow_direction_consistency": result.shadow_direction_consistency,
            # 노이즈
            "face_noise_level": result.face_noise_level,
            "background_noise_level": result.background_noise_level,
            "noise_ratio": result.noise_ratio,
            # 색온도
            "face_color_temp_k": result.face_color_temp_k,
            "background_color_temp_k": result.background_color_temp_k,
            "color_temp_diff_k": result.color_temp_diff_k,
            # 메타데이터
            "face_detected": result.face_detected,
            "face_bbox": result.face_bbox,
            "anomalies": result.anomalies,
            "processing_time_ms": result.processing_time_ms,
            "detector": "environment_consistency_v3",
        }


# ── Factory Function ─────────────────────────────────────────────────────────

async def create_environment_consistency_analyzer(
    device: str = "auto",
) -> EnvironmentConsistencyAnalyzer:
    """환경 일관성 분석기 팩토리 함수"""
    analyzer = EnvironmentConsistencyAnalyzer(device=device)
    logger.info(f"EnvironmentConsistencyAnalyzer created (device={analyzer.device})")
    return analyzer
