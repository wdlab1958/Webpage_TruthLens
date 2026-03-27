"""
Beauty Filter Module for Real-Time Deepfake Detection Testing.

4가지 뷰티 필터를 프레임에 적용하여 TruthLens 탐지 능력의 경계를 검증합니다.
  Filter 1: Mesh Warping (TPS-based Face Reshaping)
  Filter 2: Frequency Domain Separation (Skin Smoothing)
  Filter 3: Semantic Segmentation (Selective Processing)
  Filter 4: GAN-lite Enhancement
"""

import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator

# ─── MediaPipe 초기화 (Tasks API / legacy 자동 선택) ─────────────
import mediapipe as mp
_USE_TASKS_API = hasattr(mp, "tasks") and not hasattr(mp, "solutions")
_landmarker = None

def _get_landmarker():
    global _landmarker
    if _landmarker is not None:
        return _landmarker
    if _USE_TASKS_API:
        import os, urllib.request
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        model_path = os.path.expanduser("~/.mediapipe/face_landmarker.task")
        if not os.path.exists(model_path):
            os.makedirs(os.path.dirname(model_path), exist_ok=True)
            urllib.request.urlretrieve(
                "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
                model_path,
            )
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=0.5,
        )
        _landmarker = vision.FaceLandmarker.create_from_options(options)
    else:
        _landmarker = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True, max_num_faces=1,
            refine_landmarks=True, min_detection_confidence=0.5,
        )
    return _landmarker


def detect_landmarks(frame: np.ndarray):
    """얼굴 랜드마크 검출 → normalized (x,y,z) 리스트 or None."""
    lm = _get_landmarker()
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    if _USE_TASKS_API:
        result = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not result.face_landmarks:
            return None
        return [(p.x, p.y, p.z) for p in result.face_landmarks[0]]
    else:
        result = lm.process(rgb)
        if not result.multi_face_landmarks:
            return None
        return [(p.x, p.y, p.z) for p in result.multi_face_landmarks[0].landmark]


# ─── Landmark index groups ──────────────────────────────────
FACE_OVAL = [
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
]
JAW_INDICES = [
    152, 148, 176, 149, 150, 136, 172, 58, 132, 93,
    234, 127, 162, 21, 54, 103, 67, 109, 10, 338,
    297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377,
]
LEFT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
RIGHT_EYE = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
NOSE_IDX = [1, 2, 98, 327, 168, 6, 197, 195, 5]
LIPS_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]


def _px(landmarks, h, w):
    return np.array([(l[0] * w, l[1] * h) for l in landmarks], dtype=np.float32)


def _face_mask(landmarks, shape):
    h, w = shape[:2]
    mask = np.zeros((h, w), dtype=np.float32)
    pts = []
    for i in FACE_OVAL:
        if i < len(landmarks):
            pts.append([int(landmarks[i][0] * w), int(landmarks[i][1] * h)])
    if len(pts) >= 3:
        cv2.fillConvexPoly(mask, np.array(pts, dtype=np.int32), 1.0)
        mask = cv2.GaussianBlur(mask, (31, 31), 10)
    return mask


def _region_mask(landmarks, indices, h, w):
    mask = np.zeros((h, w), dtype=np.float32)
    pts = []
    for i in indices:
        if i < len(landmarks):
            pts.append([int(landmarks[i][0] * w), int(landmarks[i][1] * h)])
    if len(pts) >= 3:
        cv2.fillPoly(mask, [np.array(pts, dtype=np.int32)], 1.0)
        mask = cv2.GaussianBlur(mask, (15, 15), 5)
    return mask


# ══════════════════════════════════════════════════════════════
# Filter 1: Mesh Warping (TPS-based Face Reshaping)
# ══════════════════════════════════════════════════════════════
def apply_mesh_warp(frame: np.ndarray, landmarks: list, intensity: float = 0.5) -> np.ndarray:
    h, w = frame.shape[:2]
    pts = _px(landmarks, h, w)

    src_list, dst_list = [], []
    cx = pts[:, 0].mean()

    # Jaw: V-line inward
    jaw_disp = -8.0 * intensity
    for idx in JAW_INDICES:
        if idx < len(pts):
            pt = pts[idx].copy()
            src_list.append(pt.copy())
            direction = 1.0 if pt[0] < cx else -1.0
            dst_list.append(pt + np.array([direction * abs(jaw_disp), jaw_disp * 0.3], dtype=np.float32))

    # Eyes: enlarge
    eye_disp = 5.0 * intensity
    for eye_idx in [LEFT_EYE, RIGHT_EYE]:
        eye_pts = np.array([pts[i] for i in eye_idx if i < len(pts)])
        if len(eye_pts) > 0:
            center = eye_pts.mean(axis=0)
            for i in eye_idx:
                if i < len(pts):
                    pt = pts[i].copy()
                    d = pt - center
                    n = np.linalg.norm(d)
                    if n > 0:
                        d = d / n
                    src_list.append(pt.copy())
                    dst_list.append(pt + d * eye_disp)

    # Nose: reduce
    nose_disp = 4.0 * intensity
    nose_pts = np.array([pts[i] for i in NOSE_IDX if i < len(pts)])
    if len(nose_pts) > 0:
        nc = nose_pts.mean(axis=0)
        for i in NOSE_IDX:
            if i < len(pts):
                pt = pts[i].copy()
                d = nc - pt
                n = np.linalg.norm(d)
                if n > 0:
                    d = d / n
                src_list.append(pt.copy())
                dst_list.append(pt + d * nose_disp)

    if len(src_list) < 3:
        return frame

    src = np.array(src_list, dtype=np.float32)
    dst = np.array(dst_list, dtype=np.float32)

    # Anchor corners
    corners = np.array([
        [0, 0], [w-1, 0], [0, h-1], [w-1, h-1],
        [w//2, 0], [w//2, h-1], [0, h//2], [w-1, h//2],
    ], dtype=np.float32)
    src = np.vstack([src, corners])
    dst = np.vstack([dst, corners])

    disp = dst - src
    rbf_x = RBFInterpolator(src, disp[:, 0], kernel="thin_plate_spline", smoothing=1.0)
    rbf_y = RBFInterpolator(src, disp[:, 1], kernel="thin_plate_spline", smoothing=1.0)

    sc = 4
    sh, sw = h // sc, w // sc
    gy, gx = np.mgrid[0:h:sc, 0:w:sc].astype(np.float32)
    gp = np.column_stack([gx.ravel(), gy.ravel()])
    dx = cv2.resize(rbf_x(gp).reshape(sh, sw).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    dy = cv2.resize(rbf_y(gp).reshape(sh, sw).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)

    map_x = np.arange(w, dtype=np.float32)[None, :].repeat(h, axis=0) + dx
    map_y = np.arange(h, dtype=np.float32)[:, None].repeat(w, axis=1) + dy
    warped = cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    mask = _face_mask(landmarks, frame.shape)[:, :, None]
    return np.clip(frame * (1 - mask) + warped * mask, 0, 255).astype(np.uint8)


# ══════════════════════════════════════════════════════════════
# Filter 2: Frequency Domain Separation (Skin Smoothing)
# ══════════════════════════════════════════════════════════════
def apply_freq_separation(frame: np.ndarray, landmarks: list, intensity: float = 0.5) -> np.ndarray:
    h, w = frame.shape[:2]
    sigma = max(1, int(75 * intensity))

    # Skin detection (YCrCb)
    ycrcb = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)
    skin_color = cv2.inRange(ycrcb, np.array([0, 133, 77]), np.array([255, 173, 127])).astype(np.float32) / 255.0
    face_m = _face_mask(landmarks, frame.shape)
    skin_mask = cv2.GaussianBlur(skin_color * face_m, (21, 21), 7)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    skin_mask = cv2.morphologyEx(skin_mask, cv2.MORPH_CLOSE, kernel)

    # Frequency decomposition
    low = cv2.bilateralFilter(frame, d=9, sigmaColor=sigma, sigmaSpace=sigma)
    high = cv2.subtract(frame, low).astype(np.float32) + 128.0
    att = 1.0 - (intensity * 0.7)
    high_att = (high - 128.0) * att + 128.0

    if intensity > 0.5:
        gauss = cv2.GaussianBlur(frame, (0, 0), sigmaX=intensity * 5)
        low = cv2.addWeighted(low, 0.6, gauss, 0.4, 0)

    smoothed = np.clip(low.astype(np.float32) + high_att - 128.0, 0, 255).astype(np.uint8)
    m3 = skin_mask[:, :, None]
    return np.clip(frame * (1 - m3) + smoothed * m3, 0, 255).astype(np.uint8)


# ══════════════════════════════════════════════════════════════
# Filter 3: Semantic Segmentation (Selective Processing)
# ══════════════════════════════════════════════════════════════
def apply_semantic_seg(frame: np.ndarray, landmarks: list, intensity: float = 0.5) -> np.ndarray:
    h, w = frame.shape[:2]
    result = frame.copy()

    skin_mask = _face_mask(landmarks, frame.shape)
    eye_mask = np.maximum(
        _region_mask(landmarks, LEFT_EYE, h, w),
        _region_mask(landmarks, RIGHT_EYE, h, w),
    )
    lip_mask = _region_mask(landmarks, LIPS_OUTER, h, w)
    skin_only = np.clip(skin_mask - eye_mask - lip_mask, 0, 1)

    # Skin: smooth + tone equalize
    s_sigma = max(1, int(50 * intensity))
    skin_proc = cv2.bilateralFilter(frame, d=7, sigmaColor=s_sigma, sigmaSpace=s_sigma)
    lab = cv2.cvtColor(skin_proc, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + (128 - lab[:, :, 0].mean()) * intensity * 0.3, 0, 255)
    skin_proc = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    # Eyes: contrast + sharpen
    elab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    clahe = cv2.createCLAHE(clipLimit=2.0 + intensity * 2.0, tileGridSize=(4, 4))
    elab[:, :, 0] = clahe.apply(elab[:, :, 0])
    eye_proc = cv2.cvtColor(elab, cv2.COLOR_LAB2BGR)
    blur = cv2.GaussianBlur(eye_proc, (0, 0), 3)
    eye_proc = np.clip(cv2.addWeighted(eye_proc, 1.0 + intensity * 0.5, blur, -intensity * 0.5, 0), 0, 255).astype(np.uint8)

    # Lips: saturation boost
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1.0 + intensity * 0.5), 0, 255)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * (1.0 + intensity * 0.15), 0, 255)
    lip_proc = cv2.bilateralFilter(cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR), d=5, sigmaColor=30, sigmaSpace=30)

    for proc, m in [(skin_proc, skin_only), (eye_proc, eye_mask), (lip_proc, lip_mask)]:
        m3 = m[:, :, None].astype(np.float32)
        result = (result.astype(np.float32) * (1 - m3) + proc.astype(np.float32) * m3)

    return np.clip(result, 0, 255).astype(np.uint8)


# ══════════════════════════════════════════════════════════════
# Filter 4: GAN-lite Enhancement
# ══════════════════════════════════════════════════════════════
def apply_gan_lite(frame: np.ndarray, landmarks: list, intensity: float = 0.5) -> np.ndarray:
    h, w = frame.shape[:2]
    xs = [l[0] * w for l in landmarks]
    ys = [l[1] * h for l in landmarks]
    pad = 0.2
    bw, bh = max(xs) - min(xs), max(ys) - min(ys)
    x1 = max(0, int(min(xs) - bw * pad))
    y1 = max(0, int(min(ys) - bh * pad))
    x2 = min(w, int(max(xs) + bw * pad))
    y2 = min(h, int(max(ys) + bh * pad))
    crop = frame[y1:y2, x1:x2].copy()
    if crop.size == 0:
        return frame

    sigma = max(1, int(80 * intensity))
    sm = cv2.bilateralFilter(crop, d=9, sigmaColor=sigma, sigmaSpace=sigma)
    sm = cv2.bilateralFilter(sm, d=9, sigmaColor=sigma, sigmaSpace=sigma)
    detail = cv2.detailEnhance(sm, sigma_s=10 + intensity * 20, sigma_r=0.15)

    lab = cv2.cvtColor(detail, cv2.COLOR_BGR2LAB).astype(np.float32)
    for ch in range(3):
        c = lab[:, :, ch]
        mean, std = c.mean(), c.std()
        if std > 0:
            lab[:, :, ch] = np.clip((c - mean) / std * 40 + 128, 0, 255)
    cn = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
    enhanced = cv2.addWeighted(detail, 0.6, cn, 0.4, 0)

    # GAN fingerprint pattern
    ch, cw = enhanced.shape[:2]
    freq = 8.0
    xg = np.linspace(0, 2 * np.pi * freq, cw)
    yg = np.linspace(0, 2 * np.pi * freq, ch)
    xx, yy = np.meshgrid(xg, yg)
    pattern = (np.sin(xx) * np.cos(yy) * intensity * 3)[:, :, None]
    enhanced = np.clip(enhanced.astype(np.float32) + pattern, 0, 255).astype(np.uint8)

    blended_crop = cv2.addWeighted(crop, 1.0 - intensity, enhanced, intensity, 0)

    # Paste back with elliptical mask
    fh, fw = y2 - y1, x2 - x1
    mask = np.zeros((fh, fw), dtype=np.float32)
    cv2.ellipse(mask, (fw // 2, fh // 2), (int(fw * 0.42), int(fh * 0.45)), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (31, 31), 10)[:, :, None] * intensity

    result = frame.copy()
    roi = result[y1:y2, x1:x2].astype(np.float32)
    result[y1:y2, x1:x2] = np.clip(roi * (1 - mask) + blended_crop.astype(np.float32) * mask, 0, 255).astype(np.uint8)
    return result


# ══════════════════════════════════════════════════════════════
# Public API
# ══════════════════════════════════════════════════════════════
FILTER_REGISTRY = {
    "mesh_warp": apply_mesh_warp,
    "freq_separation": apply_freq_separation,
    "semantic_seg": apply_semantic_seg,
    "gan_lite": apply_gan_lite,
}


def apply_beauty_filter(
    frame: np.ndarray,
    filter_type: str,
    intensity: float = 0.5,
) -> tuple[np.ndarray, bool]:
    """프레임에 뷰티 필터 적용.

    Returns:
        (filtered_frame, success) — success=False면 랜드마크 미검출.
    """
    if filter_type not in FILTER_REGISTRY:
        return frame, False

    landmarks = detect_landmarks(frame)
    if landmarks is None:
        return frame, False

    fn = FILTER_REGISTRY[filter_type]
    filtered = fn(frame, landmarks, intensity)
    return filtered, True
