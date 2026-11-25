"""
core/retention.py — 개인정보 보존기간·삭제 (2026-11-26, 상용화 하드닝 T6)

업로드 미디어(얼굴·음성이 담긴 개인정보)와 그 파생 데이터를 보존기간이 지나면 자동 삭제하고,
분석 건 단위의 즉시 삭제를 제공한다.

  TRUTHLENS_RETENTION_DAYS            업로드 미디어·객체저장소 사본·결과 캐시 보존기간(일). 기본 30.
  TRUTHLENS_REPORT_RETENTION_DAYS     생성 보고서 보존기간(일). 기본 365.
  TRUTHLENS_HISTORY_RETENTION_DAYS    분석 이력(메타데이터) 보존기간(일). 기본 1095(3년).
  TRUTHLENS_RETENTION_INTERVAL_MIN    자동 삭제 주기(분). 기본 60.
  각 값이 0 이하이면 해당 범주의 자동 삭제가 비활성(무기한 보관 — 권장하지 않음)된다.
  기본값은 docs/compliance/data_processing_record.md §5 의 보존 정책과 같다.

삭제 대상 (보존기간 경과분 / 삭제 요청된 분석 건):
  * 업로드·다운로드 원본 미디어            UPLOAD_DIR/<job_id>_*  및 임시 파일(fp_*, fps_*, def_*, voc_*)
  * 생성 보고서                            UPLOAD_DIR/reports/<job_id>.*  ,  PDF_REPORT_DIR/*.pdf
  * 객체 저장소 사본                        MinIO 버킷 truthlens-uploads/-reports/-evidence 의 <job_id>/…
                                            (MinIO 미사용 시 LOCAL_STORAGE_PATH 의 같은 경로)
  * 결정론 결과 캐시                        logs/result_cache/*.json  (evidence·media_path 포함)
  * 분석 이력 항목                          logs/analysis_history.json (파일명·판정·근거 요약)
보존(삭제하지 않음 — docs/DATA_RETENTION.md 에 근거 명시):
  * 감사 로그(logs/audit, audit_logs 테이블): 미디어가 아닌 해시·판정 메타데이터. 자체 data_retention_until(5년).
  * 콘텐츠 핑거프린트 DB: 지각 해시(원본 복원 불가). 관리자가 수동 삭제.

이 모듈은 파일시스템과 전달받은 리스트만 다룬다 (서버 전역 상태·네트워크·LLM 미사용) — 단위 테스트 가능.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from loguru import logger

DEFAULT_RETENTION_DAYS = 30            # uploaded media, object-storage copies, result cache
DEFAULT_REPORT_RETENTION_DAYS = 365    # generated reports
DEFAULT_HISTORY_RETENTION_DAYS = 1095  # analysis history (metadata), 3 years


def _days(env: str, default: int) -> int:
    raw = os.getenv(env, str(default)).strip()
    try:
        return int(float(raw))
    except ValueError:
        # a typo must not silently disable deletion
        logger.warning(f"{env}={raw!r} is not a number; using {default}")
        return default


def retention_days() -> int:
    return _days("TRUTHLENS_RETENTION_DAYS", DEFAULT_RETENTION_DAYS)


def report_retention_days() -> int:
    return _days("TRUTHLENS_REPORT_RETENTION_DAYS", DEFAULT_REPORT_RETENTION_DAYS)


def history_retention_days() -> int:
    return _days("TRUTHLENS_HISTORY_RETENTION_DAYS", DEFAULT_HISTORY_RETENTION_DAYS)


def interval_seconds() -> float:
    try:
        return max(60.0, float(os.getenv("TRUTHLENS_RETENTION_INTERVAL_MIN", "60")) * 60.0)
    except ValueError:
        return 3600.0


def policy() -> Dict[str, Any]:
    d = retention_days()
    return {
        "retention_days": d,
        "report_retention_days": report_retention_days(),
        "history_retention_days": history_retention_days(),
        "enabled": d > 0,
        "default_days": DEFAULT_RETENTION_DAYS,
        "default_report_days": DEFAULT_REPORT_RETENTION_DAYS,
        "default_history_days": DEFAULT_HISTORY_RETENTION_DAYS,
        "interval_minutes": round(interval_seconds() / 60.0, 1),
        "purged": ["uploaded_media", "object_storage_copies", "generated_reports", "result_cache",
                   "analysis_history"],
        "retained": ["audit_log (hash/metadata only, own 5-year retention)", "content_fingerprint_db (perceptual hashes)"],
    }


def _unlink(p: Path, counters: Dict[str, int], kind: str) -> None:
    try:
        size = p.stat().st_size
        p.unlink()
        counters[kind] = counters.get(kind, 0) + 1
        counters["bytes_freed"] = counters.get("bytes_freed", 0) + size
    except FileNotFoundError:
        pass
    except OSError as e:
        counters["errors"] = counters.get("errors", 0) + 1
        logger.warning(f"retention: could not delete {p.name}: {e}")


def _old_files(directory: Optional[Path], cutoff_ts: float, recursive: bool = False) -> Iterable[Path]:
    if not directory or not Path(directory).is_dir():
        return []
    it = Path(directory).rglob("*") if recursive else Path(directory).iterdir()
    out = []
    for f in it:
        try:
            if f.is_file() and not f.is_symlink() and f.stat().st_mtime < cutoff_ts:
                out.append(f)
        except OSError:
            continue
    return out


def _entry_time(entry: Dict[str, Any]) -> Optional[datetime]:
    raw = entry.get("created_at") or entry.get("timestamp")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        return None


STORAGE_BUCKETS = ("truthlens-uploads", "truthlens-reports", "truthlens-evidence")


def purge_expired(upload_dir: Optional[Path], pdf_dir: Optional[Path], history: Optional[List[Dict[str, Any]]] = None,
                  cache_purge: Optional[Callable[..., int]] = None, days: Optional[int] = None,
                  now: Optional[float] = None,
                  storage_purge: Optional[Callable[..., int]] = None,
                  report_days: Optional[int] = None, history_days: Optional[int] = None) -> Dict[str, Any]:
    """Delete everything older than its retention period. `history` is mutated in place.

    days          → uploaded media, object-storage copies, result cache   (default 30)
    report_days   → generated reports                                     (default 365)
    history_days  → analysis history entries                              (default 1095)
    A period <= 0 disables deletion for that category.
    Returns a report dict; `history_removed` > 0 means the caller must persist the history list."""
    days = retention_days() if days is None else days
    report_days = report_retention_days() if report_days is None else report_days
    history_days = history_retention_days() if history_days is None else history_days
    now = time.time() if now is None else now
    report: Dict[str, Any] = {"retention_days": days, "report_retention_days": report_days,
                              "history_retention_days": history_days,
                              "ran_at": datetime.fromtimestamp(now).isoformat(),
                              "enabled": days > 0, "uploaded_media": 0, "generated_reports": 0,
                              "result_cache": 0, "history_removed": 0, "stored_objects": 0,
                              "bytes_freed": 0, "errors": 0}
    cutoff_ts = now - days * 86400.0
    counters: Dict[str, int] = {}
    if upload_dir and days > 0:
        for f in _old_files(Path(upload_dir), cutoff_ts):
            _unlink(f, counters, "uploaded_media")
    if report_days > 0:
        report_cutoff = now - report_days * 86400.0
        if upload_dir:
            for f in _old_files(Path(upload_dir) / "reports", report_cutoff, recursive=True):
                _unlink(f, counters, "generated_reports")
        for f in _old_files(pdf_dir, report_cutoff):
            _unlink(f, counters, "generated_reports")
    if days <= 0:
        cache_purge = None
        storage_purge = None
    if cache_purge is not None:
        try:
            report["result_cache"] = int(cache_purge(older_than_ts=cutoff_ts))
        except Exception as e:  # noqa: BLE001
            counters["errors"] = counters.get("errors", 0) + 1
            logger.warning(f"retention: result cache purge failed: {e}")
    if storage_purge is not None:
        for bucket in STORAGE_BUCKETS:
            try:
                bucket_cutoff = (now - report_days * 86400.0) if bucket == "truthlens-reports" else cutoff_ts
                if bucket == "truthlens-reports" and report_days <= 0:
                    continue
                report["stored_objects"] += int(storage_purge(bucket, older_than_ts=bucket_cutoff))
            except Exception as e:  # noqa: BLE001
                counters["errors"] = counters.get("errors", 0) + 1
                logger.warning(f"retention: object storage purge ({bucket}) failed: {e}")
    if history is not None and history_days > 0:
        cutoff_dt = datetime.fromtimestamp(now - history_days * 86400.0)
        keep = []
        for e in history:
            t = _entry_time(e)
            if t is not None and t < cutoff_dt:
                report["history_removed"] += 1
            else:
                keep.append(e)
        if report["history_removed"]:
            history[:] = keep
    for k in ("uploaded_media", "generated_reports", "bytes_freed", "errors"):
        report[k] = counters.get(k, 0)
    if any(report[k] for k in ("uploaded_media", "generated_reports", "result_cache", "history_removed",
                               "stored_objects")):
        logger.info(f"retention purge (media>{days}d, reports>{report_days}d, history>{history_days}d): media={report['uploaded_media']} reports={report['generated_reports']} "
                    f"cache={report['result_cache']} history={report['history_removed']} "
                    f"stored_objects={report['stored_objects']} "
                    f"freed={report['bytes_freed'] / 1e6:.1f}MB")
    return report


def _safe_token(job_id: str) -> str:
    return "".join(c if c.isalnum() or c in ".-_ " else "_" for c in str(job_id))


def purge_job(job_id: str, upload_dir: Optional[Path], pdf_dir: Optional[Path],
              entry: Optional[Dict[str, Any]] = None,
              cache_purge: Optional[Callable[..., int]] = None,
              storage_purge: Optional[Callable[..., int]] = None) -> Dict[str, Any]:
    """Delete the media and derived artifacts of one analysis (data-subject / operator deletion request).

    `entry` is the history record (used for media_path, input_sha256, file_name); the caller removes
    the history record itself."""
    report: Dict[str, Any] = {"job_id": job_id, "uploaded_media": 0, "generated_reports": 0,
                              "result_cache": 0, "stored_objects": 0, "bytes_freed": 0, "errors": 0}
    if not job_id or any(c in str(job_id) for c in "/\\") or ".." in str(job_id):
        report["errors"] = 1
        report["error"] = "invalid job id"
        return report
    counters: Dict[str, int] = {}
    entry = entry or {}
    upload_root = Path(upload_dir).resolve() if upload_dir else None
    if upload_root and upload_root.is_dir():
        for f in upload_root.glob(f"{job_id}*"):
            if f.is_file():
                _unlink(f, counters, "uploaded_media")
        for f in (upload_root / "reports").glob(f"{job_id}.*"):
            if f.is_file():
                _unlink(f, counters, "generated_reports")
        mp = entry.get("media_path")
        if mp:
            try:
                mpp = Path(mp).resolve()
                if mpp.is_file() and upload_root in mpp.parents:   # never delete outside the upload dir
                    _unlink(mpp, counters, "uploaded_media")
            except OSError:
                pass
    if pdf_dir and Path(pdf_dir).is_dir():
        # PDFs written since 2026-11-26 end with _<first 8 chars of the job id>.pdf. Older copies carry only
        # the file name + timestamp and cannot be attributed to one job safely — they are removed by the
        # age-based purge instead (never by file-name match, which could delete another analysis' report).
        suffix = f"_{_safe_token(job_id)[:8]}.pdf"
        for f in Path(pdf_dir).glob("truthlens_*.pdf"):
            if f.name.endswith(suffix):
                _unlink(f, counters, "generated_reports")
    if storage_purge is not None:
        for bucket in STORAGE_BUCKETS:
            try:
                report["stored_objects"] += int(storage_purge(bucket, prefix=f"{job_id}/"))
            except Exception as e:  # noqa: BLE001
                counters["errors"] = counters.get("errors", 0) + 1
                logger.warning(f"retention: object storage purge for {job_id} ({bucket}) failed: {e}")
    sha = entry.get("input_sha256")
    if cache_purge is not None and sha:
        try:
            report["result_cache"] = int(cache_purge(input_sha256=sha))
        except Exception as e:  # noqa: BLE001
            counters["errors"] = counters.get("errors", 0) + 1
            logger.warning(f"retention: cache purge for {job_id} failed: {e}")
    for k in ("uploaded_media", "generated_reports", "bytes_freed", "errors"):
        report[k] = counters.get(k, 0)
    return report
