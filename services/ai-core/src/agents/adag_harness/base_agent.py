"""
ADAG Agent Harness — Base Agent Interface

보고서 §3.1: 공통 에이전트 인터페이스 (BaseADAGAgent)
모든 ADAG 모듈은 Harness가 제어할 수 있는 표준 인터페이스를 준수한다.
"""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class AttackPayload:
    """공격 페이로드 — Harness가 Agent에 전달하는 입력."""
    media_path: str
    media_type: str = "auto"                       # "image" | "video" | "text" | "auto"
    params: Dict[str, Any] = field(default_factory=dict)
    text_content: Optional[str] = None             # TextHumanizer 전용
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    seed: int = 42                                 # 재현성 보장 시드
    max_frames: int = 150                          # 영상 프레임 상한
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AgentResult:
    """에이전트 실행 결과."""
    agent_name: str
    run_id: str
    success: bool
    original_path: str
    adversarial_path: Optional[str] = None
    attack_duration_sec: float = 0.0
    quality_metrics: Dict[str, float] = field(default_factory=dict)   # SSIM, PSNR, QDI
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "run_id": self.run_id,
            "success": self.success,
            "original_path": self.original_path,
            "adversarial_path": self.adversarial_path,
            "attack_duration_sec": round(self.attack_duration_sec, 3),
            "quality_metrics": self.quality_metrics,
            "error": self.error,
            "metadata": self.metadata,
        }


_VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".m4v")
_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tiff")
_TEXT_EXT = (".txt", ".md", ".json", ".csv")


def detect_media_type_from_path(path: str) -> str:
    """확장자로 미디어 타입을 판정한다. 알 수 없으면 'unknown' (video 로 추정하지 않는다 — fail-closed)."""
    from pathlib import Path as _P
    ext = _P(path or "").suffix.lower()
    if ext in _VIDEO_EXT:
        return "video"
    if ext in _IMAGE_EXT:
        return "image"
    if ext in _TEXT_EXT:
        return "text"
    return "unknown"


def resolve_media_type(payload: "AttackPayload") -> str:
    """payload 의 실제 미디어 타입: 명시값 > text_content > 경로 확장자."""
    if payload.media_type and payload.media_type != "auto":
        return payload.media_type
    if payload.text_content:
        return "text"
    return detect_media_type_from_path(payload.media_path)


@dataclass
class HarnessResult:
    """Harness 전체 실행 결과 (공격 + SUT 탐지 + 평가)."""
    run_id: str
    status: str                                     # "done" | "partial" | "failed" | "timeout" | "error"
    mode: str = "single"                            # "single" | "composite" | "regression"
    agent_results: List[AgentResult] = field(default_factory=list)
    original_detection: Dict[str, Any] = field(default_factory=dict)
    adversarial_detection: Optional[Dict[str, Any]] = field(default_factory=dict)
    evaluation: Dict[str, Any] = field(default_factory=dict)
    duration_sec: float = 0.0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "mode": self.mode,
            "agent_results": [r.to_dict() for r in self.agent_results],
            "original_detection": self.original_detection,
            "adversarial_detection": self.adversarial_detection,
            "evaluation": self.evaluation,
            "duration_sec": round(self.duration_sec, 3),
            "error": self.error,
        }


class BaseADAGAgent(ABC):
    """
    ADAG 에이전트 추상 기반 클래스.

    보고서 §3.1 — 각 ADAG 모듈은 이 인터페이스를 상속하여
    Harness Runner가 동일한 프로토콜로 제어할 수 있도록 한다.
    """

    name: str = "base"
    module_id: str = "BASE"                         # "BSI" | "GFD" | "TM" | "TH"
    media_types: List[str] = ["video"]              # 지원 미디어 타입
    target_agent: str = "Unknown"                   # 타겟 TruthLens 탐지 에이전트

    @abstractmethod
    def attack(self, payload: AttackPayload) -> AgentResult:
        """적대적 공격 실행 — 공격된 미디어를 생성한다."""

    @abstractmethod
    def get_config(self) -> Dict[str, Any]:
        """현재 에이전트 설정 반환 (추적 로그용)."""

    def validate_payload(self, payload: AttackPayload) -> bool:
        """페이로드 미디어 타입 검증 (FIX-02: 'auto' 도 실제 타입을 해석해 대조한다)."""
        return resolve_media_type(payload) in self.media_types
