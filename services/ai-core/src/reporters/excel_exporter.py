"""Excel analytics exporter for TruthLens Rev2.0."""

import io
from datetime import datetime
from typing import AsyncIterator
from loguru import logger


async def export_analytics_data(start_date: str, end_date: str, export_format: str = "xlsx") -> io.BytesIO:
    """Export analysis history and model performance as Excel."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, numbers
    except ImportError:
        raise RuntimeError("openpyxl not installed")

    from core.database import async_session, AnalysisJob, AnalysisResult, ModelPerformance
    from sqlalchemy import select, func, and_

    start_dt = datetime.fromisoformat(start_date)
    end_dt = datetime.fromisoformat(end_date)

    wb = Workbook()

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2D3748", end_color="2D3748", fill_type="solid")

    # Sheet 1: Analysis Summary
    ws1 = wb.active
    ws1.title = "분석 요약"
    ws1.append(["날짜", "총 건수", "평균 신뢰도", "FAKE 건수", "REAL 건수", "UNCERTAIN 건수", "FAKE 비율(%)"])
    for cell in ws1[1]:
        cell.font = header_font
        cell.fill = header_fill

    async with async_session() as session:
        # Daily summary
        query = (
            select(
                func.date(AnalysisJob.created_at).label("date"),
                func.count().label("total"),
                func.avg(AnalysisJob.confidence_score).label("avg_confidence"),
                func.count().filter(AnalysisJob.verdict == "FAKE").label("fake_count"),
                func.count().filter(AnalysisJob.verdict == "REAL").label("real_count"),
                func.count().filter(AnalysisJob.verdict == "UNCERTAIN").label("uncertain_count"),
            )
            .where(and_(
                AnalysisJob.created_at >= start_dt,
                AnalysisJob.created_at <= end_dt,
                AnalysisJob.deleted_at.is_(None),
            ))
            .group_by(func.date(AnalysisJob.created_at))
            .order_by(func.date(AnalysisJob.created_at))
        )
        result = await session.execute(query)
        for row in result:
            total = row.total or 1
            ws1.append([
                str(row.date),
                row.total,
                f"{(row.avg_confidence or 0) * 100:.1f}",
                row.fake_count or 0,
                row.real_count or 0,
                row.uncertain_count or 0,
                f"{((row.fake_count or 0) / total) * 100:.1f}",
            ])

        # Sheet 2: Individual Results
        ws2 = wb.create_sheet("개별 분석 결과")
        ws2.append(["분석 ID", "파일명", "파일 유형", "판정", "신뢰도(%)", "처리시간(ms)", "분석일시"])
        for cell in ws2[1]:
            cell.font = header_font
            cell.fill = header_fill

        jobs_query = (
            select(AnalysisJob)
            .where(and_(
                AnalysisJob.created_at >= start_dt,
                AnalysisJob.created_at <= end_dt,
                AnalysisJob.deleted_at.is_(None),
            ))
            .order_by(AnalysisJob.created_at.desc())
        )
        jobs_result = await session.execute(jobs_query)
        for job in jobs_result.scalars():
            ws2.append([
                str(job.id),
                job.file_name,
                job.file_type,
                job.verdict or "-",
                f"{(job.confidence_score or 0) * 100:.1f}",
                job.processing_time_ms or "-",
                str(job.created_at)[:19] if job.created_at else "-",
            ])

        # Sheet 3: Model Performance
        ws3 = wb.create_sheet("모델 성능 추이")
        ws3.append(["모델명", "버전", "데이터셋", "정확도(%)", "F1", "ROC-AUC", "FPR(%)", "FNR(%)", "측정일"])
        for cell in ws3[1]:
            cell.font = header_font
            cell.fill = header_fill

        perf_query = select(ModelPerformance).order_by(ModelPerformance.recorded_at.desc()).limit(100)
        perf_result = await session.execute(perf_query)
        for mp in perf_result.scalars():
            ws3.append([
                mp.model_name,
                mp.model_version or "-",
                mp.dataset or "-",
                f"{(mp.accuracy or 0) * 100:.1f}",
                f"{mp.f1_score or 0:.4f}",
                f"{mp.roc_auc or 0:.4f}",
                f"{(mp.false_positive_rate or 0) * 100:.2f}",
                f"{(mp.false_negative_rate or 0) * 100:.2f}",
                str(mp.recorded_at)[:10] if mp.recorded_at else "-",
            ])

    # Auto-adjust column widths
    for ws in [ws1, ws2, ws3]:
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
