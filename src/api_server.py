"""
api_server.py - FastAPI REST API Server

RESTful API for TruthLens DeepFake Detection System.
"""

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
import shutil

from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from loguru import logger

from api_models import (
    DetectionRequest,
    DetectionResponse,
    BatchDetectionRequest,
    BatchDetectionResponse,
    TaskStatusResponse,
    HealthCheckResponse,
    ModelsListResponse,
    ModelInfo,
    ComplianceReportRequest,
    ComplianceReportResponse,
    ErrorResponse,
    EvidenceItem,
    FusionScores
)
from api_tasks import get_task_queue, TaskStatus
from audit_logger import get_audit_logger
from ollama_client import get_ollama_manager


# Initialize FastAPI app
app = FastAPI(
    title="TruthLens DeepFake Detection API",
    description="Production-ready REST API for deepfake detection using multi-agent AI",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Upload directory
UPLOAD_DIR = Path("/tmp/deepfake_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Global instances (initialized on startup)
detector = None
task_queue = None
audit_logger = None
ollama_manager = None


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global detector, task_queue, audit_logger, ollama_manager

    logger.info("Starting TruthLens DeepFake Detection API...")

    # Initialize Ollama Manager
    try:
        ollama_manager = get_ollama_manager()
        logger.info("Ollama Manager initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Ollama Manager: {e}")

    # Initialize Audit Logger
    try:
        audit_logger = get_audit_logger()
        logger.info("Audit Logger initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Audit Logger: {e}")

    # Initialize Detector (lazy import to avoid circular dependencies)
    try:
        from main import TruthLensDeepfakeDetector
        detector = TruthLensDeepfakeDetector()
        logger.info("Detector initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Detector: {e}")
        logger.warning("API will run in limited mode without detector")

    # Initialize Task Queue
    def detector_factory():
        """Factory function to create detector instances"""
        from main import TruthLensDeepfakeDetector
        return TruthLensDeepfakeDetector()

    task_queue = get_task_queue(max_workers=4, detector_factory=detector_factory)
    await task_queue.start_workers()
    logger.info("Task Queue initialized and workers started")

    # Start cleanup background task
    asyncio.create_task(periodic_cleanup())

    logger.info("API startup complete")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    logger.info("Shutting down API...")

    if task_queue:
        await task_queue.stop_workers()

    logger.info("API shutdown complete")


async def periodic_cleanup():
    """Periodic cleanup of old tasks and files"""
    while True:
        await asyncio.sleep(3600)  # Run every hour

        try:
            if task_queue:
                await task_queue.cleanup_old_tasks(max_age_hours=24)
        except Exception as e:
            logger.error(f"Periodic cleanup error: {e}")


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """
    Health check endpoint

    Returns service health status and basic system information.
    """
    try:
        # Check Ollama connection
        ollama_status = "unknown"
        available_models = None

        if ollama_manager:
            try:
                model_info = ollama_manager.get_model_info()
                ollama_status = "connected"
                available_models = model_info
            except Exception as e:
                logger.warning(f"Ollama health check failed: {e}")
                ollama_status = "disconnected"

        # Check overall health
        if detector and ollama_status == "connected":
            status = "healthy"
        elif detector:
            status = "degraded"
        else:
            status = "unhealthy"

        return HealthCheckResponse(
            status=status,
            version="1.0.0",
            timestamp=datetime.now(),
            ollama_status=ollama_status,
            available_models=available_models,
            queue_size=task_queue.get_queue_size() if task_queue else 0
        )

    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return HealthCheckResponse(
            status="unhealthy",
            version="1.0.0",
            timestamp=datetime.now(),
            ollama_status="unknown",
            queue_size=0
        )


@app.post("/detect/upload", response_model=DetectionResponse)
async def detect_upload_file(
    file: UploadFile = File(...),
    media_type: str = Query(default="auto", description="Media type (auto, video, audio, image)"),
    user_id: Optional[str] = Query(default=None, description="User identifier"),
    enable_vlm: bool = Query(default=True, description="Enable VLM analysis"),
    enable_av_sync: bool = Query(default=True, description="Enable A/V sync analysis")
):
    """
    Upload and analyze a file synchronously

    This endpoint processes the file immediately and returns results when complete.
    Use `/detect/async` for long-running tasks.
    """
    if not detector:
        raise HTTPException(status_code=503, detail="Detector not available")

    task_id = str(uuid.uuid4())

    try:
        # Save uploaded file
        file_path = UPLOAD_DIR / f"{task_id}_{file.filename}"

        with open(file_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        logger.info(f"File uploaded: {file.filename} ({file.content_type})")

        # Run detection
        start_time = datetime.now()

        result = await detector.detect(
            media_path=str(file_path),
            media_type=media_type
        )

        end_time = datetime.now()
        processing_time = (end_time - start_time).total_seconds()

        # Convert evidence to Pydantic models (with safe fallback)
        evidence_items = []
        for ev in result.get('evidence', []):
            try:
                evidence_items.append(EvidenceItem(
                    type=ev.get('type', 'unknown'),
                    severity=ev.get('severity', 'MEDIUM'),
                    finding=ev.get('finding', ev.get('description', 'N/A')),
                    confidence=ev.get('confidence')
                ))
            except Exception:
                pass

        # Convert fusion scores (with safe defaults for missing modules)
        raw_scores = result.get('fusion_scores', {})
        fusion_scores = FusionScores(
            visual=raw_scores.get('visual'),
            audio=raw_scores.get('audio'),
            biological=raw_scores.get('biological'),
            av_sync=raw_scores.get('av_sync'),
            final=raw_scores.get('final', 0.5)
        )

        # Create response
        response = DetectionResponse(
            task_id=task_id,
            status="completed",
            verdict=result.get('verdict'),
            confidence=result.get('confidence'),
            fake_probability=raw_scores.get('final'),
            fusion_scores=fusion_scores,
            explanation=result.get('explanation'),
            evidence=evidence_items,
            processing_time=processing_time,
            created_at=start_time,
            completed_at=end_time,
            audit_record_id=result.get('audit_record_id')
        )

        # Cleanup file
        try:
            file_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete uploaded file: {e}")

        return JSONResponse(content=jsonable_encoder(response))

    except Exception as e:
        logger.error(f"Detection failed: {e}")

        # Cleanup file on error
        if file_path.exists():
            file_path.unlink()

        raise HTTPException(status_code=500, detail=f"Detection failed: {str(e)}")


@app.post("/detect/async", response_model=DetectionResponse)
async def detect_async(
    file: UploadFile = File(...),
    request: DetectionRequest = DetectionRequest()
):
    """
    Upload and analyze a file asynchronously

    The file is queued for processing and a task ID is returned immediately.
    Use `/detect/status/{task_id}` to check progress.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    try:
        # Generate a temporary ID for the file name
        temp_id = str(uuid.uuid4())

        # Save uploaded file
        file_path = UPLOAD_DIR / f"{temp_id}_{file.filename}"

        with open(file_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        logger.info(f"File uploaded for async processing: {file.filename}")

        # Enqueue task (returns the actual task_id used in the queue)
        task_id = await task_queue.enqueue(
            file_path=str(file_path),
            media_type=request.media_type,
            user_id=request.user_id,
            callback_url=str(request.callback_url) if request.callback_url else None,
            priority=request.priority,
            enable_vlm=request.enable_vlm,
            enable_av_sync=request.enable_av_sync
        )

        return DetectionResponse(
            task_id=task_id,
            status="queued",
            created_at=datetime.now()
        )

    except Exception as e:
        logger.error(f"Failed to enqueue task: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to enqueue task: {str(e)}")


@app.get("/detect/status/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """
    Get the status of an asynchronous detection task

    Returns current status, progress, and results if completed.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    status = await task_queue.get_task_status(task_id)

    if not status:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    # Convert result to DetectionResponse if completed
    result_response = None
    if status['status'] == 'completed' and status['result']:
        try:
            result = status['result']

            evidence_items = []
            for ev in result.get('evidence', []):
                try:
                    evidence_items.append(EvidenceItem(
                        type=ev.get('type', 'unknown'),
                        severity=ev.get('severity', 'MEDIUM'),
                        finding=ev.get('finding', ev.get('description', 'N/A')),
                        confidence=ev.get('confidence')
                    ))
                except Exception:
                    pass

            raw_scores = result.get('fusion_scores', {})
            fusion_scores = FusionScores(
                visual=raw_scores.get('visual'),
                audio=raw_scores.get('audio'),
                biological=raw_scores.get('biological'),
                av_sync=raw_scores.get('av_sync'),
                final=raw_scores.get('final', 0.5)
            )

            result_response = DetectionResponse(
                task_id=task_id,
                status="completed",
                verdict=result.get('verdict'),
                confidence=result.get('confidence'),
                fake_probability=raw_scores.get('final'),
                fusion_scores=fusion_scores,
                explanation=result.get('explanation'),
                evidence=evidence_items,
                processing_time=result.get('processing_time'),
                created_at=status['created_at'],
                completed_at=status['completed_at'],
                audit_record_id=result.get('audit_record_id')
            )
        except Exception as e:
            logger.error(f"Failed to convert task result: {e}")

    # Handle failed tasks
    error_msg = status.get('error_message')

    response = TaskStatusResponse(
        task_id=task_id,
        status=status['status'],
        progress=status['progress'],
        result=result_response,
        created_at=status['created_at'],
        updated_at=status.get('completed_at') or status['created_at']
    )
    return JSONResponse(content=jsonable_encoder(response))


@app.get("/models", response_model=ModelsListResponse)
async def list_models():
    """
    Get list of available models

    Returns information about LLM, VLM, and other models used by the system.
    """
    if not ollama_manager:
        raise HTTPException(status_code=503, detail="Ollama Manager not available")

    try:
        model_info = ollama_manager.get_model_info()

        models = []

        # LLM models
        for model_type, model_name in model_info.get('llm', {}).items():
            if model_name:
                models.append(ModelInfo(
                    model_type=f"llm_{model_type}",
                    model_name=model_name,
                    status="available"
                ))

        # VLM models
        for model_type, model_name in model_info.get('vlm', {}).items():
            if model_name:
                models.append(ModelInfo(
                    model_type=f"vlm_{model_type}",
                    model_name=model_name,
                    status="available"
                ))

        return ModelsListResponse(
            models=models,
            total=len(models)
        )

    except Exception as e:
        logger.error(f"Failed to list models: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list models: {str(e)}")


@app.post("/compliance/report", response_model=ComplianceReportResponse)
async def generate_compliance_report(request: ComplianceReportRequest):
    """
    Generate AI Basic Law compliance report for a specific date

    Returns audit statistics and compliance status.
    """
    if not audit_logger:
        raise HTTPException(status_code=503, detail="Audit Logger not available")

    try:
        report = audit_logger.generate_compliance_report(request.date)

        return ComplianceReportResponse(**report)

    except Exception as e:
        logger.error(f"Failed to generate compliance report: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate report: {str(e)}")


from pydantic import BaseModel as _BaseModel

class UrlDetectRequest(_BaseModel):
    url: str
    analysis_mode: str = "standard"


@app.post("/detect/url", response_model=DetectionResponse)
async def detect_url(req: UrlDetectRequest, background_tasks: BackgroundTasks):
    """
    Submit a URL (video/image) for deepfake detection.

    Downloads the media from the URL and queues it for analysis.
    Returns a task_id to poll via /detect/status/{task_id}.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    task_id = str(uuid.uuid4())
    logger.info(f"URL detection queued: {req.url} (mode={req.analysis_mode}, task_id={task_id})")

    # Pre-register the task so status polling returns immediately
    from api_tasks import Task, TaskPriority, TaskStatus as _TaskStatus
    pre_task = Task(
        task_id=task_id,
        file_path="",
        media_type="auto",
        user_id="url_detection",
        callback_url=None,
        priority=TaskPriority.NORMAL,
    )
    task_queue.tasks[task_id] = pre_task

    async def _download_and_enqueue():
        import httpx
        import re as _re
        try:
            url = req.url.strip()
            file_path = None

            _video_patterns = [
                r'(youtube\.com|youtu\.be)',
                r'(vimeo\.com|dailymotion\.com|tiktok\.com)',
                r'(instagram\.com/reel|twitter\.com/.*/video|x\.com/.*/video)',
            ]
            is_video_platform = any(_re.search(p, url) for p in _video_patterns)

            if is_video_platform:
                try:
                    import yt_dlp
                    output_template = str(UPLOAD_DIR / f"{task_id}_dl.%(ext)s")
                    ydl_opts = {
                        'outtmpl': output_template,
                        'format': 'best[height<=720][ext=mp4]/best[height<=720]/best',
                        'noplaylist': True,
                        'quiet': True,
                        'max_filesize': 500 * 1024 * 1024,
                    }
                    loop = asyncio.get_event_loop()
                    def _dl():
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            info = ydl.extract_info(url, download=True)
                            return ydl.prepare_filename(info)
                    downloaded = await asyncio.wait_for(loop.run_in_executor(None, _dl), timeout=300)
                    file_path = Path(downloaded)
                except Exception as e:
                    logger.error(f"yt-dlp download failed: {e}")
                    # Mark pre-registered task as failed
                    pre_task.status = _TaskStatus.FAILED
                    pre_task.error_message = str(e)
                    raise
            else:
                async with httpx.AsyncClient(follow_redirects=True, timeout=60) as client:
                    resp = await client.get(url)
                    resp.raise_for_status()
                from urllib.parse import urlparse
                ext = Path(urlparse(url).path).suffix or ".mp4"
                file_path = UPLOAD_DIR / f"{task_id}_dl{ext}"
                file_path.write_bytes(resp.content)

            if not file_path or not file_path.exists():
                raise FileNotFoundError("Download failed")

            # Update pre-registered task with actual file path and enqueue
            pre_task.file_path = str(file_path)
            await task_queue.enqueue(
                file_path=str(file_path),
                media_type="auto",
                user_id="url_detection",
                priority="normal",
                task_id=task_id,
            )
            logger.info(f"URL task enqueued: {task_id} -> {file_path}")
        except Exception as e:
            logger.error(f"URL detection failed for {req.url}: {e}")
            pre_task.status = _TaskStatus.FAILED
            pre_task.error_message = str(e)

    background_tasks.add_task(_download_and_enqueue)

    return JSONResponse(content=jsonable_encoder(DetectionResponse(
        task_id=task_id,
        status="queued",
        created_at=datetime.now()
    )))


@app.get("/queue/stats")
async def get_queue_stats():
    """
    Get task queue statistics

    Returns current queue status and processing statistics.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    stats = task_queue.get_statistics()
    return stats


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions"""
    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(ErrorResponse(
            error="HTTPException",
            message=exc.detail,
            timestamp=datetime.now()
        ))
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions"""
    logger.error(f"Unhandled exception: {exc}")

    return JSONResponse(
        status_code=500,
        content=jsonable_encoder(ErrorResponse(
            error="InternalServerError",
            message="An unexpected error occurred",
            detail=str(exc),
            timestamp=datetime.now()
        ))
    )


def _require_legacy_dev_flag(what: str) -> None:
    """2026-11-26 (secure by default): this legacy entry point has NO authentication and is not part of
    the sellable release (docs/RELEASE_SCOPE.md). It only starts when the operator opts in explicitly."""
    import os as _os
    import sys as _sys
    if _os.getenv("TRUTHLENS_DEV_ENABLE_LEGACY_UI", "0").strip().lower() not in ("1", "true", "yes"):
        _sys.stderr.write(
            f"[TruthLens] {what} is a legacy, UNAUTHENTICATED entry point and is disabled by default.\n"
            "Use the authenticated API (services/ai-core/src/api/server.py) and the React dashboard instead.\n"
            "For local development only: TRUTHLENS_DEV_ENABLE_LEGACY_UI=1 (binds to 127.0.0.1).\n")
        raise SystemExit(2)
    _sys.stderr.write(f"!!! [DEV] {what}: legacy UNAUTHENTICATED entry point enabled by "
                      "TRUTHLENS_DEV_ENABLE_LEGACY_UI=1 — never expose this to a network !!!\n")


if __name__ == "__main__":
    import uvicorn

    _require_legacy_dev_flag("legacy API server (src/api_server.py)")
    uvicorn.run(
        "api_server:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_level="info"
    )
