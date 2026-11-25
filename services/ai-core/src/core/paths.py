"""
core/paths.py — 설치 루트 경로 단일 출처.

저장소 레이아웃(<root>/services/ai-core/src)과 컨테이너 레이아웃(/app/src) 모두에서 동작한다.
기존 코드는 `Path(__file__).resolve().parents[4]` 를 직접 써서 컨테이너(/app/src/api/server.py)에서
IndexError 로 import 가 실패했다 (2026-11-26 수정).

  TRUTHLENS_HOME   설치 루트를 명시 (logs/, config/, VERSION 의 기준 디렉터리)
"""
from __future__ import annotations

import os
from pathlib import Path


def src_root() -> Path:
    return Path(__file__).resolve().parents[1]


def repo_root() -> Path:
    env = os.getenv("TRUTHLENS_HOME", "").strip()
    if env:
        return Path(env)
    src = src_root()
    if src.parent.name == "ai-core" and src.parent.parent.name == "services":
        return src.parents[2]
    return src.parent


def logs_dir() -> Path:
    return repo_root() / "logs"
