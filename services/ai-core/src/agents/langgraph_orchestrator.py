"""
main.py - TruthLens 딥페이크 탐지 메인 애플리케이션

LangGraph, CrewAI를 통합한 멀티에이전트 딥페이크 탐지 시스템
하이브리드 추론: Ollama (dev) ↔ vLLM (production) via INFERENCE_ENGINE env var
"""
import asyncio
import json
import tempfile
import pickle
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
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langchain_core.messages import HumanMessage

# ── WDLAB-LLMOps tracking ──────────────────────────────────────
try:
    import wdlab_llmops as wdlab

    wdlab_track = wdlab.track
except ImportError:
    wdlab = None

    def _noop_track(fn=None, **kw):
        return fn if fn else lambda f: f

    wdlab_track = _noop_track


class _NumpyJsonPlusSerializer(JsonPlusSerializer):
    """numpy 타입을 처리하는 확장 직렬화기 (LangGraph checkpoint용)

    LangGraph MemorySaver.put() → dumps_typed() → msgpack 경로에서
    numpy ndarray/scalar 가 모듈-레벨 _msgpack_default 에 도달하면
    TypeError 가 발생한다. 직렬화 전에 numpy 타입을 Python 기본 타입으로 변환.
    """

    def _default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.generic):
            return obj.item()
        return super()._default(obj)

    def dumps_typed(self, obj):
        from core.serialization_utils import convert_to_serializable
        return super().dumps_typed(convert_to_serializable(obj))

from detectors.biological.biological_signal_detector import BiologicalSignalDetector
from core.ollama_client import get_ollama_manager
from core.inference_client import get_current_engine
from detectors.visual.vlm_analyzer import VLMAnalyzer, OpenCVFallbackAnalyzer
from detectors.audio.av_sync_analyzer import AVSyncAnalyzer
from detectors.text.ocr_analyzer import create_ocr_analyzer
from detectors.text.text_forensics import create_text_forensics
from detectors.temporal.cross_modal_verifier import create_cross_modal_verifier
from core.module_result import (normalize_module_result, renormalize_weights, decide as _decide_v2,
                                evidence_from_ok_modules, clip_prob, STATUS_OK, STATUS_INSUFFICIENT)
from core.versioning import (PIPELINE_VERSION, FUSION_BASE_WEIGHTS, VERDICT_THRESHOLDS,
                             sha256_file, config_hash as _config_hash, model_versions as _model_versions,
                             model_generation as _model_generation, result_cache_key)
from core import result_cache as _result_cache
import os as _os
from core.audit_logger import get_audit_logger
from detectors.c2pa_analyzer import get_c2pa_analyzer
from detectors.synthid_detector import get_synthid_detector
from detectors.temporal.forensic_tracker import get_forensic_tracker
from core.serialization_utils import convert_to_serializable, deep_convert_numpy_types
from core.error_tracker import get_error_tracker, safe_track_error
from core.ontology_validator import get_ontology_validator
from agents.crewai_verdict import get_crewai_verdict_system, CREWAI_AVAILABLE
from agents.autogen_debate import get_autogen_debate_system, AUTOGEN_AVAILABLE

# Module #40: T-GD Enhanced Fingerprinter
try:
    from detectors.tgd_enhanced_detector import get_tgd_fingerprinter
    TGD_AVAILABLE = True
except ImportError:
    TGD_AVAILABLE = False
    logger.warning("T-GD module not available")

# P0/P1 Multi-Agent Frameworks (v4.0)
try:
    from agents.dspy_optimizer import get_dspy_optimizer, DSPY_AVAILABLE
except ImportError:
    DSPY_AVAILABLE = False
try:
    from agents.threat_knowledge_rag import get_threat_knowledge_rag, LLAMAINDEX_AVAILABLE
except ImportError:
    LLAMAINDEX_AVAILABLE = False
try:
    from agents.handoff_router import get_handoff_router, get_guardrail_system
    HANDOFF_AVAILABLE = True
except ImportError:
    HANDOFF_AVAILABLE = False
try:
    from agents.structured_output import get_structured_output_parser, get_structured_output_enforcer
    STRUCTURED_OUTPUT_AVAILABLE = True
except ImportError:
    STRUCTURED_OUTPUT_AVAILABLE = False
try:
    from agents.a2a_orchestrator import get_a2a_orchestrator, A2A_AVAILABLE
except ImportError:
    A2A_AVAILABLE = False

import time

# 프레임 제한: 30fps 기준 10초 = 생체신호 분석 최소 요구량
MAX_FRAMES = 300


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
    options: Dict[str, Any]  # 분석 옵션 (analysis_mode: rapid/standard/precise)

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

    # Phase 1 확장 분석 결과
    ocr_result: Dict[str, Any]  # OCR 텍스트 추출
    text_forensics_result: Dict[str, Any]  # 텍스트 포렌식
    cross_modal_result: Dict[str, Any]  # 크로스 모달 검증
    few_shot_result: Dict[str, Any]  # Few-shot learning 결과

    # NEW: 출처 추적 결과
    c2pa_result: Dict[str, Any]  # C2PA 콘텐츠 출처 분석
    synthid_result: Dict[str, Any]  # SynthID 워터마크 탐지
    forensic_result: Dict[str, Any]  # 디지털 포렌식 추적

    # 멀티에이전트 프레임워크 결과
    debate_result: Optional[Dict[str, Any]]    # AutoGen debate output
    crewai_verdict: Optional[Dict[str, Any]]   # CrewAI multi-expert output

    # 융합 및 최종 결과
    fusion_scores: Dict[str, float]
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float
    evidence: List[Dict[str, Any]]
    explanation: str
    tracking_report: str  # NEW: 유포자 추적 리포트

    # Module #40: T-GD Enhanced Detection
    tgd_result: Optional[Dict[str, Any]]  # T-GD 분석 결과 (Detection + Attribution + Fusion)

    # Phase 1: ModuleResult 표준 스키마 + VerdictV2
    module_results: Dict[str, Any]
    verdict_v2: str
    p_fake: float
    uncertainty: float
    insufficient_evidence: bool
    human_review_required: bool
    review_reason: str
    llm_opinion: Optional[Dict[str, Any]]
    input_sha256: str
    analysis_frame_indices: List[int]

    # 메타
    errors: Annotated[List[str], operator.add]
    audit_log: Annotated[List[Dict], operator.add]


# ============================================
# 노드 함수들
# ============================================
MIN_SAMPLED_FRAMES = int(_os.getenv("TRUTHLENS_MIN_SAMPLED_FRAMES", "32"))
VLM_FRAMES = int(_os.getenv("TRUTHLENS_VLM_FRAMES", "5"))


def select_analysis_frames(frames: List[np.ndarray], n: int) -> List[int]:
    """Phase 1-8 (H-07): deterministic frame selection = uniform grid ∪ top scene changes.

    Scene-change score = mean absolute difference between consecutive 32×32 grayscale
    thumbnails. No randomness → identical input gives identical indices.
    """
    total = len(frames)
    if total == 0:
        return []
    n = max(1, min(n, total))
    uniform = set(int(i) for i in np.linspace(0, total - 1, min(n, total), dtype=int))
    if total < 3 or n <= 2:
        return sorted(uniform)
    try:
        thumbs = []
        for f in frames:
            g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
            thumbs.append(cv2.resize(g, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32))
        diffs = [0.0] + [float(np.mean(np.abs(thumbs[i] - thumbs[i - 1]))) for i in range(1, total)]
        order = sorted(range(total), key=lambda i: (-diffs[i], i))
        k_scene = max(1, n // 3)
        scene = [i for i in order[:k_scene] if diffs[i] > 8.0]
        # keep size == n: replace the uniform points closest to each scene change
        chosen = set(uniform)
        for s_idx in scene:
            if s_idx in chosen:
                continue
            nearest = min(chosen, key=lambda u: abs(u - s_idx))
            chosen.discard(nearest)
            chosen.add(s_idx)
        return sorted(chosen)
    except Exception as e:
        logger.debug(f"Scene-change sampling fell back to uniform: {e}")
        return sorted(uniform)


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
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

            if total_frames > 0 and total_frames > MAX_FRAMES:
                # 긴 영상: np.linspace로 균일 샘플링하여 MAX_FRAMES개만 로드
                sample_indices = set(np.linspace(0, total_frames - 1, MAX_FRAMES, dtype=int))
                logger.info(f"Long video ({total_frames} frames), sampling {MAX_FRAMES} frames")
                for idx in range(total_frames):
                    ret, frame = cap.read()
                    if not ret:
                        break
                    if idx in sample_indices:
                        frames.append(frame)
            else:
                # 짧은 영상 또는 프레임 수 불명: 전체 프레임 로드
                while True:
                    ret, frame = cap.read()
                    if not ret:
                        break
                    frames.append(frame)
                    if len(frames) >= MAX_FRAMES:
                        logger.warning(f"Frame limit reached ({MAX_FRAMES}), stopping load")
                        break

            cap.release()

            # Resize large video frames for performance
            MAX_INPUT_DIM = 1920
            if frames and max(frames[0].shape[:2]) > MAX_INPUT_DIM:
                h, w = frames[0].shape[:2]
                scale = MAX_INPUT_DIM / max(h, w)
                new_size = (int(w * scale), int(h * scale))
                frames = [cv2.resize(f, new_size, interpolation=cv2.INTER_AREA) for f in frames]
                logger.info(f"Video frames resized: {w}x{h} → {new_size[0]}x{new_size[1]} ({len(frames)} frames)")

            # 오디오 추출 (librosa → FFmpeg 폴백)
            audio_data = {"has_audio": False}
            try:
                import librosa
                audio, sr = librosa.load(media_path, sr=16000)
                if audio is not None and len(audio) > 0:
                    audio_data = {"waveform": audio, "sr": int(sr), "has_audio": True}
                    logger.info(f"Audio extracted via librosa: {len(audio)} samples, sr={sr}")
            except Exception as e:
                logger.warning(f"Audio extraction via librosa failed: {e}")

            # FFmpeg 폴백: librosa가 실패하면 FFmpeg으로 WAV 추출 후 soundfile로 로드
            if not audio_data.get("has_audio"):
                try:
                    import subprocess, tempfile, os
                    wav_path = tempfile.mktemp(suffix=".wav")
                    ffmpeg_cmd = [
                        "ffmpeg", "-y", "-i", media_path,
                        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
                        wav_path
                    ]
                    proc = subprocess.run(ffmpeg_cmd, capture_output=True, timeout=60)
                    if proc.returncode == 0 and os.path.exists(wav_path) and os.path.getsize(wav_path) > 1000:
                        import soundfile as sf
                        audio_np, sr = sf.read(wav_path, dtype='float32')
                        if audio_np is not None and len(audio_np) > 0:
                            audio_data = {"waveform": audio_np, "sr": int(sr), "has_audio": True}
                            logger.info(f"Audio extracted via FFmpeg+soundfile: {len(audio_np)} samples, {len(audio_np)/sr:.1f}s")
                        else:
                            logger.warning("FFmpeg extracted WAV but soundfile returned empty audio")
                    else:
                        stderr_msg = proc.stderr.decode(errors='ignore')[-200:] if proc.stderr else "no stderr"
                        logger.warning(f"FFmpeg audio extraction failed (rc={proc.returncode}): {stderr_msg}")
                    # Cleanup temp WAV
                    if os.path.exists(wav_path):
                        os.unlink(wav_path)
                except Exception as e2:
                    logger.warning(f"FFmpeg audio fallback also failed: {e2}")

        elif media_type == "image":
            frame = cv2.imread(media_path)
            if frame is not None:
                # Resize large images (smartphones produce 8K+ photos)
                h, w = frame.shape[:2]
                MAX_INPUT_DIM = 1920
                if max(h, w) > MAX_INPUT_DIM:
                    scale = MAX_INPUT_DIM / max(h, w)
                    frame = cv2.resize(frame, (int(w * scale), int(h * scale)),
                                       interpolation=cv2.INTER_AREA)
                    logger.info(f"Image resized: {w}x{h} → {frame.shape[1]}x{frame.shape[0]}")
            frames = [frame] if frame is not None else []

        elif media_type == "audio":
            import librosa
            audio, sr = librosa.load(media_path, sr=16000)
            audio_data = {"waveform": audio, "sr": int(sr), "has_audio": True}

        duration = time.time() - start_time
        logger.info(f"Loaded {len(frames)} frames at {fps} fps")
        error_tracker.log_node_execution("preprocess", "complete", duration)

        return {
            "frames": frames,
            "audio_data": audio_data,  # Keep raw numpy waveform — do NOT serialize (loses large arrays)
            "fps": float(fps),
            "metadata": {
                "frame_count": int(len(frames)),
                "duration_sec": float(len(frames) / fps if fps > 0 else 0)
            },
            "audit_log": [{"stage": "preprocessing", "status": "complete"}],
            "analysis_frame_indices": select_analysis_frames(frames, max(MIN_SAMPLED_FRAMES, VLM_FRAMES)) if frames else [],
        }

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
        return {
            "biological_result": {"skipped": True, "reason": "No frames"},
            "audit_log": [{"stage": "biological", "status": "skipped"}]
        }

    try:
        detector = BiologicalSignalDetector()

        # If MediaPipe is unavailable, skip biological analysis entirely
        # instead of producing fake_probability=1.0 that pollutes fusion
        if detector.mp_face_mesh is None:
            duration = time.time() - start_time
            logger.warning("Biological analysis skipped: MediaPipe unavailable")
            error_tracker.log_node_execution("biological", "skipped", duration)
            return {
                "biological_result": {
                    "skipped": True,
                    "reason": "MediaPipe unavailable",
                    "eye_blink": {"anomalies": [{"type": "MEDIAPIPE_UNAVAILABLE",
                                                  "description": "MediaPipe not available",
                                                  "severity": "LOW"}]},
                },
                "audit_log": [{"stage": "biological", "status": "skipped",
                              "reason": "MediaPipe unavailable"}]
            }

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

        # v4.4.2: 생체 분석 신뢰도 기반 fake_probability 산출
        # validity["confidence"]가 낮은 것은 "FAKE"가 아니라 "분석 불가"를 의미할 수 있음
        # rPPG 실패(짧은 영상, 조명 불량, 스마트폰 촬영) + 깜빡임 표본 부족 → validity 낮음
        # 이를 "FAKE 의심"으로 전환하면 False Positive 발생
        bio_confidence = float(validity.get("confidence", 0.5))
        rppg_valid = bool(rppg_result.is_valid) if rppg_result else False
        rppg_snr = float(rppg_result.snr) if rppg_result else -100.0
        blink_valid = blink_result.get("is_valid", True) if isinstance(blink_result, dict) else True

        # rPPG 실패 원인 구분
        rppg_signal = rppg_result.signal if rppg_result else None
        rppg_not_sustained = (rppg_signal is not None and len(rppg_signal) > 0
                              and rppg_snr > -50 and not rppg_valid)
        rppg_insufficient = (rppg_snr <= -50)  # SNR=-100 = 프레임 부족

        if bio_confidence < 0.30 and rppg_not_sustained:
            # rPPG 신호 추출됐으나 지속 안 됨 → AI 생성 영상 의심 (FAKE 증거)
            bio_fake_prob = 0.65
            logger.info(f"Bio: rPPG not sustained (SNR={rppg_snr:.1f}dB) — "
                        f"possible AI-generated → bio_fake_prob={bio_fake_prob}")
        elif bio_confidence < 0.30 and rppg_insufficient:
            # 프레임 부족으로 rPPG 분석 불가 → 중립 (판단 불가)
            bio_fake_prob = 0.35
            logger.info(f"Bio analysis low confidence ({bio_confidence:.2f}), "
                        f"rPPG insufficient frames (SNR={rppg_snr:.1f}dB) → dampened to {bio_fake_prob}")
        elif bio_confidence < 0.30 and not rppg_valid:
            # 기타 rPPG 실패 → 중립
            bio_fake_prob = 0.40
            logger.info(f"Bio analysis low confidence ({bio_confidence:.2f}), "
                        f"rPPG invalid (SNR={rppg_snr:.1f}dB) → dampened to {bio_fake_prob}")
        elif bio_confidence < 0.50:
            # 중간 신뢰도 → 약한 의심만
            raw_bio_prob = float(1.0 - bio_confidence)
            bio_fake_prob = min(raw_bio_prob * 0.7 + 0.15, 0.60)  # 최대 0.60
            logger.info(f"Bio analysis moderate confidence ({bio_confidence:.2f}) → {bio_fake_prob:.2f}")
        else:
            # 높은 신뢰도 → 기존 로직 (cap at 0.75)
            raw_bio_prob = float(1.0 - bio_confidence)
            bio_fake_prob = min(raw_bio_prob, 0.75)

        # Phase 1-7 (H-04): sentinel SNR (-100/-999 dB == "could not compute") is NOT evidence.
        blink_insufficient = bool(isinstance(blink_result, dict) and blink_result.get("insufficient"))
        rppg_status = "INSUFFICIENT" if rppg_insufficient else ("OK" if rppg_valid else "LOW_QUALITY")
        bio_status = "INSUFFICIENT" if (rppg_insufficient and blink_insufficient) else "OK"
        biological_result = {
            "status": bio_status,
            "eye_blink": blink_result,
            "rppg": {
                "status": rppg_status,
                "heart_rate": float(rppg_result.heart_rate) if not rppg_insufficient else None,
                "hrv": float(rppg_result.hrv) if not rppg_insufficient else None,
                "snr": float(rppg_result.snr) if not rppg_insufficient else None,
                "snr_raw": float(rppg_result.snr),
                "is_valid": bool(rppg_result.is_valid),
                "signal": rppg_result.signal if rppg_result.signal is not None else [],
            },
            "physiological_validity": validity,
            "fake_probability": bio_fake_prob,
            "reason": ("rPPG not computable and blink sample insufficient"
                       if bio_status == "INSUFFICIENT" else ""),
        }

        duration = time.time() - start_time
        logger.info(f"Biological analysis complete: validity={validity['confidence']:.2f}")
        error_tracker.log_node_execution("biological", "complete", duration)

        return {
            "biological_result": convert_to_serializable(biological_result),
            "audit_log": [{"stage": "biological", "status": "complete"}]
        }

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "biological"}, "NODE_EXECUTION")
        logger.warning(f"Biological analysis failed: {e}, skipping")
        error_tracker.log_node_execution("biological", "failed", time.time() - start_time)
        return {
            "biological_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"Biological analysis error: {str(e)}"],
            "audit_log": [{"stage": "biological", "status": "skipped", "error": str(e)}]
        }


async def av_sync_analysis_node(state: DetectionState) -> Dict:
    """A/V 동기화 분석 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting A/V sync analysis")

    # Only for video with audio
    if state["media_type"] != "video" or not state.get("audio_data", {}).get("has_audio"):
        error_tracker.log_node_execution("av_sync", "skipped", 0)
        return {
            "av_sync_result": {"skipped": True, "reason": "Not video with audio"},
            "audit_log": [{"stage": "av_sync", "status": "skipped"}]
        }

    try:
        analyzer = AVSyncAnalyzer()
        result = analyzer.analyze(state["frames"], state["audio_data"], state["fps"])

        # Calibration: delay > 500ms is unreliable for smartphone videos
        # Real lip-sync delay is < 200ms; > 500ms indicates cross-correlation failure
        lip_delay = abs(result.get("lip_sync", result).get("delay_ms", 0))
        if lip_delay > 500:
            raw_prob = result.get("fake_probability", 0.5)
            dampened = raw_prob * 0.5 + 0.25  # Pull toward neutral (0.5)
            logger.warning(f"A/V sync delay={lip_delay:.0f}ms > 500ms — unreliable, "
                          f"dampening fake_prob {raw_prob:.3f} -> {dampened:.3f}")
            result["fake_probability"] = dampened
            result["_delay_unreliable"] = True

        duration = time.time() - start_time
        logger.info(f"A/V sync analysis complete: fake_prob={result.get('fake_probability', 0.5):.3f}")
        error_tracker.log_node_execution("av_sync", "complete", duration)

        return {
            "av_sync_result": convert_to_serializable(result),
            "audit_log": [{"stage": "av_sync", "status": "complete"}]
        }

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "av_sync"}, "NODE_EXECUTION")
        logger.warning(f"A/V sync analysis failed: {e}, skipping")
        error_tracker.log_node_execution("av_sync", "failed", time.time() - start_time)
        return {
            "av_sync_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"A/V sync analysis error: {str(e)}"],
            "audit_log": [{"stage": "av_sync", "status": "failed", "error": str(e)}]
        }


async def visual_analysis_node(state: DetectionState) -> Dict:
    """시각적 분석 노드 (VLM 기반)"""
    logger.info("Starting visual analysis")

    if not state["frames"]:
        return {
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

            _grid = state.get("analysis_frame_indices") or select_analysis_frames(state["frames"], max(MIN_SAMPLED_FRAMES, VLM_FRAMES))
            _vlm_idx = [_grid[int(i)] for i in np.linspace(0, len(_grid) - 1, min(VLM_FRAMES, len(_grid)), dtype=int)] if _grid else None
            vlm_result = await vlm_analyzer.analyze_frame_sequence(
                frames=state["frames"],
                num_samples=VLM_FRAMES,
                sample_strategy="uniform",
                frame_indices=_vlm_idx,
            )
            vlm_result["analysis_grid_size"] = len(_grid) if _grid else 0

            # Use VLM result primarily
            visual_result = vlm_result
            visual_result["method"] = "vlm"

            # UI에 필요한 OpenCV 메트릭 추가 계산 (Phase 1-8: 분석 그리드 전체, 최소 16 프레임)
            frames = state["frames"]
            sample_indices = (state.get("analysis_frame_indices") or
                              list(np.linspace(0, len(frames)-1, min(16, len(frames)), dtype=int)))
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

            # If all VLM frames failed, mark visual as degraded so fusion can adjust
            if vlm_result.get('_unanalyzed'):
                visual_result['_unanalyzed'] = True
                visual_result['confidence'] = 0.0
                logger.warning("VLM returned unanalyzed result — all frames failed/timed out")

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
        avg_fake_prob = float(np.mean([r['fake_probability'] for r in opencv_results]))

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

    return {
        "visual_result": convert_to_serializable(visual_result),
        "audit_log": [{"stage": "visual", "status": "complete"}]
    }


async def audio_analysis_node(state: DetectionState) -> Dict:
    """오디오 분석 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting audio analysis")

    audio_data = state.get("audio_data", {})

    if not audio_data.get("has_audio"):
        error_tracker.log_node_execution("audio", "skipped", 0)
        return {
            "audio_result": {"skipped": True, "reason": "No audio"},
            "audit_log": [{"stage": "audio", "status": "skipped"}]
        }

    try:
        audio = audio_data["waveform"]
        sr = audio_data["sr"]

        # 스펙트럼 특징 추출 (librosa → scipy/numpy 폴백)
        try:
            import librosa
            mfccs = librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=13)
            spectral_centroid = librosa.feature.spectral_centroid(y=audio, sr=sr)
            zcr = librosa.feature.zero_crossing_rate(audio)
            mfcc_std = float(np.mean(np.std(mfccs, axis=1)))
            zcr_std = float(np.std(zcr))
            spectral_mean = float(np.mean(spectral_centroid))
        except Exception:
            # scipy/numpy 기반 폴백 — librosa 없이 오디오 특징 추출
            from scipy.fft import rfft, rfftfreq
            from scipy.signal import stft

            audio_np = np.asarray(audio, dtype=np.float32)

            # Zero-crossing rate (프레임별)
            frame_len = 2048
            hop = 512
            n_frames = max(1, (len(audio_np) - frame_len) // hop + 1)
            zcr_values = []
            for i in range(n_frames):
                frame = audio_np[i * hop: i * hop + frame_len]
                zcr_val = np.sum(np.abs(np.diff(np.sign(frame)))) / (2 * len(frame))
                zcr_values.append(zcr_val)
            zcr_arr = np.array(zcr_values)
            zcr_std = float(np.std(zcr_arr))

            # Spectral centroid (주파수 무게 중심)
            _, _, Zxx = stft(audio_np, fs=sr, nperseg=2048, noverlap=1536)
            magnitudes = np.abs(Zxx)
            freqs = rfftfreq(2048, 1.0 / sr)[:magnitudes.shape[0]]
            centroid_vals = []
            for col in range(magnitudes.shape[1]):
                mag_col = magnitudes[:, col]
                total = np.sum(mag_col)
                if total > 0:
                    centroid_vals.append(float(np.sum(freqs * mag_col) / total))
            spectral_mean = float(np.mean(centroid_vals)) if centroid_vals else 0.0

            # MFCC 대체: mel filterbank 기반 간이 계산
            n_fft = 2048
            n_mels = 40
            n_mfcc = 13
            mel_freqs = np.linspace(0, 2595 * np.log10(1 + sr / 2 / 700), n_mels + 2)
            mel_freqs = 700 * (10 ** (mel_freqs / 2595) - 1)
            fft_freqs = rfftfreq(n_fft, 1.0 / sr)
            mel_matrix = np.zeros((n_mels, len(fft_freqs)))
            for m in range(n_mels):
                low, center, high = mel_freqs[m], mel_freqs[m + 1], mel_freqs[m + 2]
                for k, f in enumerate(fft_freqs):
                    if low <= f < center:
                        mel_matrix[m, k] = (f - low) / max(center - low, 1e-10)
                    elif center <= f < high:
                        mel_matrix[m, k] = (high - f) / max(high - center, 1e-10)

            # Compute mel spectrogram from STFT
            mel_spec = mel_matrix @ magnitudes
            mel_spec_log = np.log(mel_spec + 1e-10)
            # DCT for MFCC
            from scipy.fft import dct
            mfccs_fallback = dct(mel_spec_log, type=2, axis=0, norm='ortho')[:n_mfcc]
            mfcc_std = float(np.mean(np.std(mfccs_fallback, axis=1)))

            logger.info(f"Audio features via scipy fallback: mfcc_std={mfcc_std:.3f}, zcr_std={zcr_std:.4f}, spectral={spectral_mean:.1f}")

        # === 다중 스펙트럼 특징 기반 TTS/VC 탐지 (F1 정밀도 향상) ===
        audio_np = np.asarray(audio, dtype=np.float32) if not isinstance(audio, np.ndarray) else audio

        # Feature 1: MFCC 변동성 — TTS는 균일한 MFCC 패턴
        mfcc_score = np.clip(1.0 - mfcc_std / 8.0, 0, 1)  # std<8이면 의심

        # Feature 2: ZCR 변동성 — 합성 음성은 ZCR 변동이 작음
        zcr_score = np.clip(1.0 - zcr_std / 0.06, 0, 1)  # std<0.06이면 의심

        # Feature 3: Spectral Flatness (Wiener entropy) — TTS는 더 평탄한 스펙트럼
        try:
            from scipy.signal import stft as _stft
            _, _, Zxx_sf = _stft(audio_np, fs=sr, nperseg=2048, noverlap=1536)
            mag_sf = np.abs(Zxx_sf) + 1e-10
            geo_mean = np.exp(np.mean(np.log(mag_sf), axis=0))
            arith_mean = np.mean(mag_sf, axis=0)
            flatness = geo_mean / (arith_mean + 1e-10)
            spectral_flatness = float(np.mean(flatness))
        except Exception:
            spectral_flatness = 0.5

        # Feature 4: Spectral Rolloff — TTS는 고주파 에너지가 적음
        try:
            from scipy.signal import stft as _stft2
            _, _, Zxx_ro = _stft2(audio_np, fs=sr, nperseg=2048, noverlap=1536)
            mag_ro = np.abs(Zxx_ro)
            total_energy = np.sum(mag_ro, axis=0)
            cumsum_energy = np.cumsum(mag_ro, axis=0)
            rolloff_85 = []
            for col in range(mag_ro.shape[1]):
                if total_energy[col] > 0:
                    threshold = 0.85 * total_energy[col]
                    idx = np.searchsorted(cumsum_energy[:, col], threshold)
                    freq_hz = idx * sr / 4096.0
                    rolloff_85.append(freq_hz)
            spectral_rolloff = float(np.mean(rolloff_85)) if rolloff_85 else sr * 0.4
        except Exception:
            spectral_rolloff = sr * 0.4

        # Feature 5: Pitch stability — TTS는 피치가 과도하게 안정적
        try:
            frame_size = 2048
            hop = 512
            pitch_candidates = []
            for i in range(0, len(audio_np) - frame_size, hop):
                frame_chunk = audio_np[i:i + frame_size]
                if np.max(np.abs(frame_chunk)) > 0.01:
                    autocorr = np.correlate(frame_chunk, frame_chunk, mode='full')
                    autocorr = autocorr[len(autocorr) // 2:]
                    min_lag = int(sr / 500)  # 500Hz max
                    max_lag = int(sr / 60)   # 60Hz min
                    if max_lag < len(autocorr) and min_lag < max_lag:
                        search = autocorr[min_lag:max_lag]
                        if len(search) > 0:
                            peak = np.argmax(search) + min_lag
                            if autocorr[peak] > 0.3 * autocorr[0]:
                                pitch_candidates.append(sr / peak)
            if len(pitch_candidates) > 10:
                pitch_std = float(np.std(pitch_candidates))
                pitch_mean = float(np.mean(pitch_candidates))
                pitch_cv = pitch_std / max(pitch_mean, 1.0)  # 변동계수
                pitch_stability_score = np.clip(1.0 - pitch_cv / 0.15, 0, 1)  # CV<0.15면 의심
            else:
                pitch_stability_score = 0.5
        except Exception:
            pitch_stability_score = 0.5

        # Feature 6: 무음 구간 비율 — 자연 음성은 자연스러운 포즈가 있음
        silence_threshold = np.max(np.abs(audio_np)) * 0.02
        silence_ratio = float(np.sum(np.abs(audio_np) < silence_threshold) / max(len(audio_np), 1))

        # === 다중 특징 융합 → fake_probability ===
        fake_probability = np.clip(
            mfcc_score * 0.25 +
            zcr_score * 0.15 +
            spectral_flatness * 0.15 +           # 높을수록 합성 의심
            pitch_stability_score * 0.20 +         # 높을수록 합성 의심
            (1.0 - spectral_rolloff / (sr * 0.5)) * 0.10 +  # 롤오프 낮을수록 의심
            (0.5 - abs(silence_ratio - 0.15)) * 0.15,   # 무음 비율 극단적이면 의심
            0.05, 0.95
        )

        is_suspicious = bool(fake_probability > 0.45)

        audio_result = {
            "mfcc_std": mfcc_std,
            "zcr_std": zcr_std,
            "spectral_centroid_mean": spectral_mean,
            "spectral_flatness": spectral_flatness,
            "spectral_rolloff": spectral_rolloff,
            "pitch_stability": pitch_stability_score,
            "silence_ratio": silence_ratio,
            "is_suspicious": is_suspicious,
            "fake_probability": float(fake_probability),
            "feature_scores": {
                "mfcc": float(mfcc_score),
                "zcr": float(zcr_score),
                "flatness": float(spectral_flatness),
                "rolloff": float(spectral_rolloff),
                "pitch": float(pitch_stability_score),
            }
        }

        logger.info(
            f"Audio analysis: fake_prob={fake_probability:.3f}, mfcc={mfcc_std:.2f}, "
            f"zcr={zcr_std:.4f}, flatness={spectral_flatness:.3f}, "
            f"pitch_stability={pitch_stability_score:.3f}, rolloff={spectral_rolloff:.0f}Hz"
        )

        duration = time.time() - start_time
        logger.info(f"Audio analysis complete: suspicious={is_suspicious}, fake_prob={fake_probability:.3f}")
        error_tracker.log_node_execution("audio", "complete", duration)

        return {
            "audio_result": convert_to_serializable(audio_result),
            "audit_log": [{"stage": "audio", "status": "complete"}]
        }

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "audio"}, "NODE_EXECUTION")
        logger.warning(f"Audio analysis failed: {e}, skipping")
        error_tracker.log_node_execution("audio", "failed", time.time() - start_time)
        return {
            "audio_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"Audio analysis error: {str(e)}"],
            "audit_log": [{"stage": "audio", "status": "skipped", "error": str(e)}]
        }


async def ocr_text_forensics_node(state: DetectionState) -> Dict:
    """OCR 텍스트 추출 및 포렌식 분석 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting OCR + text forensics analysis")

    if not state.get("frames"):
        error_tracker.log_node_execution("ocr_text_forensics", "skipped", 0)
        return {
            "ocr_result": {"skipped": True, "reason": "No frames"},
            "text_forensics_result": {"skipped": True, "reason": "No frames"},
            "audit_log": [{"stage": "ocr_text_forensics", "status": "skipped"}]
        }

    try:
        ocr = create_ocr_analyzer()
        fps = state.get("fps", 30.0)

        # Extract text from sampled frames
        frames = state["frames"]
        sample_interval = max(1, len(frames) // 10)
        sampled_frames = frames[::sample_interval][:10]

        all_text_regions = []
        for i, frame in enumerate(sampled_frames):
            frame_idx = i * sample_interval
            timestamp = frame_idx / fps
            regions = ocr.extract_text_from_image(frame, frame_idx=frame_idx, timestamp=timestamp)
            all_text_regions.extend(regions)

        # Group texts by frame for consistency analysis
        grouped_texts = {}
        for region in all_text_regions:
            if region.frame_idx not in grouped_texts:
                grouped_texts[region.frame_idx] = []
            grouped_texts[region.frame_idx].append(region)

        # Consistency analysis
        consistency = ocr.analyze_text_consistency(grouped_texts)

        # Text forensics on extracted text
        forensics = create_text_forensics()
        all_text = " ".join([r.text for r in all_text_regions])
        findings = forensics.analyze_text(all_text) if all_text.strip() else []
        forgery_score = forensics.calculate_forgery_score(findings)

        # Combined fake_probability
        consistency_score = consistency.get("score", 1.0)
        fake_prob = 0.5 * (1.0 - consistency_score) + 0.5 * forgery_score

        ocr_result = {
            "text_regions": [{"text": r.text, "confidence": r.confidence,
                              "frame_idx": r.frame_idx, "timestamp": r.timestamp}
                             for r in all_text_regions],
            "total_regions": len(all_text_regions),
            "consistency": consistency,
            "fake_probability": float(fake_prob),
        }

        text_forensics_result = {
            "findings": [{"type": f.type, "severity": f.severity,
                          "description": f.description, "confidence": f.confidence}
                         for f in findings],
            "forgery_score": float(forgery_score),
        }

        duration = time.time() - start_time
        logger.info(f"OCR analysis complete: {len(all_text_regions)} regions, "
                    f"forgery_score={forgery_score:.3f}")
        error_tracker.log_node_execution("ocr_text_forensics", "complete", duration)

        return {
            "ocr_result": convert_to_serializable(ocr_result),
            "text_forensics_result": convert_to_serializable(text_forensics_result),
            "audit_log": [{"stage": "ocr_text_forensics", "status": "complete"}]
        }

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "ocr_text_forensics"}, "NODE_EXECUTION")
        logger.warning(f"OCR/text forensics failed: {e}, skipping")
        error_tracker.log_node_execution("ocr_text_forensics", "failed",
                                          time.time() - start_time)
        return {
            "ocr_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "text_forensics_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"OCR/text forensics error: {str(e)}"],
            "audit_log": [{"stage": "ocr_text_forensics", "status": "failed", "error": str(e)}]
        }


async def cross_modal_verification_node(state: DetectionState) -> Dict:
    """크로스 모달 일관성 검증 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting cross-modal verification")

    if state["media_type"] == "audio":
        error_tracker.log_node_execution("cross_modal", "skipped", 0)
        return {
            "cross_modal_result": {"skipped": True, "reason": "Audio-only media"},
            "audit_log": [{"stage": "cross_modal", "status": "skipped"}]
        }

    try:
        verifier = create_cross_modal_verifier()
        ocr_texts = [r["text"] for r in state.get("ocr_result", {}).get("text_regions", [])]

        # Audio-text consistency (if audio available)
        # v4.4.1: Default score 0.0 (neutral), not 1.0 which inflated cross_modal
        audio_text = {"consistent": True, "anomalies": [], "score": 0.0}
        if state.get("audio_data", {}).get("has_audio") and ocr_texts:
            audio_text = verifier.verify_audio_text_consistency(
                state["media_path"], ocr_texts
            )

        # Visual-text consistency
        visual_text = verifier.verify_visual_text_consistency(
            state.get("visual_result", {}), ocr_texts
        )

        # Temporal text consistency
        frame_texts = {}
        for region in state.get("ocr_result", {}).get("text_regions", []):
            fidx = region.get("frame_idx", 0)
            if fidx not in frame_texts:
                frame_texts[fidx] = []
            frame_texts[fidx].append(region.get("text", ""))

        temporal = verifier.verify_temporal_text_consistency(
            frame_texts, state.get("fps", 30.0)
        )

        # Generate report
        report = verifier.generate_cross_modal_report(audio_text, visual_text, temporal)

        duration = time.time() - start_time
        logger.info(f"Cross-modal verification complete: verdict={report.get('verdict')}")
        error_tracker.log_node_execution("cross_modal", "complete", duration)

        return {
            "cross_modal_result": convert_to_serializable(report),
            "audit_log": [{"stage": "cross_modal", "status": "complete"}]
        }

    except Exception as e:
        safe_track_error(e, {"state": state, "node": "cross_modal"}, "NODE_EXECUTION")
        logger.warning(f"Cross-modal verification failed: {e}, skipping")
        error_tracker.log_node_execution("cross_modal", "failed", time.time() - start_time)
        return {
            "cross_modal_result": {"skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"Cross-modal verification error: {str(e)}"],
            "audit_log": [{"stage": "cross_modal", "status": "failed", "error": str(e)}]
        }


async def few_shot_analysis_node(state: DetectionState) -> Dict:
    """Few-shot learning 기반 새 유형 딥페이크 적응 노드"""
    start_time = time.time()
    error_tracker = get_error_tracker()
    logger.info("Starting few-shot analysis")

    if not state.get("frames"):
        error_tracker.log_node_execution("few_shot", "skipped", 0)
        return {
            "few_shot_result": {"skipped": True, "reason": "No frames"},
            "audit_log": [{"stage": "few_shot", "status": "skipped"}]
        }

    try:
        from detectors.visual.few_shot_learner import FewShotLearner  # C-04: was a bare import that always failed
        learner = FewShotLearner()

        # Load saved prototypes if available
        proto_path = Path(__file__).parent.parent / "models" / "few_shot_prototypes.pkl"
        if proto_path.exists():
            learner.load_prototypes(str(proto_path))

        # Predict on sample frames
        frames = state["frames"]
        sample_frames = frames[::max(1, len(frames) // 5)][:5]
        predictions = [learner.predict_fake_probability(f) for f in sample_frames]
        avg_prob = float(np.mean(predictions)) if predictions else 0.5

        duration = time.time() - start_time
        logger.info(f"Few-shot analysis complete: avg_prob={avg_prob:.3f}")
        error_tracker.log_node_execution("few_shot", "complete", duration)

        return {
            "few_shot_result": convert_to_serializable({
                "fake_probability": avg_prob,
                "num_samples": len(predictions),
                "has_prototypes": bool(learner.prototypes),
            }),
            "audit_log": [{"stage": "few_shot", "status": "complete"}]
        }

    except Exception as e:
        logger.info(f"Few-shot analysis unavailable: {e}")
        error_tracker.log_node_execution("few_shot", "skipped", time.time() - start_time)
        return {
            "few_shot_result": {"skipped": True, "reason": str(e)},
            "audit_log": [{"stage": "few_shot", "status": "skipped"}]
        }


async def parallel_analysis_node(state: DetectionState) -> Dict:
    """Run visual/audio/biological/av_sync analyses concurrently via asyncio.gather.

    Replaces the LangGraph Send() fan-out/fan-in pattern to avoid
    INVALID_CONCURRENT_GRAPH_UPDATE on non-annotated state keys.
    Each analysis function is called directly; their partial-update dicts
    are merged into a single return dict for the graph.
    """
    media_type = state["media_type"]

    coroutines = []
    labels = []

    if media_type in ("video", "image"):
        coroutines.append(visual_analysis_node(state))
        labels.append("visual")
    if media_type in ("video", "audio"):
        coroutines.append(audio_analysis_node(state))
        labels.append("audio")
    if media_type == "video":
        coroutines.append(biological_analysis_node(state))
        labels.append("biological")
        coroutines.append(av_sync_analysis_node(state))
        labels.append("av_sync")

    if not coroutines:
        coroutines.append(visual_analysis_node(state))
        labels.append("visual")

    logger.info(f"Running parallel analysis: {labels}")
    results = await asyncio.gather(*coroutines, return_exceptions=True)

    # Merge all partial updates into a single return dict
    merged: Dict[str, Any] = {}
    audit_logs = []
    errors_list = []

    for label, result in zip(labels, results):
        if isinstance(result, Exception):
            logger.error(f"Analysis '{label}' raised exception: {result}")
            errors_list.append(f"{label} analysis error: {str(result)}")
            audit_logs.append({"stage": label, "status": "failed", "error": str(result)})
            continue

        if isinstance(result, dict):
            # Separate reducer-managed keys before merging
            if "audit_log" in result:
                audit_logs.extend(result.pop("audit_log"))
            if "errors" in result:
                errors_list.extend(result.pop("errors"))
            merged.update(result)

    audit_logs.append({"stage": "merge", "status": "complete"})
    merged["audit_log"] = audit_logs
    if errors_list:
        merged["errors"] = errors_list

    return convert_to_serializable(merged)


def _get_dynamic_fusion_weights(state: DetectionState) -> Dict[str, float]:
    """ADAG DER 결과에 기반한 동적 가중치 조정"""
    base_weights = {
        "visual": 0.25,
        "audio": 0.15,
        "biological": 0.30,
        "av_sync": 0.15,
        "few_shot": 0.10,
        "ocr_text": 0.05,
    }

    # Load latest DER results if available
    der_path = Path(__file__).parent.parent / "logs" / "der_results.json"
    if not der_path.exists():
        return base_weights

    try:
        with open(der_path, 'r') as f:
            der_data = json.load(f)

        # Lower DER → more reliable → increase weight
        # Higher DER → more vulnerable → decrease weight
        for module, weight_key in [("gan_fingerprint", "visual"),
                                    ("biological", "biological"),
                                    ("temporal", "av_sync")]:
            der = der_data.get(module, {}).get("detection_evasion_rate", 0)
            if der > 50:  # High vulnerability
                base_weights[weight_key] *= 0.7
            elif der > 30:
                base_weights[weight_key] *= 0.85

        # Normalize weights to sum to 1.0
        total = sum(base_weights.values())
        return {k: v / total for k, v in base_weights.items()}

    except Exception as e:
        logger.warning(f"Failed to load DER results: {e}")
        return base_weights


async def fusion_node(state: DetectionState) -> Dict:
    """멀티모달 융합 노드 (ontology gate integrated)"""
    logger.info("Fusing multimodal results")

    # Ontology pre-node gate check
    onto_validator = get_ontology_validator()
    gate_result = onto_validator.pre_node_check("fusion", state)
    if gate_result["violations"]:
        logger.warning(f"Ontology gate: {len(gate_result['violations'])} warning(s) for fusion node")
        for v in gate_result["violations"]:
            logger.warning(f"  [{v['severity']}] {v['rule_id']}: {v['message']}")

    # 동적 가중치 (ADAG DER 기반 조정)
    weights = _get_dynamic_fusion_weights(state)

    # v4.4.3: VLM 판별력 검증 — llama3.2-vision(10B Q4)는 AI 생성 콘텐츠에 대해
    # 일관되게 낮은 점수(0~2/10)를 반환하는 경향이 있음. VLM이 모든 프레임에
    # 비슷한 점수를 줬다면 판별력이 없으므로 가중치를 줄이고 다른 모달리티에 재분배.
    visual_result = state.get("visual_result", {})
    if visual_result and not visual_result.get("skipped"):
        vlm_prob = visual_result.get("fake_probability", 0.5)
        # VLM이 매우 낮은 점수(< 0.35)를 주면 → 판별력 없음 (llama3.2-vision 한계)
        # 모든 영상에 대해 0.2~0.3을 반환하므로 판별 근거로 사용할 수 없음
        if vlm_prob < 0.35:
            old_vis_w = weights["visual"]
            weights["visual"] = old_vis_w * 0.3
            freed = old_vis_w * 0.7
            weights["biological"] += freed * 0.6
            weights["audio"] += freed * 0.4
            logger.warning(f"VLM low discriminability (prob={vlm_prob:.3f}) "
                          f"→ visual weight {old_vis_w:.3f} → {weights['visual']:.3f}, "
                          f"redistributed {freed:.3f} to bio/audio")

    fusion_scores = {}
    total_weight = 0
    weighted_sum = 0

    # 분석 결과와 가중치 키 매핑
    analysis_map = [
        ("visual_result", "visual", "Visual"),
        ("audio_result", "audio", "Audio"),
        ("biological_result", "biological", "Biological"),
        ("av_sync_result", "av_sync", "A/V Sync"),
        ("few_shot_result", "few_shot", "Few-shot"),
    ]

    # Phase 1-1/1-2: normalize every node output to ModuleResult; only status=OK enters fusion.
    _input_hash = state.get("input_sha256", "")
    module_results = {}
    for state_key, weight_key, label in analysis_map:
        module_results[weight_key] = normalize_module_result(weight_key, state.get(state_key, {}), _input_hash)
    module_results["ocr_text"] = normalize_module_result("ocr_text", state.get("ocr_result", {}), _input_hash)
    module_results["cross_modal"] = normalize_module_result("cross_modal", state.get("cross_modal_result", {}), _input_hash)

    active_modules = []
    skipped_weight = 0.0
    for state_key, weight_key, label in analysis_map:
        result = state.get(state_key, {})
        mr = module_results[weight_key]
        if not mr.is_ok:
            logger.warning(f"{label} excluded from fusion: status={mr.status} ({mr.reason})")
            skipped_weight += weights.get(weight_key, 0.0)
        else:
            active_modules.append((state_key, weight_key, label, result))

    # Redistribute skipped weight proportionally among active modules
    if active_modules and skipped_weight > 0:
        active_total = sum(weights.get(wk, 0.0) for _, wk, _, _ in active_modules)
        if active_total > 0:
            for _, wk, _, _ in active_modules:
                weights[wk] += skipped_weight * (weights[wk] / active_total)

    for state_key, weight_key, label, result in active_modules:
        prob = result.get("fake_probability", 0.5)
        fusion_scores[weight_key] = prob
        weighted_sum += prob * weights.get(weight_key, 0.0)
        total_weight += weights.get(weight_key, 0.0)
        logger.info(f"{label} analysis: fake_prob={prob:.3f} (weight={weights.get(weight_key, 0.0):.3f})")

    # OCR/text forensics contribution (now available via ontology-corrected pipeline order)
    ocr_result = state.get("ocr_result", {}) if module_results["ocr_text"].is_ok else {}
    if ocr_result and not ocr_result.get("skipped"):
        ocr_prob = ocr_result.get("fake_probability", 0.5)
        fusion_scores["ocr_text"] = ocr_prob
        weighted_sum += ocr_prob * weights.get("ocr_text", 0.05)
        total_weight += weights.get("ocr_text", 0.05)
        logger.info(f"OCR/Text analysis: fake_prob={ocr_prob:.3f} (weight={weights.get('ocr_text', 0.05):.3f})")

    # Cross-modal verification contribution (H-06: INSUFFICIENT/SKIPPED never contributes)
    cross_modal_result = state.get("cross_modal_result", {}) if module_results["cross_modal"].is_ok else {}
    if cross_modal_result and not cross_modal_result.get("skipped"):
        cm_score = cross_modal_result.get("overall_score", 0.5)
        # Cross-modal anomalies boost suspicion toward FAKE
        cm_anomaly_count = cross_modal_result.get("anomaly_summary", {}).get("total", 0)
        cm_critical = cross_modal_result.get("anomaly_summary", {}).get("critical", 0)
        if cm_critical > 0:
            cm_boost = min(0.1 * cm_critical, 0.3)
            weighted_sum += cm_boost
            logger.info(f"Cross-modal: {cm_critical} critical anomalies, boost={cm_boost:.3f}")
        fusion_scores["cross_modal"] = float(cm_score)

    # ── v4.4.1: 오디오-영상 코히어런스 교차 검증 ──
    # 오디오 분석 결과와 립싱크 분석 결과가 모두 활성일 때,
    # 두 결과의 일관성을 검증하여 정밀도 향상
    audio_prob = fusion_scores.get("audio", None)
    av_sync_prob = fusion_scores.get("av_sync", None)
    coherence_adjustment = 0.0

    if audio_prob is not None and av_sync_prob is not None:
        visual_prob = fusion_scores.get("visual", None)
        bio_prob_fusion = fusion_scores.get("biological", None)

        # 두 모달리티 모두 FAKE를 가리키면 상호 보강 (coherence boost)
        if audio_prob > 0.5 and av_sync_prob > 0.5:
            coherence_adjustment = min(0.08, (audio_prob - 0.5) * (av_sync_prob - 0.5) * 0.8)
            logger.info(f"Audio-AV coherence boost: +{coherence_adjustment:.4f} "
                        f"(audio={audio_prob:.3f}, av_sync={av_sync_prob:.3f})")
        # A/V sync만 FAKE이고 다른 모달리티 REAL → outlier 감점
        elif av_sync_prob > 0.5 and audio_prob < 0.4:
            real_count = sum(1 for p in [audio_prob, visual_prob, bio_prob_fusion]
                            if p is not None and p < 0.4)
            if real_count >= 3:
                # 시각+음성+생체 모두 REAL → A/V sync는 방송 편집 FP, 강한 감점
                coherence_adjustment = -0.10
                logger.info(f"AV-sync strong outlier dampening: {coherence_adjustment:.4f} "
                            f"(all {real_count} other modalities REAL, av_sync={av_sync_prob:.3f})")
            elif real_count >= 2:
                coherence_adjustment = -0.06
                logger.info(f"AV-sync outlier dampening: {coherence_adjustment:.4f} "
                            f"({real_count} modalities strongly REAL, av_sync={av_sync_prob:.3f})")
            else:
                coherence_adjustment = -0.03
                logger.info(f"Audio-AV incoherence penalty: {coherence_adjustment:.4f}")

        # 시각 분석과 오디오 분석의 교차 검증
        if visual_prob is not None and visual_prob > 0.5 and audio_prob > 0.5:
            visual_audio_boost = min(0.05, (visual_prob - 0.5) * (audio_prob - 0.5) * 0.5)
            coherence_adjustment += visual_audio_boost
            logger.info(f"Visual-Audio coherence boost: +{visual_audio_boost:.4f}")

    # ── Max-preserving fusion (70/30) ──
    # Pure weighted average suppresses strong FAKE signals from a single modality.
    # v4.4.2: Consensus-adaptive max/avg blend
    # 모달리티 합의도에 따라 max 비중을 동적 조절
    # 다수가 FAKE(>0.5)이면 max 비중 높게, 소수만 FAKE이면 avg 비중 높게
    if total_weight > 0:
        weighted_avg = weighted_sum / total_weight
        all_probs = [result.get("fake_probability", 0.5)
                     for _, _, _, result in active_modules
                     if result and not result.get("skipped")]
        if ocr_result and not ocr_result.get("skipped"):
            all_probs.append(ocr_result.get("fake_probability", 0.5))
        raw_max = max(all_probs) if all_probs else weighted_avg

        # 합의도 계산: FAKE(>0.5) 비율
        n_suspicious = sum(1 for p in all_probs if p > 0.5)
        n_total = max(len(all_probs), 1)
        consensus_ratio = n_suspicious / n_total  # 0.0 ~ 1.0

        # 합의도 기반 max/avg 비율 결정
        # 전원 합의 → max 70%, 단독 의심 → max 30%
        max_weight = 0.30 + 0.40 * consensus_ratio  # 0.30 ~ 0.70
        avg_weight = 1.0 - max_weight

        final_prob = max_weight * raw_max + avg_weight * weighted_avg + coherence_adjustment
        final_prob = clip_prob(final_prob)  # Phase 1-6: [0.01, 0.99] — 1.0/0.0 are forbidden
        logger.info(f"Fusion: max={raw_max:.3f}, avg={weighted_avg:.3f}, "
                    f"consensus={n_suspicious}/{n_total}, blend={max_weight:.0%}/{avg_weight:.0%}, "
                    f"coherence={coherence_adjustment:+.4f} -> final={final_prob:.3f}")
    else:
        logger.error("All analyses skipped or failed, using default probability")
        final_prob = 0.5

    fusion_scores["final"] = float(final_prob)

    # Phase 1-2: coverage of base weights that actually contributed; below min_coverage
    # the verdict is INCONCLUSIVE with an explicit INSUFFICIENT_EVIDENCE flag.
    _, coverage = renormalize_weights(module_results, FUSION_BASE_WEIGHTS)
    fusion_scores["_coverage"] = float(coverage)
    fusion_scores["_insufficient_evidence"] = bool(coverage < VERDICT_THRESHOLDS["min_coverage"])
    _ok_ps = [m.p_fake for m in module_results.values() if m.is_ok]
    fusion_scores["_dispersion"] = float(np.std(_ok_ps)) if len(_ok_ps) > 1 else 0.0
    if fusion_scores["_insufficient_evidence"]:
        logger.warning(f"Fusion coverage {coverage:.2f} < {VERDICT_THRESHOLDS['min_coverage']} → INSUFFICIENT_EVIDENCE")

    # Track active modality count for confidence capping in verdict
    active_count = len(active_modules)
    if ocr_result and not ocr_result.get("skipped"):
        active_count += 1
    fusion_scores["_active_modality_count"] = active_count

    if active_count <= 1:
        logger.warning(f"Only {active_count} modality active — verdict confidence will be capped at 60%")

    # Ensure all fusion_scores are native Python floats (prevent numpy.float64 leak)
    fusion_scores = {k: float(v) if isinstance(v, (int, float)) or hasattr(v, 'item') else v
                     for k, v in fusion_scores.items()}

    # Build normalized weights dict (active modalities only) for ontology check
    active_weights = {wk: weights[wk] for _, wk, _, _ in active_modules if wk in weights}
    if ocr_result and not ocr_result.get("skipped"):
        active_weights["ocr_text"] = weights.get("ocr_text", 0.05)

    logger.info(f"Fusion complete: final_prob={final_prob:.3f}, active_modalities={active_count}, "
                f"weights_used={active_weights}")

    # Ontology post-node update + weight normalization check
    onto_validator.post_node_update("fusion", {"fusion_scores": fusion_scores})
    onto_validator.check_weight_normalization(active_weights)

    # Include ontology violations in audit log
    onto_summary = onto_validator.get_violations_summary()

    return convert_to_serializable({
        "fusion_scores": fusion_scores,
        "module_results": {k: v.as_dict() for k, v in module_results.items()},
        "audit_log": [{"stage": "fusion", "status": "complete", "final_prob": float(final_prob),
                       "active_modalities": active_count, "coverage": float(coverage),
                       "ontology_violations": onto_summary["total"]}]
    })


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
        if (blink := bio_result.get("eye_blink")) and not blink.get("insufficient"):
            blink_rate = blink.get("blink_rate_per_minute", 0)
            if blink.get("is_rate_normal") is False:
                explanations.append(
                    f"[HIGH] 눈 깜빡임 빈도 비정상 ({blink_rate:.1f}회/분, 정상: 15-20회/분)"
                )
            if not blink.get("is_duration_normal", True) and blink.get("blink_count", 0) > 0:
                explanations.append(
                    f"[MEDIUM] 눈 깜빡임 지속시간 비정상 ({blink.get('average_duration_ms', 0):.0f}ms)"
                )
            if anomalies := blink.get("anomalies"):
                for anomaly in anomalies:
                    explanations.append(
                        f"[{anomaly['severity']}] {anomaly['description']}"
                    )

        if (rppg := bio_result.get("rppg")) and rppg.get("status") != "INSUFFICIENT" and rppg.get("snr") is not None:
            if not rppg.get("is_valid"):
                explanations.append(
                    f"[MEDIUM] 심박 신호 품질이 낮거나 지속되지 않음 (SNR: {rppg.get('snr', 0):.2f}dB)"
                )
        elif rppg := bio_result.get("rppg"):
            explanations.append("[INFO] rPPG 심박 신호 산출 불가 (관측 길이/품질 부족) — 근거에서 제외")

        validity = bio_result.get("physiological_validity", {})
        if validity and not validity.get("is_valid", True):
            explanations.append(
                f"[HIGH] 생체신호 종합 검증 실패 (신뢰도: {validity.get('confidence', 0):.0%})"
            )

    # 시각적 분석 설명
    if visual_result and not visual_result.get("skipped"):
        if visual_result.get("is_suspicious"):
            explanations.append(
                "[MEDIUM] 영상 품질 또는 얼굴 검출에서 이상 징후 발견"
            )
        # VLM uniform score 경고
        vlm_detail = visual_result.get("vlm_detail", {})
        if vlm_detail.get("_score_uniformity", 1.0) < 0.5:
            explanations.append(
                "[MEDIUM] VLM 분석에서 균일한 점수 패턴 감지 — 분석 신뢰도 제한"
            )

    explanation_text = "\n".join(explanations) if explanations else "주요 이상 징후 없음"
    
    return convert_to_serializable({
        "explanation": explanation_text,
        "audit_log": [{"stage": "xai", "status": "complete"}]
    })


async def autogen_debate_node(state: DetectionState) -> Dict:
    """AutoGen 적대적 토론 노드 - 애매한 케이스에서 실행"""
    logger.info("Checking if adversarial debate is needed")
    start_time = time.time()

    try:
        debate_system = get_autogen_debate_system()
        fusion_scores = state.get("fusion_scores", {})

        if debate_system.should_debate(fusion_scores):
            logger.info("Ambiguous case detected, running AutoGen debate")
            debate_result = await debate_system.run_debate(state)
        else:
            debate_result = {"debate_skipped": True, "reason": "Scores not in ambiguous range"}

        duration = time.time() - start_time
        logger.info(f"AutoGen debate node completed in {duration:.2f}s")

        return convert_to_serializable({
            "debate_result": debate_result,
            "audit_log": [{"stage": "autogen_debate", "status": "complete",
                          "debated": not debate_result.get("debate_skipped", True)}]
        })

    except Exception as e:
        logger.warning(f"AutoGen debate failed: {e}")
        return convert_to_serializable({
            "debate_result": {"debate_skipped": True, "reason": f"Error: {str(e)}"},
            "errors": [f"AutoGen debate error: {str(e)}"],
            "audit_log": [{"stage": "autogen_debate", "status": "failed", "error": str(e)}]
        })


async def verdict_node(state: DetectionState) -> Dict:
    """최종 판정 노드 - CrewAI 다중 전문가 합의 또는 임계값 기반 폴백"""
    logger.info("Making final verdict")

    # Ontology pre-verdict check
    onto_validator = get_ontology_validator()
    gate = onto_validator.pre_node_check("make_verdict", state)
    if gate["violations"]:
        logger.warning(f"Ontology pre-verdict: {len(gate['violations'])} warning(s)")

    try:
        # P1: Guardrail — validate detection state consistency before verdict
        if STRUCTURED_OUTPUT_AVAILABLE:
            try:
                from agents.structured_output import DetectionStateValidator
                valid, issues = DetectionStateValidator.validate_state(state)
                if not valid:
                    logger.warning(f"State validation issues before verdict: {issues}")
            except Exception as e:
                logger.debug(f"State validation skipped: {e}")

        # P0: LlamaIndex RAG — Enhanced threat intelligence context
        rag_context = ""
        if LLAMAINDEX_AVAILABLE:
            try:
                rag = get_threat_knowledge_rag()
                rag_context = rag.get_rag_context_for_crewai(state)
                if rag_context:
                    logger.info(f"LlamaIndex RAG context provided ({len(rag_context)} chars)")
            except Exception as e:
                logger.debug(f"LlamaIndex RAG unavailable: {e}")

        # Fallback: Legacy RAG case search
        if not rag_context:
            try:
                from rag_case_search import RAGCaseSearch
                rag = RAGCaseSearch()
                fusion_scores = state.get("fusion_scores", {})
                query = (f"Deepfake detection case: fusion_score={fusion_scores.get('final', 0.5):.3f}, "
                         f"media_type={state['media_type']}, "
                         f"visual={fusion_scores.get('visual', 'N/A')}, "
                         f"audio={fusion_scores.get('audio', 'N/A')}")
                similar_cases = rag.search_similar(query, n_results=3)
                if similar_cases:
                    rag_context = "\n\n=== Similar Past Cases ===\n"
                    for case in similar_cases:
                        rag_context += f"- [dist={case['distance']:.3f}] {case['doc'][:200]}\n"
                    logger.info(f"Legacy RAG found {len(similar_cases)} similar cases")
            except Exception as e:
                logger.debug(f"RAG case search unavailable: {e}")

        crewai_system = get_crewai_verdict_system()
        _llm_decides = _os.getenv("TRUTHLENS_LLM_DECIDES", "0") in ("1", "true", "True")
        _llm_opinion_enabled = _os.getenv("TRUTHLENS_LLM_OPINION", "0") in ("1", "true", "True")
        if _llm_decides or _llm_opinion_enabled:
            crewai_result = await crewai_system.deliberate(state, rag_context=rag_context)
        else:
            # Deterministic evidence synthesis only (no LLM call) — Phase 1-4
            crewai_result = crewai_system._fallback_verdict(state)
            crewai_result["method"] = "threshold_fallback"

        verdict = crewai_result.get("verdict", "UNCERTAIN")
        confidence = crewai_result.get("confidence", 0.5)
        evidence = crewai_result.get("evidence", [])
        method = crewai_result.get("method", "unknown")
        fusion_scores = state.get("fusion_scores", {})

        # If AutoGen debate produced a verdict and CrewAI used fallback, consider debate result
        # v4.4.1: Added fake_prob consistency check to prevent FP from verdict/score mismatch
        debate_result = state.get("debate_result", {})
        if (not debate_result.get("debate_skipped", True)
                and method == "threshold_fallback"):
            debate_verdict = debate_result.get("verdict")
            debate_confidence = debate_result.get("confidence", 0.5)
            final_prob = float(fusion_scores.get("final", 0.5))

            # Verify verdict-score consistency — use adaptive threshold
            active_modality_count = int(fusion_scores.get("_active_modality_count", 6))
            fake_floor = 0.60 if active_modality_count <= 1 else 0.45
            verdict_consistent = True
            if debate_verdict == "FAKE" and final_prob < fake_floor:
                verdict_consistent = False
                logger.warning(f"Debate FAKE override blocked: fake_prob={final_prob:.3f} < {fake_floor} "
                             f"(modalities={active_modality_count})")
            elif debate_verdict == "REAL" and final_prob > 0.55:
                verdict_consistent = False
                logger.warning(f"Debate REAL override blocked: fake_prob={final_prob:.3f} too high for REAL")

            if verdict_consistent and debate_verdict and debate_confidence > confidence:
                logger.info(f"Using AutoGen debate verdict: {debate_verdict} over fallback: {verdict}")
                verdict = debate_verdict
                confidence = debate_confidence

        # Save case to RAG for future reference
        try:
            from rag_case_search import RAGCaseSearch
            rag = RAGCaseSearch()
            case_summary = (f"verdict={verdict}, confidence={confidence:.3f}, "
                           f"media_type={state['media_type']}, "
                           f"fusion_final={state.get('fusion_scores', {}).get('final', 0.5):.3f}")
            import hashlib
            case_id = hashlib.md5(f"{state['media_path']}_{time.time()}".encode()).hexdigest()[:16]
            rag.add_case(case_id, case_summary, {"verdict": verdict, "confidence": confidence})
        except Exception:
            pass

        # P1: Structured output validation via PydanticAI
        if STRUCTURED_OUTPUT_AVAILABLE:
            try:
                from agents.structured_output import DetectionStateValidator
                # Validate fusion scores normalization
                fusion_ok = DetectionStateValidator.validate_fusion_scores(
                    state.get("fusion_scores", {})
                )
                # Validate evidence chain completeness
                evidence_ok = DetectionStateValidator.validate_evidence_chain(evidence)
                if not fusion_ok:
                    logger.warning("Fusion scores validation failed — may be unnormalized")
                if not evidence_ok:
                    logger.debug("Evidence chain incomplete — some fields may be missing")
                logger.debug("Structured output validation completed")
            except Exception as e:
                logger.debug(f"Structured output validation skipped: {e}")

        # P1: Guardrail post-check on verdict output
        if HANDOFF_AVAILABLE:
            try:
                guardrail_sys = get_guardrail_system()
                gr_result = guardrail_sys.validate_verdict_output({
                    "verdict": verdict, "confidence": confidence, "evidence": evidence,
                    # written by xai_node, which runs before this node
                    **({"explanation": state["explanation"]} if state.get("explanation") else {}),
                })
                if not getattr(gr_result, 'passed', True):
                    logger.warning(f"Guardrail post-verdict: {getattr(gr_result, 'violations', [])}")
            except Exception as e:
                logger.debug(f"Guardrail post-check skipped: {e}")

        # P0: Auto-ingest case into LlamaIndex RAG for future reference
        if LLAMAINDEX_AVAILABLE:
            try:
                rag = get_threat_knowledge_rag()
                rag.ingest_analysis_case({
                    "verdict": verdict, "confidence": confidence,
                    "media_type": state["media_type"],
                    "fusion_scores": state.get("fusion_scores", {}),
                })
            except Exception:
                pass

        # ── Phase 1-4 / 1-6: the numeric path makes the decision ──────────────
        _mr = state.get("module_results", {}) or {}
        _ok_names = {k for k, v in _mr.items() if isinstance(v, dict) and v.get("status") == STATUS_OK and v.get("p_fake") is not None}
        numeric = _decide_v2(
            p_fake=float(fusion_scores.get("final", 0.5)),
            coverage=float(fusion_scores.get("_coverage", 0.0)),
            dispersion=float(fusion_scores.get("_dispersion", 0.0)),
            insufficient=bool(fusion_scores.get("_insufficient_evidence", False)),
        )
        llm_opinion = {
            "source": method,
            "verdict": verdict,
            "confidence": float(confidence) if confidence is not None else None,
            "debate": (state.get("debate_result") or {}).get("verdict"),
            "used_for_decision": bool(_llm_decides),
        }
        review_reason = ""
        if _llm_decides:
            # Explicit opt-in: keep legacy behaviour (LLM/CrewAI decides)
            final_verdict, final_conf = verdict, float(confidence)
            v2 = numeric["verdict_v2"]
        else:
            final_verdict, final_conf, v2 = numeric["verdict"], numeric["confidence"], numeric["verdict_v2"]
            if llm_opinion["verdict"] and llm_opinion["verdict"] not in ("UNCERTAIN", final_verdict):
                review_reason = (f"LLM opinion ({llm_opinion['source']}={llm_opinion['verdict']}) "
                                 f"conflicts with numeric verdict {final_verdict}")
            if llm_opinion["debate"] and llm_opinion["debate"] not in ("UNCERTAIN", final_verdict):
                review_reason = (review_reason + "; " if review_reason else "") + \
                    f"AutoGen debate={llm_opinion['debate']} conflicts with numeric verdict {final_verdict}"

        # Evidence may only come from OK modules (Exit Gate 1). Keyword/qualitative items keep their type.
        _type_to_module = {"visual": "visual", "audio": "audio", "biological": "biological",
                           "av_sync": "av_sync", "few_shot": "few_shot", "ocr": "ocr_text",
                           "ocr_text": "ocr_text", "cross_modal": "cross_modal"}
        filtered_evidence = []
        for i, ev in enumerate(evidence if isinstance(evidence, list) else []):
            if not isinstance(ev, dict):
                continue
            mod = _type_to_module.get(str(ev.get("type", "")).lower())
            if mod and mod in _mr and mod not in _ok_names:
                continue  # module not OK → its claims are not evidence
            item = dict(ev)
            item.setdefault("evidence_id", f"{mod or 'rule'}:{i}")
            item["module_status"] = (_mr.get(mod) or {}).get("status", "RULE") if mod else "RULE"
            filtered_evidence.append(item)
        # Module-native evidence (status-gated)
        from core.module_result import ModuleResult as _MR
        _objs = {k: _MR(**{kk: vv for kk, vv in v.items() if kk in _MR.__dataclass_fields__})
                 for k, v in _mr.items() if isinstance(v, dict)}
        filtered_evidence.extend(evidence_from_ok_modules(_objs))

        human_review = bool(review_reason) or numeric["insufficient_evidence"] or final_conf < 0.7
        if numeric["insufficient_evidence"] and not review_reason:
            review_reason = f"insufficient evidence coverage ({fusion_scores.get('_coverage', 0):.2f} < {VERDICT_THRESHOLDS['min_coverage']})"

        logger.info(f"Verdict: {final_verdict}/{v2} (p_fake={numeric['p_fake']:.3f}, "
                    f"confidence={final_conf:.2f}, coverage={fusion_scores.get('_coverage', 0):.2f}, "
                    f"method={'llm' if _llm_decides else 'numeric'}, llm_opinion={llm_opinion['verdict']})")

        return convert_to_serializable({
            "verdict": final_verdict,
            "verdict_v2": v2,
            "p_fake": numeric["p_fake"],
            "uncertainty": numeric["uncertainty"],
            "confidence": float(final_conf),
            "insufficient_evidence": numeric["insufficient_evidence"],
            "human_review_required": human_review,
            "review_reason": review_reason,
            "llm_opinion": llm_opinion,
            "evidence": filtered_evidence,
            "crewai_verdict": crewai_result,
            "audit_log": [{"stage": "verdict", "status": "complete",
                          "result": final_verdict, "verdict_v2": v2,
                          "method": "llm" if _llm_decides else "numeric_v2",
                          "llm_opinion": llm_opinion["verdict"]}]
        })

    except Exception as e:
        logger.error(f"Verdict node failed: {e}")
        # Ultimate fallback with widened thresholds (P2)
        fusion_scores = state.get("fusion_scores", {})
        final_prob = float(fusion_scores.get("final", 0.5))
        active_modality_count = int(fusion_scores.get("_active_modality_count", 6))
        fake_t = 0.62 if active_modality_count <= 1 else 0.55
        if final_prob >= fake_t:
            verdict = "FAKE"
        elif final_prob <= 0.30:
            verdict = "REAL"
        else:
            verdict = "UNCERTAIN"
        numeric = _decide_v2(final_prob, float(fusion_scores.get("_coverage", 0.0)),
                             float(fusion_scores.get("_dispersion", 0.0)),
                             bool(fusion_scores.get("_insufficient_evidence", False)))
        return convert_to_serializable({
            "verdict": numeric["verdict"],
            "verdict_v2": numeric["verdict_v2"],
            "p_fake": numeric["p_fake"],
            "uncertainty": numeric["uncertainty"],
            "confidence": numeric["confidence"],
            "insufficient_evidence": numeric["insufficient_evidence"],
            "human_review_required": True,
            "review_reason": f"verdict node error: {str(e)[:120]}",
            "llm_opinion": None,
            "evidence": [],
            "crewai_verdict": {"error": str(e)},
            "errors": [f"Verdict error: {str(e)}"],
            "audit_log": [{"stage": "verdict", "status": "failed", "error": str(e)}]
        })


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

        # T-GD Attribution 분석
        if tgd_result := state.get("tgd_result"):
            if not tgd_result.get("skipped") and not tgd_result.get("error"):
                report_lines.append("## Module #40: T-GD Attribution 분석\n")
                fusion = tgd_result.get("fusion", {})
                attribution = tgd_result.get("attribution", {})
                les = tgd_result.get("legal_evidence_score", 0)
                report_lines.append(f"**T-GD 판정**: {fusion.get('verdict', 'N/A')}\n")
                report_lines.append(f"**추정 생성 모델**: {attribution.get('attributed_model', 'Unknown')}\n")
                report_lines.append(f"**모델 패밀리**: {attribution.get('model_family', 'Unknown')}\n")
                report_lines.append(f"**Attribution 신뢰도**: {attribution.get('confidence', 0):.1%}\n")
                report_lines.append(f"**법적 증거력 점수(LES)**: {les:.1f}/100\n")
                if top_k := attribution.get("top_k_candidates", []):
                    report_lines.append("\n**Top-5 후보 모델:**\n")
                    for i, cand in enumerate(top_k[:5]):
                        report_lines.append(f"  {i+1}. {cand.get('name', 'Unknown')} ({cand.get('score', 0):.1%})\n")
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
# Module #40: T-GD Enhanced Detection 노드
# ============================================
async def tgd_analysis_node(state: DetectionState) -> Dict:
    """Module #40: T-GD Enhanced Fingerprinting 노드

    Dual-Head Architecture: Detection + Attribution + Fusion + LES
    기존 39모듈 결과와 앙상블하여 최종 판정 강화.
    """
    logger.info("Running Module #40: T-GD Enhanced Detection")
    start_time = time.time()

    if not TGD_AVAILABLE:
        logger.warning("T-GD module not available, skipping")
        return convert_to_serializable({
            "tgd_result": {"skipped": True, "reason": "T-GD module not available"},
            "audit_log": [{"stage": "tgd_analysis", "status": "skipped"}],
        })

    try:
        tgd = get_tgd_fingerprinter()
        frames = state.get("frames", [])

        if not frames:
            return convert_to_serializable({
                "tgd_result": {"skipped": True, "reason": "No frames available"},
                "audit_log": [{"stage": "tgd_analysis", "status": "skipped"}],
            })

        # 기존 모듈 결과를 legacy_results로 전달
        legacy_results = {
            "fusion_scores": state.get("fusion_scores", {}),
            "visual_result": state.get("visual_result", {}),
            "audio_result": state.get("audio_result", {}),
            "biological_result": state.get("biological_result", {}),
        }

        tgd_result = await tgd.analyze(frames, legacy_results=legacy_results)

        duration = time.time() - start_time
        logger.info(
            f"T-GD analysis complete: verdict={tgd_result.get('fusion', {}).get('verdict', 'N/A')}, "
            f"LES={tgd_result.get('legal_evidence_score', 0):.1f}, time={duration:.2f}s"
        )

        return convert_to_serializable({
            "tgd_result": tgd_result,
            "audit_log": [{
                "stage": "tgd_analysis",
                "status": "complete",
                "duration_s": round(duration, 2),
                "verdict": tgd_result.get("fusion", {}).get("verdict", "N/A"),
                "les": tgd_result.get("legal_evidence_score", 0),
            }],
        })

    except Exception as e:
        logger.error(f"T-GD analysis failed: {e}")
        return convert_to_serializable({
            "tgd_result": {"error": str(e)},
            "errors": [f"T-GD analysis error: {str(e)}"],
            "audit_log": [{"stage": "tgd_analysis", "status": "failed", "error": str(e)}],
        })


# ============================================
# 워크플로우 빌더
# ============================================
def _load_langgraph_config() -> Dict[str, Any]:
    """Load LangGraph configuration from agents_config.yaml."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        return config.get("langgraph", {})
    return {}


def build_detection_workflow(
    enable_checkpoint: bool = False,
    human_review: bool = False
) -> StateGraph:
    """딥페이크 탐지 워크플로우 구축

    Args:
        enable_checkpoint: MemorySaver 체크포인트 활성화
        human_review: Human-in-the-Loop 리뷰 활성화
    """

    workflow = StateGraph(DetectionState)

    # 분석 노드 추가
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("parallel_analysis", parallel_analysis_node)

    # 융합 노드
    workflow.add_node("few_shot", few_shot_analysis_node)
    workflow.add_node("fusion", fusion_node)

    # Phase 1 확장 분석 노드
    workflow.add_node("ocr_text_forensics", ocr_text_forensics_node)
    workflow.add_node("cross_modal", cross_modal_verification_node)

    # 멀티에이전트 노드
    workflow.add_node("autogen_debate", autogen_debate_node)
    workflow.add_node("xai", xai_node)
    workflow.add_node("make_verdict", verdict_node)

    # Module #40: T-GD Enhanced Detection
    workflow.add_node("tgd_analysis", tgd_analysis_node)

    # 추적 노드
    workflow.add_node("c2pa_analysis", c2pa_analysis_node)
    workflow.add_node("synthid_detection", synthid_detection_node)
    workflow.add_node("forensic_tracking", forensic_tracking_node)
    workflow.add_node("generate_tracking_report", tracking_report_node)

    # ============ 엣지 정의 (Ontology V-1/V-2 교정 적용) ============
    # 교정: OCR/CrossModal을 Fusion 앞으로 이동하여 StateKey 순서 위반 해소
    # 기존: parallel → few_shot → fusion → ocr → cross_modal → ...
    # 교정: parallel → few_shot → ocr → cross_modal → fusion → ...
    workflow.add_edge(START, "preprocess")

    # 병렬 분석 (asyncio.gather 기반 — LangGraph 팬아웃 대신 단일 노드)
    workflow.add_edge("preprocess", "parallel_analysis")
    workflow.add_edge("parallel_analysis", "few_shot")

    # OCR/CrossModal → Fusion (ontology-corrected order)
    workflow.add_edge("few_shot", "ocr_text_forensics")
    workflow.add_edge("ocr_text_forensics", "cross_modal")
    workflow.add_edge("cross_modal", "fusion")

    # fusion → autogen_debate → xai → verdict
    workflow.add_edge("fusion", "autogen_debate")
    workflow.add_edge("autogen_debate", "xai")
    workflow.add_edge("xai", "make_verdict")

    # verdict 후 T-GD 강화 분석 → 추적 분석
    workflow.add_edge("make_verdict", "tgd_analysis")
    workflow.add_edge("tgd_analysis", "c2pa_analysis")
    workflow.add_edge("c2pa_analysis", "synthid_detection")
    workflow.add_edge("synthid_detection", "forensic_tracking")
    workflow.add_edge("forensic_tracking", "generate_tracking_report")
    workflow.add_edge("generate_tracking_report", END)

    # ============ 컴파일 옵션 ============
    checkpointer = MemorySaver(serde=_NumpyJsonPlusSerializer()) if enable_checkpoint else None

    # Phase 2.7: Human-in-the-Loop
    interrupt_nodes = []
    if human_review:
        interrupt_nodes.append("make_verdict")

    return workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=interrupt_nodes if interrupt_nodes else None,
    )


# ============================================
# 메인 탐지기 클래스
# ============================================
def _model_swap_max_reruns() -> int:
    """F2: how many times detect() re-runs the pipeline when the model configuration changed
    during a run (TRUTHLENS_MODEL_SWAP_MAX_RERUNS, default 2, minimum 0)."""
    try:
        return max(0, int(_os.getenv("TRUTHLENS_MODEL_SWAP_MAX_RERUNS", "2")))
    except ValueError:
        return 2


def _model_swap_abstain_result(media_path: str, input_sha256: str, model_versions_now: Dict[str, Any],
                               cfg_hash: str, reruns: int) -> Dict[str, Any]:
    """F2: explicit abstention returned when every (re)run was overlapped by a model swap.

    It carries NO module output, score or evidence from the discarded runs — only the
    INCONCLUSIVE/UNCERTAIN verdict, so a mixed-model verdict can never reach a client. Never cached."""
    reason = ("분석 중 모델 구성이 변경되어 판정을 보류했습니다 (혼합 모델 판정 방지). "
              "모델 설정 변경이 끝난 뒤 다시 분석하십시오.")
    return convert_to_serializable({
        "verdict": "UNCERTAIN",
        "verdict_v2": "INCONCLUSIVE",
        "p_fake": 0.5,
        "uncertainty": 0.99,
        "confidence": 0.0,
        "insufficient_evidence": True,
        "human_review_required": True,
        "review_reason": "MODEL_SWAP_DURING_RUN",
        "abstained": True,
        "abstain_reason": "MODEL_SWAP_DURING_RUN",
        "llm_opinion": None,
        "module_results": {},
        "pipeline_version": PIPELINE_VERSION,
        "config_hash": cfg_hash,
        "model_versions": model_versions_now,
        "input_sha256": input_sha256,
        "cache_key": None,
        "cache_hit": False,
        "model_swap_during_run": True,
        "model_swap_reruns": reruns,
        "analysis_frame_indices": [],
        "evidence": [],
        "explanation": reason,
        "fusion_scores": {},
        "media_path": media_path,
        "details": {},
        "tracking_report": "",
        "c2pa_result": {},
        "synthid_result": {},
        "forensic_result": {},
        "debate_result": None,
        "crewai_verdict": None,
        "errors": [reason],
    })



class TruthLensDeepfakeDetector:
    """TruthLens 딥페이크 탐지 시스템"""

    def __init__(self, max_file_size_mb: int = 500,
                 enable_checkpoint: bool = False,
                 human_review: bool = False):
        # Load config overrides from agents_config.yaml
        lg_config = _load_langgraph_config()
        self.enable_checkpoint = enable_checkpoint or lg_config.get("enable_checkpoint", False)
        self.human_review = human_review or lg_config.get("human_review", False)

        self.workflow = build_detection_workflow(
            enable_checkpoint=self.enable_checkpoint,
            human_review=self.human_review,
        )
        self.max_file_size_mb = max_file_size_mb
        logger.info(f"TruthLens DeepFake Detector initialized "
                    f"(checkpoint={self.enable_checkpoint}, hitl={self.human_review})")
        # Log P0/P1 framework availability
        logger.info(f"Multi-Agent Frameworks: DSPy={DSPY_AVAILABLE}, "
                    f"LlamaIndex={LLAMAINDEX_AVAILABLE}, Handoff={HANDOFF_AVAILABLE}, "
                    f"StructuredOutput={STRUCTURED_OUTPUT_AVAILABLE}, A2A={A2A_AVAILABLE}")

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

        # Phase 0-3: magic bytes + decode pre-check (same gate as the API layer)
        from core.media_validator import validate_media_file, InvalidMediaError
        try:
            validate_media_file(media_path)
        except InvalidMediaError as ime:
            raise ValueError(f"[{ime.code}] {ime.message}") from ime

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
    
    @wdlab_track
    async def detect(
        self,
        media_path: str,
        media_type: str = "auto",
        download_metadata: Optional[Dict[str, Any]] = None,
        options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """딥페이크 탐지 실행

        Args:
            media_path: 미디어 파일 경로
            media_type: 미디어 타입 ("auto", "video", "audio", "image")
            download_metadata: URL 다운로드 메타데이터 (선택)
            options: 분석 옵션 (analysis_mode: "rapid"/"standard"/"precise" 등)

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

            _options = options or {}
            logger.info(f"Detection options: {_options} (mode={_options.get('mode', _options.get('analysis_mode', 'standard'))})")

            # Phase 1-3: content hash → deterministic thread id + result cache key
            input_sha256 = sha256_file(media_path)
            _max_swap_reruns = _model_swap_max_reruns()
            _swap_attempt = 0
            while True:
                _mv = _model_versions()
                _gen0 = _model_generation()  # F1: fencing token for the cache put below
                _cfg = _config_hash()
                cache_key = result_cache_key(input_sha256, _mv, _cfg)
                if not _options.get("force_reanalyze") and _result_cache.enabled():
                    cached = _result_cache.get(cache_key)
                    if cached is not None:
                        logger.info(f"Result cache HIT {cache_key[:12]} (sha256={input_sha256[:12]}, "
                                    f"pipeline={PIPELINE_VERSION}) — returning identical result")
                        cached["cache_hit"] = True
                        cached["media_path"] = media_path
                        return cached

                initial_state: DetectionState = {
                    "media_path": media_path,
                    "media_type": media_type,
                    "download_metadata": download_metadata,
                    "options": _options,
                    "input_sha256": input_sha256,
                    "module_results": {},
                    "verdict_v2": "INCONCLUSIVE",
                    "p_fake": 0.5,
                    "uncertainty": 0.99,
                    "insufficient_evidence": False,
                    "human_review_required": False,
                    "review_reason": "",
                    "llm_opinion": None,
                    "analysis_frame_indices": [],
                    "frames": [],
                    "audio_data": {},
                    "face_regions": [],
                    "metadata": {},
                    "fps": 30.0,
                    "visual_result": {},
                    "audio_result": {},
                    "biological_result": {},
                    "av_sync_result": {},
                    "ocr_result": {},
                    "text_forensics_result": {},
                    "cross_modal_result": {},
                    "few_shot_result": {},
                    "c2pa_result": {},
                    "synthid_result": {},
                    "forensic_result": {},
                    "debate_result": None,
                    "crewai_verdict": None,
                    "fusion_scores": {},
                    "verdict": "UNCERTAIN",
                    "confidence": 0.0,
                    "evidence": [],
                    "explanation": "",
                    "tracking_report": "",
                    "errors": [],
                    "audit_log": []
                }

                config = {"configurable": {"thread_id": f"detection_{input_sha256[:24]}"}}

                final_state = await self.workflow.ainvoke(initial_state, config)

                # HITL auto-resume: if graph was interrupted before make_verdict,
                # automatically resume so the verdict is always computed.
                # The interrupt_before mechanism is designed for interactive use
                # (dashboard HITL review), not for API batch analysis.
                if (self.human_review
                        and final_state.get("verdict") == "UNCERTAIN"
                        and final_state.get("confidence") == 0.0
                        and final_state.get("fusion_scores", {}).get("final") is not None):
                    logger.info("HITL interrupt detected — auto-resuming pipeline to compute verdict")
                    final_state = await self.workflow.ainvoke(None, config)

                # 에러가 있는 경우 로깅
                if final_state.get("errors"):
                    logger.warning(f"Errors during detection: {final_state['errors']}")

                _out = convert_to_serializable({
                    "verdict": final_state["verdict"],
                    "verdict_v2": final_state.get("verdict_v2", "INCONCLUSIVE"),
                    "p_fake": float(final_state.get("p_fake", final_state.get("fusion_scores", {}).get("final", 0.5))),
                    "uncertainty": float(final_state.get("uncertainty", 0.99)),
                    "confidence": float(final_state["confidence"]),
                    "insufficient_evidence": bool(final_state.get("insufficient_evidence", False)),
                    "human_review_required": bool(final_state.get("human_review_required", False)),
                    "review_reason": final_state.get("review_reason", ""),
                    "llm_opinion": final_state.get("llm_opinion"),
                    "module_results": final_state.get("module_results", {}),
                    "pipeline_version": PIPELINE_VERSION,
                    "config_hash": _cfg,
                    "model_versions": _mv,
                    "input_sha256": input_sha256,
                    "cache_key": cache_key,
                    "cache_hit": False,
                    "analysis_frame_indices": final_state.get("analysis_frame_indices", []),
                    "evidence": final_state["evidence"],
                    "explanation": final_state["explanation"],
                    "fusion_scores": final_state["fusion_scores"],
                    "media_path": final_state.get("media_path", media_path),
                    "details": {
                        "visual": final_state.get("visual_result"),
                        "audio": final_state.get("audio_result"),
                        "biological": final_state.get("biological_result"),
                        "av_sync": final_state.get("av_sync_result"),
                        "ocr": final_state.get("ocr_result"),
                        "text_forensics": final_state.get("text_forensics_result"),
                        "cross_modal": final_state.get("cross_modal_result"),
                        "few_shot": final_state.get("few_shot_result"),
                    },
                    "tracking_report": final_state.get("tracking_report", ""),
                    "c2pa_result": final_state.get("c2pa_result", {}),
                    "synthid_result": final_state.get("synthid_result", {}),
                    "forensic_result": final_state.get("forensic_result", {}),
                    "debate_result": final_state.get("debate_result"),
                    "crewai_verdict": final_state.get("crewai_verdict"),
                    "errors": final_state.get("errors", [])
                })
                # F1 (formal/result-cache-model-swap): the nodes above fetched their LLM/VLM from the
                # shared OllamaModelManager at call time, while _mv was snapshotted before the first
                # await. If PUT /ai/ollama/config (save_config + reload_models) landed in between, the
                # result was produced by a different or mixed model set and must not be stored under
                # the pre-swap model_versions label (docs/VERDICT_SEMANTICS.md §6 cache key contract).
                _mv_end = _model_versions()
                _swap_during_run = (_mv_end != _mv) or (_model_generation() != _gen0)
                if not _swap_during_run:
                    _out["model_swap_during_run"] = False
                    _out["model_swap_reruns"] = _swap_attempt
                    if _result_cache.enabled():
                        _result_cache.put(cache_key, _out)
                    return _out
                # F2 (2026-11-26, strict §11 "no mixed verdict is ever returned"): a possibly-mixed
                # result is DISCARDED, never handed to the client. The pipeline is re-run under a fresh
                # snapshot (bounded); if the configuration keeps changing we abstain explicitly.
                logger.warning(f"Model configuration changed during detection {input_sha256[:12]} "
                               f"({_mv} → {_mv_end}); result discarded, NOT cached under {cache_key[:12]} "
                               f"(attempt {_swap_attempt + 1}/{_max_swap_reruns + 1})")
                del _out, final_state
                if _swap_attempt >= _max_swap_reruns:
                    return _model_swap_abstain_result(media_path, input_sha256, _mv_end, _config_hash(),
                                                      _swap_attempt)
                _swap_attempt += 1

        except (FileNotFoundError, ValueError) as e:
            # 파일 검증 오류는 그대로 전파
            logger.error(f"Validation error: {e}")
            raise
        except Exception as e:
            # 기타 오류는 로깅 후 재발생
            logger.error(f"Detection failed: {e}", exc_info=True)
            raise Exception(f"분석 중 오류가 발생했습니다: {str(e)}") from e

    async def resume_after_review(self, thread_id: str, approved: bool = True,
                                   override_verdict: str = None) -> Dict:
        """Resume pipeline after human review (HITL).

        Args:
            thread_id: Thread ID for the interrupted execution
            approved: Whether the human approved the current verdict
            override_verdict: Optional verdict override (REAL/FAKE/UNCERTAIN)

        Returns:
            Final detection result
        """
        config = {"configurable": {"thread_id": thread_id}}
        if override_verdict:
            await self.workflow.aupdate_state(config, {"verdict": override_verdict})
        result = await self.workflow.ainvoke(None, config)
        return result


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
