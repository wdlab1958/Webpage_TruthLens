# 시각적 분석 모듈 워크플로우 및 알고리즘 분석

## 📋 문제 상황

**보고된 문제:**
- UI 상세 분석에서 **평균 라플라시안 분산**과 **얼굴 검출율**이 항상 **0.00, 0.0%**로 표시됨
- 시각적 분석 모듈의 처리 알고리즘에 문제가 있는 것으로 추정

---

## 🔍 현재 워크플로우 분석

### 1. 전체 흐름도

```
입력 (비디오/이미지)
    ↓
[preprocess_node]
    ↓
프레임 추출 → frames[] 배열
    ↓
[visual_analysis_node] ← 여기서 문제 발생
    ↓
    ├─ enable_vlm == True?
    │   ├─ Yes → VLMAnalyzer
    │   │          └─ analyze_frame_sequence()
    │   │              └─ _aggregate_results()
    │   │                  └─ visual_result 생성
    │   │
    │   └─ No/Fail → OpenCVFallbackAnalyzer
    │                  └─ analyze_frame() × N
    │                      └─ opencv_results[]
    │                          └─ visual_result 생성
    ↓
visual_result → UI 표시
```

### 2. visual_analysis_node 코드 (main.py:218-279)

```python
async def visual_analysis_node(state: DetectionState) -> Dict:
    """시각적 분석 노드 (VLM 기반)"""

    if enable_vlm:
        # VLM 경로
        vlm_analyzer = VLMAnalyzer(model_type="primary")
        vlm_result = await vlm_analyzer.analyze_frame_sequence(
            frames=state["frames"],
            num_samples=5,
            sample_strategy="uniform"
        )
        visual_result = vlm_result
        visual_result["method"] = "vlm"

    else:
        # OpenCV Fallback 경로
        fallback_analyzer = OpenCVFallbackAnalyzer()
        opencv_results = [fallback_analyzer.analyze_frame(frame)
                         for frame in sample_frames]

        visual_result = {
            "face_anomalies": {...},
            "fake_probability": avg_fake_prob,
            "method": "opencv_fallback",
            "opencv_metrics": opencv_results[0].get("opencv_metrics", {})
        }

    return {**state, "visual_result": visual_result, ...}
```

### 3. VLMAnalyzer 분석

**파일**: `src/vlm_analyzer.py`

**analyze_frame_sequence() 반환값** (line 203-255):
```python
{
    'face_anomalies': {'score': float, 'description': str, ...},
    'lighting_inconsistencies': {...},
    'texture_artifacts': {...},
    'anatomical_issues': {...},
    'compression_artifacts': {...},
    'overall_suspicion': float,
    'fake_probability': float,
    'confidence': float,
    'summary': str,
    'num_frames_analyzed': int,
    'total_frames': int,
    'sample_indices': list
}
```

**❌ 문제**: `average_laplacian`, `face_detection_rate` 필드가 **없음**

### 4. OpenCVFallbackAnalyzer 분석

**파일**: `src/vlm_analyzer.py:386-430`

**analyze_frame() 코드**:
```python
def analyze_frame(frame: np.ndarray) -> Dict[str, Any]:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Blur detection (Laplacian variance)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    blur_score = laplacian.var()  # ← 라플라시안 계산됨!

    # Edge density
    edges = cv2.Canny(gray, 100, 200)
    edge_density = np.sum(edges > 0) / edges.size

    # Color distribution
    color_std = np.std(frame, axis=(0, 1)).mean()

    return {
        'face_anomalies': {...},
        'fake_probability': float(fake_prob),
        'opencv_metrics': {
            'blur_score': float(blur_score),  # ← 이름이 다름!
            'edge_density': float(edge_density),
            'color_std': float(color_std)
        }
    }
```

**❌ 문제**:
1. `blur_score`는 계산되지만 `average_laplacian`이라는 이름으로 반환되지 않음
2. 얼굴 검출이 **전혀 수행되지 않음** (face_detection_rate 없음)
3. 개별 프레임의 blur_score만 있고, 전체 평균이 계산되지 않음

### 5. UI 표시 코드 (ui_utils.py:224-233)

```python
rows.append({
    "분석 모듈": "시각적 분석",
    "메트릭": "평균 라플라시안 분산",
    "값": f"{visual.get('average_laplacian', 0):.2f}",  # ← 항상 0
    "상태": "의심스러움" if visual.get("is_suspicious") else "정상"
})
rows.append({
    "분석 모듈": "시각적 분석",
    "메트릭": "얼굴 검출율",
    "값": f"{visual.get('face_detection_rate', 0) * 100:.1f}%",  # ← 항상 0%
    "상태": "정상" if visual.get('face_detection_rate', 0) > 0.5 else "의심스러움"
})
```

**❌ 문제**:
- UI는 `average_laplacian`과 `face_detection_rate`를 기대
- 하지만 visual_result에 이 필드들이 **존재하지 않음**
- 기본값 0이 항상 표시됨

---

## 🐛 근본 원인

### 원인 1: 필드명 불일치
- OpenCV는 `blur_score` 계산
- UI는 `average_laplacian` 기대
- 매핑이 되지 않음

### 원인 2: 평균 계산 누락
- OpenCV fallback에서 개별 프레임의 blur_score만 계산
- 전체 프레임의 평균이 visual_result에 추가되지 않음

### 원인 3: 얼굴 검출 미구현
- OpenCVFallbackAnalyzer에 얼굴 검출 코드가 **전혀 없음**
- VLMAnalyzer도 얼굴 검출율을 반환하지 않음

### 원인 4: VLM 경로의 메트릭 누락
- VLM 분석 시에도 `average_laplacian`, `face_detection_rate`가 필요
- 하지만 VLM은 이미지 분석만 하고 OpenCV 메트릭을 계산하지 않음

---

## 💡 해결 방안

### 방안 1: OpenCVFallbackAnalyzer 개선

**추가할 기능:**
1. 얼굴 검출 구현 (Haar Cascade 또는 DNN)
2. 프레임별 라플라시안 분산 계산 (이미 있음)
3. 프레임별 얼굴 검출 여부 추적

```python
class OpenCVFallbackAnalyzer:
    def __init__(self):
        # 얼굴 검출기 초기화
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )

    def analyze_frame(self, frame: np.ndarray) -> Dict[str, Any]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # 라플라시안 분산 계산
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        laplacian_var = laplacian.var()

        # 얼굴 검출
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
        )
        has_face = len(faces) > 0

        return {
            'laplacian_variance': float(laplacian_var),  # ← 추가
            'has_face': bool(has_face),                   # ← 추가
            'num_faces': int(len(faces)),                 # ← 추가
            # ... 기존 필드들
        }
```

### 방안 2: visual_analysis_node 개선

**OpenCV Fallback 경로 수정:**

```python
# OpenCV fallback 분석
fallback_analyzer = OpenCVFallbackAnalyzer()
opencv_results = [fallback_analyzer.analyze_frame(frame)
                 for frame in sample_frames]

# 평균 라플라시안 계산
laplacian_values = [r['laplacian_variance'] for r in opencv_results]
average_laplacian = float(np.mean(laplacian_values))

# 얼굴 검출율 계산
face_detections = [r['has_face'] for r in opencv_results]
face_detection_rate = float(np.mean(face_detections))

visual_result = {
    "face_anomalies": {...},
    "fake_probability": avg_fake_prob,
    "method": "opencv_fallback",
    "average_laplacian": average_laplacian,      # ← 추가
    "face_detection_rate": face_detection_rate,  # ← 추가
    "opencv_metrics": {
        'laplacian_values': laplacian_values,
        'face_detections': face_detections,
        # ... 기타 메트릭
    }
}
```

### 방안 3: VLM 경로에도 메트릭 추가

**VLM 분석 후 OpenCV 메트릭 추가 계산:**

```python
if enable_vlm:
    # VLM 분석
    vlm_result = await vlm_analyzer.analyze_frame_sequence(...)
    visual_result = vlm_result
    visual_result["method"] = "vlm"

    # OpenCV 메트릭 추가 계산
    fallback_analyzer = OpenCVFallbackAnalyzer()
    opencv_results = [fallback_analyzer.analyze_frame(frame)
                     for frame in sample_frames]

    # 평균 계산
    visual_result["average_laplacian"] = float(np.mean([
        r['laplacian_variance'] for r in opencv_results
    ]))
    visual_result["face_detection_rate"] = float(np.mean([
        r['has_face'] for r in opencv_results
    ]))
```

---

## 📊 수정 후 예상 출력

### visual_result 구조 (OpenCV Fallback)

```json
{
  "face_anomalies": {"score": 5, "description": "..."},
  "fake_probability": 0.65,
  "method": "opencv_fallback",
  "average_laplacian": 145.23,          // ← 추가됨!
  "face_detection_rate": 0.85,          // ← 추가됨! (85%)
  "opencv_metrics": {
    "laplacian_values": [142.5, 148.1, 145.0, 143.8, 146.8],
    "face_detections": [true, true, true, false, true],
    "blur_score": 145.23,
    "edge_density": 0.12,
    "color_std": 25.3
  }
}
```

### visual_result 구조 (VLM + OpenCV)

```json
{
  "face_anomalies": {"score": 7.2, "description": "..."},
  "fake_probability": 0.73,
  "method": "vlm",
  "average_laplacian": 145.23,          // ← OpenCV로 계산
  "face_detection_rate": 0.85,          // ← OpenCV로 계산
  "confidence": 0.92,
  "summary": "High suspicion detected in: face_anomalies",
  "num_frames_analyzed": 5,
  "total_frames": 336
}
```

---

## 🔧 수정할 파일

1. **src/vlm_analyzer.py** (line 386-430)
   - OpenCVFallbackAnalyzer.__init__() 추가
   - analyze_frame()에 얼굴 검출 추가
   - laplacian_variance, has_face, num_faces 필드 반환

2. **src/main.py** (line 254-279)
   - OpenCV fallback 경로: 평균 계산 및 visual_result에 추가
   - VLM 경로: OpenCV 메트릭 추가 계산

---

## ⚠️ 주의사항

### 얼굴 검출기 선택

**옵션 1: Haar Cascade** (현재 권장)
- 장점: OpenCV 내장, 빠름, 의존성 없음
- 단점: 정확도 낮음, 측면 얼굴 검출 어려움

**옵션 2: DNN (Caffe/TensorFlow)**
- 장점: 높은 정확도, 다양한 각도 검출
- 단점: 모델 파일 필요, 느림

**옵션 3: MediaPipe Face Detection**
- 장점: 매우 빠르고 정확
- 단점: mediapipe 의존성 (현재 문제 있음)

**권장**: 먼저 Haar Cascade로 구현 후, 필요시 DNN으로 업그레이드

---

## 📝 구현 순서

1. ✅ 워크플로우 분석 완료
2. ⏳ OpenCVFallbackAnalyzer에 얼굴 검출 추가
3. ⏳ OpenCVFallbackAnalyzer 반환값에 필드 추가
4. ⏳ visual_analysis_node에서 평균 계산 및 필드 매핑
5. ⏳ 서버 재시작
6. ⏳ UI 테스트 (평균 라플라시안 분산, 얼굴 검출율 확인)

---

---

## ADAG 관련 참고 (2026-02-08 추가)

ADAG의 **GANFingerprintDisruptor** 모듈은 시각적 분석 워크플로우를 직접 타겟팅합니다:

- FFT 마스킹: Visual Agent의 주파수 도메인 분석 (GAN fingerprint 탐지) 우회 시도
- 카메라 ISP 시뮬레이션: OpenCV Fallback의 라플라시안 분산 기반 탐지 우회 시도
- JPEG 자연화: 압축 아티팩트 분석 우회 시도

Red Team 테스트 결과에 따라 Visual Analysis 워크플로우의 탐지 임계값 및 알고리즘이 강화됩니다.

관련 파일: `ADAG/adag_gan_fingerprint_disruptor.py`, `src/adag_manager.py`

---

**작성일**: 2026-01-21 (원본) / 2026-02-08 (ADAG 추가)
**분석자**: Claude Sonnet 4.5
**상태**: 분석 완료, ADAG Red Team 테스트 진행 중
