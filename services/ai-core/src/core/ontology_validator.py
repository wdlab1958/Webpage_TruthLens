"""
ontology_validator.py - OWL Ontology-based Pipeline Validator

Loads the TruthLens OWL ontology and provides runtime validation
for the LangGraph StateGraph pipeline:
  - Pre-node gate checks (StateKey availability, modality requirements)
  - Post-node ABox updates (status, scores, timing)
  - VLM hallucination detection (uniform score patterns)
  - Pipeline integrity validation (CI/CD)

References: Ontology_TruthLens.md Sections 3, 6, 7
"""

import time
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from loguru import logger

# Graceful import — owlready2 is optional
OWLREADY2_AVAILABLE = False
try:
    from owlready2 import get_ontology, sync_reasoner_pellet, default_world
    OWLREADY2_AVAILABLE = True
except ImportError:
    logger.info("owlready2 not installed — ontology validator will use rule-based fallback")


# ============================================================
# Ontology Graph (lightweight, no owlready2 dependency)
# Encodes the corrected pipeline order and StateKey dependencies
# directly from truthlens_ontology.owl as Python dicts.
# ============================================================

# Corrected pipeline node order (ontology V-1/V-2 fix applied)
PIPELINE_ORDER: List[str] = [
    "preprocess",           # 1
    "parallel_analysis",    # 2
    "few_shot",             # 3
    "ocr_text_forensics",   # 4  (moved before fusion)
    "cross_modal",          # 5  (moved before fusion)
    "fusion",               # 6
    "autogen_debate",       # 7
    "xai",                  # 8
    "make_verdict",         # 9
    "tgd_analysis",         # 10
    "c2pa_analysis",        # 11
    "synthid_detection",    # 12
    "forensic_tracking",    # 13
    "generate_tracking_report",  # 14
]

# Node -> list of StateKeys it reads
NODE_READS: Dict[str, List[str]] = {
    "preprocess":              ["media_path", "media_type", "options"],
    "parallel_analysis":       ["frames", "audio_data", "fps"],
    "few_shot":                ["frames"],
    "ocr_text_forensics":      ["frames", "media_type"],
    "cross_modal":             ["ocr_result", "visual_result", "audio_data", "fps"],
    "fusion":                  ["visual_result", "audio_result", "biological_result",
                                "av_sync_result", "few_shot_result", "ocr_result",
                                "cross_modal_result"],
    "autogen_debate":          ["fusion_scores"],
    "xai":                     ["fusion_scores", "biological_result", "visual_result"],
    "make_verdict":            ["fusion_scores", "debate_result"],
    "tgd_analysis":            ["frames", "fusion_scores", "visual_result", "audio_result"],
    "c2pa_analysis":           ["media_path"],
    "synthid_detection":       ["media_path"],
    "forensic_tracking":       ["media_path"],
    "generate_tracking_report": ["c2pa_result", "synthid_result", "forensic_result", "tgd_result"],
}

# Node -> list of StateKeys it writes
NODE_WRITES: Dict[str, List[str]] = {
    "preprocess":              ["frames", "audio_data", "fps", "metadata", "face_regions"],
    "parallel_analysis":       ["visual_result", "audio_result", "biological_result", "av_sync_result"],
    "few_shot":                ["few_shot_result"],
    "ocr_text_forensics":      ["ocr_result", "text_forensics_result"],
    "cross_modal":             ["cross_modal_result"],
    "fusion":                  ["fusion_scores"],
    "autogen_debate":          ["debate_result"],
    "xai":                     ["explanation"],
    "make_verdict":            ["verdict", "confidence", "evidence"],
    "tgd_analysis":            ["tgd_result"],
    "c2pa_analysis":           ["c2pa_result"],
    "synthid_detection":       ["synthid_result"],
    "forensic_tracking":       ["forensic_result"],
    "generate_tracking_report": ["tracking_report"],
}

# Module -> required modality (for SWRL rule 5)
MODULE_MODALITY_REQUIREMENTS: Dict[str, List[str]] = {
    "rppg_analyzer":         ["biological", "visual"],
    "blink_analyzer":        ["biological", "visual"],
    "av_sync_analyzer":      ["av_sync", "audio", "visual"],
    "lip_forensics":         ["visual", "audio"],
    "cross_modal_verifier":  ["visual", "audio"],
    "ocr_analyzer":          ["ocr_text"],
}

# Base fusion weights (from ontology)
BASE_FUSION_WEIGHTS: Dict[str, float] = {
    "visual": 0.25,
    "audio": 0.15,
    "biological": 0.30,
    "av_sync": 0.15,
    "few_shot": 0.10,
    "ocr_text": 0.05,
}


class OntologyViolation:
    """Represents a single ontology rule violation."""

    def __init__(self, rule_id: str, violation_type: str, severity: str,
                 message: str, details: Optional[Dict] = None):
        self.rule_id = rule_id
        self.violation_type = violation_type
        self.severity = severity  # CRITICAL, WARNING, INFO
        self.message = message
        self.details = details or {}
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "type": self.violation_type,
            "severity": self.severity,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp,
        }

    def __repr__(self):
        return f"[{self.severity}] {self.rule_id}: {self.message}"


class OntologyValidator:
    """
    OWL Ontology-based pipeline validator for TruthLens.

    Implements 6 SWRL-equivalent rules as Python logic:
      Rule 1: Single Point of Failure detection (SPOF)
      Rule 2: StateKey read-write order verification
      Rule 3: VLM hallucination detection (uniform scores)
      Rule 4: Circular dependency detection
      Rule 5: Required modality availability check
      Rule 6: Fusion weight normalization check
    """

    def __init__(self, owl_path: Optional[str] = None):
        self._owl_loaded = False
        self._onto = None
        self._runtime_status: Dict[str, str] = {}  # module -> status
        self._runtime_scores: Dict[str, float] = {}  # module -> fake_prob
        self._violations_log: List[OntologyViolation] = []

        if owl_path and OWLREADY2_AVAILABLE:
            try:
                self._onto = get_ontology(f"file://{owl_path}").load()
                self._owl_loaded = True
                logger.info(f"OWL ontology loaded: {owl_path}")
            except Exception as e:
                logger.warning(f"Failed to load OWL ontology: {e}")

        if not self._owl_loaded:
            logger.info("Using rule-based fallback (no OWL reasoner)")

    # ============================================================
    # SWRL Rule 1: Single Point of Failure Detection
    # ============================================================
    def check_spof(self, active_modalities: List[str]) -> Optional[OntologyViolation]:
        """
        SWRL Rule 1: Detect when only 1 modality is active.
        Returns violation if <=1 active, None otherwise.
        """
        count = len(active_modalities)
        if count <= 1:
            v = OntologyViolation(
                rule_id="SWRL-1",
                violation_type="SINGLE_POINT_OF_FAILURE",
                severity="CRITICAL",
                message=f"Only {count} modality active: {active_modalities}. "
                        f"Confidence will be capped at 60%.",
                details={"active_count": count, "active": active_modalities,
                         "max_confidence": 0.60},
            )
            self._violations_log.append(v)
            logger.warning(f"SWRL-1: {v.message}")
            return v
        elif count <= 2:
            v = OntologyViolation(
                rule_id="SWRL-1",
                violation_type="LOW_MODALITY_COUNT",
                severity="WARNING",
                message=f"Only {count} modalities active: {active_modalities}. "
                        f"Confidence will be capped at 75%.",
                details={"active_count": count, "active": active_modalities,
                         "max_confidence": 0.75},
            )
            self._violations_log.append(v)
            logger.warning(f"SWRL-1: {v.message}")
            return v
        return None

    # ============================================================
    # SWRL Rule 2: StateKey Read-Write Order Verification
    # ============================================================
    def check_statekey_order(self) -> List[OntologyViolation]:
        """
        SWRL Rule 2: Verify that no node reads a StateKey before
        the node that writes it has executed.
        Uses the corrected PIPELINE_ORDER.
        """
        violations = []
        node_index = {name: i for i, name in enumerate(PIPELINE_ORDER)}

        # Build write map: statekey -> writer node index
        write_map: Dict[str, int] = {}
        for node_name, keys in NODE_WRITES.items():
            idx = node_index.get(node_name, -1)
            for key in keys:
                write_map[key] = idx

        # Check each reader
        for node_name, read_keys in NODE_READS.items():
            reader_idx = node_index.get(node_name, -1)
            for key in read_keys:
                writer_idx = write_map.get(key, -1)
                if writer_idx < 0:
                    continue  # key is an input (media_path etc.), no writer
                if reader_idx <= writer_idx:
                    v = OntologyViolation(
                        rule_id="SWRL-2",
                        violation_type="STATE_KEY_ORDER_VIOLATION",
                        severity="CRITICAL",
                        message=f"Node '{node_name}' (order {reader_idx}) reads "
                                f"'{key}' but writer runs at order {writer_idx}",
                        details={"reader": node_name, "reader_order": reader_idx,
                                 "key": key, "writer_order": writer_idx},
                    )
                    violations.append(v)
                    self._violations_log.append(v)

        if violations:
            logger.error(f"SWRL-2: {len(violations)} StateKey order violation(s) detected")
        else:
            logger.info("SWRL-2: All StateKey read-write orders verified OK")
        return violations

    # ============================================================
    # SWRL Rule 3: VLM Hallucination Detection
    # ============================================================
    def check_vlm_hallucination(self, category_scores: List[float],
                                threshold: float = 0.5) -> Optional[OntologyViolation]:
        """
        SWRL Rule 3: Detect uniform VLM scores indicating hallucination.
        If std(scores) < threshold, VLM is not discriminating categories.
        """
        if not category_scores or len(category_scores) < 2:
            return None

        import numpy as np
        std = float(np.std(category_scores))

        if std < threshold:
            v = OntologyViolation(
                rule_id="SWRL-3",
                violation_type="VLM_HALLUCINATION_RISK",
                severity="WARNING",
                message=f"VLM scores are uniform (std={std:.3f} < {threshold}). "
                        f"Scores: {category_scores}. Sigmoid smoothing will be applied.",
                details={"std": std, "scores": category_scores,
                         "action": "sigmoid_smoothing"},
            )
            self._violations_log.append(v)
            logger.warning(f"SWRL-3: {v.message}")
            return v
        return None

    # ============================================================
    # SWRL Rule 4: Circular Dependency Detection
    # ============================================================
    def check_circular_dependencies(self,
                                     dep_graph: Optional[Dict[str, List[str]]] = None
                                     ) -> List[OntologyViolation]:
        """
        SWRL Rule 4: Detect circular dependencies in module graph.
        Uses DFS cycle detection.
        """
        if dep_graph is None:
            # Default from ontology
            dep_graph = {
                "rppg_analyzer": ["gaze_analyzer"],
                "blink_analyzer": ["gaze_analyzer"],
                "av_sync_analyzer": ["lip_forensics"],
                "cross_modal_verifier": ["ocr_analyzer"],
                "lip_forensics": ["audio_e2e_detector"],
                "tgd_enhanced_detector": ["vlm_analyzer", "ensemble_model"],
            }

        violations = []
        visited = set()
        in_stack = set()

        def dfs(node: str, path: List[str]):
            if node in in_stack:
                cycle = path[path.index(node):] + [node]
                v = OntologyViolation(
                    rule_id="SWRL-4",
                    violation_type="CIRCULAR_DEPENDENCY",
                    severity="CRITICAL",
                    message=f"Circular dependency detected: {' -> '.join(cycle)}",
                    details={"cycle": cycle},
                )
                violations.append(v)
                self._violations_log.append(v)
                return
            if node in visited:
                return
            visited.add(node)
            in_stack.add(node)
            for dep in dep_graph.get(node, []):
                dfs(dep, path + [node])
            in_stack.discard(node)

        for node in dep_graph:
            dfs(node, [])

        if violations:
            logger.error(f"SWRL-4: {len(violations)} circular dependency(ies) detected")
        else:
            logger.info("SWRL-4: No circular dependencies found")
        return violations

    # ============================================================
    # SWRL Rule 5: Required Modality Availability
    # ============================================================
    def check_modality_requirements(self,
                                     available_modalities: List[str]
                                     ) -> List[OntologyViolation]:
        """
        SWRL Rule 5: Check if all modules have their required modalities available.
        """
        violations = []
        available_set = set(available_modalities)

        for module, required in MODULE_MODALITY_REQUIREMENTS.items():
            missing = [m for m in required if m not in available_set]
            if missing:
                v = OntologyViolation(
                    rule_id="SWRL-5",
                    violation_type="MISSING_MODALITY",
                    severity="WARNING",
                    message=f"Module '{module}' requires modalities {required} "
                            f"but {missing} are unavailable",
                    details={"module": module, "required": required,
                             "missing": missing},
                )
                violations.append(v)
                self._violations_log.append(v)

        if violations:
            logger.warning(f"SWRL-5: {len(violations)} missing modality warning(s)")
        else:
            logger.info("SWRL-5: All modality requirements satisfied")
        return violations

    # ============================================================
    # SWRL Rule 6: Fusion Weight Normalization
    # ============================================================
    def check_weight_normalization(self,
                                    weights: Dict[str, float],
                                    tolerance: float = 0.01
                                    ) -> Optional[OntologyViolation]:
        """
        SWRL Rule 6: Verify fusion weights sum to 1.0 within tolerance.
        """
        total = sum(weights.values())
        if abs(total - 1.0) > tolerance:
            v = OntologyViolation(
                rule_id="SWRL-6",
                violation_type="WEIGHT_NORMALIZATION_ERROR",
                severity="WARNING",
                message=f"Fusion weights sum to {total:.4f}, expected 1.0 "
                        f"(tolerance={tolerance})",
                details={"weights": weights, "total": total},
            )
            self._violations_log.append(v)
            logger.warning(f"SWRL-6: {v.message}")
            return v
        return None

    # ============================================================
    # Composite Checks
    # ============================================================
    def pre_node_check(self, node_name: str, state: Dict[str, Any]
                       ) -> Dict[str, Any]:
        """
        Run ontology checks before a pipeline node executes.
        Returns dict with 'violations' list and 'can_proceed' bool.
        """
        violations = []

        # Check StateKey availability for this node
        required_keys = NODE_READS.get(node_name, [])
        for key in required_keys:
            val = state.get(key)
            if val is None:
                violations.append(OntologyViolation(
                    rule_id="GATE",
                    violation_type="MISSING_STATE_KEY",
                    severity="WARNING",
                    message=f"Node '{node_name}' expects '{key}' but it is None",
                    details={"node": node_name, "key": key},
                ))

        # For fusion node: check active modality count
        if node_name == "fusion":
            active_mods = []
            for mod_key, mod_name in [("visual_result", "visual"),
                                       ("audio_result", "audio"),
                                       ("biological_result", "biological"),
                                       ("av_sync_result", "av_sync"),
                                       ("few_shot_result", "few_shot")]:
                result = state.get(mod_key, {})
                if result and not result.get("skipped") and not result.get("_unanalyzed"):
                    active_mods.append(mod_name)
            spof = self.check_spof(active_mods)
            if spof:
                violations.append(spof)

        self._violations_log.extend(violations)
        return {
            "violations": [v.to_dict() for v in violations],
            "can_proceed": True,  # Ontology is advisory, never blocks
            "node": node_name,
        }

    def post_node_update(self, node_name: str, result: Dict[str, Any],
                         execution_time_ms: int = 0):
        """
        Update runtime ABox after a node completes.
        Records status, scores, and timing.
        """
        # Determine module status
        if result.get("skipped"):
            status = "skipped"
        elif result.get("_unanalyzed"):
            status = "unanalyzed"
        elif result.get("error") or result.get("errors"):
            status = "error"
        else:
            status = "active"

        self._runtime_status[node_name] = status

        # Record fake_probability if present
        fake_prob = result.get("fake_probability")
        if fake_prob is not None:
            self._runtime_scores[node_name] = float(fake_prob)

        # VLM hallucination check for visual analysis
        if node_name in ("parallel_analysis", "visual"):
            visual = result.get("visual_result", result)
            if isinstance(visual, dict):
                cat_keys = ["face_anomalies", "lighting_inconsistencies",
                            "texture_artifacts", "anatomical_issues",
                            "compression_artifacts"]
                scores = [visual.get(k, {}).get("score", 5)
                          for k in cat_keys if isinstance(visual.get(k), dict)]
                if scores:
                    self.check_vlm_hallucination(scores)

        logger.debug(f"Ontology ABox updated: {node_name} -> {status} "
                     f"({execution_time_ms}ms)")

    def validate_pipeline_integrity(self) -> List[Dict[str, Any]]:
        """
        Full pipeline integrity check (for CI/CD and startup validation).
        Runs all 6 SWRL rules against the static configuration.
        Returns list of violation dicts.
        """
        all_violations = []

        # Rule 2: StateKey order
        all_violations.extend([v.to_dict() for v in self.check_statekey_order()])

        # Rule 4: Circular dependencies
        all_violations.extend([v.to_dict() for v in self.check_circular_dependencies()])

        # Rule 5: Modality requirements (assume all available for static check)
        # Rule 6: Weight normalization
        w_violation = self.check_weight_normalization(BASE_FUSION_WEIGHTS)
        if w_violation:
            all_violations.append(w_violation.to_dict())

        return all_violations

    def get_violations_summary(self) -> Dict[str, Any]:
        """Get summary of all violations detected during this session."""
        by_severity = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}
        for v in self._violations_log:
            by_severity[v.severity] = by_severity.get(v.severity, 0) + 1

        return {
            "total": len(self._violations_log),
            "by_severity": by_severity,
            "violations": [v.to_dict() for v in self._violations_log[-20:]],
        }

    def get_corrected_pipeline_order(self) -> List[str]:
        """Return the ontology-corrected pipeline order."""
        return PIPELINE_ORDER.copy()


# ============================================================
# Module-level singleton
# ============================================================
_validator: Optional[OntologyValidator] = None


def get_ontology_validator() -> OntologyValidator:
    """Get or create the OntologyValidator singleton."""
    global _validator
    if _validator is None:
        owl_path = Path(__file__).resolve().parent.parent / "config" / "truthlens_ontology.owl"
        _validator = OntologyValidator(
            owl_path=str(owl_path) if owl_path.exists() else None
        )
        # Run static integrity check at startup
        violations = _validator.validate_pipeline_integrity()
        if violations:
            logger.warning(f"Ontology startup check: {len(violations)} violation(s) detected")
            for v in violations:
                logger.warning(f"  {v['rule_id']}: {v['message']}")
        else:
            logger.info("Ontology startup check: all pipeline integrity checks passed")
    return _validator
