# TruthLens DeepFake Detection - 사용자 가이드

## 목차

1. [시작하기](#시작하기)
2. [단일 파일 분석](#단일-파일-분석)
3. [YouTube URL 분석](#youtube-url-분석)
4. [배치 처리](#배치-처리)
5. [결과 해석](#결과-해석)
6. [고급 기능](#고급-기능)
7. [FAQ](#faq)

---

## 시작하기

### UI 실행

```bash
# 가상환경 활성화
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

# Ollama 서버 확인
ollama list

# UI 시작
python src/ui_gradio.py
```

브라우저에서 http://localhost:7860 접속

---

## 단일 파일 분석

### 1. 파일 업로드 방식

1. **"단일 분석"** 탭 선택
2. **"📁 파일 업로드"** 탭 클릭
3. 파일 선택:
   - 비디오: MP4, AVI, MOV, MKV, WebM
   - 이미지: JPG, PNG, BMP, GIF, WebP
   - 오디오: MP3, WAV, FLAC, AAC
4. **"분석 시작"** 버튼 클릭
5. 결과 확인 (30초~2분 소요)

### 2. 분석 결과

#### 판정 결과
- **REAL**: 진짜 (조작되지 않음)
- **FAKE**: 딥페이크 (조작 의심)
- **UNCERTAIN**: 불확실 (추가 검토 필요)

#### 신뢰도
- **90% 이상**: 매우 확실
- **75-90%**: 높은 신뢰도
- **60-75%**: 중간 신뢰도
- **60% 미만**: 낮은 신뢰도 (전문가 검토 권장)

---

## YouTube URL 분석

### 1. URL 입력 방식

1. **"단일 분석"** 탭 선택
2. **"🔗 URL 입력"** 탭 클릭
3. URL 입력:
   ```
   https://www.youtube.com/watch?v=VIDEO_ID
   ```
4. **"분석 시작"** 클릭
5. 다운로드 및 분석 진행 (1~5분 소요)

### 2. 지원 플랫폼

| 플랫폼 | 지원 여부 | 예시 URL |
|--------|---------|---------|
| **YouTube** | ✅ | youtube.com/watch?v=... |
| **YouTube Shorts** | ✅ | youtube.com/shorts/... |
| **Twitter/X** | ✅ | twitter.com/.../status/... |
| **Facebook** | ✅ | facebook.com/watch/... |
| **Instagram** | ✅ | instagram.com/p/... |
| **TikTok** | ✅ | tiktok.com/@.../video/... |
| **Vimeo** | ✅ | vimeo.com/... |

### 3. 품질 설정

기본적으로 **720p** 품질로 다운로드됩니다.
- 빠른 분석: 480p
- 균형: 720p (권장)
- 고품질: 1080p

---

## 배치 처리

### 1. 여러 파일 업로드

1. **"배치 처리"** 탭 선택
2. **"📁 여러 파일"** 탭 클릭
3. 파일 선택 (여러 개)
4. **"배치 분석 시작"** 클릭
5. 진행 상황 모니터링

### 2. 여러 URL 입력

1. **"배치 처리"** 탭 선택
2. **"🔗 여러 URL"** 탭 클릭
3. 각 줄에 하나씩 URL 입력:
   ```
   https://www.youtube.com/watch?v=VIDEO1
   https://www.youtube.com/watch?v=VIDEO2
   https://twitter.com/.../status/...
   ```
4. **"배치 분석 시작"** 클릭

### 3. 혼합 사용

파일과 URL을 동시에 입력 가능합니다.
- 시스템이 자동으로 구분하여 처리
- 결과 테이블에 소스 정보 표시

### 4. 결과 다운로드

- **CSV 다운로드**: 스프레드시트로 분석
- **JSON 다운로드**: 상세 데이터 포함

---

## 결과 해석

### 1. 분석 점수

| 항목 | 설명 | 정상 범위 |
|------|------|----------|
| **Visual Score** | 시각적 이상 탐지 | 0.0~0.3 |
| **Audio Score** | 음성 조작 탐지 | 0.0~0.3 |
| **Biological Score** | 생체신호 이상 | 0.0~0.2 |
| **Final Score** | 최종 융합 점수 | 0.0~0.3 (진짜) |

**점수가 높을수록 FAKE 가능성 증가**

### 2. 주요 증거

#### 생체신호 이상 예시

```
[CRITICAL] 눈 깜빡임이 전혀 감지되지 않음
→ 정상인은 분당 15-20회 깜빡임
→ 딥페이크에서 흔히 발생하는 현상

[HIGH] rPPG 심박 신호 품질 매우 낮음 (SNR: -3.45dB)
→ 진짜 영상은 통상 -2.0dB 이상
→ 합성 영상에서 심박 신호 검출 불가
```

#### 시각적 이상 예시

```
[MEDIUM] 영상 품질이 일반 수준보다 낮음
→ 압축 또는 재합성 과정 거쳤을 가능성
→ Laplacian 분산: 45.2 (정상: 60 이상)
```

### 3. XAI 설명

AI 시스템이 생성한 설명:
- 가장 결정적인 증거 먼저 제시
- 전문 용어에 쉬운 설명 추가
- 불확실한 부분 명시

**예시:**
```
종합적으로, 생리학적으로 불가능한 특징들이 다수 발견되어
합성 영상일 가능성이 매우 높은 것으로 판단됩니다.

다만, 영상 품질이 낮아 일부 분석이 제한적이었으므로,
중요한 결정에는 전문가의 추가 검토를 권장합니다.
```

### 4. 상세 분석 테이블

| 분석 모듈 | 메트릭 | 값 | 상태 |
|---------|--------|-----|------|
| 생체신호 | 눈 깜빡임 횟수 | 0회 | ⚠️ 이상 |
| 생체신호 | 심박수 | 0 BPM | ⚠️ 이상 |
| 생체신호 | rPPG SNR | -3.45dB | ⚠️ 이상 |
| 시각 | 영상 품질 | 45.2 | ⚠️ 주의 |
| 오디오 | 음성 일관성 | 0.78 | ✅ 정상 |

---

## ADAG 적대적 테스트

### 1. ADAG Testing 페이지

ADAG(Anti-Detection Adversarial Generator)는 TruthLens 탐지 시스템의 견고성을 테스트하기 위한 Red Team 도구입니다.

1. **"ADAG Testing"** 사이드바 메뉴 선택
2. 미디어 파일 업로드 또는 텍스트 입력
3. 적용할 모듈 선택:
   - **BiologicalSignalInjector**: 가짜 심박 신호와 눈깜빡임 주입
   - **GANFingerprintDisruptor**: GAN 생성 이미지의 주파수 패턴 교란
   - **TemporalConsistencyManipulator**: 비디오 프레임 간 일관성 조작
   - **TextHumanizer**: AI 생성 텍스트의 통계적 패턴 교란
4. 강도 조절 (기본값: 0.03)
5. **"ADAG 처리 시작"** 클릭

### 2. ADAG 결과 해석

#### 품질 지표
| 지표 | 의미 | 좋은 값 |
|------|------|---------|
| SSIM | 원본과의 구조적 유사도 | > 0.90 (녹색) |
| PSNR | 신호 대 잡음비 | > 35 dB (녹색) |
| QDI | 종합 품질 저하 지수 | > 0.85 (녹색) |
| DER | 탐지 우회율 | 높을수록 탐지 취약 |

#### Red Team 권고사항
- SSIM이 높으면: 탐지 우회 효과 제한적, 강도 증가 권장
- SSIM이 낮으면: 품질 저하 우려, 강도 감소 권장
- DER이 50% 이상이면: 해당 에이전트 탐지 강화 필요

### 3. ADAG CLI 사용법

```bash
# BiologicalSignalInjector (비디오)
python3 ADAG/adag_biological_signal_injector.py \
  -i input_video.mp4 -o output_video.mp4 \
  --heart-rate 72 --amplitude 0.005

# GANFingerprintDisruptor (이미지)
python3 ADAG/adag_gan_fingerprint_disruptor.py \
  -i input_image.jpg -o output_image.jpg \
  --intensity 0.3 --method combined

# TemporalConsistencyManipulator (비디오)
python3 src/adag_temporal_manipulator.py \
  -i input_video.mp4 -o output_video.mp4 \
  --intensity 0.5 --strategy combined

# TextHumanizer (텍스트)
python3 src/adag_text_humanizer.py \
  -i input_text.txt -o output_text.txt \
  --intensity 0.03 --language ko --strategy combined
```

---

## 고급 기능

### 1. JSON 데이터 내보내기

**"원본 데이터 (JSON)"** 탭에서 전체 분석 결과 확인:

```json
{
  "verdict": "FAKE",
  "confidence": 0.873,
  "evidence": [
    {
      "category": "biological",
      "severity": "CRITICAL",
      "finding": "눈 깜빡임이 전혀 감지되지 않음",
      "confidence": 0.98
    }
  ],
  "fusion_scores": {
    "visual": 0.65,
    "audio": 0.72,
    "biological": 0.95
  }
}
```

### 2. 감사 로그

분석 기록은 자동으로 저장됩니다:
- 위치: `logs/audit/audit_YYYYMMDD.jsonl`
- 형식: JSONL (줄별 JSON)
- 보관: AI 기본법 준수 (최소 7년)

### 3. 이의 제기

AI 판정에 동의하지 않는 경우:
1. 결과 화면에서 "이의 제기" 링크 클릭
2. 사유 작성
3. 전문가 검토 요청
4. 3영업일 내 답변

---

## FAQ

### Q1. 분석 시간이 얼마나 걸리나요?

**단일 파일:**
- 이미지: 10-30초
- 오디오 (30초): 30초-1분
- 비디오 (30초): 1-2분
- 비디오 (5분): 3-5분

**URL 다운로드:**
- YouTube (720p): 추가 1-3분
- 네트워크 속도에 따라 변동

### Q2. 어떤 비디오가 가장 정확하게 분석되나요?

**권장 조건:**
- 해상도: 720p 이상
- 길이: 10초 이상
- 얼굴: 정면 촬영, 가려지지 않음
- 조명: 밝고 균일
- 압축: 최소 (원본에 가까울수록 좋음)

**어려운 조건:**
- 저해상도 (480p 이하)
- 짧은 영상 (5초 이하)
- 측면/후면 촬영
- 어두운 환경
- 과도한 압축

### Q3. 왜 UNCERTAIN 판정이 나오나요?

**가능한 이유:**
1. 영상 품질이 낮음
2. 얼굴이 잘 보이지 않음
3. 영상이 너무 짧음
4. 모달리티 간 점수 불일치
5. 신뢰도가 임계값 미만

**대처 방법:**
- 더 긴 영상 사용
- 고화질 버전 확보
- 전문가 검토 요청

### Q4. 개인정보는 안전한가요?

**예, 안전합니다:**
- ✅ 모든 AI 처리는 로컬 (Ollama)
- ✅ 외부 서버 전송 없음
- ✅ 분석 완료 후 임시 파일 즉시 삭제
- ✅ 로그에는 파일 해시만 기록 (원본명 제외)
- ✅ AI 기본법 완벽 준수

### Q5. YouTube 영상을 다운로드해도 되나요?

**법적 고려사항:**
- 개인적 연구/분석 목적은 일반적으로 허용
- 상업적 사용은 저작권 확인 필요
- 본 시스템은 법정 증거 목적으로 설계됨

**권장 사항:**
- 공개된 영상 위주로 분석
- 다운로드 영상은 분석 후 삭제
- 상업적 사용 시 법률 자문 권장

### Q6. 모바일에서 사용 가능한가요?

**현재 상태:**
- ✅ 모바일 브라우저로 UI 접속 가능
- ⚠️ 파일 업로드만 지원 (URL 입력 권장)
- ❌ 네이티브 앱은 개발 중

**최적 환경:**
- PC/노트북 사용 권장
- Chrome, Firefox 브라우저

---

## 문의 및 지원

### 기술 지원
- Email: support@truthlens.ai
- GitHub Issues: [링크]

### 법률 자문
- AI 기본법 관련 문의
- 이의 제기 절차

### 기능 요청
- 새로운 플랫폼 지원 요청
- UI 개선 제안

---

**도움이 되셨나요?** 💡

더 자세한 기술 정보는 [기술 문서](TECHNICAL_ARCHITECTURE.md)를 참조하세요.
