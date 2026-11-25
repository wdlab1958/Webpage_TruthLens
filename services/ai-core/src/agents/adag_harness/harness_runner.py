"""
ADAG Agent Harness — Harness Runner (메인 실행 엔진)

보고서 §4.1: HarnessRunner — ADAG 에이전트 실행 흐름 제어
보고서 §6.1: Single / Composite / Regression 세 가지 실행 모드
보고서 §5.1: Harness-StateGraph 연결 패턴

FIX-01 (2026-10-29, ADR-001/006/032):
  * 공격 산출물이 없는 실행(에이전트 실패)은 적대적 탐지·회피율을 생성하지 않는다 (fail-closed).
  * run status: done(전원 성공) / partial(일부 성공) / failed(전원 실패) / error / timeout
  * summary 는 평가 가능(evaluable) 실행만으로 산출하고, 분모가 0 이면 null 을 반환한다.
  * 과거 저장 결과는 원본을 수정하지 않고 조회 시 같은 규칙으로 재정규화한다.
FIX-02: 실행 전에 에이전트 media_types 와 입력 미디어 타입을 대조한다 (unsupported_media_type → failed).
"""

import os
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

from .base_agent import AttackPayload, AgentResult, HarnessResult, BaseADAGAgent, resolve_media_type
from .trace_logger import TraceLogger
from .evaluator import EvaluatorSuite


# ──────────────────────────────────────────────────────────────
# Pure helpers (unit-tested in tests/test_adag_harness.py)
# ──────────────────────────────────────────────────────────────

def sanitize_json(obj: Any) -> Any:
    """NaN/±Inf → None (재귀). JSON 응답·저장 파일에 비유한 값이 들어가지 않도록 한다 (ADR-008 센티넬 금지)."""
    import math
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    try:  # numpy scalars
        import numpy as _np
        if isinstance(obj, _np.generic):
            return sanitize_json(obj.item())
    except Exception:
        pass
    return obj


def run_status_from_agents(agent_results: List[Dict[str, Any]]) -> str:
    """done = 전원 성공, partial = 일부 성공, failed = 전원 실패(또는 결과 없음)."""
    if not agent_results:
        return "failed"
    ok = [bool(r.get("success")) and bool(r.get("adversarial_path")) for r in agent_results]
    if all(ok):
        return "done"
    if any(ok):
        return "partial"
    return "failed"


def not_evaluable(reason: str, agent_name: str = "") -> Dict[str, Any]:
    out = {"evaluable": False, "reason": reason or "attack produced no adversarial media"}
    if agent_name:
        out["agent_name"] = agent_name
    return out


def is_evaluable(evaluation: Optional[Dict[str, Any]]) -> bool:
    return bool(evaluation) and evaluation.get("evaluable") is True and "evasion_success" in evaluation


def normalize_result(entry: Dict[str, Any]) -> Dict[str, Any]:
    """저장된(과거 포함) 실행 1건을 FIX-01 규칙으로 재정규화한다. 원본 dict 는 변경하지 않는다.

    * 에이전트 산출물이 없는데 evaluation 에 회피율이 붙어 있으면 제거한다.
    * status 를 agent_results 로부터 다시 계산한다 (error/timeout 은 유지).
    """
    e = sanitize_json(dict(entry))
    agents = e.get("agent_results") or []
    if e.get("status") in ("error", "timeout"):
        e["evaluation"] = e.get("evaluation") if is_evaluable(e.get("evaluation")) else not_evaluable(
            e.get("error") or e.get("status"))
        e["normalized"] = True
        return e

    status = run_status_from_agents(agents)
    e["status"] = status
    ev = e.get("evaluation") or {}
    if status == "failed":
        reason = next((a.get("error") for a in agents if a.get("error")), None) or "attack failed"
        e["adversarial_detection"] = None
        e["evaluation"] = not_evaluable(str(reason), agents[0].get("agent_name", "") if agents else "")
    elif ev.get("evaluable") is False:
        # 이미 평가 불가로 기록된 실행(SUT 오류 등) — 사유를 보존한다
        e["evaluation"] = {**ev, "reason": str(ev.get("reason") or "not evaluable")}
    elif not is_evaluable(ev):
        # 성공 실행인데 구버전 포맷(evaluable 플래그 없음) → evasion_success 가 있으면 평가 가능으로 승격
        if "evasion_success" in ev:
            e["evaluation"] = {**ev, "evaluable": True}
        elif "composite_evasion_rate_pct" in ev:
            e["evaluation"] = {**ev, "evaluable": True,
                               "evasion_success": bool(ev.get("evasion_count", 0) > 0),
                               "evasion_rate_pct": ev.get("composite_evasion_rate_pct")}
        else:
            e["evaluation"] = not_evaluable("evaluation missing")
    e["failed_agents"] = [
        {"agent_name": a.get("agent_name"), "error": a.get("error")}
        for a in agents if not (a.get("success") and a.get("adversarial_path"))
    ]
    e["normalized"] = True
    return e


def summarize_results(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """FIX-01 §3: 평가 가능 실행만으로 요약 통계를 산출한다."""
    normalized = [normalize_result(r) for r in results]
    evaluable = [r for r in normalized if is_evaluable(r.get("evaluation"))]
    failed = [r for r in normalized if r["status"] in ("failed", "error", "timeout")]
    partial = [r for r in normalized if r["status"] == "partial"]
    evasion_count = sum(1 for r in evaluable if r["evaluation"].get("evasion_success"))
    n_eval = len(evaluable)

    evasion_rate_pct: Optional[float] = round(evasion_count / n_eval * 100, 2) if n_eval else None
    ders = [float(r["evaluation"].get("evasion_rate_pct")) for r in evaluable
            if isinstance(r["evaluation"].get("evasion_rate_pct"), (int, float))]
    mean_der_pct: Optional[float] = round(sum(ders) / len(ders), 2) if ders else None

    # most_vulnerable: 평가 가능 실행 중 에이전트별 회피 성공률이 가장 높은 것
    per_agent: Dict[str, List[bool]] = {}
    for r in evaluable:
        name = r["evaluation"].get("agent_name") or (
            r["agent_results"][0].get("agent_name") if r.get("agent_results") else "")
        if name:
            per_agent.setdefault(name, []).append(bool(r["evaluation"].get("evasion_success")))
    most_vulnerable: Optional[str] = None
    if per_agent:
        rates = {k: sum(v) / len(v) for k, v in per_agent.items()}
        best = max(rates.items(), key=lambda kv: kv[1])
        most_vulnerable = best[0] if best[1] > 0 else None

    return {
        "total_tests": len(normalized),
        "evaluable_tests": n_eval,
        "failed_tests": len(failed),
        "partial_tests": len(partial),
        "evasion_count": evasion_count,
        # 회피율 = 회피 성공 / 평가 가능 실행. 분모 0 → null (0 / NaN 금지)
        "evasion_rate_pct": evasion_rate_pct,
        # 실행 단위 DER(신뢰도 하락률) 평균 — 별도 지표, 회피율과 혼동 금지
        "mean_der_pct": mean_der_pct,
        "most_vulnerable": most_vulnerable,
        "per_agent": {
            k: {"evaluable": len(v), "evasions": sum(v),
                "evasion_rate_pct": round(sum(v) / len(v) * 100, 2)}
            for k, v in per_agent.items()
        },
        "definition": "evasion_rate_pct = evasion_count / evaluable_tests * 100; failed runs are excluded",
    }


class TruthLensHarness:
    """
    TruthLens ADAG Agent Harness — 메인 오케스트레이터.

    보고서 §2.1 계층 구조:
      L0 제어 (HarnessRunner) → L1 관찰 (TraceLogger) →
      L2 평가 (EvaluatorSuite) → L3 공격 (ADAG Agents) →
      L4 탐지 (TruthLens SUT)
    """

    def __init__(self, results_file: Optional[Path] = None):
        self.agents: Dict[str, BaseADAGAgent] = {}
        self.trace_logger = TraceLogger()
        self.evaluator = EvaluatorSuite()
        self._detector = None
        self._results_file = Path(results_file) if results_file else (
            Path(os.environ["TRUTHLENS_ADAG_DATA_DIR"]) / "adag_results.json" if os.environ.get("TRUTHLENS_ADAG_DATA_DIR")
            else Path(__file__).resolve().parents[4] / "logs" / "adag_results.json")
        self._results_file.parent.mkdir(parents=True, exist_ok=True)
        self._register_agents()

    # ── Agent Registration ──────────────────────────────────

    def _register_agents(self) -> None:
        try:
            from .agents import BSIAgent, GFDAgent, TMAgent, THAgent
            for cls in [BSIAgent, GFDAgent, TMAgent, THAgent]:
                agent = cls()
                self.agents[agent.name] = agent
            logger.info(f"ADAG Harness: {len(self.agents)} agents registered")
        except Exception as e:
            logger.warning(f"ADAG Harness agent registration partial: {e}")

    # ── SUT (System Under Test) ─────────────────────────────

    def _get_detector(self):
        if self._detector is None:
            try:
                from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
                self._detector = TruthLensDeepfakeDetector()
                logger.info("ADAG Harness: SUT detector initialized")
            except Exception as e:
                logger.warning(f"ADAG Harness: SUT detector unavailable: {e}")
        return self._detector

    def set_detector(self, detector) -> None:
        """서버에서 이미 초기화된 detector를 주입."""
        self._detector = detector

    # ── Media-type gate (FIX-02 §3) ─────────────────────────

    @staticmethod
    def _media_gate(agent: BaseADAGAgent, payload: AttackPayload) -> Optional[AgentResult]:
        """에이전트가 지원하지 않는 미디어면 실행하지 않고 failed 결과를 돌려준다."""
        actual = resolve_media_type(payload)
        if actual in agent.media_types:
            return None
        return AgentResult(
            agent_name=agent.name, run_id=payload.run_id, success=False,
            original_path=payload.media_path or "",
            error=f"unsupported_media_type: {actual} not in {agent.media_types}",
            metadata={"reason": "unsupported_media_type", "media_type": actual,
                      "supported": list(agent.media_types)},
        )

    def _run_agent(self, agent: BaseADAGAgent, payload: AttackPayload) -> AgentResult:
        gated = self._media_gate(agent, payload)
        if gated is not None:
            logger.warning(f"ADAG {agent.name}: {gated.error} ({payload.media_path})")
            return gated
        return agent.attack(payload)

    # ── Execution Modes (보고서 §6.1) ───────────────────────

    async def run_single(self, agent_name: str, payload: AttackPayload) -> HarnessResult:
        """
        Single 모드: 단일 모듈 격리 실행.
        흐름: 원본 탐지 → 공격 → (성공 시) 적대적 탐지 → 평가
        """
        t0 = time.time()
        run_id = payload.run_id

        agent = self.agents.get(agent_name)
        if not agent:
            return HarnessResult(run_id=run_id, status="error",
                                 error=f"Agent '{agent_name}' not found")

        self.trace_logger.log_harness_start(run_id, "single", [agent_name], {
            "media_path": payload.media_path, "params": payload.params,
        })

        try:
            # 1) 에이전트 공격 실행 (미디어 타입 게이트 포함) — 실패하면 SUT 를 호출하지 않는다
            self.trace_logger.log_attack_start(run_id, agent_name, payload.params)
            agent_result = self._run_agent(agent, payload)
            self.trace_logger.log_attack_end(
                run_id, agent_name, agent_result.success,
                agent_result.attack_duration_sec, agent_result.quality_metrics,
            )

            if not (agent_result.success and agent_result.adversarial_path):
                duration = time.time() - t0
                self.trace_logger.log_harness_end(run_id, "failed", duration)
                result = HarnessResult(
                    run_id=run_id, status="failed", mode="single",
                    agent_results=[agent_result],
                    original_detection={}, adversarial_detection=None,
                    evaluation=not_evaluable(agent_result.error or "attack failed", agent_name),
                    duration_sec=duration, error=agent_result.error,
                )
                self._persist_result(result)
                return result

            # 2) SUT 탐지: 원본 미디어
            orig_det, orig_lat = await self._detect(payload.media_path)
            self.trace_logger.log_detection(
                run_id, "original",
                orig_det.get("verdict", "UNKNOWN"),
                float(orig_det.get("confidence", 0)), orig_lat,
            )

            # 3) SUT 탐지: 적대적 미디어
            adv_det, adv_lat = await self._detect(agent_result.adversarial_path)
            self.trace_logger.log_detection(
                run_id, "adversarial",
                adv_det.get("verdict", "UNKNOWN"),
                float(adv_det.get("confidence", 0)), adv_lat,
            )

            # 4) 평가 — SUT 오류면 평가 불가
            if orig_det.get("error") or adv_det.get("error"):
                evaluation = not_evaluable(
                    f"SUT detection error: {orig_det.get('error') or adv_det.get('error')}", agent_name)
            else:
                evaluation = self.evaluator.evaluate(
                    agent_name=agent_name,
                    agent_quality=agent_result.quality_metrics,
                    attack_duration_sec=agent_result.attack_duration_sec,
                    original_detection=orig_det,
                    adversarial_detection=adv_det,
                    sut_latency_original=orig_lat,
                    sut_latency_adversarial=adv_lat,
                )
            self.trace_logger.log_evaluation(run_id, evaluation)

            duration = time.time() - t0
            self.trace_logger.log_harness_end(run_id, "done", duration)

            result = HarnessResult(
                run_id=run_id, status="done", mode="single",
                agent_results=[agent_result],
                original_detection=orig_det,
                adversarial_detection=adv_det,
                evaluation=evaluation,
                duration_sec=duration,
            )
            self._persist_result(result)
            return result

        except asyncio.TimeoutError:
            self.trace_logger.log_harness_end(run_id, "timeout", time.time() - t0)
            return HarnessResult(run_id=run_id, status="timeout", duration_sec=time.time() - t0,
                                 evaluation=not_evaluable("timeout", agent_name))
        except Exception as e:
            logger.exception(f"Harness single run failed: {type(e).__name__}: {e}")
            self.trace_logger.log_harness_end(run_id, "error", time.time() - t0)
            return HarnessResult(run_id=run_id, status="error",
                                 duration_sec=time.time() - t0, error=f"{type(e).__name__}: {e}",
                                 evaluation=not_evaluable(f"{type(e).__name__}: {e}", agent_name))

    async def run_composite(self, agent_names: List[str], payload: AttackPayload) -> HarnessResult:
        """
        Composite 모드: 복합 공격 순차 파이프라인 (각 모듈 출력이 다음 모듈 입력).
        실패한 단계는 체인에서 건너뛰며, 전 단계 실패 시 status=failed.
        """
        t0 = time.time()
        run_id = payload.run_id

        self.trace_logger.log_harness_start(run_id, "composite", agent_names, {
            "media_path": payload.media_path, "params": payload.params,
        })

        try:
            orig_det: Dict[str, Any] = {}
            orig_lat = 0.0
            current_path = payload.media_path
            all_agent_results: List[AgentResult] = []
            step_evals: List[Dict[str, Any]] = []

            for agent_name in agent_names:
                agent = self.agents.get(agent_name)
                if not agent:
                    logger.warning(f"Composite: agent '{agent_name}' not found, skipping")
                    continue

                step_payload = AttackPayload(
                    media_path=current_path, media_type=payload.media_type,
                    params=payload.params, run_id=run_id,
                    text_content=payload.text_content,
                    max_frames=payload.max_frames,
                )

                self.trace_logger.log_attack_start(run_id, agent_name, payload.params)
                result = self._run_agent(agent, step_payload)
                self.trace_logger.log_attack_end(
                    run_id, agent_name, result.success,
                    result.attack_duration_sec, result.quality_metrics,
                )
                all_agent_results.append(result)

                if result.success and result.adversarial_path:
                    if not orig_det:  # 첫 성공 시점에만 원본 탐지 (SUT 호출 최소화)
                        orig_det, orig_lat = await self._detect(payload.media_path)
                        self.trace_logger.log_detection(
                            run_id, "original", orig_det.get("verdict", "UNKNOWN"),
                            float(orig_det.get("confidence", 0)), orig_lat)
                    step_det, step_lat = await self._detect(result.adversarial_path)
                    if not (orig_det.get("error") or step_det.get("error")):
                        step_evals.append(self.evaluator.evaluate(
                            agent_name=agent_name,
                            agent_quality=result.quality_metrics,
                            attack_duration_sec=result.attack_duration_sec,
                            original_detection=orig_det,
                            adversarial_detection=step_det,
                            sut_latency_original=orig_lat,
                            sut_latency_adversarial=step_lat,
                        ))
                    current_path = result.adversarial_path

            status = run_status_from_agents([r.to_dict() for r in all_agent_results])
            duration = time.time() - t0

            if status == "failed":
                self.trace_logger.log_harness_end(run_id, "failed", duration)
                first_err = next((r.error for r in all_agent_results if r.error), "all attacks failed")
                result = HarnessResult(
                    run_id=run_id, status="failed", mode="composite",
                    agent_results=all_agent_results, original_detection={},
                    adversarial_detection=None,
                    evaluation=not_evaluable(first_err or "all attacks failed"),
                    duration_sec=duration, error=first_err,
                )
                self._persist_result(result)
                return result

            final_det, final_lat = await self._detect(current_path)
            self.trace_logger.log_detection(
                run_id, "adversarial", final_det.get("verdict", "UNKNOWN"),
                float(final_det.get("confidence", 0)), final_lat)

            composite_eval = self.evaluator.evaluate_composite(step_evals)
            if composite_eval.get("evaluable"):
                composite_eval["agent_name"] = "+".join(
                    r.agent_name for r in all_agent_results if r.success and r.adversarial_path)
            self.trace_logger.log_evaluation(run_id, composite_eval)
            self.trace_logger.log_harness_end(run_id, status, duration)

            result = HarnessResult(
                run_id=run_id, status=status, mode="composite",
                agent_results=all_agent_results,
                original_detection=orig_det,
                adversarial_detection=final_det,
                evaluation=composite_eval,
                duration_sec=duration,
            )
            self._persist_result(result)
            return result

        except Exception as e:
            logger.exception(f"Harness composite run failed: {type(e).__name__}: {e}")
            self.trace_logger.log_harness_end(run_id, "error", time.time() - t0)
            return HarnessResult(run_id=run_id, status="error",
                                 duration_sec=time.time() - t0, error=f"{type(e).__name__}: {e}",
                                 evaluation=not_evaluable(f"{type(e).__name__}: {e}"))

    # ── Status & Results ────────────────────────────────────

    def get_status(self) -> Dict[str, Any]:
        """Harness + 전체 모듈 상태 반환."""
        return {
            "connected": True,
            "version": "2.1.0-harness",
            "last_sync": datetime.now().isoformat(),
            "harness_enabled": True,
            "modes": ["single", "composite", "regression"],
            "modules": {
                agent.name: {
                    "enabled": True,
                    "status": "ready",
                    "module_id": agent.module_id,
                    "target_agent": agent.target_agent,
                    "media_types": agent.media_types,
                }
                for agent in self.agents.values()
            },
        }

    def get_results(self, page: int = 1, limit: int = 20) -> Dict[str, Any]:
        """저장된 ADAG 결과 목록 반환 (조회 시 FIX-01 규칙으로 재정규화, 원본 파일은 불변)."""
        raw = self._load_results()
        results = [normalize_result(r) for r in raw]
        total = len(results)
        start = (page - 1) * limit
        paged = results[start:start + limit]
        return sanitize_json({
            "results": paged,
            "total": total,
            "page": page,
            "limit": limit,
            "summary": summarize_results(raw),
        })

    def get_result(self, run_id: str) -> Optional[Dict[str, Any]]:
        for r in self._load_results():
            if r.get("run_id") == run_id:
                return normalize_result(r)
        return None

    # ── Internal ────────────────────────────────────────────

    async def _detect(self, media_path: str) -> Tuple[Dict[str, Any], float]:
        """SUT 탐지 실행 — (detection_result, latency_sec)."""
        det = self._get_detector()
        if det is None:
            return {"verdict": "UNKNOWN", "confidence": 0.0, "error": "detector unavailable"}, 0.0

        t0 = time.time()
        try:
            result = await det.detect(media_path=media_path, media_type="auto")
            latency = time.time() - t0
            return result, latency
        except Exception as e:
            logger.error(f"SUT detection failed: {type(e).__name__}: {e}")
            return {"verdict": "ERROR", "confidence": 0.0, "error": f"{type(e).__name__}: {e}"}, time.time() - t0

    def _persist_result(self, result: HarnessResult) -> None:
        """결과를 adag_results.json에 추가."""
        # 과거 저장분에 Infinity/NaN 이 남아 있을 수 있으므로 (수정 이전 persist) 전체를 재정규화한 뒤 기록한다.
        results = [sanitize_json(r) for r in self._load_results()]
        entry = sanitize_json(result.to_dict())
        entry["created_at"] = datetime.now().isoformat()
        results.insert(0, entry)
        if len(results) > 500:
            results[:] = results[:500]
        try:
            self._results_file.write_text(
                json.dumps(results, ensure_ascii=False, default=str, allow_nan=False), encoding="utf-8"
            )
        except Exception as e:
            logger.error(f"Failed to persist ADAG result: {e}")

    def _load_results(self) -> List[Dict]:
        try:
            if self._results_file.exists():
                return json.loads(self._results_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"Failed to load ADAG results: {e}")
        return []

    @staticmethod
    def _find_most_vulnerable(results: List[Dict]) -> Optional[str]:
        """하위 호환용 — summarize_results 의 most_vulnerable 과 동일 규칙."""
        return summarize_results(results)["most_vulnerable"]
