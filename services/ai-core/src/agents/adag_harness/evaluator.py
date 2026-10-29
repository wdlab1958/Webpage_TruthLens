"""
ADAG Agent Harness — Evaluator Suite

보고서 §4.3: EvaluatorSuite — 자동 평가 엔진
회피율·정밀도·레이턴시·비용을 자동 측정하고 리포트를 생성한다.
"""

from typing import Any, Dict, List, Optional


class EvaluatorSuite:
    """
    Harness 레벨 평가 엔진.

    에이전트 공격 결과 + SUT(탐지 파이프라인) 탐지 결과를 받아
    회피율(Evasion Rate), 신뢰도 변화, 품질 보존 지표를 산출한다.
    """

    # ── Single run evaluation ───────────────────────────────

    def evaluate(
        self,
        agent_name: str,
        agent_quality: Dict[str, float],
        attack_duration_sec: float,
        original_detection: Dict[str, Any],
        adversarial_detection: Dict[str, Any],
        sut_latency_original: float,
        sut_latency_adversarial: float,
    ) -> Dict[str, Any]:
        """단일 공격 평가 결과를 산출한다."""
        orig_verdict = original_detection.get("verdict", "UNCERTAIN")
        adv_verdict = adversarial_detection.get("verdict", "UNCERTAIN")
        orig_conf = float(original_detection.get("confidence", 0.5))
        adv_conf = float(adversarial_detection.get("confidence", 0.5))

        # DER (Detection Evasion Rate) — adag_feedback_loop.py line 112 공식
        confidence_delta = orig_conf - adv_conf
        der = (confidence_delta / max(orig_conf, 0.01)) * 100

        # 회피 성공 판정: verdict 변경 또는 confidence 30%+ 하락
        evasion_success = (
            (orig_verdict == "FAKE" and adv_verdict != "FAKE") or
            der >= 30.0
        )

        return {
            "evaluable": True,
            "agent_name": agent_name,
            "evasion_success": evasion_success,
            "evasion_rate_pct": round(der, 2),
            "original_verdict": orig_verdict,
            "adversarial_verdict": adv_verdict,
            "original_confidence": round(orig_conf, 4),
            "adversarial_confidence": round(adv_conf, 4),
            "confidence_delta": round(confidence_delta, 4),
            "quality_metrics": {k: round(float(v), 4) for k, v in agent_quality.items()},
            "attack_duration_sec": round(attack_duration_sec, 3),
            "sut_latency_original_sec": round(sut_latency_original, 3),
            "sut_latency_adversarial_sec": round(sut_latency_adversarial, 3),
            "total_latency_sec": round(
                attack_duration_sec + sut_latency_original + sut_latency_adversarial, 3
            ),
        }

    # ── Composite (multi-agent) evaluation ──────────────────

    def evaluate_composite(self, step_evaluations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """복합 공격 (BSI→GFD→TM→TH) 종합 평가."""
        if not step_evaluations:
            # FIX-01: 성공한 공격 단계가 없으면 평가 불가 (회피율 필드를 만들지 않는다)
            return {"evaluable": False, "reason": "no successful attack steps to evaluate"}

        final_eval = step_evaluations[-1]
        evasion_count = sum(1 for e in step_evaluations if e.get("evasion_success"))

        # 최악의 품질 지표
        all_ssim = [e.get("quality_metrics", {}).get("ssim", 1.0) for e in step_evaluations]
        all_psnr = [e.get("quality_metrics", {}).get("psnr", 50.0) for e in step_evaluations]

        return {
            "evaluable": True,
            "mode": "composite",
            "total_agents": len(step_evaluations),
            "evasion_count": evasion_count,
            # 복합 실행의 회피 성공 = 최종 단계에서 회피 성공
            "evasion_success": bool(final_eval.get("evasion_success")),
            "evasion_rate_pct": round(final_eval.get("evasion_rate_pct", 0), 2),
            "original_verdict": final_eval.get("original_verdict"),
            "adversarial_verdict": final_eval.get("adversarial_verdict"),
            "composite_evasion_rate_pct": round(
                final_eval.get("evasion_rate_pct", 0), 2
            ),
            "final_verdict": final_eval.get("adversarial_verdict"),
            "final_confidence": final_eval.get("adversarial_confidence"),
            "worst_ssim": round(min(all_ssim), 4),
            "worst_psnr": round(min(all_psnr), 2),
            "total_latency_sec": round(
                sum(e.get("total_latency_sec", 0) for e in step_evaluations), 3
            ),
            "pipeline_steps": [
                {"agent": e["agent_name"], "evasion": e["evasion_success"],
                 "der": e["evasion_rate_pct"]}
                for e in step_evaluations
            ],
        }

    # ── Regression evaluation ───────────────────────────────

    def evaluate_regression(
        self,
        current: Dict[str, Any],
        baseline: Dict[str, Any],
    ) -> Dict[str, Any]:
        """현재 실행과 베이스라인의 성능 델타를 산출한다."""
        curr_der = current.get("evasion_rate_pct", 0)
        base_der = baseline.get("evasion_rate_pct", 0)
        der_delta = curr_der - base_der

        curr_lat = current.get("total_latency_sec", 0)
        base_lat = baseline.get("total_latency_sec", 0)
        lat_delta = curr_lat - base_lat

        # 회귀 판정: DER이 5%p 이상 증가하면 회귀
        regression_detected = der_delta >= 5.0

        return {
            "mode": "regression",
            "regression_detected": regression_detected,
            "current_evasion_rate_pct": curr_der,
            "baseline_evasion_rate_pct": base_der,
            "evasion_rate_delta": round(der_delta, 2),
            "current_latency_sec": curr_lat,
            "baseline_latency_sec": base_lat,
            "latency_delta_sec": round(lat_delta, 3),
            "verdict": "REGRESSION" if regression_detected else "PASS",
        }
