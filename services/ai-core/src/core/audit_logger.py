"""
audit_logger.py - AI Basic Law Compliance Audit Logger

Implements comprehensive audit logging for Korean AI Basic Law (제15조) compliance.
All AI decisions are logged with full traceability.
"""

import json
import hashlib
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict, field
from typing import Optional, Dict, Any, List
from loguru import logger


@dataclass
class AuditRecord:
    """감사 기록 (AI 기본법 준수)"""

    # Required fields for AI Basic Law compliance
    record_id: str  # Unique identifier
    timestamp: str  # ISO 8601 format
    user_id: Optional[str]  # User identifier (if available)

    # Input information
    input_media_hash: str  # SHA256 hash of input file
    input_media_type: str  # video, audio, or image
    input_file_size: int  # File size in bytes

    # AI system information
    ai_system_name: str  # Name of the AI system
    ai_system_version: str  # Version of the system
    model_versions: Dict[str, str]  # Model names and versions used

    # Decision information
    verdict: str  # REAL, FAKE, or UNCERTAIN
    confidence: float  # Confidence score (0-1)
    fake_probability: float  # Probability of being fake (0-1)
    fusion_scores: Dict[str, float]  # Scores from each module

    # Explanation and evidence
    explanation: str  # Human-readable explanation
    evidence: List[Dict[str, Any]]  # List of evidence items

    # Processing metadata
    processing_time: float  # Time taken for analysis (seconds)
    automated_decision: bool  # True if fully automated
    human_review_required: bool  # True if human review is needed

    # Risk assessment
    risk_level: str  # LOW, MEDIUM, HIGH, CRITICAL

    # Compliance flags
    ai_generated_notice: bool = True  # AI 기본법 고지 포함 여부

    # Rev2.0 new fields
    model_version: str = ""           # Specific model version used
    processing_node: str = ""         # Server/worker ID for distributed processing
    legal_hold: bool = False          # Legal preservation flag (admin manual set)
    data_retention_until: str = ""    # GDPR retention deadline (5 years default)
    previous_hash: str = ""           # Hash chain: previous record's hash
    record_hash: str = ""             # This record's SHA256 hash

    # Phase 1-9: full reproducibility context inside the hash chain
    pipeline_version: str = ""        # core.versioning.PIPELINE_VERSION
    config_hash: str = ""             # hash of weights/thresholds/model config that shaped the verdict
    verdict_v2: str = ""              # AUTHENTIC..MANIPULATED (docs/VERDICT_SEMANTICS.md)
    p_fake: Optional[float] = None    # calibrated-probability field (clipped 0.01..0.99)
    uncertainty: Optional[float] = None
    insufficient_evidence: bool = False
    module_results: Dict[str, Any] = field(default_factory=dict)  # ModuleResult per module
    cache_hit: bool = False


class AuditLogger:
    """AI 기본법 준수 감사 로거"""

    def __init__(
        self,
        log_dir: str = "logs/audit",
        system_name: str = "TruthLens DeepFake Detector",
        system_version: str = "1.0.0"
    ):
        """
        Initialize Audit Logger

        Args:
            log_dir: Directory to store audit logs
            system_name: Name of the AI system
            system_version: Version of the system
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.system_name = system_name
        self.system_version = system_version
        self._last_hash = ""  # Hash chain previous record hash

        # Current log file (daily rotation)
        self.current_date = datetime.now().strftime("%Y%m%d")
        self.current_log_file = self.log_dir / f"audit_{self.current_date}.jsonl"

        # G-61 fix: restore the chain head from the most recent record so the
        # hash chain survives process restarts instead of silently re-starting.
        self._last_hash = self._load_last_hash()

        logger.info(f"Audit Logger initialized: {self.current_log_file}")

    def _load_last_hash(self) -> str:
        """Read the record_hash of the last record across existing audit logs."""
        try:
            files = sorted(self.log_dir.glob("audit_*.jsonl"))
            for f in reversed(files):
                last = None
                with open(f, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if line:
                            last = line
                if last:
                    return json.loads(last).get("record_hash", "") or ""
        except Exception as e:
            logger.warning(f"Could not restore audit hash chain head: {e}")
        return ""

    def create_record(
        self,
        session_id: str,
        input_file_path: str,
        result: Dict[str, Any],
        processing_time: float,
        model_versions: Dict[str, str],
        user_id: Optional[str] = None
    ) -> AuditRecord:
        """
        Create audit record from detection result

        Args:
            session_id: Session identifier
            input_file_path: Path to input media file
            result: Detection result dictionary
            processing_time: Processing time in seconds
            model_versions: Dictionary of model names and versions
            user_id: User identifier (optional)

        Returns:
            AuditRecord instance
        """
        # Calculate file hash (SHA256)
        file_hash = self._calculate_file_hash(input_file_path)

        # Get file size
        file_size = Path(input_file_path).stat().st_size if Path(input_file_path).exists() else 0

        # Determine media type
        media_type = result.get('media_type', 'unknown')

        # Extract verdict and confidence
        verdict = result.get('verdict', 'UNCERTAIN')
        confidence = result.get('confidence', 0.5)
        fake_probability = result.get('fusion_scores', {}).get('final', 0.5)

        # Determine if human review is required
        human_review_required = self._should_require_human_review(
            verdict, confidence, fake_probability
        )

        # Determine risk level
        risk_level = self._assess_risk_level(verdict, confidence, fake_probability)

        # Create record
        record = AuditRecord(
            record_id=f"{session_id}_{self.current_date}_{file_hash[:16]}",
            timestamp=datetime.now().isoformat(),
            user_id=user_id,
            input_media_hash=file_hash,
            input_media_type=media_type,
            input_file_size=file_size,
            ai_system_name=self.system_name,
            ai_system_version=self.system_version,
            model_versions=model_versions,
            verdict=verdict,
            confidence=confidence,
            fake_probability=fake_probability,
            fusion_scores=result.get('fusion_scores', {}),
            explanation=result.get('explanation', ''),
            evidence=result.get('evidence', []),
            processing_time=processing_time,
            automated_decision=True,
            human_review_required=human_review_required,
            risk_level=risk_level,
            ai_generated_notice=True,
            pipeline_version=str(result.get('pipeline_version', '')),
            config_hash=str(result.get('config_hash', '')),
            verdict_v2=str(result.get('verdict_v2', '')),
            p_fake=result.get('p_fake'),
            uncertainty=result.get('uncertainty'),
            insufficient_evidence=bool(result.get('insufficient_evidence', False)),
            module_results=result.get('module_results') or {},
            cache_hit=bool(result.get('cache_hit', False)),
        )

        return record

    def log_record(self, record: AuditRecord):
        """
        Write audit record to JSONL file + PostgreSQL (dual-write).
        Implements hash chain for tamper detection.
        """
        # Check if date has changed (daily rotation)
        current_date = datetime.now().strftime("%Y%m%d")
        if current_date != self.current_date:
            self.current_date = current_date
            self.current_log_file = self.log_dir / f"audit_{self.current_date}.jsonl"
            logger.info(f"Rotated audit log file: {self.current_log_file}")

        # Set retention deadline (5 years default)
        if not record.data_retention_until:
            from datetime import timedelta
            retention = datetime.now() + timedelta(days=365 * 5)
            record.data_retention_until = retention.isoformat()

        # Hash chain: link THIS record to the previous one before hashing, so the
        # chain is tamper-evident (deleting/altering any middle record breaks it).
        # G-61 fix: previous_hash was never populated, leaving the chain cosmetic.
        record.previous_hash = self._last_hash or ""
        record_data = json.dumps(asdict(record), sort_keys=True, ensure_ascii=False)
        record.record_hash = hashlib.sha256(record_data.encode()).hexdigest()

        # Write to JSONL file (primary)
        with open(self.current_log_file, 'a', encoding='utf-8') as f:
            json_line = json.dumps(asdict(record), ensure_ascii=False)
            f.write(json_line + '\n')

        # Dual-write to PostgreSQL (secondary, non-blocking)
        self._write_to_database(record)

        # Update previous hash for chain
        self._last_hash = record.record_hash

        logger.info(f"Audit record logged: {record.record_id} (verdict={record.verdict}, risk={record.risk_level})")

        # Log warning for high-risk cases
        if record.risk_level in ['HIGH', 'CRITICAL'] or record.human_review_required:
            logger.warning(
                f"HIGH RISK CASE: {record.record_id} - "
                f"Verdict={record.verdict}, Confidence={record.confidence:.2%}, "
                f"Human review required: {record.human_review_required}"
            )

    def _write_to_database(self, record: AuditRecord):
        """Write audit record to PostgreSQL (non-blocking)."""
        try:
            import asyncio
            from core.database import async_session, AuditLog as AuditLogModel

            async def _save():
                async with async_session() as session:
                    db_record = AuditLogModel(
                        action="DETECTION",
                        input_media_hash=record.input_media_hash,
                        verdict=record.verdict,
                        confidence=record.confidence,
                        risk_level=record.risk_level,
                        human_review_required=record.human_review_required,
                        legal_hold=record.legal_hold,
                        data_retention_until=datetime.fromisoformat(record.data_retention_until) if record.data_retention_until else None,
                        model_version=record.model_version or record.ai_system_version,
                        processing_node=record.processing_node,
                        previous_hash=record.previous_hash,
                        record_hash=record.record_hash,
                        metadata={"record_id": record.record_id, "explanation": record.explanation},
                    )
                    session.add(db_record)
                    await session.commit()

            # Try to run in existing event loop, otherwise skip
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(_save())
            except RuntimeError:
                asyncio.run(_save())
        except Exception as e:
            logger.debug(f"DB audit write skipped: {e}")

    def search_by_hash(self, file_hash: str) -> List[AuditRecord]:
        """
        Search audit records by file hash

        Args:
            file_hash: SHA256 hash of the file

        Returns:
            List of matching audit records
        """
        matching_records = []

        # Search all JSONL files in the log directory
        for log_file in sorted(self.log_dir.glob("audit_*.jsonl")):
            try:
                with open(log_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        if not line.strip():
                            continue

                        record_dict = json.loads(line)
                        if record_dict.get('input_media_hash') == file_hash:
                            # Reconstruct AuditRecord
                            record = AuditRecord(**record_dict)
                            matching_records.append(record)

            except Exception as e:
                logger.error(f"Error reading audit log {log_file}: {e}")

        logger.info(f"Found {len(matching_records)} records for hash {file_hash[:16]}...")
        return matching_records

    def search_by_date_range(
        self,
        start_date: str,
        end_date: str
    ) -> List[AuditRecord]:
        """
        Search audit records by date range

        Args:
            start_date: Start date (YYYYMMDD)
            end_date: End date (YYYYMMDD)

        Returns:
            List of audit records in date range
        """
        matching_records = []

        for log_file in sorted(self.log_dir.glob("audit_*.jsonl")):
            # Extract date from filename (audit_YYYYMMDD.jsonl)
            file_date = log_file.stem.split('_')[1]

            if start_date <= file_date <= end_date:
                try:
                    with open(log_file, 'r', encoding='utf-8') as f:
                        for line in f:
                            if not line.strip():
                                continue

                            record_dict = json.loads(line)
                            record = AuditRecord(**record_dict)
                            matching_records.append(record)

                except Exception as e:
                    logger.error(f"Error reading audit log {log_file}: {e}")

        logger.info(f"Found {len(matching_records)} records in date range {start_date}-{end_date}")
        return matching_records

    def generate_compliance_report(self, date: str) -> Dict[str, Any]:
        """
        Generate compliance report for a specific date

        Args:
            date: Date in YYYYMMDD format

        Returns:
            Compliance report dictionary
        """
        log_file = self.log_dir / f"audit_{date}.jsonl"

        if not log_file.exists():
            logger.warning(f"No audit log found for date {date}")
            return {
                'date': date,
                'total_records': 0,
                'verdicts': {'REAL': 0, 'FAKE': 0, 'UNCERTAIN': 0},
                'risk_levels': {'LOW': 0, 'MEDIUM': 0, 'HIGH': 0, 'CRITICAL': 0},
                'human_review_required_count': 0,
                'human_review_rate': 0.0,
                'average_processing_time': 0.0,
                'compliance_status': 'COMPLIANT',
                'generated_at': datetime.now().isoformat()
            }

        records = []
        with open(log_file, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    record_dict = json.loads(line)
                    records.append(record_dict)
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse audit record: {e}")

        # Calculate statistics
        total = len(records)
        verdicts = {'REAL': 0, 'FAKE': 0, 'UNCERTAIN': 0}
        risk_levels = {'LOW': 0, 'MEDIUM': 0, 'HIGH': 0, 'CRITICAL': 0}
        human_review_count = 0
        avg_processing_time = 0

        for record in records:
            verdict = record.get('verdict', 'UNCERTAIN')
            verdicts[verdict] = verdicts.get(verdict, 0) + 1

            risk = record.get('risk_level', 'MEDIUM')
            risk_levels[risk] = risk_levels.get(risk, 0) + 1

            if record.get('human_review_required', False):
                human_review_count += 1

            avg_processing_time += record.get('processing_time', 0)

        if total > 0:
            avg_processing_time /= total

        # G-71 fix: compliance_status must reflect actual chain integrity +
        # mandatory-field presence, not a hardcoded 'COMPLIANT'.
        chain = self.verify_chain(records)
        required_fields = ('record_id', 'timestamp', 'input_media_hash', 'verdict',
                           'ai_generated_notice', 'record_hash')
        missing = sum(1 for r in records if any(not r.get(k) for k in required_fields))
        if not chain['intact']:
            compliance_status = 'NON_COMPLIANT_CHAIN_BROKEN'
        elif missing > 0:
            compliance_status = 'NON_COMPLIANT_MISSING_FIELDS'
        else:
            compliance_status = 'COMPLIANT'

        report = {
            'date': date,
            'total_records': total,
            'verdicts': verdicts,
            'risk_levels': risk_levels,
            'human_review_required_count': human_review_count,
            'human_review_rate': human_review_count / total if total > 0 else 0,
            'average_processing_time': avg_processing_time,
            'compliance_status': compliance_status,
            'chain_intact': chain['intact'],
            'chain_break_at': chain['break_at'],
            'records_missing_fields': missing,
            'ai_system_name': self.system_name,
            'ai_system_version': self.system_version,
            'generated_at': datetime.now().isoformat()
        }

        logger.info(f"Generated compliance report for {date}: {total} records, status={compliance_status}")
        return report

    def verify_chain(self, records: list) -> dict:
        """Recompute the hash chain over records and detect any break.

        Returns {'intact': bool, 'break_at': int|None, 'total': int}.
        Recomputes each record_hash from its content (with previous_hash) and
        compares to the stored hash, then checks linkage to the prior record.
        """
        prev = ""
        for idx, r in enumerate(records):
            stored_hash = r.get('record_hash', '')
            # Linkage check: this record's previous_hash must equal prior hash.
            if r.get('previous_hash', '') != prev:
                return {'intact': False, 'break_at': idx, 'total': len(records)}
            # Integrity check: recompute hash from content.
            tmp = dict(r)
            tmp['record_hash'] = ''
            recomputed = hashlib.sha256(
                json.dumps(tmp, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            if recomputed != stored_hash:
                return {'intact': False, 'break_at': idx, 'total': len(records)}
            prev = stored_hash
        return {'intact': True, 'break_at': None, 'total': len(records)}

    def _calculate_file_hash(self, file_path: str) -> str:
        """
        Calculate SHA256 hash of a file

        Args:
            file_path: Path to the file

        Returns:
            SHA256 hash as hex string
        """
        if not Path(file_path).exists():
            logger.warning(f"File not found for hashing: {file_path}")
            # G-70 fix: do NOT pass off a hash of the path string as a content
            # hash. Return a clearly-marked sentinel so the evidentiary record
            # cannot be mistaken for a real media hash.
            return "UNAVAILABLE_" + hashlib.sha256(file_path.encode()).hexdigest()[:48]

        sha256_hash = hashlib.sha256()

        try:
            with open(file_path, "rb") as f:
                # Read in chunks to handle large files
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)

            return sha256_hash.hexdigest()

        except Exception as e:
            logger.error(f"Failed to calculate file hash: {e}")
            # G-70 fix: do NOT pass off a hash of the path string as a content
            # hash. Return a clearly-marked sentinel so the evidentiary record
            # cannot be mistaken for a real media hash.
            return "UNAVAILABLE_" + hashlib.sha256(file_path.encode()).hexdigest()[:48]

    def _should_require_human_review(
        self,
        verdict: str,
        confidence: float,
        fake_probability: float
    ) -> bool:
        """
        Determine if human review is required

        Args:
            verdict: Detection verdict
            confidence: Confidence score
            fake_probability: Probability of being fake

        Returns:
            True if human review is required
        """
        # High-risk cases require human review
        if verdict == "FAKE" and fake_probability > 0.8:
            return True

        # Low confidence cases require review
        if confidence < 0.6:
            return True

        # Borderline cases
        if verdict == "UNCERTAIN":
            return True

        return False

    def _assess_risk_level(
        self,
        verdict: str,
        confidence: float,
        fake_probability: float
    ) -> str:
        """
        Assess risk level of the detection

        Args:
            verdict: Detection verdict
            confidence: Confidence score
            fake_probability: Probability of being fake

        Returns:
            Risk level: LOW, MEDIUM, HIGH, or CRITICAL
        """
        if verdict == "FAKE" and fake_probability > 0.9 and confidence > 0.8:
            return "CRITICAL"

        if verdict == "FAKE" and fake_probability > 0.7:
            return "HIGH"

        if verdict == "UNCERTAIN" or confidence < 0.6:
            return "MEDIUM"

        return "LOW"


# Global singleton instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger(
    log_dir: str = "logs/audit",
    system_name: str = "TruthLens DeepFake Detector",
    system_version: str = "1.0.0"
) -> AuditLogger:
    """
    Get or create global Audit Logger instance

    Args:
        log_dir: Directory to store audit logs
        system_name: Name of the AI system
        system_version: Version of the system

    Returns:
        AuditLogger singleton instance
    """
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger(log_dir, system_name, system_version)
    return _audit_logger
