"""
TruthLens Module #39 — Model Fingerprinter

생성 AI 모델(Sora, Kling, RunwayGen4, SDXL, Pika)의 고유 통계적 흔적을 분석하여
콘텐츠의 생성 모델을 귀속하는 Attribution Layer.
"""

from .model_fingerprinter import ModelFingerprinter
from .state import FingerprintResult, GenerativeModel

__all__ = ["ModelFingerprinter", "FingerprintResult", "GenerativeModel"]
