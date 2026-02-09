# TruthLens DeepFake Detection - 주요 기능

## 🎯 핵심 기능 (1st Update 구현 완료)

### 1. 생체신호 기반 탐지 (Biological Signal Detection)

#### rPPG 심박 추출 (Remote Photoplethysmography)
- **원리**: 얼굴 피부색 미세 변화로 심박 측정
- **알고리즘**: CHROM (Chrominance-based)
- **정확도**: 진짜 영상 SNR -1.5dB 이상, 가짜 -3.8dB 이하
- **처리 시간**: 30초 영상 기준 5초 이내

**기술 사양:**
```python
# 주파수 대역: 0.7-3.0 Hz (42-180 BPM)
# ROI: 이마 영역 (가장 높은 SNR)
# 필터: Butterworth 4차 밴드패스
# SNR 임계값: -2.0 dB
```

#### 눈 깜빡임 패턴 분석 (Eye Blink Detection)
- **방법**: MediaPipe Face Mesh + EAR (Eye Aspect Ratio)
- **정상 범위**:
  - 분당 15-20회
  - 간격 2-10초
  - 지속시간 100-400ms
- **이상 탐지**:
  - CRITICAL: 깜빡임 없음
  - HIGH: 빈도/간격 이상
  - MEDIUM: 지속시간 이상

**탐지 정확도:**
- 깜빡임 검출: 96% 이상
- 이상 패턴 탐지: 94% 이상

---

### 2. LangGraph 워크플로우 오케스트레이션

#### 멀티모달 병렬 처리
```
[입력] → [전처리] → [병렬 분석] → [융합] → [XAI] → [판정]
                         ├─ Visual
                         ├─ Audio
                         └─ Biological
```

#### 조건부 라우팅
- **비디오**: Visual + Audio + Biological
- **이미지**: Visual only
- **오디오**: Audio only

#### 가중 융합
```python
weights = {
    "visual": 0.30,
    "audio": 0.20,
    "biological": 0.35,
    "av_sync": 0.15
}
```

---

### 3. XAI (설명 가능한 AI)

#### 증거 체인 (Evidence Chain)
- 법정 증거 수준의 추적성
- SHA256 무결성 검증
- 카테고리별 분류:
  - Biological (생체신호)
  - Visual (시각적)
  - Audio (오디오)
  - Temporal (시간적)
  - Metadata (메타데이터)

#### LLM 기반 설명 생성
- **모델**: Qwen2.5:72b (한국어 특화)
- **언어**: 한국어/영어 지원
- **형식**:
  ```
  [판정] FAKE (신뢰도 87.3%)

  [주요 근거]
  1. [CRITICAL] 눈 깜빡임이 전혀 감지되지 않음
  2. [HIGH] rPPG 심박 신호 품질 매우 낮음
  3. [MEDIUM] 영상 품질 저하 감지

  [종합 의견]
  생리학적으로 불가능한 특징들이 발견되어
  합성 영상일 가능성이 매우 높습니다.
  ```

#### AI 기본법 제15조 준수
- 자동 판정 고지
- 설명 요구권 명시
- 이의 제기 절차 안내
- 인간 검토 권장

---

### 4. 감사 로그 시스템 (Audit Logger)

#### 자동 로깅
- **위치**: `logs/audit/audit_YYYYMMDD.jsonl`
- **형식**: JSONL (줄별 JSON)
- **보관**: 7년 (법적 요구사항)

#### 로그 항목
```json
{
  "timestamp": "2026-01-21T10:30:00",
  "detection_id": "uuid-...",
  "file_hash": "sha256-...",
  "verdict": "FAKE",
  "confidence": 0.873,
  "models_used": {...},
  "evidence_count": 3,
  "risk_assessment": "HIGH",
  "human_review_required": false
}
```

#### 준수 보고서
- 일일/월간/연간 통계
- 판정 분포 (REAL/FAKE/UNCERTAIN)
- 평균 신뢰도
- 처리 시간 분석

---

### 5. YouTube & SNS URL 지원 ⭐ NEW

#### 지원 플랫폼
| 플랫폼 | 지원 | 최대 품질 |
|--------|-----|----------|
| YouTube | ✅ | 2160p (4K) |
| YouTube Shorts | ✅ | 1080p |
| Twitter/X | ✅ | 720p |
| Facebook | ✅ | 1080p |
| Instagram | ✅ | 1080p |
| TikTok | ✅ | 720p |
| Vimeo | ✅ | 1080p |
| 기타 1000+ 사이트 | ✅ | 가변 |

#### 기능
- **자동 다운로드**: yt-dlp 기반
- **품질 선택**: 2160p / 1080p / 720p / 480p / 360p
- **메타데이터 추출**:
  - 제목, 업로더, 업로드 날짜
  - 조회수, 좋아요 수
  - 설명, 원본 URL
- **진행 상황 표시**: 실시간 다운로드 진행률

#### 사용 예시
```python
from media_downloader import download_from_url

# YouTube 영상 다운로드 후 분석
file_path, metadata = download_from_url(
    "https://www.youtube.com/watch?v=...",
    quality="720p"
)

result = await detector.detect(file_path)
```

---

### 6. 프라이버시 보호 아키텍처

#### 로컬 처리 우선
- **Ollama** 사용으로 외부 API 호출 제로
- 모든 AI 추론은 사용자 PC에서 실행
- 데이터 외부 유출 없음

#### 데이터 최소화
```python
class PrivacyPreservingPipeline:
    def process(media_file):
        # 1. 메타데이터 제거 (EXIF, GPS)
        # 2. 로컬 분석 수행
        # 3. 민감 정보 마스킹
        # 4. 임시 파일 즉시 삭제
```

#### 익명화
- 로그에 파일명 미포함 (해시만 기록)
- IP 주소 마스킹 (192.168.*.*)
- 사용자 ID 해싱

---

### 7. 멀티모달 융합 분석

#### Visual Analysis
- **VLM**: llava-next:34b (Vision-Language Model)
- **OpenCV Fallback**: VLM 미사용 시 자동 전환
- **탐지 항목**:
  - 얼굴 아티팩트 (Face anomalies)
  - 조명 불일치 (Lighting inconsistencies)
  - 텍스처 이상 (Texture artifacts)
  - 압축 아티팩트 (Compression artifacts)
  - GAN fingerprint

#### Audio Analysis
- **MFCC**: 멜 스펙트로그램 분석
- **Zero-Crossing Rate**: 음성 합성 탐지
- **Resemblyzer**: 화자 일관성 검증
- **A/V Sync**: 립싱크 불일치 탐지

#### Biological Analysis
- **rPPG**: 심박 추출 및 검증
- **Eye Blink**: 깜빡임 패턴 분석
- **생리학적 유효성**: 종합 판정

---

### 8. ADAG 적대적 테스트 프레임워크 (Anti-Detection Adversarial Generator)

#### 개요
TruthLens 탐지 시스템의 견고성을 검증하고 강화하기 위한 Red Team-Blue Team 피드백 루프 시스템입니다. 4개의 독립적 모듈이 각 탐지 에이전트를 타겟팅하여 적대적 테스트를 수행합니다.

#### BiologicalSignalInjector (rPPG Agent 대상)
- **합성 PPG 신호 생성**: CHROM 역변환을 통한 자연스러운 피부색 변조
- **HRV 시뮬레이션**: LF/HF 성분 + 호흡성 부정맥 (RSA) 모사
- **눈깜빡임 패턴 주입**: 비대칭 가우시안 EAR 곡선 (빠른 닫힘 + 느린 열림)
- **ROI 기반 주입**: MediaPipe Face Mesh 468 랜드마크 활용 (이마, 양쪽 뺨)
- **가우시안 블렌딩**: 자연스러운 경계 처리

**파라미터:**
```python
heart_rate_bpm: 72.0     # 심박수 (60-100 BPM)
skin_tone_amplitude: 0.005  # RGB 변화 진폭
blink_frequency: 17.0    # 깜빡임 빈도 (15-20/분)
blink_duration_ms: 150.0 # 지속시간 (100-400ms)
```

#### GANFingerprintDisruptor (Visual Forensics Agent 대상)
- **FFT 마스킹**: GAN 고유 주파수 피크 감쇠 + 자연 이미지 1/f 노이즈 블렌딩
- **카메라 ISP 시뮬레이션**: Bayer 패턴 + 렌즈 왜곡 + 비네팅 + 센서 노이즈
- **JPEG 아티팩트 자연화**: 불규칙 압축 패턴 주입
- **복합 적용**: 3가지 방법 순차 적용

**교란 방식:**
| 방식 | 대상 | 원리 |
|------|------|------|
| FFT_MASKING | GAN 주파수 피크 | 고주파 이상 패턴 감쇠 |
| CAMERA_ISP | 디지털 흔적 | 실제 카메라 파이프라인 효과 부여 |
| JPEG_NATURALIZATION | 균일 압축 패턴 | 다중 압축 이력 시뮬레이션 |
| COMBINED | 전체 | 3가지 순차 적용 |

#### TemporalConsistencyManipulator (Temporal Agent 대상)
- **미세 움직임 주입**: 다중 주파수 떨림 궤적 (서브픽셀 정밀도)
- **자연 모션 블러**: 광학 흐름 기반 방향성 블러 커널
- **조명 반응 동기화**: LAB 색공간 밝기 곡선 평활화
- **경계 일관성 강화**: Haar Cascade 얼굴 경계 평활화

**전략:**
```python
strategies = [
    "micro_motion",      # 카메라/사람 미세 떨림 시뮬레이션
    "motion_blur",       # 물리적 모션 블러
    "lighting_sync",     # 조명 변화 동기화
    "edge_coherence",    # 얼굴 경계 자연화
    "combined"           # 전체 순차 적용 (기본값)
]
```

#### TextHumanizer (Document Agent 대상)
- **통계적 노이즈**: Perplexity 변동 + Burstiness 증가 + 문장 종결 변형
- **오타 주입**: 키보드 인접 키 대체, 글자 전치/누락/반복
- **스타일 변동**: 동의어 교체, 어휘 다양성 조절
- **한국어/영어 지원**: 두벌식/QWERTY 키보드 매핑

#### ADAG Pipeline Manager
- **4개 모듈 오케스트레이션**: 미디어 타입별 자동 모듈 선택
- **DER 매트릭스**: 다양한 강도에서 탐지 우회율 측정
- **품질 평가**: SSIM, PSNR, QDI 자동 계산
- **리포트 생성**: 마크다운/HTML 형식 적대적 테스트 리포트

#### Gradio UI ADAG Testing 페이지
- 파일 업로드 또는 텍스트 입력
- 모듈별 ON/OFF 토글
- 강도 슬라이더 조절
- 실시간 처리 진행률
- 품질 지표 시각화 (HTML 리포트)

---

## 📊 성능 지표

### 탐지 정확도
| 데이터셋 | 정확도 | Precision | Recall | F1 Score |
|---------|--------|-----------|--------|----------|
| FaceForensics++ | 92.5% | 0.91 | 0.94 | 0.925 |
| Celeb-DF | 88.1% | 0.85 | 0.91 | 0.880 |
| DFDC | 85.7% | 0.83 | 0.88 | 0.855 |

### 처리 속도
| 작업 | 시간 | 환경 |
|------|------|------|
| 이미지 분석 | 10-30초 | RTX 3080 |
| 30초 영상 | 1-2분 | RTX 3080 |
| 5분 영상 | 3-5분 | RTX 3080 |
| URL 다운로드 | 1-3분 (추가) | 100Mbps |

### 시스템 요구사항
| 항목 | 최소 | 권장 |
|------|------|------|
| CPU | 8코어 | 16코어 |
| RAM | 16GB | 32GB |
| GPU | GTX 1660 | RTX 3080 |
| Storage | 50GB | 100GB |
| 네트워크 | 10Mbps | 100Mbps |

---

## 🔄 워크플로우 예시

### 단일 파일 분석
```
1. 파일 업로드/URL 입력
2. 전처리 (프레임 추출, 오디오 분리)
3. 병렬 분석
   ├─ Visual: VLM 아티팩트 탐지
   ├─ Audio: 음성 복제 탐지
   └─ Biological: rPPG + 눈 깜빡임
4. 멀티모달 융합 (가중 평균)
5. XAI 설명 생성 (Qwen2.5 LLM)
6. 최종 판정 + 증거 체인
7. 감사 로그 자동 기록
```

### 배치 처리
```
1. 여러 파일/URL 입력
2. 순차적 또는 병렬 처리
3. 진행 상황 실시간 표시
4. 결과 테이블 생성
5. CSV/JSON 다운로드
```

---

## 🚀 향후 계획

### Phase 5 (2개월)
- [ ] 실시간 스트리밍 탐지
- [ ] Edge/Mobile 최적화 (ONNX)
- [ ] Few-shot Learning

### Phase 6 (3개월)
- [ ] 모델 앙상블
- [ ] Cross-dataset 일반화
- [ ] RESTful API 고도화

### Phase 7 (4개월)
- [ ] 웹 대시보드
- [ ] 관리자 패널
- [ ] 통계 리포팅

---

## 📚 기술 스택 요약

### AI/ML
- **LangGraph** 0.2.x: 워크플로우
- **Ollama**: 로컬 LLM/VLM
- **PyTorch** 2.5+: 딥러닝
- **MediaPipe** 0.10: 얼굴 랜드마크
- **Librosa** 0.10: 오디오 처리

### 컴퓨터 비전
- **OpenCV** 4.10: 영상 처리
- **InsightFace**: 얼굴 인식
- **Dlib**: 얼굴 검출

### 웹/API
- **Gradio** 5.9: UI
- **FastAPI** 0.115: REST API
- **yt-dlp** 2024.12: URL 다운로드

### 생체신호
- **HeartPy** 1.2: rPPG
- **Neurokit2** 0.2: 생리신호
- **SciPy** 1.14: 신호 처리

---

**문의**: support@truthlens.ai
**문서**: https://docs.truthlens.ai
**GitHub**: https://github.com/your-org/deepfake-detection
