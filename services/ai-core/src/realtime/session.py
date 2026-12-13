"""
realtime/session.py — 실시간 세션: 프레임 처리 · 슬라이딩 윈도우 판정 · 지연 SLO · 경보 · 자가시험

프레임 1장 처리 순서
  1) (시험 모드) 뷰티 필터 적용 — 정답 라벨(ground truth)로만 기록, 탐지 로직에는 전달하지 않음
  2) IAD 신호 갱신 (주입공격)
  3) FaceMesh 랜드마크 → 챌린지-응답 검증
  4) 뷰티필터 의심 신호 (얼굴/배경 고주파 에너지 비, 피부 균일도) — 측정값
  5) 프레임 분류 모델(설치된 경우만) 점수 → 슬라이딩 윈도우 평균
자가시험: 필터 적용 여부(정답)와 '뷰티필터 의심' 신호의 혼동행렬을 세션별로 집계해 실측 탐지율을 보고한다.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

import cv2
import numpy as np
from loguru import logger

from realtime.iad import InjectionAttackDetector
from realtime.liveness import ChallengeSession

WINDOW = 16                       # 슬라이딩 윈도우 (점수가 있는 프레임 수)
TH_FAKE, TH_REAL = 0.65, 0.35     # 윈도우 평균 판정 임계 (모델 점수가 있을 때만 사용)
# 뷰티필터 판정은 '세션 기준선 대비 얼굴 질감 하락'만 사용한다 (2026-12-13 실측).
# 단일 프레임 절대값(얼굴/배경 질감비·피부 균일도)은 장면 의존성이 커서 원본/필터 분포가 겹침 → 참고값으로만 보고.
TH_TEX_DROP = 0.80                # 현재 얼굴/배경 질감비 ÷ 세션 기준선 ≤ → 스무딩 계열 필터 의심
BASELINE_N = 8                    # 기준선: 세션 시작 후 얼굴이 측정된 첫 N 프레임의 중앙값
LOG_DIR = Path(os.getenv("TRUTHLENS_REALTIME_LOG_DIR", "./logs/realtime_sessions"))

CHEEK_IDX = [234, 93, 132, 454, 323, 361, 50, 280, 205, 425]


def _face_box(landmarks: List[Dict[str, float]], w: int, h: int):
    xs = [p["x"] for p in landmarks]
    ys = [p["y"] for p in landmarks]
    x0, x1 = max(0, int(min(xs) * w)), min(w, int(max(xs) * w))
    y0, y1 = max(0, int(min(ys) * h)), min(h, int(max(ys) * h))
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None
    return x0, y0, x1, y1


def beauty_signals(frame: np.ndarray, landmarks: Optional[List[Dict[str, float]]]) -> Dict[str, Any]:
    """뷰티필터(스무딩·피부보정) 흔적 측정. 얼굴이 없으면 측정 불가."""
    if not landmarks:
        return {"status": "no_face", "suspected": None}
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    box = _face_box(landmarks, w, h)
    if box is None:
        return {"status": "no_face", "suspected": None}
    x0, y0, x1, y1 = box
    face_e = float(lap[y0:y1, x0:x1].mean())
    mask = np.ones_like(lap, dtype=bool)
    mask[y0:y1, x0:x1] = False
    bg_e = float(lap[mask].mean()) if mask.any() else 0.0
    ratio = face_e / bg_e if bg_e > 1e-6 else None
    cols = []
    for i in CHEEK_IDX:
        if i < len(landmarks):
            px, py = int(landmarks[i]["x"] * w), int(landmarks[i]["y"] * h)
            if 2 <= px < w - 2 and 2 <= py < h - 2:
                cols.append(frame[py - 2:py + 3, px - 2:px + 3].reshape(-1, 3).mean(axis=0))
    unif = float(max(0.0, min(1.0, 1.0 - np.std(cols) / 64.0))) if len(cols) >= 4 else None
    return {"status": "measured", "suspected": None,
            "face_texture_ratio": None if ratio is None else round(ratio, 3),
            "skin_uniformity": None if unif is None else round(unif, 3)}


class BeautyBaseline:
    """세션 기준선 대비 얼굴 질감 하락으로 '세션 도중 켜진' 스무딩 계열 필터를 탐지.
    한계: 세션 시작부터 필터가 켜져 있으면 기준선 자체가 필터 상태라 탐지 불가."""

    def __init__(self):
        self.samples: List[float] = []
        self.baseline: Optional[float] = None

    def assess(self, sig: Dict[str, Any]) -> Dict[str, Any]:
        r = sig.get("face_texture_ratio")
        if sig.get("status") != "measured" or r is None:
            return sig
        if self.baseline is None:
            self.samples.append(float(r))
            if len(self.samples) >= BASELINE_N:
                self.baseline = float(np.median(self.samples))
            return {**sig, "status": "baseline", "suspected": None,
                    "baseline_progress": f"{len(self.samples)}/{BASELINE_N}"}
        drop = float(r) / self.baseline if self.baseline > 1e-6 else None
        return {**sig, "suspected": drop is not None and drop <= TH_TEX_DROP,
                "texture_drop": None if drop is None else round(drop, 3), "baseline": round(self.baseline, 3),
                "threshold": TH_TEX_DROP,
                "basis": "세션 기준선 대비 얼굴/배경 질감비 하락 (세션 도중 켜진 스무딩·와핑 필터)"}


class RealtimeSession:
    def __init__(self, mode: str = "camera", client_meta: Optional[Dict[str, Any]] = None,
                 detection_model: str = "none"):
        self.id = str(uuid.uuid4())
        self.mode = mode
        self.started_at = datetime.now()
        self.active = True
        self.detection_model = detection_model
        self.client_meta = dict(client_meta or {})
        self.iad = InjectionAttackDetector()
        self.iad.set_client_meta(self.client_meta)
        self.challenge: Optional[ChallengeSession] = None
        self.challenge_history: List[Dict[str, Any]] = []
        self.frame_count = 0
        self.timeline: Deque[Dict[str, Any]] = deque(maxlen=200)
        self.alerts: Deque[Dict[str, Any]] = deque(maxlen=100)
        self._lat: Deque[float] = deque(maxlen=300)
        self._ts: Deque[float] = deque(maxlen=300)
        self._scores: Deque[float] = deque(maxlen=WINDOW)
        self._beauty_recent: Deque[bool] = deque(maxlen=15)
        self.selftest = {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "unmeasured": 0}
        self.beauty_baseline = BeautyBaseline()
        self._last_iad_status = "insufficient"
        self._lock = threading.Lock()
        self._mesh = None
        self.last_result: Optional[Dict[str, Any]] = None

    # ── 내부 ───────────────────────────────────────────────────────────
    def _landmarks(self, frame: np.ndarray):
        try:
            if self._mesh is None:
                from core.mediapipe_compat import create_face_mesh
                self._mesh = create_face_mesh(static_image_mode=False, max_num_faces=1,
                                              refine_landmarks=True, min_detection_confidence=0.5)
            res = self._mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if res.multi_face_landmarks:
                return [{"x": round(lm.x, 5), "y": round(lm.y, 5), "z": round(lm.z, 5)}
                        for lm in res.multi_face_landmarks[0].landmark]
        except Exception as e:  # pragma: no cover
            logger.warning(f"FaceMesh failed: {e}")
        return None

    def _alert(self, severity: str, kind: str, message: str) -> None:
        self.alerts.append({"id": uuid.uuid4().hex[:8], "timestamp": datetime.now().isoformat(),
                            "severity": severity, "kind": kind, "message": message})

    # ── 공개 API ───────────────────────────────────────────────────────
    def start_challenge(self, steps: int = 3) -> Dict[str, Any]:
        with self._lock:
            self.challenge = ChallengeSession(steps=steps)
            return self.challenge.state()

    def process_frame(self, frame: np.ndarray, *, filter_type: str = "none", filter_intensity: float = 0.5,
                      frame_intervals_ms: Optional[List[float]] = None, capture_ts: Optional[float] = None,
                      want_landmarks: bool = False) -> Dict[str, Any]:
        t0 = time.perf_counter()
        with self._lock:
            # 1) 시험용 변조 (정답 라벨)
            gt_filtered = False
            analysis = frame
            filtered_b64 = None
            if filter_type and filter_type != "none":
                try:
                    from detectors.beauty_filters import apply_beauty_filter
                    analysis, gt_filtered = apply_beauty_filter(frame, filter_type, float(filter_intensity))
                    if gt_filtered:
                        import base64
                        ok, buf = cv2.imencode(".jpg", analysis, [cv2.IMWRITE_JPEG_QUALITY, 80])
                        filtered_b64 = base64.b64encode(buf).decode() if ok else None
                except Exception as e:
                    logger.warning(f"beauty filter '{filter_type}' failed: {e}")
                    analysis = frame

            # 2) IAD — 카메라에서 들어온 원본 프레임 기준
            if frame_intervals_ms:
                self.iad.add_frame_intervals(frame_intervals_ms)
            if capture_ts is not None:
                self.iad.add_capture_timestamp(capture_ts)
            self.iad.feed_frame(frame)
            iad = self.iad.report()

            # 3) 랜드마크 · 챌린지
            lms = self._landmarks(analysis)
            ch_state = None
            if self.challenge is not None:
                self.challenge.feed(lms)
                ch_state = self.challenge.state()
                if self.challenge.done:
                    self.challenge_history.append(ch_state)
                    if ch_state["verdict"] == "fail":
                        self._alert("high", "liveness", "챌린지-응답 실패 — 지시 동작이 확인되지 않음")
                    self.challenge = None

            # 4) 뷰티필터 의심 신호 (탐지 로직은 gt_filtered 를 모른다)
            beauty = self.beauty_baseline.assess(beauty_signals(analysis, lms))
            if beauty["suspected"] is None:
                self.selftest["unmeasured"] += 1
            elif gt_filtered:
                self.selftest["tp" if beauty["suspected"] else "fn"] += 1
            else:
                self.selftest["fp" if beauty["suspected"] else "tn"] += 1
            if beauty["suspected"] is not None:
                self._beauty_recent.append(bool(beauty["suspected"]))

            # 5) 프레임 분류 모델 (설치된 경우만)
            from realtime.frame_model import score_frame
            model_out = score_frame(self.detection_model, analysis, lms)
            if model_out and model_out.get("score") is not None:
                self._scores.append(float(model_out["score"]))

            # 판정 · 지연 · 타임라인 · 경보
            if self._scores:
                wmean = float(np.mean(self._scores))
                verdict = "fake" if wmean >= TH_FAKE else ("real" if wmean <= TH_REAL else "uncertain")
            else:
                wmean, verdict = None, "no_model"
            if iad["status"] == "suspicious" and self._last_iad_status != "suspicious":
                self._alert("high", "injection", "주입공격 징후: " + ", ".join(iad["flagged"]))
            self._last_iad_status = iad["status"]
            if len(self._beauty_recent) == self._beauty_recent.maxlen and \
                    sum(self._beauty_recent) >= 0.6 * len(self._beauty_recent) and \
                    not any(a["kind"] == "beauty" for a in list(self.alerts)[-5:]):
                self._alert("medium", "beauty", "뷰티필터(스무딩·피부보정) 흔적이 지속 관측됨")

            now = time.time()
            self.frame_count += 1
            lat = (time.perf_counter() - t0) * 1000.0
            self._lat.append(lat)
            self._ts.append(now)
            point = {"timestamp": datetime.now().isoformat(), "score": None if wmean is None else round(wmean, 3),
                     "verdict": verdict, "iad": iad["status"], "beauty": beauty["suspected"],
                     "filter": filter_type if gt_filtered else None}
            self.timeline.append(point)
            result = {
                "session_id": self.id, "frame_count": self.frame_count, "latency_ms": round(lat, 1),
                "window": {"size": len(self._scores), "mean_score": None if wmean is None else round(wmean, 3),
                           "verdict": verdict},
                "frame_model": model_out,
                "iad": iad, "beauty": beauty, "challenge": ch_state,
                "filter_type": filter_type, "filter_applied": gt_filtered, "filtered_frame": filtered_b64,
                "num_faces": 1 if lms else 0,
            }
            if want_landmarks:
                result["landmarks"] = lms
            self.last_result = {k: v for k, v in result.items() if k not in ("filtered_frame", "landmarks")}
            return result

    def latency_stats(self) -> Dict[str, Any]:
        if not self._lat:
            return {"p50_ms": None, "p95_ms": None, "samples": 0}
        a = np.array(self._lat)
        return {"p50_ms": round(float(np.percentile(a, 50)), 1), "p95_ms": round(float(np.percentile(a, 95)), 1),
                "max_ms": round(float(a.max()), 1), "samples": int(a.size)}

    def fps(self) -> float:
        now = time.time()
        recent = [t for t in self._ts if t > now - 10]
        return round(len(recent) / 10.0, 1)

    def selftest_report(self) -> Dict[str, Any]:
        s = self.selftest
        pos, neg = s["tp"] + s["fn"], s["tn"] + s["fp"]
        return {**s,
                "tpr": round(s["tp"] / pos, 3) if pos else None,
                "fpr": round(s["fp"] / neg, 3) if neg else None,
                "note": "정답=시험용 필터 적용 여부, 예측='뷰티필터 의심' 신호. 프레임 단위 실측."}

    def status(self) -> Dict[str, Any]:
        uptime = int((datetime.now() - self.started_at).total_seconds())
        return {
            "connected": self.active, "stream_id": self.id, "mode": self.mode, "fps": self.fps(),
            "latency_ms": round(self._lat[-1], 1) if self._lat else 0, "latency": self.latency_stats(),
            "uptime_sec": uptime, "frame_count": self.frame_count, "detection_model": self.detection_model,
            "iad": self.iad.report(),
            "challenge": self.challenge.state() if self.challenge else
            (self.challenge_history[-1] if self.challenge_history else None),
            "beauty_selftest": self.selftest_report(),
        }

    def close(self) -> Dict[str, Any]:
        self.active = False
        summary = {
            "session_id": self.id, "mode": self.mode, "started_at": self.started_at.isoformat(),
            "ended_at": datetime.now().isoformat(), "frames": self.frame_count,
            "eval_label": self.client_meta.get("eval_label"),  # genuine | attack:<type> | None
            "device_label": self.client_meta.get("device_label"),
            "iad": self.iad.report(), "latency": self.latency_stats(),
            "challenges": self.challenge_history, "beauty_selftest": self.selftest_report(),
        }
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            with open(LOG_DIR / f"{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(summary, ensure_ascii=False) + "\n")
        except OSError as e:  # pragma: no cover
            logger.warning(f"realtime session log write failed: {e}")
        if self._mesh is not None:
            try:
                self._mesh.close()
            except Exception:
                pass
        return summary


class SessionManager:
    def __init__(self, max_sessions: int = 8):
        self._s: Dict[str, RealtimeSession] = {}
        self._latest: Optional[str] = None
        self._max = max_sessions
        self._lock = threading.Lock()

    def create(self, **kw) -> RealtimeSession:
        with self._lock:
            if len(self._s) >= self._max:  # 가장 오래된 세션 정리
                oldest = min(self._s.values(), key=lambda s: s.started_at)
                oldest.close()
                self._s.pop(oldest.id, None)
            s = RealtimeSession(**kw)
            self._s[s.id] = s
            self._latest = s.id
            return s

    def get(self, sid: Optional[str] = None) -> Optional[RealtimeSession]:
        with self._lock:
            if sid:
                return self._s.get(sid)
            return self._s.get(self._latest) if self._latest else None

    def close(self, sid: Optional[str] = None) -> Optional[Dict[str, Any]]:
        s = self.get(sid)
        if s is None:
            return None
        with self._lock:
            self._s.pop(s.id, None)
            if self._latest == s.id:
                self._latest = None
        return s.close()


sessions = SessionManager()
