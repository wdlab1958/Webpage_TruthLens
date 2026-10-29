"""
eval/runner.py — Phase 2-4 평가 러너 + 2-5 회귀 게이트

  truthlens-eval run   --manifest data.jsonl --out results/run.json [--api http://127.0.0.1:8002 --token ...]
  truthlens-eval gate  --baseline results/baseline.json --candidate results/run.json [--max-auc-drop 0.02]
  truthlens-eval manifest <dir> --out data.jsonl [--source ffpp]
  truthlens-eval determinism --file sample.mp4 --runs 20 [--api ... --token ...]

실행 모드:
  * in-process (기본): TruthLensDeepfakeDetector.detect() 직접 호출
  * --api: 가동 중인 ai-core 에 /detect/upload 로 전송 (JWT 필요)

결과 JSON 에는 pipeline_version / config_hash / model_versions 가 포함되어 매트릭스 비교가 가능하다.
MLflow 가 설치돼 있고 MLFLOW_TRACKING_URI 가 설정되면 run 을 기록한다 (선택).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import mimetypes
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from evalharness.datasets import Sample, read_manifest
from evalharness.metrics import summarize


@dataclass
class SampleResult:
    id: str
    path: str
    label: int
    modality: str
    p_fake: Optional[float]
    verdict: str
    verdict_v2: str
    confidence: Optional[float]
    coverage: Optional[float]
    insufficient: bool
    latency_ms: float
    error: str = ""
    module_status: Dict[str, str] = field(default_factory=dict)


async def _run_inprocess(samples: List[Sample], force: bool) -> List[SampleResult]:
    from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
    det = TruthLensDeepfakeDetector()
    out: List[SampleResult] = []
    for s in samples:
        t0 = time.time()
        try:
            r = await det.detect(s.path, s.modality if s.modality != "auto" else "auto",
                                 options={"force_reanalyze": force})
            fs = r.get("fusion_scores", {}) or {}
            out.append(SampleResult(
                id=s.id, path=s.path, label=s.label, modality=s.modality,
                p_fake=r.get("p_fake", fs.get("final")), verdict=r.get("verdict", ""),
                verdict_v2=r.get("verdict_v2", ""), confidence=r.get("confidence"),
                coverage=fs.get("_coverage"), insufficient=bool(r.get("insufficient_evidence")),
                latency_ms=(time.time() - t0) * 1000,
                module_status={k: (v or {}).get("status", "") for k, v in (r.get("module_results") or {}).items()},
            ))
        except Exception as e:  # noqa: BLE001
            out.append(SampleResult(id=s.id, path=s.path, label=s.label, modality=s.modality, p_fake=None,
                                    verdict="ERROR", verdict_v2="", confidence=None, coverage=None,
                                    insufficient=True, latency_ms=(time.time() - t0) * 1000, error=str(e)[:300]))
    return out


def _run_api(samples: List[Sample], api: str, token: str, force: bool = False) -> List[SampleResult]:
    import requests
    out: List[SampleResult] = []
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for s in samples:
        t0 = time.time()
        try:
            with open(s.path, "rb") as f:
                mime = mimetypes.guess_type(s.path)[0] or "application/octet-stream"
                r = requests.post(f"{api}/detect/upload", files={"file": (Path(s.path).name, f, mime)},
                                  params={"force_reanalyze": "true" if force else "false"},
                                  headers=headers, timeout=1800)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            d = r.json()
            fs = d.get("fusion_scores") or {}
            out.append(SampleResult(
                id=s.id, path=s.path, label=s.label, modality=s.modality,
                p_fake=d.get("fake_probability", fs.get("final")), verdict=d.get("verdict", ""),
                verdict_v2=d.get("verdict_v2", ""), confidence=d.get("confidence"),
                coverage=fs.get("_coverage"), insufficient=bool(d.get("insufficient_evidence")),
                latency_ms=(time.time() - t0) * 1000))
        except Exception as e:  # noqa: BLE001
            out.append(SampleResult(id=s.id, path=s.path, label=s.label, modality=s.modality, p_fake=None,
                                    verdict="ERROR", verdict_v2="", confidence=None, coverage=None,
                                    insufficient=True, latency_ms=(time.time() - t0) * 1000, error=str(e)[:300]))
    return out


def _versions() -> Dict[str, Any]:
    try:
        from core.versioning import PIPELINE_VERSION, config_hash, model_versions
        return {"pipeline_version": PIPELINE_VERSION, "config_hash": config_hash(), "model_versions": model_versions()}
    except Exception:
        return {"pipeline_version": "unknown", "config_hash": "", "model_versions": {}}


def evaluate(manifest: str, out: Optional[str] = None, api: Optional[str] = None, token: str = "",
             force: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
    samples = read_manifest(manifest)
    if limit:
        samples = samples[:limit]
    results = _run_api(samples, api, token) if api else asyncio.run(_run_inprocess(samples, force))

    scored = [r for r in results if r.p_fake is not None and r.verdict != "ERROR"]
    report: Dict[str, Any] = {
        "manifest": manifest,
        "manifest_sha256": hashlib.sha256(Path(manifest).read_bytes()).hexdigest(),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **_versions(),
        "n_samples": len(results),
        "n_errors": len(results) - len(scored),
        "overall": summarize([r.label for r in scored], [r.p_fake for r in scored],
                             [r.latency_ms for r in scored], [r.insufficient for r in scored],
                             [r.coverage for r in scored if r.coverage is not None]),
        "by_modality": {},
        "samples": [r.__dict__ for r in results],
    }
    for mod in sorted({r.modality for r in scored}):
        sub = [r for r in scored if r.modality == mod]
        report["by_modality"][mod] = summarize([r.label for r in sub], [r.p_fake for r in sub],
                                               [r.latency_ms for r in sub], [r.insufficient for r in sub],
                                               [r.coverage for r in sub if r.coverage is not None])
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    _maybe_mlflow(report)
    return report


def _maybe_mlflow(report: Dict[str, Any]) -> None:
    if not os.getenv("MLFLOW_TRACKING_URI"):
        return
    try:
        import mlflow
        with mlflow.start_run(run_name=f"truthlens-eval {report['pipeline_version']}"):
            mlflow.log_params({"pipeline_version": report["pipeline_version"], "config_hash": report["config_hash"][:12],
                               "manifest_sha256": report["manifest_sha256"][:12]})
            for k, v in report["overall"].items():
                if isinstance(v, (int, float)) and v is not None:
                    mlflow.log_metric(k, float(v))
    except Exception as e:  # noqa: BLE001
        print(f"[truthlens-eval] MLflow logging skipped: {e}", file=sys.stderr)


# ──────────────────────────────────────────────────────────────────────
# Regression gate (Phase 2-5)
# ──────────────────────────────────────────────────────────────────────
GATE_METRICS = {  # metric: (direction, max_regression)
    "auc": ("higher", 0.02),
    "tpr_at_fpr_1pct": ("higher", 0.05),
    "eer": ("lower", 0.02),
    "ece": ("lower", 0.02),
}


def gate(baseline: Dict[str, Any], candidate: Dict[str, Any], overrides: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    tol = {k: v[1] for k, v in GATE_METRICS.items()}
    tol.update(overrides or {})
    checks = []
    passed = True
    b, c = baseline.get("overall", {}), candidate.get("overall", {})
    for metric, (direction, _) in GATE_METRICS.items():
        bv, cv = b.get(metric), c.get(metric)
        if bv is None or cv is None:
            checks.append({"metric": metric, "status": "SKIP", "baseline": bv, "candidate": cv})
            continue
        delta = cv - bv if direction == "higher" else bv - cv
        ok = delta >= -tol[metric]
        passed &= ok
        checks.append({"metric": metric, "status": "PASS" if ok else "FAIL", "baseline": bv, "candidate": cv,
                       "delta": round(delta, 4), "tolerance": tol[metric]})
    return {"passed": passed, "checks": checks,
            "baseline_version": baseline.get("pipeline_version"), "candidate_version": candidate.get("pipeline_version")}


# ──────────────────────────────────────────────────────────────────────
# Determinism KPI (Exit Gate 1): same input N times → variance 0
# ──────────────────────────────────────────────────────────────────────
def determinism(file: str, runs: int = 20, api: Optional[str] = None, token: str = "",
                force_first: bool = True, force_all: bool = False) -> Dict[str, Any]:
    s = Sample(path=file, label=-1, modality="auto", id=Path(file).name)
    rows = []
    for i in range(runs):
        force = force_all or (force_first and i == 0)
        r = (_run_api([s], api, token, force) if api else asyncio.run(_run_inprocess([s], force)))[0]
        rows.append(r)
    ps = [r.p_fake for r in rows if r.p_fake is not None]
    verdicts = [r.verdict for r in rows]
    v2 = [r.verdict_v2 for r in rows]
    return {
        "file": file, "runs": runs, "force_all": force_all, "mode": "api" if api else "in-process",
        "p_fake_values": ps,
        "p_fake_variance": (statistics.pvariance(ps) if len(ps) > 1 else 0.0),
        "p_fake_distinct": sorted(set(ps)),
        "verdict_distinct": sorted(set(verdicts)),
        "verdict_v2_distinct": sorted(set(v2)),
        # KPI passes only if every run produced a score and all scores/verdicts are identical
        "determinism_index_pass": (len(ps) == runs and len(set(ps)) == 1 and len(set(verdicts)) == 1),
        "latency_ms": [round(r.latency_ms, 1) for r in rows],
        "errors": [r.error for r in rows if r.error],
    }
