"""
api/realtime_routes.py — 실시간 모니터 API (/ai/realtime/*)

HTTP 프레임 업로드(폴백)와 WebRTC 두 경로가 같은 RealtimeSession 을 사용한다.
인증·RBAC·릴리스 범위 게이트는 server.py 미들웨어가 처리한다.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from realtime import frame_model, webrtc
from realtime.session import beauty_signals, sessions

router = APIRouter(prefix="/ai/realtime", tags=["realtime"])
_state: Dict[str, Any] = {"detection_model": "none"}
EVAL_REPORT = Path("./logs/realtime_eval/latest.json")


def _require(sid: Optional[str] = None):
    s = sessions.get(sid)
    if s is None or not s.active:
        raise HTTPException(400, "Realtime session not active")
    return s


def _decode(content: bytes) -> np.ndarray:
    frame = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "Invalid image frame")
    return frame


@router.get("/capabilities")
async def capabilities():
    return {"webrtc": webrtc.available(), "ice": "host-candidates-only (no external STUN)",
            "http_fallback": True, "frame_models": len(frame_model.list_models()) - 1,
            "secure_context_required": "카메라는 HTTPS 또는 localhost 에서만 브라우저가 허용"}


@router.get("/models")
async def models():
    return {"models": frame_model.list_models(), "current_model": _state["detection_model"]}


@router.post("/select-model")
async def select_model(config: Optional[dict] = None):
    model_id = (config or {}).get("model_id", "none")
    if model_id not in {m["id"] for m in frame_model.list_models()}:
        raise HTTPException(404, f"model '{model_id}' not installed")
    _state["detection_model"] = model_id
    s = sessions.get()
    if s is not None:
        s.detection_model = model_id
    return {"status": "changed", "model_id": model_id}


@router.post("/start")
async def start(config: Optional[dict] = None):
    config = config or {}
    s = sessions.create(mode=config.get("mode", "camera"), client_meta=config.get("client_meta"),
                        detection_model=config.get("detection_model", _state["detection_model"]))
    return {"status": "started", "session_id": s.id, "detection_model": s.detection_model}


@router.post("/stop")
async def stop(config: Optional[dict] = None):
    sid = (config or {}).get("session_id")
    s = sessions.get(sid)
    if s is not None:
        await webrtc.close_session_pc(s)
    summary = sessions.close(sid)
    return {"status": "stopped", "session_id": summary["session_id"] if summary else None, "summary": summary}


@router.get("/status")
async def status(session_id: Optional[str] = None):
    s = sessions.get(session_id)
    if s is None:
        return {"status": {"connected": False, "stream_id": None, "fps": 0, "latency_ms": 0, "uptime_sec": 0,
                           "detection_model": _state["detection_model"]}, "timeline": [], "alerts": []}
    return {"status": s.status(), "timeline": list(s.timeline)[-60:], "alerts": list(s.alerts)[-20:]}


@router.post("/analyze-frame")
async def analyze_frame(file: UploadFile = File(...), filter_type: str = Form("none"),
                        filter_intensity: float = Form(0.5), session_id: Optional[str] = Form(None),
                        frame_intervals: Optional[str] = Form(None), want_landmarks: bool = Form(False)):
    s = _require(session_id)
    frame = _decode(await file.read())
    intervals = None
    if frame_intervals:
        try:
            intervals = [float(x) for x in json.loads(frame_intervals)][:240]
        except (ValueError, TypeError):
            intervals = None
    res = await run_in_threadpool(s.process_frame, frame, filter_type=filter_type,
                                  filter_intensity=float(filter_intensity), frame_intervals_ms=intervals,
                                  want_landmarks=want_landmarks)
    # 하위호환 필드
    res.update({"score": res["window"]["mean_score"], "label": res["window"]["verdict"],
                "metrics": {"has_face": res["num_faces"] > 0, "num_faces": res["num_faces"]}})
    return res


@router.post("/landmarks")
async def landmarks(file: UploadFile = File(...)):
    """오버레이용 무상태 468 FaceMesh + 뷰티필터 신호 (세션 불필요)."""
    frame = _decode(await file.read())

    def _run():
        from core.mediapipe_compat import create_face_mesh
        mesh = create_face_mesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True,
                                min_detection_confidence=0.5)
        try:
            r = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        finally:
            try:
                mesh.close()
            except Exception:
                pass
        lms = None
        if r.multi_face_landmarks:
            lms = [{"x": round(p.x, 5), "y": round(p.y, 5), "z": round(p.z, 5)}
                   for p in r.multi_face_landmarks[0].landmark]
        return lms

    lms = await run_in_threadpool(_run)
    return {"landmarks": lms, "num_faces": 1 if lms else 0, "filter_artifacts": beauty_signals(frame, lms)}


@router.post("/challenge")
async def challenge(config: Optional[dict] = None):
    config = config or {}
    s = _require(config.get("session_id"))
    return {"challenge": s.start_challenge(int(config.get("steps", 3)))}


@router.get("/timeline")
async def timeline(session_id: Optional[str] = None):
    s = sessions.get(session_id)
    return {"timeline": list(s.timeline)[-60:] if s else []}


@router.get("/alerts")
async def alerts(session_id: Optional[str] = None):
    s = sessions.get(session_id)
    return {"alerts": list(s.alerts)[-50:] if s else []}


@router.post("/webrtc/offer")
async def webrtc_offer(body: dict):
    if not webrtc.available():
        raise HTTPException(501, "aiortc not installed — HTTP 프레임 업로드 경로를 사용하세요")
    s = _require(body.get("session_id"))
    if not body.get("sdp") or body.get("type") != "offer":
        raise HTTPException(400, "sdp offer required")
    ans = await webrtc.handle_offer(s, body["sdp"], "offer", target_fps=float(body.get("target_fps", 5)),
                                    options=body.get("options"))
    return ans


@router.get("/eval/report")
async def eval_report():
    if not EVAL_REPORT.exists():
        return {"available": False, "message": "IAD 평가 리포트 없음 — `python -m realtime.eval_iad` 로 생성"}
    return {"available": True, "report": json.loads(EVAL_REPORT.read_text(encoding="utf-8"))}
