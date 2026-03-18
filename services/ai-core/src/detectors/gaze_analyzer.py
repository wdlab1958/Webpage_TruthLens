"""
gaze_analyzer.py - 양안 불일치 분석기

Phase 1-E: 동공 반사광 분석 + 시선 추적 일관성 + 홍채 텍스처 분석
- 양쪽 눈 반사광 패턴 대칭성 검증
- 시선 방향의 물리적 합리성 분석
- 합성 홍채의 미세 텍스처 이상 탐지

대응 생성 도구: Face Swap, Talking Head 전반 (고해상도 입력 전제)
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
    from scipy import signal, stats, ndimage
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


@dataclass
class GazeAnalysisResult:
    """양안 분석 결과"""
    fake_probability: float = 0.5
    confidence: float = 0.0
    verdict: str = "UNCERTAIN"
    # 세부 점수
    corneal_specular_score: float = 0.5
    gaze_consistency_score: float = 0.5
    iris_texture_score: float = 0.5
    pupil_symmetry_score: float = 0.5
    # 세부 정보
    left_eye_info: Dict[str, Any] = field(default_factory=dict)
    right_eye_info: Dict[str, Any] = field(default_factory=dict)
    gaze_direction: Optional[Tuple[float, float]] = None
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    processing_time_ms: float = 0.0


class EyeRegionExtractor:
    """눈 영역 추출기"""

    def __init__(self):
        self.face_cascade = None
        self.eye_cascade = None

        if CV2_AVAILABLE:
            try:
                self.face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
                self.eye_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_eye.xml'
                )
            except Exception as e:
                logger.warning(f"Haar cascade load failed: {e}")

    def extract_eyes(self, frame: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], Dict]:
        """
        양쪽 눈 영역 추출

        Returns:
            (left_eye_crop, right_eye_crop, metadata)
        """
        if not CV2_AVAILABLE or self.face_cascade is None:
            return None, None, {'error': 'detector unavailable'}

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
        h, w = gray.shape

        # 얼굴 탐지
        faces = self.face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

        if len(faces) == 0:
            return None, None, {'error': 'no face detected'}

        # 가장 큰 얼굴 선택
        face = max(faces, key=lambda f: f[2] * f[3])
        fx, fy, fw, fh = face

        face_roi = gray[fy:fy+fh, fx:fx+fw]
        face_color = frame[fy:fy+fh, fx:fx+fw] if len(frame.shape) == 3 else None

        # 눈 탐지 (얼굴 상반부)
        upper_face = face_roi[:fh // 2, :]
        eyes = self.eye_cascade.detectMultiScale(upper_face, 1.1, 5, minSize=(20, 20))

        if len(eyes) < 2:
            # 대략적 위치로 폴백
            eye_h = fh // 5
            eye_w = fw // 4
            eye_y = fh // 5

            left_eye_roi = frame[fy+eye_y:fy+eye_y+eye_h, fx:fx+eye_w]
            right_eye_roi = frame[fy+eye_y:fy+eye_y+eye_h, fx+fw-eye_w:fx+fw]

            return left_eye_roi, right_eye_roi, {
                'method': 'approximate',
                'face_bbox': {'x': int(fx), 'y': int(fy), 'w': int(fw), 'h': int(fh)},
            }

        # 좌우 눈 정렬
        eyes = sorted(eyes, key=lambda e: e[0])
        left_eye = eyes[0]
        right_eye = eyes[-1]

        lx, ly, lw, lh = left_eye
        rx, ry, rw, rh = right_eye

        left_eye_roi = frame[fy+ly:fy+ly+lh, fx+lx:fx+lx+lw]
        right_eye_roi = frame[fy+ry:fy+ry+rh, fx+rx:fx+rx+rw]

        metadata = {
            'method': 'cascade',
            'face_bbox': {'x': int(fx), 'y': int(fy), 'w': int(fw), 'h': int(fh)},
            'left_eye_bbox': {'x': int(fx+lx), 'y': int(fy+ly), 'w': int(lw), 'h': int(lh)},
            'right_eye_bbox': {'x': int(fx+rx), 'y': int(fy+ry), 'w': int(rw), 'h': int(rh)},
        }

        return left_eye_roi, right_eye_roi, metadata


class CornealSpecularAnalyzer:
    """
    동공 반사광 (Corneal Specular Highlight) 분석기

    실제 눈의 반사광은 양안이 거의 동일한 패턴을 보이지만,
    딥페이크는 각 눈을 독립적으로 생성하므로 패턴 불일치 발생
    """

    def analyze_specular(self, left_eye: np.ndarray,
                          right_eye: np.ndarray) -> Dict[str, Any]:
        """양안 반사광 패턴 비교"""
        if not CV2_AVAILABLE:
            return {'score': 0.5}

        try:
            # 반사광 추출
            left_highlights = self._extract_highlights(left_eye)
            right_highlights = self._extract_highlights(right_eye)

            if left_highlights is None or right_highlights is None:
                return {'score': 0.5, 'error': 'highlight extraction failed'}

            # 반사광 특성 비교
            left_props = self._analyze_highlight_properties(left_highlights, left_eye)
            right_props = self._analyze_highlight_properties(right_highlights, right_eye)

            # 대칭성 점수 계산
            symmetry_scores = []

            # 1. 반사광 수 비교
            count_diff = abs(left_props['count'] - right_props['count'])
            count_score = max(0, 1.0 - count_diff * 0.3)
            symmetry_scores.append(count_score)

            # 2. 반사광 상대 위치 비교
            if left_props['count'] > 0 and right_props['count'] > 0:
                pos_diff = abs(left_props['relative_position'][0] -
                              right_props['relative_position'][0])
                pos_diff += abs(left_props['relative_position'][1] -
                               right_props['relative_position'][1])
                pos_score = max(0, 1.0 - pos_diff * 2)
                symmetry_scores.append(pos_score)

            # 3. 반사광 크기 비교
            if left_props['total_area'] > 0 and right_props['total_area'] > 0:
                area_ratio = min(left_props['total_area'], right_props['total_area']) / \
                            max(left_props['total_area'], right_props['total_area'])
                symmetry_scores.append(area_ratio)

            # 4. 반사광 밝기 비교
            if left_props['brightness'] > 0 and right_props['brightness'] > 0:
                bright_ratio = min(left_props['brightness'], right_props['brightness']) / \
                              max(left_props['brightness'], right_props['brightness'])
                symmetry_scores.append(bright_ratio)

            # 5. 반사광 형태 비교
            shape_sim = self._compare_highlight_shapes(left_highlights, right_highlights)
            symmetry_scores.append(shape_sim)

            # 대칭성이 낮으면 딥페이크 의심 → fake_probability 높음
            if symmetry_scores:
                symmetry = float(np.mean(symmetry_scores))
            else:
                symmetry = 0.5

            fake_score = 1.0 - symmetry  # 대칭성 낮을수록 의심

            return {
                'score': float(np.clip(fake_score, 0, 1)),
                'symmetry': symmetry,
                'left_highlights': left_props,
                'right_highlights': right_props,
                'detail_scores': {
                    'count': float(count_score) if 'count_score' in dir() else 0.5,
                    'position': float(symmetry_scores[1]) if len(symmetry_scores) > 1 else 0.5,
                    'area': float(symmetry_scores[2]) if len(symmetry_scores) > 2 else 0.5,
                    'brightness': float(symmetry_scores[3]) if len(symmetry_scores) > 3 else 0.5,
                    'shape': float(shape_sim),
                },
            }

        except Exception as e:
            logger.error(f"Specular analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _extract_highlights(self, eye_roi: np.ndarray) -> Optional[np.ndarray]:
        """눈 영역에서 반사광 추출"""
        try:
            if eye_roi is None or eye_roi.size == 0:
                return None

            if len(eye_roi.shape) == 3:
                gray = cv2.cvtColor(eye_roi, cv2.COLOR_BGR2GRAY)
            else:
                gray = eye_roi

            # 적응형 임계화로 밝은 영역 추출
            threshold = max(200, np.percentile(gray, 95))
            _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)

            # 형태학적 정리
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

            return binary
        except Exception:
            return None

    def _analyze_highlight_properties(self, binary: np.ndarray,
                                       eye_roi: np.ndarray) -> Dict[str, Any]:
        """반사광 속성 분석"""
        h, w = binary.shape[:2]
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            return {
                'count': 0, 'total_area': 0, 'brightness': 0,
                'relative_position': (0.5, 0.5),
            }

        total_area = sum(cv2.contourArea(c) for c in contours)

        # 중심 위치 (상대 좌표)
        moments = cv2.moments(binary)
        if moments['m00'] > 0:
            cx = moments['m10'] / moments['m00'] / w
            cy = moments['m01'] / moments['m00'] / h
        else:
            cx, cy = 0.5, 0.5

        # 밝기
        gray = cv2.cvtColor(eye_roi, cv2.COLOR_BGR2GRAY) if len(eye_roi.shape) == 3 else eye_roi
        highlight_mask = binary > 0
        brightness = float(np.mean(gray[highlight_mask])) if highlight_mask.any() else 0.0

        return {
            'count': len(contours),
            'total_area': float(total_area),
            'brightness': brightness,
            'relative_position': (float(cx), float(cy)),
        }

    def _compare_highlight_shapes(self, left_binary: np.ndarray,
                                    right_binary: np.ndarray) -> float:
        """반사광 형태 유사도 비교"""
        try:
            # 동일 크기로 리사이즈
            size = (32, 32)
            left_resized = cv2.resize(left_binary, size)
            right_resized = cv2.resize(right_binary, size)

            # 좌우 반전 후 비교 (양안 대칭)
            right_flipped = cv2.flip(right_resized, 1)

            # 정규화된 상관관계
            if left_resized.sum() > 0 and right_flipped.sum() > 0:
                left_norm = left_resized.astype(np.float32) / 255.0
                right_norm = right_flipped.astype(np.float32) / 255.0

                correlation = float(np.corrcoef(
                    left_norm.flatten(), right_norm.flatten()
                )[0, 1])
                return max(0, correlation)
            else:
                return 0.5

        except Exception:
            return 0.5


class GazeConsistencyAnalyzer:
    """
    시선 추적 일관성 분석기

    시선 방향의 물리적 합리성과 양안의 시선 수렴 일관성 분석
    """

    def analyze_gaze(self, left_eye: np.ndarray,
                      right_eye: np.ndarray,
                      face_region: Optional[Dict] = None) -> Dict[str, Any]:
        """시선 일관성 분석"""
        if not CV2_AVAILABLE:
            return {'score': 0.5}

        try:
            left_pupil = self._locate_pupil(left_eye)
            right_pupil = self._locate_pupil(right_eye)

            if left_pupil is None or right_pupil is None:
                return {'score': 0.5, 'error': 'pupil detection failed'}

            # 양안 동공 위치 일관성
            # 실제 시선: 수렴 (가까운 물체) 또는 평행 (먼 물체)
            left_gaze = self._estimate_gaze_direction(left_pupil, left_eye.shape)
            right_gaze = self._estimate_gaze_direction(right_pupil, right_eye.shape)

            # 시선 벡터 비교
            gaze_diff = abs(left_gaze[0] - right_gaze[0]) + abs(left_gaze[1] - right_gaze[1])

            # 수렴 각도 검증
            convergence_valid = self._check_convergence(left_gaze, right_gaze)

            # 동공 크기 대칭성
            pupil_size_ratio = min(left_pupil['radius'], right_pupil['radius']) / \
                              max(left_pupil['radius'], right_pupil['radius']) \
                              if left_pupil['radius'] > 0 and right_pupil['radius'] > 0 else 0.5

            # 점수 (불일치가 클수록 의심)
            gaze_score = min(gaze_diff * 2, 1.0)  # 시선 불일치
            convergence_score = 0.0 if convergence_valid else 0.7
            pupil_score = 1.0 - pupil_size_ratio

            fake_score = gaze_score * 0.4 + convergence_score * 0.3 + pupil_score * 0.3

            return {
                'score': float(np.clip(fake_score, 0, 1)),
                'gaze_difference': float(gaze_diff),
                'convergence_valid': convergence_valid,
                'pupil_size_ratio': float(pupil_size_ratio),
                'left_gaze': left_gaze,
                'right_gaze': right_gaze,
                'left_pupil': left_pupil,
                'right_pupil': right_pupil,
            }

        except Exception as e:
            logger.error(f"Gaze analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _locate_pupil(self, eye_roi: np.ndarray) -> Optional[Dict]:
        """동공 위치 탐지"""
        try:
            if eye_roi is None or eye_roi.size == 0:
                return None

            gray = cv2.cvtColor(eye_roi, cv2.COLOR_BGR2GRAY) if len(eye_roi.shape) == 3 else eye_roi
            h, w = gray.shape

            # 가우시안 블러 후 최소값 탐색
            blurred = cv2.GaussianBlur(gray, (7, 7), 0)

            # Hough 원 탐지
            circles = cv2.HoughCircles(
                blurred, cv2.HOUGH_GRADIENT, 1, 20,
                param1=50, param2=30,
                minRadius=max(2, min(h, w) // 10),
                maxRadius=min(h, w) // 3,
            )

            if circles is not None:
                circles = np.uint16(np.around(circles[0]))
                # 가장 중앙에 가까운 원
                center = np.array([w / 2, h / 2])
                best = min(circles, key=lambda c: np.linalg.norm(c[:2] - center))
                return {
                    'center': (float(best[0]) / w, float(best[1]) / h),
                    'radius': float(best[2]) / min(h, w),
                    'method': 'hough',
                }

            # 폴백: 최소 밝기 영역
            min_val, _, min_loc, _ = cv2.minMaxLoc(blurred)
            return {
                'center': (float(min_loc[0]) / w, float(min_loc[1]) / h),
                'radius': 0.1,
                'method': 'minima',
            }

        except Exception:
            return None

    def _estimate_gaze_direction(self, pupil: Dict,
                                  eye_shape: Tuple) -> Tuple[float, float]:
        """동공 위치로부터 시선 방향 추정"""
        cx, cy = pupil['center']
        # 상대 위치를 시선 각도로 변환
        gaze_h = (cx - 0.5) * 2  # -1 (왼쪽) ~ 1 (오른쪽)
        gaze_v = (cy - 0.5) * 2  # -1 (위) ~ 1 (아래)
        return (float(gaze_h), float(gaze_v))

    def _check_convergence(self, left_gaze: Tuple[float, float],
                            right_gaze: Tuple[float, float]) -> bool:
        """시선 수렴 각도 물리적 합리성 검증"""
        # 양안 시선은 수렴(같은 방향) 또는 약간 다를 수 있지만,
        # 완전히 반대 방향이면 물리적으로 불가능
        h_diff = abs(left_gaze[0] - right_gaze[0])
        v_diff = abs(left_gaze[1] - right_gaze[1])

        # 수평 시선 차이 허용 범위 (수렴으로 인한 차이는 0.3 이내)
        return h_diff < 0.5 and v_diff < 0.4


class IrisTextureAnalyzer:
    """
    홍채 텍스처 분석기

    합성 홍채의 미세 텍스처 이상 탐지
    """

    def analyze_iris(self, eye_roi: np.ndarray) -> Dict[str, Any]:
        """홍채 텍스처 분석"""
        if not CV2_AVAILABLE:
            return {'score': 0.5}

        try:
            gray = cv2.cvtColor(eye_roi, cv2.COLOR_BGR2GRAY) if len(eye_roi.shape) == 3 else eye_roi
            h, w = gray.shape

            if h < 10 or w < 10:
                return {'score': 0.5, 'error': 'eye region too small'}

            # 홍채 영역 추정 (동공 주변 환형 영역)
            center = (w // 2, h // 2)
            inner_r = min(h, w) // 8
            outer_r = min(h, w) // 3

            # 환형 마스크
            Y, X = np.ogrid[:h, :w]
            dist = np.sqrt((X - center[0])**2 + (Y - center[1])**2)
            iris_mask = (dist >= inner_r) & (dist <= outer_r)

            if iris_mask.sum() < 50:
                return {'score': 0.5, 'error': 'iris region too small'}

            iris_region = gray[iris_mask]

            # 텍스처 특성 분석
            # 1. LBP (Local Binary Pattern) 기반 텍스처
            lbp_score = self._compute_lbp_score(gray, iris_mask)

            # 2. Gabor 필터 응답
            gabor_score = self._compute_gabor_score(gray, iris_mask)

            # 3. 엔트로피 (자연 홍채는 높은 엔트로피)
            if len(iris_region) > 0:
                hist, _ = np.histogram(iris_region, bins=32, density=True)
                iris_entropy = float(-np.sum(hist[hist > 0] * np.log2(hist[hist > 0] + 1e-10)))
                # 정규화 (0~1)
                max_entropy = np.log2(32)
                norm_entropy = iris_entropy / max_entropy if max_entropy > 0 else 0.5
            else:
                norm_entropy = 0.5

            # 4. 방사형 대칭성 (실제 홍채는 방사형 패턴)
            radial_score = self._analyze_radial_symmetry(gray, center, inner_r, outer_r)

            # 낮은 텍스처 복잡도 → 합성 의심
            fake_score = (
                (1.0 - lbp_score) * 0.3 +
                (1.0 - gabor_score) * 0.25 +
                (1.0 - norm_entropy) * 0.25 +
                (1.0 - radial_score) * 0.2
            )

            return {
                'score': float(np.clip(fake_score, 0, 1)),
                'lbp_score': float(lbp_score),
                'gabor_score': float(gabor_score),
                'entropy': float(norm_entropy),
                'radial_symmetry': float(radial_score),
            }

        except Exception as e:
            logger.error(f"Iris texture analysis failed: {e}")
            return {'score': 0.5, 'error': str(e)}

    def _compute_lbp_score(self, gray: np.ndarray, mask: np.ndarray) -> float:
        """LBP 텍스처 복잡도"""
        try:
            h, w = gray.shape
            lbp = np.zeros_like(gray, dtype=np.uint8)

            # 단순 LBP (3x3)
            for i in range(1, h - 1):
                for j in range(1, w - 1):
                    center = gray[i, j]
                    code = 0
                    code |= (gray[i-1, j-1] >= center) << 7
                    code |= (gray[i-1, j] >= center) << 6
                    code |= (gray[i-1, j+1] >= center) << 5
                    code |= (gray[i, j+1] >= center) << 4
                    code |= (gray[i+1, j+1] >= center) << 3
                    code |= (gray[i+1, j] >= center) << 2
                    code |= (gray[i+1, j-1] >= center) << 1
                    code |= (gray[i, j-1] >= center) << 0
                    lbp[i, j] = code

            lbp_values = lbp[mask]
            if len(lbp_values) == 0:
                return 0.5

            # 고유 패턴 비율 (텍스처 복잡도)
            unique_ratio = len(np.unique(lbp_values)) / 256.0
            return float(unique_ratio)

        except Exception:
            return 0.5

    def _compute_gabor_score(self, gray: np.ndarray, mask: np.ndarray) -> float:
        """Gabor 필터 응답 기반 텍스처 분석"""
        try:
            responses = []
            for theta in np.arange(0, np.pi, np.pi / 4):
                kernel = cv2.getGaborKernel(
                    (11, 11), 4.0, theta, 10.0, 0.5, 0, ktype=cv2.CV_32F
                )
                filtered = cv2.filter2D(gray.astype(np.float32), cv2.CV_32F, kernel)
                if mask.any():
                    responses.append(float(np.std(filtered[mask])))

            if not responses:
                return 0.5

            # 높은 Gabor 응답 다양성 → 풍부한 텍스처
            response_std = np.std(responses) / (np.mean(responses) + 1e-8)
            return float(np.clip(response_std, 0, 1))

        except Exception:
            return 0.5

    def _analyze_radial_symmetry(self, gray: np.ndarray,
                                   center: Tuple[int, int],
                                   inner_r: int, outer_r: int) -> float:
        """방사형 대칭성 분석"""
        try:
            h, w = gray.shape

            # 각도별 프로파일 비교
            n_angles = 8
            profiles = []

            for angle_idx in range(n_angles):
                angle = 2 * np.pi * angle_idx / n_angles
                profile = []
                for r in range(inner_r, outer_r):
                    x = int(center[0] + r * np.cos(angle))
                    y = int(center[1] + r * np.sin(angle))
                    if 0 <= x < w and 0 <= y < h:
                        profile.append(float(gray[y, x]))
                if profile:
                    profiles.append(np.array(profile))

            if len(profiles) < 4:
                return 0.5

            # 대향 프로파일 상관관계 (0°-180°, 45°-225°, ...)
            correlations = []
            for i in range(len(profiles) // 2):
                j = i + len(profiles) // 2
                p1, p2 = profiles[i], profiles[j]
                min_len = min(len(p1), len(p2))
                if min_len > 3:
                    corr = float(np.corrcoef(p1[:min_len], p2[:min_len])[0, 1])
                    if not np.isnan(corr):
                        correlations.append(corr)

            return float(np.mean(correlations)) if correlations else 0.5

        except Exception:
            return 0.5


class GazeAnalyzer:
    """
    양안 불일치 종합 분석기 (메인 인터페이스)

    동공 반사광 + 시선 일관성 + 홍채 텍스처를 결합한 종합 분석
    """

    def __init__(self):
        self.eye_extractor = EyeRegionExtractor()
        self.specular_analyzer = CornealSpecularAnalyzer()
        self.gaze_analyzer = GazeConsistencyAnalyzer()
        self.iris_analyzer = IrisTextureAnalyzer()

        logger.info("GazeAnalyzer initialized")

    async def analyze_frame(self, frame: np.ndarray) -> GazeAnalysisResult:
        """단일 프레임 양안 분석"""
        import time
        start = time.time()

        result = GazeAnalysisResult()

        # 눈 영역 추출
        left_eye, right_eye, eye_meta = self.eye_extractor.extract_eyes(frame)

        if left_eye is None or right_eye is None:
            result.confidence = 0.0
            result.processing_time_ms = (time.time() - start) * 1000
            return result

        # 1. 동공 반사광 분석
        specular_result = self.specular_analyzer.analyze_specular(left_eye, right_eye)
        result.corneal_specular_score = specular_result.get('score', 0.5)

        # 2. 시선 일관성 분석
        gaze_result = self.gaze_analyzer.analyze_gaze(left_eye, right_eye)
        result.gaze_consistency_score = gaze_result.get('score', 0.5)
        if 'left_gaze' in gaze_result and 'right_gaze' in gaze_result:
            result.gaze_direction = gaze_result['left_gaze']

        # 3. 동공 크기 대칭성
        result.pupil_symmetry_score = gaze_result.get('pupil_size_ratio', 0.5)

        # 4. 홍채 텍스처 분석
        left_iris = self.iris_analyzer.analyze_iris(left_eye)
        right_iris = self.iris_analyzer.analyze_iris(right_eye)
        result.iris_texture_score = (
            left_iris.get('score', 0.5) + right_iris.get('score', 0.5)
        ) / 2

        result.left_eye_info = {
            'specular': specular_result.get('left_highlights', {}),
            'iris': left_iris,
        }
        result.right_eye_info = {
            'specular': specular_result.get('right_highlights', {}),
            'iris': right_iris,
        }

        # 종합 점수
        result.fake_probability = (
            result.corneal_specular_score * 0.35 +
            result.gaze_consistency_score * 0.25 +
            result.iris_texture_score * 0.25 +
            (1.0 - result.pupil_symmetry_score) * 0.15
        )

        result.confidence = abs(result.fake_probability - 0.5) * 2
        result.verdict = "FAKE" if result.fake_probability > 0.5 else "REAL"

        # 이상 탐지
        anomalies = []
        if result.corneal_specular_score > 0.7:
            anomalies.append({
                'type': 'specular_asymmetry',
                'severity': 'HIGH',
                'description': '양안 반사광 패턴 불일치',
                'score': result.corneal_specular_score,
            })
        if result.gaze_consistency_score > 0.6:
            anomalies.append({
                'type': 'gaze_inconsistency',
                'severity': 'MEDIUM',
                'description': '시선 방향 물리적 비합리성',
                'score': result.gaze_consistency_score,
            })
        if result.iris_texture_score > 0.6:
            anomalies.append({
                'type': 'iris_texture_anomaly',
                'severity': 'MEDIUM',
                'description': '홍채 텍스처 합성 의심',
                'score': result.iris_texture_score,
            })

        result.anomalies = anomalies
        result.processing_time_ms = (time.time() - start) * 1000

        return result

    async def analyze(self, frames: List[np.ndarray],
                      max_frames: int = 10) -> Dict[str, Any]:
        """
        다중 프레임 양안 분석

        Args:
            frames: 프레임 리스트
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
        else:
            sampled = frames

        # 분석
        results = []
        for frame in sampled:
            r = await self.analyze_frame(frame)
            if r.confidence > 0:
                results.append(r)

        if not results:
            return {'score': 0.5, 'verdict': 'UNCERTAIN', 'confidence': 0.0, 'error': 'no valid eye detections'}

        # 집계
        fake_probs = [r.fake_probability for r in results]
        weighted_score = float(np.mean(fake_probs))

        # 모든 이상 수집
        all_anomalies = []
        for r in results:
            all_anomalies.extend(r.anomalies)

        return {
            'score': weighted_score,
            'verdict': 'FAKE' if weighted_score > 0.5 else 'REAL',
            'confidence': float(abs(weighted_score - 0.5) * 2),
            'fake_probability': weighted_score,
            'corneal_specular_avg': float(np.mean([r.corneal_specular_score for r in results])),
            'gaze_consistency_avg': float(np.mean([r.gaze_consistency_score for r in results])),
            'iris_texture_avg': float(np.mean([r.iris_texture_score for r in results])),
            'pupil_symmetry_avg': float(np.mean([r.pupil_symmetry_score for r in results])),
            'anomalies': all_anomalies,
            'frames_analyzed': len(results),
            'frames_with_eyes': len(results),
            'per_frame_scores': [float(p) for p in fake_probs],
            'processing_time_ms': (time.time() - start) * 1000,
            'detector': 'gaze_analyzer_v3',
        }


async def create_gaze_analyzer() -> GazeAnalyzer:
    """양안 분석기 팩토리 함수"""
    analyzer = GazeAnalyzer()
    logger.info("GazeAnalyzer created")
    return analyzer
