"""
api_tasks.py - Asynchronous Task Queue

Manages background tasks for deepfake detection API.
"""

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import httpx
from loguru import logger


class TaskStatus(Enum):
    """Task status enumeration"""
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskPriority(Enum):
    """Task priority enumeration"""
    LOW = 0
    NORMAL = 1
    HIGH = 2


@dataclass
class Task:
    """Task data structure"""

    task_id: str
    file_path: str
    media_type: str
    user_id: Optional[str]
    callback_url: Optional[str]
    priority: TaskPriority
    enable_vlm: bool = True
    enable_av_sync: bool = True
    file_name: Optional[str] = None  # Display name (Video ID for URL downloads)

    # Status tracking
    status: TaskStatus = TaskStatus.QUEUED
    progress: float = 0.0
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None

    # Timestamps
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    def __lt__(self, other: 'Task') -> bool:
        """Compare tasks by priority for queue sorting"""
        # Higher priority value = higher priority
        return self.priority.value < other.priority.value


class TaskQueue:
    """Asynchronous task queue with priority support"""

    def __init__(self, max_workers: int = 4, detector_factory: Optional[Callable] = None):
        """
        Initialize Task Queue

        Args:
            max_workers: Maximum number of concurrent workers
            detector_factory: Function to create detector instances
        """
        self.max_workers = max_workers
        self.detector_factory = detector_factory

        # Task storage
        self.tasks: Dict[str, Task] = {}
        self.queue = asyncio.PriorityQueue()

        # Worker management
        self.workers: list = []
        self.running = False

        # Statistics
        self.total_processed = 0
        self.total_failed = 0

        logger.info(f"Task Queue initialized with {max_workers} workers")

    async def enqueue(
        self,
        file_path: str,
        media_type: str = "auto",
        user_id: Optional[str] = None,
        callback_url: Optional[str] = None,
        priority: str = "normal",
        enable_vlm: bool = True,
        enable_av_sync: bool = True,
        file_name: Optional[str] = None,
    ) -> str:
        """
        Add a new task to the queue

        Args:
            file_path: Path to the media file
            media_type: Type of media (video, audio, image, auto)
            user_id: User identifier
            callback_url: Callback URL for async notification
            priority: Task priority (low, normal, high)
            enable_vlm: Enable VLM analysis
            enable_av_sync: Enable A/V sync analysis

        Returns:
            Task ID
        """
        # Generate task ID
        task_id = str(uuid.uuid4())

        # Map priority string to enum
        priority_map = {
            "low": TaskPriority.LOW,
            "normal": TaskPriority.NORMAL,
            "high": TaskPriority.HIGH
        }
        task_priority = priority_map.get(priority.lower(), TaskPriority.NORMAL)

        # Create task
        task = Task(
            task_id=task_id,
            file_path=file_path,
            media_type=media_type,
            user_id=user_id,
            callback_url=callback_url,
            priority=task_priority,
            enable_vlm=enable_vlm,
            enable_av_sync=enable_av_sync,
            file_name=file_name,
        )

        # Store task
        self.tasks[task_id] = task

        # Add to queue (priority queue uses (priority, task) tuples)
        # Negate priority value so higher priority comes first
        await self.queue.put((-task_priority.value, task))

        logger.info(f"Task {task_id} enqueued with priority {priority}")
        return task_id

    async def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        Get status of a specific task

        Args:
            task_id: Task identifier

        Returns:
            Task status dictionary or None if not found
        """
        task = self.tasks.get(task_id)
        if not task:
            return None

        return {
            'task_id': task.task_id,
            'status': task.status.value,
            'progress': task.progress,
            'result': task.result,
            'error_message': task.error_message,
            'created_at': task.created_at,
            'started_at': task.started_at,
            'completed_at': task.completed_at
        }

    async def start_workers(self):
        """Start worker tasks"""
        if self.running:
            logger.warning("Workers already running")
            return

        self.running = True

        for i in range(self.max_workers):
            worker = asyncio.create_task(self._worker(i))
            self.workers.append(worker)

        logger.info(f"Started {self.max_workers} workers")

    async def stop_workers(self):
        """Stop all worker tasks"""
        self.running = False

        # Cancel all workers
        for worker in self.workers:
            worker.cancel()

        # Wait for workers to finish
        await asyncio.gather(*self.workers, return_exceptions=True)

        self.workers = []
        logger.info("All workers stopped")

    async def _worker(self, worker_id: int):
        """
        Worker coroutine that processes tasks from the queue

        Args:
            worker_id: Worker identifier
        """
        logger.info(f"Worker {worker_id} started")

        while self.running:
            try:
                # Get task from queue (with timeout to allow shutdown)
                try:
                    _, task = await asyncio.wait_for(
                        self.queue.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue

                # Process task
                await self._process_task(worker_id, task)

                # Mark queue task as done
                self.queue.task_done()

            except asyncio.CancelledError:
                logger.info(f"Worker {worker_id} cancelled")
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
                await asyncio.sleep(1)  # Prevent tight loop on errors

        logger.info(f"Worker {worker_id} stopped")

    async def _process_task(self, worker_id: int, task: Task):
        """
        Process a single task

        Args:
            worker_id: Worker identifier
            task: Task to process
        """
        logger.info(f"Worker {worker_id} processing task {task.task_id}")

        # Update task status
        task.status = TaskStatus.PROCESSING
        task.started_at = datetime.now()
        task.progress = 0.0

        try:
            # Check if detector factory is available
            if not self.detector_factory:
                raise ValueError("Detector factory not configured")

            # Create detector instance
            detector = self.detector_factory()

            # Update progress
            task.progress = 10.0

            # Start a background progress estimator that smoothly increments
            # while the actual detection runs
            progress_done = asyncio.Event()

            async def _estimate_progress():
                """Smoothly increment progress from 10→85 over ~60s while detection runs."""
                p = 10.0
                while not progress_done.is_set():
                    await asyncio.sleep(2)
                    if p < 85:
                        p = min(85, p + 3)
                        task.progress = p

            estimator = asyncio.create_task(_estimate_progress())

            # Run detection
            result = await detector.detect(
                media_path=task.file_path,
                media_type=task.media_type
            )

            # Stop progress estimator
            progress_done.set()
            await estimator
            task.progress = 90.0

            # Store result with original file name (prefer task.file_name for URL downloads)
            if "file_name" not in result:
                if task.file_name:
                    result["file_name"] = task.file_name
                else:
                    result["file_name"] = Path(task.file_path).name.split("_", 1)[-1] if "_" in Path(task.file_path).name else Path(task.file_path).name
            task.result = result
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now()
            task.progress = 100.0

            self.total_processed += 1

            logger.info(
                f"Task {task.task_id} completed: verdict={result.get('verdict')}, "
                f"confidence={result.get('confidence', 0):.2%}"
            )

            # Auto-generate PDF report on completion
            try:
                await self._auto_generate_report(task)
            except Exception as report_err:
                logger.warning(f"Auto report generation failed for {task.task_id}: {report_err}")

            # Send callback if configured
            if task.callback_url:
                await self._send_callback(task)

        except Exception as e:
            logger.error(f"Task {task.task_id} failed: {e}")

            task.status = TaskStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.now()

            self.total_failed += 1

    async def _auto_generate_report(self, task: Task):
        """Auto-generate PDF report when analysis completes."""
        import asyncio
        loop = asyncio.get_event_loop()

        def _generate():
            from reporters.report_generator import ReportGenerator

            result_data = task.result or {}
            job_id = task.task_id

            # Find the URL job_id that maps to this task
            # (imported lazily to avoid circular dependency)
            try:
                from api.server import _url_job_task_map, UPLOAD_DIR, PDF_REPORT_DIR
                url_job_id = next((jid for jid, tid in _url_job_task_map.items() if tid == task.task_id), task.task_id)
            except Exception:
                url_job_id = task.task_id
                UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
                PDF_REPORT_DIR = Path(__file__).resolve().parent.parent.parent.parent / "PDF-Report"

            class _AutoJobProxy:
                def __init__(self, jid, data):
                    self.id = jid
                    self.verdict = data.get("verdict", "UNCERTAIN")
                    self.confidence_score = data.get("confidence", 0.0)
                    self.file_name = data.get("file_name", "unknown")
                    self.created_at = datetime.now()
                    self.evidence = data.get("evidence", [])
                    self.explanation = data.get("explanation", "")
                    self.fusion_scores = data.get("fusion_scores", {})
                    self.details = data.get("details", {})
                    forensic = data.get("forensic_result", {})
                    self.file_hash = data.get("file_hash", forensic.get("hash_signatures", {}).get("sha256", "N/A"))

            generator = ReportGenerator()
            job_proxy = _AutoJobProxy(url_job_id, result_data)
            report_bytes = generator._generate_pdf(job_proxy, "ko")

            # Save to uploads/reports/
            report_dir = UPLOAD_DIR / "reports"
            report_dir.mkdir(exist_ok=True)
            (report_dir / f"{url_job_id}.pdf").write_bytes(report_bytes)

            # Save to PDF-Report/ with human-readable filename
            file_name = result_data.get("file_name", url_job_id[:12])
            safe_name = "".join(c if c.isalnum() or c in ".-_ " else "_" for c in file_name)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            pdf_path = PDF_REPORT_DIR / f"truthlens_{safe_name}_{timestamp}.pdf"
            PDF_REPORT_DIR.mkdir(exist_ok=True)
            pdf_path.write_bytes(report_bytes)

            logger.info(f"Auto-generated PDF report: {pdf_path}")

        await loop.run_in_executor(None, _generate)

    async def _send_callback(self, task: Task):
        """
        Send callback notification

        Args:
            task: Completed task
        """
        if not task.callback_url:
            return

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    task.callback_url,
                    json={
                        'task_id': task.task_id,
                        'status': task.status.value,
                        'result': task.result,
                        'completed_at': task.completed_at.isoformat() if task.completed_at else None
                    },
                    timeout=10.0
                )

                if response.status_code == 200:
                    logger.info(f"Callback sent successfully for task {task.task_id}")
                else:
                    logger.warning(
                        f"Callback failed for task {task.task_id}: "
                        f"status={response.status_code}"
                    )

        except Exception as e:
            logger.error(f"Failed to send callback for task {task.task_id}: {e}")

    def get_queue_size(self) -> int:
        """Get current queue size"""
        return self.queue.qsize()

    def get_statistics(self) -> Dict[str, Any]:
        """Get queue statistics"""
        total_tasks = len(self.tasks)
        queued = sum(1 for t in self.tasks.values() if t.status == TaskStatus.QUEUED)
        processing = sum(1 for t in self.tasks.values() if t.status == TaskStatus.PROCESSING)
        completed = sum(1 for t in self.tasks.values() if t.status == TaskStatus.COMPLETED)
        failed = sum(1 for t in self.tasks.values() if t.status == TaskStatus.FAILED)

        return {
            'total_tasks': total_tasks,
            'queued': queued,
            'processing': processing,
            'completed': completed,
            'failed': failed,
            'queue_size': self.get_queue_size(),
            'workers': len(self.workers),
            'total_processed': self.total_processed,
            'total_failed': self.total_failed
        }

    async def cleanup_old_tasks(self, max_age_hours: int = 24):
        """
        Clean up old completed/failed tasks

        Args:
            max_age_hours: Maximum age of tasks to keep (in hours)
        """
        now = datetime.now()
        tasks_to_remove = []

        for task_id, task in self.tasks.items():
            if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                age_hours = (now - task.created_at).total_seconds() / 3600

                if age_hours > max_age_hours:
                    tasks_to_remove.append(task_id)

                    # Clean up file if it still exists
                    if Path(task.file_path).exists():
                        try:
                            Path(task.file_path).unlink()
                        except Exception as e:
                            logger.error(f"Failed to delete file {task.file_path}: {e}")

        # Remove tasks
        for task_id in tasks_to_remove:
            del self.tasks[task_id]

        logger.info(f"Cleaned up {len(tasks_to_remove)} old tasks")


# Global task queue instance
_task_queue: Optional[TaskQueue] = None


def get_task_queue(
    max_workers: int = 4,
    detector_factory: Optional[Callable] = None
) -> TaskQueue:
    """
    Get or create global task queue instance

    Args:
        max_workers: Maximum number of concurrent workers
        detector_factory: Function to create detector instances

    Returns:
        TaskQueue singleton instance
    """
    global _task_queue
    if _task_queue is None:
        _task_queue = TaskQueue(max_workers, detector_factory)
    return _task_queue
