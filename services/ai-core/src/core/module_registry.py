"""
core/module_registry.py — Phase 0-4 / 0-5

* 40개 탐지 모듈 레지스트리: 파일 경로, 파이프라인 노드, implemented 플래그
* 기동 시 모듈 로드 self-test (import 실패 = 해당 모듈 명시적 비활성; TRUTHLENS_STRICT_MODULES=1 이면 기동 거부)
* 모델 미설치 패널: 실제 추론 출력이 없는 /ai/detection/* 패널은 **항상** 명시적 판정 보류
  ("모델 미설치 — 판정 불가", status=MODEL_NOT_INSTALLED, results=[])만 반환한다 (2026-11-26).
  과거의 해시 기반 합성(DEMO) 수치와 TRUTHLENS_DEMO_PANELS=badge 모드는 제거되었다 — 어떤 설정으로도
  합성 점수는 생성되지 않는다. TRUTHLENS_DEMO_PANELS=off 는 호환용으로 남아 501 을 반환한다.
"""
from __future__ import annotations

import functools
import importlib
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from loguru import logger

SRC_ROOT = Path(__file__).resolve().parents[1]

# (id, name, domain, relative file, pipeline node, wired_into_verdict)
# wired_into_verdict=True  → 결과가 실제 fusion/verdict 경로에 들어간다 (실추론)
# wired_into_verdict=False → 코드는 존재하지만 판정 경로에 연결되지 않았거나 대시보드 패널이 합성값을 표시한다
MODULES: List[Dict[str, Any]] = [
    {"id": 1,  "name": "ViT Detector",             "domain": "visual",     "file": "detectors/vit_detector.py",                       "node": "parallel_analysis", "wired": False},
    {"id": 2,  "name": "DIRE Detector",            "domain": "visual",     "file": "detectors/dire_detector.py",                      "node": "parallel_analysis", "wired": False},
    {"id": 3,  "name": "Diffusion Detector",       "domain": "visual",     "file": "detectors/diffusion_fake_detector.py",            "node": "parallel_analysis", "wired": False},
    {"id": 4,  "name": "DM Orchestrator",          "domain": "visual",     "file": "detectors/dm_detection_orchestrator.py",          "node": "parallel_analysis", "wired": False},
    {"id": 5,  "name": "SeDID Detector",           "domain": "visual",     "file": "detectors/sedid_detector.py",                     "node": "parallel_analysis", "wired": False},
    {"id": 6,  "name": "Blending Detector",        "domain": "visual",     "file": "detectors/blending_boundary_detector.py",         "node": "parallel_analysis", "wired": False},
    {"id": 7,  "name": "Frequency Analyzer",       "domain": "visual",     "file": "detectors/frequency_analyzer.py",                 "node": "parallel_analysis", "wired": False},
    {"id": 8,  "name": "Gaze Analyzer",            "domain": "visual",     "file": "detectors/gaze_analyzer.py",                      "node": "parallel_analysis", "wired": False},
    {"id": 9,  "name": "VLM Analyzer",             "domain": "visual",     "file": "detectors/visual/vlm_analyzer.py",                "node": "parallel_analysis", "wired": True},
    {"id": 10, "name": "Ensemble Model",           "domain": "visual",     "file": "detectors/visual/ensemble_models.py",             "node": "parallel_analysis", "wired": False},
    {"id": 11, "name": "Ensemble Optimizer",       "domain": "visual",     "file": "detectors/visual/ensemble_optimizer.py",          "node": "parallel_analysis", "wired": False},
    {"id": 12, "name": "Few-Shot Learner",         "domain": "visual",     "file": "detectors/visual/few_shot_learner.py",            "node": "few_shot",          "wired": True},
    {"id": 13, "name": "Beauty Filter Detector",   "domain": "visual",     "file": "detectors/beauty_filters.py",                     "node": "parallel_analysis", "wired": False},
    {"id": 14, "name": "3-Class Classifier",       "domain": "visual",     "file": "detectors/three_class_classifier.py",             "node": "parallel_analysis", "wired": False},
    {"id": 15, "name": "Audio SSL Detector",       "domain": "audio",      "file": "detectors/audio_ssl_detector.py",                 "node": "parallel_analysis", "wired": False},
    {"id": 16, "name": "Audio E2E Detector",       "domain": "audio",      "file": "detectors/audio_e2e_detector.py",                 "node": "parallel_analysis", "wired": False},
    {"id": 17, "name": "Vocoder Fingerprint",      "domain": "audio",      "file": "detectors/vocoder_fingerprint_detector.py",       "node": "parallel_analysis", "wired": False},
    {"id": 18, "name": "A/V Sync Analyzer",        "domain": "av_sync",    "file": "detectors/audio/av_sync_analyzer.py",             "node": "parallel_analysis", "wired": True},
    {"id": 19, "name": "Environment Consistency",  "domain": "audio",      "file": "detectors/environment_consistency_analyzer.py",   "node": "parallel_analysis", "wired": False},
    {"id": 20, "name": "rPPG Analyzer",            "domain": "biological", "file": "detectors/biological/rppg_analyzer.py",           "node": "parallel_analysis", "wired": True},
    {"id": 21, "name": "Blink Analyzer",           "domain": "biological", "file": "detectors/biological/blink_analyzer.py",          "node": "parallel_analysis", "wired": True},
    {"id": 22, "name": "Bio Signal Detector",      "domain": "biological", "file": "detectors/biological/biological_signal_detector.py", "node": "parallel_analysis", "wired": True},
    {"id": 23, "name": "Temporal Advanced",        "domain": "temporal",   "file": "detectors/temporal_advanced_detector.py",         "node": "parallel_analysis", "wired": False},
    {"id": 24, "name": "Optical Flow Analyzer",    "domain": "temporal",   "file": "detectors/optical_flow_analyzer.py",              "node": "parallel_analysis", "wired": False},
    {"id": 25, "name": "Head Pose Dynamics",       "domain": "temporal",   "file": "detectors/head_pose_dynamics.py",                 "node": "parallel_analysis", "wired": False},
    {"id": 26, "name": "Lip Forensics",            "domain": "temporal",   "file": "detectors/lip_forensics_detector.py",             "node": "parallel_analysis", "wired": False},
    {"id": 27, "name": "Micro Expression",         "domain": "temporal",   "file": "detectors/micro_expression_analyzer.py",          "node": "parallel_analysis", "wired": False},
    {"id": 28, "name": "Cross-Modal Verifier",     "domain": "temporal",   "file": "detectors/temporal/cross_modal_verifier.py",      "node": "cross_modal",       "wired": True},
    {"id": 29, "name": "Forensic Tracker",         "domain": "temporal",   "file": "detectors/temporal/forensic_tracker.py",          "node": "forensic_tracking", "wired": True},
    {"id": 30, "name": "Stream Detector",          "domain": "temporal",   "file": "detectors/temporal/stream_detector.py",           "node": "parallel_analysis", "wired": False},
    {"id": 31, "name": "Stream Enhanced",          "domain": "temporal",   "file": "detectors/temporal/stream_enhanced.py",           "node": "parallel_analysis", "wired": False},
    {"id": 32, "name": "OCR Analyzer",             "domain": "text",       "file": "detectors/text/ocr_analyzer.py",                  "node": "ocr_text_forensics", "wired": True},
    {"id": 33, "name": "Text Forensics",           "domain": "text",       "file": "detectors/text/text_forensics.py",                "node": "ocr_text_forensics", "wired": True},
    {"id": 34, "name": "C2PA Analyzer",            "domain": "metadata",   "file": "detectors/c2pa_analyzer.py",                      "node": "c2pa_analysis",     "wired": True},
    {"id": 35, "name": "SynthID Detector",         "domain": "metadata",   "file": "detectors/synthid_detector.py",                   "node": "synthid_detection", "wired": True},
    {"id": 36, "name": "Content Fingerprint",      "domain": "metadata",   "file": "detectors/content_fingerprint.py",                "node": "parallel_analysis", "wired": False},
    {"id": 37, "name": "Realtime Pipeline",        "domain": "infra",      "file": "detectors/realtime_pipeline.py",                  "node": "parallel_analysis", "wired": False},
    {"id": 38, "name": "Lightweight Chain",        "domain": "infra",      "file": "detectors/realtime_pipeline.py",                  "node": "parallel_analysis", "wired": False},
    {"id": 39, "name": "Streaming Detector",       "domain": "infra",      "file": "detectors/temporal/streaming_detector.py",        "node": "parallel_analysis", "wired": False},
    {"id": 40, "name": "T-GD Enhanced Detector",   "domain": "tgd",        "file": "detectors/tgd_enhanced_detector.py",              "node": "tgd_analysis",      "wired": True},
]

# 대시보드 패널 → 필요한 탐지 모듈. 이 패널들은 실제 모델 추론과 연결되어 있지 않으므로
# 판정 보류(abstain) 응답만 반환한다. (이름 DEMO_PANELS 는 /health/modules 호환을 위해 유지)
DEMO_PANELS: Dict[str, Dict[str, Any]] = {
    "/ai/detection/dm":                 {"module_ids": [2, 3, 5, 4], "page": "/dm-detection"},
    "/ai/detection/vit-analysis":       {"module_ids": [1],          "page": "/vit-analysis"},
    "/ai/detection/blending-analysis":  {"module_ids": [6],          "page": "/blending-analysis"},
    "/ai/detection/frequency-analysis": {"module_ids": [7],          "page": "/frequency-analysis"},
    "/ai/detection/foundation-models":  {"module_ids": [12],         "page": "/foundation-models"},
    "/ai/detection/temporal-analysis":  {"module_ids": [23, 24],     "page": "/temporal-analysis"},
    "/ai/detection/lip-forensics":      {"module_ids": [26],         "page": "/lip-forensics"},
    "/ai/detection/micro-expression":   {"module_ids": [27],         "page": "/micro-expression"},
    "/ai/detection/gaze-analysis":      {"module_ids": [8],          "page": "/gaze-analysis"},
    "/ai/detection/head-pose":          {"module_ids": [25],         "page": "/head-pose"},
    "/ai/detection/audio-ssl":          {"module_ids": [15],         "page": "/audio-ssl"},
    "/ai/detection/audio-forensics":    {"module_ids": [16, 19],     "page": "/audio-forensics"},
    "/ai/detection/vocoder-id":         {"module_ids": [17],         "page": "/vocoder-id"},
    "/ai/detection/three-class":        {"module_ids": [14],         "page": "/three-class"},
}

_SELF_TEST: Optional[Dict[str, Any]] = None


def _module_path(rel_file: str) -> str:
    return rel_file[:-3].replace("/", ".") if rel_file.endswith(".py") else rel_file.replace("/", ".")


def run_self_test(force: bool = False) -> Dict[str, Any]:
    """Import every registered module. Cached after first run."""
    global _SELF_TEST
    if _SELF_TEST is not None and not force:
        return _SELF_TEST
    results = []
    t_all = time.time()
    for m in MODULES:
        entry = dict(m)
        path = SRC_ROOT / m["file"]
        entry["exists"] = path.exists()
        entry["import_path"] = _module_path(m["file"])
        t0 = time.time()
        if not path.exists():
            entry.update(loaded=False, implemented=False, error="file missing")
        else:
            try:
                importlib.import_module(entry["import_path"])
                entry.update(loaded=True, error=None)
            except Exception as e:  # noqa: BLE001
                entry.update(loaded=False, error=f"{type(e).__name__}: {str(e)[:200]}")
            entry["implemented"] = bool(entry["loaded"] and m["wired"])
        entry["load_ms"] = round((time.time() - t0) * 1000, 1)
        entry["data_source"] = "pipeline" if entry["implemented"] else "demo_or_unwired"
        results.append(entry)
    loaded = sum(1 for r in results if r["loaded"])
    implemented = sum(1 for r in results if r["implemented"])
    failed = [r for r in results if not r["loaded"]]
    _SELF_TEST = {
        "total": len(results),
        "loaded": loaded,
        "load_failed": len(failed),
        "implemented_in_verdict_path": implemented,
        "demo_panels": sorted(DEMO_PANELS.keys()),
        "demo_panel_mode": demo_panel_mode(),
        "strict": strict_modules(),
        "elapsed_ms": round((time.time() - t_all) * 1000, 1),
        "modules": results,
    }
    if failed:
        logger.warning(f"Module self-test: {len(failed)}/{len(results)} modules failed to load: "
                       + ", ".join(f"#{r['id']} {r['name']} ({r['error']})" for r in failed))
    else:
        logger.info(f"Module self-test: all {len(results)} modules loaded "
                    f"({implemented} wired into verdict path)")
    return _SELF_TEST


def strict_modules() -> bool:
    return os.getenv("TRUTHLENS_STRICT_MODULES", "0") in ("1", "true", "True")


def demo_panel_mode() -> str:
    """'abstain' (default, 200 + explicit abstention) or 'off' (501). There is no synthetic mode."""
    mode = os.getenv("TRUTHLENS_DEMO_PANELS", "abstain").lower()
    if mode == "badge":
        logger.warning("TRUTHLENS_DEMO_PANELS=badge is no longer supported (synthetic demo scores were "
                       "removed 2026-11-26); panels return the explicit abstention instead.")
    return "off" if mode == "off" else "abstain"


def unavailable_panel_response(path: str, **extra: Any) -> Dict[str, Any]:
    """Explicit abstention body for a panel whose detector model is not installed / not wired."""
    from core import model_inventory as inv
    meta = DEMO_PANELS.get(path, {})
    try:
        inventory = inv.build_inventory(self_test=_SELF_TEST)
    except Exception as e:  # noqa: BLE001 - the abstention must be returned even if the inventory fails
        logger.warning(f"model inventory unavailable: {e}")
        inventory = None
    return inv.abstain_payload(path, meta.get("module_ids", []), inventory, **extra)


def demo_flags(path: str) -> Dict[str, Any]:
    """Deprecated name kept for imports: flags of an unavailable panel (never demo/synthetic)."""
    body = unavailable_panel_response(path)
    return {k: body[k] for k in ("status", "abstain", "message", "implemented", "demo", "data_source", "module_ids")}


def demo_panel(path: str) -> Callable:
    """Decorator for `/ai/detection/*` endpoints that have no real model inference behind them.

    The wrapped function is NEVER called: the endpoint always answers with the explicit abstention
    ("모델 미설치 — 판정 불가"). Path/query parameters of the endpoint are echoed (e.g. job_id) so
    clients can correlate, but no score of any kind is produced.
    """
    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            if demo_panel_mode() == "off":
                from fastapi import HTTPException
                raise HTTPException(status_code=501, detail=unavailable_panel_response(path))
            echo = {k: v for k, v in kwargs.items() if isinstance(v, (str, int)) and k in ("job_id",)}
            return unavailable_panel_response(path, **echo)
        return wrapper
    return deco


unavailable_panel = demo_panel
