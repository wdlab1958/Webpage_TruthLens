"""
TruthLens Rev2.0 - Graph-of-Thought LangGraph Orchestrator

Replaces the linear pipeline with a conditional branching architecture:
- File type-based routing (video/image/audio)
- Parallel execution of detection modalities
- Human review branching for low-confidence results
- Dynamic modality selection based on input

Architecture:
  preprocess → router → [parallel detectors] → fusion → xai → report
                                                     ↘ (confidence < 70%)
                                                       human_review_node
"""

import asyncio
import time
import uuid
from pathlib import Path
from typing import TypedDict, Literal, Annotated, List, Dict, Any, Optional
from dataclasses import dataclass
import operator
import numpy as np
from loguru import logger

from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver


class GraphState(TypedDict):
    """State that flows through the Graph-of-Thought pipeline."""
    # Input
    file_path: str
    file_type: str  # VIDEO, IMAGE, AUDIO, TEXT, URL
    options: Dict[str, Any]
    job_id: str

    # Preprocessing
    frames: Any  # np.ndarray or None
    audio_path: Optional[str]
    face_regions: List[Dict]
    metadata: Dict[str, Any]

    # Detection results (accumulated)
    visual_result: Optional[Dict]
    audio_result: Optional[Dict]
    biosignal_result: Optional[Dict]
    temporal_result: Optional[Dict]
    text_result: Optional[Dict]
    c2pa_result: Optional[Dict]
    synthid_result: Optional[Dict]

    # Fusion
    modality_scores: Dict[str, Dict]
    verdict: str
    confidence: float
    evidence_chain: List[str]

    # XAI
    xai_visualizations: Dict[str, bytes]
    explanation_text: str

    # Report
    report_path: Optional[str]

    # Control flow
    active_modalities: List[str]
    human_review_required: bool
    errors: List[str]
    processing_times: Dict[str, float]


async def preprocess_node(state: GraphState) -> GraphState:
    """Extract frames, detect faces, classify media type."""
    start = time.time()
    file_path = state["file_path"]
    errors = state.get("errors", [])

    try:
        import cv2

        path = Path(file_path)
        suffix = path.suffix.lower()

        file_type = state.get("file_type", "auto")
        if file_type == "auto":
            if suffix in (".mp4", ".avi", ".mov", ".mkv", ".webm"):
                file_type = "VIDEO"
            elif suffix in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"):
                file_type = "IMAGE"
            elif suffix in (".mp3", ".wav", ".ogg", ".flac"):
                file_type = "AUDIO"
            else:
                file_type = "VIDEO"  # Default

        frames = None
        audio_path = None
        face_regions = []
        metadata = {"file_size": path.stat().st_size if path.exists() else 0}

        if file_type == "VIDEO":
            cap = cv2.VideoCapture(str(file_path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            metadata["fps"] = fps
            metadata["total_frames"] = total_frames
            metadata["duration_seconds"] = total_frames / fps if fps > 0 else 0

            # Extract frames (sample every N frames for efficiency)
            max_frames = 300  # ~10 seconds at 30fps
            sample_rate = max(1, total_frames // max_frames)
            frame_list = []
            idx = 0
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                if idx % sample_rate == 0:
                    frame_list.append(frame)
                idx += 1
                if len(frame_list) >= max_frames:
                    break
            cap.release()
            frames = np.array(frame_list) if frame_list else None

            # Extract audio track
            try:
                import subprocess
                audio_path = str(Path(file_path).with_suffix(".wav"))
                subprocess.run(
                    ["ffmpeg", "-i", str(file_path), "-vn", "-acodec", "pcm_s16le",
                     "-ar", "16000", "-ac", "1", audio_path, "-y"],
                    capture_output=True, timeout=30,
                )
                if not Path(audio_path).exists():
                    audio_path = None
            except Exception:
                audio_path = None

        elif file_type == "IMAGE":
            frame = cv2.imread(str(file_path))
            if frame is not None:
                frames = np.array([frame])
            metadata["is_single_frame"] = True

        elif file_type == "AUDIO":
            audio_path = str(file_path)

        # Face detection on first frame
        if frames is not None and len(frames) > 0:
            try:
                import mediapipe as mp_face
                face_detection = mp_face.solutions.face_detection.FaceDetection(min_detection_confidence=0.5)
                rgb = cv2.cvtColor(frames[0], cv2.COLOR_BGR2RGB)
                results = face_detection.process(rgb)
                if results.detections:
                    h, w = frames[0].shape[:2]
                    for det in results.detections:
                        bb = det.location_data.relative_bounding_box
                        face_regions.append({
                            "x1": int(bb.xmin * w),
                            "y1": int(bb.ymin * h),
                            "x2": int((bb.xmin + bb.width) * w),
                            "y2": int((bb.ymin + bb.height) * h),
                            "confidence": det.score[0] if det.score else 0.0,
                        })
                face_detection.close()
            except Exception as e:
                logger.debug(f"Face detection error: {e}")

        state["file_type"] = file_type
        state["frames"] = frames
        state["audio_path"] = audio_path
        state["face_regions"] = face_regions
        state["metadata"] = metadata

    except Exception as e:
        errors.append(f"Preprocess error: {str(e)}")
        logger.error(f"Preprocessing failed: {e}")

    state["errors"] = errors
    state["processing_times"] = {**state.get("processing_times", {}), "preprocess": time.time() - start}
    return state


async def router_node(state: GraphState) -> GraphState:
    """Determine which detection modalities to activate based on file type."""
    file_type = state["file_type"]
    has_frames = state.get("frames") is not None
    has_audio = state.get("audio_path") is not None
    has_faces = len(state.get("face_regions", [])) > 0
    options = state.get("options", {})
    mode = options.get("analysis_mode", "standard")

    active = []

    if file_type == "VIDEO":
        if has_frames:
            active.append("visual")
            if has_faces:
                active.append("biosignal")
            active.append("temporal")
        if has_audio:
            active.append("audio")
        active.append("c2pa")
        active.append("synthid")
        if mode == "precise":
            active.append("text")

    elif file_type == "IMAGE":
        if has_frames:
            active.append("visual")
        active.append("text")
        active.append("c2pa")
        active.append("synthid")

    elif file_type == "AUDIO":
        if has_audio:
            active.append("audio")
        active.append("synthid")

    else:
        active.append("text")

    state["active_modalities"] = active
    logger.info(f"Router: {file_type} → active modalities: {active}")
    return state


async def visual_node(state: GraphState) -> GraphState:
    """VLM-based visual analysis."""
    if "visual" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.visual.vlm_analyzer import VLMAnalyzer
        analyzer = VLMAnalyzer()
        frames = state.get("frames")
        if frames is not None and len(frames) > 0:
            result = await analyzer.analyze_frames(frames[:10])  # Analyze subset
            state["visual_result"] = result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"Visual analysis error: {e}"]
        logger.error(f"Visual node failed: {e}")

    state["processing_times"] = {**state.get("processing_times", {}), "visual": time.time() - start}
    return state


async def audio_node(state: GraphState) -> GraphState:
    """Audio analysis + A/V sync check."""
    if "audio" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.audio.av_sync_analyzer import AVSyncAnalyzer
        analyzer = AVSyncAnalyzer()
        audio_path = state.get("audio_path")
        if audio_path:
            result = await analyzer.analyze(audio_path, state.get("file_path", ""))
            state["audio_result"] = result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"Audio analysis error: {e}"]
        logger.error(f"Audio node failed: {e}")

    state["processing_times"] = {**state.get("processing_times", {}), "audio": time.time() - start}
    return state


async def biosignal_node(state: GraphState) -> GraphState:
    """Biological signal analysis (rPPG + blink patterns)."""
    if "biosignal" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        frames = state.get("frames")
        if frames is not None and len(frames) >= 90:
            # rPPG analysis
            from detectors.biological.rppg_analyzer import RPPGAnalyzer
            rppg = RPPGAnalyzer(fps=state.get("metadata", {}).get("fps", 30.0))
            rppg_result = rppg.analyze(frames)

            # Blink analysis
            from detectors.biological.blink_analyzer import BlinkAnalyzer
            blink = BlinkAnalyzer(fps=state.get("metadata", {}).get("fps", 30.0))
            blink_result = blink.analyze(frames)

            state["biosignal_result"] = {
                "rppg": {
                    "heart_rate_bpm": rppg_result.heart_rate_bpm,
                    "signal_snr_db": rppg_result.signal_snr_db,
                    "is_biological": rppg_result.is_biological,
                    "confidence": rppg_result.confidence,
                    "hrv_metrics": rppg_result.hrv_metrics,
                },
                "blink": {
                    "blink_rate": blink_result.blink_rate,
                    "regularity_score": blink_result.blink_regularity_score,
                    "avg_duration_ms": blink_result.avg_blink_duration_ms,
                    "asymmetry_score": blink_result.asymmetry_score,
                    "micro_expression_detected": blink_result.micro_expression_detected,
                    "verdict": blink_result.verdict,
                    "confidence": blink_result.confidence,
                },
                "score": (rppg_result.confidence + blink_result.confidence) / 2,
                "verdict": "REAL" if rppg_result.is_biological and blink_result.verdict == "NATURAL" else "FAKE",
            }
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"Biosignal analysis error: {e}"]
        logger.error(f"Biosignal node failed: {e}")

    state["processing_times"] = {**state.get("processing_times", {}), "biosignal": time.time() - start}
    return state


async def temporal_node(state: GraphState) -> GraphState:
    """Temporal consistency analysis."""
    if "temporal" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.temporal.forensic_tracker import get_forensic_tracker
        tracker = get_forensic_tracker()
        frames = state.get("frames")
        if frames is not None:
            result = await tracker.analyze_temporal_consistency(frames)
            state["temporal_result"] = result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"Temporal analysis error: {e}"]
        logger.error(f"Temporal node failed: {e}")

    state["processing_times"] = {**state.get("processing_times", {}), "temporal": time.time() - start}
    return state


async def text_node(state: GraphState) -> GraphState:
    """Text/OCR forensic analysis."""
    if "text" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.text.ocr_analyzer import create_ocr_analyzer
        from detectors.text.text_forensics import create_text_forensics
        frames = state.get("frames")
        if frames is not None and len(frames) > 0:
            ocr = create_ocr_analyzer()
            text_result = await ocr.analyze(frames[0])
            state["text_result"] = text_result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"Text analysis error: {e}"]

    state["processing_times"] = {**state.get("processing_times", {}), "text": time.time() - start}
    return state


async def c2pa_node(state: GraphState) -> GraphState:
    """C2PA content provenance verification."""
    if "c2pa" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.c2pa_analyzer import get_c2pa_analyzer
        analyzer = get_c2pa_analyzer()
        result = await analyzer.analyze(state["file_path"])
        state["c2pa_result"] = result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"C2PA analysis error: {e}"]

    state["processing_times"] = {**state.get("processing_times", {}), "c2pa": time.time() - start}
    return state


async def synthid_node(state: GraphState) -> GraphState:
    """SynthID watermark detection."""
    if "synthid" not in state.get("active_modalities", []):
        return state

    start = time.time()
    try:
        from detectors.synthid_detector import get_synthid_detector
        detector = get_synthid_detector()
        result = await detector.detect(state["file_path"])
        state["synthid_result"] = result
    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"SynthID error: {e}"]

    state["processing_times"] = {**state.get("processing_times", {}), "synthid": time.time() - start}
    return state


async def fusion_node(state: GraphState) -> GraphState:
    """Cross-modal fusion with dynamic weighting and conflict detection."""
    start = time.time()

    modality_scores = {}
    evidence_chain = []

    # Collect scores from all modalities
    for modality, result_key in [
        ("visual", "visual_result"),
        ("audio", "audio_result"),
        ("biosignal", "biosignal_result"),
        ("temporal", "temporal_result"),
        ("text", "text_result"),
        ("c2pa", "c2pa_result"),
        ("synthid", "synthid_result"),
    ]:
        result = state.get(result_key)
        if result and isinstance(result, dict):
            score = result.get("score", result.get("fake_probability", result.get("confidence", 0.5)))
            verdict = result.get("verdict", "UNCERTAIN")
            modality_scores[modality] = {
                "score": float(score) if score is not None else 0.5,
                "verdict": str(verdict),
                "evidence": result.get("evidence", {}),
                "processing_time_ms": int(state.get("processing_times", {}).get(modality, 0) * 1000),
            }
            if verdict and verdict != "UNCERTAIN":
                evidence_chain.append(f"[{modality}] {verdict} (score: {score:.3f})")

    if not modality_scores:
        state["verdict"] = "UNCERTAIN"
        state["confidence"] = 0.0
        state["modality_scores"] = {}
        state["evidence_chain"] = ["No modality results available"]
        state["human_review_required"] = True
        return state

    # Dynamic weighted ensemble
    weights = {
        "visual": 0.25, "audio": 0.15, "biosignal": 0.25,
        "temporal": 0.15, "text": 0.05, "c2pa": 0.10, "synthid": 0.05,
    }

    total_weight = 0
    weighted_score = 0
    verdicts = []

    for mod, data in modality_scores.items():
        w = weights.get(mod, 0.1)
        weighted_score += data["score"] * w
        total_weight += w
        verdicts.append(data["verdict"])

    if total_weight > 0:
        final_score = weighted_score / total_weight
    else:
        final_score = 0.5

    # Conflict detection
    fake_count = sum(1 for v in verdicts if v == "FAKE")
    real_count = sum(1 for v in verdicts if v == "REAL")

    if fake_count > 0 and real_count > 0 and abs(fake_count - real_count) <= 1:
        evidence_chain.append(f"CONFLICT: {fake_count} modalities say FAKE, {real_count} say REAL")
        verdict = "UNCERTAIN"
        confidence = final_score * 0.7  # Reduce confidence on conflict
    elif final_score >= 0.7:
        verdict = "FAKE"
        confidence = final_score
    elif final_score <= 0.3:
        verdict = "REAL"
        confidence = 1.0 - final_score
    else:
        verdict = "UNCERTAIN"
        confidence = 0.5 + abs(final_score - 0.5)

    state["modality_scores"] = modality_scores
    state["verdict"] = verdict
    state["confidence"] = round(confidence, 4)
    state["evidence_chain"] = evidence_chain
    state["human_review_required"] = confidence < 0.7

    state["processing_times"] = {**state.get("processing_times", {}), "fusion": time.time() - start}
    return state


async def xai_node(state: GraphState) -> GraphState:
    """Generate XAI explanations and visualizations."""
    start = time.time()

    try:
        from reporters.xai_visualizer import XAIVisualizer
        viz = XAIVisualizer()
        xai_images = {}

        # SHAP-like feature contribution chart
        if state.get("modality_scores"):
            feature_scores = {}
            for mod, data in state["modality_scores"].items():
                # Positive = contributes to FAKE, negative = contributes to REAL
                feature_scores[mod] = data["score"] - 0.5
            shap_bytes = viz.generate_shap_chart(feature_scores)
            if shap_bytes:
                xai_images["shap_chart"] = shap_bytes

        # Radar chart
        if state.get("modality_scores"):
            radar_scores = {m: d["score"] for m, d in state["modality_scores"].items()}
            radar_bytes = viz.generate_modality_radar_chart(radar_scores)
            if radar_bytes:
                xai_images["radar_chart"] = radar_bytes

        # rPPG waveform
        biosignal = state.get("biosignal_result")
        if biosignal and "rppg" in biosignal:
            rppg = biosignal["rppg"]
            if rppg.get("heart_rate_bpm", 0) > 0:
                xai_images["rppg_info"] = f"HR: {rppg['heart_rate_bpm']} BPM, SNR: {rppg['signal_snr_db']} dB".encode()

        state["xai_visualizations"] = xai_images

        # Generate natural language explanation
        explanation_parts = []
        verdict = state.get("verdict", "UNCERTAIN")
        confidence = state.get("confidence", 0.0)

        if verdict == "FAKE":
            explanation_parts.append(f"분석 결과, 해당 미디어는 {confidence*100:.1f}% 신뢰도로 합성(위조)으로 판정되었습니다.")
        elif verdict == "REAL":
            explanation_parts.append(f"분석 결과, 해당 미디어는 {confidence*100:.1f}% 신뢰도로 원본(진짜)으로 판정되었습니다.")
        else:
            explanation_parts.append(f"분석 결과를 확정하기 어렵습니다 (신뢰도: {confidence*100:.1f}%). 전문가 검토가 권고됩니다.")

        for ev in state.get("evidence_chain", []):
            explanation_parts.append(f"  - {ev}")

        state["explanation_text"] = "\n".join(explanation_parts)

    except Exception as e:
        state["errors"] = state.get("errors", []) + [f"XAI error: {e}"]
        state["xai_visualizations"] = {}
        state["explanation_text"] = ""
        logger.error(f"XAI node failed: {e}")

    state["processing_times"] = {**state.get("processing_times", {}), "xai": time.time() - start}
    return state


async def report_node(state: GraphState) -> GraphState:
    """Generate analysis report."""
    start = time.time()
    # Report generation is handled by separate Celery task or on-demand
    state["processing_times"] = {**state.get("processing_times", {}), "report": time.time() - start}
    return state


async def human_review_node(state: GraphState) -> GraphState:
    """Flag result for human review when confidence is low."""
    state["human_review_required"] = True
    logger.info(f"Job {state.get('job_id', 'unknown')} flagged for human review "
                f"(confidence: {state.get('confidence', 0):.2f})")
    return state


def should_human_review(state: GraphState) -> str:
    """Conditional edge: route to human review if confidence < 0.7."""
    if state.get("confidence", 0) < 0.7:
        return "human_review"
    return "report"


def build_graph_of_thought() -> StateGraph:
    """Build the Graph-of-Thought detection pipeline."""
    workflow = StateGraph(GraphState)

    # Add nodes
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("router", router_node)
    workflow.add_node("visual", visual_node)
    workflow.add_node("audio", audio_node)
    workflow.add_node("biosignal", biosignal_node)
    workflow.add_node("temporal", temporal_node)
    workflow.add_node("text", text_node)
    workflow.add_node("c2pa", c2pa_node)
    workflow.add_node("synthid", synthid_node)
    workflow.add_node("fusion", fusion_node)
    workflow.add_node("xai", xai_node)
    workflow.add_node("report", report_node)
    workflow.add_node("human_review", human_review_node)

    # Edges: sequential preprocessing
    workflow.add_edge(START, "preprocess")
    workflow.add_edge("preprocess", "router")

    # Router → parallel detectors
    # In LangGraph, we chain them sequentially but each checks active_modalities
    workflow.add_edge("router", "visual")
    workflow.add_edge("visual", "audio")
    workflow.add_edge("audio", "biosignal")
    workflow.add_edge("biosignal", "temporal")
    workflow.add_edge("temporal", "text")
    workflow.add_edge("text", "c2pa")
    workflow.add_edge("c2pa", "synthid")
    workflow.add_edge("synthid", "fusion")
    workflow.add_edge("fusion", "xai")

    # Conditional: xai → report or human_review
    workflow.add_conditional_edges(
        "xai",
        should_human_review,
        {"human_review": "human_review", "report": "report"},
    )
    workflow.add_edge("human_review", "report")
    workflow.add_edge("report", END)

    return workflow


class GraphOfThoughtDetector:
    """High-level detector using Graph-of-Thought pipeline."""

    def __init__(self):
        self._graph = None
        self._compiled = None

    def _ensure_compiled(self):
        if self._compiled is None:
            self._graph = build_graph_of_thought()
            self._compiled = self._graph.compile(checkpointer=MemorySaver())

    async def detect(self, file_path: str, options: Dict = None, job_id: str = None) -> Dict:
        """Run full detection pipeline."""
        self._ensure_compiled()

        initial_state: GraphState = {
            "file_path": file_path,
            "file_type": (options or {}).get("file_type", "auto"),
            "options": options or {},
            "job_id": job_id or str(uuid.uuid4()),
            "frames": None,
            "audio_path": None,
            "face_regions": [],
            "metadata": {},
            "visual_result": None,
            "audio_result": None,
            "biosignal_result": None,
            "temporal_result": None,
            "text_result": None,
            "c2pa_result": None,
            "synthid_result": None,
            "modality_scores": {},
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "evidence_chain": [],
            "xai_visualizations": {},
            "explanation_text": "",
            "report_path": None,
            "active_modalities": [],
            "human_review_required": False,
            "errors": [],
            "processing_times": {},
        }

        config = {"configurable": {"thread_id": initial_state["job_id"]}}

        result = await self._compiled.ainvoke(initial_state, config)

        return {
            "verdict": result["verdict"],
            "confidence": result["confidence"],
            "modality_scores": result["modality_scores"],
            "evidence_chain": result["evidence_chain"],
            "explanation": result["explanation_text"],
            "human_review_required": result["human_review_required"],
            "processing_times": result["processing_times"],
            "errors": result["errors"],
            "risk_level": "HIGH" if result["verdict"] == "FAKE" else "LOW",
            "model_version": "v2.0-GoT",
        }
