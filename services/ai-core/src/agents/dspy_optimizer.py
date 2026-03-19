"""
dspy_optimizer.py - DSPy Automatic Prompt Optimization Engine for TruthLens

Automatically optimizes agent prompts for CrewAI (12 expert agents) and AutoGen
(debate system) using DSPy's BootstrapFewShot and MIPROv2 optimizers. Loads
training data from detection history JSON logs, supports Ollama backend via
dspy.OllamaLocal, and tracks optimization metrics (accuracy, F1, etc.).

Supports hybrid inference: Ollama (dev) / vLLM (production) via INFERENCE_ENGINE env var.
"""
import json
import time
import copy
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

from loguru import logger
import yaml

# ---------------------------------------------------------------------------
# Graceful DSPy import with availability flag
# ---------------------------------------------------------------------------
DSPY_AVAILABLE = False
try:
    import dspy
    from dspy import Signature, InputField, OutputField
    DSPY_AVAILABLE = True
    logger.info("DSPy loaded successfully")
except ImportError:
    dspy = None  # type: ignore[assignment]
    Signature = object  # type: ignore[assignment,misc]
    InputField = None  # type: ignore[assignment]
    OutputField = None  # type: ignore[assignment]
    logger.warning("DSPy not available - prompt optimization disabled")


# ============================================================================
# DSPy Signatures for each detection task
# ============================================================================

if DSPY_AVAILABLE:

    class VisualForensicsSignature(dspy.Signature):
        """Analyze visual artifacts, face manipulation traces, GAN fingerprints,
        and compression anomalies to determine if media is manipulated.

        Given detection evidence from visual analysis (fake probability, laplacian
        variance, face detection rate, VLM descriptions), produce a forensic
        assessment with verdict (REAL/FAKE/UNCERTAIN), confidence score, and
        detailed reasoning citing specific visual indicators."""

        evidence: str = dspy.InputField(
            desc="Structured visual analysis evidence including fake_probability, "
                 "laplacian variance, face detection rate, and VLM descriptions"
        )
        media_type: str = dspy.InputField(
            desc="Type of media being analyzed: video, image, or audio"
        )
        verdict: str = dspy.OutputField(
            desc="Detection verdict: one of REAL, FAKE, or UNCERTAIN"
        )
        confidence: float = dspy.OutputField(
            desc="Confidence score between 0.0 and 1.0"
        )
        reasoning: str = dspy.OutputField(
            desc="Detailed forensic reasoning with specific visual artifact citations"
        )

    class AudioForensicsSignature(dspy.Signature):
        """Analyze audio signals for voice cloning, TTS artifacts, spectral
        anomalies, and audio-visual synchronization issues.

        Given audio analysis evidence (MFCC statistics, zero-crossing rate,
        spectral centroid, fake probability), produce an audio forensic
        assessment with verdict, confidence, and reasoning."""

        evidence: str = dspy.InputField(
            desc="Structured audio analysis evidence including MFCC std, ZCR std, "
                 "spectral centroid mean, and fake probability"
        )
        has_audio: bool = dspy.InputField(
            desc="Whether the media contains an audio track"
        )
        verdict: str = dspy.OutputField(
            desc="Detection verdict: one of REAL, FAKE, or UNCERTAIN"
        )
        confidence: float = dspy.OutputField(
            desc="Confidence score between 0.0 and 1.0"
        )
        reasoning: str = dspy.OutputField(
            desc="Detailed audio forensic reasoning citing spectral indicators"
        )

    class BiometricAnalysisSignature(dspy.Signature):
        """Evaluate biological signals including rPPG heart rate, eye blink
        patterns, HRV, and physiological consistency to verify liveness.

        Given biometric evidence (heart rate, HRV, SNR, blink anomalies,
        physiological validity), produce a biometric assessment determining
        whether the biological signals are consistent with a live subject."""

        evidence: str = dspy.InputField(
            desc="Structured biometric evidence including rPPG heart rate, HRV, SNR, "
                 "eye blink anomalies, and physiological validity scores"
        )
        frame_count: int = dspy.InputField(
            desc="Number of video frames analyzed for biological signals"
        )
        verdict: str = dspy.OutputField(
            desc="Detection verdict: one of REAL, FAKE, or UNCERTAIN"
        )
        confidence: float = dspy.OutputField(
            desc="Confidence score between 0.0 and 1.0"
        )
        reasoning: str = dspy.OutputField(
            desc="Detailed biometric reasoning citing specific physiological indicators"
        )

    class CrossModalSignature(dspy.Signature):
        """Verify cross-modal consistency between visual, audio, text, and
        temporal signals to detect multi-modal manipulation.

        Given cross-modal verification results (audio-text consistency,
        visual-text consistency, temporal text consistency, overall score),
        produce a cross-modal assessment of content authenticity."""

        evidence: str = dspy.InputField(
            desc="Structured cross-modal verification results including audio-text, "
                 "visual-text, and temporal consistency scores with anomaly details"
        )
        modalities_present: str = dspy.InputField(
            desc="Comma-separated list of modalities present: visual, audio, text"
        )
        verdict: str = dspy.OutputField(
            desc="Detection verdict: one of REAL, FAKE, or UNCERTAIN"
        )
        confidence: float = dspy.OutputField(
            desc="Confidence score between 0.0 and 1.0"
        )
        reasoning: str = dspy.OutputField(
            desc="Detailed cross-modal reasoning citing specific consistency issues"
        )

    class FinalVerdictSignature(dspy.Signature):
        """Synthesize all expert analyses (visual, audio, biometric, cross-modal,
        OCR, A/V sync) into a final verdict with confidence score and evidence
        chain for deepfake detection.

        Given fusion scores and individual expert assessments, produce the
        definitive verdict resolving any conflicting signals, with a calibrated
        confidence score and an ordered evidence chain."""

        fusion_scores: str = dspy.InputField(
            desc="JSON string of fusion scores from all detection modalities"
        )
        expert_assessments: str = dspy.InputField(
            desc="Concatenated expert assessments from visual, audio, biometric, "
                 "and cross-modal analyses"
        )
        debate_summary: str = dspy.InputField(
            desc="Summary of adversarial debate result if conducted, or empty string"
        )
        verdict: str = dspy.OutputField(
            desc="Final detection verdict: one of REAL, FAKE, or UNCERTAIN"
        )
        confidence: float = dspy.OutputField(
            desc="Calibrated confidence score between 0.0 and 1.0"
        )
        evidence_chain: str = dspy.OutputField(
            desc="Ordered evidence chain supporting the verdict with severity levels"
        )
        reasoning: str = dspy.OutputField(
            desc="Comprehensive reasoning synthesizing all expert opinions"
        )

else:
    # Placeholder classes when DSPy is not installed
    class VisualForensicsSignature:  # type: ignore[no-redef]
        pass

    class AudioForensicsSignature:  # type: ignore[no-redef]
        pass

    class BiometricAnalysisSignature:  # type: ignore[no-redef]
        pass

    class CrossModalSignature:  # type: ignore[no-redef]
        pass

    class FinalVerdictSignature:  # type: ignore[no-redef]
        pass


# ============================================================================
# Evaluation metric functions
# ============================================================================

def detection_accuracy_metric(
    example: Any,
    prediction: Any,
    trace: Any = None,
) -> float:
    """Evaluate whether the predicted verdict matches the ground-truth label.

    Returns 1.0 for exact match, 0.5 for UNCERTAIN predictions on
    borderline cases, and 0.0 for mismatches.

    Args:
        example: DSPy example with a ``verdict`` label (REAL/FAKE/UNCERTAIN).
        prediction: DSPy prediction with a ``verdict`` output.
        trace: Optional trace object (unused, required by DSPy API).

    Returns:
        Accuracy score between 0.0 and 1.0.
    """
    true_verdict = getattr(example, "verdict", "").upper().strip()
    pred_verdict = getattr(prediction, "verdict", "").upper().strip()

    # Normalise common variations
    for v in (true_verdict, pred_verdict):
        if v not in {"REAL", "FAKE", "UNCERTAIN"}:
            # Try extracting from longer strings
            for label in ("FAKE", "REAL", "UNCERTAIN"):
                if label in v:
                    v = label
                    break

    if pred_verdict == true_verdict:
        return 1.0

    # Partial credit: UNCERTAIN is acceptable on borderline ground-truth
    if pred_verdict == "UNCERTAIN" and true_verdict in {"REAL", "FAKE"}:
        gt_confidence = getattr(example, "confidence", 1.0)
        if isinstance(gt_confidence, str):
            try:
                gt_confidence = float(gt_confidence)
            except (ValueError, TypeError):
                gt_confidence = 1.0
        # If ground-truth confidence is low, UNCERTAIN is reasonable
        if gt_confidence < 0.6:
            return 0.5

    return 0.0


def evidence_quality_metric(
    example: Any,
    prediction: Any,
    trace: Any = None,
) -> float:
    """Evaluate the quality of the evidence/reasoning produced by the model.

    Checks that reasoning is non-empty, contains specific forensic terms,
    and that the confidence is well-calibrated relative to the verdict.

    Args:
        example: DSPy example with ground-truth data.
        prediction: DSPy prediction with ``reasoning`` and ``confidence`` outputs.
        trace: Optional trace object (unused, required by DSPy API).

    Returns:
        Quality score between 0.0 and 1.0.
    """
    reasoning = getattr(prediction, "reasoning", "") or ""
    confidence = getattr(prediction, "confidence", 0.5)
    verdict = getattr(prediction, "verdict", "UNCERTAIN")

    if isinstance(confidence, str):
        try:
            confidence = float(confidence)
        except (ValueError, TypeError):
            confidence = 0.5

    score = 0.0

    # Non-empty reasoning with sufficient detail
    if len(reasoning) > 20:
        score += 0.3
    if len(reasoning) > 100:
        score += 0.1

    # Contains forensic terminology
    forensic_terms = [
        "artifact", "anomaly", "manipulation", "consistency", "frequency",
        "spectral", "compression", "temporal", "physiological", "blink",
        "heart rate", "rppg", "mfcc", "laplacian", "face", "lip-sync",
        "watermark", "gan", "diffusion", "synthetic", "cloning",
    ]
    terms_found = sum(1 for t in forensic_terms if t.lower() in reasoning.lower())
    score += min(terms_found * 0.05, 0.3)

    # Confidence calibration: high confidence should align with clear verdicts
    if verdict.upper() in {"REAL", "FAKE"} and confidence >= 0.7:
        score += 0.2
    elif verdict.upper() == "UNCERTAIN" and 0.3 <= confidence <= 0.7:
        score += 0.2
    elif confidence > 0.0:
        score += 0.1

    return min(score, 1.0)


# ============================================================================
# Configuration helpers
# ============================================================================

def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML.

    Searches for ``agents_config.yaml`` in the standard config directory
    relative to this file's location.
    """
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _save_agents_config(config: Dict[str, Any]) -> None:
    """Persist agent configuration back to YAML."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    logger.info(f"Saved agents config to {config_path}")


def _load_analysis_history(limit: int = 500) -> List[Dict[str, Any]]:
    """Load detection history from the JSON log file.

    Searches for ``analysis_history.json`` in the standard logs directory.

    Args:
        limit: Maximum number of recent entries to load.

    Returns:
        List of history entry dicts, most recent first.
    """
    log_paths = [
        Path(__file__).resolve().parent.parent / "logs" / "analysis_history.json",
        Path(__file__).resolve().parent.parent.parent.parent.parent / "logs" / "analysis_history.json",
    ]
    for log_path in log_paths:
        if log_path.exists():
            try:
                with open(log_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data[-limit:]
                logger.warning(f"analysis_history.json is not a list, skipping")
            except (json.JSONDecodeError, IOError) as exc:
                logger.warning(f"Failed to load analysis history from {log_path}: {exc}")
    return []


# ============================================================================
# DSPy Optimizer class
# ============================================================================

class DSPyOptimizer:
    """DSPy-based automatic prompt optimization engine for TruthLens.

    Loads training data from detection history, optimizes agent prompts
    using BootstrapFewShot and MIPROv2, and can update CrewAI / AutoGen
    agent system messages with optimized prompts.

    Usage::

        optimizer = DSPyOptimizer()
        metrics = optimizer.optimize_agent_prompts()
        prompt = optimizer.get_optimized_prompt("visual_forensics_expert")
    """

    # Mapping from signature names to the signature classes
    SIGNATURE_REGISTRY: Dict[str, type] = {}

    def __init__(self) -> None:
        self._full_config: Dict[str, Any] = _load_agents_config()
        self.config: Dict[str, Any] = self._full_config.get("dspy", {})
        self.enabled: bool = self.config.get("enabled", False) and DSPY_AVAILABLE

        # Optimization state
        self._lm: Optional[Any] = None  # dspy language model handle
        self._optimized_prompts: Dict[str, str] = {}
        self._optimization_metrics: Dict[str, Any] = {}
        self._training_set: List[Any] = []
        self._validation_set: List[Any] = []

        # Build signature registry if available
        if DSPY_AVAILABLE:
            self.SIGNATURE_REGISTRY = {
                "visual_forensics": VisualForensicsSignature,
                "audio_forensics": AudioForensicsSignature,
                "biometric_analysis": BiometricAnalysisSignature,
                "cross_modal": CrossModalSignature,
                "final_verdict": FinalVerdictSignature,
            }

        if self.enabled:
            self._init_dspy_backend()
        else:
            reason = "DSPy not installed" if not DSPY_AVAILABLE else "disabled in config"
            logger.info(f"DSPy optimizer not active ({reason})")

    # ------------------------------------------------------------------
    # Backend initialisation
    # ------------------------------------------------------------------

    def _init_dspy_backend(self) -> None:
        """Initialise the DSPy language model backend (Ollama or vLLM)."""
        if not DSPY_AVAILABLE:
            return

        try:
            backend = self.config.get("backend", "ollama")
            model_name = self.config.get("model_name", "llama3.2:3b")
            base_url = self.config.get("base_url", "http://localhost:11434")
            temperature = self.config.get("temperature", 0.1)
            max_tokens = self.config.get("max_tokens", 2048)

            if backend == "ollama":
                self._lm = dspy.OllamaLocal(
                    model=model_name,
                    base_url=base_url,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                logger.info(
                    f"DSPy Ollama backend initialised: model={model_name}, "
                    f"base_url={base_url}"
                )
            elif backend == "vllm":
                # vLLM exposes an OpenAI-compatible API
                vllm_url = self.config.get("vllm_url", "http://localhost:8000/v1")
                api_key = self.config.get("api_key", "EMPTY")
                self._lm = dspy.LM(
                    model=f"openai/{model_name}",
                    api_base=vllm_url,
                    api_key=api_key,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                logger.info(
                    f"DSPy vLLM backend initialised: model={model_name}, "
                    f"url={vllm_url}"
                )
            else:
                logger.warning(f"Unknown DSPy backend '{backend}', falling back to Ollama")
                self._lm = dspy.OllamaLocal(
                    model=model_name,
                    base_url=base_url,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )

            dspy.configure(lm=self._lm)

        except Exception as exc:
            logger.error(f"DSPy backend initialisation failed: {exc}")
            self.enabled = False

    # ------------------------------------------------------------------
    # Training data preparation
    # ------------------------------------------------------------------

    def _prepare_training_data(
        self,
        history: Optional[List[Dict[str, Any]]] = None,
        train_ratio: float = 0.8,
    ) -> Tuple[List[Any], List[Any]]:
        """Convert detection history entries into DSPy Example objects.

        Splits into training and validation sets according to *train_ratio*.

        Args:
            history: Pre-loaded history entries, or ``None`` to load from disk.
            train_ratio: Fraction of data for training (rest is validation).

        Returns:
            Tuple of (training_examples, validation_examples).
        """
        if not DSPY_AVAILABLE:
            return [], []

        if history is None:
            history = _load_analysis_history()

        if not history:
            logger.warning("No detection history available for training data")
            return [], []

        examples: List[Any] = []
        for entry in history:
            verdict = entry.get("verdict", "")
            if verdict not in {"REAL", "FAKE", "UNCERTAIN"}:
                continue

            confidence = entry.get("confidence", 0.5)
            media_type = entry.get("media_type", "unknown")
            fusion_scores = entry.get("fusion_scores", {})
            job_id = entry.get("job_id", entry.get("id", ""))

            # Build a synthetic evidence string from available fields
            evidence_parts: List[str] = [
                f"media_type={media_type}",
                f"confidence={confidence}",
            ]
            if fusion_scores:
                evidence_parts.append(f"fusion_scores={json.dumps(fusion_scores)}")

            details = entry.get("details", {})
            if isinstance(details, dict):
                for key, val in details.items():
                    if isinstance(val, dict) and not val.get("skipped"):
                        fp = val.get("fake_probability")
                        if fp is not None:
                            evidence_parts.append(f"{key}_fake_prob={fp}")

            evidence_text = "; ".join(evidence_parts)

            example = dspy.Example(
                evidence=evidence_text,
                media_type=media_type,
                fusion_scores=json.dumps(fusion_scores) if fusion_scores else "{}",
                expert_assessments="",
                debate_summary="",
                has_audio=True,
                frame_count=0,
                modalities_present="visual,audio",
                verdict=verdict,
                confidence=confidence,
                reasoning="",
                evidence_chain="",
            ).with_inputs(
                "evidence", "media_type", "fusion_scores",
                "expert_assessments", "debate_summary",
                "has_audio", "frame_count", "modalities_present",
            )
            examples.append(example)

        # Shuffle deterministically by job_id hash for reproducibility
        examples.sort(key=lambda e: hash(getattr(e, "evidence", "")))

        split_idx = max(1, int(len(examples) * train_ratio))
        train_set = examples[:split_idx]
        val_set = examples[split_idx:] if split_idx < len(examples) else examples[-1:]

        logger.info(
            f"Prepared {len(train_set)} training / {len(val_set)} validation examples "
            f"from {len(history)} history entries"
        )

        self._training_set = train_set
        self._validation_set = val_set
        return train_set, val_set

    # ------------------------------------------------------------------
    # Core optimisation routines
    # ------------------------------------------------------------------

    def optimize_agent_prompts(
        self,
        method: str = "bootstrap",
        max_demos: int = 4,
        num_candidates: int = 10,
        eval_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Optimise all agent prompts using detection history as eval data.

        Supports two strategies:
          - ``"bootstrap"`` -- uses ``dspy.BootstrapFewShot`` for few-shot
            prompt optimisation (fast, good baseline).
          - ``"mipro"`` -- uses ``dspy.MIPROv2`` for advanced multi-instruction
            prompt optimisation (slower, higher ceiling).

        Args:
            method: Optimisation method, ``"bootstrap"`` or ``"mipro"``.
            max_demos: Maximum number of few-shot demonstrations.
            num_candidates: Number of candidate prompts for MIPROv2.
            eval_kwargs: Extra keyword arguments forwarded to the evaluator.

        Returns:
            Dict of optimisation metrics per agent/signature.
        """
        if not self.enabled:
            logger.warning("DSPy optimizer is not enabled, returning empty metrics")
            return {"status": "disabled"}

        train_set, val_set = self._prepare_training_data()
        if not train_set:
            logger.warning("No training data, cannot optimise prompts")
            return {"status": "no_training_data"}

        results: Dict[str, Any] = {
            "method": method,
            "timestamp": datetime.utcnow().isoformat(),
            "training_size": len(train_set),
            "validation_size": len(val_set),
            "signatures": {},
        }

        for sig_name, sig_cls in self.SIGNATURE_REGISTRY.items():
            logger.info(f"Optimising signature: {sig_name} (method={method})")
            try:
                metric_result = self._optimize_single_signature(
                    sig_name=sig_name,
                    sig_cls=sig_cls,
                    train_set=train_set,
                    val_set=val_set,
                    method=method,
                    max_demos=max_demos,
                    num_candidates=num_candidates,
                )
                results["signatures"][sig_name] = metric_result
            except Exception as exc:
                logger.error(f"Optimisation failed for {sig_name}: {exc}")
                results["signatures"][sig_name] = {"status": "error", "error": str(exc)}

        # Persist results
        self._optimization_metrics = results
        self._save_optimization_results(results)
        self._apply_optimized_prompts_to_config()

        logger.info(
            f"Prompt optimisation complete: {len(results['signatures'])} signatures, "
            f"method={method}"
        )
        return results

    def _optimize_single_signature(
        self,
        sig_name: str,
        sig_cls: type,
        train_set: List[Any],
        val_set: List[Any],
        method: str = "bootstrap",
        max_demos: int = 4,
        num_candidates: int = 10,
    ) -> Dict[str, Any]:
        """Run optimisation for a single DSPy signature.

        Args:
            sig_name: Human-readable signature name.
            sig_cls: The DSPy Signature class.
            train_set: Training examples.
            val_set: Validation examples.
            method: ``"bootstrap"`` or ``"mipro"``.
            max_demos: Maximum demonstrations for BootstrapFewShot.
            num_candidates: Number of candidates for MIPROv2.

        Returns:
            Dict with optimisation metrics and the optimised prompt text.
        """
        start_time = time.time()
        module = dspy.Predict(sig_cls)

        if method == "mipro":
            optimizer = dspy.MIPROv2(
                metric=detection_accuracy_metric,
                num_candidates=num_candidates,
                init_temperature=1.0,
            )
            optimized_module = optimizer.compile(
                module,
                trainset=train_set,
                max_bootstrapped_demos=max_demos,
                max_labeled_demos=max_demos,
            )
        else:
            optimizer = dspy.BootstrapFewShot(
                metric=detection_accuracy_metric,
                max_bootstrapped_demos=max_demos,
                max_labeled_demos=max_demos,
            )
            optimized_module = optimizer.compile(
                module,
                trainset=train_set,
            )

        # Evaluate on validation set
        accuracy_scores: List[float] = []
        quality_scores: List[float] = []
        predictions_correct = 0
        predictions_total = 0

        for example in val_set:
            try:
                pred = optimized_module(**{
                    k: getattr(example, k)
                    for k in example.inputs().keys()
                    if hasattr(example, k)
                })
                acc = detection_accuracy_metric(example, pred)
                qual = evidence_quality_metric(example, pred)
                accuracy_scores.append(acc)
                quality_scores.append(qual)
                predictions_total += 1
                if acc >= 1.0:
                    predictions_correct += 1
            except Exception as exc:
                logger.debug(f"Validation prediction failed for {sig_name}: {exc}")

        duration = time.time() - start_time

        # Compute aggregate metrics
        avg_accuracy = sum(accuracy_scores) / len(accuracy_scores) if accuracy_scores else 0.0
        avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0

        # Approximate F1 (treating FAKE as positive class)
        tp = fp = fn = 0
        for example in val_set:
            try:
                pred = optimized_module(**{
                    k: getattr(example, k)
                    for k in example.inputs().keys()
                    if hasattr(example, k)
                })
                true_v = getattr(example, "verdict", "").upper()
                pred_v = getattr(pred, "verdict", "").upper()
                if pred_v == "FAKE" and true_v == "FAKE":
                    tp += 1
                elif pred_v == "FAKE" and true_v != "FAKE":
                    fp += 1
                elif pred_v != "FAKE" and true_v == "FAKE":
                    fn += 1
            except Exception:
                pass

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        # Extract optimised prompt text from the compiled module
        optimized_prompt = self._extract_prompt_from_module(optimized_module, sig_name)
        self._optimized_prompts[sig_name] = optimized_prompt

        metrics = {
            "status": "success",
            "accuracy": round(avg_accuracy, 4),
            "evidence_quality": round(avg_quality, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "predictions_correct": predictions_correct,
            "predictions_total": predictions_total,
            "duration_sec": round(duration, 2),
            "optimized_prompt_length": len(optimized_prompt),
        }

        logger.info(
            f"Signature '{sig_name}' optimised: accuracy={avg_accuracy:.3f}, "
            f"F1={f1:.3f}, quality={avg_quality:.3f} ({duration:.1f}s)"
        )
        return metrics

    @staticmethod
    def _extract_prompt_from_module(module: Any, sig_name: str) -> str:
        """Extract the optimised prompt/instruction text from a compiled DSPy module.

        Args:
            module: Compiled DSPy module (Predict or ChainOfThought).
            sig_name: Signature name for logging.

        Returns:
            Optimised prompt string, or empty string on failure.
        """
        try:
            # DSPy modules store demos and instructions on the signature
            if hasattr(module, "demos") and module.demos:
                demo_texts: List[str] = []
                for demo in module.demos:
                    parts = []
                    for key in dir(demo):
                        if not key.startswith("_") and key not in ("inputs", "labels", "with_inputs"):
                            val = getattr(demo, key, None)
                            if val is not None and not callable(val):
                                parts.append(f"{key}: {val}")
                    if parts:
                        demo_texts.append("\n".join(parts))
                return "\n---\n".join(demo_texts)

            # Fallback: try to get the signature docstring (which MIPROv2 may edit)
            sig = getattr(module, "signature", None)
            if sig and hasattr(sig, "__doc__"):
                return sig.__doc__ or ""

        except Exception as exc:
            logger.debug(f"Could not extract prompt from {sig_name}: {exc}")

        return ""

    # ------------------------------------------------------------------
    # Fusion weight optimisation
    # ------------------------------------------------------------------

    def optimize_fusion_weights(
        self,
        eval_dataset: Optional[List[Dict[str, Any]]] = None,
        learning_rate: float = 0.05,
        iterations: int = 50,
    ) -> Dict[str, float]:
        """Auto-tune fusion weights using DSPy-optimised evaluation.

        Uses a simple gradient-free optimisation (coordinate ascent) to
        find the fusion weight vector that maximises detection accuracy
        on the evaluation dataset.

        Args:
            eval_dataset: Labelled evaluation data (list of dicts with
                ``verdict``, ``fusion_scores``). Loaded from history if None.
            learning_rate: Step size for weight adjustment.
            iterations: Number of optimisation iterations.

        Returns:
            Dict of optimised fusion weights keyed by modality name.
        """
        if eval_dataset is None:
            eval_dataset = _load_analysis_history()

        if not eval_dataset:
            logger.warning("No evaluation data for fusion weight optimisation")
            return {}

        # Filter entries that have fusion_scores
        labelled = [
            e for e in eval_dataset
            if e.get("verdict") in {"REAL", "FAKE"}
            and isinstance(e.get("fusion_scores"), dict)
            and e["fusion_scores"]
        ]

        if len(labelled) < 5:
            logger.warning(f"Insufficient labelled data ({len(labelled)}) for fusion weight optimisation")
            return {}

        # Current weights from config
        lg_config = self._full_config.get("langgraph", {})
        weights = dict(lg_config.get("fusion_weights", {
            "visual": 0.25,
            "audio": 0.15,
            "biological": 0.30,
        }))

        modalities = list(weights.keys())
        best_accuracy = 0.0
        best_weights = copy.deepcopy(weights)

        for iteration in range(iterations):
            for mod in modalities:
                for direction in [learning_rate, -learning_rate]:
                    trial_weights = copy.deepcopy(weights)
                    trial_weights[mod] = max(0.01, trial_weights[mod] + direction)

                    # Normalise
                    total = sum(trial_weights.values())
                    trial_weights = {k: v / total for k, v in trial_weights.items()}

                    # Evaluate
                    correct = 0
                    for entry in labelled:
                        scores = entry["fusion_scores"]
                        weighted_sum = sum(
                            scores.get(m, 0.5) * trial_weights.get(m, 0.0)
                            for m in modalities
                        )
                        total_w = sum(
                            trial_weights.get(m, 0.0)
                            for m in modalities
                            if m in scores
                        )
                        fused = weighted_sum / total_w if total_w > 0 else 0.5

                        pred = "FAKE" if fused >= 0.55 else ("REAL" if fused <= 0.35 else "UNCERTAIN")
                        if pred == entry["verdict"]:
                            correct += 1

                    accuracy = correct / len(labelled)
                    if accuracy > best_accuracy:
                        best_accuracy = accuracy
                        best_weights = copy.deepcopy(trial_weights)
                        weights = copy.deepcopy(trial_weights)

        # Persist optimised weights
        if "langgraph" not in self._full_config:
            self._full_config["langgraph"] = {}
        self._full_config["langgraph"]["fusion_weights"] = best_weights
        _save_agents_config(self._full_config)

        logger.info(
            f"Fusion weights optimised: {best_weights} (accuracy={best_accuracy:.3f})"
        )

        self._optimization_metrics["fusion_weights"] = {
            "weights": best_weights,
            "accuracy": round(best_accuracy, 4),
            "dataset_size": len(labelled),
            "iterations": iterations,
        }

        return best_weights

    # ------------------------------------------------------------------
    # Prompt retrieval
    # ------------------------------------------------------------------

    def get_optimized_prompt(self, agent_name: str) -> Optional[str]:
        """Retrieve the optimised prompt for a specific agent.

        Looks up the optimised prompt by agent name. If the agent name maps
        to a known DSPy signature (e.g. ``visual_forensics_expert`` ->
        ``visual_forensics``), returns that signature's optimised prompt.
        Also checks for prompts stored in the config under
        ``dspy.optimized_prompts``.

        Args:
            agent_name: Agent identifier (e.g. ``"visual_forensics_expert"``).

        Returns:
            Optimised prompt string, or ``None`` if not available.
        """
        # Direct match in optimised prompts
        if agent_name in self._optimized_prompts:
            return self._optimized_prompts[agent_name]

        # Map agent names to signature keys
        agent_to_sig: Dict[str, str] = {
            "visual_forensics_expert": "visual_forensics",
            "audio_forensics_expert": "audio_forensics",
            "biometric_analyst": "biometric_analysis",
            "cross_modal_expert": "cross_modal",
            "chief_analyst": "final_verdict",
            "av_sync_expert": "cross_modal",
            "ocr_document_expert": "visual_forensics",
            "frequency_domain_expert": "visual_forensics",
            "dm_detection_expert": "visual_forensics",
            "lip_sync_expert": "audio_forensics",
            "voice_clone_expert": "audio_forensics",
            "legal_evidence_expert": "final_verdict",
            "adversarial_defense_expert": "final_verdict",
        }

        sig_key = agent_to_sig.get(agent_name)
        if sig_key and sig_key in self._optimized_prompts:
            return self._optimized_prompts[sig_key]

        # Fall back to persisted config
        stored = self.config.get("optimized_prompts", {})
        return stored.get(agent_name) or stored.get(sig_key) if sig_key else None

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def evaluate(
        self,
        dataset: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Run evaluation on a labelled dataset and return aggregate metrics.

        If DSPy optimisation has been run, evaluates with the optimised
        modules. Otherwise, evaluates with default (un-optimised) modules.

        Args:
            dataset: List of labelled dicts with ``verdict``, ``confidence``,
                and optionally ``fusion_scores`` / ``details``. Loaded from
                history if ``None``.

        Returns:
            Dict of evaluation metrics (accuracy, F1, precision, recall).
        """
        if not self.enabled:
            return {"status": "disabled"}

        if dataset is None:
            _, val_set = self._prepare_training_data()
        else:
            val_set = []
            for entry in dataset:
                if entry.get("verdict") not in {"REAL", "FAKE", "UNCERTAIN"}:
                    continue
                example = dspy.Example(
                    evidence=json.dumps(entry.get("fusion_scores", {})),
                    media_type=entry.get("media_type", "unknown"),
                    fusion_scores=json.dumps(entry.get("fusion_scores", {})),
                    expert_assessments="",
                    debate_summary="",
                    has_audio=True,
                    frame_count=0,
                    modalities_present="visual,audio",
                    verdict=entry["verdict"],
                    confidence=entry.get("confidence", 0.5),
                    reasoning="",
                    evidence_chain="",
                ).with_inputs(
                    "evidence", "media_type", "fusion_scores",
                    "expert_assessments", "debate_summary",
                    "has_audio", "frame_count", "modalities_present",
                )
                val_set.append(example)

        if not val_set:
            return {"status": "no_data"}

        # Use FinalVerdictSignature for end-to-end evaluation
        module = dspy.Predict(FinalVerdictSignature)

        tp = fp = fn = tn = 0
        accuracy_scores: List[float] = []

        for example in val_set:
            try:
                pred = module(**{
                    k: getattr(example, k)
                    for k in example.inputs().keys()
                    if hasattr(example, k)
                })
                acc = detection_accuracy_metric(example, pred)
                accuracy_scores.append(acc)

                true_v = getattr(example, "verdict", "").upper()
                pred_v = getattr(pred, "verdict", "").upper()
                if pred_v == "FAKE" and true_v == "FAKE":
                    tp += 1
                elif pred_v == "FAKE" and true_v != "FAKE":
                    fp += 1
                elif pred_v != "FAKE" and true_v == "FAKE":
                    fn += 1
                else:
                    tn += 1
            except Exception as exc:
                logger.debug(f"Evaluation prediction failed: {exc}")

        avg_accuracy = sum(accuracy_scores) / len(accuracy_scores) if accuracy_scores else 0.0
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        metrics = {
            "status": "success",
            "dataset_size": len(val_set),
            "accuracy": round(avg_accuracy, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        }

        logger.info(
            f"Evaluation complete: accuracy={avg_accuracy:.3f}, F1={f1:.3f}, "
            f"dataset_size={len(val_set)}"
        )
        return metrics

    # ------------------------------------------------------------------
    # Config integration
    # ------------------------------------------------------------------

    def _apply_optimized_prompts_to_config(self) -> None:
        """Write optimised prompts back into agents_config.yaml.

        Updates the ``dspy.optimized_prompts`` section as well as the
        ``crewai.agents`` and ``autogen.agents`` backstory/system_message
        fields where applicable.
        """
        if not self._optimized_prompts:
            return

        # Store in dspy section
        if "dspy" not in self._full_config:
            self._full_config["dspy"] = {}
        self._full_config["dspy"]["optimized_prompts"] = dict(self._optimized_prompts)
        self._full_config["dspy"]["last_optimized"] = datetime.utcnow().isoformat()
        self._full_config["dspy"]["metrics"] = self._optimization_metrics

        # Update CrewAI agent backstories with optimised prompts
        crewai_agents = self._full_config.get("crewai", {}).get("agents", {})
        agent_sig_map: Dict[str, str] = {
            "visual_forensics_expert": "visual_forensics",
            "audio_forensics_expert": "audio_forensics",
            "biometric_analyst": "biometric_analysis",
            "chief_analyst": "final_verdict",
        }
        for agent_key, sig_key in agent_sig_map.items():
            if sig_key in self._optimized_prompts and agent_key in crewai_agents:
                prompt = self._optimized_prompts[sig_key]
                if prompt:
                    crewai_agents[agent_key]["dspy_optimized_backstory"] = prompt
                    logger.debug(f"Applied DSPy prompt to CrewAI agent '{agent_key}'")

        # Update AutoGen agent system_messages
        autogen_agents = self._full_config.get("autogen", {}).get("agents", {})
        autogen_sig_map: Dict[str, str] = {
            "prosecutor": "final_verdict",
            "defense": "final_verdict",
            "judge": "final_verdict",
        }
        for agent_key, sig_key in autogen_sig_map.items():
            if sig_key in self._optimized_prompts and agent_key in autogen_agents:
                prompt = self._optimized_prompts[sig_key]
                if prompt:
                    autogen_agents[agent_key]["dspy_optimized_system_message"] = prompt
                    logger.debug(f"Applied DSPy prompt to AutoGen agent '{agent_key}'")

        _save_agents_config(self._full_config)
        logger.info("Optimised prompts applied to agents config")

    def _save_optimization_results(self, results: Dict[str, Any]) -> None:
        """Persist optimisation results to a JSON log file."""
        log_dir = Path(__file__).resolve().parent.parent / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "dspy_optimization_history.json"

        history: List[Dict[str, Any]] = []
        if log_path.exists():
            try:
                with open(log_path, "r", encoding="utf-8") as f:
                    history = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        history.append(results)

        # Keep last 100 entries
        if len(history) > 100:
            history = history[-100:]

        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2, ensure_ascii=False)

        logger.debug(f"Saved optimisation results to {log_path}")

    # ------------------------------------------------------------------
    # Utility accessors
    # ------------------------------------------------------------------

    @property
    def is_available(self) -> bool:
        """Whether DSPy is installed and the optimizer is enabled."""
        return self.enabled

    @property
    def optimization_metrics(self) -> Dict[str, Any]:
        """Return the latest optimisation metrics."""
        return self._optimization_metrics

    @property
    def optimized_prompts(self) -> Dict[str, str]:
        """Return all currently held optimised prompts."""
        return dict(self._optimized_prompts)

    def get_optimization_history(self) -> List[Dict[str, Any]]:
        """Return optimization history from saved results file."""
        history_path = self.config.get(
            "optimization_history_path",
            str(Path(__file__).resolve().parent.parent / "logs" / "dspy_optimization_history.json"),
        )
        try:
            p = Path(history_path)
            if p.exists():
                with open(p, "r") as f:
                    import json
                    return json.load(f)
        except Exception as e:
            logger.debug(f"Failed to load optimization history: {e}")
        return []


# ============================================================================
# Module-level singleton
# ============================================================================

_dspy_optimizer: Optional[DSPyOptimizer] = None


def get_dspy_optimizer() -> DSPyOptimizer:
    """Get or create the DSPy optimizer singleton.

    Returns:
        The global :class:`DSPyOptimizer` instance.
    """
    global _dspy_optimizer
    if _dspy_optimizer is None:
        _dspy_optimizer = DSPyOptimizer()
    return _dspy_optimizer
