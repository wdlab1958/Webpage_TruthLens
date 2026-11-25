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
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from loguru import logger

from core.paths import repo_root as _repo_root

_ENABLED = os.getenv("TRUTHLENS_RESULT_CACHE", "1") not in ("0", "false", "False")
_LOCK = threading.Lock()
_MEM: Dict[str, Dict[str, Any]] = {}


def _cache_dir() -> Path:
    d = Path(os.getenv("TRUTHLENS_RESULT_CACHE_DIR",
                       str(_repo_root() / "logs" / "result_cache")))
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
    tmp = None
    try:
        # F4 (formal/findings.json, fixed 2026-11-26): write-to-temp + fsync + os.replace so a
        # concurrent reader (or a crash mid-write) sees either the previous complete file or the
        # new complete file — never a truncated one. The temp name does not match "*.json".
        f = _cache_dir() / f"{key}.json"
        tmp = f.with_name(f".{key}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, f)
    except Exception as e:
        logger.warning(f"Result cache write failed ({key[:12]}): {e}")
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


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
    for f in _cache_dir().glob(".*.tmp"):  # leftovers of an interrupted put()
        try:
            f.unlink()
        except Exception:
            pass
    return n


def purge(older_than_ts: Optional[float] = None, input_sha256: Optional[str] = None) -> int:
    """Retention/deletion support: remove cache entries older than a timestamp (file mtime) and/or
    belonging to one media (input_sha256). Returns the number of disk entries removed."""
    removed = 0
    doomed_keys = set()
    for f in _cache_dir().glob("*.json"):
        try:
            hit = False
            if older_than_ts is not None and f.stat().st_mtime < older_than_ts:
                hit = True
            if not hit and input_sha256:
                try:
                    hit = json.loads(f.read_text(encoding="utf-8")).get("input_sha256") == input_sha256
                except Exception:
                    hit = False
            if hit:
                f.unlink()
                doomed_keys.add(f.stem)
                removed += 1
        except OSError:
            continue
    with _LOCK:
        for k in list(_MEM):
            if k in doomed_keys or (input_sha256 and _MEM[k].get("input_sha256") == input_sha256):
                _MEM.pop(k, None)
        if older_than_ts is not None:
            # memory entries without a surviving disk file are dropped too
            alive = {f.stem for f in _cache_dir().glob("*.json")}
            for k in list(_MEM):
                if k not in alive:
                    _MEM.pop(k, None)
    return removed


def stats() -> Dict[str, Any]:
    return {"enabled": _ENABLED, "memory_entries": len(_MEM),
            "disk_entries": len(list(_cache_dir().glob("*.json")))}
