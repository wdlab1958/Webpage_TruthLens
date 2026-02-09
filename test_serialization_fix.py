#!/usr/bin/env python3
"""
test_serialization_fix.py - Serialization 수정사항 테스트

msgpack serialization 에러가 해결되었는지 검증합니다.
"""
import sys
import numpy as np
from pathlib import Path

# src 디렉토리를 path에 추가
sys.path.insert(0, str(Path(__file__).parent / "src"))

from serialization_utils import (
    convert_to_serializable,
    validate_serializable,
    deep_convert_numpy_types
)
from error_tracker import get_error_tracker


def test_basic_conversion():
    """기본 numpy 타입 변환 테스트"""
    print("\n" + "="*60)
    print("TEST 1: Basic numpy type conversion")
    print("="*60)

    test_data = {
        "int64": np.int64(42),
        "int32": np.int32(100),
        "float64": np.float64(3.14159),
        "float32": np.float32(2.718),
        "bool_true": np.bool_(True),
        "bool_false": np.bool_(False),
        "array_small": np.array([1, 2, 3, 4, 5]),
        "nested": {
            "value": np.float64(1.23),
            "flag": np.bool_(True)
        }
    }

    print("\n📥 Original data types:")
    for key, value in test_data.items():
        if isinstance(value, dict):
            print(f"  {key}: dict")
            for k, v in value.items():
                print(f"    {k}: {type(v).__name__}")
        else:
            print(f"  {key}: {type(value).__name__}")

    # 변환
    converted = convert_to_serializable(test_data)

    print("\n✅ Converted data types:")
    for key, value in converted.items():
        if isinstance(value, dict):
            print(f"  {key}: dict")
            for k, v in value.items():
                print(f"    {k}: {type(v).__name__}")
        else:
            print(f"  {key}: {type(value).__name__}")

    # 검증
    is_valid, errors = validate_serializable(converted)
    print(f"\n🔍 Validation: {'✅ PASS' if is_valid else '❌ FAIL'}")
    if errors:
        for error in errors:
            print(f"  ⚠️  {error}")

    return is_valid


def test_biological_result_structure():
    """생체신호 분석 결과 구조 테스트"""
    print("\n" + "="*60)
    print("TEST 2: Biological signal analysis result structure")
    print("="*60)

    # 실제 biological_result와 유사한 구조
    biological_result = {
        "eye_blink": {
            "blink_count": np.int64(12),
            "blink_rate_per_minute": np.float64(18.5),
            "average_interval_seconds": np.float64(3.24),
            "average_duration_ms": np.float64(250.5),
            "interval_std": np.float64(1.2),
            "is_rate_normal": np.bool_(True),
            "is_interval_normal": np.bool_(True),
            "is_duration_normal": np.bool_(True),
            "overall_validity": True,
            "anomalies": []
        },
        "rppg": {
            "heart_rate": np.float64(72.5),
            "hrv": np.float64(45.3),
            "snr": np.float64(-1.5),
            "is_valid": np.bool_(True)
        },
        "physiological_validity": {
            "is_valid": np.bool_(True),
            "confidence": np.float64(0.85)
        },
        "fake_probability": np.float64(0.15)
    }

    print("\n📥 Original structure:")
    print(f"  eye_blink.is_rate_normal: {type(biological_result['eye_blink']['is_rate_normal']).__name__}")
    print(f"  rppg.heart_rate: {type(biological_result['rppg']['heart_rate']).__name__}")
    print(f"  physiological_validity.is_valid: {type(biological_result['physiological_validity']['is_valid']).__name__}")

    # 변환
    converted = deep_convert_numpy_types(biological_result)

    print("\n✅ Converted structure:")
    print(f"  eye_blink.is_rate_normal: {type(converted['eye_blink']['is_rate_normal']).__name__}")
    print(f"  rppg.heart_rate: {type(converted['rppg']['heart_rate']).__name__}")
    print(f"  physiological_validity.is_valid: {type(converted['physiological_validity']['is_valid']).__name__}")

    # 검증
    is_valid, errors = validate_serializable(converted)
    print(f"\n🔍 Validation: {'✅ PASS' if is_valid else '❌ FAIL'}")
    if errors:
        for error in errors:
            print(f"  ⚠️  {error}")

    return is_valid


def test_large_array_handling():
    """큰 배열 처리 테스트"""
    print("\n" + "="*60)
    print("TEST 3: Large array handling")
    print("="*60)

    large_array = np.random.rand(2000)  # 1000개 이상
    test_data = {
        "large_array": large_array,
        "metadata": {
            "size": np.int64(len(large_array)),
            "mean": np.float64(np.mean(large_array))
        }
    }

    print(f"\n📥 Original array size: {large_array.shape}")

    # 변환
    converted = convert_to_serializable(test_data)

    print(f"✅ Converted:")
    if isinstance(converted["large_array"], dict) and converted["large_array"].get("_type") == "large_ndarray":
        print(f"  Large array converted to metadata:")
        print(f"    Shape: {converted['large_array']['shape']}")
        print(f"    Sample size: {len(converted['large_array']['sample'])}")
    else:
        print(f"  Array size: {len(converted['large_array'])}")

    # 검증
    is_valid, errors = validate_serializable(converted)
    print(f"\n🔍 Validation: {'✅ PASS' if is_valid else '❌ FAIL'}")

    return is_valid


def test_error_tracking():
    """에러 추적 시스템 테스트"""
    print("\n" + "="*60)
    print("TEST 4: Error tracking system")
    print("="*60)

    error_tracker = get_error_tracker()

    # 가짜 serialization 에러 생성
    try:
        import msgpack
        problematic_data = {"value": np.bool_(True)}
        msgpack.packb(problematic_data)  # 이것은 실패할 것
    except Exception as e:
        print(f"\n🔴 Caught error: {type(e).__name__}: {e}")

        # 에러 추적
        error_info = error_tracker.track_error(
            e,
            context={"data": problematic_data},
            error_type="SERIALIZATION"
        )

        print(f"\n✅ Error tracked:")
        print(f"  Type: {error_info['error_type']}")
        print(f"  Class: {error_info['error_class']}")
        print(f"  Message: {error_info['error_message']}")

        if "analysis" in error_info:
            print(f"\n📊 Analysis:")
            for suggestion in error_info["analysis"].get("suggestions", []):
                print(f"  💡 {suggestion}")

    print(f"\n📁 Log files created in: logs/errors/")
    return True


def test_msgpack_integration():
    """msgpack 직렬화 통합 테스트"""
    print("\n" + "="*60)
    print("TEST 5: msgpack serialization integration")
    print("="*60)

    try:
        import msgpack
    except ImportError:
        print("⚠️  msgpack not installed, skipping test")
        return True

    # 문제가 되었던 데이터 구조
    problematic_data = {
        "verdict": "FAKE",
        "confidence": np.float64(0.87),
        "biological_result": {
            "is_valid": np.bool_(False),
            "score": np.float64(0.45)
        }
    }

    print("\n❌ Before conversion (would fail):")
    print(f"  confidence: {type(problematic_data['confidence']).__name__}")
    print(f"  biological_result.is_valid: {type(problematic_data['biological_result']['is_valid']).__name__}")

    # 변환
    converted = convert_to_serializable(problematic_data)

    print("\n✅ After conversion:")
    print(f"  confidence: {type(converted['confidence']).__name__}")
    print(f"  biological_result.is_valid: {type(converted['biological_result']['is_valid']).__name__}")

    # msgpack 직렬화 시도
    try:
        packed = msgpack.packb(converted)
        unpacked = msgpack.unpackb(packed)
        print(f"\n✅ msgpack serialization: SUCCESS")
        print(f"  Packed size: {len(packed)} bytes")
        print(f"  Unpacked data: {unpacked}")
        return True
    except Exception as e:
        print(f"\n❌ msgpack serialization: FAILED")
        print(f"  Error: {e}")
        return False


def main():
    """모든 테스트 실행"""
    print("\n" + "🧪 "*30)
    print("TruthLens Serialization Fix - Test Suite")
    print("🧪 "*30)

    tests = [
        ("Basic numpy type conversion", test_basic_conversion),
        ("Biological result structure", test_biological_result_structure),
        ("Large array handling", test_large_array_handling),
        ("Error tracking system", test_error_tracking),
        ("msgpack integration", test_msgpack_integration)
    ]

    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed))
        except Exception as e:
            print(f"\n❌ Test '{name}' crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))

    # 결과 요약
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)

    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)

    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status}: {name}")

    print(f"\n📊 Result: {passed_count}/{total_count} tests passed")

    if passed_count == total_count:
        print("\n🎉 All tests passed! Serialization fix is working correctly.")
        return 0
    else:
        print(f"\n⚠️  {total_count - passed_count} test(s) failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
