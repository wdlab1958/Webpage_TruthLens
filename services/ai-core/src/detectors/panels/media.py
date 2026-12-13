"""
detectors/panels/media.py — 패널 공용 미디어 입력: 이미지/영상 프레임/오디오 로드, 얼굴 랜드마크·크롭.

얼굴은 MediaPipe FaceLandmarker(models/face_landmarker.task)를 쓴다. blendshape 52종과 얼굴 변환 행렬
(머리 자세)까지 함께 얻는다. 모든 함수는 실패 시 빈 결과를 돌려주며 점수를 지어내지 않는다.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}


def media_type(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    return "unknown"


def load_image_rgb(path: str) -> Optional[np.ndarray]:
    data = np.fromfile(path, dtype=np.uint8)
    bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
    return None if bgr is None else cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


@dataclass
class VideoFrames:
    frames: List[np.ndarray]           # RGB
    times: List[float]                 # seconds
    fps: float                         # sampling rate of `frames`
    native_fps: float
    duration: float
    width: int = 0
    height: int = 0


def read_video(path: str, max_seconds: float = 20.0, target_fps: float = 10.0, max_side: int = 640,
               n_even: Optional[int] = None) -> VideoFrames:
    """Sample frames. n_even → that many evenly spaced frames over the clip; otherwise target_fps."""
    cap = cv2.VideoCapture(path)
    native = cap.get(cv2.CAP_PROP_FPS) or 25.0
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = count / native if count else 0.0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    frames, times = [], []
    if n_even:
        span = min(dur, max_seconds) if dur else max_seconds
        want = [span * (i + 0.5) / n_even for i in range(n_even)]
        for t in want:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, f = cap.read()
            if ok:
                frames.append(_rgb_resized(f, max_side))
                times.append(t)
        fps = n_even / span if span else 0.0
    else:
        step = max(1, int(round(native / target_fps)))
        i = 0
        while True:
            ok = cap.grab()
            if not ok or i / native > max_seconds:
                break
            if i % step == 0:
                ok, f = cap.retrieve()
                if ok:
                    frames.append(_rgb_resized(f, max_side))
                    times.append(i / native)
            i += 1
        fps = native / step
    cap.release()
    return VideoFrames(frames, times, fps, native, dur, w, h)


def _rgb_resized(bgr: np.ndarray, max_side: int) -> np.ndarray:
    h, w = bgr.shape[:2]
    s = max_side / max(h, w)
    if s < 1:
        bgr = cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def load_audio(path: str, sr: int = 16000, max_seconds: float = 60.0) -> Tuple[Optional[np.ndarray], int]:
    """Mono float32 waveform. Video containers go through ffmpeg."""
    import librosa
    src = path
    tmp = None
    if media_type(path) == "video":
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr),
                            "-t", str(max_seconds), tmp.name], capture_output=True, timeout=120)
        if r.returncode != 0 or os.path.getsize(tmp.name) < 1000:
            os.unlink(tmp.name)
            return None, sr
        src = tmp.name
    try:
        y, _ = librosa.load(src, sr=sr, mono=True, duration=max_seconds)
        return y.astype(np.float32), sr
    except Exception:
        return None, sr
    finally:
        if tmp is not None:
            os.unlink(tmp.name)


# ── Face landmarks (MediaPipe tasks) ─────────────────────────────────
@dataclass
class FaceObs:
    landmarks: np.ndarray                      # (478, 3) normalized x,y,z
    blendshapes: Dict[str, float] = field(default_factory=dict)
    matrix: Optional[np.ndarray] = None        # 4x4 facial transformation matrix

    def bbox(self, w: int, h: int, expand: float = 1.3) -> Tuple[int, int, int, int]:
        xs, ys = self.landmarks[:, 0] * w, self.landmarks[:, 1] * h
        cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        side = max(xs.max() - xs.min(), ys.max() - ys.min()) * expand
        x0, y0 = int(max(0, cx - side / 2)), int(max(0, cy - side / 2))
        return x0, y0, int(min(w, cx + side / 2)), int(min(h, cy + side / 2))


_lm_lock = threading.Lock()
_landmarkers: Dict[str, object] = {}


def _landmarker(mode: str):
    """mode: 'image' (independent frames). Created once per process; guarded by a lock (not thread-safe)."""
    if mode not in _landmarkers:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode
        from core.mediapipe_compat import _ensure_model
        opts = FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=_ensure_model()),
                                     running_mode=RunningMode.IMAGE, num_faces=1,
                                     output_face_blendshapes=True, output_facial_transformation_matrixes=True)
        _landmarkers[mode] = (FaceLandmarker.create_from_options(opts), mp)
    return _landmarkers[mode]


def face_landmarks(rgb: np.ndarray) -> Optional[FaceObs]:
    """Landmarks of the most prominent face. Tight face crops (no margin) often fail in MediaPipe, so on a miss
    the image is retried once with a 30% neutral border and the landmarks are mapped back."""
    res, pad = _detect(rgb), 0
    if not res.face_landmarks:
        h, w = rgb.shape[:2]
        pad = int(0.3 * max(h, w))
        res = _detect(cv2.copyMakeBorder(rgb, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(127, 127, 127)))
        if not res.face_landmarks:
            return None
    pts = np.array([[p.x, p.y, p.z] for p in res.face_landmarks[0]], dtype=np.float32)
    if pad:
        h, w = rgb.shape[:2]
        pts[:, 0] = (pts[:, 0] * (w + 2 * pad) - pad) / w
        pts[:, 1] = (pts[:, 1] * (h + 2 * pad) - pad) / h
    bs = {c.category_name: float(c.score) for c in (res.face_blendshapes[0] if res.face_blendshapes else [])}
    mat = np.array(res.facial_transformation_matrixes[0]) if res.facial_transformation_matrixes else None
    return FaceObs(pts, bs, mat)


def _detect(rgb: np.ndarray):
    with _lm_lock:
        lm, mp = _landmarker("image")
        return lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))


def face_crop(rgb: np.ndarray, obs: Optional[FaceObs] = None, expand: float = 1.3) -> Optional[np.ndarray]:
    obs = obs or face_landmarks(rgb)
    if obs is None:
        return None
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = obs.bbox(w, h, expand)
    if x1 - x0 < 32 or y1 - y0 < 32:
        return None
    return rgb[y0:y1, x0:x1]
