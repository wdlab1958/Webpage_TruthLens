"""
Dynamic Ensemble Optimizer for TruthLens Rev2.0.

Features:
1. Dynamic weight adjustment based on recent 7-day F1 performance
2. Monte Carlo Dropout for uncertainty estimation
3. Conflict detection between modalities
4. Performance logging to PostgreSQL
"""

import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from loguru import logger


@dataclass
class EnsembleResult:
    """Ensemble prediction result with uncertainty."""
    verdict: str
    confidence: float
    lower_bound: float  # Monte Carlo lower confidence interval
    upper_bound: float  # Monte Carlo upper confidence interval
    conflict_detected: bool
    conflict_details: Optional[str]
    weights_used: Dict[str, float]
    modality_scores: Dict[str, float]


class DynamicEnsembleOptimizer:
    """Optimizes ensemble weights dynamically based on recent model performance."""

    def __init__(self):
        self.base_weights = {
            "visual": 0.25,
            "audio": 0.15,
            "biosignal": 0.25,
            "temporal": 0.15,
            "text": 0.05,
            "c2pa": 0.10,
            "synthid": 0.05,
        }
        self._cached_weights = None
        self._cache_time = None
        self._cache_ttl = 3600  # 1 hour

    async def predict(self, modality_results: Dict[str, Dict],
                      mc_dropout_runs: int = 10) -> EnsembleResult:
        """
        Make ensemble prediction with dynamic weights and uncertainty estimation.

        Args:
            modality_results: {modality_name: {"score": float, "verdict": str, ...}}
            mc_dropout_runs: number of Monte Carlo Dropout forward passes for uncertainty

        Returns:
            EnsembleResult with verdict, confidence bounds, and conflict detection
        """
        if not modality_results:
            return EnsembleResult(
                verdict="UNCERTAIN", confidence=0.0,
                lower_bound=0.0, upper_bound=0.0,
                conflict_detected=False, conflict_details=None,
                weights_used={}, modality_scores={},
            )

        # Get dynamic weights
        weights = await self._get_dynamic_weights()

        # Extract scores
        scores = {}
        verdicts = {}
        for mod, result in modality_results.items():
            if isinstance(result, dict):
                scores[mod] = result.get("score", 0.5)
                verdicts[mod] = result.get("verdict", "UNCERTAIN")

        # Weighted ensemble score
        total_weight = 0
        weighted_score = 0
        for mod, score in scores.items():
            w = weights.get(mod, 0.1)
            weighted_score += score * w
            total_weight += w

        if total_weight > 0:
            final_score = weighted_score / total_weight
        else:
            final_score = 0.5

        # Monte Carlo Dropout uncertainty estimation
        mc_scores = self._monte_carlo_estimation(scores, weights, mc_dropout_runs)
        lower_bound = float(np.percentile(mc_scores, 5))
        upper_bound = float(np.percentile(mc_scores, 95))

        # Conflict detection
        conflict, conflict_details = self._detect_conflicts(verdicts, scores)

        # Final verdict
        if conflict:
            verdict = "UNCERTAIN"
            confidence = final_score * 0.7
        elif final_score >= 0.7:
            verdict = "FAKE"
            confidence = final_score
        elif final_score <= 0.3:
            verdict = "REAL"
            confidence = 1.0 - final_score
        else:
            verdict = "UNCERTAIN"
            confidence = 0.5 + abs(final_score - 0.5)

        result = EnsembleResult(
            verdict=verdict,
            confidence=round(confidence, 4),
            lower_bound=round(lower_bound, 4),
            upper_bound=round(upper_bound, 4),
            conflict_detected=conflict,
            conflict_details=conflict_details,
            weights_used={k: round(v, 4) for k, v in weights.items() if k in scores},
            modality_scores=scores,
        )

        # Log performance asynchronously
        await self._log_prediction(result)

        return result

    async def _get_dynamic_weights(self) -> Dict[str, float]:
        """Get weights adjusted by recent model performance (7-day F1)."""
        if self._cached_weights and self._cache_time:
            if (datetime.utcnow() - self._cache_time).total_seconds() < self._cache_ttl:
                return self._cached_weights

        try:
            from core.database import async_session, ModelPerformance
            from sqlalchemy import select, func

            async with async_session() as session:
                seven_days_ago = datetime.utcnow() - timedelta(days=7)
                query = (
                    select(
                        ModelPerformance.model_name,
                        func.avg(ModelPerformance.f1_score).label("avg_f1"),
                    )
                    .where(ModelPerformance.recorded_at >= seven_days_ago)
                    .group_by(ModelPerformance.model_name)
                )
                result = await session.execute(query)
                performance = {row.model_name: row.avg_f1 for row in result if row.avg_f1}

            if performance:
                weights = dict(self.base_weights)
                for mod in weights:
                    if mod in performance:
                        # Boost weight for high-performing modalities
                        f1 = performance[mod]
                        weights[mod] *= (0.5 + f1)  # f1=0.9 → 1.4x base weight

                # Normalize
                total = sum(weights.values())
                if total > 0:
                    weights = {k: v / total for k, v in weights.items()}

                self._cached_weights = weights
                self._cache_time = datetime.utcnow()
                return weights

        except Exception as e:
            logger.debug(f"Dynamic weight lookup failed, using base: {e}")

        return self.base_weights

    def _monte_carlo_estimation(self, scores: Dict[str, float],
                                 weights: Dict[str, float],
                                 n_runs: int = 10) -> np.ndarray:
        """Estimate prediction uncertainty via Monte Carlo Dropout simulation."""
        mc_results = []
        rng = np.random.default_rng()

        for _ in range(n_runs):
            # Simulate dropout: randomly disable some modalities
            drop_mask = rng.random(len(scores)) > 0.2  # 20% dropout rate

            total_w = 0
            weighted_s = 0
            for i, (mod, score) in enumerate(scores.items()):
                if drop_mask[i]:
                    w = weights.get(mod, 0.1)
                    # Add noise to score
                    noisy_score = score + rng.normal(0, 0.05)
                    noisy_score = np.clip(noisy_score, 0, 1)
                    weighted_s += noisy_score * w
                    total_w += w

            if total_w > 0:
                mc_results.append(weighted_s / total_w)
            else:
                mc_results.append(0.5)

        return np.array(mc_results)

    def _detect_conflicts(self, verdicts: Dict[str, str],
                          scores: Dict[str, float]) -> Tuple[bool, Optional[str]]:
        """Detect conflicts between modality verdicts."""
        fake_mods = [m for m, v in verdicts.items() if v == "FAKE"]
        real_mods = [m for m, v in verdicts.items() if v == "REAL"]

        if fake_mods and real_mods:
            # Check if conflict is significant
            fake_scores = [scores.get(m, 0.5) for m in fake_mods]
            real_scores = [scores.get(m, 0.5) for m in real_mods]

            if max(fake_scores) > 0.8 and min(real_scores) < 0.2:
                details = (
                    f"Strong conflict: {', '.join(fake_mods)} indicate FAKE "
                    f"(max score: {max(fake_scores):.3f}), "
                    f"but {', '.join(real_mods)} indicate REAL "
                    f"(min score: {min(real_scores):.3f})"
                )
                return True, details

        return False, None

    async def _log_prediction(self, result: EnsembleResult):
        """Log ensemble prediction to model_performance table."""
        try:
            from core.database import async_session, ModelPerformance

            async with async_session() as session:
                perf = ModelPerformance(
                    model_name="ensemble_v2",
                    model_version="v2.0-dynamic",
                    accuracy=result.confidence,
                    metadata={
                        "verdict": result.verdict,
                        "weights": result.weights_used,
                        "conflict": result.conflict_detected,
                        "ci_lower": result.lower_bound,
                        "ci_upper": result.upper_bound,
                    },
                )
                session.add(perf)
                await session.commit()
        except Exception:
            pass  # Non-critical
