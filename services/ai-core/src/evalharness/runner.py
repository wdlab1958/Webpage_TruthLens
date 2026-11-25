"""
eval/runner.py — Phase 2-4 평가 러너 + 2-5 회귀 게이트

  truthlens-eval run   --manifest data.jsonl|data.csv --out results/run.json [--md results/run.md]
                       [--api http://127.0.0.1:8002 --token ...]      (JSON + Markdown 리포트)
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
from evalharness.metrics import summarize, confusion, normalize_verdict, ERROR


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
    prediction: str = ""          # FAKE | REAL | ABSTAIN | ERROR (evalharness.metrics.normalize_verdict)
    abstained: bool = False
    file_sha256: str = ""
    file_bytes: int = 0


def _error_row(s: Sample, t0: float, msg: str) -> SampleResult:
    return SampleResult(id=s.id, path=s.path, label=s.label, modality=s.modality, p_fake=None,
                        verdict="ERROR", verdict_v2="", confidence=None, coverage=None, insufficient=True,
                        latency_ms=(time.time() - t0) * 1000, error=str(msg)[:300], prediction=ERROR)


def _row_from_result(s: Sample, r: Dict[str, Any], t0: float) -> SampleResult:
    fs = r.get("fusion_scores", {}) or {}
    abstained = bool(r.get("abstained")) or bool(r.get("insufficient_evidence"))
    p = r.get("p_fake", r.get("fake_probability", fs.get("final")))
    if r.get("abstained"):
        p = None   # an explicit abstention carries no score (its 0.5 is a placeholder, not a prediction)
    ms = r.get("module_results") or {}
    module_status = ({k: (v or {}).get("status", "") for k, v in ms.items()} if isinstance(ms, dict)
                     else (r.get("module_status") or {}))
    return SampleResult(
        id=s.id, path=s.path, label=s.label, modality=s.modality,
        p_fake=(float(p) if p is not None else None), verdict=str(r.get("verdict", "") or ""),
        verdict_v2=str(r.get("verdict_v2", "") or ""), confidence=r.get("confidence"),
        coverage=fs.get("_coverage"), insufficient=bool(r.get("insufficient_evidence")),
        latency_ms=(time.time() - t0) * 1000, module_status=module_status or {},
        prediction=normalize_verdict(r.get("verdict", ""), abstained=abstained), abstained=abstained)


async def _run_inprocess(samples: List[Sample], force: bool, detector: Any = None) -> List[SampleResult]:
    """Run the REAL pipeline in-process. `detector` may be injected (unit tests use a stub with the same
    `async detect(path, media_type, options=...)` signature); by default TruthLensDeepfakeDetector is used."""
    if detector is None:
        from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
        detector = TruthLensDeepfakeDetector()
    out: List[SampleResult] = []
    for s in samples:
        t0 = time.time()
        if not Path(s.path).is_file():
            out.append(_error_row(s, t0, f"file not found: {s.path}"))
            continue
        try:
            r = await detector.detect(s.path, s.modality if s.modality != "auto" else "auto",
                                      options={"force_reanalyze": force})
            out.append(_row_from_result(s, r, t0))
        except Exception as e:  # noqa: BLE001
            out.append(_error_row(s, t0, str(e)))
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
            out.append(_row_from_result(s, r.json(), t0))
        except Exception as e:  # noqa: BLE001
            out.append(_error_row(s, t0, str(e)))
    return out


def _versions() -> Dict[str, Any]:
    out: Dict[str, Any] = {"product_version": "unknown", "pipeline_version": "unknown", "config_hash": "",
                           "model_versions": {}}
    try:
        from core.version import __version__
        out["product_version"] = __version__
    except Exception:
        pass
    try:
        from core.versioning import PIPELINE_VERSION, config_hash, model_versions
        out.update(pipeline_version=PIPELINE_VERSION, config_hash=config_hash(), model_versions=model_versions())
    except Exception:
        pass
    try:
        from core.model_inventory import build_inventory
        configured = None
        try:
            from core.ollama_client import get_ollama_manager
            configured = get_ollama_manager().get_model_info()
        except Exception:
            pass
        inv = build_inventory(configured_models=configured)   # Ollama tags are not queried here (unverified)
        out["detector_inventory"] = {"counts": inv["counts"], "verdict_capable": inv["verdict_capable"],
                                     "ollama_models_checked": inv["ollama_models_checked"]}
    except Exception:
        pass
    return out


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dataset_fingerprint(samples: List[Sample], results: List[SampleResult]) -> str:
    """Hash that identifies the evaluated dataset: sorted (file sha256, label, modality) triples.
    Independent of file locations and manifest order; changes when any file content or label changes."""
    h = hashlib.sha256()
    for sha, label, mod in sorted((r.file_sha256 or f"missing:{Path(r.path).name}", r.label, r.modality)
                                  for r in results):
        h.update(f"{sha}|{label}|{mod}\n".encode("utf-8"))
    return h.hexdigest()


def _summary(rows: List[SampleResult]) -> Dict[str, Any]:
    scored = [r for r in rows if r.p_fake is not None and r.prediction != ERROR]
    out: Dict[str, Any] = confusion([r.label for r in rows], [r.prediction for r in rows])
    sc = summarize([r.label for r in scored], [r.p_fake for r in scored],
                   [r.latency_ms for r in scored], [r.insufficient for r in scored],
                   [r.coverage for r in scored if r.coverage is not None])
    out.update({
        "n_scored": sc["n"],
        "auroc": sc["auc"],            # None when scores are missing or only one class is present
        "auc": sc["auc"], "eer": sc["eer"], "tpr_at_fpr_1pct": sc["tpr_at_fpr_1pct"],
        "tpr_at_fpr_0_1pct": sc["tpr_at_fpr_0_1pct"], "ece": sc["ece"],
        "accuracy_at_0_5": sc["accuracy_at_0_5"], "p95_latency_ms": sc["p95_latency_ms"],
        "inconclusive_rate": sc["inconclusive_rate"], "mean_coverage": sc["mean_coverage"],
    })
    return out


def evaluate(manifest: str, out: Optional[str] = None, api: Optional[str] = None, token: str = "",
             force: bool = False, limit: Optional[int] = None, detector: Any = None,
             md_out: Optional[str] = None) -> Dict[str, Any]:
    """Evaluate a labelled manifest with the real pipeline and write JSON (+ Markdown) reports.

    Nothing here invents a number: a metric that cannot be computed (no scores, one class only,
    no decided samples) is reported as null."""
    samples = read_manifest(manifest)
    if limit:
        samples = samples[:limit]
    started = time.time()
    results = (_run_api(samples, api, token, force) if api
               else asyncio.run(_run_inprocess(samples, force, detector)))
    for r in results:
        if Path(r.path).is_file():
            try:
                r.file_sha256 = _sha256_file(r.path)
                r.file_bytes = Path(r.path).stat().st_size
            except OSError:
                pass

    report: Dict[str, Any] = {
        "report_type": "TRUTHLENS_EVALUATION",
        "manifest": str(manifest),
        "manifest_sha256": hashlib.sha256(Path(manifest).read_bytes()).hexdigest(),
        "dataset_sha256": dataset_fingerprint(samples, results),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "mode": "api" if api else ("in-process (injected detector)" if detector is not None else "in-process"),
        "duration_s": round(time.time() - started, 2),
        **_versions(),
        "n_samples": len(results),
        "n_errors": sum(1 for r in results if r.prediction == ERROR),
        "overall": _summary(results),
        "by_modality": {mod: _summary([r for r in results if r.modality == mod])
                        for mod in sorted({r.modality for r in results})},
        "samples": [r.__dict__ for r in results],
        "caveats": [
            "표본 수(n_samples)가 작으면 지표의 신뢰구간이 매우 넓습니다. 표본 수와 함께 인용하십시오.",
            "accuracy_overall 은 판정 보류·오류를 오답으로 계산합니다. accuracy_decided 는 판정이 나온 표본만 계산합니다.",
            "이 보고서는 dataset_sha256 으로 식별되는 데이터셋에 대한 측정이며 다른 데이터로 일반화되지 않습니다.",
        ],
    }
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if md_out or out:
        md_path = Path(md_out) if md_out else Path(out).with_suffix(".md")
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(report), encoding="utf-8")
        report["markdown_path"] = str(md_path)
    _maybe_mlflow(report)
    return report


def _f(v: Any, pct: bool = False) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v * 100:.1f}%" if pct else f"{v:.4f}"
    return str(v)


def _metrics_table(title: str, m: Dict[str, Any]) -> List[str]:
    mx = m["matrix"]
    return [
        f"### {title} (n={m['n']}: fake {m['n_fake']}, real {m['n_real']})",
        "",
        "| 실제 → 예측 | FAKE | REAL | 판정 보류 | 오류 |",
        "|---|---:|---:|---:|---:|",
        f"| fake | {mx['fake']['FAKE']} | {mx['fake']['REAL']} | {mx['fake']['ABSTAIN']} | {mx['fake']['ERROR']} |",
        f"| real | {mx['real']['FAKE']} | {mx['real']['REAL']} | {mx['real']['ABSTAIN']} | {mx['real']['ERROR']} |",
        "",
        "| 지표 | 값 |",
        "|---|---:|",
        f"| 정확도 (전체, 보류·오류=오답) | {_f(m['accuracy_overall'], True)} |",
        f"| 정확도 (판정된 표본만, n={m['n_decided']}) | {_f(m['accuracy_decided'], True)} |",
        f"| Precision (FAKE) | {_f(m['precision'], True)} |",
        f"| Recall (FAKE, 전체 fake 기준) | {_f(m['recall'], True)} |",
        f"| Recall (판정된 fake 기준) | {_f(m['recall_decided'], True)} |",
        f"| F1 (FAKE) | {_f(m['f1'])} |",
        f"| AUROC (점수 있는 표본 n={m['n_scored']}) | {_f(m['auroc'])} |",
        f"| 판정 보류율 | {_f(m['abstention_rate'], True)} |",
        f"| 오류율 | {_f(m['error_rate'], True)} |",
        f"| p95 지연 (ms) | {_f(m['p95_latency_ms'])} |",
        "",
    ]


def render_markdown(report: Dict[str, Any]) -> str:
    lines = [
        "# TruthLens 평가 리포트",
        "",
        f"- 생성 시각: {report['generated_at']}  ·  실행 모드: {report['mode']}  ·  소요: {report.get('duration_s')}s",
        f"- 제품 버전: {report.get('product_version')}  ·  파이프라인 버전: {report.get('pipeline_version')}",
        f"- 표본 수: **{report['n_samples']}** (오류 {report['n_errors']})",
        f"- 매니페스트: `{report['manifest']}` (sha256 `{report['manifest_sha256'][:16]}…`)",
        f"- 데이터셋 해시(dataset_sha256): `{report['dataset_sha256']}`",
        f"- config_hash: `{str(report.get('config_hash'))[:16]}…`",
        "",
        "## 모델 버전",
        "",
    ]
    mv = report.get("model_versions") or {}
    lines += [f"- {k}: `{v}`" for k, v in mv.items()] or ["- (기록 없음)"]
    inv = report.get("detector_inventory")
    if inv:
        lines += ["", f"- 탐지기 상태: {inv['counts']} · 판정 가능 모듈 ID: {inv['verdict_capable']}"]
    lines += ["", "## 결과", ""]
    lines += _metrics_table("전체", report["overall"])
    for mod, m in report["by_modality"].items():
        lines += _metrics_table(f"모달리티: {mod}", m)
    lines += ["## 주의", ""] + [f"- {c}" for c in report["caveats"]] + ["", "## 표본별 결과", "",
              "| id | 라벨 | 모달리티 | 예측 | p_fake | 판정(v2) | 지연(ms) | 오류 |", "|---|---|---|---|---:|---|---:|---|"]
    for r in report["samples"]:
        lines.append(f"| {r['id']} | {'fake' if r['label'] == 1 else 'real'} | {r['modality']} | {r['prediction']} | "
                     f"{_f(r['p_fake'])} | {r['verdict_v2'] or r['verdict']} | {r['latency_ms']:.0f} | "
                     f"{(r['error'] or '').replace('|', '/')[:80]} |")
    lines.append("")
    return "\n".join(lines)


def _maybe_mlflow(report: Dict[str, Any]) -> None:
    if not os.getenv("MLFLOW_TRACKING_URI"):
        return
    try:
        import mlflow
        with mlflow.start_run(run_name=f"truthlens-eval {report['pipeline_version']}"):
            mlflow.log_params({"pipeline_version": report["pipeline_version"], "config_hash": report["config_hash"][:12],
                               "manifest_sha256": report["manifest_sha256"][:12],
                               "dataset_sha256": report["dataset_sha256"][:12]})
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
