"""
ADAG Agent Harness — Harness Runner (메인 실행 엔진)

보고서 §4.1: HarnessRunner — ADAG 에이전트 실행 흐름 제어
보고서 §6.1: Single / Composite / Regression 세 가지 실행 모드
보고서 §5.1: Harness-StateGraph 연결 패턴
"""

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger

from .base_agent import AttackPayload, AgentResult, HarnessResult, BaseADAGAgent
from .trace_logger import TraceLogger
from .evaluator import EvaluatorSuite


class TruthLensHarness:
    """
    TruthLens ADAG Agent Harness — 메인 오케스트레이터.

    보고서 §2.1 계층 구조:
      L0 제어 (HarnessRunner) → L1 관찰 (TraceLogger) →
      L2 평가 (EvaluatorSuite) → L3 공격 (ADAG Agents) →
      L4 탐지 (TruthLens SUT)
    """

    def __init__(self):
        self.agents: Dict[str, BaseADAGAgent] = {}
        self.trace_logger = TraceLogger()
        self.evaluator = EvaluatorSuite()
        self._detector = None
        self._results_file = Path(__file__).resolve().parents[4] / "logs" / "adag_results.json"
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

    # ── Execution Modes (보고서 §6.1) ───────────────────────

    async def run_single(self, agent_name: str, payload: AttackPayload) -> HarnessResult:
        """
        Single 모드: 단일 모듈 격리 실행.

        보고서 §6.1: "단일 모듈 격리 실행. 회귀 테스트 및 취약점 단독 검증에 사용."
        흐름: 원본 탐지 → 공격 → 적대적 탐지 → 평가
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
            # 1) SUT 탐지: 원본 미디어
            orig_det, orig_lat = await self._detect(payload.media_path)
            self.trace_logger.log_detection(
                run_id, "original",
                orig_det.get("verdict", "UNKNOWN"),
                float(orig_det.get("confidence", 0)), orig_lat,
            )

            # 2) 에이전트 공격 실행
            self.trace_logger.log_attack_start(run_id, agent_name, payload.params)
            agent_result = agent.attack(payload)
            self.trace_logger.log_attack_end(
                run_id, agent_name, agent_result.success,
                agent_result.attack_duration_sec, agent_result.quality_metrics,
            )

            # 3) SUT 탐지: 적대적 미디어
            adv_det = {}
            adv_lat = 0.0
            if agent_result.success and agent_result.adversarial_path:
                adv_det, adv_lat = await self._detect(agent_result.adversarial_path)
                self.trace_logger.log_detection(
                    run_id, "adversarial",
                    adv_det.get("verdict", "UNKNOWN"),
                    float(adv_det.get("confidence", 0)), adv_lat,
                )

            # 4) 평가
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
            return HarnessResult(run_id=run_id, status="timeout", duration_sec=time.time() - t0)
        except Exception as e:
            logger.error(f"Harness single run failed: {e}")
            self.trace_logger.log_harness_end(run_id, "error", time.time() - t0)
            return HarnessResult(run_id=run_id, status="error",
                                 duration_sec=time.time() - t0, error=str(e))

    async def run_composite(self, agent_names: List[str], payload: AttackPayload) -> HarnessResult:
        """
        Composite 모드: 복합 공격 순차 파이프라인.

        보고서 §6.1: "4개 모듈 순차 파이프라인 실행. 복합 공격 시나리오 검증."
        흐름: BSI → GFD → TM → TH (각 모듈 출력이 다음 모듈 입력)
        """
        t0 = time.time()
        run_id = payload.run_id

        self.trace_logger.log_harness_start(run_id, "composite", agent_names, {
            "media_path": payload.media_path, "params": payload.params,
        })

        try:
            # 원본 탐지
            orig_det, orig_lat = await self._detect(payload.media_path)
            self.trace_logger.log_detection(
                run_id, "original",
                orig_det.get("verdict", "UNKNOWN"),
                float(orig_det.get("confidence", 0)), orig_lat,
            )

            # 순차 공격 체인
            current_path = payload.media_path
            all_agent_results = []
            step_evals = []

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
                result = agent.attack(step_payload)
                self.trace_logger.log_attack_end(
                    run_id, agent_name, result.success,
                    result.attack_duration_sec, result.quality_metrics,
                )
                all_agent_results.append(result)

                if result.success and result.adversarial_path:
                    # 중간 단계 탐지
                    step_det, step_lat = await self._detect(result.adversarial_path)
                    step_eval = self.evaluator.evaluate(
                        agent_name=agent_name,
                        agent_quality=result.quality_metrics,
                        attack_duration_sec=result.attack_duration_sec,
                        original_detection=orig_det,
                        adversarial_detection=step_det,
                        sut_latency_original=orig_lat,
                        sut_latency_adversarial=step_lat,
                    )
                    step_evals.append(step_eval)
                    current_path = result.adversarial_path

            # 최종 탐지
            final_det, final_lat = await self._detect(current_path)
            self.trace_logger.log_detection(
                run_id, "adversarial",
                final_det.get("verdict", "UNKNOWN"),
                float(final_det.get("confidence", 0)), final_lat,
            )

            # 종합 평가
            composite_eval = self.evaluator.evaluate_composite(step_evals)
            self.trace_logger.log_evaluation(run_id, composite_eval)

            duration = time.time() - t0
            self.trace_logger.log_harness_end(run_id, "done", duration)

            result = HarnessResult(
                run_id=run_id, status="done", mode="composite",
                agent_results=all_agent_results,
                original_detection=orig_det,
                adversarial_detection=final_det,
                evaluation=composite_eval,
                duration_sec=duration,
            )
            self._persist_result(result)
            return result

        except Exception as e:
            logger.error(f"Harness composite run failed: {e}")
            self.trace_logger.log_harness_end(run_id, "error", time.time() - t0)
            return HarnessResult(run_id=run_id, status="error",
                                 duration_sec=time.time() - t0, error=str(e))

    # ── Status & Results ────────────────────────────────────

    def get_status(self) -> Dict[str, Any]:
        """Harness + 전체 모듈 상태 반환."""
        return {
            "connected": True,
            "version": "2.0.0-harness",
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
        """저장된 ADAG 결과 목록 반환."""
        results = self._load_results()
        total = len(results)
        start = (page - 1) * limit
        paged = results[start:start + limit]

        # 요약 통계
        evasion_count = sum(1 for r in results if r.get("evaluation", {}).get("evasion_success"))
        total_runs = len(results)
        avg_der = 0.0
        if total_runs:
            avg_der = sum(r.get("evaluation", {}).get("evasion_rate_pct", 0) for r in results) / total_runs

        return {
            "results": paged,
            "total": total,
            "page": page,
            "limit": limit,
            "summary": {
                "total_tests": total_runs,
                "evasion_count": evasion_count,
                "evasion_rate_pct": round(avg_der, 2),
                "most_vulnerable": self._find_most_vulnerable(results),
            },
        }

    # ── Internal ────────────────────────────────────────────

    async def _detect(self, media_path: str) -> tuple:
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
            logger.error(f"SUT detection failed: {e}")
            return {"verdict": "ERROR", "confidence": 0.0, "error": str(e)}, time.time() - t0

    def _persist_result(self, result: HarnessResult) -> None:
        """결과를 adag_results.json에 추가."""
        results = self._load_results()
        entry = result.to_dict()
        entry["created_at"] = datetime.now().isoformat()
        results.insert(0, entry)
        if len(results) > 500:
            results[:] = results[:500]
        try:
            self._results_file.write_text(
                json.dumps(results, ensure_ascii=False, default=str), encoding="utf-8"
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
    def _find_most_vulnerable(results: List[Dict]) -> str:
        """가장 취약한 에이전트(가장 높은 회피율)를 식별."""
        agent_ders: Dict[str, List[float]] = {}
        for r in results:
            ev = r.get("evaluation", {})
            name = ev.get("agent_name", "")
            if name:
                agent_ders.setdefault(name, []).append(ev.get("evasion_rate_pct", 0))

        if not agent_ders:
            return "N/A"

        worst = max(agent_ders.items(), key=lambda x: sum(x[1]) / len(x[1]))
        return worst[0]
