"""
core/usage_notice.py — 사용 한계 고지 (2026-11-26, 상용화 하드닝 T5)

TruthLens 의 판정은 **판정 보조** 자료이며 단독 증거로 사용할 수 없다. 이 고지는
  * 판정을 담는 모든 API 응답(`usage_notice` 필드),
  * 생성되는 모든 보고서(PDF/HTML/Excel/Markdown/TXT)와 포렌식 보고서 내보내기(JSON·PDF·HTML)
에 반드시 포함된다. 문구는 이 모듈이 단일 출처다.
"""
from __future__ import annotations

from typing import Any, Dict

NOTICE_CODE = "DECISION_SUPPORT_ONLY"
NOTICE_KO = "판정 보조 — 단독 증거로 사용할 수 없음"
NOTICE_EN = "Decision support only — must not be used as sole evidence"
NOTICE_DETAIL_KO = (
    "본 결과는 자동화된 분석 도구가 산출한 판정 보조 자료입니다. 탐지 정확도는 공인 벤치마크로 검증되지 않았으며 "
    "오탐·미탐이 발생할 수 있습니다. 법적·징계·보도 등 중요한 결정의 단독 증거로 사용할 수 없으며, "
    "반드시 자격 있는 전문가의 검토와 다른 증거에 의한 보강이 필요합니다."
)
NOTICE_DETAIL_EN = (
    "This result is decision-support output of an automated analysis tool. Detection accuracy has not been "
    "validated on accredited benchmarks; false positives and false negatives occur. It must not be used as the "
    "sole evidence for legal, disciplinary, editorial or other consequential decisions, and requires review by a "
    "qualified expert and corroboration by other evidence."
)


def usage_notice() -> Dict[str, Any]:
    return {
        "code": NOTICE_CODE,
        "sole_evidence": False,
        "text": NOTICE_KO,
        "text_en": NOTICE_EN,
        "detail": NOTICE_DETAIL_KO,
        "detail_en": NOTICE_DETAIL_EN,
    }


def attach(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Add the notice to a dict response in place (and return it)."""
    if isinstance(payload, dict):
        payload["usage_notice"] = usage_notice()
    return payload


def notice_text(lang: str = "ko", detailed: bool = True) -> str:
    if str(lang).lower().startswith("en"):
        return f"{NOTICE_EN}. {NOTICE_DETAIL_EN}" if detailed else NOTICE_EN
    return f"[{NOTICE_KO}] {NOTICE_DETAIL_KO}" if detailed else NOTICE_KO


def notice_html() -> str:
    return (
        '<div class="usage-notice" data-notice-code="%s" style="border:2px solid #b45309;background:#fffbeb;'
        'color:#78350f;padding:10px 14px;margin:12px 0;border-radius:6px;font-size:13px;">'
        '<strong>%s</strong> / %s<br>%s</div>' % (NOTICE_CODE, NOTICE_KO, NOTICE_EN, NOTICE_DETAIL_KO)
    )
