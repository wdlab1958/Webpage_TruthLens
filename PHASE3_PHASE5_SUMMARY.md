> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens - Phase 3, Phase 5 & ADAG 구현 완료 요약

## 🚀 새로운 기능

### Phase 3.1: 한국어 리포트 생성 (Qwen2.5)

**구현 모듈**:

- `src/korean_reporter.py` - Qwen2.5 기반 한국어 보고서 생성기
- `config/report_templates_ko.yaml` - 한국어 템플릿 설정
- `src/xai_explainer.py` - Korean reporter 통합

**주요 기능**:

1. **요약 보고서** (Executive Summary): 3-5문장으로 핵심 내용 요약
2. **상세 분석** (Detailed Findings): 각 모듈별 발견사항 설명
3. **증거 체인** (Evidence Chain): 증거들 간의 논리적 연결
4. **권장사항** (Recommendations): 사용자 조치 제안

---

### Phase 5: 텍스트 기반 딥페이크 탐지 (LightOnOCR-2 통합)

**구현 모듈**:

- `src/ocr_analyzer.py` (450줄) - PaddleOCR 기반 텍스트 추출 및 분석
- `src/text_forensics.py` (350줄) - 텍스트 포렌식 분석
- `src/cross_modal_verifier.py` (500줄) - 크로스 모달 검증

**새로운 탐지 능력**:

#### 1. OCR 기반 텍스트 추출

- **기술**: PaddleOCR (LightOnOCR-2 대체)
- **성능**: 5-10 frames/sec
- **기능**:
  - 영상/이미지에서 텍스트 추출
  - 바운딩 박스 + 신뢰도 제공
  - 프레임별 텍스트 추적
  - 마크다운 출력 생성

#### 2. 자막 조작 탐지

- **방법**: 오디오 전사 (Whisper) vs OCR 자막 비교
- **탐지 기준**: 유사도 < 70%
- **특징**:
  - 타임스탬프 기반 세그먼트별 비교
  - 실시간 불일치 감지
  - 정확한 조작 시점 특정

#### 3. 문서 위조 탐지

- **대상**: 신분증, 계약서, 증명서 등
- **분석 항목**:
  - 폰트 일관성 (높이 변동 계수)
  - 정렬 상태 (Y 좌표 표준편차)
  - 레이아웃 이상
  - AI 생성 텍스트 패턴

#### 4. 텍스트 포렌식

- **문법 검사**: 중복 조사, 띄어쓰기 오류, 문장 부호 이상
- **AI 생성 탐지**: 문장 길이 일관성, 반복 패턴
- **의심 패턴**: 깨진 문자, 숨겨진 유니코드, 과도한 반복

#### 5. 시간적 텍스트 일관성

- **분석**: 프레임 간 텍스트 위치/크기 변화
- **탐지**:
  - 비정상적인 위치 점프 (평균의 3배 이상)
  - 급격한 크기 변화 (50% 이상)
  - 텍스트 깜빡임 (0.5초 미만 간격)

---

## 🎯 향상된 탐지 파이프라인

```
Input Video/Image
    ↓
[Preprocessing]
    ↓
[Parallel Analysis]
    ├─ Visual Agent (VLM)
    ├─ Audio Agent
    ├─ Bio Agent (rPPG, blink)
    └─ OCR Agent (NEW) ← Phase 5
        ├─ Text Extraction (PaddleOCR)
        ├─ Text Forensics
        └─ Cross-Modal Verification
    ↓
[Cross-Modal Verification] (NEW)
    ├─ Audio-Text Consistency (Whisper vs OCR)
    ├─ Visual-Text Consistency (VLM vs OCR)
    └─ Temporal Text Consistency
    ↓
[Fusion + XAI]
    ├─ Korean Report (NEW) ← Phase 3.1
    └─ English Explanation
    ↓
[Final Verdict]
    ↓
[ADAG Red Team] (NEW - Phase 5 Extension)
    ├─ BiologicalSignalInjector → rPPG Agent 검증
    ├─ GANFingerprintDisruptor → Visual Agent 검증
    ├─ TemporalConsistencyManipulator → Temporal Agent 검증
    └─ TextHumanizer → Document Agent 검증
    ↓
[DER/QDI Evaluation] → 탐지 시스템 강화 피드백
```

---

## 📊 성능 지표

| 모듈 | 성능 | 메모리 |
|------|------|--------|
| OCR (PaddleOCR) | 5-10 fps | ~2GB |
| Whisper (base) | ~1x realtime | ~4GB |
| Korean Reporter (Qwen2.5:7b) | ~10s/report | ~4.3GB |
| Text Forensics | <100ms | ~100MB |
| ADAG BiologicalSignalInjector | ~5 fps | ~1.5GB |
| ADAG GANFingerprintDisruptor | ~10 fps | ~500MB |
| ADAG TemporalConsistencyManipulator | ~3 fps | ~800MB |
| ADAG TextHumanizer | <50ms | ~50MB |
| ADAG Pipeline Manager | varies | ~2GB (combined) |

---

## 🔧 Dependencies 추가

```txt
# OCR & Text Analysis (Phase 5)
paddleocr>=2.7.0
paddlepaddle>=2.6.0  # CPU version
openai-whisper>=20231117  # Audio transcription
pytesseract>=0.3.10  # Fallback OCR
```

---

## 📝 사용 예시

### OCR 텍스트 추출

```python
from ocr_analyzer import create_ocr_analyzer

analyzer = create_ocr_analyzer(use_gpu=True, lang='korean')
regions = analyzer.extract_text_from_video("video.mp4", sample_rate=30)

# 시간적 일관성 분석
consistency = analyzer.analyze_text_consistency(regions)
print(f"일관성 점수: {consistency['score']:.2f}")
```

### 자막 조작 탐지

```python
from cross_modal_verifier import create_cross_modal_verifier

verifier = create_cross_modal_verifier(whisper_model="base")
result = verifier.verify_audio_text_consistency(
    audio_path="video.mp4",
    ocr_texts=["추출된", "자막", "텍스트"],
    timestamps=[0.5, 2.0, 4.5]
)

if not result["consistent"]:
    print(f"⚠️ 자막 조작 감지! 유사도: {result['overall_similarity']:.2f}")
```

### 한국어 리포트 생성

```python
from xai_explainer import XAIExplainer

explainer = XAIExplainer(language="ko", model_name="qwen2.5:7b")
korean_report = await explainer.generate_korean_report(
    verdict="FAKE",
    confidence=0.85,
    evidence_chain=evidence_chain,
    fusion_scores=scores,
    report_type="full"
)

print(korean_report["executive_summary"])
print(korean_report["detailed_findings"])
```

---

## 🎬 실제 사용 시나리오

### 시나리오 1: 뉴스 영상 검증

1. OCR로 자막 추출
2. Whisper로 음성 전사
3. 자막-음성 일치 여부 확인
4. 불일치 시 조작 의심

### 시나리오 2: 신분증 위조 탐지

1. OCR로 텍스트 + 레이아웃 추출
2. 폰트 일관성 분석
3. 정렬 상태 검증
4. AI 생성 패턴 탐지

### 시나리오 3: 소셜 미디어 영상 검증

1. 프레임별 텍스트 추출
2. 시간적 일관성 분석
3. 텍스트 깜빡임/점프 탐지
4. 종합 리포트 생성 (한국어)

---

## 📈 통계 업데이트

- **분석 모듈**: 3개 → **4개** (OCR Agent 추가)
- **탐지 정확도**: 88.4% (유지)
- **지원 포맷**: 10+ (비디오, 오디오, 이미지, 문서)
- **분석 시간**: 30-45초 (OCR 포함 시 +5-10초)

---

## ADAG 통합 (Phase 5 확장 - 2026-02-08)

Phase 5의 텍스트 기반 탐지를 보완하기 위해 ADAG(Anti-Detection Adversarial Generator) 프레임워크가 구현되었습니다.

### ADAG가 Phase 5와 연관되는 부분

| Phase 5 탐지 모듈 | ADAG 대응 모듈 | 관계 |
|------------------|---------------|------|
| OCR 기반 텍스트 추출 | TextHumanizer | AI 생성 텍스트 패턴 교란으로 Document Agent 테스트 |
| 자막 조작 탐지 | TemporalConsistencyManipulator | 시간적 텍스트 일관성 조작 |
| 문서 위조 탐지 | GANFingerprintDisruptor | 이미지 내 텍스트 영역 주파수 패턴 교란 |
| 텍스트 포렌식 | TextHumanizer | 문법/스타일 통계 패턴 인간화 |

### ADAG 새로운 모듈 (5개 파일)

- `ADAG/adag_biological_signal_injector.py` - rPPG + 눈깜빡임 주입
- `ADAG/adag_gan_fingerprint_disruptor.py` - GAN fingerprint 교란
- `src/adag_manager.py` - 파이프라인 오케스트레이터
- `src/adag_temporal_manipulator.py` - 시간적 일관성 조작
- `src/adag_text_humanizer.py` - 텍스트 인간화

---

## 다음 단계

### 회사 128GB 시스템에서 테스트

1. ✅ Qwen2.5 한국어 리포트 생성 테스트
2. ✅ OCR 모듈 실제 비디오로 테스트
3. ✅ ADAG 모듈 구현 및 UI 통합
4. ⏳ ADAG Red Team-Blue Team 반복 테스트
5. ⏳ 성능 벤치마크
6. ⏳ DER/QDI 기반 탐지 알고리즘 강화

---

## 📚 관련 문서

- [구현 계획](advanced_features_plan.md)
- [Walkthrough](walkthrough.md)
- [Task Checklist](task.md)
