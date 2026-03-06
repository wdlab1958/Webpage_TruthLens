"""
error_tracker.py - 에러 추적 및 로깅 시스템

msgpack serialization 에러를 포함한 모든 에러를 추적하고 상세 로그를 남깁니다.
"""
import sys
import traceback
import json
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Optional
from loguru import logger
import numpy as np


class ErrorTracker:
    """에러 추적 및 로깅 클래스"""

    def __init__(self, log_dir: str = "logs/errors"):
        """
        Args:
            log_dir: 에러 로그 저장 디렉토리
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # 에러 로그 파일 설정
        error_log_file = self.log_dir / f"error_{datetime.now().strftime('%Y%m%d')}.jsonl"

        # Loguru 설정 - 기존 핸들러 제거 후 재설정
        logger.remove()

        # 콘솔 로그 (INFO 이상)
        logger.add(
            sys.stderr,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
            level="INFO",
            colorize=True
        )

        # 에러 전용 JSONL 로그
        logger.add(
            error_log_file,
            format="{message}",
            level="ERROR",
            serialize=True,  # JSON 형식으로 저장
            rotation="1 day",
            retention="30 days",
            compression="zip"
        )

        # 디버그 로그 (모든 레벨)
        debug_log_file = self.log_dir / f"debug_{datetime.now().strftime('%Y%m%d')}.log"
        logger.add(
            debug_log_file,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
            level="DEBUG",
            rotation="100 MB",
            retention="7 days"
        )

        logger.info(f"ErrorTracker initialized. Logs: {self.log_dir}")

    def track_error(
        self,
        error: Exception,
        context: Optional[Dict[str, Any]] = None,
        error_type: str = "GENERAL"
    ) -> Dict[str, Any]:
        """에러 추적 및 로깅

        Args:
            error: 발생한 예외
            context: 에러 발생 시 컨텍스트 정보
            error_type: 에러 유형 (SERIALIZATION, NUMPY_TYPE, FILE_IO, NETWORK 등)

        Returns:
            에러 정보 딕셔너리
        """
        error_info = {
            "timestamp": datetime.now().isoformat(),
            "error_type": error_type,
            "error_class": error.__class__.__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "context": self._sanitize_context(context) if context else {}
        }

        # 특수한 에러 타입에 대한 추가 정보
        if "msgpack" in str(error).lower() or "serializable" in str(error).lower():
            error_info["error_type"] = "MSGPACK_SERIALIZATION"
            error_info["analysis"] = self._analyze_serialization_error(error, context)

        # 로그 출력
        logger.error(
            f"[{error_info['error_type']}] {error_info['error_class']}: {error_info['error_message']}"
        )
        logger.debug(f"Error details: {json.dumps(error_info, indent=2, default=str)}")

        return error_info

    def _sanitize_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """컨텍스트에서 numpy 타입 등을 Python 기본 타입으로 변환"""
        def convert(obj):
            if isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(item) for item in obj]
            elif isinstance(obj, tuple):
                return tuple(convert(item) for item in obj)
            elif isinstance(obj, np.ndarray):
                # 큰 배열은 shape만 기록
                if obj.size > 100:
                    return f"<ndarray shape={obj.shape} dtype={obj.dtype}>"
                return obj.tolist()
            elif isinstance(obj, (np.float64, np.float32, np.float16)):
                return float(obj)
            elif isinstance(obj, (np.int64, np.int32, np.int16, np.int8, np.uint64, np.uint32, np.uint16, np.uint8)):
                return int(obj)
            elif isinstance(obj, (np.bool_, bool)):
                return bool(obj)
            elif hasattr(obj, '__dict__'):
                # dataclass 등 객체는 딕셔너리로 변환
                try:
                    return {k: convert(v) for k, v in obj.__dict__.items()}
                except:
                    return str(obj)
            else:
                return obj

        return convert(context)

    def _analyze_serialization_error(
        self,
        error: Exception,
        context: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Serialization 에러 분석

        numpy 타입이나 직렬화 불가능한 객체를 찾아냅니다.
        """
        analysis = {
            "problematic_types": [],
            "suggestions": []
        }

        if context:
            problematic = self._find_problematic_types(context)
            analysis["problematic_types"] = problematic

            if any("numpy" in p for p in problematic):
                analysis["suggestions"].append(
                    "numpy 타입을 Python 기본 타입으로 변환하세요: "
                    "float(np.float64_value), int(np.int64_value), bool(np.bool_value)"
                )

            if any("ndarray" in p for p in problematic):
                analysis["suggestions"].append(
                    "numpy array를 list로 변환하세요: array.tolist()"
                )

        return analysis

    def _find_problematic_types(
        self,
        obj: Any,
        path: str = "root",
        max_depth: int = 10
    ) -> list:
        """직렬화 불가능한 타입을 재귀적으로 찾기"""
        if max_depth <= 0:
            return []

        problematic = []

        # numpy 타입 체크
        if isinstance(obj, (np.bool_, np.number)):
            problematic.append(f"{path}: {type(obj).__name__}")
        elif isinstance(obj, np.ndarray):
            problematic.append(f"{path}: ndarray(shape={obj.shape})")
        elif isinstance(obj, dict):
            for key, value in obj.items():
                problematic.extend(
                    self._find_problematic_types(value, f"{path}.{key}", max_depth-1)
                )
        elif isinstance(obj, (list, tuple)):
            for idx, item in enumerate(obj):
                problematic.extend(
                    self._find_problematic_types(item, f"{path}[{idx}]", max_depth-1)
                )
        elif hasattr(obj, '__dict__'):
            try:
                for key, value in obj.__dict__.items():
                    problematic.extend(
                        self._find_problematic_types(value, f"{path}.{key}", max_depth-1)
                    )
            except:
                pass

        return problematic

    def log_detection_start(self, media_path: str, media_type: str):
        """탐지 시작 로그"""
        logger.info(f"="*80)
        logger.info(f"🔍 Detection Started")
        logger.info(f"   Media: {media_path}")
        logger.info(f"   Type: {media_type}")
        logger.info(f"   Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"="*80)

    def log_detection_complete(self, verdict: str, confidence: float, duration: float):
        """탐지 완료 로그"""
        logger.info(f"="*80)
        logger.info(f"✅ Detection Complete")
        logger.info(f"   Verdict: {verdict}")
        logger.info(f"   Confidence: {confidence:.1%}")
        logger.info(f"   Duration: {duration:.2f}s")
        logger.info(f"="*80)

    def log_node_execution(self, node_name: str, status: str, duration: float = 0):
        """노드 실행 로그"""
        emoji = "✅" if status == "complete" else "⚠️" if status == "skipped" else "❌"
        logger.info(f"{emoji} Node '{node_name}': {status} ({duration:.2f}s)")


# 전역 인스턴스
_error_tracker: Optional[ErrorTracker] = None


def get_error_tracker() -> ErrorTracker:
    """ErrorTracker 싱글톤 인스턴스 반환"""
    global _error_tracker
    if _error_tracker is None:
        _error_tracker = ErrorTracker()
    return _error_tracker


def safe_track_error(
    error: Exception,
    context: Optional[Dict[str, Any]] = None,
    error_type: str = "GENERAL"
) -> Dict[str, Any]:
    """에러 추적 래퍼 함수 (싱글톤 사용)"""
    tracker = get_error_tracker()
    return tracker.track_error(error, context, error_type)
