"""
legal_evidence_scorer.py - 법적 증거력 점수(LES) 산출 모듈

Module #40 T-GD의 LES(Legal Evidence Score) 산출.
국과수 포렌식 보고서 요건 참조, 수사기관 제출 기준 LES >= 75점 권장.

점수 구성:
  1. Detection 확신도 (최대 30점)
  2. Attribution 확신도 (최대 35점)
  3. Top-1 vs Top-2 마진 (최대 20점)
  4. 다중 검출기 합의 (최대 15점)
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class LESBreakdown:
    """LES 점수 구성 상세"""
    total_score: float = 0.0
    detection_score: float = 0.0  # max 30
    attribution_score: float = 0.0  # max 35
    margin_score: float = 0.0  # max 20
    consensus_score: float = 0.0  # max 15
    is_submittable: bool = False  # >= 75점
    recommendation: str = ""
    details: Dict[str, Any] = field(default_factory=dict)


class LegalEvidenceScorer:
    """법적 증거력 점수(LES) 산출기

    한국 AI 기본법 제15조 준수 기준 적용.
    수사기관 제출 가능 여부 판정.
    """

    # 점수 구간별 권장사항
    RECOMMENDATIONS = {
        (0, 25): "법적 증거력 매우 부족 — 추가 분석 필수",
        (25, 50): "법적 증거력 부족 — 보조 증거 확보 권장",
        (50, 75): "법적 증거력 보통 — 보강 자료 첨부 시 제출 가능",
        (75, 90): "법적 증거력 충분 — 수사기관 제출 가능",
        (90, 101): "법적 증거력 최상 — 독립 증거로 활용 가능",
    }

    def calculate(
        self,
        detection_result: Dict[str, Any],
        attribution_result: Dict[str, Any],
        cross_module_results: Optional[List[Dict[str, Any]]] = None,
    ) -> LESBreakdown:
        """LES 종합 점수 산출

        Args:
            detection_result: T-GD Detection Head 결과
            attribution_result: T-GD Attribution Head 결과
            cross_module_results: 기존 Module #01~#39 분석 결과 리스트

        Returns:
            LESBreakdown 상세 점수
        """
        breakdown = LESBreakdown()

        # 1. Detection 확신도 (최대 30점)
        det_conf = float(detection_result.get("confidence", 0.0))
        breakdown.detection_score = min(30.0, det_conf * 35.0)

        # 2. Attribution 확신도 (최대 35점)
        attr_conf = float(attribution_result.get("confidence", 0.0))
        breakdown.attribution_score = min(35.0, attr_conf * 40.0)

        # 3. Top-1 vs Top-2 마진 (최대 20점)
        top_k = attribution_result.get("top_k_candidates", [])
        if len(top_k) >= 2:
            top1 = float(top_k[0].get("score", 0))
            top2 = float(top_k[1].get("score", 0))
            margin = top1 - top2
            breakdown.margin_score = min(20.0, margin * 50.0)
        elif len(top_k) == 1:
            breakdown.margin_score = 15.0

        # 4. 다중 검출기 합의 (최대 15점)
        if cross_module_results:
            consensus = sum(
                1 for m in cross_module_results
                if m.get("is_synthetic") or m.get("fake_probability", 0) > 0.5
            )
            total = len(cross_module_results)
            if total > 0:
                breakdown.consensus_score = (consensus / total) * 15.0

        # 총점
        breakdown.total_score = round(min(100.0, max(0.0,
            breakdown.detection_score
            + breakdown.attribution_score
            + breakdown.margin_score
            + breakdown.consensus_score
        )), 2)

        # 제출 가능 여부
        breakdown.is_submittable = breakdown.total_score >= 75.0

        # 권장사항
        for (lo, hi), rec in self.RECOMMENDATIONS.items():
            if lo <= breakdown.total_score < hi:
                breakdown.recommendation = rec
                break

        breakdown.details = {
            "detection_confidence": det_conf,
            "attribution_confidence": attr_conf,
            "top_k_count": len(top_k),
            "cross_module_count": len(cross_module_results) if cross_module_results else 0,
        }

        logger.info(
            f"LES calculated: {breakdown.total_score:.1f}/100 "
            f"(det={breakdown.detection_score:.1f}, attr={breakdown.attribution_score:.1f}, "
            f"margin={breakdown.margin_score:.1f}, consensus={breakdown.consensus_score:.1f})"
        )

        return breakdown

    def generate_evidence_summary(self, breakdown: LESBreakdown, attribution: Dict) -> str:
        """법적 증거 요약문 생성 (한국어)"""
        model_name = attribution.get("attributed_model", "미특정")
        model_family = attribution.get("model_family", "미특정")
        confidence = attribution.get("confidence", 0)

        lines = [
            "=" * 60,
            "  TruthLens 법적 증거력 분석 보고서 (LES)",
            "=" * 60,
            "",
            f"  총 증거력 점수: {breakdown.total_score:.1f} / 100점",
            f"  수사기관 제출 가능: {'가능' if breakdown.is_submittable else '보강 필요'}",
            f"  권장사항: {breakdown.recommendation}",
            "",
            "  점수 구성 상세:",
            f"    [1] 탐지 확신도:    {breakdown.detection_score:5.1f} / 30점",
            f"    [2] 출처 확신도:    {breakdown.attribution_score:5.1f} / 35점",
            f"    [3] 모델 식별 마진: {breakdown.margin_score:5.1f} / 20점",
            f"    [4] 다중 합의:      {breakdown.consensus_score:5.1f} / 15점",
            "",
            "  모델 출처 분석:",
            f"    추정 생성 모델: {model_name}",
            f"    모델 패밀리:    {model_family}",
            f"    Attribution 신뢰도: {confidence:.1%}",
            "",
            "  근거 법령: 한국 AI 기본법 제15조",
            "=" * 60,
        ]
        return "\n".join(lines)


# 싱글톤
_scorer_instance: Optional[LegalEvidenceScorer] = None


def get_legal_evidence_scorer() -> LegalEvidenceScorer:
    global _scorer_instance
    if _scorer_instance is None:
        _scorer_instance = LegalEvidenceScorer()
    return _scorer_instance
