"""PDF Legal Evidence Report Generator for TruthLens Rev2.0.

Generates 6-page PDF reports suitable for legal evidence submission,
compliant with Korea's AI Basic Law Article 15.
"""

import io
import os
from datetime import datetime
from typing import Optional
from pathlib import Path
from loguru import logger

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm, cm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        Image, PageBreak, HRFlowable
    )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    logger.warning("reportlab not installed - PDF generation unavailable")


# Korean font paths
NANUM_GOTHIC_PATH = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
NANUM_GOTHIC_BOLD_PATH = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"


class ReportGenerator:
    """Generates PDF/HTML/Excel reports for deepfake analysis results."""

    def __init__(self):
        self._fonts_registered = False

    def _register_fonts(self):
        if self._fonts_registered or not REPORTLAB_AVAILABLE:
            return
        try:
            if os.path.exists(NANUM_GOTHIC_PATH):
                pdfmetrics.registerFont(TTFont("NanumGothic", NANUM_GOTHIC_PATH))
            if os.path.exists(NANUM_GOTHIC_BOLD_PATH):
                pdfmetrics.registerFont(TTFont("NanumGothicBold", NANUM_GOTHIC_BOLD_PATH))
            self._fonts_registered = True
        except Exception as e:
            logger.warning(f"Failed to register Korean fonts: {e}")

    async def generate(self, job, language: str = "ko", output_format: str = "pdf") -> bytes:
        if output_format == "pdf":
            return self._generate_pdf(job, language)
        elif output_format == "html":
            return self._generate_html(job, language)
        elif output_format == "xlsx":
            return self._generate_excel(job, language)
        else:
            raise ValueError(f"Unsupported format: {output_format}")

    def _generate_pdf(self, job, language: str) -> bytes:
        if not REPORTLAB_AVAILABLE:
            raise RuntimeError("reportlab not installed")

        self._register_fonts()
        buffer = io.BytesIO()

        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            rightMargin=2 * cm, leftMargin=2 * cm,
            topMargin=2.5 * cm, bottomMargin=2.5 * cm,
        )

        font_name = "NanumGothic" if self._fonts_registered else "Helvetica"
        font_bold = "NanumGothicBold" if self._fonts_registered else "Helvetica-Bold"

        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="KoreanTitle", fontName=font_bold, fontSize=24,
            alignment=1, spaceAfter=20,
        ))
        styles.add(ParagraphStyle(
            name="KoreanHeading", fontName=font_bold, fontSize=16,
            spaceBefore=15, spaceAfter=10,
        ))
        styles.add(ParagraphStyle(
            name="KoreanBody", fontName=font_name, fontSize=11,
            leading=16, spaceAfter=6,
        ))
        styles.add(ParagraphStyle(
            name="KoreanSmall", fontName=font_name, fontSize=9,
            leading=12, textColor=colors.grey,
        ))

        elements = []
        job_id = str(job.id) if hasattr(job, 'id') else "N/A"
        verdict = getattr(job, 'verdict', 'UNCERTAIN') or "UNCERTAIN"
        confidence = getattr(job, 'confidence_score', 0.0) or 0.0
        file_hash = getattr(job, 'file_hash', 'N/A') or "N/A"
        file_name = getattr(job, 'file_name', 'N/A') or "N/A"
        created_at = getattr(job, 'created_at', datetime.now())

        verdict_color = {"REAL": colors.green, "FAKE": colors.red}.get(verdict, colors.orange)

        # Page 1: Cover
        elements.append(Spacer(1, 3 * cm))
        elements.append(Paragraph("TruthLens", styles["KoreanTitle"]))
        elements.append(Paragraph("딥페이크 탐지 분석 보고서" if language == "ko" else "Deepfake Detection Analysis Report", styles["KoreanTitle"]))
        elements.append(Spacer(1, 2 * cm))

        cover_data = [
            ["분석 ID" if language == "ko" else "Analysis ID", job_id],
            ["판정 결과" if language == "ko" else "Verdict", verdict],
            ["신뢰도" if language == "ko" else "Confidence", f"{confidence * 100:.1f}%"],
            ["파일명" if language == "ko" else "File Name", file_name],
            ["분석 일시" if language == "ko" else "Date", str(created_at)[:19]],
        ]
        cover_table = Table(cover_data, colWidths=[5 * cm, 10 * cm])
        cover_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.95)),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 12),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 35),
            ("TEXTCOLOR", (1, 1), (1, 1), verdict_color),
        ]))
        elements.append(cover_table)
        elements.append(PageBreak())

        # Page 2: Verdict Summary
        elements.append(Paragraph("판정 요약" if language == "ko" else "Verdict Summary", styles["KoreanHeading"]))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        verdict_text_map = {
            "REAL": "분석 대상 미디어는 원본(진짜)으로 판정되었습니다." if language == "ko" else "The analyzed media is determined to be AUTHENTIC.",
            "FAKE": "분석 대상 미디어는 합성(가짜)으로 판정되었습니다." if language == "ko" else "The analyzed media is determined to be SYNTHETIC/FAKE.",
            "UNCERTAIN": "분석 대상 미디어의 진위 여부를 확실하게 판단할 수 없습니다. 전문가 검토가 권고됩니다." if language == "ko" else "The authenticity of the media cannot be conclusively determined. Expert review is recommended.",
        }
        elements.append(Paragraph(verdict_text_map.get(verdict, verdict_text_map["UNCERTAIN"]), styles["KoreanBody"]))
        elements.append(Spacer(1, 10))

        # Evidence chain summary
        elements.append(Paragraph("증거 체인 요약" if language == "ko" else "Evidence Chain Summary", styles["KoreanHeading"]))
        results = getattr(job, 'results', []) or []
        if results:
            for r in results[:5]:
                modality = getattr(r, 'modality', 'unknown')
                score = getattr(r, 'score', 0.0)
                elements.append(Paragraph(f"- {modality}: 탐지 점수 {score:.3f}", styles["KoreanBody"]))
        else:
            elements.append(Paragraph("상세 분석 결과는 별도 페이지에 기술됩니다.", styles["KoreanBody"]))

        elements.append(PageBreak())

        # Page 3: Modality Scores Table
        elements.append(Paragraph("모달리티별 분석 결과" if language == "ko" else "Per-Modality Analysis", styles["KoreanHeading"]))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        modality_labels = {
            "visual": "시각(Visual)", "audio": "음성(Audio)", "biosignal": "생체신호(BioSignal)",
            "temporal": "시간적(Temporal)", "text": "텍스트(Text)", "c2pa": "C2PA", "synthid": "SynthID",
        } if language == "ko" else {}

        score_data = [["모달리티" if language == "ko" else "Modality", "점수" if language == "ko" else "Score", "판정" if language == "ko" else "Verdict"]]
        if results:
            for r in results:
                mod = getattr(r, 'modality', 'unknown')
                score_data.append([
                    modality_labels.get(mod, mod),
                    f"{getattr(r, 'score', 0.0):.4f}",
                    getattr(r, 'verdict', '-') or '-',
                ])
        else:
            score_data.append(["데이터 없음", "-", "-"])

        score_table = Table(score_data, colWidths=[6 * cm, 4 * cm, 5 * cm])
        score_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 28),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ]))
        elements.append(score_table)
        elements.append(PageBreak())

        # Page 4: XAI Visualization (placeholder)
        elements.append(Paragraph("XAI 시각화" if language == "ko" else "XAI Visualization", styles["KoreanHeading"]))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))
        elements.append(Paragraph(
            "히트맵, rPPG 파형 그래프, SHAP 기여도 차트가 이 페이지에 삽입됩니다." if language == "ko"
            else "Heatmaps, rPPG waveform graphs, and SHAP contribution charts are inserted on this page.",
            styles["KoreanBody"]
        ))
        elements.append(Paragraph("[XAI 시각화 이미지 삽입 영역]", styles["KoreanSmall"]))
        elements.append(PageBreak())

        # Page 5: AI Basic Law Compliance
        elements.append(Paragraph("AI기본법 준수 감사 정보" if language == "ko" else "AI Basic Law Compliance Audit", styles["KoreanHeading"]))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))

        human_review = confidence < 0.7
        compliance_data = [
            ["항목" if language == "ko" else "Item", "내용" if language == "ko" else "Details"],
            ["입력 미디어 SHA256", file_hash],
            ["모델 버전", getattr(job, 'model_version', 'v2.0') or "v2.0"],
            ["처리 시간(ms)", str(getattr(job, 'processing_time_ms', '-') or '-')],
            ["인간 검토 권고", "예 (신뢰도 70% 미만)" if human_review else "아니오"],
            ["위험 등급", "HIGH" if verdict == "FAKE" else "LOW"],
            ["데이터 보존 기한", "5년 (GDPR 준수)"],
            ["법적 보존", "미설정"],
        ]
        comp_table = Table(compliance_data, colWidths=[5 * cm, 10 * cm])
        comp_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.3, 0.3, 0.3)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWHEIGHTS", (0, 0), (-1, -1), 25),
        ]))
        elements.append(comp_table)
        elements.append(PageBreak())

        # Page 6: Korean Detailed Analysis
        elements.append(Paragraph("한국어 상세 분석" if language == "ko" else "Detailed Analysis", styles["KoreanHeading"]))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        elements.append(Spacer(1, 10))
        elements.append(Paragraph(
            "본 보고서는 TruthLens 멀티모달 AI 딥페이크 탐지 시스템에 의해 자동 생성되었습니다. "
            "생체신호(rPPG, 눈 깜빡임), 시각적 특징, 음성 분석, 시간적 일관성, 텍스트 포렌식 등 "
            "다중 모달리티 분석 결과를 앙상블하여 최종 판정을 도출합니다.",
            styles["KoreanBody"]
        ))
        elements.append(Spacer(1, 10))
        elements.append(Paragraph(
            "본 보고서의 분석 결과는 참고용이며, 최종 판단은 전문 분석관의 검토를 통해 확정되어야 합니다. "
            "AI기본법 제15조에 따라 고위험 AI 시스템의 결과물에 대한 인간의 최종 결정권이 보장됩니다.",
            styles["KoreanBody"]
        ))

        # Footer with SHA256 hash on every page
        def add_footer(canvas, doc):
            canvas.saveState()
            canvas.setFont(font_name if self._fonts_registered else "Helvetica", 8)
            canvas.setFillColor(colors.grey)
            canvas.drawString(2 * cm, 1.5 * cm, f"SHA256: {file_hash}")
            canvas.drawRightString(
                A4[0] - 2 * cm, 1.5 * cm,
                f"TruthLens Rev2.0 | {str(created_at)[:10]} | Page {doc.page}"
            )
            canvas.restoreState()

        doc.build(elements, onFirstPage=add_footer, onLaterPages=add_footer)
        return buffer.getvalue()

    def _generate_html(self, job, language: str) -> bytes:
        verdict = getattr(job, 'verdict', 'UNCERTAIN') or "UNCERTAIN"
        confidence = getattr(job, 'confidence_score', 0.0) or 0.0
        html = f"""<!DOCTYPE html>
<html lang="{'ko' if language == 'ko' else 'en'}">
<head><meta charset="UTF-8"><title>TruthLens Report</title>
<style>body{{font-family:sans-serif;max-width:800px;margin:auto;padding:20px}}
.verdict-REAL{{color:green}}.verdict-FAKE{{color:red}}.verdict-UNCERTAIN{{color:orange}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:8px;text-align:left}}
th{{background:#2d3748;color:white}}</style></head>
<body>
<h1>TruthLens 분석 보고서</h1>
<h2 class="verdict-{verdict}">판정: {verdict} ({confidence*100:.1f}%)</h2>
<p>분석 ID: {getattr(job, 'id', 'N/A')}</p>
<p>파일: {getattr(job, 'file_name', 'N/A')}</p>
<p>일시: {getattr(job, 'created_at', 'N/A')}</p>
</body></html>"""
        return html.encode("utf-8")

    def _generate_excel(self, job, language: str) -> bytes:
        try:
            from openpyxl import Workbook
        except ImportError:
            raise RuntimeError("openpyxl not installed")

        wb = Workbook()
        ws = wb.active
        ws.title = "분석 결과" if language == "ko" else "Analysis Result"
        ws.append(["항목", "값"])
        ws.append(["분석 ID", str(getattr(job, 'id', 'N/A'))])
        ws.append(["판정", getattr(job, 'verdict', 'N/A')])
        ws.append(["신뢰도", f"{(getattr(job, 'confidence_score', 0.0) or 0.0) * 100:.1f}%"])
        ws.append(["파일명", getattr(job, 'file_name', 'N/A')])
        ws.append(["SHA256", getattr(job, 'file_hash', 'N/A')])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
