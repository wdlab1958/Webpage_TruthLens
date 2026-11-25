"""
forensic_report_tgd.py - T-GD 포렌식 리포트 생성

Module #40 T-GD 분석 결과를 포함한 법적 제출용 포렌식 보고서 생성.
국과수 포렌식 리포트 형식 JSON/PDF 출력.
"""

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List
from loguru import logger

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        PageBreak, HRFlowable
    )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

# Korean fonts
NANUM_GOTHIC_PATH = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
NANUM_GOTHIC_BOLD_PATH = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"


from core import usage_notice as _usage_notice


class TGDForensicReportGenerator:
    """T-GD 포렌식 리포트 생성기

    Module #40 분석 결과를 국과수 형식에 준하는
    법적 증거 보고서로 변환.
    """

    def __init__(self, output_dir: str = "./reports"):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._fonts_registered = False

    def _register_fonts(self):
        """한글 폰트 등록"""
        if self._fonts_registered or not REPORTLAB_AVAILABLE:
            return
        try:
            if Path(NANUM_GOTHIC_PATH).exists():
                pdfmetrics.registerFont(TTFont("NanumGothic", NANUM_GOTHIC_PATH))
            if Path(NANUM_GOTHIC_BOLD_PATH).exists():
                pdfmetrics.registerFont(TTFont("NanumGothicBold", NANUM_GOTHIC_BOLD_PATH))
            self._fonts_registered = True
        except Exception as e:
            logger.warning(f"Font registration failed: {e}")

    def generate_json_report(
        self,
        tgd_result: Dict[str, Any],
        media_path: str = "",
        analysis_id: str = "",
    ) -> Dict[str, Any]:
        """JSON 형식 포렌식 리포트 생성"""
        now = datetime.now(timezone.utc)
        report_id = analysis_id or f"TGD-{now.strftime('%Y%m%d%H%M%S')}"

        detection = tgd_result.get("detection", {})
        attribution = tgd_result.get("attribution", {})
        fusion = tgd_result.get("fusion", {})
        freq = tgd_result.get("frequency_artifacts", {})

        report = {
            "report_id": report_id,
            "report_type": "TGD_FORENSIC_ANALYSIS",
            "version": "1.0",
            "generated_at": now.isoformat(),
            "system": "TruthLens Module #40 (T-GD Enhanced Fingerprinter)",
            "media": {
                "path": str(media_path),
                "hash_sha256": self._compute_file_hash(media_path) if media_path else "",
            },
            "detection_analysis": {
                "verdict": "SYNTHETIC" if detection.get("is_synthetic") else "AUTHENTIC",
                "confidence": detection.get("confidence", 0),
                "raw_logit": detection.get("raw_logit", 0),
                "detection_time_ms": detection.get("detection_time_ms", 0),
                "method": "T-GD Dual-Head (ViT-L/CLIP backbone + Detection MLP)",
            },
            "attribution_analysis": {
                "attributed_model": attribution.get("attributed_model", "Unknown"),
                "model_family": attribution.get("model_family", "Unknown"),
                "attribution_confidence": attribution.get("confidence", 0),
                "top_k_candidates": attribution.get("top_k_candidates", []),
                "generation_artifacts": attribution.get("generation_artifacts", {}),
                "method": "T-GD Prototype-based Attribution (Cosine Similarity)",
            },
            "frequency_analysis": freq,
            "fusion_verdict": {
                "final_verdict": fusion.get("verdict", "UNCERTAIN"),
                "tgd_detection_confidence": fusion.get("tgd_detection_confidence", 0),
                "attributed_model": fusion.get("attributed_model", "Unknown"),
                "attributed_model_confidence": fusion.get("attributed_model_confidence", 0),
                "fusion_weights": fusion.get("details", {}).get("weights", {}),
            },
            "legal_evidence": {
                "legal_evidence_score": tgd_result.get("legal_evidence_score", 0),
                "report_ready": fusion.get("report_ready", False),
                "compliance": "한국 AI 기본법 제15조",
                "recommendation": self._les_recommendation(
                    tgd_result.get("legal_evidence_score", 0)
                ),
            },
            "adversarial_flags": tgd_result.get("adversarial_flags", []),
            "usage_notice": _usage_notice.usage_notice(),  # T5: 판정 보조 — 단독 증거로 사용할 수 없음
            "integrity": {
                "report_hash": "",  # 아래에서 계산
            },
        }

        # 보고서 무결성 해시
        report_str = json.dumps(report, sort_keys=True, ensure_ascii=False)
        report["integrity"]["report_hash"] = hashlib.sha256(
            report_str.encode()
        ).hexdigest()

        # 파일 저장
        output_path = self._output_dir / f"{report_id}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        logger.info(f"T-GD forensic JSON report saved: {output_path}")
        return report

    def generate_pdf_report(
        self,
        tgd_result: Dict[str, Any],
        media_path: str = "",
        analysis_id: str = "",
    ) -> Optional[str]:
        """PDF 형식 포렌식 리포트 생성"""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available — PDF generation skipped")
            return None

        self._register_fonts()

        now = datetime.now(timezone.utc)
        report_id = analysis_id or f"TGD-{now.strftime('%Y%m%d%H%M%S')}"
        output_path = self._output_dir / f"{report_id}.pdf"

        try:
            doc = SimpleDocTemplate(
                str(output_path),
                pagesize=A4,
                topMargin=20 * mm,
                bottomMargin=20 * mm,
                leftMargin=15 * mm,
                rightMargin=15 * mm,
            )

            styles = getSampleStyleSheet()
            font_name = "NanumGothic" if self._fonts_registered else "Helvetica"
            bold_font = "NanumGothicBold" if self._fonts_registered else "Helvetica-Bold"

            title_style = ParagraphStyle(
                "TGDTitle", parent=styles["Title"], fontName=bold_font, fontSize=18
            )
            heading_style = ParagraphStyle(
                "TGDHeading", parent=styles["Heading2"], fontName=bold_font, fontSize=14
            )
            body_style = ParagraphStyle(
                "TGDBody", parent=styles["Normal"], fontName=font_name, fontSize=10,
                leading=14
            )

            elements = []
            detection = tgd_result.get("detection", {})
            attribution = tgd_result.get("attribution", {})
            fusion = tgd_result.get("fusion", {})
            les = tgd_result.get("legal_evidence_score", 0)

            # Page 1: Cover
            elements.append(Spacer(1, 40 * mm))
            elements.append(Paragraph("TruthLens T-GD Forensic Report", title_style))
            elements.append(Spacer(1, 10 * mm))
            elements.append(Paragraph(
                f"Module #40: Transfer Learning for Generative Detection",
                heading_style
            ))
            elements.append(Spacer(1, 5 * mm))
            elements.append(Paragraph(f"Report ID: {report_id}", body_style))
            elements.append(Paragraph(f"Generated: {now.strftime('%Y-%m-%d %H:%M:%S UTC')}", body_style))
            elements.append(Paragraph(f"Media: {media_path or 'N/A'}", body_style))

            elements.append(PageBreak())

            # Page 2: Detection & Attribution Summary
            elements.append(Paragraph("1. Detection Analysis", heading_style))
            elements.append(Spacer(1, 3 * mm))

            det_data = [
                ["항목", "값"],
                ["판정", "SYNTHETIC" if detection.get("is_synthetic") else "AUTHENTIC"],
                ["신뢰도", f"{detection.get('confidence', 0):.1%}"],
                ["Raw Logit", f"{detection.get('raw_logit', 0):.4f}"],
                ["처리 시간", f"{detection.get('detection_time_ms', 0):.1f}ms"],
            ]
            det_table = Table(det_data, colWidths=[120, 300])
            det_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]),
            ]))
            elements.append(det_table)

            elements.append(Spacer(1, 8 * mm))
            elements.append(Paragraph("2. Attribution Analysis", heading_style))
            elements.append(Spacer(1, 3 * mm))

            attr_data = [
                ["항목", "값"],
                ["추정 모델", attribution.get("attributed_model", "Unknown")],
                ["모델 패밀리", attribution.get("model_family", "Unknown")],
                ["Attribution 신뢰도", f"{attribution.get('confidence', 0):.1%}"],
            ]
            for i, cand in enumerate(attribution.get("top_k_candidates", [])[:5]):
                attr_data.append([
                    f"Top-{i+1} 후보",
                    f"{cand.get('name', 'Unknown')} ({cand.get('score', 0):.1%})"
                ])

            attr_table = Table(attr_data, colWidths=[120, 300])
            attr_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]),
            ]))
            elements.append(attr_table)

            elements.append(PageBreak())

            # Page 3: Legal Evidence Score
            elements.append(Paragraph("3. Legal Evidence Score (LES)", heading_style))
            elements.append(Spacer(1, 3 * mm))

            les_data = [
                ["구성 요소", "점수", "최대"],
                ["탐지 확신도", f"{min(30, detection.get('confidence', 0) * 35):.1f}", "30"],
                ["출처 확신도", f"{min(35, attribution.get('confidence', 0) * 40):.1f}", "35"],
                ["모델 식별 마진", "—", "20"],
                ["다중 검출기 합의", "—", "15"],
                ["총점", f"{les:.1f}", "100"],
            ]
            les_table = Table(les_data, colWidths=[150, 120, 80])
            les_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#059669")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ECFDF5")),
            ]))
            elements.append(les_table)

            elements.append(Spacer(1, 5 * mm))
            submittable = "수사기관 제출 가능" if les >= 75 else "보강 자료 필요"
            elements.append(Paragraph(
                f"수사기관 제출 가능 여부: <b>{submittable}</b>",
                body_style
            ))
            elements.append(Spacer(1, 5 * mm))
            elements.append(Paragraph(
                "근거 법령: 한국 AI 기본법 제15조 (AI 시스템의 투명성 확보)",
                body_style
            ))

            # Page 4: Compliance
            elements.append(PageBreak())
            elements.append(Paragraph("4. AI 기본법 준수 사항", heading_style))
            elements.append(Spacer(1, 3 * mm))
            elements.append(Paragraph(
                "본 분석은 TruthLens Module #40 T-GD(Transfer Learning for Generative Detection) "
                "시스템에 의해 자동 수행되었으며, 다음 기준을 준수합니다:",
                body_style
            ))
            elements.append(Spacer(1, 3 * mm))

            compliance_items = [
                "모든 분석 결과에 XAI 시각화 및 설명 포함",
                "감사 로그에 SHA-256 해시 체인 무결성 보장",
                "분석 모델의 버전 및 설정 정보 기록",
                "법적 증거력 점수(LES) 정량 산출",
                "생성 모델 출처(Attribution) 추적 정보 포함",
            ]
            for item in compliance_items:
                elements.append(Paragraph(f"  - {item}", body_style))

            # T5: usage-limit notice (판정 보조 — 단독 증거로 사용할 수 없음)
            elements.append(Spacer(1, 6 * mm))
            elements.append(Paragraph(f"<b>{_usage_notice.NOTICE_KO}</b>", heading_style))
            elements.append(Paragraph(_usage_notice.NOTICE_DETAIL_KO, body_style))

            doc.build(elements)
            logger.info(f"T-GD forensic PDF report saved: {output_path}")
            return str(output_path)

        except Exception as e:
            logger.error(f"PDF report generation failed: {e}")
            return None

    @staticmethod
    def _compute_file_hash(file_path: str) -> str:
        """파일 SHA-256 해시 계산"""
        try:
            h = hashlib.sha256()
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(8192), b""):
                    h.update(chunk)
            return h.hexdigest()
        except Exception:
            return ""

    @staticmethod
    def _les_recommendation(les: float) -> str:
        if les >= 90:
            return "법적 증거력 최상 — 독립 증거로 활용 가능"
        elif les >= 75:
            return "법적 증거력 충분 — 수사기관 제출 가능"
        elif les >= 50:
            return "법적 증거력 보통 — 보강 자료 첨부 시 제출 가능"
        elif les >= 25:
            return "법적 증거력 부족 — 보조 증거 확보 권장"
        else:
            return "법적 증거력 매우 부족 — 추가 분석 필수"


# 싱글톤
_report_gen: Optional[TGDForensicReportGenerator] = None


def get_tgd_report_generator(output_dir: str = "./reports") -> TGDForensicReportGenerator:
    global _report_gen
    if _report_gen is None:
        _report_gen = TGDForensicReportGenerator(output_dir)
    return _report_gen
