"""
Module #39 — Model Fingerprinter State Definitions

LangGraph State 확장 (§3.2): 기존 TruthLensState에 fingerprint_result 필드 추가.
기존 필드를 절대 수정하지 않는다.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum


class GenerativeModel(str, Enum):
    SORA = "sora"
    KLING = "kling"
    RUNWAY_GEN4 = "runway_gen4"
    SDXL = "stable_diffusion_xl"
    PIKA = "pika"
    # Auto-learned models (expanded via profile auto-expansion)
    MIDJOURNEY = "midjourney"
    DALLE3 = "dalle3"
    FLUX = "flux"
    STABLE_VIDEO = "stable_video_diffusion"
    DEEPFACELAB = "deepfacelab"
    FACESWAP = "faceswap"
    WAV2LIP = "wav2lip"
    UNKNOWN = "unknown"

    @classmethod
    def _missing_(cls, value):
        """Allow dynamic model names not in enum — maps to UNKNOWN with value preserved."""
        obj = str.__new__(cls, value)
        obj._name_ = value.upper().replace("-", "_").replace(" ", "_")
        obj._value_ = value
        return obj


@dataclass
class FingerprintResult:
    attributed_model: GenerativeModel = GenerativeModel.UNKNOWN
    confidence: float = 0.0
    forgery_risk: float = 0.0
    is_reliable: bool = False           # forgery_risk < 0.5 and confidence > 0.6
    model_scores: Dict[str, float] = field(default_factory=dict)
    noise_residual_hash: str = ""
    freq_anomaly_detected: bool = False
    temporal_drift_score: float = 0.0
    evidence_layers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "attributed_model": self.attributed_model.value,
            "confidence": round(self.confidence, 4),
            "forgery_risk": round(self.forgery_risk, 4),
            "is_reliable": self.is_reliable,
            "model_scores": {k: round(v, 4) for k, v in self.model_scores.items()},
            "noise_residual_hash": self.noise_residual_hash,
            "freq_anomaly_detected": self.freq_anomaly_detected,
            "temporal_drift_score": round(self.temporal_drift_score, 4),
            "evidence_layers": self.evidence_layers,
            "disclaimer": "핑거프린팅 결과는 보조 신호입니다. forgery_risk 확인 필요.",
        }
