"""
api_models.py - API Request/Response Models

Pydantic models for FastAPI request and response validation.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, HttpUrl, field_validator


def _usage_notice_factory() -> Dict[str, Any]:
    from core.usage_notice import usage_notice
    return usage_notice()


class DetectionRequest(BaseModel):
    """Request model for file upload detection"""

    media_type: Literal["video", "audio", "image", "auto"] = Field(
        default="auto",
        description="Type of media to analyze (auto-detect if not specified)"
    )
    callback_url: Optional[HttpUrl] = Field(
        default=None,
        description="Optional webhook URL to receive results (for async mode)"
    )
    priority: Literal["low", "normal", "high"] = Field(
        default="normal",
        description="Processing priority"
    )
    user_id: Optional[str] = Field(
        default=None,
        description="User identifier for audit logging"
    )
    enable_vlm: bool = Field(
        default=True,
        description="Enable VLM-based visual analysis"
    )
    enable_av_sync: bool = Field(
        default=True,
        description="Enable A/V synchronization analysis"
    )


class EvidenceItem(BaseModel):
    """Evidence item in detection result"""

    type: str = Field(..., description="Type of evidence (visual, audio, biological, av_sync)")
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(..., description="Severity level")
    finding: str = Field(..., description="Description of the finding")
    confidence: Optional[float] = Field(None, description="Confidence of this finding (0-1)")


class FusionScores(BaseModel):
    """Fusion scores from different modules"""

    visual: Optional[float] = Field(None, description="Visual analysis score (0-1)")
    audio: Optional[float] = Field(None, description="Audio analysis score (0-1)")
    biological: Optional[float] = Field(None, description="Biological signal analysis score (0-1)")
    av_sync: Optional[float] = Field(None, description="A/V sync analysis score (0-1)")
    final: float = Field(0.5, description="Final fusion score (0-1)")


class DetectionResponse(BaseModel):
    """Response model for detection result"""

    task_id: str = Field(..., description="Unique task identifier")
    status: Literal["queued", "processing", "completed", "failed"] = Field(
        ...,
        description="Current status of the task"
    )
    verdict: Optional[Literal["REAL", "FAKE", "UNCERTAIN"]] = Field(
        None,
        description="Detection verdict"
    )
    confidence: Optional[float] = Field(
        None,
        description="Confidence score (0-1)",
        ge=0.0,
        le=1.0
    )
    fake_probability: Optional[float] = Field(
        None,
        description="Probability of being fake (0-1)",
        ge=0.0,
        le=1.0
    )
    fusion_scores: Optional[FusionScores] = Field(
        None,
        description="Scores from each analysis module"
    )
    explanation: Optional[str] = Field(
        None,
        description="Human-readable explanation in Korean/English"
    )
    evidence: Optional[List[EvidenceItem]] = Field(
        None,
        description="List of evidence items"
    )
    processing_time: Optional[float] = Field(
        None,
        description="Processing time in seconds"
    )
    created_at: datetime = Field(..., description="Task creation timestamp")
    completed_at: Optional[datetime] = Field(None, description="Task completion timestamp")
    error_message: Optional[str] = Field(None, description="Error message if failed")
    audit_record_id: Optional[str] = Field(None, description="Audit log record ID")
    # T5 (2026-11-26): every verdict-bearing response carries the usage-limit notice
    usage_notice: Dict[str, Any] = Field(
        default_factory=_usage_notice_factory,
        description="판정 보조 — 단독 증거로 사용할 수 없음 (decision support only, not sole evidence)")
    # Phase 1-6 VerdictV2 (docs/VERDICT_SEMANTICS.md) — additive, legacy fields unchanged
    verdict_v2: Optional[str] = Field(None, description="AUTHENTIC | LIKELY_AUTHENTIC | INCONCLUSIVE | LIKELY_MANIPULATED | MANIPULATED")
    p_fake: Optional[float] = Field(None, description="Fused manipulation probability, clipped to [0.01, 0.99]")
    uncertainty: Optional[float] = Field(None, description="1 - confidence; derived from coverage and module dispersion")
    insufficient_evidence: Optional[bool] = Field(None, description="True when OK-module weight coverage < threshold")
    human_review_required: Optional[bool] = Field(None, description="HITL flag (low confidence / insufficient / LLM conflict)")
    review_reason: Optional[str] = Field(None, description="Why human review is required")
    module_status: Optional[Dict[str, str]] = Field(None, description="Per-module status (OK/INSUFFICIENT/FAILED/SKIPPED)")
    pipeline_version: Optional[str] = Field(None, description="Pipeline version that produced this result")
    input_sha256: Optional[str] = Field(None, description="SHA-256 of the analysed media")
    cache_hit: Optional[bool] = Field(None, description="Result served from the deterministic result cache")


class BatchDetectionRequest(BaseModel):
    """Request model for batch detection"""

    num_files: int = Field(..., description="Number of files in the batch", ge=1)
    media_type: Literal["video", "audio", "image", "auto"] = Field(
        default="auto",
        description="Type of media to analyze"
    )
    priority: Literal["low", "normal", "high"] = Field(
        default="normal",
        description="Processing priority"
    )
    callback_url: Optional[HttpUrl] = Field(
        default=None,
        description="Webhook URL for batch completion notification"
    )


class BatchDetectionResponse(BaseModel):
    """Response model for batch detection"""

    batch_id: str = Field(..., description="Unique batch identifier")
    task_ids: List[str] = Field(..., description="List of individual task IDs")
    total_tasks: int = Field(..., description="Total number of tasks in batch")
    created_at: datetime = Field(..., description="Batch creation timestamp")


class TaskStatusResponse(BaseModel):
    """Response model for task status query"""

    task_id: str = Field(..., description="Task identifier")
    status: Literal["queued", "processing", "completed", "failed"] = Field(
        ...,
        description="Current status"
    )
    progress: Optional[float] = Field(
        None,
        description="Progress percentage (0-100)",
        ge=0.0,
        le=100.0
    )
    result: Optional[DetectionResponse] = Field(
        None,
        description="Detection result (if completed)"
    )
    created_at: datetime = Field(..., description="Task creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class HealthCheckResponse(BaseModel):
    """Response model for health check"""

    status: Literal["healthy", "degraded", "unhealthy"] = Field(
        ...,
        description="Service health status"
    )
    version: str = Field(..., description="API version")
    timestamp: datetime = Field(..., description="Current server timestamp")
    ollama_status: Literal["connected", "disconnected", "unknown"] = Field(
        ...,
        description="Ollama connection status"
    )
    available_models: Optional[Dict[str, Any]] = Field(
        None,
        description="Available Ollama models"
    )
    queue_size: Optional[int] = Field(
        None,
        description="Current task queue size"
    )


class ModelInfo(BaseModel):
    """Model information"""

    model_type: str = Field(..., description="Type of model (llm, vlm, biological, etc.)")
    model_name: str = Field(..., description="Model name")
    version: Optional[str] = Field(None, description="Model version")
    status: Literal["available", "unavailable", "loading"] = Field(
        ...,
        description="Model availability status"
    )


class ModelsListResponse(BaseModel):
    """Response model for models list"""

    models: List[ModelInfo] = Field(..., description="List of available models")
    total: int = Field(..., description="Total number of models")


class ComplianceReportRequest(BaseModel):
    """Request model for compliance report generation"""

    date: str = Field(
        ...,
        description="Date for report in YYYYMMDD format",
        pattern=r"^\d{8}$"
    )

    @field_validator('date')
    @classmethod
    def validate_date(cls, v: str) -> str:
        """Validate date format"""
        try:
            datetime.strptime(v, "%Y%m%d")
            return v
        except ValueError:
            raise ValueError("Date must be in YYYYMMDD format")


class ComplianceReportResponse(BaseModel):
    """Response model for compliance report"""

    date: str = Field(..., description="Report date")
    total_records: int = Field(..., description="Total number of records")
    verdicts: Dict[str, int] = Field(..., description="Breakdown by verdict")
    risk_levels: Dict[str, int] = Field(..., description="Breakdown by risk level")
    human_review_required_count: int = Field(
        ...,
        description="Number of cases requiring human review"
    )
    human_review_rate: float = Field(
        ...,
        description="Percentage of cases requiring review"
    )
    average_processing_time: float = Field(
        ...,
        description="Average processing time in seconds"
    )
    compliance_status: Literal["COMPLIANT", "NON_COMPLIANT"] = Field(
        ...,
        description="Overall compliance status"
    )
    generated_at: datetime = Field(..., description="Report generation timestamp")


class ErrorResponse(BaseModel):
    """Standard error response"""

    error: str = Field(..., description="Error type")
    message: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Detailed error information")
    timestamp: datetime = Field(default_factory=datetime.now, description="Error timestamp")
