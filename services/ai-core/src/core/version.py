"""
core/version.py — 제품 버전 단일 출처.

저장소 루트의 `VERSION` 파일이 유일한 원본이다 (TRUTHLENS_VERSION_FILE 로 경로 지정 가능 — 컨테이너 등).
FastAPI 앱 버전, /health, 보고서, 평가 리포트가 모두 이 값을 쓴다.
PIPELINE_VERSION(core/versioning.py)은 판정 파이프라인의 의미 버전으로, 결정론 캐시 키에 들어가는 별개의 값이다.
"""
from __future__ import annotations

import os
from pathlib import Path

_FALLBACK = "0.0.0+unknown"


def _read() -> str:
    cands = []
    if os.getenv("TRUTHLENS_VERSION_FILE"):
        cands.append(Path(os.environ["TRUTHLENS_VERSION_FILE"]))
    from core.paths import repo_root, src_root
    cands += [repo_root() / "VERSION", src_root().parent / "VERSION"]
    for c in cands:
        try:
            v = c.read_text(encoding="utf-8").strip()
            if v:
                return v
        except OSError:
            continue
    return _FALLBACK


__version__ = _read()
PRODUCT_NAME = "TruthLens"
