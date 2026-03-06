"""TruthLens API Client for deepfake detection."""

import time
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, Union
from dataclasses import dataclass

import httpx


@dataclass
class AnalysisResult:
    """Analysis result from TruthLens API."""
    job_id: str
    verdict: str  # REAL, FAKE, UNCERTAIN
    confidence: float
    modality_scores: Dict[str, Any]
    evidence_chain: list
    explanation: str
    processing_time_ms: Optional[int] = None
    human_review_required: bool = False
    report_url: Optional[str] = None


@dataclass
class JobStatus:
    """Job status from TruthLens API."""
    job_id: str
    status: str  # PENDING, PROCESSING, DONE, FAILED
    progress: Optional[int] = None
    step: Optional[str] = None
    result: Optional[AnalysisResult] = None


class TruthLensClient:
    """
    TruthLens deepfake detection API client.

    Usage:
        client = TruthLensClient(api_key="your-key", base_url="http://your-server")
        result = client.analyze_file("video.mp4")
        print(result.verdict, result.confidence)
    """

    def __init__(self, api_key: str, base_url: str = "http://localhost:80",
                 timeout: int = 300):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"X-API-Key": api_key},
            timeout=timeout,
        )
        self._async_client = None

    def _get_async_client(self):
        if self._async_client is None:
            self._async_client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"X-API-Key": self.api_key},
                timeout=self.timeout,
            )
        return self._async_client

    def analyze_file(self, file_path: str, mode: str = "standard",
                     wait: bool = True, poll_interval: float = 2.0) -> Union[AnalysisResult, JobStatus]:
        """
        Analyze a file for deepfake detection.

        Args:
            file_path: Path to video/image/audio file
            mode: Analysis mode (rapid/standard/precise)
            wait: If True, wait for completion. If False, return job status immediately.
            poll_interval: Seconds between status polls when waiting.

        Returns:
            AnalysisResult if wait=True, JobStatus if wait=False
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        with open(path, "rb") as f:
            response = self._client.post(
                "/api/v1/detect/upload",
                files={"file": (path.name, f, self._guess_mime(path))},
                params={"analysis_mode": mode},
            )

        response.raise_for_status()
        data = response.json()
        job_id = data.get("job_id")

        if not wait:
            return JobStatus(job_id=job_id, status=data.get("status", "queued"))

        return self._wait_for_result(job_id, poll_interval)

    def analyze_url(self, url: str, mode: str = "standard",
                    wait: bool = True, poll_interval: float = 2.0) -> Union[AnalysisResult, JobStatus]:
        """Analyze media from URL (YouTube, social media, etc)."""
        response = self._client.post(
            "/api/v1/detect/async",
            json={"url": url, "analysis_mode": mode},
        )
        response.raise_for_status()
        data = response.json()
        job_id = data.get("job_id")

        if not wait:
            return JobStatus(job_id=job_id, status="queued")

        return self._wait_for_result(job_id, poll_interval)

    def get_status(self, job_id: str) -> JobStatus:
        """Get current job status."""
        response = self._client.get(f"/ai/detect/status/v2/{job_id}")
        response.raise_for_status()
        data = response.json()

        result = None
        if data.get("status") == "DONE" and data.get("verdict"):
            result = AnalysisResult(
                job_id=job_id,
                verdict=data["verdict"],
                confidence=data.get("confidence", 0.0),
                modality_scores=data.get("modality_scores", {}),
                evidence_chain=data.get("evidence_chain", []),
                explanation=data.get("explanation", ""),
                processing_time_ms=data.get("processing_time_ms"),
            )

        return JobStatus(
            job_id=job_id,
            status=data.get("status", "UNKNOWN"),
            progress=data.get("progress", {}).get("progress"),
            step=data.get("progress", {}).get("step"),
            result=result,
        )

    def get_report(self, job_id: str, format: str = "pdf", language: str = "ko") -> bytes:
        """Download analysis report."""
        response = self._client.post(
            f"/ai/report/generate/{job_id}",
            params={"language": language, "report_format": format},
        )
        response.raise_for_status()

        # Wait for report generation
        task_data = response.json()
        time.sleep(5)  # Give time for generation

        # Download
        download_resp = self._client.get(
            f"/ai/report/download/{job_id}",
            params={"format": format},
        )
        download_resp.raise_for_status()
        return download_resp.content

    def _wait_for_result(self, job_id: str, poll_interval: float) -> AnalysisResult:
        """Poll for job completion."""
        while True:
            status = self.get_status(job_id)
            if status.status == "DONE" and status.result:
                return status.result
            if status.status == "FAILED":
                raise RuntimeError(f"Analysis failed for job {job_id}")
            time.sleep(poll_interval)

    # Async methods

    async def async_analyze_file(self, file_path: str, mode: str = "standard") -> AnalysisResult:
        """Async version of analyze_file."""
        import asyncio
        client = self._get_async_client()
        path = Path(file_path)

        with open(path, "rb") as f:
            response = await client.post(
                "/api/v1/detect/upload",
                files={"file": (path.name, f, self._guess_mime(path))},
                params={"analysis_mode": mode},
            )

        response.raise_for_status()
        data = response.json()
        job_id = data["job_id"]

        while True:
            status_resp = await client.get(f"/ai/detect/status/v2/{job_id}")
            status_data = status_resp.json()

            if status_data.get("status") == "DONE":
                return AnalysisResult(
                    job_id=job_id,
                    verdict=status_data.get("verdict", "UNCERTAIN"),
                    confidence=status_data.get("confidence", 0.0),
                    modality_scores=status_data.get("modality_scores", {}),
                    evidence_chain=status_data.get("evidence_chain", []),
                    explanation=status_data.get("explanation", ""),
                    processing_time_ms=status_data.get("processing_time_ms"),
                )
            if status_data.get("status") == "FAILED":
                raise RuntimeError(f"Analysis failed: {job_id}")

            await asyncio.sleep(2)

    @staticmethod
    def _guess_mime(path: Path) -> str:
        mime_map = {
            ".mp4": "video/mp4", ".avi": "video/avi", ".mov": "video/quicktime",
            ".mkv": "video/x-matroska", ".webm": "video/webm",
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".gif": "image/gif", ".webp": "image/webp",
            ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg",
        }
        return mime_map.get(path.suffix.lower(), "application/octet-stream")

    def close(self):
        """Close HTTP clients."""
        self._client.close()
        if self._async_client:
            pass  # async client should be closed in async context

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
