"""
mediapipe_compat.py - MediaPipe Solutions-to-Tasks API Compatibility Layer

Python 3.13+ drops the legacy mp.solutions API. This module provides a
FaceMesh-compatible wrapper around the new mp.tasks.python.vision.FaceLandmarker
so that existing detectors (biological_signal_detector, rppg_analyzer,
blink_analyzer, av_sync_analyzer) work without code changes.

Usage:
    from core.mediapipe_compat import create_face_mesh
    face_mesh = create_face_mesh()       # returns FaceMeshCompat or legacy FaceMesh
    results = face_mesh.process(rgb_frame)
    if results.multi_face_landmarks:
        lm = results.multi_face_landmarks[0].landmark[10]
        x, y = lm.x, lm.y
"""

import os
from pathlib import Path
from typing import Optional
from loguru import logger

import mediapipe as mp
import numpy as np

# Check which API is available
HAS_SOLUTIONS = hasattr(mp, 'solutions') and hasattr(getattr(mp, 'solutions', None), 'face_mesh')
HAS_TASKS = hasattr(mp, 'tasks')

# Default model path
_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
_MODEL_PATH = _MODEL_DIR / "face_landmarker.task"
_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"


def _ensure_model() -> str:
    """Download face_landmarker model if not present."""
    if _MODEL_PATH.exists():
        return str(_MODEL_PATH)
    _MODEL_DIR.mkdir(parents=True, exist_ok=True)
    import urllib.request
    logger.info(f"Downloading face_landmarker model to {_MODEL_PATH} ...")
    urllib.request.urlretrieve(_MODEL_URL, str(_MODEL_PATH))
    logger.info(f"Download complete ({_MODEL_PATH.stat().st_size} bytes)")
    return str(_MODEL_PATH)


# ---------------------------------------------------------------------------
# Compatibility wrappers that mimic mp.solutions.face_mesh output structure
# ---------------------------------------------------------------------------

class _LandmarkPoint:
    """Mimics mp.solutions.face_mesh landmark point with .x, .y, .z"""
    __slots__ = ('x', 'y', 'z')

    def __init__(self, x: float, y: float, z: float):
        self.x = x
        self.y = y
        self.z = z


class _FaceLandmarks:
    """Mimics a single face result with .landmark list (478 points)."""

    def __init__(self, landmarks_list):
        self.landmark = [
            _LandmarkPoint(lm.x, lm.y, lm.z) for lm in landmarks_list
        ]


class _FaceMeshResult:
    """Mimics mp.solutions.face_mesh process() return with .multi_face_landmarks"""

    def __init__(self, face_landmarks_list):
        if face_landmarks_list:
            self.multi_face_landmarks = [
                _FaceLandmarks(fl) for fl in face_landmarks_list
            ]
        else:
            self.multi_face_landmarks = None


class FaceMeshCompat:
    """
    Drop-in replacement for mp.solutions.face_mesh.FaceMesh using Tasks API.

    Supports the same interface:
        results = face_mesh.process(rgb_frame)
        results.multi_face_landmarks[0].landmark[idx].x
    """

    def __init__(self, static_image_mode=False, max_num_faces=1,
                 refine_landmarks=True, min_detection_confidence=0.5,
                 min_tracking_confidence=0.5):
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import (
            FaceLandmarker, FaceLandmarkerOptions, RunningMode,
        )

        model_path = _ensure_model()

        options = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=RunningMode.IMAGE,
            num_faces=max_num_faces,
            min_face_detection_confidence=min_detection_confidence,
            min_face_presence_confidence=min_tracking_confidence,
            min_tracking_confidence=min_tracking_confidence,
            output_face_blendshapes=False,
        )
        self._landmarker = FaceLandmarker.create_from_options(options)
        logger.info("FaceMeshCompat (Tasks API) initialized successfully")

    def process(self, rgb_frame: np.ndarray) -> _FaceMeshResult:
        """Process an RGB frame and return results compatible with solutions API."""
        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb_frame,
        )
        result = self._landmarker.detect(mp_image)

        if result.face_landmarks:
            return _FaceMeshResult(result.face_landmarks)
        return _FaceMeshResult(None)

    def close(self):
        """Release resources."""
        try:
            self._landmarker.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def create_face_mesh(static_image_mode=False, max_num_faces=1,
                     refine_landmarks=True, min_detection_confidence=0.5,
                     min_tracking_confidence=0.5):
    """
    Factory: returns legacy FaceMesh if available, otherwise FaceMeshCompat.

    All keyword arguments match mp.solutions.face_mesh.FaceMesh constructor.
    """
    if HAS_SOLUTIONS:
        logger.debug("Using legacy mp.solutions.face_mesh.FaceMesh")
        return mp.solutions.face_mesh.FaceMesh(
            static_image_mode=static_image_mode,
            max_num_faces=max_num_faces,
            refine_landmarks=refine_landmarks,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    if HAS_TASKS:
        logger.debug("Using FaceMeshCompat (Tasks API)")
        return FaceMeshCompat(
            static_image_mode=static_image_mode,
            max_num_faces=max_num_faces,
            refine_landmarks=refine_landmarks,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    raise ImportError("MediaPipe is not installed or has no usable API")
