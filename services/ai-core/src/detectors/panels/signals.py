"""
detectors/panels/signals.py — 측정 전용(신호 처리) 패널 계산 (2026-12-13)

이 함수들은 학습 모델 없이 영상/음성에서 '측정값'을 뽑는다. 진짜/가짜 판정이나 확률을 만들지 않는다.
판정에 쓰려면 실측 데이터로 기준선을 잡아야 하며, 그 기준선이 생기기 전까지 패널은 측정값만 보여준다.
각 측정값에는 단위와 뜻(desc)을 함께 둔다.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from detectors.panels import media


def _m(value: Optional[float], unit: str, desc: str, digits: int = 4) -> Dict[str, Any]:
    v = None if value is None or not np.isfinite(value) else round(float(value), digits)
    return {"value": v, "unit": unit, "desc": desc}


def _series(t: List[float], ys: Dict[str, List[float]], max_points: int = 300) -> Dict[str, Any]:
    step = max(1, len(t) // max_points)
    return {"t": [round(x, 3) for x in t[::step]],
            **{k: [None if (v is None or not np.isfinite(v)) else round(float(v), 4) for v in y[::step]]
               for k, y in ys.items()}}


# ── 주파수 (이미지 / 영상 프레임) ─────────────────────────────────────
def frequency(rgb: np.ndarray) -> Dict[str, Any]:
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    s = 512 / max(h, w)
    if s < 1:
        g = cv2.resize(g, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    g = g - g.mean()
    win = np.outer(np.hanning(g.shape[0]), np.hanning(g.shape[1]))
    F = np.fft.fftshift(np.fft.fft2(g * win))
    P = np.abs(F) ** 2 + 1e-8
    cy, cx = np.array(P.shape) // 2
    yy, xx = np.indices(P.shape)
    r = np.sqrt(((yy - cy) / (P.shape[0] / 2)) ** 2 + ((xx - cx) / (P.shape[1] / 2)) ** 2)  # 0..~1.41
    bins = np.linspace(0, 1, 65)
    idx = np.digitize(r, bins) - 1
    prof = np.array([np.log10(P[idx == i].mean()) if np.any(idx == i) else np.nan for i in range(64)])
    f = (bins[:-1] + bins[1:]) / 2
    ok = (f > 0.05) & (f < 0.9) & np.isfinite(prof)
    slope = float(np.polyfit(np.log10(f[ok]), prof[ok], 1)[0]) if ok.sum() > 4 else None
    total = P[r <= 1].sum()
    hf = P[(r > 0.5) & (r <= 1)].sum() / total
    # periodic peaks (upsampling grid): local maxima of log-power above the radial median in the outer ring
    logP = np.log10(P)
    ring = (r > 0.25) & (r <= 1)
    med = np.zeros_like(logP)
    for i in range(64):
        sel = idx == i
        if sel.any():
            med[sel] = np.median(logP[sel])
    resid = np.where(ring, logP - med, 0)
    peaks = int(((resid > 1.5) & (resid == cv2.dilate(resid.astype(np.float32), np.ones((5, 5))))).sum())
    return {
        "measurements": {
            "spectral_slope": _m(slope, "log10P/log10f", "방사 평균 전력 스펙트럼의 기울기 (자연 사진은 대략 -2 ~ -3)"),
            "high_freq_ratio": _m(hf, "비율", "정규화 주파수 0.5 이상 대역의 전력 비율"),
            "periodic_peaks": _m(peaks, "개", "고주파 링에서 방사 중앙값보다 1.5 decade 이상 튀는 국소 피크 수 (업샘플링 격자 흔적 후보)", 0),
        },
        "chart": {"type": "line", "title": "방사 평균 전력 스펙트럼 (log10)", "x": [round(x, 3) for x in f],
                  "series": {"log10_power": [None if not np.isfinite(v) else round(float(v), 3) for v in prof]},
                  "x_label": "정규화 주파수"},
    }


# ── 블렌딩 경계 (얼굴 윤곽 안/밖 통계 차이) ──────────────────────────
_FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
              149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]


def blending(rgb: np.ndarray) -> Dict[str, Any]:
    obs = media.face_landmarks(rgb)
    if obs is None:
        return {"measurements": {}, "note": "얼굴을 찾지 못해 측정하지 않았습니다."}
    h, w = rgb.shape[:2]
    pts = np.stack([obs.landmarks[_FACE_OVAL, 0] * w, obs.landmarks[_FACE_OVAL, 1] * h], 1).astype(np.int32)
    mask = np.zeros((h, w), np.uint8)
    cv2.fillPoly(mask, [pts], 255)
    face_px = max(1, int((mask > 0).sum()))
    k = max(3, int(np.sqrt(face_px) * 0.06)) | 1
    inner = cv2.subtract(mask, cv2.erode(mask, np.ones((k, k), np.uint8)))
    outer = cv2.subtract(cv2.dilate(mask, np.ones((k, k), np.uint8)), mask)
    core = cv2.erode(mask, np.ones((3 * k, 3 * k), np.uint8))
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    resid = gray - cv2.GaussianBlur(gray, (0, 0), 1.0)
    grad = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    bg = (cv2.dilate(mask, np.ones((5 * k, 5 * k), np.uint8)) == 0)

    def mean(a, m):
        return float(a[m > 0].mean()) if (m > 0).any() else np.nan

    dE = float(np.linalg.norm([mean(lab[..., c], inner) - mean(lab[..., c], outer) for c in range(3)]))
    noise_face = float(resid[core > 0].std()) if (core > 0).any() else np.nan
    noise_bg = float(resid[bg].std()) if bg.any() else np.nan
    edge = mean(grad, cv2.subtract(cv2.dilate(mask, np.ones((3, 3), np.uint8)), cv2.erode(mask, np.ones((3, 3), np.uint8))))
    return {
        "measurements": {
            "boundary_color_delta_e": _m(dE, "ΔE(Lab)", "얼굴 윤곽 바로 안쪽 띠와 바깥쪽 띠의 평균 색 차이"),
            "noise_ratio_face_bg": _m(noise_face / noise_bg if noise_bg else None, "배", "얼굴 중심부 / 배경의 고주파 잡음 표준편차 비"),
            "boundary_gradient": _m(edge, "Sobel 크기", "얼굴 윤곽선 위 평균 밝기 기울기"),
            "face_area_ratio": _m(face_px / (h * w), "비율", "화면 중 얼굴 윤곽이 차지하는 비율"),
        },
        "overlay": {"polygon": [[round(float(x) / w, 4), round(float(y) / h, 4)] for x, y in pts]},
    }


# ── 영상: 얼굴 시계열 공통 ────────────────────────────────────────────
def _face_track(vf: media.VideoFrames) -> List[Optional[media.FaceObs]]:
    return [media.face_landmarks(f) for f in vf.frames]


def _euler(mat: np.ndarray) -> np.ndarray:
    R = mat[:3, :3]
    sy = np.sqrt(R[0, 0] ** 2 + R[1, 0] ** 2)
    pitch = np.degrees(np.arctan2(R[2, 1], R[2, 2]))
    yaw = np.degrees(np.arctan2(-R[2, 0], sy))
    roll = np.degrees(np.arctan2(R[1, 0], R[0, 0]))
    return np.array([yaw, pitch, roll])


def _interp(a: np.ndarray) -> np.ndarray:
    a = a.astype(float).copy()
    ok = np.isfinite(a)
    if ok.sum() >= 2:
        a[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), a[ok])
    return a


def head_pose(vf: media.VideoFrames, track=None) -> Dict[str, Any]:
    track = track if track is not None else _face_track(vf)
    ang = np.array([_euler(o.matrix) if (o is not None and o.matrix is not None) else [np.nan] * 3 for o in track])
    cov = float(np.isfinite(ang[:, 0]).mean()) if len(ang) else 0.0
    if len(ang) < 5 or cov < 0.5:
        return {"measurements": {"face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율")},
                "note": "얼굴이 잡힌 프레임이 부족해 측정하지 않았습니다."}
    ang = np.stack([_interp(ang[:, i]) for i in range(3)], 1)
    dt = 1.0 / vf.fps
    vel = np.diff(ang, axis=0) / dt
    acc = np.diff(vel, axis=0) / dt
    smooth = np.stack([np.convolve(ang[:, i], np.ones(5) / 5, mode="same") for i in range(3)], 1)
    jitter = np.std((ang - smooth)[2:-2], axis=0)
    return {
        "measurements": {
            "face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율"),
            "yaw_range": _m(np.ptp(ang[:, 0]), "°", "좌우 회전 범위"),
            "pitch_range": _m(np.ptp(ang[:, 1]), "°", "상하 회전 범위"),
            "roll_range": _m(np.ptp(ang[:, 2]), "°", "기울기 범위"),
            "mean_angular_speed": _m(np.linalg.norm(vel, axis=1).mean(), "°/s", "평균 각속도"),
            "p95_angular_accel": _m(np.percentile(np.linalg.norm(acc, axis=1), 95), "°/s²", "각가속도 95백분위 (급격한 튐)"),
            "jitter_deg": _m(float(np.linalg.norm(jitter)), "°", "5프레임 이동평균에서 벗어난 고주파 떨림 크기"),
        },
        "chart": {"type": "line", "title": "머리 자세 (°)", "x_label": "초",
                  **_series(vf.times, {"yaw": ang[:, 0].tolist(), "pitch": ang[:, 1].tolist(), "roll": ang[:, 2].tolist()})},
    }


# iris centers (refined landmarks) and eye corners
_L_IRIS, _R_IRIS = 468, 473
_L_EYE = (33, 133, 159, 145)    # outer, inner, top, bottom (subject's right eye in image-left)
_R_EYE = (362, 263, 386, 374)


def _gaze_xy(L: np.ndarray, iris: int, eye) -> np.ndarray:
    o, i, t, b = (L[k, :2] for k in eye)
    c = L[iris, :2]
    horiz = np.dot(c - o, i - o) / (np.dot(i - o, i - o) + 1e-9)
    vert = np.dot(c - t, b - t) / (np.dot(b - t, b - t) + 1e-9)
    return np.array([horiz, vert])


def gaze(vf: media.VideoFrames, track=None) -> Dict[str, Any]:
    track = track if track is not None else _face_track(vf)
    rows = []
    for o in track:
        if o is None or o.landmarks.shape[0] < 478:
            rows.append([np.nan] * 4)
        else:
            rows.append([*_gaze_xy(o.landmarks, _L_IRIS, _L_EYE), *_gaze_xy(o.landmarks, _R_IRIS, _R_EYE)])
    g = np.array(rows)
    cov = float(np.isfinite(g[:, 0]).mean()) if len(g) else 0.0
    if len(g) < 5 or cov < 0.5:
        return {"measurements": {"face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율")},
                "note": "얼굴이 잡힌 프레임이 부족해 측정하지 않았습니다."}
    g = np.stack([_interp(g[:, i]) for i in range(4)], 1)
    # horizontal: both eyes move together (conjugate). Right eye's inner→outer axis is mirrored → 1 - x.
    lx, rx = g[:, 0], 1 - g[:, 2]
    corr = float(np.corrcoef(np.diff(lx), np.diff(rx))[0, 1]) if np.std(np.diff(lx)) > 0 and np.std(np.diff(rx)) > 0 else None
    speed = np.abs(np.diff((lx + rx) / 2)) * vf.fps
    sacc = int((speed > 1.0).sum())
    return {
        "measurements": {
            "face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율"),
            "binocular_corr": _m(corr, "상관계수", "좌·우 눈 수평 시선 변화의 상관 (실제 눈은 함께 움직여 높게 나온다)"),
            "vertical_disparity": _m(float(np.mean(np.abs(g[:, 1] - g[:, 3]))), "눈 높이 비", "좌·우 눈 수직 시선 차이의 평균"),
            "saccade_rate": _m(sacc / max(vf.times[-1] - vf.times[0], 1e-6), "회/초", "눈 너비의 100%/초를 넘는 빠른 시선 이동 횟수"),
            "fixation_std": _m(float(np.std((lx + rx) / 2)), "눈 너비 비", "평균 수평 시선의 흔들림"),
        },
        "chart": {"type": "line", "title": "수평 시선 (0=눈 바깥쪽, 1=안쪽)", "x_label": "초",
                  **_series(vf.times, {"left_x": lx.tolist(), "right_x": rx.tolist()})},
    }


def micro_expression(vf: media.VideoFrames, track=None, amp: float = 0.15, max_dur: float = 0.5) -> Dict[str, Any]:
    track = track if track is not None else _face_track(vf)
    names = sorted({k for o in track if o is not None for k in o.blendshapes} - {"_neutral"})
    if not names:
        return {"measurements": {}, "note": "얼굴 blendshape 를 얻지 못해 측정하지 않았습니다."}
    B = np.array([[o.blendshapes.get(n, np.nan) if o is not None else np.nan for n in names] for o in track])
    cov = float(np.isfinite(B[:, 0]).mean())
    if len(B) < 5 or cov < 0.5:
        return {"measurements": {"face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율")},
                "note": "얼굴이 잡힌 프레임이 부족해 측정하지 않았습니다."}
    B = np.stack([_interp(B[:, i]) for i in range(B.shape[1])], 1)
    maxlen = max(2, int(round(max_dur * vf.fps)))
    events = []
    for j, n in enumerate(names):
        x = B[:, j]
        base = np.median(x)
        above = x - base > amp
        i = 0
        while i < len(x):
            if above[i]:
                k = i
                while k < len(x) and above[k]:
                    k += 1
                if k - i <= maxlen:
                    events.append({"blendshape": n, "start_s": round(vf.times[i], 2), "dur_s": round((k - i) / vf.fps, 2),
                                   "peak": round(float(x[i:k].max() - base), 3)})
                i = k
            else:
                i += 1
    dur = max(vf.times[-1] - vf.times[0], 1e-6)
    vel = np.abs(np.diff(B, axis=0)) * vf.fps
    top = np.argsort(-B.std(axis=0))[:4]
    return {
        "measurements": {
            "face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율"),
            "micro_events_per_min": _m(len(events) / dur * 60, "회/분", f"기준선보다 {amp} 이상 올랐다가 {max_dur}초 안에 돌아온 표정 변화 수"),
            "mean_expression_speed": _m(float(vel.mean()), "/s", "blendshape 평균 변화 속도"),
            "expression_variability": _m(float(B.std(axis=0).mean()), "표준편차", "blendshape 값의 평균 변동폭"),
        },
        "events": events[:50],
        "chart": {"type": "line", "title": "변화가 큰 표정 계수 (blendshape)", "x_label": "초",
                  **_series(vf.times, {names[j]: B[:, j].tolist() for j in top})},
    }


def temporal(vf: media.VideoFrames, track=None) -> Dict[str, Any]:
    if len(vf.frames) < 4:
        return {"measurements": {}, "note": "프레임이 부족해 측정하지 않았습니다."}
    track = track if track is not None else _face_track(vf)
    grays = [cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in vf.frames]
    mags, face_ratio, diffs = [], [], []
    for i in range(1, len(grays)):
        flow = cv2.calcOpticalFlowFarneback(grays[i - 1], grays[i], None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag = np.linalg.norm(flow, axis=2)
        mags.append(float(mag.mean()))
        diffs.append(float(np.abs(grays[i].astype(np.int16) - grays[i - 1]).mean()))
        o = track[i]
        if o is not None:
            h, w = grays[i].shape
            x0, y0, x1, y1 = o.bbox(w, h, 1.0)
            fm = mag[y0:y1, x0:x1].mean() if (x1 > x0 and y1 > y0) else np.nan
            m = np.ones_like(mag, bool)
            m[y0:y1, x0:x1] = False
            face_ratio.append(float(fm / (mag[m].mean() + 1e-6)))
    mags, diffs = np.array(mags), np.array(diffs)
    z = (diffs - np.median(diffs)) / (1.4826 * np.median(np.abs(diffs - np.median(diffs))) + 1e-6)
    acc = np.abs(np.diff(mags))
    return {
        "measurements": {
            "mean_flow": _m(float(mags.mean()), "px/프레임", "평균 광학 흐름 크기"),
            "flow_irregularity": _m(float(acc.std() / (mags.mean() + 1e-6)), "비율", "흐름 크기 변화량의 표준편차 / 평균 흐름"),
            "frame_jumps": _m(int((z > 6).sum()), "회", "프레임 차이가 강건 z-점수 6을 넘은 급변 횟수 (컷 전환 포함)", 0),
            "face_bg_flow_ratio": _m(float(np.nanmedian(face_ratio)) if face_ratio else None, "배", "얼굴 영역 / 배경 흐름 크기 비의 중앙값"),
        },
        "chart": {"type": "line", "title": "프레임 간 움직임", "x_label": "초",
                  **_series(vf.times[1:], {"optical_flow": mags.tolist(), "frame_diff": diffs.tolist()})},
    }


def lip_sync(vf: media.VideoFrames, wave: Optional[np.ndarray], sr: int, track=None) -> Dict[str, Any]:
    track = track if track is not None else _face_track(vf)
    if wave is None or len(wave) < sr:
        return {"measurements": {}, "note": "오디오 트랙이 없어 립싱크를 측정하지 않았습니다."}
    mouth = []
    for o in track:
        if o is None:
            mouth.append(np.nan)
        else:
            L = o.landmarks
            face_h = np.linalg.norm(L[10, :2] - L[152, :2]) + 1e-6
            mouth.append(np.linalg.norm(L[13, :2] - L[14, :2]) / face_h)
    mouth = np.array(mouth)
    cov = float(np.isfinite(mouth).mean()) if len(mouth) else 0.0
    if len(mouth) < 10 or cov < 0.5:
        return {"measurements": {"face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율")},
                "note": "얼굴이 잡힌 프레임이 부족해 측정하지 않았습니다."}
    mouth = _interp(mouth)
    hop = sr / vf.fps
    t0 = vf.times[0]
    rms = np.array([np.sqrt(np.mean(wave[int(t0 * sr + i * hop): int(t0 * sr + (i + 1) * hop)] ** 2) + 1e-12)
                    if int(t0 * sr + i * hop) < len(wave) else 0.0 for i in range(len(mouth))])
    env = np.log10(rms + 1e-6)
    a, b = mouth - mouth.mean(), env - env.mean()
    max_lag = int(round(0.5 * vf.fps))
    lags = list(range(-max_lag, max_lag + 1))

    def corr_at(k):
        x, y = (a[k:], b[:len(b) - k]) if k >= 0 else (a[:k], b[-k:])
        return float(np.corrcoef(x, y)[0, 1]) if len(x) > 5 and x.std() > 0 and y.std() > 0 else np.nan

    cs = np.array([corr_at(k) for k in lags])
    best = int(np.nanargmax(cs)) if np.isfinite(cs).any() else None
    return {
        "measurements": {
            "face_coverage": _m(cov, "비율", "얼굴이 잡힌 프레임 비율"),
            "av_corr_at_0": _m(cs[max_lag], "상관계수", "입 벌림과 음성 크기(로그 RMS)의 상관 — 지연 0"),
            "av_corr_best": _m(cs[best] if best is not None else None, "상관계수", "±0.5초 안에서 가장 큰 상관"),
            "av_best_lag_ms": _m(lags[best] / vf.fps * 1000 if best is not None else None, "ms", "가장 큰 상관이 나온 지연 (양수 = 입이 소리보다 늦음)", 0),
        },
        "chart": {"type": "line", "title": "지연별 입-음성 상관", "x_label": "지연 (ms)",
                  "x": [round(k / vf.fps * 1000) for k in lags], "series": {"corr": [None if not np.isfinite(c) else round(float(c), 3) for c in cs]}},
    }


# ── 오디오 ───────────────────────────────────────────────────────────
def audio_forensics(wave: np.ndarray, sr: int) -> Dict[str, Any]:
    import librosa
    S = np.abs(librosa.stft(wave, n_fft=1024, hop_length=256)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    rms = librosa.feature.rms(S=S, frame_length=1024)[0]
    thr = np.percentile(rms, 20)
    voiced = rms > np.percentile(rms, 50)
    spec_db = 10 * np.log10(S[:, voiced].mean(axis=1) + 1e-12) if voiced.any() else 10 * np.log10(S.mean(axis=1) + 1e-12)
    # hard cutoff: highest frequency whose level is within 50 dB of the peak
    above = np.flatnonzero(spec_db > spec_db.max() - 50)
    cutoff = float(freqs[above[-1]]) if len(above) else None
    rolloff = float(np.median(librosa.feature.spectral_rolloff(S=S, sr=sr, roll_percent=0.99)[0][voiced])) if voiced.any() else None
    flat = float(np.median(librosa.feature.spectral_flatness(S=S)[0][voiced])) if voiced.any() else None
    noise_floor = float(20 * np.log10(np.median(rms[rms <= thr]) + 1e-9)) if (rms <= thr).any() else None
    silence = float((20 * np.log10(rms + 1e-9) < -50).mean())
    try:
        f0, vflag, _ = librosa.pyin(wave, fmin=60, fmax=400, sr=sr, frame_length=1024)
        f0v = f0[vflag & np.isfinite(f0)]
        jitter = float(np.mean(np.abs(np.diff(f0v))) / np.mean(f0v)) if len(f0v) > 5 else None
        f0_std = float(np.std(f0v)) if len(f0v) > 5 else None
    except Exception:
        jitter, f0_std = None, None
    step = max(1, len(freqs) // 128)
    return {
        "measurements": {
            "bandwidth_cutoff_hz": _m(cutoff, "Hz", "최대 대비 -50 dB 이내 성분이 남아 있는 최고 주파수 (대역 제한 흔적)", 0),
            "rolloff99_hz": _m(rolloff, "Hz", "발화 구간 에너지 99% 가 담기는 주파수 (중앙값)", 0),
            "spectral_flatness": _m(flat, "0~1", "발화 구간 스펙트럼 평탄도 중앙값", 6),
            "noise_floor_db": _m(noise_floor, "dBFS", "가장 조용한 20% 구간의 RMS (배경 잡음 수준)", 1),
            "digital_silence_ratio": _m(silence, "비율", "-50 dBFS 미만 구간 비율 (완전 무음은 합성·편집 흔적일 수 있음)"),
            "f0_jitter": _m(jitter, "비율", "인접 프레임 기본주파수 변화율 평균"),
            "f0_std_hz": _m(f0_std, "Hz", "기본주파수 표준편차 (억양 폭)", 1),
        },
        "chart": {"type": "line", "title": "발화 구간 평균 스펙트럼 (dB)", "x_label": "Hz",
                  "x": [round(float(x)) for x in freqs[::step]], "series": {"db": [round(float(v), 1) for v in spec_db[::step]]}},
    }


def vocoder_traces(wave: np.ndarray, sr: int) -> Dict[str, Any]:
    """보코더 흔적 측정. 어떤 보코더인지 귀속(attribution)은 하지 않는다 — 공개 귀속 모델이 없다."""
    import librosa
    S = np.abs(librosa.stft(wave, n_fft=2048, hop_length=512)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    rms = np.sqrt(S.mean(axis=0))
    voiced = rms > np.percentile(rms, 50)
    spec = S[:, voiced].mean(axis=1) if voiced.any() else S.mean(axis=1)
    db = 10 * np.log10(spec + 1e-12)
    # periodic ripple across frequency (vocoder upsampling / mel inversion artifacts): FFT of the detrended dB spectrum
    band = (freqs > 1000) & (freqs < min(7500, sr / 2 - 200))
    d = db[band] - np.convolve(db[band], np.ones(31) / 31, mode="same")
    d = d[15:-15]
    ripple = np.abs(np.fft.rfft(d - d.mean())) if len(d) > 32 else np.array([0.0])
    ripple_peak = float(ripple[2:].max() / (np.median(ripple[2:]) + 1e-9)) if len(ripple) > 4 else None
    hf = float(spec[freqs >= 4000].sum() / (spec.sum() + 1e-12))
    # phase coherence between adjacent frames at harmonic bins (griffin-lim style artifacts lower it)
    Z = librosa.stft(wave, n_fft=2048, hop_length=512)
    ph = np.angle(Z[:, voiced]) if voiced.any() else np.angle(Z)
    dph = np.diff(np.unwrap(ph, axis=1), axis=1)
    coh = float(np.mean(np.abs(np.mean(np.exp(1j * dph), axis=1))))
    return {
        "measurements": {
            "high_band_energy_ratio": _m(hf, "비율", "4 kHz 이상 대역 에너지 비율"),
            "spectral_ripple_peak": _m(ripple_peak, "배", "1~7.5 kHz 스펙트럼의 주기적 물결 성분 최대값 / 중앙값"),
            "phase_coherence": _m(coh, "0~1", "프레임 간 위상 진행의 일관성 평균"),
        },
        "attribution": None,
        "note": "보코더 종류 귀속은 하지 않습니다 — 상용 이용 가능한 공개 귀속 모델이 없습니다. 위 값은 흔적 측정값입니다.",
    }
