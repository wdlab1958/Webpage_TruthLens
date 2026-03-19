"""
handoff_router.py - OpenAI Agents SDK-inspired Handoff Pattern + Guardrails System

Custom implementation of the OpenAI Agents SDK Handoff and Guardrails patterns,
adapted for TruthLens local inference (Ollama/vLLM). Provides dynamic agent routing
based on media characteristics, I/O validation guardrails, and end-to-end tracing.

Replaces static node routing in LangGraph orchestrator with intelligent, condition-based
handoff decisions. Guardrails ensure input integrity and output reliability across
the 30-node detection pipeline.

References:
- OpenAI Agents SDK: Handoff pattern for agent-to-agent control transfer
- OpenAI Agents SDK: Input/Output Guardrails for validation
- TruthLens adaptive_router.py: AnalysisMode / MediaProfile conventions
- TruthLens crewai_verdict.py / autogen_debate.py: singleton + config patterns
"""

import asyncio
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import (
    Any,
    Callable,
    Coroutine,
    Dict,
    List,
    Literal,
    Optional,
    Set,
    Tuple,
    Union,
)

import yaml
from loguru import logger


# ─────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────

SUPPORTED_MEDIA_EXTENSIONS: Set[str] = {
    ".mp4", ".avi", ".mkv", ".mov", ".webm",  # video
    ".mp3", ".wav", ".flac", ".ogg", ".aac",  # audio
    ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp",  # image
}

MAX_FILE_SIZE_MB: float = 2048.0  # 2 GB hard limit
MIN_FILE_SIZE_BYTES: int = 100     # reject trivially small files

# Prompt injection patterns — deliberately broad for defense-in-depth
_PROMPT_INJECTION_PATTERNS: List[str] = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"system\s*:\s*you\s+are",
    r"forget\s+(everything|all|your\s+instructions)",
    r"disregard\s+(all|any|your)\s+(previous|prior)",
    r"pretend\s+you\s+are",
    r"override\s+(safety|guardrails|instructions)",
    r"<\|?(system|assistant|user)\|?>",
    r"\{\{.*\}\}",  # template injection
    r"ADMIN\s*MODE",
    r"\\x[0-9a-fA-F]{2}",  # hex escape sequences
]

_COMPILED_INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE) for p in _PROMPT_INJECTION_PATTERNS
]


# ─────────────────────────────────────────────────────────────────────
# Enums & Data Classes
# ─────────────────────────────────────────────────────────────────────

class Severity(str, Enum):
    """Guardrail violation severity levels."""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class HandoffReason(str, Enum):
    """Standard reasons for agent handoffs."""
    MEDIA_TYPE_MATCH = "media_type_match"
    ANOMALY_DETECTED = "anomaly_detected"
    FUSION_THRESHOLD = "fusion_threshold"
    MULTIMODAL_CONFLICT = "multimodal_conflict"
    ESCALATION = "escalation"
    REALTIME_REQUIRED = "realtime_required"
    FORENSIC_DEEP_DIVE = "forensic_deep_dive"
    FALLBACK = "fallback"


@dataclass
class GuardrailResult:
    """Result of a guardrail check.

    Attributes:
        passed: Whether the check passed (no blocking violations).
        violations: List of violation descriptions.
        suggestions: Actionable suggestions to fix violations.
        severity: Highest severity among violations.
    """
    passed: bool = True
    violations: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    severity: Severity = Severity.INFO

    def merge(self, other: "GuardrailResult") -> "GuardrailResult":
        """Merge another GuardrailResult into this one (mutates self)."""
        if not other.passed:
            self.passed = False
        self.violations.extend(other.violations)
        self.suggestions.extend(other.suggestions)
        if _severity_rank(other.severity) > _severity_rank(self.severity):
            self.severity = other.severity
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "violations": self.violations,
            "suggestions": self.suggestions,
            "severity": self.severity.value,
        }


@dataclass
class SpecialistAgent:
    """Registered specialist agent descriptor."""
    name: str
    handler: Callable[..., Coroutine[Any, Any, Dict[str, Any]]]
    description: str
    trigger_conditions: Dict[str, Any] = field(default_factory=dict)


@dataclass
class HandoffEvent:
    """Record of a single handoff between agents."""
    from_agent: str
    to_agent: str
    reason: str
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_agent": self.from_agent,
            "to_agent": self.to_agent,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


@dataclass
class RoutingDecision:
    """Recommended routing with reasoning."""
    target_agents: List[str]
    reasoning: List[str]
    priority_order: List[str]
    estimated_latency_ms: float = 0.0
    parallel: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_agents": self.target_agents,
            "reasoning": self.reasoning,
            "priority_order": self.priority_order,
            "estimated_latency_ms": self.estimated_latency_ms,
            "parallel": self.parallel,
            "metadata": self.metadata,
        }


# ─────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────

_SEVERITY_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.ERROR: 2, Severity.CRITICAL: 3}


def _severity_rank(s: Severity) -> int:
    return _SEVERITY_RANK.get(s, 0)


def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML (same pattern as crewai_verdict / autogen_debate)."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    logger.warning(f"agents_config.yaml not found at {config_path}")
    return {}


def _safe_get(d: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Nested safe dict access."""
    current = d
    for k in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(k, default)
    return current


# ─────────────────────────────────────────────────────────────────────
# HandoffTrace — end-to-end tracing
# ─────────────────────────────────────────────────────────────────────

class HandoffTrace:
    """End-to-end tracing for handoff pipeline executions.

    Captures spans (node executions), handoff events, and guardrail checks
    in a unified timeline exportable to JSON for dashboard visualization.
    """

    def __init__(self) -> None:
        self._analysis_id: Optional[str] = None
        self._start_time: Optional[float] = None
        self._end_time: Optional[float] = None
        self._events: List[Dict[str, Any]] = []
        self._active: bool = False

    # ── lifecycle ──

    def start_trace(self, analysis_id: Optional[str] = None) -> str:
        """Begin a new trace session.

        Args:
            analysis_id: Optional external ID. Auto-generated if omitted.

        Returns:
            The analysis ID for this trace.
        """
        self._analysis_id = analysis_id or str(uuid.uuid4())
        self._start_time = time.time()
        self._end_time = None
        self._events = []
        self._active = True
        logger.debug(f"[Trace] started: {self._analysis_id}")
        return self._analysis_id

    def end_trace(self) -> Dict[str, Any]:
        """Finalize the trace and return a summary.

        Returns:
            Dict with analysis_id, duration, event counts, and timeline.
        """
        self._end_time = time.time()
        self._active = False
        duration = (self._end_time - self._start_time) if self._start_time else 0.0

        summary = {
            "analysis_id": self._analysis_id,
            "start_time": self._start_time,
            "end_time": self._end_time,
            "duration_seconds": round(duration, 4),
            "total_events": len(self._events),
            "spans": sum(1 for e in self._events if e["type"] == "span"),
            "handoffs": sum(1 for e in self._events if e["type"] == "handoff"),
            "guardrail_checks": sum(1 for e in self._events if e["type"] == "guardrail"),
            "guardrail_failures": sum(
                1 for e in self._events
                if e["type"] == "guardrail" and not e.get("details", {}).get("passed", True)
            ),
            "timeline": self._events,
        }
        logger.info(
            f"[Trace] ended: {self._analysis_id} — "
            f"{summary['total_events']} events, {duration:.2f}s"
        )
        return summary

    # ── event recording ──

    def add_span(
        self,
        node_name: str,
        duration: float,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Add an execution span for a pipeline node.

        Args:
            node_name: Name of the LangGraph node.
            duration: Wall-clock duration in seconds.
            metadata: Optional extra data to attach.
        """
        event = {
            "type": "span",
            "timestamp": time.time(),
            "node_name": node_name,
            "duration_seconds": round(duration, 4),
            "metadata": metadata or {},
        }
        self._events.append(event)

    def add_handoff(
        self,
        from_agent: str,
        to_agent: str,
        reason: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log a handoff event between agents.

        Args:
            from_agent: Source agent name.
            to_agent: Target agent name.
            reason: Human-readable reason string.
            metadata: Optional extra data.
        """
        event = {
            "type": "handoff",
            "timestamp": time.time(),
            "from_agent": from_agent,
            "to_agent": to_agent,
            "reason": reason,
            "metadata": metadata or {},
        }
        self._events.append(event)

    def add_guardrail_check(
        self,
        name: str,
        passed: bool,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log a guardrail check result.

        Args:
            name: Guardrail name (e.g. 'validate_media_input').
            passed: Whether the check passed.
            details: Optional structured details.
        """
        event = {
            "type": "guardrail",
            "timestamp": time.time(),
            "name": name,
            "details": {"passed": passed, **(details or {})},
        }
        self._events.append(event)

    # ── queries ──

    def get_timeline(self) -> List[Dict[str, Any]]:
        """Return ordered list of all trace events."""
        return sorted(self._events, key=lambda e: e.get("timestamp", 0))

    def export_json(self, indent: int = 2) -> str:
        """Export the full trace to a JSON string for dashboard visualization."""
        payload = {
            "analysis_id": self._analysis_id,
            "active": self._active,
            "start_time": self._start_time,
            "end_time": self._end_time,
            "events": self.get_timeline(),
        }
        return json.dumps(payload, indent=indent, default=str)

    @property
    def analysis_id(self) -> Optional[str]:
        return self._analysis_id


# ─────────────────────────────────────────────────────────────────────
# GuardrailSystem — I/O validation
# ─────────────────────────────────────────────────────────────────────

class GuardrailSystem:
    """Input and output guardrails for the TruthLens detection pipeline.

    Validates media inputs for integrity, detects adversarial perturbations,
    sanitizes LLM prompts, and verifies output quality including evidence
    citations, confidence calibration, and hallucination checks.

    Individual guardrails can be enabled/disabled via agents_config.yaml
    under the ``handoff_router.guardrails`` section.
    """

    # Required fields for a valid verdict output
    REQUIRED_VERDICT_FIELDS: List[str] = [
        "verdict", "confidence", "evidence", "explanation",
    ]

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        raw = config or _load_agents_config().get("handoff_router", {})
        self._gc = raw.get("guardrails", {})
        self.enabled = self._gc.get("enabled", True)
        self._trace: Optional[HandoffTrace] = None
        logger.info(
            f"GuardrailSystem initialized: enabled={self.enabled}, "
            f"configured checks={list(self._gc.keys())}"
        )

    def attach_trace(self, trace: HandoffTrace) -> None:
        """Attach a HandoffTrace so guardrail results are logged to it."""
        self._trace = trace

    def _is_check_enabled(self, name: str) -> bool:
        """Return whether a specific guardrail check is enabled."""
        if not self.enabled:
            return False
        return self._gc.get(name, {}).get("enabled", True) if isinstance(self._gc.get(name), dict) else True

    def _record(self, name: str, result: GuardrailResult) -> None:
        """Optionally record the guardrail result in the attached trace."""
        if self._trace is not None:
            self._trace.add_guardrail_check(name, result.passed, result.to_dict())

    # ── input guardrails ──

    def validate_media_input(
        self,
        file_path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GuardrailResult:
        """Check file integrity, size, and format.

        Args:
            file_path: Path to the media file on disk.
            metadata: Optional pre-extracted metadata dict.

        Returns:
            GuardrailResult with violations if the file is invalid.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("validate_media_input"):
            return result

        p = Path(file_path)
        metadata = metadata or {}

        # Existence
        if not p.exists():
            result.passed = False
            result.violations.append(f"File not found: {file_path}")
            result.severity = Severity.CRITICAL
            self._record("validate_media_input", result)
            return result

        # Extension
        suffix = p.suffix.lower()
        if suffix not in SUPPORTED_MEDIA_EXTENSIONS:
            result.passed = False
            result.violations.append(
                f"Unsupported format '{suffix}'. Supported: {sorted(SUPPORTED_MEDIA_EXTENSIONS)}"
            )
            result.suggestions.append("Convert to a supported format before submission.")
            result.severity = Severity.ERROR

        # Size
        file_size = p.stat().st_size
        if file_size < MIN_FILE_SIZE_BYTES:
            result.passed = False
            result.violations.append(
                f"File too small ({file_size} bytes). Minimum: {MIN_FILE_SIZE_BYTES} bytes."
            )
            result.severity = Severity.ERROR

        file_size_mb = file_size / (1024 * 1024)
        if file_size_mb > MAX_FILE_SIZE_MB:
            result.passed = False
            result.violations.append(
                f"File too large ({file_size_mb:.1f} MB). Maximum: {MAX_FILE_SIZE_MB} MB."
            )
            result.suggestions.append("Reduce file size or split into segments.")
            result.severity = Severity.CRITICAL

        # Readability
        if result.passed:
            try:
                with open(p, "rb") as f:
                    header = f.read(16)
                if len(header) < 4:
                    result.passed = False
                    result.violations.append("File appears truncated (header < 4 bytes).")
                    result.severity = Severity.ERROR
            except PermissionError:
                result.passed = False
                result.violations.append(f"Permission denied reading file: {file_path}")
                result.severity = Severity.CRITICAL
            except OSError as e:
                result.passed = False
                result.violations.append(f"OS error reading file: {e}")
                result.severity = Severity.ERROR

        self._record("validate_media_input", result)
        return result

    def check_adversarial_input(
        self,
        frames: List[Any],
    ) -> GuardrailResult:
        """Detect adversarial perturbation attempts in input frames.

        Uses statistical heuristics to flag frames with unusual pixel
        distributions that may indicate adversarial patches or noise
        injection designed to fool deepfake detectors.

        Args:
            frames: List of frame arrays (numpy ndarrays expected).

        Returns:
            GuardrailResult indicating whether adversarial inputs were detected.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("check_adversarial_input"):
            return result

        if not frames:
            return result

        try:
            import numpy as np
        except ImportError:
            logger.warning("numpy not available — skipping adversarial input check")
            return result

        suspicious_count = 0
        total_checked = min(len(frames), 30)  # sample up to 30 frames

        for i in range(0, len(frames), max(1, len(frames) // total_checked)):
            frame = frames[i]
            if not hasattr(frame, "std"):
                continue
            try:
                frame_f = frame.astype(np.float32)

                # Heuristic 1: abnormally high pixel variance in small patches
                # Adversarial patches often have extreme local variance
                patch_size = 8
                h, w = frame_f.shape[:2]
                if h >= patch_size and w >= patch_size:
                    patches_var: List[float] = []
                    step = max(1, min(h, w) // 10)
                    for py in range(0, h - patch_size, step):
                        for px in range(0, w - patch_size, step):
                            patch = frame_f[py:py + patch_size, px:px + patch_size]
                            patches_var.append(float(np.var(patch)))
                    if patches_var:
                        var_of_vars = float(np.var(patches_var))
                        mean_var = float(np.mean(patches_var))
                        # Large disparity in local variances suggests adversarial patches
                        if mean_var > 0 and var_of_vars / (mean_var + 1e-7) > 50.0:
                            suspicious_count += 1

                # Heuristic 2: unnaturally uniform high-frequency noise
                if len(frame_f.shape) == 3:
                    gray = np.mean(frame_f, axis=2)
                else:
                    gray = frame_f
                laplacian = np.array(
                    [[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float32
                )
                # Simple convolution via numpy for edge detection
                from numpy.lib.stride_tricks import sliding_window_view
                if gray.shape[0] > 2 and gray.shape[1] > 2:
                    windows = sliding_window_view(gray, (3, 3))
                    edge_response = np.sum(windows * laplacian, axis=(-2, -1))
                    edge_std = float(np.std(edge_response))
                    # Adversarial noise tends to create unnaturally uniform edge responses
                    if edge_std < 0.5 and float(np.mean(np.abs(edge_response))) > 10.0:
                        suspicious_count += 1

            except Exception as e:
                logger.debug(f"Adversarial check frame {i} error: {e}")
                continue

        if suspicious_count > total_checked * 0.3:
            result.passed = False
            result.violations.append(
                f"Adversarial perturbation suspected: {suspicious_count}/{total_checked} "
                f"frames show anomalous patterns."
            )
            result.suggestions.append(
                "Input may contain adversarial patches. Consider ADAG-resilient analysis mode."
            )
            result.severity = Severity.WARNING

        self._record("check_adversarial_input", result)
        return result

    def sanitize_prompt(self, prompt: str) -> GuardrailResult:
        """Prevent prompt injection in LLM calls.

        Scans the prompt for known injection patterns and returns violations
        if any are detected. Does NOT modify the prompt — the caller decides
        whether to reject or sanitize.

        Args:
            prompt: The text prompt to be sent to an LLM.

        Returns:
            GuardrailResult with injection pattern violations if found.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("sanitize_prompt"):
            return result

        if not prompt or not prompt.strip():
            return result

        matched_patterns: List[str] = []
        for pattern in _COMPILED_INJECTION_PATTERNS:
            if pattern.search(prompt):
                matched_patterns.append(pattern.pattern)

        if matched_patterns:
            result.passed = False
            result.violations.append(
                f"Prompt injection detected: {len(matched_patterns)} suspicious pattern(s)."
            )
            result.suggestions.append("Strip or reject user-supplied text before LLM invocation.")
            result.severity = Severity.CRITICAL
            logger.warning(
                f"[Guardrail] Prompt injection detected — "
                f"patterns: {matched_patterns[:3]}"
            )

        self._record("sanitize_prompt", result)
        return result

    # ── output guardrails ──

    def validate_verdict_output(self, result_data: Dict[str, Any]) -> GuardrailResult:
        """Ensure verdict has all required fields and valid values.

        Args:
            result_data: The detection pipeline output dict.

        Returns:
            GuardrailResult with missing/invalid field violations.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("validate_verdict_output"):
            return result

        # Check required fields
        missing = [f for f in self.REQUIRED_VERDICT_FIELDS if f not in result_data]
        if missing:
            result.passed = False
            result.violations.append(f"Missing required verdict fields: {missing}")
            result.severity = Severity.ERROR

        # Validate verdict value
        verdict = result_data.get("verdict")
        if verdict is not None and verdict not in ("REAL", "FAKE", "UNCERTAIN"):
            result.passed = False
            result.violations.append(
                f"Invalid verdict value '{verdict}'. Must be REAL, FAKE, or UNCERTAIN."
            )
            result.severity = Severity.ERROR

        # Validate confidence range
        confidence = result_data.get("confidence")
        if confidence is not None:
            if not isinstance(confidence, (int, float)) or not (0.0 <= confidence <= 1.0):
                result.passed = False
                result.violations.append(
                    f"Confidence {confidence} out of range [0.0, 1.0]."
                )
                result.severity = Severity.ERROR

        # Evidence should be a non-empty list for non-UNCERTAIN verdicts
        evidence = result_data.get("evidence")
        if verdict in ("REAL", "FAKE") and (not evidence or not isinstance(evidence, list)):
            result.violations.append(
                f"Verdict is {verdict} but evidence list is empty or missing."
            )
            result.suggestions.append("Provide at least one evidence item for definitive verdicts.")
            result.severity = max(result.severity, Severity.WARNING, key=_severity_rank)

        self._record("validate_verdict_output", result)
        return result

    def verify_evidence_citations(self, result_data: Dict[str, Any]) -> GuardrailResult:
        """Check that all claims in the explanation have supporting evidence.

        Args:
            result_data: The detection pipeline output dict.

        Returns:
            GuardrailResult flagging unsupported claims.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("verify_evidence_citations"):
            return result

        explanation = result_data.get("explanation", "")
        evidence_list = result_data.get("evidence", [])

        if not explanation:
            return result

        # Build set of evidence types / keywords
        evidence_types: Set[str] = set()
        for ev in evidence_list:
            if isinstance(ev, dict):
                evidence_types.add(ev.get("type", "").lower())
                evidence_types.add(ev.get("finding", "").lower()[:40])

        # Check for strong claim words without matching evidence
        claim_keywords = [
            ("audio", {"audio", "voice", "speech", "sound"}),
            ("visual", {"visual", "face", "image", "video", "pixel"}),
            ("biological", {"biological", "rppg", "heart", "blink", "physiological"}),
            ("forensic", {"forensic", "c2pa", "synthid", "watermark", "metadata"}),
        ]

        unsupported: List[str] = []
        explanation_lower = explanation.lower()
        for domain, keywords in claim_keywords:
            # Check if explanation references this domain
            if any(kw in explanation_lower for kw in keywords):
                # Verify there is at least one evidence item for it
                if not any(domain in et for et in evidence_types):
                    unsupported.append(domain)

        if unsupported:
            result.violations.append(
                f"Explanation references domains without supporting evidence: {unsupported}"
            )
            result.suggestions.append(
                "Add evidence items for each domain referenced in the explanation."
            )
            result.severity = Severity.WARNING

        self._record("verify_evidence_citations", result)
        return result

    def check_confidence_calibration(
        self,
        verdict: str,
        confidence: float,
        fusion_scores: Dict[str, float],
    ) -> GuardrailResult:
        """Detect uncalibrated confidence that conflicts with fusion scores.

        A FAKE verdict with very low fusion scores, or a REAL verdict with
        very high fusion scores, indicates miscalibration.

        Args:
            verdict: REAL, FAKE, or UNCERTAIN.
            confidence: Reported confidence 0.0-1.0.
            fusion_scores: Dict of modality scores.

        Returns:
            GuardrailResult flagging calibration issues.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("check_confidence_calibration"):
            return result

        final_score = fusion_scores.get("final", 0.5)

        # High confidence FAKE but low fusion → miscalibrated
        if verdict == "FAKE" and confidence > 0.8 and final_score < 0.3:
            result.violations.append(
                f"Confidence miscalibration: verdict=FAKE confidence={confidence:.2f} "
                f"but fusion_final={final_score:.2f} (low)."
            )
            result.suggestions.append(
                "Re-examine evidence — high confidence contradicts low fusion score."
            )
            result.severity = Severity.WARNING

        # High confidence REAL but high fusion → miscalibrated
        if verdict == "REAL" and confidence > 0.8 and final_score > 0.7:
            result.violations.append(
                f"Confidence miscalibration: verdict=REAL confidence={confidence:.2f} "
                f"but fusion_final={final_score:.2f} (high suspicion)."
            )
            result.suggestions.append(
                "Re-examine evidence — REAL verdict contradicts high fusion suspicion score."
            )
            result.severity = Severity.WARNING

        # Very high confidence on ambiguous fusion
        if confidence > 0.95 and 0.35 < final_score < 0.65:
            result.violations.append(
                f"Overconfident on ambiguous case: confidence={confidence:.2f} "
                f"but fusion_final={final_score:.2f} is in the ambiguous range."
            )
            result.severity = Severity.WARNING

        self._record("check_confidence_calibration", result)
        return result

    def detect_hallucination(
        self,
        agent_output: Dict[str, Any],
        detection_state: Dict[str, Any],
    ) -> GuardrailResult:
        """Check for fabricated evidence in agent outputs.

        Compares claims in the agent output against what is actually present
        in the detection state. Flags references to modalities or scores
        that were never analyzed.

        Args:
            agent_output: The agent's produced output dict.
            detection_state: The full pipeline state with actual results.

        Returns:
            GuardrailResult flagging hallucinated evidence.
        """
        result = GuardrailResult()
        if not self._is_check_enabled("detect_hallucination"):
            return result

        hallucinations: List[str] = []

        # Check if output references results that were skipped or absent
        modality_keys = {
            "visual": "visual_result",
            "audio": "audio_result",
            "biological": "biological_result",
            "av_sync": "av_sync_result",
            "ocr": "ocr_result",
            "text_forensics": "text_forensics_result",
            "cross_modal": "cross_modal_result",
            "c2pa": "c2pa_result",
            "synthid": "synthid_result",
            "forensic": "forensic_result",
        }

        output_text = json.dumps(agent_output, default=str).lower()

        for modality_name, state_key in modality_keys.items():
            state_result = detection_state.get(state_key, {})
            was_skipped = (
                not state_result
                or state_result.get("skipped", False)
                or state_result.get("error") is not None
            )
            # If the modality was skipped but the agent references it with specific values
            if was_skipped and modality_name in output_text:
                # Check for numeric claims about this skipped modality
                pattern = rf"{modality_name}[^.]*\d+\.\d+"
                if re.search(pattern, output_text):
                    hallucinations.append(
                        f"Agent references '{modality_name}' with specific values, "
                        f"but that modality was skipped/errored."
                    )

        # Check for fabricated confidence scores
        evidence_list = agent_output.get("evidence", [])
        if isinstance(evidence_list, list):
            for ev in evidence_list:
                if isinstance(ev, dict):
                    ev_type = ev.get("type", "")
                    state_key = modality_keys.get(ev_type, "")
                    if state_key:
                        state_result = detection_state.get(state_key, {})
                        if not state_result or state_result.get("skipped", False):
                            hallucinations.append(
                                f"Evidence item references skipped modality '{ev_type}'."
                            )

        if hallucinations:
            result.passed = False
            result.violations = hallucinations
            result.suggestions.append(
                "Remove or correct evidence items that reference skipped modalities."
            )
            result.severity = Severity.ERROR

        self._record("detect_hallucination", result)
        return result

    def get_stats(self) -> List[Dict[str, Any]]:
        """Return guardrail statistics for dashboard display.

        Since guardrail results are recorded in per-analysis traces rather than
        a persistent history, this returns the current configuration status.
        """
        guardrail_defs = [
            ("input_validation", "Input Validation"),
            ("output_validation", "Output Validation"),
            ("evidence_citation_check", "Evidence Citation"),
            ("confidence_calibration", "Confidence Calibration"),
            ("hallucination_detection", "Hallucination Detection"),
        ]
        stats = []
        for key, display_name in guardrail_defs:
            enabled = self._is_check_enabled(key)
            stats.append({
                "name": display_name,
                "enabled": enabled,
                "total_checks": 0,
                "passed": 0,
                "failed": 0,
                "pass_rate": 1.0,
            })
        return stats


# ─────────────────────────────────────────────────────────────────────
# HandoffRouter — dynamic agent routing
# ─────────────────────────────────────────────────────────────────────

class HandoffRouter:
    """Dynamic agent routing inspired by the OpenAI Agents SDK Handoff pattern.

    Routes analysis tasks to specialist agents based on media type, fusion
    scores, detected anomalies, and analysis mode. Supports runtime
    registration of custom specialists and maintains a handoff history
    for traceability.
    """

    # Built-in specialist definitions (name → default trigger conditions)
    _BUILTIN_SPECIALISTS: Dict[str, Dict[str, Any]] = {
        "audio_specialist": {
            "description": "Routes when audio manipulation is detected",
            "trigger_conditions": {
                "media_types": ["audio", "video"],
                "anomaly_types": ["voice_cloning", "tts_artifact", "spectral_anomaly"],
                "min_audio_suspicion": 0.4,
            },
        },
        "visual_specialist": {
            "description": "Routes for image/video visual analysis",
            "trigger_conditions": {
                "media_types": ["image", "video"],
                "anomaly_types": ["face_swap", "gan_fingerprint", "blending_boundary"],
                "min_visual_suspicion": 0.4,
            },
        },
        "multimodal_specialist": {
            "description": "Routes when multiple modalities show anomalies",
            "trigger_conditions": {
                "media_types": ["video"],
                "min_modalities_flagged": 2,
                "min_cross_modal_suspicion": 0.5,
            },
        },
        "forensic_specialist": {
            "description": "Routes for deep forensic analysis (C2PA, SynthID, metadata)",
            "trigger_conditions": {
                "analysis_modes": ["forensic", "precise"],
                "anomaly_types": ["metadata_inconsistency", "c2pa_failure", "synthid_detected"],
                "min_forensic_suspicion": 0.3,
            },
        },
        "realtime_specialist": {
            "description": "Routes for real-time stream analysis with low-latency requirements",
            "trigger_conditions": {
                "analysis_modes": ["realtime"],
                "media_types": ["video", "livestream"],
                "max_latency_ms": 500,
            },
        },
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        raw = config or _load_agents_config().get("handoff_router", {})
        self._config = raw
        self.enabled = raw.get("enabled", True)

        # Specialist registry: name → SpecialistAgent
        self._specialists: Dict[str, SpecialistAgent] = {}

        # Handoff history for the current session
        self._handoff_history: List[HandoffEvent] = []

        # Active trace (optional)
        self._trace: Optional[HandoffTrace] = None

        # Register built-in specialists with placeholder handlers
        for name, spec in self._BUILTIN_SPECIALISTS.items():
            self._specialists[name] = SpecialistAgent(
                name=name,
                handler=self._builtin_handler,
                description=spec["description"],
                trigger_conditions=spec["trigger_conditions"],
            )

        logger.info(
            f"HandoffRouter initialized: enabled={self.enabled}, "
            f"specialists={list(self._specialists.keys())}"
        )

    def attach_trace(self, trace: HandoffTrace) -> None:
        """Attach a HandoffTrace for event logging."""
        self._trace = trace

    # ── registration ──

    def register_specialist(
        self,
        name: str,
        handler: Callable[..., Coroutine[Any, Any, Dict[str, Any]]],
        description: str,
        trigger_conditions: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Register a specialist agent for dynamic routing.

        Args:
            name: Unique name for this specialist.
            handler: Async callable that processes the state.
            description: Human-readable description of the specialist's role.
            trigger_conditions: Dict specifying when to route to this specialist.
        """
        self._specialists[name] = SpecialistAgent(
            name=name,
            handler=handler,
            description=description,
            trigger_conditions=trigger_conditions or {},
        )
        logger.info(f"[HandoffRouter] Registered specialist: {name}")

    # ── triage ──

    def triage(self, state: Dict[str, Any]) -> RoutingDecision:
        """Analyze input state and determine which specialists to route to.

        Evaluates each registered specialist's trigger conditions against
        the current state and returns a prioritized routing decision.

        Args:
            state: The current DetectionState dict.

        Returns:
            RoutingDecision with target agents, reasoning, and priority order.
        """
        if not self.enabled:
            return RoutingDecision(
                target_agents=[],
                reasoning=["HandoffRouter is disabled"],
                priority_order=[],
            )

        media_type = state.get("media_type", "unknown")
        fusion_scores = state.get("fusion_scores", {})
        analysis_mode = state.get("analysis_mode", "precise")
        errors = state.get("errors", [])

        # Collect anomaly indicators from individual results
        detected_anomalies = self._collect_anomalies(state)
        modalities_flagged = self._count_flagged_modalities(state)

        matched: List[Tuple[str, float, List[str]]] = []  # (name, score, reasons)

        for name, specialist in self._specialists.items():
            tc = specialist.trigger_conditions
            score = 0.0
            reasons: List[str] = []

            # Media type match
            allowed_types = tc.get("media_types", [])
            if allowed_types and media_type in allowed_types:
                score += 1.0
                reasons.append(f"media_type '{media_type}' matches")

            # Analysis mode match
            allowed_modes = tc.get("analysis_modes", [])
            if allowed_modes and analysis_mode in allowed_modes:
                score += 1.5
                reasons.append(f"analysis_mode '{analysis_mode}' matches")

            # Anomaly type match
            anomaly_types = tc.get("anomaly_types", [])
            if anomaly_types:
                overlap = set(anomaly_types) & detected_anomalies
                if overlap:
                    score += len(overlap) * 0.5
                    reasons.append(f"anomalies detected: {sorted(overlap)}")

            # Fusion score thresholds
            for threshold_key in [
                "min_audio_suspicion", "min_visual_suspicion",
                "min_forensic_suspicion", "min_cross_modal_suspicion",
            ]:
                threshold_val = tc.get(threshold_key)
                if threshold_val is not None:
                    domain = threshold_key.replace("min_", "").replace("_suspicion", "")
                    domain_score = fusion_scores.get(domain, fusion_scores.get("final", 0.0))
                    if domain_score >= threshold_val:
                        score += 1.0
                        reasons.append(
                            f"{domain} score {domain_score:.2f} >= threshold {threshold_val}"
                        )

            # Multimodal flag count
            min_modalities = tc.get("min_modalities_flagged")
            if min_modalities is not None and modalities_flagged >= min_modalities:
                score += 2.0
                reasons.append(
                    f"{modalities_flagged} modalities flagged >= {min_modalities}"
                )

            if score > 0:
                matched.append((name, score, reasons))

        # Sort by score descending
        matched.sort(key=lambda x: x[1], reverse=True)

        target_agents = [m[0] for m in matched]
        all_reasoning = []
        for name, score, reasons in matched:
            all_reasoning.append(f"{name} (score={score:.1f}): {'; '.join(reasons)}")

        if not target_agents:
            all_reasoning.append("No specialist matched — using default pipeline.")

        decision = RoutingDecision(
            target_agents=target_agents,
            reasoning=all_reasoning,
            priority_order=target_agents,
            parallel=len(target_agents) > 1 and analysis_mode != "realtime",
            metadata={
                "media_type": media_type,
                "analysis_mode": analysis_mode,
                "modalities_flagged": modalities_flagged,
                "anomalies": sorted(detected_anomalies),
            },
        )

        logger.info(
            f"[HandoffRouter] Triage result: {len(target_agents)} specialists matched "
            f"for media_type={media_type}, mode={analysis_mode}"
        )
        return decision

    def get_routing_decision(self, state: Dict[str, Any]) -> RoutingDecision:
        """Return recommended routing with reasoning (alias for triage).

        Args:
            state: The current DetectionState dict.

        Returns:
            RoutingDecision with recommended routing and reasoning.
        """
        return self.triage(state)

    # ── handoff ──

    async def handoff(
        self,
        from_agent: str,
        to_agent: str,
        state: Dict[str, Any],
        reason: str = "",
    ) -> Dict[str, Any]:
        """Transfer control from one agent to another.

        Records the handoff event, invokes the target specialist's handler,
        and returns the result. Degrades gracefully if the target specialist
        is not registered or its handler fails.

        Args:
            from_agent: Name of the source agent.
            to_agent: Name of the target specialist.
            state: The current detection state to pass.
            reason: Human-readable reason for the handoff.

        Returns:
            Dict with the specialist's output, or a fallback error dict.
        """
        event = HandoffEvent(
            from_agent=from_agent,
            to_agent=to_agent,
            reason=reason or HandoffReason.FALLBACK.value,
        )
        self._handoff_history.append(event)

        if self._trace is not None:
            self._trace.add_handoff(from_agent, to_agent, reason)

        logger.info(f"[Handoff] {from_agent} → {to_agent}: {reason}")

        specialist = self._specialists.get(to_agent)
        if specialist is None:
            logger.error(f"[Handoff] Specialist '{to_agent}' not registered — skipping")
            return {
                "error": f"Specialist '{to_agent}' not found",
                "handoff_from": from_agent,
                "handoff_to": to_agent,
                "skipped": True,
            }

        try:
            start = time.time()
            result = await specialist.handler(state, specialist_name=to_agent)
            duration = time.time() - start

            if self._trace is not None:
                self._trace.add_span(to_agent, duration, {"handoff_from": from_agent})

            logger.info(f"[Handoff] {to_agent} completed in {duration:.2f}s")
            return result

        except Exception as e:
            logger.error(f"[Handoff] {to_agent} handler failed: {e}")
            return {
                "error": str(e),
                "handoff_from": from_agent,
                "handoff_to": to_agent,
                "skipped": True,
            }

    @property
    def handoff_history(self) -> List[Dict[str, Any]]:
        """Return serializable handoff history."""
        return [h.to_dict() for h in self._handoff_history]

    # ── internal helpers ──

    def _collect_anomalies(self, state: Dict[str, Any]) -> Set[str]:
        """Extract detected anomaly types from state results."""
        anomalies: Set[str] = set()

        # Visual anomalies
        visual = state.get("visual_result", {})
        if visual and not visual.get("skipped"):
            if visual.get("is_suspicious"):
                anomalies.add("visual_anomaly")
            if visual.get("fake_probability", 0) > 0.6:
                anomalies.add("gan_fingerprint")
            method = visual.get("method", "")
            if "face" in method.lower():
                anomalies.add("face_swap")

        # Audio anomalies
        audio = state.get("audio_result", {})
        if audio and not audio.get("skipped"):
            if audio.get("is_suspicious"):
                anomalies.add("spectral_anomaly")
            if audio.get("fake_probability", 0) > 0.6:
                anomalies.add("voice_cloning")
                anomalies.add("tts_artifact")

        # Biological anomalies
        bio = state.get("biological_result", {})
        if bio and not bio.get("skipped"):
            if bio.get("fake_probability", 0) > 0.5:
                anomalies.add("biological_anomaly")

        # A/V sync anomalies
        av_sync = state.get("av_sync_result", {})
        if av_sync and not av_sync.get("skipped"):
            if av_sync.get("is_suspicious"):
                anomalies.add("av_sync_mismatch")

        # Cross-modal anomalies
        cross_modal = state.get("cross_modal_result", {})
        if cross_modal and not cross_modal.get("skipped"):
            anomaly_summary = cross_modal.get("anomaly_summary", {})
            if anomaly_summary.get("critical", 0) > 0:
                anomalies.add("cross_modal_critical")

        # Provenance anomalies
        c2pa = state.get("c2pa_result", {})
        if c2pa and not c2pa.get("skipped"):
            if c2pa.get("is_suspicious") or c2pa.get("status") == "failed":
                anomalies.add("c2pa_failure")
                anomalies.add("metadata_inconsistency")

        synthid = state.get("synthid_result", {})
        if synthid and not synthid.get("skipped"):
            if synthid.get("detected"):
                anomalies.add("synthid_detected")

        return anomalies

    def _count_flagged_modalities(self, state: Dict[str, Any]) -> int:
        """Count how many modalities have raised suspicion flags."""
        count = 0
        modality_checks = [
            ("visual_result", "is_suspicious"),
            ("audio_result", "is_suspicious"),
            ("biological_result", "fake_probability"),
            ("av_sync_result", "is_suspicious"),
            ("cross_modal_result", "verdict"),
        ]

        for key, flag_field in modality_checks:
            result = state.get(key, {})
            if not result or result.get("skipped"):
                continue
            flag_value = result.get(flag_field)
            if flag_value is True:
                count += 1
            elif isinstance(flag_value, (int, float)) and flag_value > 0.5:
                count += 1
            elif flag_value == "FAKE":
                count += 1

        return count

    @staticmethod
    async def _builtin_handler(
        state: Dict[str, Any],
        specialist_name: str = "unknown",
    ) -> Dict[str, Any]:
        """Default placeholder handler for built-in specialists.

        In production, these are replaced via ``register_specialist`` with
        actual detection logic. The placeholder returns a pass-through
        acknowledging the handoff.
        """
        logger.debug(f"[BuiltinHandler] {specialist_name} — placeholder execution")
        return {
            "specialist": specialist_name,
            "status": "placeholder",
            "message": (
                f"Built-in specialist '{specialist_name}' executed with placeholder handler. "
                f"Register a real handler via register_specialist() for production use."
            ),
        }


# ─────────────────────────────────────────────────────────────────────
# Module-level singletons
# ─────────────────────────────────────────────────────────────────────

_handoff_router: Optional[HandoffRouter] = None
_guardrail_system: Optional[GuardrailSystem] = None


def get_handoff_router() -> HandoffRouter:
    """Get or create the HandoffRouter singleton."""
    global _handoff_router
    if _handoff_router is None:
        _handoff_router = HandoffRouter()
    return _handoff_router


def get_guardrail_system() -> GuardrailSystem:
    """Get or create the GuardrailSystem singleton."""
    global _guardrail_system
    if _guardrail_system is None:
        _guardrail_system = GuardrailSystem()
    return _guardrail_system
