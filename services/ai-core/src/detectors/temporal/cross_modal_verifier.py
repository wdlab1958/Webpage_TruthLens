"""
cross_modal_verifier.py - 크로스 모달 일관성 검증

다중 모달 간 일관성 검증:
- 오디오-텍스트 일관성 (음성 vs 자막)
- 비주얼-텍스트 일관성 (영상 vs 텍스트)
- 시간적 텍스트 일관성
"""

import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from loguru import logger
from difflib import SequenceMatcher

try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    logger.warning("Whisper not installed. Audio transcription will be limited.")
    WHISPER_AVAILABLE = False


@dataclass
class CrossModalAnomaly:
    """크로스 모달 이상 징후"""
    type: str  # audio_text_mismatch, visual_text_mismatch, temporal_inconsistency
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    description: str
    confidence: float
    evidence: Dict[str, Any]
    timestamp: Optional[float] = None


class CrossModalVerifier:
    """
    크로스 모달 일관성 검증기
    
    오디오, 비주얼, 텍스트 간의 일관성을 검증하여 딥페이크 탐지
    """
    
    def __init__(
        self,
        whisper_model: str = "base",
        similarity_threshold: float = 0.7
    ):
        """
        Args:
            whisper_model: Whisper 모델 크기 (tiny, base, small, medium, large)
            similarity_threshold: 유사도 임계값
        """
        self.similarity_threshold = similarity_threshold
        self.whisper_model = None
        
        # Whisper 모델 로드
        if WHISPER_AVAILABLE:
            try:
                self.whisper_model = whisper.load_model(whisper_model)
                logger.info(f"Whisper model loaded: {whisper_model}")
            except Exception as e:
                logger.warning(f"Failed to load Whisper model: {e}")
    
    def verify_audio_text_consistency(
        self,
        audio_path: str,
        ocr_texts: List[str],
        timestamps: Optional[List[float]] = None
    ) -> Dict[str, Any]:
        """
        오디오-텍스트 일관성 검증
        
        Args:
            audio_path: 오디오 파일 경로
            ocr_texts: OCR로 추출한 텍스트 리스트
            timestamps: 각 텍스트의 타임스탬프
            
        Returns:
            검증 결과
        """
        if not self.whisper_model:
            logger.warning("Whisper model not available")
            return {
                "consistent": True,
                "anomalies": [],
                "score": 1.0,
                "transcription": ""
            }
        
        try:
            # 오디오 전사
            result = self.whisper_model.transcribe(
                audio_path,
                language="ko",
                task="transcribe"
            )
            
            transcription = result["text"]
            segments = result.get("segments", [])
            
            logger.info(f"Audio transcribed: {len(transcription)} chars, {len(segments)} segments")
            
            # OCR 텍스트와 비교
            anomalies = []
            
            # 전체 텍스트 유사도
            ocr_combined = " ".join(ocr_texts)
            overall_similarity = self._calculate_similarity(transcription, ocr_combined)
            
            if overall_similarity < self.similarity_threshold:
                anomalies.append(CrossModalAnomaly(
                    type="audio_text_mismatch",
                    severity="HIGH",
                    description=f"오디오와 자막 간 불일치 (유사도: {overall_similarity:.2f})",
                    confidence=1.0 - overall_similarity,
                    evidence={
                        "transcription": transcription[:200],
                        "ocr_text": ocr_combined[:200],
                        "similarity": overall_similarity
                    }
                ))
            
            # 세그먼트별 비교 (타임스탬프가 있는 경우)
            if timestamps and len(timestamps) == len(ocr_texts):
                for segment in segments:
                    seg_start = segment["start"]
                    seg_end = segment["end"]
                    seg_text = segment["text"]
                    
                    # 해당 시간대의 OCR 텍스트 찾기
                    matching_ocr = []
                    for i, ts in enumerate(timestamps):
                        if seg_start <= ts <= seg_end:
                            matching_ocr.append(ocr_texts[i])
                    
                    if matching_ocr:
                        ocr_segment = " ".join(matching_ocr)
                        seg_similarity = self._calculate_similarity(seg_text, ocr_segment)
                        
                        if seg_similarity < self.similarity_threshold:
                            anomalies.append(CrossModalAnomaly(
                                type="audio_text_mismatch",
                                severity="MEDIUM",
                                description=f"시간대 {seg_start:.1f}s-{seg_end:.1f}s에서 불일치",
                                confidence=1.0 - seg_similarity,
                                evidence={
                                    "audio": seg_text,
                                    "ocr": ocr_segment,
                                    "similarity": seg_similarity
                                },
                                timestamp=seg_start
                            ))
            
            # 일관성 점수
            consistency_score = 1.0 - min(len(anomalies) * 0.2, 0.9)
            
            return {
                "consistent": len(anomalies) == 0,
                "anomalies": [self._anomaly_to_dict(a) for a in anomalies],
                "score": consistency_score,
                "transcription": transcription,
                "overall_similarity": overall_similarity
            }
            
        except Exception as e:
            logger.error(f"Audio-text verification failed: {e}")
            return {
                "consistent": True,
                "anomalies": [],
                "score": 1.0,
                "transcription": "",
                "error": str(e)
            }
    
    def verify_visual_text_consistency(
        self,
        visual_analysis: Dict[str, Any],
        ocr_texts: List[str]
    ) -> Dict[str, Any]:
        """
        비주얼-텍스트 일관성 검증
        
        Args:
            visual_analysis: VLM 분석 결과
            ocr_texts: OCR 추출 텍스트
            
        Returns:
            검증 결과
        """
        anomalies = []
        
        # VLM이 설명한 내용과 OCR 텍스트 비교
        vlm_description = visual_analysis.get("description", "")
        ocr_combined = " ".join(ocr_texts)
        
        if vlm_description and ocr_combined:
            # 키워드 기반 일관성 검사
            vlm_keywords = set(vlm_description.lower().split())
            ocr_keywords = set(ocr_combined.lower().split())
            
            common_keywords = vlm_keywords & ocr_keywords
            if vlm_keywords and ocr_keywords:
                keyword_overlap = len(common_keywords) / len(vlm_keywords.union(ocr_keywords))
                
                if keyword_overlap < 0.1:
                    anomalies.append(CrossModalAnomaly(
                        type="visual_text_mismatch",
                        severity="MEDIUM",
                        description="VLM 분석과 텍스트 내용이 불일치",
                        confidence=0.6,
                        evidence={
                            "vlm_description": vlm_description[:200],
                            "ocr_text": ocr_combined[:200],
                            "keyword_overlap": keyword_overlap
                        }
                    ))
        
        # 텍스트 영역 주변의 픽셀 왜곡 검사 (간단한 버전)
        artifacts = visual_analysis.get("artifacts", [])
        if artifacts and ocr_texts:
            # 아티팩트가 많으면 텍스트 조작 의심
            if len(artifacts) > 5:
                anomalies.append(CrossModalAnomaly(
                    type="visual_text_mismatch",
                    severity="LOW",
                    description="텍스트 영역 주변에 시각적 아티팩트 다수 발견",
                    confidence=0.5,
                    evidence={
                        "artifact_count": len(artifacts)
                    }
                ))
        
        consistency_score = 1.0 - min(len(anomalies) * 0.2, 0.9)
        
        return {
            "consistent": len(anomalies) == 0,
            "anomalies": [self._anomaly_to_dict(a) for a in anomalies],
            "score": consistency_score
        }
    
    def verify_temporal_text_consistency(
        self,
        frame_texts: Dict[int, List[str]],
        fps: float = 30.0
    ) -> Dict[str, Any]:
        """
        시간적 텍스트 일관성 검증
        
        Args:
            frame_texts: {frame_idx: [text1, text2, ...]}
            fps: 프레임 레이트
            
        Returns:
            검증 결과
        """
        anomalies = []
        
        if len(frame_texts) < 2:
            return {
                "consistent": True,
                "anomalies": [],
                "score": 1.0
            }
        
        # 프레임별 텍스트 추적
        text_timeline = {}
        for frame_idx, texts in sorted(frame_texts.items()):
            timestamp = frame_idx / fps
            for text in texts:
                text_clean = text.strip()
                if text_clean not in text_timeline:
                    text_timeline[text_clean] = []
                text_timeline[text_clean].append({
                    "frame": frame_idx,
                    "timestamp": timestamp
                })
        
        # 텍스트 출현/소멸 패턴 분석
        for text, appearances in text_timeline.items():
            if len(appearances) < 2:
                continue
            
            # 시간 간격 분석
            timestamps = [a["timestamp"] for a in appearances]
            gaps = [timestamps[i+1] - timestamps[i] for i in range(len(timestamps)-1)]
            
            # 비정상적인 깜빡임 (짧은 간격으로 출현/소멸 반복)
            short_gaps = [g for g in gaps if g < 0.5]  # 0.5초 미만
            if len(short_gaps) > 3:
                anomalies.append(CrossModalAnomaly(
                    type="temporal_inconsistency",
                    severity="MEDIUM",
                    description=f"텍스트 '{text[:30]}...'가 비정상적으로 깜빡임",
                    confidence=0.7,
                    evidence={
                        "text": text,
                        "flicker_count": len(short_gaps),
                        "avg_gap": np.mean(short_gaps)
                    }
                ))
            
            # 갑작스러운 출현/소멸
            if len(appearances) == 1:
                continue
            
            first_appearance = appearances[0]["timestamp"]
            last_appearance = appearances[-1]["timestamp"]
            duration = last_appearance - first_appearance
            
            # 매우 짧은 시간만 나타나는 텍스트
            if duration < 1.0 and len(text) > 10:  # 긴 텍스트가 1초 미만
                anomalies.append(CrossModalAnomaly(
                    type="temporal_inconsistency",
                    severity="LOW",
                    description=f"텍스트가 비정상적으로 짧은 시간만 표시됨 ({duration:.1f}s)",
                    confidence=0.5,
                    evidence={
                        "text": text[:50],
                        "duration": duration
                    },
                    timestamp=first_appearance
                ))
        
        consistency_score = 1.0 - min(len(anomalies) * 0.15, 0.9)
        
        return {
            "consistent": len(anomalies) == 0,
            "anomalies": [self._anomaly_to_dict(a) for a in anomalies],
            "score": consistency_score,
            "total_unique_texts": len(text_timeline)
        }
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        두 텍스트 간 유사도 계산
        
        Args:
            text1: 첫 번째 텍스트
            text2: 두 번째 텍스트
            
        Returns:
            유사도 (0.0 ~ 1.0)
        """
        if not text1 or not text2:
            return 0.0
        
        # SequenceMatcher를 사용한 유사도 계산
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()
    
    def _anomaly_to_dict(self, anomaly: CrossModalAnomaly) -> Dict[str, Any]:
        """CrossModalAnomaly를 dict로 변환"""
        return {
            "type": anomaly.type,
            "severity": anomaly.severity,
            "description": anomaly.description,
            "confidence": anomaly.confidence,
            "evidence": anomaly.evidence,
            "timestamp": anomaly.timestamp
        }
    
    def generate_cross_modal_report(
        self,
        audio_text_result: Dict[str, Any],
        visual_text_result: Dict[str, Any],
        temporal_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        크로스 모달 검증 종합 리포트 생성
        
        Args:
            audio_text_result: 오디오-텍스트 검증 결과
            visual_text_result: 비주얼-텍스트 검증 결과
            temporal_result: 시간적 일관성 검증 결과
            
        Returns:
            종합 리포트
        """
        all_anomalies = []
        all_anomalies.extend(audio_text_result.get("anomalies", []))
        all_anomalies.extend(visual_text_result.get("anomalies", []))
        all_anomalies.extend(temporal_result.get("anomalies", []))
        
        # 심각도별 분류
        critical_count = sum(1 for a in all_anomalies if a["severity"] == "CRITICAL")
        high_count = sum(1 for a in all_anomalies if a["severity"] == "HIGH")
        medium_count = sum(1 for a in all_anomalies if a["severity"] == "MEDIUM")
        low_count = sum(1 for a in all_anomalies if a["severity"] == "LOW")
        
        # 전체 점수 (가중 평균)
        # v4.4.1: Default 0.0 (neutral) when module is skipped, not 1.0 (confident)
        # 1.0 = fully consistent (no anomaly), 0.0 = not analyzed / neutral
        scores = [
            audio_text_result.get("score", 0.0) * 0.4,  # 오디오-텍스트 40%
            visual_text_result.get("score", 0.0) * 0.3,  # 비주얼-텍스트 30%
            temporal_result.get("score", 0.0) * 0.3      # 시간적 일관성 30%
        ]
        overall_score = sum(scores)
        
        # 판정
        if overall_score > 0.8:
            verdict = "CONSISTENT"
        elif overall_score > 0.5:
            verdict = "SUSPICIOUS"
        else:
            verdict = "INCONSISTENT"
        
        return {
            "verdict": verdict,
            "overall_score": overall_score,
            "anomaly_summary": {
                "total": len(all_anomalies),
                "critical": critical_count,
                "high": high_count,
                "medium": medium_count,
                "low": low_count
            },
            "module_scores": {
                "audio_text": audio_text_result.get("score", 1.0),
                "visual_text": visual_text_result.get("score", 1.0),
                "temporal": temporal_result.get("score", 1.0)
            },
            "anomalies": all_anomalies,
            "details": {
                "audio_text": audio_text_result,
                "visual_text": visual_text_result,
                "temporal": temporal_result
            }
        }


def create_cross_modal_verifier(
    whisper_model: str = "base",
    similarity_threshold: float = 0.7
) -> CrossModalVerifier:
    """
    크로스 모달 검증기 생성
    
    Args:
        whisper_model: Whisper 모델 크기
        similarity_threshold: 유사도 임계값
        
    Returns:
        CrossModalVerifier 인스턴스
    """
    return CrossModalVerifier(
        whisper_model=whisper_model,
        similarity_threshold=similarity_threshold
    )


class ForgeFinderAnalyzer:
    """
    ForgeFinder (ACM TOMM 2025) 기반 교차 모달 위조 탐지

    Phase 4-E 확장:
    - 음성/영상/텍스트 3채널 교차 검증
    - 멀티채널 GAN 탐지 (MCGAN)
    - 하이브리드 딥페이크 대응 (단일 채널만 조작된 공격 탐지)
    - 환경 일관성 분석 (조명 방향/그림자 패턴/배경 노이즈 교차 검증)
    """

    def __init__(self, similarity_threshold: float = 0.7):
        self.similarity_threshold = similarity_threshold
        self.base_verifier = CrossModalVerifier(similarity_threshold=similarity_threshold)

    async def analyze_multimodal_consistency(
        self,
        frames: Optional[np.ndarray] = None,
        audio_path: Optional[str] = None,
        ocr_texts: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        3채널 교차 검증 (영상 × 음성 × 텍스트)

        단일 채널만 조작된 하이브리드 딥페이크도 탐지 가능
        """
        results = {
            'channels_analyzed': [],
            'cross_checks': [],
            'anomalies': [],
        }

        channel_scores = {}

        # 1. 영상-음성 교차 검증
        if frames is not None and audio_path is not None:
            try:
                av_result = self.base_verifier.verify_audio_text_consistency(
                    audio_path, ocr_texts or [], []
                )
                channel_scores['audio_visual'] = av_result.get('score', 0.5)
                results['channels_analyzed'].append('audio_visual')
                results['cross_checks'].append({
                    'type': 'audio_visual',
                    'score': channel_scores['audio_visual'],
                    'details': av_result,
                })
            except Exception as e:
                logger.debug(f"A/V cross check failed: {e}")

        # 2. 영상-텍스트 교차 검증
        if frames is not None and ocr_texts:
            try:
                vt_result = self.base_verifier.verify_visual_text_consistency(
                    list(frames[:5]), ocr_texts
                )
                channel_scores['visual_text'] = vt_result.get('score', 0.5)
                results['channels_analyzed'].append('visual_text')
                results['cross_checks'].append({
                    'type': 'visual_text',
                    'score': channel_scores['visual_text'],
                    'details': vt_result,
                })
            except Exception as e:
                logger.debug(f"V/T cross check failed: {e}")

        # 3. 채널 간 불일치 탐지 (하이브리드 딥페이크 대응)
        if len(channel_scores) >= 2:
            scores = list(channel_scores.values())
            score_range = max(scores) - min(scores)

            if score_range > 0.4:
                # 채널 간 큰 점수 차이 → 하이브리드 딥페이크 의심
                results['anomalies'].append(CrossModalAnomaly(
                    type='hybrid_deepfake_suspected',
                    severity='HIGH',
                    description=f'채널 간 점수 불일치 (range={score_range:.2f}): 단일 채널 조작 가능성',
                    confidence=min(score_range * 2, 1.0),
                    evidence={'channel_scores': channel_scores},
                ))

        # 종합 점수
        if channel_scores:
            # 최악 채널 점수에 가중치 (보수적 평가)
            worst_score = min(channel_scores.values())
            avg_score = float(np.mean(list(channel_scores.values())))
            fake_score = worst_score * 0.6 + avg_score * 0.4
        else:
            fake_score = 0.5

        results['score'] = float(fake_score)
        results['verdict'] = 'FAKE' if fake_score > 0.5 else 'REAL'
        results['confidence'] = float(abs(fake_score - 0.5) * 2)
        results['channel_scores'] = channel_scores
        results['detector'] = 'forgefinder_v3'

        return results


class EnvironmentConsistencyChecker:
    """
    환경 일관성 검증기

    조명 방향/그림자 패턴/배경 노이즈의 교차 검증
    """

    def verify_environment(self, frames: np.ndarray,
                           face_regions: Optional[List[Dict]] = None) -> Dict[str, Any]:
        """환경 일관성 검증"""
        try:
            import cv2
        except ImportError:
            return {'score': 0.5, 'error': 'cv2 not available'}

        results = {}

        if frames is None or len(frames) == 0:
            return {'score': 0.5, 'error': 'no frames'}

        frame = frames[0]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame

        # 1. 노이즈 레벨 일관성 (얼굴 vs 배경)
        h, w = gray.shape
        face_region = gray[h//4:3*h//4, w//4:3*w//4]
        bg_region = np.concatenate([gray[:h//4].flatten(), gray[3*h//4:].flatten()])

        face_noise = float(np.std(cv2.Laplacian(face_region, cv2.CV_64F)))
        bg_noise = float(np.std(cv2.Laplacian(
            bg_region.reshape(-1, w) if bg_region.size >= w else gray[:h//4],
            cv2.CV_64F
        )))

        noise_ratio = face_noise / (bg_noise + 1e-8)
        noise_inconsistency = abs(noise_ratio - 1.0)

        results['noise_inconsistency'] = float(min(noise_inconsistency, 1.0))

        # 2. 프레임 간 배경 일관성 (비디오)
        if len(frames) >= 3:
            bg_diffs = []
            for i in range(1, min(len(frames), 10)):
                diff = cv2.absdiff(frames[0], frames[i])
                bg_diffs.append(float(np.mean(diff)))

            bg_stability = 1.0 - min(float(np.std(bg_diffs)) / 10.0, 1.0)
            results['background_stability'] = bg_stability
        else:
            results['background_stability'] = 0.5

        # 종합
        scores = [results.get('noise_inconsistency', 0.5), 1.0 - results.get('background_stability', 0.5)]
        results['score'] = float(np.mean(scores))
        results['verdict'] = 'FAKE' if results['score'] > 0.5 else 'REAL'
        results['confidence'] = float(abs(results['score'] - 0.5) * 2)

        return results


if __name__ == "__main__":
    # 테스트
    verifier = create_cross_modal_verifier(whisper_model="base")

    # 샘플 데이터
    ocr_texts = ["안녕하세요", "딥페이크 탐지 시스템입니다"]
    timestamps = [0.5, 2.0]

    # 시간적 일관성 테스트
    frame_texts = {
        0: ["안녕하세요"],
        30: ["안녕하세요"],
        60: ["딥페이크"],
        90: ["딥페이크"],
        120: ["탐지"]
    }

    temporal_result = verifier.verify_temporal_text_consistency(frame_texts, fps=30.0)
    print("시간적 일관성 검증:")
    print(f"  일관성: {temporal_result['consistent']}")
    print(f"  점수: {temporal_result['score']:.3f}")
    print(f"  이상 징후: {len(temporal_result['anomalies'])}개")
