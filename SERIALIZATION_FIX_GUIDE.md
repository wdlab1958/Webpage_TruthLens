# 🎯 Serialization Fix 적용 가이드

## 빠른 시작

### 1. 테스트 실행
```bash
cd /home/wdlab/ai_project/deepfake
python3 test_serialization_fix.py
```

**예상 결과:**
```
✅ PASS: Basic numpy type conversion
✅ PASS: Biological signal analysis result structure
✅ PASS: Large array handling
✅ PASS: Error tracking system
✅ PASS: msgpack integration

📊 Result: 5/5 tests passed
🎉 All tests passed! Serialization fix is working correctly.
```

### 2. 시스템 실행
```bash
# 명령줄에서 직접 실행
python3 src/main.py path/to/video.mp4 video

# 또는 Gradio UI 시작
python3 src/ui_gradio.py
```

---

## 주요 변경 사항

### 1. 새로운 파일
- ✅ `src/serialization_utils.py` - numpy 타입 변환 유틸리티
- ✅ `src/error_tracker.py` - 에러 추적 및 로깅 시스템
- ✅ `test_serialization_fix.py` - 테스트 스위트
- ✅ `ERROR_ANALYSIS_AND_FIX.md` - 상세 분석 문서

### 2. 수정된 파일
- ✅ `src/biological_signal_detector.py`
  - 모든 반환값을 Python 기본 타입으로 변환
  - `deep_convert_numpy_types()` 적용
- ✅ `src/main.py`
  - 모든 노드 함수에 `convert_to_serializable()` 적용
  - 에러 추적 및 로깅 추가

---

## 사용법

### A. 기존 코드에 적용하기

#### Before (문제 있는 코드)
```python
def analyze_something(data):
    result = {
        "mean": np.mean(data),           # numpy.float64 ❌
        "is_valid": value > threshold    # numpy.bool_ ❌
    }
    return result
```

#### After (수정된 코드)
```python
from serialization_utils import deep_convert_numpy_types

def analyze_something(data):
    result = {
        "mean": float(np.mean(data)),    # Python float ✅
        "is_valid": bool(value > threshold)  # Python bool ✅
    }
    return deep_convert_numpy_types(result)  # 안전하게 변환
```

### B. 에러 추적하기

```python
from error_tracker import get_error_tracker, safe_track_error

async def my_analysis_node(state):
    start_time = time.time()
    error_tracker = get_error_tracker()

    try:
        # 분석 로직
        result = do_analysis(state)

        # 성공 로깅
        duration = time.time() - start_time
        error_tracker.log_node_execution("my_node", "complete", duration)

        return result

    except Exception as e:
        # 에러 추적
        safe_track_error(e, {"state": state, "node": "my_node"}, "NODE_EXECUTION")

        # 실패 로깅
        error_tracker.log_node_execution("my_node", "failed", time.time() - start_time)

        # 에러 처리
        return {"skipped": True, "reason": str(e)}
```

### C. 데이터 검증하기

```python
from serialization_utils import validate_serializable

def my_function():
    result = {"value": np.float64(3.14), "flag": np.bool_(True)}

    # 변환 전 검증
    is_valid, errors = validate_serializable(result)
    if not is_valid:
        print("⚠️ Serialization errors found:")
        for error in errors:
            print(f"  - {error}")

    # 변환
    result = convert_to_serializable(result)

    # 변환 후 검증
    is_valid, errors = validate_serializable(result)
    assert is_valid, f"Still has errors: {errors}"
```

---

## 로그 파일 확인

### 로그 위치
```
logs/
└── errors/
    ├── error_20260121.jsonl       # 에러 전용 (JSON Lines)
    ├── debug_20260121.log         # 전체 디버그 로그
    └── error_20260120.jsonl.zip   # 압축된 과거 로그
```

### 로그 조회 명령어

```bash
# 에러 로그 전체 보기
cat logs/errors/error_$(date +%Y%m%d).jsonl | jq .

# 실시간 로그 모니터링
tail -f logs/errors/debug_$(date +%Y%m%d).log

# 에러만 필터링
grep ERROR logs/errors/debug_$(date +%Y%m%d).log

# Serialization 에러만 검색
cat logs/errors/error_$(date +%Y%m%d).jsonl | jq 'select(.error_type == "MSGPACK_SERIALIZATION")'
```

### 로그 예시

**성공 로그:**
```json
{
  "timestamp": "2026-01-21T14:08:55",
  "level": "INFO",
  "message": "✅ Node 'biological': complete (2.34s)"
}
```

**에러 로그:**
```json
{
  "timestamp": "2026-01-21T14:08:55",
  "error_type": "MSGPACK_SERIALIZATION",
  "error_class": "TypeError",
  "error_message": "Type is not msgpack serializable: numpy.bool",
  "context": {
    "node": "biological",
    "state": "..."
  },
  "analysis": {
    "problematic_types": [
      "root.biological_result.eye_blink.is_rate_normal: numpy.bool_"
    ],
    "suggestions": [
      "numpy 타입을 Python 기본 타입으로 변환하세요: bool(np.bool_value)"
    ]
  }
}
```

---

## 트러블슈팅

### Q1. 여전히 serialization 에러가 발생합니다
**A:** 로그를 확인하여 어떤 numpy 타입이 문제인지 파악하세요:

```bash
cat logs/errors/error_$(date +%Y%m%d).jsonl | jq '.analysis.problematic_types'
```

해당 타입을 `float()`, `int()`, `bool()`로 명시적으로 변환하세요.

### Q2. 변환 후에도 검증이 실패합니다
**A:** `deep_convert_numpy_types()`를 사용하여 재귀적으로 변환하세요:

```python
from serialization_utils import deep_convert_numpy_types

result = {...}
result = deep_convert_numpy_types(result)  # 모든 중첩된 numpy 타입 변환
```

### Q3. 로그 파일이 생성되지 않습니다
**A:** 디렉토리 권한을 확인하세요:

```bash
mkdir -p logs/errors
chmod 755 logs/errors
```

### Q4. 큰 numpy array를 변환하면 메모리가 부족합니다
**A:** `convert_to_serializable()`은 자동으로 큰 배열(1000개 이상)을 메타데이터로 변환합니다. 이 임계값을 조정하려면:

```python
# serialization_utils.py 수정
if obj.size > 5000:  # 기본값: 1000
    # 메타데이터만 저장
```

### Q5. dataclass가 직렬화되지 않습니다
**A:** `asdict()`를 사용하거나 `convert_to_serializable()`이 자동 처리합니다:

```python
from dataclasses import dataclass, asdict
from serialization_utils import convert_to_serializable

@dataclass
class MyData:
    value: float
    flag: bool

data = MyData(value=3.14, flag=True)
result = convert_to_serializable(data)  # 자동으로 dict로 변환
```

---

## 성능 영향

### 변환 오버헤드

```python
import time
import numpy as np
from serialization_utils import convert_to_serializable

# 테스트 데이터
data = {
    "array": np.random.rand(100, 100),
    "values": [np.float64(x) for x in range(1000)],
    "flags": [np.bool_(x % 2 == 0) for x in range(1000)]
}

# 성능 측정
start = time.time()
converted = convert_to_serializable(data)
duration = time.time() - start

print(f"Conversion time: {duration*1000:.2f}ms")
# 예상: 1-5ms (일반적인 분석 결과 크기)
```

**결론:** 변환 오버헤드는 무시할 수 있는 수준 (< 5ms)

---

## 체크리스트

### 배포 전 확인 사항

- [ ] 모든 테스트 통과 (`python3 test_serialization_fix.py`)
- [ ] 로그 디렉토리 생성 (`mkdir -p logs/errors`)
- [ ] 의존성 설치 확인 (`pip install msgpack loguru`)
- [ ] 기존 분석 결과와 일치성 확인
- [ ] Gradio UI에서 실제 비디오 테스트
- [ ] 로그 파일 생성 확인

### 개발 시 확인 사항

- [ ] 새 분석 함수 작성 시 `convert_to_serializable()` 적용
- [ ] numpy 타입 사용 시 명시적 변환 (`float()`, `int()`, `bool()`)
- [ ] 에러 발생 시 `safe_track_error()` 호출
- [ ] 노드 함수에 `error_tracker.log_node_execution()` 추가

---

## 추가 리소스

- 📄 [상세 분석 보고서](ERROR_ANALYSIS_AND_FIX.md)
- 🧪 [테스트 스크립트](test_serialization_fix.py)
- 🔧 [Serialization 유틸리티 코드](src/serialization_utils.py)
- 📊 [에러 추적 시스템 코드](src/error_tracker.py)

---

## 문의

문제가 지속되거나 추가 지원이 필요한 경우:
1. 로그 파일 확인 (`logs/errors/`)
2. 테스트 실행 (`python3 test_serialization_fix.py`)
3. ERROR_ANALYSIS_AND_FIX.md 참조

---

## ADAG 모듈 적용 사항

> **Update: Feb.08,2026 / Editor: Brian Lee**

ADAG 모듈에서도 동일한 직렬화 패턴이 적용됩니다:

```python
# adag_manager.py에서 결과 변환 예시
from ui_gradio import convert_numpy_types

result_data = {
    "quality_metrics": convert_numpy_types(result.quality_metrics),
    "evaluation": convert_numpy_types(result.evaluation),
}
```

ADAG 평가 지표(SSIM, PSNR, QDI, DER)는 모두 Python `float`로 반환됩니다.

---

**작성일**: 2026-01-21
**최종 수정**: 2026-02-08
**버전**: 1.1
