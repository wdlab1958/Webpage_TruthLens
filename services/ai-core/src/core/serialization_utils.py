"""
serialization_utils.py - msgpack 직렬화 유틸리티

numpy 타입, dataclass, 커스텀 객체 등을 Python 기본 타입으로 안전하게 변환합니다.
"""
import numpy as np
from typing import Any, Dict, List
from dataclasses import is_dataclass, asdict
from loguru import logger


def convert_to_serializable(obj: Any, max_depth: int = 20, _current_depth: int = 0) -> Any:
    """객체를 msgpack 직렬화 가능한 형태로 변환

    Args:
        obj: 변환할 객체
        max_depth: 최대 재귀 깊이
        _current_depth: 현재 재귀 깊이 (내부 사용)

    Returns:
        직렬화 가능한 Python 기본 타입

    Raises:
        RecursionError: 최대 깊이 초과 시
    """
    if _current_depth > max_depth:
        logger.warning(f"Max recursion depth ({max_depth}) exceeded in serialization")
        return f"<Max depth exceeded: {type(obj).__name__}>"

    # numpy generic types MUST be checked BEFORE Python builtins,
    # because numpy.float64/int64/bool_ pass isinstance(obj, float/int/bool)
    # but are NOT msgpack-serializable.
    if isinstance(obj, np.generic):
        if isinstance(obj, np.bool_):
            return bool(obj)
        elif isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.complexfloating):
            return {"real": float(obj.real), "imag": float(obj.imag)}
        else:
            return obj.item()

    # None, bool, int, float, str은 그대로 반환
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj

    # numpy array
    if isinstance(obj, np.ndarray):
        if obj.size > 10000:  # 10K 요소 이상 — 요약으로 대체 (checkpoint 직렬화 보호)
            return {
                "_type": "ndarray_summary",
                "shape": list(obj.shape),
                "dtype": str(obj.dtype),
                "min": float(np.nanmin(obj)) if np.issubdtype(obj.dtype, np.number) else None,
                "max": float(np.nanmax(obj)) if np.issubdtype(obj.dtype, np.number) else None,
                "mean": float(np.nanmean(obj)) if np.issubdtype(obj.dtype, np.number) else None,
            }
        return convert_to_serializable(obj.tolist(), max_depth, _current_depth + 1)

    # 딕셔너리
    if isinstance(obj, dict):
        return {
            convert_to_serializable(k, max_depth, _current_depth + 1):
            convert_to_serializable(v, max_depth, _current_depth + 1)
            for k, v in obj.items()
        }

    # 리스트
    if isinstance(obj, list):
        return [convert_to_serializable(item, max_depth, _current_depth + 1) for item in obj]

    # 튜플 -> 리스트로 변환
    if isinstance(obj, tuple):
        return [convert_to_serializable(item, max_depth, _current_depth + 1) for item in obj]

    # 세트 -> 리스트로 변환
    if isinstance(obj, set):
        return [convert_to_serializable(item, max_depth, _current_depth + 1) for item in obj]

    # dataclass
    if is_dataclass(obj) and not isinstance(obj, type):
        try:
            return convert_to_serializable(asdict(obj), max_depth, _current_depth + 1)
        except Exception as e:
            logger.warning(f"Failed to convert dataclass {type(obj)}: {e}")
            return str(obj)

    # bytes -> base64 인코딩된 문자열
    if isinstance(obj, bytes):
        import base64
        return {
            "_type": "bytes",
            "data": base64.b64encode(obj).decode('utf-8')
        }

    # Path 객체
    try:
        from pathlib import Path
        if isinstance(obj, Path):
            return str(obj)
    except:
        pass

    # __dict__ 속성이 있는 객체 (일반 클래스 인스턴스)
    if hasattr(obj, '__dict__'):
        try:
            return convert_to_serializable(obj.__dict__, max_depth, _current_depth + 1)
        except Exception as e:
            logger.warning(f"Failed to serialize object {type(obj)}: {e}")
            return f"<{type(obj).__name__}>"

    # 그 외 모든 경우 -> 문자열로 변환
    logger.debug(f"Converting unknown type {type(obj)} to string")
    return str(obj)


def validate_serializable(obj: Any) -> tuple[bool, List[str]]:
    """객체가 직렬화 가능한지 검증

    Args:
        obj: 검증할 객체

    Returns:
        (is_valid, error_messages) 튜플
    """
    errors = []

    def check(o, path="root"):
        if o is None or isinstance(o, (bool, int, float, str)):
            return

        # numpy 타입 체크
        if isinstance(o, np.bool_):
            errors.append(f"{path}: numpy.bool_ found (use bool() to convert)")
        elif isinstance(o, np.number):
            errors.append(f"{path}: numpy.number ({type(o).__name__}) found")
        elif isinstance(o, np.ndarray):
            errors.append(f"{path}: numpy.ndarray found (use .tolist())")
        elif isinstance(o, dict):
            for k, v in o.items():
                check(k, f"{path}.<key>")
                check(v, f"{path}.{k}")
        elif isinstance(o, (list, tuple)):
            for i, item in enumerate(o):
                check(item, f"{path}[{i}]")
        elif is_dataclass(o) and not isinstance(o, type):
            check(asdict(o), path)
        elif hasattr(o, '__dict__'):
            for k, v in o.__dict__.items():
                check(v, f"{path}.{k}")

    try:
        check(obj)
        return len(errors) == 0, errors
    except Exception as e:
        return False, [f"Validation failed: {str(e)}"]


def deep_convert_numpy_types(obj: Any) -> Any:
    """딕셔너리/리스트 내부의 모든 numpy 타입을 재귀적으로 변환

    이 함수는 analyze_eye_blinks 같은 함수의 반환값을 안전하게 만듭니다.
    """
    if isinstance(obj, dict):
        return {k: deep_convert_numpy_types(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [deep_convert_numpy_types(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(deep_convert_numpy_types(item) for item in obj)
    elif isinstance(obj, np.bool_):
        return bool(obj)
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif is_dataclass(obj) and not isinstance(obj, type):
        return deep_convert_numpy_types(asdict(obj))
    else:
        return obj


# 래퍼 데코레이터
def ensure_serializable(func):
    """함수 반환값을 자동으로 직렬화 가능하게 만드는 데코레이터

    Usage:
        @ensure_serializable
        def analyze_something():
            return {"value": np.float64(3.14), "flag": np.bool_(True)}
    """
    from functools import wraps

    @wraps(func)
    def wrapper(*args, **kwargs):
        result = func(*args, **kwargs)
        return convert_to_serializable(result)

    return wrapper


def ensure_serializable_async(func):
    """비동기 함수용 직렬화 데코레이터

    Usage:
        @ensure_serializable_async
        async def analyze_something():
            return {"value": np.float64(3.14)}
    """
    from functools import wraps
    import asyncio

    @wraps(func)
    async def wrapper(*args, **kwargs):
        result = await func(*args, **kwargs)
        return convert_to_serializable(result)

    return wrapper


if __name__ == "__main__":
    # 테스트
    test_data = {
        "int": np.int64(42),
        "float": np.float32(3.14),
        "bool": np.bool_(True),
        "array": np.array([1, 2, 3]),
        "nested": {
            "values": [np.float64(1.1), np.float64(2.2)],
            "flags": np.array([True, False, True])
        }
    }

    print("Original:", test_data)
    converted = convert_to_serializable(test_data)
    print("Converted:", converted)

    is_valid, errors = validate_serializable(test_data)
    print(f"\nValidation: {'✅ PASS' if is_valid else '❌ FAIL'}")
    if errors:
        for error in errors:
            print(f"  - {error}")
