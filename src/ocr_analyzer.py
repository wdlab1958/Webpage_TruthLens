"""
ocr_analyzer.py - LightOnOCR-2 기반 텍스트 추출 및 분석

텍스트 기반 딥페이크 탐지:
- 자막 조작 탐지
- 문서 위조 탐지
- 시간적 텍스트 일관성 검증
"""

import cv2
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
from loguru import logger

try:
    from paddleocr import PaddleOCR
    PADDLEOCR_AVAILABLE = True
except ImportError:
    logger.warning("PaddleOCR not installed. OCR features will be limited.")
    PADDLEOCR_AVAILABLE = False
    PaddleOCR = None


@dataclass
class TextRegion:
    """텍스트 영역 정보"""
    text: str
    bbox: List[List[int]]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
    confidence: float
    frame_idx: int
    timestamp: float
    
    def get_center(self) -> Tuple[int, int]:
        """텍스트 영역의 중심점 계산"""
        x_coords = [p[0] for p in self.bbox]
        y_coords = [p[1] for p in self.bbox]
        return (int(np.mean(x_coords)), int(np.mean(y_coords)))
    
    def get_area(self) -> float:
        """텍스트 영역의 면적 계산"""
        # Shoelace formula for polygon area
        x = [p[0] for p in self.bbox]
        y = [p[1] for p in self.bbox]
        return 0.5 * abs(sum(x[i]*y[i+1] - x[i+1]*y[i] for i in range(-1, len(x)-1)))


class OCRAnalyzer:
    """
    LightOnOCR-2 기반 텍스트 추출 및 분석
    
    PaddleOCR을 fallback으로 사용 (LightOnOCR-2 미설치 시)
    """
    
    def __init__(
        self,
        use_gpu: bool = True,
        lang: str = 'korean',
        det_db_thresh: float = 0.3,
        det_db_box_thresh: float = 0.5
    ):
        """
        Args:
            use_gpu: GPU 사용 여부
            lang: OCR 언어 ('korean', 'en', 'ch' 등)
            det_db_thresh: 텍스트 감지 임계값
            det_db_box_thresh: 박스 신뢰도 임계값
        """
        self.use_gpu = use_gpu
        self.lang = lang
        
        # PaddleOCR 초기화 (fallback)
        if PADDLEOCR_AVAILABLE:
            try:
                self.ocr = PaddleOCR(
                    use_angle_cls=True,
                    lang=lang,
                    use_gpu=use_gpu,
                    det_db_thresh=det_db_thresh,
                    det_db_box_thresh=det_db_box_thresh,
                    show_log=False
                )
                logger.info(f"PaddleOCR initialized: lang={lang}, gpu={use_gpu}")
            except Exception as e:
                logger.error(f"Failed to initialize PaddleOCR: {e}")
                self.ocr = None
        else:
            self.ocr = None
            logger.warning("OCR not available")
    
    def extract_text_from_image(
        self,
        image: np.ndarray,
        frame_idx: int = 0,
        timestamp: float = 0.0
    ) -> List[TextRegion]:
        """
        이미지에서 텍스트 추출
        
        Args:
            image: 입력 이미지 (numpy array)
            frame_idx: 프레임 인덱스
            timestamp: 타임스탬프 (초)
            
        Returns:
            추출된 텍스트 영역 리스트
        """
        if self.ocr is None:
            logger.warning("OCR not available")
            return []
        
        try:
            # OCR 실행
            result = self.ocr.ocr(image, cls=True)
            
            if not result or not result[0]:
                return []
            
            # TextRegion 객체로 변환
            text_regions = []
            for line in result[0]:
                bbox = line[0]
                text_info = line[1]
                text = text_info[0]
                confidence = text_info[1]
                
                text_region = TextRegion(
                    text=text,
                    bbox=bbox,
                    confidence=confidence,
                    frame_idx=frame_idx,
                    timestamp=timestamp
                )
                text_regions.append(text_region)
            
            logger.debug(f"Extracted {len(text_regions)} text regions from frame {frame_idx}")
            return text_regions
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return []
    
    def extract_text_from_video(
        self,
        video_path: str,
        sample_rate: int = 30,
        max_frames: Optional[int] = None
    ) -> Dict[int, List[TextRegion]]:
        """
        비디오에서 텍스트 추출 (프레임 샘플링)
        
        Args:
            video_path: 비디오 파일 경로
            sample_rate: 샘플링 간격 (N 프레임마다 1개 추출)
            max_frames: 최대 처리 프레임 수
            
        Returns:
            {frame_idx: [TextRegion, ...]} 딕셔너리
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Failed to open video: {video_path}")
            return {}
        
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        logger.info(f"Processing video: {total_frames} frames, {fps} fps")
        
        frame_texts = {}
        frame_idx = 0
        processed_count = 0
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            # 샘플링
            if frame_idx % sample_rate == 0:
                timestamp = frame_idx / fps
                text_regions = self.extract_text_from_image(frame, frame_idx, timestamp)
                
                if text_regions:
                    frame_texts[frame_idx] = text_regions
                
                processed_count += 1
                
                if max_frames and processed_count >= max_frames:
                    break
            
            frame_idx += 1
        
        cap.release()
        logger.info(f"Extracted text from {processed_count} frames")
        
        return frame_texts
    
    def analyze_text_consistency(
        self,
        frame_texts: Dict[int, List[TextRegion]]
    ) -> Dict[str, Any]:
        """
        프레임 간 텍스트 일관성 분석
        
        Args:
            frame_texts: 프레임별 텍스트 영역
            
        Returns:
            일관성 분석 결과
        """
        if not frame_texts:
            return {
                "consistent": True,
                "anomalies": [],
                "score": 1.0
            }
        
        anomalies = []
        
        # 1. 텍스트 위치 변화 분석
        text_positions = {}
        for frame_idx, regions in frame_texts.items():
            for region in regions:
                text = region.text.strip()
                if text not in text_positions:
                    text_positions[text] = []
                text_positions[text].append({
                    "frame": frame_idx,
                    "center": region.get_center(),
                    "area": region.get_area()
                })
        
        # 2. 비정상적인 위치 변화 감지
        for text, positions in text_positions.items():
            if len(positions) < 2:
                continue
            
            # 위치 변화량 계산
            centers = [p["center"] for p in positions]
            distances = []
            for i in range(len(centers) - 1):
                dist = np.sqrt(
                    (centers[i+1][0] - centers[i][0])**2 +
                    (centers[i+1][1] - centers[i][1])**2
                )
                distances.append(dist)
            
            # 평균 이동 거리
            avg_distance = np.mean(distances) if distances else 0
            max_distance = np.max(distances) if distances else 0
            
            # 비정상적인 점프 감지 (평균의 3배 이상)
            if max_distance > avg_distance * 3 and max_distance > 50:
                anomalies.append({
                    "type": "position_jump",
                    "text": text,
                    "max_distance": float(max_distance),
                    "avg_distance": float(avg_distance),
                    "severity": "MEDIUM"
                })
        
        # 3. 텍스트 크기 변화 분석
        for text, positions in text_positions.items():
            if len(positions) < 2:
                continue
            
            areas = [p["area"] for p in positions]
            area_changes = []
            for i in range(len(areas) - 1):
                change_ratio = abs(areas[i+1] - areas[i]) / (areas[i] + 1e-6)
                area_changes.append(change_ratio)
            
            max_change = np.max(area_changes) if area_changes else 0
            
            # 급격한 크기 변화 (50% 이상)
            if max_change > 0.5:
                anomalies.append({
                    "type": "size_change",
                    "text": text,
                    "max_change_ratio": float(max_change),
                    "severity": "LOW"
                })
        
        # 일관성 점수 계산
        consistency_score = 1.0 - min(len(anomalies) * 0.1, 0.9)
        
        return {
            "consistent": len(anomalies) == 0,
            "anomalies": anomalies,
            "score": consistency_score,
            "total_unique_texts": len(text_positions),
            "total_detections": sum(len(regions) for regions in frame_texts.values())
        }
    
    def detect_document_forgery(
        self,
        image: np.ndarray,
        text_regions: List[TextRegion]
    ) -> Dict[str, Any]:
        """
        문서 위조 탐지
        
        Args:
            image: 입력 이미지
            text_regions: 추출된 텍스트 영역
            
        Returns:
            위조 탐지 결과
        """
        if not text_regions:
            return {
                "is_forged": False,
                "confidence": 0.0,
                "findings": []
            }
        
        findings = []
        
        # 1. 폰트 일관성 분석 (간단한 버전)
        # 텍스트 영역의 높이 분포 분석
        heights = []
        for region in text_regions:
            y_coords = [p[1] for p in region.bbox]
            height = max(y_coords) - min(y_coords)
            heights.append(height)
        
        if len(heights) > 1:
            height_std = np.std(heights)
            height_mean = np.mean(heights)
            cv = height_std / (height_mean + 1e-6)  # Coefficient of variation
            
            # 높이 변동이 크면 의심
            if cv > 0.3:
                findings.append({
                    "type": "inconsistent_font_size",
                    "coefficient_variation": float(cv),
                    "severity": "MEDIUM"
                })
        
        # 2. 정렬 분석
        # 텍스트 영역의 Y 좌표 정렬 확인
        y_centers = [region.get_center()[1] for region in text_regions]
        if len(y_centers) > 2:
            # 연속된 텍스트의 Y 좌표 차이
            y_diffs = [abs(y_centers[i+1] - y_centers[i]) for i in range(len(y_centers)-1)]
            y_diff_std = np.std(y_diffs)
            
            # 정렬이 불규칙하면 의심
            if y_diff_std > 20:
                findings.append({
                    "type": "irregular_alignment",
                    "std_deviation": float(y_diff_std),
                    "severity": "LOW"
                })
        
        # 3. 신뢰도 점수 계산
        forgery_score = min(len(findings) * 0.3, 0.9)
        
        return {
            "is_forged": len(findings) > 0,
            "confidence": forgery_score,
            "findings": findings,
            "total_text_regions": len(text_regions)
        }
    
    def generate_markdown_output(
        self,
        text_regions: List[TextRegion]
    ) -> str:
        """
        추출된 텍스트를 마크다운 형식으로 변환
        
        Args:
            text_regions: 텍스트 영역 리스트
            
        Returns:
            마크다운 문자열
        """
        if not text_regions:
            return "No text detected."
        
        markdown = "# Extracted Text\n\n"
        
        # 타임스탬프별로 그룹화
        by_timestamp = {}
        for region in text_regions:
            ts = region.timestamp
            if ts not in by_timestamp:
                by_timestamp[ts] = []
            by_timestamp[ts].append(region)
        
        for timestamp in sorted(by_timestamp.keys()):
            regions = by_timestamp[timestamp]
            markdown += f"## Time: {timestamp:.2f}s\n\n"
            
            for region in regions:
                markdown += f"- **{region.text}** (confidence: {region.confidence:.2f})\n"
            
            markdown += "\n"
        
        return markdown


def create_ocr_analyzer(use_gpu: bool = True, lang: str = 'korean') -> OCRAnalyzer:
    """
    OCR 분석기 생성
    
    Args:
        use_gpu: GPU 사용 여부
        lang: OCR 언어
        
    Returns:
        OCRAnalyzer 인스턴스
    """
    return OCRAnalyzer(use_gpu=use_gpu, lang=lang)


if __name__ == "__main__":
    # 테스트
    analyzer = create_ocr_analyzer(use_gpu=False, lang='korean')
    
    # 샘플 이미지 생성 (테스트용)
    test_image = np.ones((480, 640, 3), dtype=np.uint8) * 255
    cv2.putText(test_image, "Test Text", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 3)
    
    # 텍스트 추출
    regions = analyzer.extract_text_from_image(test_image)
    print(f"Extracted {len(regions)} text regions")
    
    for region in regions:
        print(f"  - {region.text} (confidence: {region.confidence:.2f})")
    
    # 마크다운 출력
    markdown = analyzer.generate_markdown_output(regions)
    print("\n" + markdown)
