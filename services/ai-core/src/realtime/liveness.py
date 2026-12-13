"""
realtime/liveness.py — 무작위 챌린지-응답 (Phase 6-3)

서버가 예측 불가능한 동작 순서(고개 좌/우 돌리기, 고개 들기, 입 벌리기, 미소)를 지시하고
FaceMesh 468 랜드마크 기하로 실제 수행 여부와 응답 시간을 검증한다.
녹화 영상 재생·정지 이미지 주입은 지시를 따를 수 없고, 실시간 얼굴 교체(Deep-Live-Cam 류)는
측면 회전에서 추적 손실·왜곡이 늘어나는 경향이 있어 단계별 얼굴 추적 손실률도 함께 기록한다.

좌표계: 원본(비미러) 카메라 프레임 기준. 피사체가 자기 왼쪽으로 고개를 돌리면 코끝이 화면 오른쪽(+x)으로 이동.
"""
from __future__ import annotations

import secrets
import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

# FaceMesh 인덱스
NOSE, EYE_R_OUT, EYE_L_OUT, LIP_UP, LIP_LO, MOUTH_R, MOUTH_L = 1, 33, 263, 13, 14, 61, 291

CHALLENGES: Dict[str, Dict[str, Any]] = {
    "turn_left":  {"ko": "고개를 왼쪽으로 돌리세요", "metric": "yaw",   "op": "gt", "delta": 0.18},
    "turn_right": {"ko": "고개를 오른쪽으로 돌리세요", "metric": "yaw",   "op": "lt", "delta": -0.18},
    "look_up":    {"ko": "고개를 위로 드세요",       "metric": "pitch", "op": "lt", "delta": -0.10},
    "open_mouth": {"ko": "입을 크게 벌리세요",       "metric": "mouth", "op": "gt", "delta": 0.22},
    "smile":      {"ko": "활짝 웃으세요",           "metric": "smile", "op": "gt", "delta": 0.10},
}
BASELINE_FRAMES = 5
STEP_TIMEOUT_S = 6.0


def face_geometry(landmarks: List[Dict[str, float]]) -> Optional[Dict[str, float]]:
    """정규화 랜드마크 → 눈 간 거리로 정규화한 yaw/pitch/입 벌림/입 너비 지표."""
    if not landmarks or len(landmarks) < 300:
        return None
    p = lambda i: np.array([landmarks[i]["x"], landmarks[i]["y"]], dtype=np.float64)  # noqa: E731
    er, el = p(EYE_R_OUT), p(EYE_L_OUT)
    eye_d = float(np.linalg.norm(el - er))
    if eye_d < 1e-4:
        return None
    mid = (er + el) / 2.0
    nose = p(NOSE)
    return {
        "yaw": float((nose[0] - mid[0]) / eye_d),
        "pitch": float((nose[1] - mid[1]) / eye_d),
        "mouth": float((p(LIP_LO)[1] - p(LIP_UP)[1]) / eye_d),
        "smile": float(np.linalg.norm(p(MOUTH_L) - p(MOUTH_R)) / eye_d),
    }


class ChallengeSession:
    def __init__(self, steps: int = 3):
        pool = list(CHALLENGES)
        rng = secrets.SystemRandom()
        rng.shuffle(pool)
        # 좌/우를 연속으로 두지 않아 '돌린 채 유지'로 두 단계를 통과하지 못하게 한다
        seq: List[str] = []
        for c in pool:
            if seq and {seq[-1], c} == {"turn_left", "turn_right"}:
                continue
            seq.append(c)
            if len(seq) == steps:
                break
        self.id = uuid.uuid4().hex[:12]
        self.created = time.time()
        self.sequence = seq
        self.baseline_samples: List[Dict[str, float]] = []
        self.baseline: Optional[Dict[str, float]] = None
        self.idx = 0
        self.step_started: Optional[float] = None
        self.results: List[Dict[str, Any]] = []
        self._frames = 0
        self._lost = 0
        self._peak: Optional[float] = None

    @property
    def done(self) -> bool:
        return self.idx >= len(self.sequence)

    def _finish_step(self, passed: bool, now: float) -> None:
        c = self.sequence[self.idx]
        self.results.append({
            "challenge": c, "instruction": CHALLENGES[c]["ko"], "passed": passed,
            "response_ms": int((now - self.step_started) * 1000) if passed and self.step_started else None,
            "peak_delta": None if self._peak is None else round(self._peak, 3),
            "required_delta": CHALLENGES[c]["delta"],
            "face_lost_ratio": round(self._lost / self._frames, 3) if self._frames else None,
        })
        self.idx += 1
        self.step_started = now if not self.done else None
        self._frames = self._lost = 0
        self._peak = None

    def feed(self, landmarks: Optional[List[Dict[str, float]]], now: Optional[float] = None) -> None:
        if self.done:
            return
        now = now or time.time()
        geo = face_geometry(landmarks) if landmarks else None
        if self.baseline is None:
            if geo:
                self.baseline_samples.append(geo)
            if len(self.baseline_samples) >= BASELINE_FRAMES:
                self.baseline = {k: float(np.median([s[k] for s in self.baseline_samples]))
                                 for k in self.baseline_samples[0]}
                self.step_started = now
            return
        c = CHALLENGES[self.sequence[self.idx]]
        self._frames += 1
        if geo is None:
            self._lost += 1
        else:
            base = self.baseline[c["metric"]]
            delta = geo[c["metric"]] - base
            if c["metric"] == "smile":
                delta = delta / base if base > 1e-6 else 0.0
            if self._peak is None or (delta > self._peak if c["op"] == "gt" else delta < self._peak):
                self._peak = delta
            if (c["op"] == "gt" and delta >= c["delta"]) or (c["op"] == "lt" and delta <= c["delta"]):
                self._finish_step(True, now)
                return
        if self.step_started and now - self.step_started > STEP_TIMEOUT_S:
            self._finish_step(False, now)

    def state(self) -> Dict[str, Any]:
        cur = None if self.done else self.sequence[self.idx]
        passed = sum(1 for r in self.results if r["passed"])
        return {
            "id": self.id,
            "phase": "baseline" if self.baseline is None else ("done" if self.done else "challenge"),
            "instruction": "정면을 보고 잠시 멈추세요" if self.baseline is None
            else (CHALLENGES[cur]["ko"] if cur else None),
            "current": cur, "step": min(self.idx + 1, len(self.sequence)), "total": len(self.sequence),
            "remaining_s": None if not self.step_started else
            max(0.0, round(STEP_TIMEOUT_S - (time.time() - self.step_started), 1)),
            "results": self.results,
            "verdict": None if not self.done else ("pass" if passed == len(self.sequence) else "fail"),
        }
