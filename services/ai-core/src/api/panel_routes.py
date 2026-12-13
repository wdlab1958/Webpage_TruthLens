"""
api/panel_routes.py — 개별 탐지 패널 14종 API (/ai/detection/*) (2026-12-13)

  GET  /ai/detection/panels                 패널별 상태(모델 설치·모델 카드·판정 가능 여부)
  GET  /ai/detection/{panel}                최근 결과 목록 + 상태 (모델 미설치면 status=MODEL_NOT_INSTALLED, abstain=true)
  GET  /ai/detection/{panel}/{result_id}    결과 상세 (그래프·어텐션 등)
  POST /ai/detection/{panel}/analyze        파일 업로드 → 분석 (ANALYST)

인증·RBAC·릴리스 범위 게이트(detection_panels, 기본 501)는 server.py 미들웨어가 처리한다.
업로드 검증(크기·매직 바이트)은 server.py 가 configure() 로 넘겨준 함수를 그대로 쓴다.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

from detectors.panels import runner

router = APIRouter(prefix="/ai/detection", tags=["detection-panels"])
_cfg: Dict[str, Any] = {"upload_dir": Path("/tmp"), "max_size": 500 * 1024 * 1024, "validate": None}


def configure(upload_dir: Path, max_size: int, validate: Optional[Callable] = None) -> None:
    _cfg.update(upload_dir=Path(upload_dir), max_size=max_size, validate=validate)


def _user(request: Request) -> Optional[Dict[str, Any]]:
    p = getattr(request.state, "user", None)
    return p.as_dict() if p is not None else None


def _panel(panel: str) -> str:
    if panel not in runner.PANELS:
        raise HTTPException(404, f"unknown detection panel '{panel}'")
    return panel


@router.get("/panels")
async def panels():
    return {"panels": [runner.panel_status(p) for p in runner.PANELS],
            "note": "model 패널은 모델 카드가 판정을 허용할 때만 REAL/FAKE 를 낸다. signal 패널은 측정값만 낸다. "
                    "어느 패널도 종합 판정(VerdictV2)에 연결되어 있지 않다."}


@router.get("/{panel}")
async def list_results(panel: str, request: Request, limit: int = 50):
    return runner.list_results(_panel(panel), _user(request), limit=max(1, min(limit, 200)))


@router.get("/{panel}/{result_id}")
async def get_result(panel: str, result_id: str, request: Request):
    r = runner.get_result(_panel(panel), result_id, _user(request))
    if r is None:
        raise HTTPException(404, "result not found")
    return r


@router.post("/{panel}/analyze")
async def analyze(panel: str, request: Request, file: UploadFile = File(...)):
    _panel(panel)
    safe = Path(file.filename or "upload").name
    path = _cfg["upload_dir"] / f"panel_{uuid.uuid4().hex[:12]}_{safe}"
    content = await file.read()
    if len(content) > _cfg["max_size"]:
        raise HTTPException(413, f"File too large (max {_cfg['max_size'] // 1024 // 1024}MB)")
    path.write_bytes(content)
    try:
        if _cfg["validate"] is not None:
            _cfg["validate"](path, file.filename, file.content_type)
        try:
            return await run_in_threadpool(runner.analyze, panel, str(path), safe, _user(request))
        except ValueError as e:
            raise HTTPException(422, str(e))
        except RuntimeError as e:
            raise HTTPException(503, str(e))
    finally:
        path.unlink(missing_ok=True)
