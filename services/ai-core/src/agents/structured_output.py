"""
structured_output.py - PydanticAI-inspired Type-Safe Structured Output System

Replaces fragile regex parsing of AutoGen Judge / CrewAI expert outputs with
Pydantic v2 validated structured output.  Because TruthLens runs against local
Ollama / vLLM backends (not OpenAI function-calling), this module implements
its own parse-validate-retry loop around raw LLM text responses.

Parse strategy (per call, up to max_retries):
  1. Direct JSON parse of the full response
  2. Extract fenced ```json ... ``` blocks
  3. Key-value heuristic extraction guided by the target schema
  4. Regex fallback with field-level extraction + Pydantic validation
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Literal,
    Optional,
    Tuple,
    Type,
    TypeVar,
)

import yaml
from loguru import logger
from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Configuration loader (same pattern as crewai_verdict / autogen_debate)
# ---------------------------------------------------------------------------

def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


# ============================================================================
# 1. Pydantic Output Models
# ============================================================================

class EvidenceItem(BaseModel):
    """Single piece of forensic evidence produced by a detection module."""

    type: str = Field(..., description="Evidence category (visual, audio, biological, etc.)")
    finding: str = Field(..., description="Human-readable description of the finding")
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(
        default="MEDIUM", description="Severity level of the finding"
    )
    confidence: float = Field(default=0.5, description="Confidence 0-1")
    source_module: str = Field(default="unknown", description="Detection module that produced this evidence")

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp_confidence(cls, v: Any) -> float:
        return max(0.0, min(1.0, float(v)))


class ForensicVerdict(BaseModel):
    """Final forensic verdict aggregating all evidence."""

    verdict: Literal["REAL", "FAKE", "UNCERTAIN"] = Field(
        ..., description="Overall verdict"
    )
    confidence: float = Field(..., description="Confidence 0-1")
    evidence: List[EvidenceItem] = Field(default_factory=list)
    manipulation_type: Optional[str] = Field(
        default=None, description="Detected manipulation type (face-swap, voice-clone, etc.)"
    )
    severity: Literal["low", "medium", "high", "critical"] = Field(default="medium")
    reasoning: str = Field(default="", description="Free-text reasoning")

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp_confidence(cls, v: Any) -> float:
        return max(0.0, min(1.0, float(v)))


class ExpertAnalysis(BaseModel):
    """Structured output from a CrewAI domain expert."""

    expert_name: str = Field(..., description="Name/role of the expert")
    domain: str = Field(default="general", description="Analysis domain")
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"] = Field(default="UNCERTAIN")
    confidence: float = Field(default=0.5)
    key_findings: List[str] = Field(default_factory=list)
    risk_factors: List[str] = Field(default_factory=list)

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp_confidence(cls, v: Any) -> float:
        return max(0.0, min(1.0, float(v)))


class DebateArgument(BaseModel):
    """Single argument in the adversarial debate."""

    speaker: str = Field(..., description="Agent name")
    position: Literal["PROSECUTION", "DEFENSE"] = Field(
        ..., description="Side of the debate"
    )
    argument: str = Field(..., description="Argument body")
    evidence_cited: List[str] = Field(default_factory=list)
    rebuttal_to: Optional[str] = Field(
        default=None, description="ID/summary of the argument being rebutted"
    )


class JudgeVerdict(BaseModel):
    """Structured verdict from the AutoGen Judge agent."""

    verdict: Literal["REAL", "FAKE", "UNCERTAIN"] = Field(default="UNCERTAIN")
    confidence: float = Field(default=0.5)
    reasoning: str = Field(default="")
    prosecution_strength: float = Field(default=0.5)
    defense_strength: float = Field(default=0.5)
    key_evidence: List[str] = Field(default_factory=list)

    @field_validator("confidence", "prosecution_strength", "defense_strength", mode="before")
    @classmethod
    def clamp_score(cls, v: Any) -> float:
        return max(0.0, min(1.0, float(v)))


class FusionResult(BaseModel):
    """Result of the multi-modal score fusion step."""

    scores: Dict[str, float] = Field(default_factory=dict)
    final_score: float = Field(default=0.5)
    weights_used: Dict[str, float] = Field(default_factory=dict)
    active_modules: List[str] = Field(default_factory=list)
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"] = Field(default="UNCERTAIN")

    @field_validator("final_score", mode="before")
    @classmethod
    def clamp_score(cls, v: Any) -> float:
        return max(0.0, min(1.0, float(v)))


class AnalysisPipelineResult(BaseModel):
    """Top-level result of the full TruthLens analysis pipeline."""

    analysis_id: str = Field(..., description="Unique analysis identifier")
    media_type: str = Field(..., description="video | audio | image")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    verdict: ForensicVerdict
    fusion: FusionResult
    expert_analyses: List[ExpertAnalysis] = Field(default_factory=list)
    debate: Optional[JudgeVerdict] = Field(default=None)
    processing_time_ms: float = Field(default=0.0)


# ============================================================================
# 2. StructuredOutputParser
# ============================================================================

T = TypeVar("T", bound=BaseModel)

# Pre-compiled regexes for common field extraction
_RE_JSON_BLOCK = re.compile(r"```(?:json)?\s*\n?(.*?)```", re.DOTALL)
_RE_VERDICT = re.compile(r"(?:VERDICT|verdict)\s*[:=]\s*\[?\s*(REAL|FAKE|UNCERTAIN)\s*\]?", re.IGNORECASE)
_RE_CONFIDENCE = re.compile(r"(?:CONFIDENCE|confidence)\s*[:=]\s*\[?\s*([\d.]+)\s*\]?", re.IGNORECASE)
_RE_FLOAT = re.compile(r"([\d.]+)")


class StructuredOutputParser:
    """Multi-strategy parser that converts raw LLM text into validated Pydantic models.

    Parse chain (tried in order):
      1. Direct ``json.loads`` on the full text
      2. Fenced JSON block extraction (```json ... ```)
      3. Key-value heuristic extraction guided by the target schema
      4. Regex fallback with per-field extraction + Pydantic validation
    """

    def __init__(self) -> None:
        config = _load_agents_config().get("structured_output", {})
        self.max_retries: int = config.get("max_retries", 3)
        self.strict_mode: bool = config.get("strict_mode", False)

        # Parse statistics
        self._stats: Dict[str, int] = {
            "total_attempts": 0,
            "direct_json_ok": 0,
            "json_block_ok": 0,
            "kv_extraction_ok": 0,
            "regex_fallback_ok": 0,
            "failures": 0,
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse_verdict(self, raw_text: str) -> ForensicVerdict:
        """Parse raw LLM text into a ``ForensicVerdict``."""
        return self._parse_with_strategies(raw_text, ForensicVerdict, self._verdict_fallback)

    def parse_expert_analysis(self, raw_text: str, expert_name: str) -> ExpertAnalysis:
        """Parse raw LLM text into an ``ExpertAnalysis``."""
        defaults = {"expert_name": expert_name}
        return self._parse_with_strategies(
            raw_text, ExpertAnalysis, self._expert_fallback, defaults=defaults
        )

    def parse_judge_verdict(self, raw_text: str) -> JudgeVerdict:
        """Parse raw LLM text into a ``JudgeVerdict``."""
        return self._parse_with_strategies(raw_text, JudgeVerdict, self._judge_fallback)

    def parse_debate_argument(self, raw_text: str, speaker: str) -> DebateArgument:
        """Parse raw LLM text into a ``DebateArgument``."""
        defaults = {"speaker": speaker}
        return self._parse_with_strategies(
            raw_text, DebateArgument, self._debate_fallback, defaults=defaults
        )

    def get_parse_stats(self) -> Dict[str, Any]:
        """Return cumulative parsing statistics."""
        total = self._stats["total_attempts"] or 1
        return {
            **self._stats,
            "success_rate": 1.0 - self._stats["failures"] / total,
        }

    # ------------------------------------------------------------------
    # Core parse chain
    # ------------------------------------------------------------------

    def _parse_with_strategies(
        self,
        raw_text: str,
        model_cls: Type[T],
        regex_fallback_fn: Callable[..., Dict[str, Any]],
        *,
        defaults: Optional[Dict[str, Any]] = None,
    ) -> T:
        """Try each strategy in order; return the first that validates."""
        self._stats["total_attempts"] += 1
        text = (raw_text or "").strip()

        # Strategy 1 – direct JSON
        result = self._try_direct_json(text, model_cls, defaults)
        if result is not None:
            self._stats["direct_json_ok"] += 1
            return result

        # Strategy 2 – fenced JSON block
        result = self._try_json_block(text, model_cls, defaults)
        if result is not None:
            self._stats["json_block_ok"] += 1
            return result

        # Strategy 3 – key-value extraction
        result = self._try_kv_extraction(text, model_cls, defaults)
        if result is not None:
            self._stats["kv_extraction_ok"] += 1
            return result

        # Strategy 4 – regex fallback
        try:
            fallback_data = regex_fallback_fn(text)
            if defaults:
                fallback_data = {**fallback_data, **defaults}
            obj = model_cls.model_validate(fallback_data)
            self._stats["regex_fallback_ok"] += 1
            return obj
        except Exception as exc:
            logger.warning(f"Regex fallback failed for {model_cls.__name__}: {exc}")

        # All strategies exhausted – return a best-effort default
        self._stats["failures"] += 1
        logger.error(
            f"All parse strategies failed for {model_cls.__name__}. "
            f"Raw text (first 200 chars): {text[:200]}"
        )
        fallback_data = regex_fallback_fn(text)
        if defaults:
            fallback_data = {**fallback_data, **defaults}
        return model_cls.model_validate(fallback_data)

    # ------------------------------------------------------------------
    # Strategy implementations
    # ------------------------------------------------------------------

    def _try_direct_json(
        self, text: str, model_cls: Type[T], defaults: Optional[Dict[str, Any]]
    ) -> Optional[T]:
        try:
            data = json.loads(text)
            if defaults:
                data = {**defaults, **data}
            return model_cls.model_validate(data)
        except Exception:
            return None

    def _try_json_block(
        self, text: str, model_cls: Type[T], defaults: Optional[Dict[str, Any]]
    ) -> Optional[T]:
        match = _RE_JSON_BLOCK.search(text)
        if not match:
            return None
        try:
            data = json.loads(match.group(1).strip())
            if defaults:
                data = {**defaults, **data}
            return model_cls.model_validate(data)
        except Exception:
            return None

    def _try_kv_extraction(
        self, text: str, model_cls: Type[T], defaults: Optional[Dict[str, Any]]
    ) -> Optional[T]:
        """Extract ``key: value`` pairs that match schema field names."""
        fields = model_cls.model_fields
        data: Dict[str, Any] = {}
        for field_name, field_info in fields.items():
            pattern = re.compile(
                rf"(?:^|\n)\s*{re.escape(field_name)}\s*[:=]\s*(.+)",
                re.IGNORECASE,
            )
            m = pattern.search(text)
            if m:
                raw_val = m.group(1).strip().strip('"').strip("'")
                data[field_name] = self._coerce_value(raw_val, field_info.annotation)
        if not data:
            return None
        try:
            if defaults:
                data = {**defaults, **data}
            return model_cls.model_validate(data)
        except Exception:
            return None

    @staticmethod
    def _coerce_value(raw: str, annotation: Any) -> Any:
        """Best-effort coercion of a string value to the target annotation."""
        if annotation is float or annotation == Optional[float]:
            m = _RE_FLOAT.search(raw)
            return float(m.group(1)) if m else 0.0
        if annotation is int:
            m = _RE_FLOAT.search(raw)
            return int(float(m.group(1))) if m else 0
        if annotation is bool:
            return raw.lower() in ("true", "yes", "1")
        # Lists expressed as comma-separated values
        if hasattr(annotation, "__origin__") and annotation.__origin__ is list:
            items = [s.strip().strip('"').strip("'") for s in raw.split(",")]
            return [i for i in items if i]
        return raw

    # ------------------------------------------------------------------
    # Regex fallback helpers (model-specific)
    # ------------------------------------------------------------------

    @staticmethod
    def _verdict_fallback(text: str) -> Dict[str, Any]:
        verdict = "UNCERTAIN"
        m = _RE_VERDICT.search(text)
        if m:
            verdict = m.group(1).upper()
        elif "FAKE" in text.upper() and "REAL" not in text.upper():
            verdict = "FAKE"
        elif "REAL" in text.upper() and "FAKE" not in text.upper():
            verdict = "REAL"

        confidence = 0.5
        cm = _RE_CONFIDENCE.search(text)
        if cm:
            try:
                val = float(cm.group(1))
                if 0.0 <= val <= 1.0:
                    confidence = val
            except ValueError:
                pass

        reasoning = text[:500] if text else ""
        return {
            "verdict": verdict,
            "confidence": confidence,
            "reasoning": reasoning,
            "evidence": [],
            "severity": "medium",
        }

    @staticmethod
    def _expert_fallback(text: str) -> Dict[str, Any]:
        verdict = "UNCERTAIN"
        m = _RE_VERDICT.search(text)
        if m:
            verdict = m.group(1).upper()
        elif "FAKE" in text.upper() and "REAL" not in text.upper():
            verdict = "FAKE"
        elif "REAL" in text.upper() and "FAKE" not in text.upper():
            verdict = "REAL"

        confidence = 0.5
        cm = _RE_CONFIDENCE.search(text)
        if cm:
            try:
                val = float(cm.group(1))
                if 0.0 <= val <= 1.0:
                    confidence = val
            except ValueError:
                pass

        findings = [line.strip("- ").strip() for line in text.splitlines() if line.strip().startswith("-")]
        return {
            "expert_name": "unknown",
            "domain": "general",
            "verdict": verdict,
            "confidence": confidence,
            "key_findings": findings[:10],
            "risk_factors": [],
        }

    @staticmethod
    def _judge_fallback(text: str) -> Dict[str, Any]:
        verdict = "UNCERTAIN"
        m = _RE_VERDICT.search(text)
        if m:
            verdict = m.group(1).upper()
        elif "FAKE" in text.upper() and "REAL" not in text.upper():
            verdict = "FAKE"
        elif "REAL" in text.upper() and "FAKE" not in text.upper():
            verdict = "REAL"

        confidence = 0.5
        cm = _RE_CONFIDENCE.search(text)
        if cm:
            try:
                val = float(cm.group(1))
                if 0.0 <= val <= 1.0:
                    confidence = val
            except ValueError:
                pass

        return {
            "verdict": verdict,
            "confidence": confidence,
            "reasoning": text[:500] if text else "",
            "prosecution_strength": 0.5,
            "defense_strength": 0.5,
            "key_evidence": [],
        }

    @staticmethod
    def _debate_fallback(text: str) -> Dict[str, Any]:
        position = "PROSECUTION"
        if re.search(r"\b(defense|defend|real)\b", text, re.IGNORECASE):
            position = "DEFENSE"
        return {
            "speaker": "unknown",
            "position": position,
            "argument": text[:1000] if text else "",
            "evidence_cited": [],
            "rebuttal_to": None,
        }


# ============================================================================
# 3. StructuredOutputEnforcer
# ============================================================================

class StructuredOutputEnforcer:
    """Wraps LLM calls to enforce Pydantic-validated structured output.

    Usage::

        enforcer = get_structured_output_enforcer()
        result = await enforcer.enforce_output(
            llm_call_fn=my_llm_call,
            output_model=JudgeVerdict,
            prompt="Render your verdict …",
        )
    """

    def __init__(self) -> None:
        config = _load_agents_config().get("structured_output", {})
        self.enabled: bool = config.get("enabled", True)
        self.max_retries: int = config.get("max_retries", 3)
        self._parser = StructuredOutputParser()

        # Per-model-class success/failure counters
        self._model_stats: Dict[str, Dict[str, int]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def enforce_output(
        self,
        llm_call_fn: Callable[..., Any],
        output_model: Type[T],
        prompt: str,
        *,
        max_retries: Optional[int] = None,
    ) -> T:
        """Call *llm_call_fn* and validate the response against *output_model*.

        On validation failure the error message is fed back to the LLM so it
        can self-correct (up to *max_retries* attempts).
        """
        retries = max_retries if max_retries is not None else self.max_retries
        model_name = output_model.__name__
        enriched_prompt = f"{prompt}\n\n{self.get_schema_prompt(output_model)}"
        last_error: Optional[str] = None

        for attempt in range(1, retries + 1):
            try:
                if last_error and attempt > 1:
                    correction_prompt = (
                        f"{enriched_prompt}\n\n"
                        f"Your previous response could not be parsed. Error:\n{last_error}\n"
                        f"Please respond ONLY with valid JSON matching the schema above."
                    )
                    raw = await self._call_llm(llm_call_fn, correction_prompt)
                else:
                    raw = await self._call_llm(llm_call_fn, enriched_prompt)

                raw_text = raw if isinstance(raw, str) else str(raw)

                # Try parser chain
                result = self._parser._parse_with_strategies(
                    raw_text,
                    output_model,
                    getattr(self._parser, f"_{model_name.lower()}_fallback", self._parser._verdict_fallback),
                )
                self._record_stat(model_name, success=True)
                logger.debug(f"Structured output parsed on attempt {attempt} for {model_name}")
                return result

            except Exception as exc:
                last_error = str(exc)
                logger.warning(
                    f"Structured output attempt {attempt}/{retries} failed "
                    f"for {model_name}: {last_error}"
                )

        # Final fallback – let parser do its best-effort
        self._record_stat(model_name, success=False)
        logger.error(f"All {retries} structured output attempts failed for {model_name}")
        return output_model.model_validate(
            self._parser._verdict_fallback(prompt)
            if output_model is ForensicVerdict
            else {}
        )

    @staticmethod
    def get_schema_prompt(model_class: Type[BaseModel]) -> str:
        """Generate a prompt instruction describing the expected JSON schema."""
        schema = model_class.model_json_schema()
        # Strip internal Pydantic metadata to keep the prompt concise
        for key in ("title", "$defs"):
            schema.pop(key, None)
        return (
            "You MUST respond with a single JSON object matching this schema:\n"
            f"```json\n{json.dumps(schema, indent=2)}\n```\n"
            "Do NOT include any text outside the JSON object."
        )

    def get_parse_stats(self) -> Dict[str, Any]:
        """Return per-model success/failure statistics."""
        return {
            "parser_stats": self._parser.get_parse_stats(),
            "enforcer_model_stats": dict(self._model_stats),
        }

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    async def _call_llm(fn: Callable[..., Any], prompt: str) -> Any:
        """Invoke *fn* – handles both sync and async callables."""
        import asyncio
        import inspect

        if inspect.iscoroutinefunction(fn):
            return await fn(prompt)
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, fn, prompt)

    def _record_stat(self, model_name: str, *, success: bool) -> None:
        if model_name not in self._model_stats:
            self._model_stats[model_name] = {"success": 0, "failure": 0}
        key = "success" if success else "failure"
        self._model_stats[model_name][key] += 1


# ============================================================================
# 4. DetectionStateValidator
# ============================================================================

class DetectionStateValidator(BaseModel):
    """Validates the full DetectionState dict at any pipeline stage."""

    media_path: str = ""
    media_type: Literal["video", "audio", "image"] = "video"
    fusion_scores: Dict[str, float] = Field(default_factory=dict)
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"] = "UNCERTAIN"
    confidence: float = Field(default=0.5)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)

    @classmethod
    def validate_state(cls, state: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate a DetectionState dict.

        Returns:
            Tuple of (is_valid, list_of_error_messages).
        """
        errors: List[str] = []

        # Required keys
        for key in ("media_path", "media_type"):
            if key not in state:
                errors.append(f"Missing required field: {key}")

        # media_type enum
        if state.get("media_type") not in ("video", "audio", "image", None):
            errors.append(f"Invalid media_type: {state.get('media_type')}")

        # Confidence range
        conf = state.get("confidence")
        if conf is not None and not (0.0 <= float(conf) <= 1.0):
            errors.append(f"Confidence out of range [0,1]: {conf}")

        # Verdict enum
        verdict = state.get("verdict")
        if verdict is not None and verdict not in ("REAL", "FAKE", "UNCERTAIN"):
            errors.append(f"Invalid verdict: {verdict}")

        # Fusion scores validation
        fusion = state.get("fusion_scores", {})
        if fusion:
            valid_fusion, fusion_errs = cls._validate_fusion_scores_impl(fusion)
            errors.extend(fusion_errs)

        # Evidence chain
        evidence = state.get("evidence", [])
        if evidence:
            valid_ev, ev_errs = cls._validate_evidence_chain_impl(evidence)
            errors.extend(ev_errs)

        return (len(errors) == 0, errors)

    @classmethod
    def validate_fusion_scores(cls, scores: Dict[str, float]) -> bool:
        """Check that all fusion scores are normalized to [0, 1]."""
        valid, _ = cls._validate_fusion_scores_impl(scores)
        return valid

    @classmethod
    def validate_evidence_chain(cls, evidence: List[Any]) -> bool:
        """Check evidence list completeness."""
        valid, _ = cls._validate_evidence_chain_impl(evidence)
        return valid

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_fusion_scores_impl(scores: Dict[str, float]) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        for key, value in scores.items():
            try:
                v = float(value)
                if key == "_active_modality_count":  # a count stored next to the scores
                    if v < 0 or not v.is_integer():
                        errors.append(f"Fusion score '{key}' is not a count: {v}")
                elif not (0.0 <= v <= 1.0):
                    errors.append(f"Fusion score '{key}' out of range [0,1]: {v}")
            except (TypeError, ValueError):
                errors.append(f"Fusion score '{key}' is not numeric: {value}")
        return (len(errors) == 0, errors)

    @staticmethod
    def _validate_evidence_chain_impl(evidence: List[Any]) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        for idx, item in enumerate(evidence):
            if not isinstance(item, dict):
                errors.append(f"Evidence item {idx} is not a dict")
                continue
            if "type" not in item:
                errors.append(f"Evidence item {idx} missing 'type' field")
            if "finding" not in item and "description" not in item:
                errors.append(f"Evidence item {idx} missing 'finding'/'description' field")
        return (len(errors) == 0, errors)


# ============================================================================
# 5. Module-level singletons & integration
# ============================================================================

_parser_instance: Optional[StructuredOutputParser] = None
_enforcer_instance: Optional[StructuredOutputEnforcer] = None


def get_structured_output_parser() -> StructuredOutputParser:
    """Get or create the singleton ``StructuredOutputParser``."""
    global _parser_instance
    if _parser_instance is None:
        _parser_instance = StructuredOutputParser()
        logger.info("StructuredOutputParser singleton created")
    return _parser_instance


def get_structured_output_enforcer() -> StructuredOutputEnforcer:
    """Get or create the singleton ``StructuredOutputEnforcer``."""
    global _enforcer_instance
    if _enforcer_instance is None:
        _enforcer_instance = StructuredOutputEnforcer()
        logger.info("StructuredOutputEnforcer singleton created")
    return _enforcer_instance
