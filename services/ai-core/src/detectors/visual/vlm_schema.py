"""
detectors/visual/vlm_schema.py — Phase 1-5 구조화 출력 스키마

VLM 프레임 분석 응답은 이 JSON Schema 로 제약된다 (Ollama `format`).
파싱 실패 = 해당 프레임 FAILED (자유서술 정규식 추정으로 점수를 만들지 않는다, H-02).
"""
from typing import Any, Dict

_CATEGORY = {
    "type": "object",
    "properties": {
        "score": {"type": "number", "minimum": 0, "maximum": 10},
        "description": {"type": "string"},
    },
    "required": ["score", "description"],
}

VLM_CATEGORIES = [
    "face_anomalies",
    "lighting_inconsistencies",
    "texture_artifacts",
    "anatomical_issues",
    "compression_artifacts",
]

VLM_FRAME_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        **{k: _CATEGORY for k in VLM_CATEGORIES},
        "overall_suspicion": {"type": "number", "minimum": 0, "maximum": 10},
        "summary": {"type": "string"},
    },
    "required": VLM_CATEGORIES + ["overall_suspicion", "summary"],
}


def validate_frame_result(result: Dict[str, Any]) -> bool:
    """Strict structural check used after json.loads (no coercion from prose)."""
    if not isinstance(result, dict):
        return False
    for k in VLM_CATEGORIES:
        cat = result.get(k)
        if not isinstance(cat, dict):
            return False
        try:
            s = float(cat.get("score"))
        except Exception:
            return False
        if not (0.0 <= s <= 10.0):
            return False
    try:
        o = float(result.get("overall_suspicion"))
    except Exception:
        return False
    return 0.0 <= o <= 10.0
