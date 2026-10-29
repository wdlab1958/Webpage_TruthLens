"""
core/versioning.py — 파이프라인 버전·설정 해시 (Phase 1-3 결정론 캐시 키, 1-9 감사체인 확장)

캐시 키 = sha256(media_sha256 | PIPELINE_VERSION | model_versions | config_hash)
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Optional

PIPELINE_VERSION = "2.1.0-phase1"

# 융합 기본 가중치 (fusion_node 와 동일; 설정 해시에 포함)
FUSION_BASE_WEIGHTS: Dict[str, float] = {
    "visual": 0.25, "audio": 0.15, "biological": 0.30,
    "av_sync": 0.15, "few_shot": 0.10, "ocr_text": 0.05,
}
# 판정 임계값 (VerdictV2) — docs/VERDICT_SEMANTICS.md 와 동일
VERDICT_THRESHOLDS: Dict[str, float] = {
    "manipulated": 0.85, "likely_manipulated": 0.62,
    "likely_authentic": 0.38, "authentic": 0.15,
    "min_coverage": 0.40,
}
PROB_CLIP = (0.01, 0.99)


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _models_yaml_bytes() -> bytes:
    cand = [
        Path(__file__).resolve().parents[2] / "config" / "ollama_models.yaml",
        Path(__file__).resolve().parents[1] / "config" / "ollama_models.yaml",
    ]
    for c in cand:
        if c.exists():
            return c.read_bytes()
    return b""


def config_hash(extra: Optional[Dict] = None) -> str:
    """Hash of everything that influences a verdict besides the media itself."""
    payload = {
        "pipeline_version": PIPELINE_VERSION,
        "fusion_base_weights": FUSION_BASE_WEIGHTS,
        "verdict_thresholds": VERDICT_THRESHOLDS,
        "prob_clip": PROB_CLIP,
        "vlm_frames": os.getenv("TRUTHLENS_VLM_FRAMES", "5"),
        "min_frames": os.getenv("TRUTHLENS_MIN_SAMPLED_FRAMES", "32"),
        "llm_decides": os.getenv("TRUTHLENS_LLM_DECIDES", "0"),
        "models_yaml_sha": hashlib.sha256(_models_yaml_bytes()).hexdigest(),
        "extra": extra or {},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def model_versions() -> Dict[str, str]:
    """Best-effort snapshot of configured model names (LLM/VLM slots)."""
    try:
        from core.ollama_client import get_ollama_manager
        info = get_ollama_manager().get_model_info()
        out: Dict[str, str] = {}
        for grp in ("llm", "vlm"):
            for k, v in (info.get(grp) or {}).items():
                if v:
                    out[f"{grp}_{k}"] = str(v)
        out["inference_engine"] = str(info.get("inference_engine", ""))
        return out
    except Exception:
        return {}


def model_generation() -> int:
    """Reload generation of the shared model manager (bumped by reload_models()).

    F1 (formal/result-cache-model-swap): compared before/after a detection run so that a
    model swap landing between two awaits is detected even if the swap is A→B→A.
    """
    try:
        from core.ollama_client import get_ollama_manager
        return int(getattr(get_ollama_manager(), "reload_generation", 0))
    except Exception:
        return 0


def result_cache_key(media_sha256: str, mv: Optional[Dict[str, str]] = None,
                     cfg: Optional[str] = None) -> str:
    mv = mv if mv is not None else model_versions()
    cfg = cfg or config_hash()
    raw = "|".join([media_sha256, PIPELINE_VERSION, json.dumps(mv, sort_keys=True), cfg])
    return hashlib.sha256(raw.encode()).hexdigest()
