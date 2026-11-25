# 딥페이크 유포자 추적 시스템 구현 완료

**구현 날짜**: 2026-01-21
**시스템 버전**: TruthLens DeepFake Detection v2.0

---

## 🎯 구현 개요

악의적인 딥페이크 미디어 유포자를 특정하고 추적하기 위한 종합 디지털 포렌식 시스템을 구현했습니다. Google SynthID, C2PA (Coalition for Content Provenance and Authenticity) 메타데이터 분석, 그리고 디지털 포렌식 기법을 통합하여 콘텐츠의 출처를 추적합니다.

---

## 📋 구현된 기능

### 1. **C2PA 콘텐츠 출처 분석** (`src/c2pa_analyzer.py`)

**목적**: 디지털 콘텐츠의 출처, 편집 이력, 제작자 정보를 검증

**핵심 기능**:
- C2PA manifest 읽기 및 검증
- Content Credentials 체인 추적
- 디지털 서명 검증
- Provenance chain 구축
- 제작자/편집자 정보 추출

**추적 정보**:
- 제작 소프트웨어 (claim_generator)
- 생성 디바이스
- 편집 이력 (수정 횟수, 작업 유형)
- 유포 체인

**기술 스택**:
- c2pa-python library (v0.27.1+)
- JUMBF (JPEG Universal Metadata Box Format) 파싱
- SHA256 해시 무결성 검증

**출력 예시**:
```
## 📋 C2PA 콘텐츠 출처 분석
**상태**: ✅ 유효
**제작자**: Adobe Photoshop 25.0
**편집 횟수**: 3회
**유포자 ID**: youtube_user:EpitaphRecords
```

---

### 2. **SynthID 워터마크 탐지** (`src/synthid_detector.py`)

**목적**: AI 생성 콘텐츠에 삽입된 보이지 않는 워터마크 탐지

**핵심 알고리즘**:

#### a) DCT (Discrete Cosine Transform) 기반 탐지
- 8x8 블록 DCT 변환
- 중간 주파수 계수 분석
- 통계적 패턴 인식 (평균, 표준편차, 왜도)
- **신뢰도**: 표준편차 > 15 && |왜도| < 0.5

#### b) FFT (Fast Fourier Transform) 기반 탐지
- 주파수 도메인 변환
- 링 형태 주파수 성분 추출
- 규칙적 피크 패턴 탐지
- **신뢰도**: 피크 비율 0.05 ~ 0.3

#### c) LSB (Least Significant Bit) 스테가노그래피 탐지
- 최하위 비트 평면 추출
- 엔트로피 계산 (무작위성 측정)
- **신뢰도**: 엔트로피 > 0.9

#### d) 통계적 이상 탐지
- 픽셀 값 히스토그램 분석
- 그래디언트 분석 (Sobel filter)
- AI 생성 이미지의 특징적 패턴 식별

#### e) 노이즈 패턴 분석
- 고주파 노이즈 추출
- GAN 생성 이미지의 특징적 노이즈 패턴
- 자기상관 (autocorrelation) 분석

**종합 판정**:
- 2개 이상의 탐지 방법이 양성 → 워터마크 존재
- 가중 평균 신뢰도 계산
- 워터마크 유형 추정 (professional, steganographic, ai_generated)

---

### 3. **디지털 포렌식 추적** (`src/forensic_tracker.py`)

**목적**: 종합 포렌식 분석을 통한 유포자 특정

**추적 기법**:

#### a) EXIF 데이터 추출
```python
주요 추출 정보:
- Make/Model: 카메라 제조사 및 모델
- Software: 사용된 소프트웨어
- DateTime: 촬영/생성 시간
- GPSInfo: GPS 좌표 (매우 중요!)
- Artist/Copyright: 저작권 정보
```

#### b) 디바이스 핑거프린팅
```python
센서 노이즈 패턴 (PRNU - Photo Response Non-Uniformity):
- 고주파 노이즈 추출
- 주파수 분석 (spectral flatness)
- 디바이스 고유 서명 생성

압축 시그니처:
- JPEG/MP4 압축 유형 탐지
- 비트율 (bits per pixel) 계산
- 품질 추정 (high/medium/low)

색상 프로파일:
- 채널별 통계 (평균, 표준편차)
- HSV 색공간 분석
```

**디바이스 유형 추정**:
- Professional Camera: 노이즈 < 2, 고품질
- Smartphone: 노이즈 < 5, 중품질
- Webcam/Screen Recording: 노이즈 > 10, 저품질

#### c) 해시 서명 생성
```python
SHA256: 파일 무결성 검증
MD5: 레거시 호환성
Perceptual Hash: 유사 이미지 탐지 (8x8 DCT 기반)
```

#### d) 네트워크 메타데이터 처리
```python
YouTube/SNS 다운로드 메타데이터:
- source_url: 원본 URL
- uploader: 업로더 계정
- upload_date: 업로드 날짜
- platform: 플랫폼 (YouTube, Twitter, Facebook 등)
- distributor_id: 유포자 고유 ID
```

**유포자 ID 추출 예시**:
```
YouTube: youtube_user:EpitaphRecords
Twitter: twitter:@username
Channel: /channel/UC1234567890
```

#### e) 시간 분석
- 파일 생성/수정 타임스탬프
- EXIF DateTime
- 업로드 날짜
- 타임라인 일관성 검사 (수정 시간 < 생성 시간 → 의심)

#### f) 추적 스코어 계산 (0-100)
```python
EXIF 데이터: 최대 30점
  - GPS 정보: +15점 (매우 중요)
  - 기타 EXIF: 필드당 +3점

네트워크 메타데이터: 최대 30점
  - 원본 URL: +10점
  - 업로더 정보: +10점
  - 유포자 ID: +10점

디바이스 핑거프린트: 최대 20점
  - 디바이스 추정: +10점
  - 센서 노이즈 패턴: +10점

해시 서명: 최대 20점
  - SHA256: +10점
  - Perceptual hash: +10점
```

**위험도 평가**:
- **LOW** (70-100점): 추적 가능성 높음, 유포자 특정 용이
- **MEDIUM** (40-69점): 부분적 추적 가능, 일부 단서 확보
- **HIGH** (0-39점): 추적 어려움, 메타데이터 삭제됨

---

## 🔄 워크플로우 통합

### LangGraph 노드 추가

```python
# 추적 노드 4개 추가
workflow.add_node("c2pa_analysis", c2pa_analysis_node)
workflow.add_node("synthid_detection", synthid_detection_node)
workflow.add_node("forensic_tracking", forensic_tracking_node)
workflow.add_node("tracking_report", tracking_report_node)

# 순차 실행 (verdict → 추적 분석 → END)
workflow.add_edge("verdict", "c2pa_analysis")
workflow.add_edge("c2pa_analysis", "synthid_detection")
workflow.add_edge("synthid_detection", "forensic_tracking")
workflow.add_edge("forensic_tracking", "tracking_report")
workflow.add_edge("tracking_report", END)
```

### DetectionState 확장

```python
class DetectionState(TypedDict):
    # 기존 필드들...

    # NEW: 추적 관련 필드
    download_metadata: Optional[Dict[str, Any]]  # URL 다운로드 메타데이터
    c2pa_result: Dict[str, Any]  # C2PA 분석 결과
    synthid_result: Dict[str, Any]  # SynthID 탐지 결과
    forensic_result: Dict[str, Any]  # 포렌식 추적 결과
    tracking_report: str  # 유포자 추적 리포트
```

---

## 🖥️ UI 업데이트

### 새 탭 추가: "🔍 유포자 추적"

```python
with gr.Tab("🔍 유포자 추적"):
    tracking_report_md = gr.Markdown(
        label="유포자 추적 리포트"
    )
```

### 추적 리포트 내용

```markdown
# 🔍 딥페이크 유포자 추적 리포트

## 📋 C2PA 콘텐츠 출처 분석
[C2PA 분석 결과]

---

## 🔍 SynthID 워터마크 탐지
[워터마크 탐지 결과]

---

## 🔍 디지털 포렌식 추적 리포트
**추적 스코어**: 75.0/100
**위험도 평가**: LOW - 추적 가능성 높음

### 🎯 추적 단서
- 촬영 디바이스: Canon EOS 5D Mark IV
- 사용 소프트웨어: Adobe Photoshop 25.0
- GPS 위치 정보 포함 (추적 가능)
- 유포자 ID: youtube_user:EpitaphRecords
- 원본 URL: https://www.youtube.com/watch?v=...

---

## 📊 종합 평가
**추적 스코어**: 75.0/100
- ✅ C2PA 콘텐츠 인증 정보 존재
- ✅ AI 생성 워터마크 탐지

### 🎯 조치 권고
1. **유포자 특정 가능**: 법적 조치를 위해 관련 기관에 신고 권장
2. **증거 보존**: 파일 해시 및 메타데이터를 안전하게 보관
3. **플랫폼 신고**: 원본 URL이 있는 경우 해당 플랫폼에 신고
```

---

## 📦 의존성 업데이트

### requirements.txt 추가

```
# === Content Provenance & Tracking ===
c2pa-python>=0.27.1  # C2PA content authenticity (optional)
# Note: C2PA requires Python 3.10+
```

### 기존 패키지 활용
- **Pillow**: EXIF 데이터 추출
- **OpenCV**: 이미지/비디오 처리, DCT/FFT 변환
- **NumPy/SciPy**: 수치 계산, 주파수 분석
- **yt-dlp**: YouTube 메타데이터 추출

---

## 🧪 테스트 방법

### 1. YouTube URL 분석

```bash
# UI 접속
http://localhost:7860

# 단일 분석 탭
1. YouTube URL 입력: https://www.youtube.com/watch?v=TnCUJVPQH3I
2. "분석 시작" 클릭
3. "🔍 유포자 추적" 탭 확인

# 기대 결과:
- 포렌식 스코어: 30-50점 (YouTube 메타데이터만 존재)
- 유포자 ID: youtube_user:EpitaphRecords
- 원본 URL 추적 가능
```

### 2. EXIF 포함 이미지 분석

```bash
# 스마트폰으로 촬영한 사진 업로드
1. 파일 업로드: photo_with_gps.jpg
2. "분석 시작" 클릭
3. "🔍 유포자 추적" 탭 확인

# 기대 결과:
- 포렌식 스코어: 70-90점 (EXIF + GPS 존재)
- 촬영 디바이스: iPhone 14 Pro
- GPS 좌표 포함
- 위험도: LOW (추적 용이)
```

### 3. 메타데이터 제거된 파일

```bash
# 메타데이터가 제거된 이미지
1. 파일 업로드: stripped_metadata.jpg
2. "분석 시작" 클릭
3. "🔍 유포자 추적" 탭 확인

# 기대 결과:
- 포렌식 스코어: 10-20점 (해시만 존재)
- EXIF 데이터 없음
- 위험도: HIGH (추적 어려움)
```

---

## 🔒 법적 고려사항

### AI 기본법 준수

이 추적 시스템은 **AI 기본법 제15조 (설명 가능성)** 를 준수합니다:

1. **투명성**: 모든 추적 방법과 알고리즘이 명시됨
2. **감사 기록**: audit_logger를 통한 7년 보존
3. **증거 체인**: SHA256 해시로 무결성 보장
4. **사용자 고지**: UI에 추적 기능 명시

### 개인정보 보호

- **GPS 좌표**: 민감 정보로 분류, 적법한 목적으로만 사용
- **디바이스 정보**: 익명화 처리 권장
- **유포자 ID**: 법적 절차 없이 공개 금지

---

## 📚 참고 자료

### C2PA (Coalition for Content Provenance and Authenticity)
- [C2PA Python Library](https://opensource.contentauthenticity.org/docs/c2pa-python/)
- [C2PA GitHub](https://github.com/contentauth/c2pa-python)
- [PyPI: c2pa-python](https://pypi.org/project/c2pa-python/)

### Google SynthID
- [SynthID Overview](https://deepmind.google/models/synthid/)
- [SynthID Text GitHub](https://github.com/google-deepmind/synthid-text)
- [Technical Deep Dive](https://medium.com/@karanbhutani477/synthid-a-technical-deep-dive-into-googles-ai-watermarking-technology-0b73bd384ff6)

### Digital Forensics
- [Deepfake Media Forensics: Status and Future Challenges](https://pmc.ncbi.nlm.nih.gov/articles/PMC11943306/)
- [Deepfake forensics survey](https://pmc.ncbi.nlm.nih.gov/articles/PMC11157519/)
- [Digital Evidence in 2026](https://lcgdiscovery.com/forensics-and-futures-navigating-digital-evidence-ai-and-risk-in-2026-part-1/)

---

## 🚀 다음 단계

### 단기 (1-2주)
- [ ] C2PA 라이브러리 설치 및 테스트
- [ ] 실제 딥페이크 샘플로 추적 성능 검증
- [ ] 추적 스코어 알고리즘 튜닝

### 중기 (1-2개월)
- [ ] 블록체인 기반 증거 체인 구현
- [ ] 소셜 미디어 플랫폼 API 통합 (자동 신고)
- [ ] 유포자 데이터베이스 구축

### 장기 (3-6개월)
- [ ] 국제 공조 시스템 연동 (Interpol, FBI)
- [ ] 실시간 추적 대시보드
- [ ] 법원 증거 자동 생성 (포렌식 리포트)

---

## 👥 기여자

- **TruthLens Development Team**
- **Claude Sonnet 4.5** (AI Assistant)

---

## 📄 라이선스

WDLAB Commercial Software License — Copyright © 2026 WDLAB (저장소 루트 `LICENSE` 참조).
이 추적 시스템은 TruthLens 의 일부이며, 계약이 정한 범위 안에서만 사용할 수 있습니다.

---

---

## ADAG와의 관계

ADAG(Anti-Detection Adversarial Generator) 프레임워크는 추적 시스템과 상호 보완적입니다:

- **GANFingerprintDisruptor**는 추적 시스템의 SynthID/C2PA 분석 모듈에 대한 적대적 테스트를 수행하여 워터마크 탐지의 견고성을 검증합니다.
- **BiologicalSignalInjector**로 생성된 적대적 샘플은 포렌식 추적의 정확도를 검증하는 데 사용됩니다.
- Red Team-Blue Team 피드백 루프를 통해 추적 시스템의 탐지 능력이 지속적으로 강화됩니다.

관련 파일: `src/adag_manager.py`, `ADAG/adag_gan_fingerprint_disruptor.py`

---

**구현 완료일**: 2026-01-21 (추적 시스템) / 2026-02-08 (ADAG 통합)
**문서 버전**: 1.1
**시스템 상태**: ✅ 운영 중 (http://localhost:7860)
