"""
ADAG Agent Harness — Trace Logger

보고서 §4.2: TraceLogger — 완전 추적 시스템
모든 에이전트 행동을 JSONL 형식으로 저장하며, 정부 감사 및 학술 재현에
필요한 불변(immutable) 감사 로그를 생성한다.
"""

import os
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger


class TraceLogger:
    """
    Append-only JSONL 트레이스 로거.

    각 run_id별로 독립 JSONL 파일을 생성하고, SHA-256 해시 체인으로
    이벤트 위변조를 방지한다.
    """

    def __init__(self, log_dir: Optional[Path] = None):
        # TRUTHLENS_ADAG_DATA_DIR (2026-11-26): lets tests/deployments move ADAG artifacts out of the source tree
        self.log_dir = log_dir or (
            Path(os.environ["TRUTHLENS_ADAG_DATA_DIR"]) / "adag_traces" if os.environ.get("TRUTHLENS_ADAG_DATA_DIR")
            else Path(__file__).resolve().parents[4] / "logs" / "adag_traces")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._prev_hashes: Dict[str, str] = {}

    # ── Public API ──────────────────────────────────────────

    def log_event(self, run_id: str, event_type: str, data: Dict[str, Any]) -> None:
        """단일 이벤트를 run_id의 JSONL 파일에 추가."""
        entry = {
            "ts": datetime.now().isoformat(),
            "run_id": run_id,
            "event": event_type,
            "data": data,
        }
        # 해시 체인
        prev = self._prev_hashes.get(run_id, "0" * 64)
        entry["hash"] = self._chain_hash(prev, json.dumps(entry, default=str, ensure_ascii=False))
        self._prev_hashes[run_id] = entry["hash"]

        self._append(run_id, entry)

    def log_harness_start(self, run_id: str, mode: str, agents: List[str], payload_summary: Dict) -> None:
        self.log_event(run_id, "harness_start", {
            "mode": mode, "agents": agents, "payload": payload_summary,
        })

    def log_harness_end(self, run_id: str, status: str, duration_sec: float) -> None:
        self.log_event(run_id, "harness_end", {
            "status": status, "duration_sec": round(duration_sec, 3),
        })

    def log_attack_start(self, run_id: str, agent_name: str, params: Dict) -> None:
        self.log_event(run_id, "attack_start", {
            "agent": agent_name, "params": params,
        })

    def log_attack_end(self, run_id: str, agent_name: str, success: bool,
                       duration_sec: float, quality: Dict[str, float]) -> None:
        self.log_event(run_id, "attack_end", {
            "agent": agent_name, "success": success,
            "duration_sec": round(duration_sec, 3), "quality_metrics": quality,
        })

    def log_detection(self, run_id: str, phase: str, verdict: str,
                      confidence: float, duration_sec: float) -> None:
        """phase: 'original' | 'adversarial'"""
        self.log_event(run_id, f"detection_{phase}", {
            "verdict": verdict, "confidence": round(confidence, 4),
            "duration_sec": round(duration_sec, 3),
        })

    def log_evaluation(self, run_id: str, metrics: Dict[str, Any]) -> None:
        self.log_event(run_id, "evaluation", metrics)

    # ── Read ────────────────────────────────────────────────

    def get_trace(self, run_id: str) -> List[Dict[str, Any]]:
        """run_id의 전체 이벤트를 읽고 해시 체인 무결성을 검증한다."""
        filepath = self.log_dir / f"{run_id}.jsonl"
        if not filepath.exists():
            return []

        events = []
        prev_hash = "0" * 64
        for line in filepath.read_text().splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            expected = self._chain_hash(prev_hash, json.dumps(
                {k: v for k, v in entry.items() if k != "hash"}, default=str, ensure_ascii=False
            ))
            entry["integrity_ok"] = (entry.get("hash") == expected)
            prev_hash = entry.get("hash", prev_hash)
            events.append(entry)

        return events

    def list_runs(self, limit: int = 50) -> List[str]:
        """최근 run_id 목록 반환."""
        files = sorted(self.log_dir.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
        return [f.stem for f in files[:limit]]

    # ── Internal ────────────────────────────────────────────

    def _append(self, run_id: str, entry: Dict) -> None:
        filepath = self.log_dir / f"{run_id}.jsonl"
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str, ensure_ascii=False) + "\n")

    @staticmethod
    def _chain_hash(prev_hash: str, data: str) -> str:
        return hashlib.sha256(f"{prev_hash}{data}".encode()).hexdigest()
