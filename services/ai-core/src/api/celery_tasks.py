"""Celery task definitions for TruthLens async processing."""

import os
import time
import uuid
import hashlib
import json
from datetime import datetime, timedelta
from typing import Optional
from loguru import logger

from core.celery_app import app


TERMINAL_JOB_STATUSES = ("DONE", "FAILED", "CANCELLED")


@app.task(bind=True, name="api.celery_tasks.analyze_media_task", queue="analysis",
          max_retries=2, default_retry_delay=30)
def analyze_media_task(self, job_id: str, file_path: str, options: dict = None):
    """Main analysis task - runs the full detection pipeline.

    F3 (formal/findings.json, fixed 2026-11-26) — retry/redelivery safety:
      * job status is monotonic: PENDING → PROCESSING → DONE | FAILED. A retryable failure keeps the
        job in PROCESSING (error_message records the attempt); FAILED is written only when no retry
        is left, so FAILED → DONE can no longer happen.
      * the task is idempotent per job: a job that is already terminal is not analysed again, and the
        result rows / ANALYSIS_COMPLETE audit row are written at most once (task_acks_late redelivery
        or a retry after a post-commit failure used to append duplicates).
    """
    import asyncio
    from core.database import async_session, AnalysisJob, AnalysisResult, AuditLog

    options = options or {}

    def update_progress(progress: int, step: str):
        try:
            self.update_state(state="PROGRESS", meta={"progress": progress, "step": step})
        except Exception:
            pass
        try:
            import redis as sync_redis
            r = sync_redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)
            r.setex(f"progress:{job_id}", 3600, json.dumps({"progress": progress, "step": step}))
        except Exception:
            pass

    async def claim_job():
        """Return the stored terminal outcome if the job is already finished, else mark PROCESSING."""
        async with async_session() as session:
            job = await session.get(AnalysisJob, uuid.UUID(job_id))
            if job is None:
                return None
            if job.status in TERMINAL_JOB_STATUSES:
                return {"job_id": job_id, "status": job.status, "verdict": job.verdict,
                        "confidence": job.confidence_score,
                        "processing_time_ms": job.processing_time_ms, "deduplicated": True}
            job.status = "PROCESSING"
            await session.commit()
            return None

    try:
        already = asyncio.run(claim_job())
    except Exception as e:  # DB unreachable: let the normal retry path handle it below
        logger.warning(f"Job {job_id}: could not read job state before analysis: {e}")
        already = None
    if already is not None:
        logger.warning(f"Job {job_id} is already {already['status']} — duplicate delivery/retry ignored")
        return already

    try:
        update_progress(5, "Initializing pipeline")

        # Import the detector
        from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
        detector = TruthLensDeepfakeDetector()

        update_progress(10, "Preprocessing")

        # Run analysis — pass options (analysis_mode) to detector
        start_time = time.time()
        result = asyncio.run(detector.detect(file_path, options=options))

        processing_time_ms = int((time.time() - start_time) * 1000)
        update_progress(90, "Analysis complete")

        # Save to database
        async def save_results():
            from sqlalchemy import select
            async with async_session() as session:
                job = await session.get(AnalysisJob, uuid.UUID(job_id))
                if not job:
                    return
                if job.status in TERMINAL_JOB_STATUSES:
                    # another delivery finished first — never overwrite a terminal state
                    logger.warning(f"Job {job_id} already {job.status}; result of this attempt not saved")
                    return
                job.status = "DONE"
                job.verdict = result.get("verdict", "UNCERTAIN")
                job.confidence_score = result.get("confidence", 0.0)
                job.processing_time_ms = processing_time_ms
                job.model_version = result.get("model_version", "v2.0")
                job.error_message = None

                # Save per-modality results
                for modality, data in result.get("modality_scores", {}).items():
                    ar = AnalysisResult(
                        job_id=job.id,
                        modality=modality,
                        score=data.get("score", 0.0),
                        verdict=data.get("verdict"),
                        evidence=data.get("evidence", {}),
                        processing_time_ms=data.get("processing_time_ms"),
                    )
                    session.add(ar)

                # Audit log — exactly one ANALYSIS_COMPLETE row per job
                existing = (await session.execute(
                    select(AuditLog).where(AuditLog.job_id == job.id,
                                           AuditLog.action == "ANALYSIS_COMPLETE"))).scalars().first()
                if existing is None:
                    audit = AuditLog(
                        job_id=job.id,
                        user_id=job.user_id,
                        action="ANALYSIS_COMPLETE",
                        input_media_hash=job.file_hash,
                        verdict=job.verdict,
                        confidence=job.confidence_score,
                        risk_level=result.get("risk_level", "MEDIUM"),
                        human_review_required=job.confidence_score < 0.7 if job.confidence_score else True,
                        model_version=job.model_version,
                        processing_node=os.getenv("HOSTNAME", "worker-1"),
                        data_retention_until=datetime.utcnow() + timedelta(days=365 * 5),
                    )
                    session.add(audit)
                await session.commit()

        asyncio.run(save_results())

        update_progress(95, "Saved to database")
        return {
            "job_id": job_id,
            "verdict": result.get("verdict"),
            "confidence": result.get("confidence"),
            "processing_time_ms": processing_time_ms,
        }

    except Exception as exc:
        retries_done = int(getattr(self.request, "retries", 0) or 0)
        max_retries = self.max_retries if self.max_retries is not None else 0
        will_retry = retries_done < max_retries
        logger.error(f"Analysis task failed for job {job_id} "
                     f"(attempt {retries_done + 1}/{max_retries + 1}, retry={will_retry}): {exc}")
        try:
            async def mark_attempt_failed():
                async with async_session() as session:
                    job = await session.get(AnalysisJob, uuid.UUID(job_id))
                    if job and job.status not in TERMINAL_JOB_STATUSES:
                        # FAILED is terminal: only written when no retry is left (monotonic status)
                        job.status = "PROCESSING" if will_retry else "FAILED"
                        job.error_message = (f"attempt {retries_done + 1} failed, retrying: {exc}"
                                             if will_retry else str(exc))
                        await session.commit()
            asyncio.run(mark_attempt_failed())
        except Exception:
            pass
        if will_retry:
            raise self.retry(exc=exc)
        raise


@app.task(bind=True, name="api.celery_tasks.generate_report_task", queue="reports")
def generate_report_task(self, job_id: str, language: str = "ko", report_format: str = "pdf"):
    """Generate analysis report (PDF, Excel, HTML)."""
    logger.info(f"Generating {report_format} report for job {job_id} in {language}")

    try:
        import asyncio
        from core.database import async_session, AnalysisJob, AnalysisResult
        from reporters.report_generator import ReportGenerator

        async def generate():
            async with async_session() as session:
                job = await session.get(AnalysisJob, uuid.UUID(job_id))
                if not job:
                    raise ValueError(f"Job {job_id} not found")

                generator = ReportGenerator()
                report_bytes = await generator.generate(
                    job=job,
                    language=language,
                    output_format=report_format,
                )

                # Save to MinIO
                from core.minio_client import get_storage_client, BUCKET_REPORTS
                storage = get_storage_client()
                ext = report_format
                object_name = f"{job_id}/report.{ext}"
                content_type = {
                    "pdf": "application/pdf",
                    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "html": "text/html",
                }.get(ext, "application/octet-stream")

                storage_path = storage.upload_bytes(
                    BUCKET_REPORTS, object_name, report_bytes, content_type
                )
                return {"storage_path": storage_path, "format": report_format}

        return asyncio.run(generate())
    except Exception as exc:
        logger.error(f"Report generation failed for job {job_id}: {exc}")
        raise


@app.task(name="api.celery_tasks.notify_completion_task", queue="notifications")
def notify_completion_task(job_id: str, webhook_url: str = None, email: str = None):
    """Send completion notification via webhook or email."""
    logger.info(f"Sending notification for job {job_id}")

    if webhook_url:
        import httpx
        try:
            httpx.post(webhook_url, json={"job_id": job_id, "status": "DONE"}, timeout=10)
        except Exception as e:
            logger.error(f"Webhook notification failed: {e}")

    if email:
        logger.info(f"Email notification to {email} for job {job_id}")
        # Email sending via SMTP would go here


@app.task(name="api.celery_tasks.adag_auto_loop_task")
def adag_auto_loop_task():
    """ADAG Red/Blue team auto loop - runs daily at 2 AM."""
    logger.info("Starting ADAG auto loop")
    try:
        import asyncio
        from agents.adag_manager import ADAGManager, ADAGConfig
        config = ADAGConfig()
        manager = ADAGManager(config)
        asyncio.run(manager.run_auto_loop())
        logger.info("ADAG auto loop completed")
    except Exception as e:
        logger.error(f"ADAG auto loop failed: {e}")


@app.task(name="api.celery_tasks.db_backup_task")
def db_backup_task():
    """Daily PostgreSQL backup to MinIO."""
    import subprocess
    from core.minio_client import get_storage_client, BUCKET_BACKUPS

    db_url = os.getenv("DATABASE_URL", "")
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_file = f"/tmp/truthlens_backup_{timestamp}.sql"

    try:
        subprocess.run(
            ["pg_dump", db_url, "-f", backup_file],
            check=True, timeout=300,
        )
        storage = get_storage_client()
        storage.upload_file(BUCKET_BACKUPS, f"db/{timestamp}.sql", backup_file)
        os.remove(backup_file)
        logger.info(f"DB backup completed: {timestamp}")
    except Exception as e:
        logger.error(f"DB backup failed: {e}")


@app.task(name="api.celery_tasks.cleanup_expired_files_task")
def cleanup_expired_files_task():
    """Clean up expired upload files (G-55: was a no-op log line).

    Deletes files under UPLOAD_DIR older than UPLOAD_RETENTION_HOURS (default 72h).
    """
    from pathlib import Path
    upload_dir = Path(os.getenv("UPLOAD_DIR",
                                str(Path.home() / "ai_project/TruthLens/uploads")))
    retention_h = float(os.getenv("UPLOAD_RETENTION_HOURS", "72"))
    cutoff = time.time() - retention_h * 3600
    removed = 0
    freed = 0
    if upload_dir.exists():
        for f in upload_dir.iterdir():
            try:
                if f.is_file() and f.stat().st_mtime < cutoff:
                    freed += f.stat().st_size
                    f.unlink()
                    removed += 1
            except Exception as e:
                logger.warning(f"Cleanup skip {f}: {e}")
    logger.info(f"Cleaned up {removed} expired files ({freed/1e6:.1f} MB freed) from {upload_dir}")
    return {"removed": removed, "freed_bytes": freed}


@app.task(name="api.celery_tasks.reset_monthly_quotas_task")
def reset_monthly_quotas_task():
    """Reset monthly API usage quotas for all organizations."""
    import asyncio
    from core.database import async_session, Organization
    from sqlalchemy import update

    async def reset():
        async with async_session() as session:
            await session.execute(
                update(Organization).values(used_quota=0)
            )
            await session.commit()
            logger.info("Monthly quotas reset")

    asyncio.run(reset())
