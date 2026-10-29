"""
core/result_cache.py — Phase 1-3 결정론 캐시

동일 (media_sha256, pipeline_version, model_versions, config_hash) 입력은 저장된 결과를
비트 단위로 동일하게 반환한다. 저장소: 메모리 + logs/result_cache/*.json (+ Redis 가 있으면 병행).

환경변수:
  TRUTHLENS_RESULT_CACHE=0  → 비활성
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from loguru import logger

_ENABLED = os.getenv("TRUTHLENS_RESULT_CACHE", "1") not in ("0", "false", "False")
_LOCK = threading.Lock()
_MEM: Dict[str, Dict[str, Any]] = {}


def _cache_dir() -> Path:
    d = Path(os.getenv("TRUTHLENS_RESULT_CACHE_DIR",
                       str(Path(__file__).resolve().parents[4] / "logs" / "result_cache")))
    d.mkdir(parents=True, exist_ok=True)
    return d


def enabled() -> bool:
    return _ENABLED


def get(key: str) -> Optional[Dict[str, Any]]:
    if not _ENABLED:
        return None
    with _LOCK:
        if key in _MEM:
            return json.loads(json.dumps(_MEM[key]))  # deep copy
    f = _cache_dir() / f"{key}.json"
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            with _LOCK:
                _MEM[key] = data
            return json.loads(json.dumps(data))
        except Exception as e:
            logger.warning(f"Result cache read failed ({key[:12]}): {e}")
    return None


def put(key: str, result: Dict[str, Any]) -> None:
    if not _ENABLED:
        return
    try:
        payload = json.loads(json.dumps(result, default=str))
    except Exception as e:
        logger.warning(f"Result not cacheable: {e}")
        return
    with _LOCK:
        _MEM[key] = payload
    try:
        f = _cache_dir() / f"{key}.json"
        f.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    except Exception as e:
        logger.warning(f"Result cache write failed ({key[:12]}): {e}")


def clear() -> int:
    n = 0
    with _LOCK:
        n += len(_MEM)
        _MEM.clear()
    for f in _cache_dir().glob("*.json"):
        try:
            f.unlink()
            n += 1
        except Exception:
            pass
    return n


def stats() -> Dict[str, Any]:
    return {"enabled": _ENABLED, "memory_entries": len(_MEM),
            "disk_entries": len(list(_cache_dir().glob("*.json")))}
