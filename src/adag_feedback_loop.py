"""
adag_feedback_loop.py - ADAG Closed-Loop Red Team → Blue Team Automatic Feedback

Automated adversarial testing cycle:
1. Run ADAG Red Team attacks on sample media
2. Run Blue Team detection on attacked media
3. Compare DER/QDI metrics
4. Adjust Blue Team parameters (fusion weights, thresholds)
5. Log improvements and save adjusted config
"""

import asyncio
import json
import time
from typing import Dict, Any, Optional, List
from pathlib import Path
from loguru import logger
from datetime import datetime


class ADAGFeedbackLoop:
    """
    Automated ADAG Red Team → Blue Team feedback cycle.

    Iteratively tests detection system resilience against adversarial attacks
    and adjusts detection parameters to improve robustness.
    """

    def __init__(self, max_iterations: int = 5):
        """
        Initialize ADAG feedback loop.

        Args:
            max_iterations: Maximum number of feedback iterations per cycle
        """
        self.max_iterations = max_iterations
        self.iterations = 0
        self.history: List[Dict[str, Any]] = []
        self.logs_dir = Path(__file__).parent.parent / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)

        # Lazy initialization of heavy components
        self._adag_manager = None
        self._detector = None

        logger.info(f"ADAGFeedbackLoop initialized (max_iterations={max_iterations})")

    def _get_adag_manager(self):
        """Lazy-init ADAG manager."""
        if self._adag_manager is None:
            from adag_manager import ADAGManager
            self._adag_manager = ADAGManager()
        return self._adag_manager

    def _get_detector(self):
        """Lazy-init TruthLens detector."""
        if self._detector is None:
            from main import TruthLensDeepfakeDetector
            self._detector = TruthLensDeepfakeDetector()
        return self._detector

    async def run_feedback_cycle(self, sample_media_path: str,
                                  modules: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Run one complete Red → Blue feedback cycle.

        Args:
            sample_media_path: Path to sample media for testing
            modules: ADAG modules to test (None = all available)

        Returns:
            Feedback cycle results with DER, adjustments, and metrics
        """
        cycle_start = time.time()
        cycle_results = {
            "timestamp": datetime.now().isoformat(),
            "media_path": sample_media_path,
            "iterations": [],
        }

        adag = self._get_adag_manager()
        detector = self._get_detector()

        if modules is None:
            modules = ["biological_signal", "gan_fingerprint", "temporal_consistency"]

        for iteration in range(self.max_iterations):
            self.iterations += 1
            iter_start = time.time()

            try:
                # Step 1: Run Blue Team on original
                blue_original = await detector.detect(sample_media_path)
                original_conf = blue_original.get("confidence", 0.5)
                original_verdict = blue_original.get("verdict", "UNCERTAIN")

                # Step 2: Run ADAG Red Team
                red_result = adag.process_video(
                    sample_media_path, modules=modules
                )

                if not red_result.success or not red_result.output_path:
                    logger.warning(f"ADAG Red Team failed on iteration {iteration}")
                    continue

                # Step 3: Run Blue Team on adversarial output
                blue_adversarial = await detector.detect(red_result.output_path)
                adversarial_conf = blue_adversarial.get("confidence", 0.5)
                adversarial_verdict = blue_adversarial.get("verdict", "UNCERTAIN")

                # Step 4: Compute DER
                der = ((original_conf - adversarial_conf) /
                       max(original_conf, 0.01) * 100)

                # Step 5: Compute adjustments
                adjustments = self._compute_adjustments(
                    der, red_result.quality_metrics, blue_adversarial
                )

                # Step 6: Apply adjustments
                self._apply_adjustments(adjustments)

                iter_result = {
                    "iteration": iteration,
                    "der": float(der),
                    "original_confidence": float(original_conf),
                    "adversarial_confidence": float(adversarial_conf),
                    "original_verdict": original_verdict,
                    "adversarial_verdict": adversarial_verdict,
                    "adjustments": adjustments,
                    "red_team_quality": red_result.quality_metrics,
                    "duration": time.time() - iter_start,
                }

                cycle_results["iterations"].append(iter_result)
                self.history.append(iter_result)

                logger.info(
                    f"Feedback iteration {iteration}: DER={der:.1f}%, "
                    f"original={original_verdict}({original_conf:.2f}), "
                    f"adversarial={adversarial_verdict}({adversarial_conf:.2f})"
                )

                # Early stopping: if DER is low enough, detection is robust
                if der < 10:
                    logger.info(f"DER below 10%, detection is robust. Stopping early.")
                    break

            except Exception as e:
                logger.error(f"Feedback iteration {iteration} failed: {e}")
                cycle_results["iterations"].append({
                    "iteration": iteration,
                    "error": str(e),
                    "duration": time.time() - iter_start,
                })

        # Save cycle results
        cycle_results["total_duration"] = time.time() - cycle_start
        cycle_results["final_der"] = (
            cycle_results["iterations"][-1].get("der", 0)
            if cycle_results["iterations"] else 0
        )
        self._save_cycle_results(cycle_results)

        return cycle_results

    def _compute_adjustments(self, der: float, red_quality: Dict,
                              blue_result: Dict) -> Dict[str, Any]:
        """Compute parameter adjustments based on DER analysis.

        Args:
            der: Detection Evasion Rate
            red_quality: Red team quality metrics
            blue_result: Blue team detection result on adversarial media

        Returns:
            Dictionary of adjustments to apply
        """
        adjustments = {}

        if der > 50:
            # High vulnerability: boost detection sensitivity
            adjustments["fusion_weight_boost"] = {
                "biological": 0.05,
                "visual": 0.03,
            }
            adjustments["debate_threshold_widen"] = True
            adjustments["severity"] = "HIGH"
        elif der > 30:
            adjustments["fusion_weight_boost"] = {
                "biological": 0.02,
                "visual": 0.01,
            }
            adjustments["severity"] = "MEDIUM"
        else:
            adjustments["severity"] = "LOW"

        # Module-specific adjustments
        for module, metrics in red_quality.items():
            if isinstance(metrics, dict):
                module_der = metrics.get("detection_evasion_rate", 0)
                if module_der > 50:
                    adjustments[f"{module}_sensitivity_boost"] = 0.1

        return adjustments

    def _apply_adjustments(self, adjustments: Dict[str, Any]) -> None:
        """Apply computed adjustments to detection system config.

        Args:
            adjustments: Adjustments dictionary from _compute_adjustments
        """
        if adjustments.get("severity") == "LOW":
            return  # No adjustments needed

        # Save DER results for dynamic fusion weights
        der_path = self.logs_dir / "der_results.json"
        try:
            existing = {}
            if der_path.exists():
                with open(der_path, 'r') as f:
                    existing = json.load(f)

            # Update with new adjustments
            existing["last_updated"] = datetime.now().isoformat()
            existing["adjustments"] = adjustments

            with open(der_path, 'w') as f:
                json.dump(existing, f, indent=2)

            logger.info(f"Applied adjustments: severity={adjustments.get('severity')}")

        except Exception as e:
            logger.warning(f"Failed to apply adjustments: {e}")

    def _save_cycle_results(self, results: Dict[str, Any]) -> None:
        """Save feedback cycle results to log file."""
        try:
            log_path = self.logs_dir / "adag_feedback_history.json"
            history = []
            if log_path.exists():
                with open(log_path, 'r') as f:
                    history = json.load(f)

            history.append(results)

            # Keep last 100 cycles
            if len(history) > 100:
                history = history[-100:]

            with open(log_path, 'w') as f:
                json.dump(history, f, indent=2)

            logger.info(f"Feedback cycle results saved to {log_path}")

        except Exception as e:
            logger.warning(f"Failed to save cycle results: {e}")

    def get_history_summary(self) -> Dict[str, Any]:
        """Get summary of feedback loop history."""
        if not self.history:
            return {"total_iterations": 0, "avg_der": 0}

        ders = [h.get("der", 0) for h in self.history if "der" in h]
        return {
            "total_iterations": len(self.history),
            "avg_der": float(sum(ders) / len(ders)) if ders else 0,
            "min_der": float(min(ders)) if ders else 0,
            "max_der": float(max(ders)) if ders else 0,
            "latest": self.history[-1] if self.history else None,
        }


async def run_feedback_demo(media_path: str):
    """Demo function for ADAG feedback loop."""
    loop = ADAGFeedbackLoop(max_iterations=3)
    results = await loop.run_feedback_cycle(media_path)
    print(f"Feedback cycle complete:")
    print(f"  Final DER: {results.get('final_der', 0):.1f}%")
    print(f"  Iterations: {len(results.get('iterations', []))}")
    print(f"  Duration: {results.get('total_duration', 0):.1f}s")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python adag_feedback_loop.py <media_path>")
        sys.exit(1)
    asyncio.run(run_feedback_demo(sys.argv[1]))
