"""
realtime/iad.py — 주입공격탐지(Injection Attack Detection)

카메라 대신 가상카메라·영상 재생·정지 이미지 등을 주입하는 공격의 신호를 측정한다.
각 신호는 {value, threshold, flagged, basis} 로 보고하며, 근거 없는 확률값은 만들지 않는다.

신호
  virtual_device     장치 라벨이 알려진 가상카메라/캡처 드라이버와 일치 (클라이언트 메타데이터)
  timing_regularity  카메라 프레임 간격 변동계수(CV). 물리 센서는 미세 지터가 있음 — CV≈0 은 합성 타이밍
  duplicate_frames   연속 프레임이 사실상 동일한 비율 (정지 이미지·프레임 복제 주입)
  loop_replay        과거(비인접) 프레임과 사실상 동일한 프레임 재등장 (반복 재생 영상)
  sensor_noise       평탄 영역 노이즈 잔차 표준편차. 0 에 가까우면 렌더링/무잡음 합성 의심
  residual_corr      연속 프레임 노이즈 잔차 상관. ≈1 이면 같은 잔차 반복(정지 이미지 주입)

임계값은 보수적(명백한 경우만 flagged)이며 근거를 basis 에 적는다. 정확도는 eval_iad.py 로 측정한다.
"""
from __future__ import annotations

import re
from collections import deque
from typing import Any, Deque, Dict, List, Optional

import cv2
import numpy as np

# 알려진 가상카메라 / 캡처 / 루프백 드라이버 라벨 (대소문자 무시)
VIRTUAL_CAMERA_PATTERNS = [
    r"obs[ -]?(virtual|cam)", r"manycam", r"snap ?camera", r"xsplit", r"splitcam", r"e2esoft", r"vcam",
    r"droidcam", r"iriun", r"epoccam", r"camo\b", r"camtwist", r"youcam", r"chromacam", r"nvidia broadcast",
    r"mmhmm", r"virtual ?(camera|cam|webcam)", r"dummy video device", r"v4l2 ?loopback", r"akvirtualcamera",
    r"webcamoid", r"unity video capture", r"newtek ndi", r"ndi webcam", r"elgato virtual", r"logi capture",
    r"fake[_ ]?(webcam|camera|device)", r"screen ?capture",
]
_VCAM_RE = re.compile("|".join(VIRTUAL_CAMERA_PATTERNS), re.IGNORECASE)

# 임계값 (보수적) — 변경 시 eval_iad.py 재측정 필요
TH_TIMING_CV = 0.003          # 프레임 간격 CV 이하 → 합성 타이밍 (30샘플 이상)
TH_DUP_MAD = 0.2              # 연속 프레임 평균 절대차(0-255, 장변 640 해상도) 이하 → 동일 프레임
                              # (실제 센서는 정지 장면에서도 노이즈로 ≳0.5 — 동일 소스 재인코딩만 걸리게)
TH_DUP_RATIO = 0.5            # 윈도우 내 동일 프레임 비율 이상 → flagged
TH_LOOP_MAD = 0.15            # 비인접 과거 프레임(64x48 축소)과 평균 절대차 이하 → 재등장
TH_LOOP_MOTION = 1.0          # 직전 프레임 대비 움직임(64x48 MAD) 이상일 때만 루프 판정 — 정지 장면 오탐 방지
TH_LOOP_HITS = 3              # 재등장 프레임 수 이상 → flagged
TH_NOISE_STD = 0.25           # 평탄 영역 잔차 std 이하 → 무잡음
TH_RESID_CORR = 0.995         # 연속 잔차 상관 이상 → 동일 잔차 반복 (자연 영상도 0.97+ 가능 — 실측 2026-12-13)
MIN_FRAMES = 12               # 이 미만이면 프레임 기반 신호는 insufficient
# 약한 신호: 단독으로는 suspicious 를 만들지 않음(정상 카메라 FPR 미측정·압축 의존). 강한 신호 1개 또는 약한 신호 2개
WEAK_SIGNALS = {"sensor_noise", "residual_corr"}

_THUMB = (64, 48)


def _gray(frame: np.ndarray) -> np.ndarray:
    if frame.ndim == 2:
        return frame
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def noise_residual(gray: np.ndarray) -> np.ndarray:
    """고주파 노이즈 잔차 = 원본 − 3x3 메디안 (float32)."""
    g = gray.astype(np.float32)
    return g - cv2.medianBlur(gray, 3).astype(np.float32)


def flat_region_noise_std(gray: np.ndarray, resid: np.ndarray) -> float:
    """질감이 적은(평탄) 영역의 잔차 표준편차 — 장면 디테일이 아닌 센서 노이즈에 가까운 값."""
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    thr = np.percentile(lap, 30)
    mask = lap <= thr
    if mask.sum() < 500:
        return float(resid.std())
    return float(resid[mask].std())


class InjectionAttackDetector:
    """세션 단위 IAD. feed_frame() 을 프레임마다, set_client_meta() 를 세션 시작 시 호출."""

    def __init__(self, window: int = 90, loop_history: int = 300):
        self.window = window
        self.client_meta: Dict[str, Any] = {}
        self._thumbs: Deque[np.ndarray] = deque(maxlen=loop_history)
        self._dup_flags: Deque[bool] = deque(maxlen=window)
        self._noise: Deque[float] = deque(maxlen=window)
        self._corr: Deque[float] = deque(maxlen=window)
        self._intervals: Deque[float] = deque(maxlen=240)
        self._last_ts: Optional[float] = None
        self._prev_resid: Optional[np.ndarray] = None
        self._prev_g: Optional[np.ndarray] = None
        self._loop_hits = 0
        self.frames = 0

    # ── 입력 ───────────────────────────────────────────────────────────
    def set_client_meta(self, meta: Optional[Dict[str, Any]]) -> None:
        self.client_meta = dict(meta or {})

    def add_frame_intervals(self, intervals_ms: List[float]) -> None:
        """클라이언트가 requestVideoFrameCallback 으로 잰 카메라 프레임 간격(ms)."""
        for v in intervals_ms or []:
            try:
                f = float(v)
            except (TypeError, ValueError):
                continue
            if 1.0 <= f <= 1000.0:
                self._intervals.append(f)

    def add_capture_timestamp(self, ts_sec: float) -> None:
        """WebRTC 경로: 송신측 RTP 타임스탬프(초)로 프레임 간격을 계산."""
        if self._last_ts is not None:
            d = (ts_sec - self._last_ts) * 1000.0
            if 1.0 <= d <= 1000.0:
                self._intervals.append(d)
        self._last_ts = ts_sec

    def feed_frame(self, frame: np.ndarray) -> None:
        gray = _gray(frame)
        thumb = cv2.resize(gray, _THUMB, interpolation=cv2.INTER_AREA).astype(np.float32)

        # 작업 해상도 고정: 장변 640
        h, w = gray.shape
        s = 640.0 / max(h, w)
        g = cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else gray

        # 연속 프레임 동일성 (작업 해상도에서 — 센서 노이즈가 평균화되지 않도록)
        if self._prev_g is not None and self._prev_g.shape == g.shape:
            mad_full = float(np.abs(g.astype(np.int16) - self._prev_g.astype(np.int16)).mean())
            self._dup_flags.append(mad_full <= TH_DUP_MAD)
        self._prev_g = g
        # 비인접(직전 3개 제외) 과거 프레임 재등장(루프) — 움직임이 있는데 과거 프레임과 정확히 겹칠 때만
        if self._thumbs and len(self._thumbs) > 8:
            motion = float(np.abs(thumb - self._thumbs[-1]).mean())
            if motion >= TH_LOOP_MOTION:
                hist = np.stack(list(self._thumbs)[:-3])
                d = np.abs(hist - thumb).mean(axis=(1, 2))
                if float(d.min()) <= TH_LOOP_MAD:
                    self._loop_hits += 1
        self._thumbs.append(thumb)

        # 센서 노이즈 / 잔차 상관
        resid = noise_residual(g)
        self._noise.append(flat_region_noise_std(g, resid))
        if self._prev_resid is not None and self._prev_resid.shape == resid.shape:
            a = resid - resid.mean()
            b = self._prev_resid - self._prev_resid.mean()
            den = float(np.sqrt((a * a).sum() * (b * b).sum()))
            if den > 1e-6:
                self._corr.append(float((a * b).sum() / den))
        self._prev_resid = resid
        self.frames += 1

    # ── 출력 ───────────────────────────────────────────────────────────
    def _virtual_device(self) -> Dict[str, Any]:
        label = str(self.client_meta.get("device_label") or "")
        if not label:
            return {"value": None, "flagged": False, "status": "insufficient",
                    "basis": "장치 라벨 미제공(카메라 권한 전 또는 브라우저가 라벨을 숨김)"}
        m = _VCAM_RE.search(label)
        return {"value": label, "flagged": bool(m), "status": "measured",
                "matched": m.group(0) if m else None,
                "basis": "알려진 가상카메라/캡처 드라이버 라벨 목록과 일치 여부"}

    def _timing(self) -> Dict[str, Any]:
        n = len(self._intervals)
        if n < 30:
            return {"value": None, "flagged": False, "status": "insufficient", "samples": n,
                    "threshold": TH_TIMING_CV, "basis": "카메라 프레임 간격 30개 이상 필요"}
        arr = np.array(self._intervals, dtype=np.float64)
        cv = float(arr.std() / arr.mean()) if arr.mean() > 0 else 0.0
        return {"value": round(cv, 5), "flagged": cv <= TH_TIMING_CV, "status": "measured", "samples": n,
                "mean_interval_ms": round(float(arr.mean()), 2), "threshold": TH_TIMING_CV,
                "basis": "프레임 간격 변동계수 — 물리 센서는 미세 지터 존재, ≤임계면 합성 타이밍"}

    def report(self) -> Dict[str, Any]:
        enough = self.frames >= MIN_FRAMES
        ins = {"value": None, "flagged": False, "status": "insufficient",
               "basis": f"프레임 {MIN_FRAMES}개 이상 필요 (현재 {self.frames})"}
        signals: Dict[str, Dict[str, Any]] = {
            "virtual_device": self._virtual_device(),
            "timing_regularity": self._timing(),
        }
        if enough:
            dup_ratio = float(np.mean(self._dup_flags)) if self._dup_flags else 0.0
            noise = float(np.median(self._noise)) if self._noise else 0.0
            corr = float(np.median(self._corr)) if self._corr else 0.0
            signals["duplicate_frames"] = {
                "value": round(dup_ratio, 3), "threshold": TH_DUP_RATIO, "flagged": dup_ratio >= TH_DUP_RATIO,
                "status": "measured", "basis": f"연속 프레임 평균 절대차 ≤{TH_DUP_MAD} 인 비율 (정지 이미지·복제 주입)"}
            signals["loop_replay"] = {
                "value": self._loop_hits, "threshold": TH_LOOP_HITS, "flagged": self._loop_hits >= TH_LOOP_HITS,
                "status": "measured", "basis": "비인접 과거 프레임과 사실상 동일한 프레임 재등장 횟수 (반복 재생)"}
            signals["sensor_noise"] = {
                "value": round(noise, 4), "threshold": TH_NOISE_STD, "flagged": noise <= TH_NOISE_STD,
                "status": "measured", "weak": True,
                "basis": "평탄 영역 노이즈 잔차 std (중앙값). 압축이 강하면 낮아짐 — 약한 신호(단독 판정 불가)"}
            signals["residual_corr"] = {
                "value": round(corr, 4), "threshold": TH_RESID_CORR, "flagged": corr >= TH_RESID_CORR,
                "status": "measured", "weak": True,
                "basis": "연속 프레임 노이즈 잔차 상관 (중앙값). ≈1 이면 동일 잔차 반복 — 약한 신호(단독 판정 불가)"}
        else:
            for k in ("duplicate_frames", "loop_replay", "sensor_noise", "residual_corr"):
                signals[k] = dict(ins)

        flagged = [k for k, v in signals.items() if v.get("flagged")]
        measured = [k for k, v in signals.items() if v.get("status") == "measured"]
        strong = [k for k in flagged if k not in WEAK_SIGNALS]
        if strong or len(flagged) >= 2:
            status = "suspicious"
        elif flagged:
            status = "watch"          # 약한 신호만 관측 — 단독으로는 판정하지 않음
        elif len(measured) >= 4:
            status = "clear"
        else:
            status = "insufficient"
        return {"status": status, "flagged": flagged, "strong_flags": strong, "frames": self.frames, "signals": signals,
                "note": "IAD 신호는 확률이 아닌 측정값. 'clear' 는 알려진 주입 징후가 관측되지 않았다는 뜻."}
