"""
main.py - TruthLens 딥페이크 탐지 메인 애플리케이션

LangGraph, CrewAI, Ollama를 통합한 멀티에이전트 딥페이크 탐지 시스템
"""
import asyncio
from pathlib import Path
from typing import TypedDict, Literal, Annotated, List, Dict, Any, Optional
from dataclasses import dataclass
import operator
import cv2
import numpy as np
from loguru import logger
import yaml

from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage

from biological_signal_detector import BiologicalSignalDetector
from ollama_client import get_ollama_manager
from vlm_analyzer import VLMAnalyzer, OpenCVFallbackAnalyzer
from av_sync_analyzer import AVSyncAnalyzer
from audit_logger import get_audit_logger
from c2pa_analyzer import get_c2pa_analyzer
from synthid_detector import get_synthid_detector
from forensic_tracker import get_forensic_tracker
from serialization_utils import convert_to_serializable, deep_convert_numpy_types
from error_tracker import get_error_tracker, safe_track_error
import time


# Legacy function kept for backward compatibility
# Use serialization_utils.convert_to_serializable instead
def _legacy_convert_to_serializable(obj):
    """numpy 타입을 Python 기본 타입으로 변환 (레거시 - 호환성 유지)"""
    return convert_to_serializable(obj)


# ============================================
# 상태 정의
# ============================================
class DetectionState(TypedDict):
    """탐지 파이프라인 상태"""
    # 입력
    media_path: str
    media_type: Literal["video", "audio", "image"]
    download_metadata: Optional[Dict[str, Any]]  # NEW: 다운로드 메타데이터

    # 전처리 결과
    frames: List[Any]
    audio_data: Dict[str, Any]
    face_regions: List[Any]
    metadata: Dict[str, Any]
    fps: float

    # 에이전트 분석 결과
    visual_result: Dict[str, Any]
    audio_result: Dict[str, Any]
    biological_result: Dict[str, Any]
    av_sync_result: Dict[str, Any]  # A/V sync analysis

    # NEW: 출처 추적 결과
    c2pa_result: Dict[str, Any]  # C2PA 콘텐츠 출처 분석
    synthid_result: Dict[str, Any]  # SynthID 워터마크 탐지
    forensic_result: Dict[str, Any]  # 디지털 포렌식 추적

    # 융합 및 최종 결과
    fusion_scores: Dict[str, float]
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float
    evidence: List[Dict[str, Any]]
    explanation: str
    tracking_report: str  # NEW: 유포자 추적 리포트

    # 메타
    errors: Annotated[List[str], operator.add]
    audit_log: Annotated[List[Dict], operator.add]


# ============================================
# 노드 함수들
# ============================================
async def preprocess_node(state: DetectionState) -> Dict:
    """미디어 전처리 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()

    try:
        logger.info(f"Preprocessing: {state['media_path']}")

        media_path = state["media_path"]
        media_type = state["media_type"]

        frames = []
        audio_data = {}
        fps = 30.0

        if media_type == "video":
            cap = cv2.VideoCapture(media_path)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)

            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                frames.append(frame)

            cap.release()

            # 오디오 추출 (librosa 사용)
            try:
                import librosa
                audio, sr = librosa.load(media_path, sr=16000)
                audio_data = {"waveform": audio, "sr": int(sr), "has_audio": True}
            except Exception as e:
                logger.warning(f"Audio extraction failed: {e}")
                audio_data = {"has_audio": False}

        elif media_type == "image":
            frame = cv2.imread(media_path)
            frames = [frame]

        elif media_type == "audio":
            import librosa
            audio, sr = librosa.load(media_path, sr=16000)
            audio_data = {"waveform": audio, "sr": int(sr), "has_audio": True}

        duration = time.time() - start_time
        logger.info(f"Loaded {len(frames)} frames at {fps} fps")
        error_tracker.log_node_execution("preprocess", "complete", duration)

        result = {
            **state,
            "frames": frames,
            "audio_data": audio_data,
            "fps": float(fps),
            "metadata": {
                "frame_count": int(len(frames)),
                "duration_sec": float(len(frames) / fps if fps > 0 else 0)
            },
            "audit_log": [{"stage": "preprocessing", "status": "complete"}]
        }

        return convert_to_serializable(result)

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "preprocess"}, "NODE_EXECUTION")
        raise


async def biological_analysis_node(state: DetectionState) -> Dict:
    """생체 신호 분석 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting biological signal analysis")

    if not state["frames"]:
        error_tracker.log_node_execution("biological", "skipped", 0)
        return convert_to_serializable({
            **state,
            "biological_result": {"skipped": True, "reason": "No frames"},
            "audit_log": [{"stage": "biological", "status": "skipped"}]
        })

    try:
        detector = BiologicalSignalDetector()
        fps = state.get("fps", 30.0)

        # 눈 깜빡임 분석 (이미 deep_convert_numpy_types 적용됨)
        blink_result = detector.analyze_eye_blinks(state["frames"], fps)

        # rPPG 심박 분석
        rppg_result = detector.extract_rppg_signal(state["frames"], fps)

        # 종합 검증 (이미 deep_convert_numpy_types 적용됨)
        all_results = {
            "eye_blink": blink_result,
            "rppg_analysis": rppg_result
        }
        validity = detector.verify_physiological_norms(all_results)

        biological_result = {
            "eye_blink": blink_result,
            "rppg": {
                "heart_rate": float(rppg_result.heart_rate),
                "hrv": float(rppg_result.hrv),
                "snr": float(rppg_result.snr),
                "is_valid": bool(rppg_result.is_valid)
            },
            "physiological_validity": validity,
            "fake_probability": float(1.0 - validity["confidence"])
        }

        duration = time.time() - start_time
        logger.info(f"Biological analysis complete: validity={validity['confidence']:.2f}")
        error_tracker.log_node_execution("biological", "complete", duration)

        return convert_to_serializable({
            **state,
            "biological_result": biological_result,
            "audit_log": [{"stage": "biological", "status": "complete"}]
        })

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "biological"}, "NODE_EXECUTION")
        logger.warning(f"Biological analysis failed: {e}, skipping")
        error_tracker.log_node_execution("biological", "failed", time.time() - start_time)
        return convert_to_serializable({
            **state,
            "biological_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"Biological analysis error: {str(e)}"],
            "audit_log": [{"stage": "biological", "status": "skipped", "error": str(e)}]
        })


async def visual_analysis_node(state: DetectionState) -> Dict:
    """시각적 분석 노드 (VLM 기반)"""
    logger.info("Starting visual analysis")

    if not state["frames"]:
        return {
            **state,
            "visual_result": {"skipped": True, "reason": "No frames"},
            "audit_log": [{"stage": "visual", "status": "skipped"}]
        }

    # Check if VLM is enabled (from state metadata)
    enable_vlm = state.get("metadata", {}).get("enable_vlm", True)

    if enable_vlm:
        try:
            # Use VLM analyzer
            ollama_manager = get_ollama_manager()
            vlm_analyzer = VLMAnalyzer(model_type="primary")

            vlm_result = await vlm_analyzer.analyze_frame_sequence(
                frames=state["frames"],
                num_samples=5,
                sample_strategy="uniform"
            )

            # Use VLM result primarily
            visual_result = vlm_result
            visual_result["method"] = "vlm"

            # UI에 필요한 OpenCV 메트릭 추가 계산
            frames = state["frames"]
            sample_indices = np.linspace(0, len(frames)-1, min(5, len(frames)), dtype=int)
            sample_frames = [frames[i] for i in sample_indices]

            fallback_analyzer = OpenCVFallbackAnalyzer()
            opencv_results = [fallback_analyzer.analyze_frame(frame) for frame in sample_frames]

            # UI 메트릭 계산
            laplacian_values = [r.get('laplacian_variance', 0) for r in opencv_results]
            average_laplacian = float(np.mean(laplacian_values)) if laplacian_values else 0.0

            face_detections = [r.get('has_face', False) for r in opencv_results]
            face_detection_rate = float(np.mean(face_detections)) if face_detections else 0.0

            # VLM 결과에 OpenCV 메트릭 추가
            visual_result["average_laplacian"] = average_laplacian
            visual_result["face_detection_rate"] = face_detection_rate
            visual_result["is_suspicious"] = (
                visual_result.get("fake_probability", 0.5) > 0.7 or
                average_laplacian < 50 or
                face_detection_rate < 0.3
            )

            logger.info(f"VLM analysis complete: fake_prob={vlm_result['fake_probability']:.3f}, "
                       f"laplacian={average_laplacian:.2f}, face_rate={face_detection_rate:.2%}")

        except Exception as e:
            logger.warning(f"VLM analysis failed, falling back to OpenCV: {e}")
            enable_vlm = False

    if not enable_vlm:
        # Fallback to OpenCV-based analysis
        frames = state["frames"]
        sample_indices = np.linspace(0, len(frames)-1, min(5, len(frames)), dtype=int)
        sample_frames = [frames[i] for i in sample_indices]

        fallback_analyzer = OpenCVFallbackAnalyzer()
        opencv_results = [fallback_analyzer.analyze_frame(frame) for frame in sample_frames]

        # Average results
        avg_fake_prob = np.mean([r['fake_probability'] for r in opencv_results])

        # UI에 필요한 메트릭 계산
        laplacian_values = [r.get('laplacian_variance', 0) for r in opencv_results]
        average_laplacian = float(np.mean(laplacian_values)) if laplacian_values else 0.0

        face_detections = [r.get('has_face', False) for r in opencv_results]
        face_detection_rate = float(np.mean(face_detections)) if face_detections else 0.0

        visual_result = {
            "face_anomalies": {"score": 5, "description": "OpenCV fallback analysis"},
            "fake_probability": avg_fake_prob,
            "method": "opencv_fallback",
            "average_laplacian": average_laplacian,      # UI 표시용
            "face_detection_rate": face_detection_rate,  # UI 표시용
            "is_suspicious": average_laplacian < 50 or face_detection_rate < 0.3,
            "opencv_metrics": {
                "laplacian_values": laplacian_values,
                "face_detections": face_detections,
                "average_blur": average_laplacian,
                **(opencv_results[0].get("opencv_metrics", {}) if opencv_results else {})
            }
        }

        logger.info(f"OpenCV analysis complete: fake_prob={avg_fake_prob:.3f}, "
                   f"laplacian={average_laplacian:.2f}, face_rate={face_detection_rate:.2%}")

    return convert_to_serializable({
        **state,
        "visual_result": visual_result,
        "audit_log": [{"stage": "visual", "status": "complete"}]
    })


async def audio_analysis_node(state: DetectionState) -> Dict:
    """오디오 분석 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting audio analysis")

    audio_data = state.get("audio_data", {})

    if not audio_data.get("has_audio"):
        error_tracker.log_node_execution("audio", "skipped", 0)
        return convert_to_serializable({
            **state,
            "audio_result": {"skipped": True, "reason": "No audio"},
            "audit_log": [{"stage": "audio", "status": "skipped"}]
        })

    try:
        import librosa

        audio = audio_data["waveform"]
        sr = audio_data["sr"]

        # 스펙트럼 특징 추출
        mfccs = librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=13)
        spectral_centroid = librosa.feature.spectral_centroid(y=audio, sr=sr)
        zcr = librosa.feature.zero_crossing_rate(audio)

        # 간단한 합성 음성 탐지 휴리스틱
        mfcc_std = float(np.mean(np.std(mfccs, axis=1)))
        zcr_std = float(np.std(zcr))
        spectral_mean = float(np.mean(spectral_centroid))

        # TTS는 일반적으로 더 균일한 특성을 가짐
        is_suspicious = bool(mfcc_std < 5.0 or zcr_std < 0.02)

        audio_result = {
            "mfcc_std": mfcc_std,
            "zcr_std": zcr_std,
            "spectral_centroid_mean": spectral_mean,
            "is_suspicious": is_suspicious,
            "fake_probability": 0.6 if is_suspicious else 0.3
        }

        duration = time.time() - start_time
        logger.info(f"Audio analysis complete: suspicious={is_suspicious}")
        error_tracker.log_node_execution("audio", "complete", duration)

        return convert_to_serializable({
            **state,
            "audio_result": audio_result,
            "audit_log": [{"stage": "audio", "status": "complete"}]
        })

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "audio"}, "NODE_EXECUTION")
        logger.warning(f"Audio analysis failed: {e}, skipping")
        error_tracker.log_node_execution("audio", "failed", time.time() - start_time)
        return convert_to_serializable({
            **state,
            "audio_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"Audio analysis error: {str(e)}"],
            "audit_log": [{"stage": "audio", "status": "skipped", "error": str(e)}]
        })


async def fusion_node(state: DetectionState) -> Dict:
    """멀티모달 융합 노드"""
    logger.info("Fusing multimodal results")
    
    # 가중치 설정
    weights = {
        "visual": 0.35,
        "audio": 0.25,
        "biological": 0.40
    }
    
    fusion_scores = {}
    total_weight = 0
    weighted_sum = 0
    
    # 시각적 분석 결과
    if visual := state.get("visual_result"):
        if not visual.get("skipped"):
            prob = visual.get("fake_probability", 0.5)
            fusion_scores["visual"] = prob
            weighted_sum += prob * weights["visual"]
            total_weight += weights["visual"]
            logger.info(f"Visual analysis: fake_prob={prob:.3f}, method={visual.get('method', 'unknown')}")
        else:
            logger.warning(f"Visual analysis skipped: {visual.get('reason', 'unknown')}")
            # 스킵된 경우 기본값 사용하지 않고 가중치도 제외
    else:
        logger.warning("No visual_result in state")
    
    # 오디오 분석 결과
    if audio := state.get("audio_result"):
        if not audio.get("skipped"):
            prob = audio.get("fake_probability", 0.5)
            fusion_scores["audio"] = prob
            weighted_sum += prob * weights["audio"]
            total_weight += weights["audio"]
            logger.info(f"Audio analysis: fake_prob={prob:.3f}, suspicious={audio.get('is_suspicious', False)}")
        else:
            logger.warning(f"Audio analysis skipped: {audio.get('reason', 'unknown')}")
    else:
        logger.warning("No audio_result in state")
    
    # 생체 신호 분석 결과
    if bio := state.get("biological_result"):
        if not bio.get("skipped"):
            prob = bio.get("fake_probability", 0.5)
            fusion_scores["biological"] = prob
            weighted_sum += prob * weights["biological"]
            total_weight += weights["biological"]
            validity = bio.get("physiological_validity", {})
            logger.info(f"Biological analysis: fake_prob={prob:.3f}, validity_confidence={validity.get('confidence', 0):.3f}")
        else:
            logger.warning(f"Biological analysis skipped: {bio.get('reason', 'unknown')}")
    else:
        logger.warning("No biological_result in state")
    
    # 최종 fake probability
    if total_weight > 0:
        final_prob = weighted_sum / total_weight
    else:
        logger.error("All analyses skipped or failed, using default probability")
        final_prob = 0.5
    
    fusion_scores["final"] = final_prob
    
    logger.info(f"Fusion complete: final_prob={final_prob:.3f}, fusion_scores={fusion_scores}")
    
    return {
        **state,
        "fusion_scores": fusion_scores,
        "audit_log": [{"stage": "fusion", "status": "complete", "final_prob": final_prob}]
    }


async def xai_node(state: DetectionState) -> Dict:
    """XAI 설명 생성 노드"""
    logger.info("Generating XAI explanation")
    
    # LLM을 사용한 설명 생성 (여기서는 간단한 템플릿 기반)
    fusion_scores = state.get("fusion_scores", {})
    bio_result = state.get("biological_result", {})
    visual_result = state.get("visual_result", {})
    
    explanations = []
    
    # 생체 신호 설명
    if bio_result and not bio_result.get("skipped"):
        if blink := bio_result.get("eye_blink"):
            if anomalies := blink.get("anomalies"):
                for anomaly in anomalies:
                    explanations.append(
                        f"[{anomaly['severity']}] {anomaly['description']}"
                    )
        
        if rppg := bio_result.get("rppg"):
            if not rppg.get("is_valid"):
                explanations.append(
                    f"[HIGH] 심박 신호 품질이 낮음 (SNR: {rppg.get('snr', 0):.2f}dB)"
                )
    
    # 시각적 분석 설명
    if visual_result and not visual_result.get("skipped"):
        if visual_result.get("is_suspicious"):
            explanations.append(
                "[MEDIUM] 영상 품질 또는 얼굴 검출에서 이상 징후 발견"
            )
    
    explanation_text = "\n".join(explanations) if explanations else "주요 이상 징후 없음"
    
    return {
        **state,
        "explanation": explanation_text,
        "audit_log": [{"stage": "xai", "status": "complete"}]
    }


async def verdict_node(state: DetectionState) -> Dict:
    """최종 판정 노드"""
    logger.info("Making final verdict")
    
    fusion_scores = state.get("fusion_scores", {})
    final_prob = fusion_scores.get("final", 0.5)
    
    # 판정 임계값
    if final_prob >= 0.65:
        verdict = "FAKE"
    elif final_prob <= 0.35:
        verdict = "REAL"
    else:
        verdict = "UNCERTAIN"
    
    # 신뢰도 계산
    confidence = abs(final_prob - 0.5) * 2
    
    # 증거 체인 구성
    evidence = []
    
    if bio := state.get("biological_result"):
        if not bio.get("skipped"):
            if anomalies := bio.get("eye_blink", {}).get("anomalies"):
                evidence.extend([
                    {"type": "biological", "finding": a["description"], "severity": a["severity"]}
                    for a in anomalies
                ])
    
    logger.info(f"Verdict: {verdict} (confidence: {confidence:.2f})")
    
    return {
        **state,
        "verdict": verdict,
        "confidence": confidence,
        "evidence": evidence,
        "audit_log": [{"stage": "verdict", "status": "complete", "result": verdict}]
    }


async def c2pa_analysis_node(state: DetectionState) -> Dict:
    """C2PA 콘텐츠 출처 분석 노드"""
    logger.info("Analyzing C2PA content provenance")

    try:
        analyzer = get_c2pa_analyzer()
        result = analyzer.analyze(state["media_path"])

        return {
            "c2pa_result": convert_to_serializable(result),
            "audit_log": [{"stage": "c2pa_analysis", "status": "complete"}]
        }
    except Exception as e:
        logger.error(f"C2PA analysis failed: {e}")
        return {
            "c2pa_result": {"error": str(e)},
            "errors": [f"C2PA analysis error: {str(e)}"],
            "audit_log": [{"stage": "c2pa_analysis", "status": "failed", "error": str(e)}]
        }


async def synthid_detection_node(state: DetectionState) -> Dict:
    """SynthID 워터마크 탐지 노드"""
    logger.info("Detecting SynthID watermarks")

    try:
        detector = get_synthid_detector()
        result = detector.detect(state["media_path"])

        return {
            "synthid_result": convert_to_serializable(result),
            "audit_log": [{"stage": "synthid_detection", "status": "complete"}]
        }
    except Exception as e:
        logger.error(f"SynthID detection failed: {e}")
        return {
            "synthid_result": {"error": str(e)},
            "errors": [f"SynthID detection error: {str(e)}"],
            "audit_log": [{"stage": "synthid_detection", "status": "failed", "error": str(e)}]
        }


async def forensic_tracking_node(state: DetectionState) -> Dict:
    """디지털 포렌식 추적 노드"""
    logger.info("Performing forensic tracking")

    try:
        tracker = get_forensic_tracker()
        download_meta = state.get("download_metadata")
        result = tracker.track(state["media_path"], download_metadata=download_meta)

        return {
            "forensic_result": convert_to_serializable(result),
            "audit_log": [{"stage": "forensic_tracking", "status": "complete"}]
        }
    except Exception as e:
        logger.error(f"Forensic tracking failed: {e}")
        return {
            "forensic_result": {"error": str(e)},
            "errors": [f"Forensic tracking error: {str(e)}"],
            "audit_log": [{"stage": "forensic_tracking", "status": "failed", "error": str(e)}]
        }


async def tracking_report_node(state: DetectionState) -> Dict:
    """유포자 추적 리포트 생성 노드"""
    logger.info("Generating tracking report")

    try:
        report_lines = ["# 🔍 딥페이크 유포자 추적 리포트\n"]

        # C2PA 분석
        if c2pa_result := state.get("c2pa_result"):
            analyzer = get_c2pa_analyzer()
            report_lines.append(analyzer.generate_report(c2pa_result))
            report_lines.append("\n---\n")

        # SynthID 탐지
        if synthid_result := state.get("synthid_result"):
            detector = get_synthid_detector()
            report_lines.append(detector.generate_report(synthid_result))
            report_lines.append("\n---\n")

        # 포렌식 추적
        if forensic_result := state.get("forensic_result"):
            tracker = get_forensic_tracker()
            report_lines.append(tracker.generate_report(forensic_result))
            report_lines.append("\n---\n")

        # 종합 평가
        report_lines.append("## 📊 종합 평가\n")

        # 추적 가능성 평가 (numpy 타입을 Python float로 변환)
        tracking_score = float(forensic_result.get("tracking_score", 0)) if forensic_result else 0.0
        has_c2pa = bool(c2pa_result.get("has_c2pa", False)) if c2pa_result else False
        has_watermark = bool(synthid_result.get("has_watermark", False)) if synthid_result else False

        report_lines.append(f"**추적 스코어**: {tracking_score:.1f}/100\n")

        if has_c2pa:
            report_lines.append("- ✅ C2PA 콘텐츠 인증 정보 존재\n")
        if has_watermark:
            report_lines.append("- ✅ AI 생성 워터마크 탐지\n")

        # 조치 권고
        report_lines.append("\n### 🎯 조치 권고\n")

        verdict = state.get("verdict", "UNCERTAIN")
        if verdict == "FAKE":
            if tracking_score >= 70:
                report_lines.append("1. **유포자 특정 가능**: 법적 조치를 위해 관련 기관에 신고 권장\n")
                report_lines.append("2. **증거 보존**: 파일 해시 및 메타데이터를 안전하게 보관\n")
                report_lines.append("3. **플랫폼 신고**: 원본 URL이 있는 경우 해당 플랫폼에 신고\n")
            elif tracking_score >= 40:
                report_lines.append("1. **부분적 추적 가능**: 추가 조사 필요\n")
                report_lines.append("2. **전문가 의뢰**: 디지털 포렌식 전문가에게 상세 분석 의뢰\n")
            else:
                report_lines.append("1. **추적 제한적**: 메타데이터가 제거되었거나 제한적\n")
                report_lines.append("2. **경각심 제고**: 해당 콘텐츠의 확산 방지에 주력\n")

        tracking_report = "\n".join(report_lines)

        return {
            "tracking_report": tracking_report,
            "audit_log": [{"stage": "tracking_report", "status": "complete"}]
        }

    except Exception as e:
        logger.error(f"Tracking report generation failed: {e}")
        return {
            "tracking_report": f"추적 리포트 생성 실패: {str(e)}",
            "errors": [f"Tracking report error: {str(e)}"],
            "audit_log": [{"stage": "tracking_report", "status": "failed", "error": str(e)}]
        }


# ============================================
# 라우팅 함수
# ============================================
def route_by_media_type(state: DetectionState) -> str:
    """미디어 타입에 따른 분석 에이전트 라우팅"""
    media_type = state["media_type"]

    # LangGraph conditional_edges는 단일 문자열을 기대함
    # 매핑 딕셔너리의 키를 반환
    return media_type  # "video", "audio", "image"


# ============================================
# 워크플로우 빌더
# ============================================
def build_detection_workflow() -> StateGraph:
    """딥페이크 탐지 워크플로우 구축"""
    
    workflow = StateGraph(DetectionState)
    
    # 노드 추가
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("visual", visual_analysis_node)
    workflow.add_node("audio", audio_analysis_node)
    workflow.add_node("biological", biological_analysis_node)
    workflow.add_node("fusion", fusion_node)
    workflow.add_node("xai", xai_node)
    workflow.add_node("verdict", verdict_node)

    # NEW: 추적 노드 추가
    workflow.add_node("c2pa_analysis", c2pa_analysis_node)
    workflow.add_node("synthid_detection", synthid_detection_node)
    workflow.add_node("forensic_tracking", forensic_tracking_node)
    workflow.add_node("tracking_report", tracking_report_node)

    # 엣지 정의
    workflow.add_edge(START, "preprocess")

    # 조건부 라우팅
    workflow.add_conditional_edges(
        "preprocess",
        route_by_media_type,
        {
            "video": "visual",  # 첫 번째 분석
            "audio": "audio",
            "image": "visual"
        }
    )

    # 비디오의 경우: visual → audio → biological → fusion
    # 오디오의 경우: audio → fusion (biological 건너뜀)
    # 이미지의 경우: visual → fusion (audio, biological 건너뜀)

    # Visual에서 조건부 라우팅
    def route_after_visual(state: DetectionState) -> str:
        if state["media_type"] == "video":
            return "audio"
        else:  # image
            return "fusion"

    workflow.add_conditional_edges("visual", route_after_visual, {"audio": "audio", "fusion": "fusion"})

    # Audio에서 조건부 라우팅
    def route_after_audio(state: DetectionState) -> str:
        if state["media_type"] == "video":
            return "biological"
        else:  # audio only
            return "fusion"

    workflow.add_conditional_edges("audio", route_after_audio, {"biological": "biological", "fusion": "fusion"})

    # Biological은 항상 fusion으로
    workflow.add_edge("biological", "fusion")

    # 융합 후 처리
    workflow.add_edge("fusion", "xai")
    workflow.add_edge("xai", "verdict")

    # NEW: verdict 후 추적 분석 (병렬 실행 가능한 노드들)
    workflow.add_edge("verdict", "c2pa_analysis")
    workflow.add_edge("c2pa_analysis", "synthid_detection")
    workflow.add_edge("synthid_detection", "forensic_tracking")
    workflow.add_edge("forensic_tracking", "tracking_report")
    workflow.add_edge("tracking_report", END)

    # checkpointer 비활성화: msgpack serialization 문제 해결
    # MemorySaver는 numpy 배열/오디오 데이터를 serialize할 수 없음
    return workflow.compile(checkpointer=None)


# ============================================
# 메인 탐지기 클래스
# ============================================
class TruthLensDeepfakeDetector:
    """TruthLens 딥페이크 탐지 시스템"""

    def __init__(self, max_file_size_mb: int = 500):
        self.workflow = build_detection_workflow()
        self.max_file_size_mb = max_file_size_mb
        logger.info("TruthLens DeepFake Detector initialized")

    def _validate_file(self, media_path: str) -> None:
        """파일 유효성 검증

        Args:
            media_path: 미디어 파일 경로

        Raises:
            FileNotFoundError: 파일이 존재하지 않음
            ValueError: 파일이 너무 크거나 유효하지 않음
        """
        path = Path(media_path)

        # 파일 존재 여부 확인
        if not path.exists():
            raise FileNotFoundError(f"파일을 찾을 수 없습니다: {media_path}")

        # 파일인지 확인 (디렉토리가 아닌)
        if not path.is_file():
            raise ValueError(f"유효한 파일이 아닙니다: {media_path}")

        # 파일 크기 확인
        file_size_mb = path.stat().st_size / (1024 * 1024)
        if file_size_mb > self.max_file_size_mb:
            raise ValueError(
                f"파일이 너무 큽니다: {file_size_mb:.1f}MB "
                f"(최대 {self.max_file_size_mb}MB)"
            )

        logger.info(f"File validated: {media_path} ({file_size_mb:.1f}MB)")

    def _detect_media_type(self, media_path: str) -> str:
        """파일 확장자로 미디어 타입 감지"""
        path = Path(media_path)
        ext = path.suffix.lower()

        video_exts = {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv'}
        audio_exts = {'.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a'}
        image_exts = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp'}

        if ext in video_exts:
            return "video"
        elif ext in audio_exts:
            return "audio"
        elif ext in image_exts:
            return "image"
        else:
            raise ValueError(
                f"지원하지 않는 파일 형식입니다: {ext}\n"
                f"지원 형식 - 비디오: {', '.join(video_exts)}, "
                f"오디오: {', '.join(audio_exts)}, "
                f"이미지: {', '.join(image_exts)}"
            )
    
    async def detect(
        self,
        media_path: str,
        media_type: str = "auto",
        download_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """딥페이크 탐지 실행

        Args:
            media_path: 미디어 파일 경로
            media_type: 미디어 타입 ("auto", "video", "audio", "image")
            download_metadata: URL 다운로드 메타데이터 (선택)

        Returns:
            탐지 결과 딕셔너리

        Raises:
            FileNotFoundError: 파일이 존재하지 않음
            ValueError: 파일이 유효하지 않음
            Exception: 분석 중 오류 발생
        """
        try:
            # 파일 검증
            self._validate_file(media_path)

            # 미디어 타입 자동 감지
            if media_type == "auto":
                media_type = self._detect_media_type(media_path)

            logger.info(f"Starting detection: {media_path} (type: {media_type})")

            initial_state: DetectionState = {
                "media_path": media_path,
                "media_type": media_type,
                "download_metadata": download_metadata,  # NEW
                "frames": [],
                "audio_data": {},
                "face_regions": [],
                "metadata": {},
                "fps": 30.0,
                "visual_result": {},
                "audio_result": {},
                "biological_result": {},
                "av_sync_result": {},  # NEW
                "c2pa_result": {},  # NEW
                "synthid_result": {},  # NEW
                "forensic_result": {},  # NEW
                "fusion_scores": {},
                "verdict": "UNCERTAIN",
                "confidence": 0.0,
                "evidence": [],
                "explanation": "",
                "tracking_report": "",  # NEW
                "errors": [],
                "audit_log": []
            }

            config = {"configurable": {"thread_id": f"detection_{hash(media_path)}"}}

            final_state = await self.workflow.ainvoke(initial_state, config)

            # 에러가 있는 경우 로깅
            if final_state.get("errors"):
                logger.warning(f"Errors during detection: {final_state['errors']}")

            return {
                "verdict": final_state["verdict"],
                "confidence": final_state["confidence"],
                "evidence": final_state["evidence"],
                "explanation": final_state["explanation"],
                "fusion_scores": final_state["fusion_scores"],
                "details": {
                    "visual": final_state.get("visual_result"),
                    "audio": final_state.get("audio_result"),
                    "biological": final_state.get("biological_result")
                },
                "tracking_report": final_state.get("tracking_report", ""),  # NEW
                "c2pa_result": final_state.get("c2pa_result", {}),  # NEW
                "synthid_result": final_state.get("synthid_result", {}),  # NEW
                "forensic_result": final_state.get("forensic_result", {}),  # NEW
                "errors": final_state.get("errors", [])
            }

        except (FileNotFoundError, ValueError) as e:
            # 파일 검증 오류는 그대로 전파
            logger.error(f"Validation error: {e}")
            raise
        except Exception as e:
            # 기타 오류는 로깅 후 재발생
            logger.error(f"Detection failed: {e}", exc_info=True)
            raise Exception(f"분석 중 오류가 발생했습니다: {str(e)}") from e


# ============================================
# CLI 인터페이스
# ============================================
async def main():
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python main.py <media_path> [media_type]")
        print("  media_type: auto, video, audio, image (default: auto)")
        sys.exit(1)
    
    media_path = sys.argv[1]
    media_type = sys.argv[2] if len(sys.argv) > 2 else "auto"
    
    detector = TruthLensDeepfakeDetector()
    result = await detector.detect(media_path, media_type)
    
    print("\n" + "="*60)
    print("TruthLens DeepFake Detection Result")
    print("="*60)
    print(f"\n판정: {result['verdict']}")
    print(f"신뢰도: {result['confidence']:.1%}")
    print(f"\n융합 점수:")
    for key, value in result['fusion_scores'].items():
        print(f"  - {key}: {value:.3f}")
    print(f"\n설명:\n{result['explanation']}")
    
    if result['evidence']:
        print(f"\n증거:")
        for ev in result['evidence']:
            print(f"  [{ev['severity']}] {ev['finding']}")


if __name__ == "__main__":
    asyncio.run(main())
