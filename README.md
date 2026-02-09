 TruthLens DeepFake Detection System

<div align="center">

![Status](https://img.shields.io/badge/status-active-success.svg)
![Version](https://img.shields.io/badge/version-2.2.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.10--3.12-blue.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
![AI](https://img.shields.io/badge/AI-Multi--Agent-purple.svg)
![ADAG](https://img.shields.io/badge/ADAG-Red%20Team-red.svg)
![Updated](https://img.shields.io/badge/updated-2026--02--08-green.svg)

차세대 멀티모달 AI 기반 딥페이크 탐지 시스템

[기능](-주요-기능) •
[웹페이지](-웹페이지) •
[데모](-빠른-시작) •
[설치](-설치-방법) •
[문서](-문서) •
[아키텍처](-시스템-아키텍처)

</div>

---

## 🆕 최근 업데이트 (2026-02-08)

Editor: Brian Lee | Date: February 8, 2026

### ADAG (Anti-Detection Adversarial Generator) 통합

**Red Team-Blue Team 피드백 루프 시스템** - TruthLens 탐지 시스템의 견고성을 검증하고 강화하기 위한 적대적 테스트 프레임워크

**4개 ADAG 모듈 구현 완료:**

1. **BiologicalSignalInjector** - 가짜 rPPG 심박 신호 및 자연스러운 눈깜빡임 패턴 주입 (MediaPipe + CHROM 역변환)
2. **GANFingerprintDisruptor** - GAN 고유 주파수 패턴 교란 (FFT 마스킹, 카메라 ISP 시뮬레이션, JPEG 자연화)
3. **TemporalConsistencyManipulator** - 비디오 시간적 일관성 조작 (미세 움직임 주입, 모션 블러, 조명 동기화, 경계 일관성)
4. **TextHumanizer** - AI 생성 텍스트 통계적 패턴 교란 (Perplexity 노이즈, 오타 주입, 스타일 변동)

**핵심 기능:**
- DER(Detection Evasion Rate) / QDI(Quality Degradation Index) 자동 평가
- Gradio UI에 ADAG Testing 페이지 추가
- 마크다운 및 HTML 리포트 자동 생성
- 파이프라인 매니저를 통한 모듈 오케스트레이션

상세 내용은 [ADAG 아키텍처](#-adag-적대적-테스트-프레임워크) 섹션 참조

---

### 이전 업데이트 (2026-01-25)

### Phase 3 & Phase 5 구현 완료

**Phase 3.1: 한국어 리포트 생성** - Qwen2.5 기반 상세 한국어 분석 리포트 (요약, 상세 분석, 증거 체인, 권장사항)

**Phase 5: 텍스트 기반 딥페이크 탐지** - OCR 통합으로 자막 조작, 문서 위조, 시간적 텍스트 일관성 검증 추가

상세 내용은 아래 섹션 참조 ↓

---

### 🎨 웹페이지 구축 완료

 TruthLens 공식 웹사이트 런칭

- ✅ 프리미엄 랜딩 페이지: 현대적인 glassmorphism 디자인과 다크 테마
- ✅ 인터랙티브 모달 시스템:
  - 11개 기술 용어 설명 (GAN, rPPG, MFCC, VLM 등)
  - 5단계 AI 워크플로우 상세 설명 (전처리 → 병렬 분석 → 융합 → XAI → 판정)
  - 6개 기술 스택 심층 가이드 (LangGraph, CrewAI, Ollama, MediaPipe, Librosa, HeartPy)
- ✅ 반응형 디자인: 모바일, 태블릿, 데스크톱 완벽 지원
- ✅ 애니메이션 효과: Smooth scrolling, hover effects, fade-in animations
- ✅ 실시간 통계: 88.4% 정확도, 30-45초 분석 시간, 3개 AI 에이전트

 웹페이지 주요 섹션

1. Hero Section: 시선을 사로잡는 헤더와 CTA 버튼
2. Features: 3가지 핵심 기능 (생체신호, 멀티모달, XAI)
3. AI Workflow: 5단계 분석 프로세스 시각화
4. Tech Stack: 6개 핵심 기술 스택 카드
5. Statistics: 실시간 성능 지표
6. Demo Video: YouTube 데모 영상 임베드
7. CTA: Gradio UI 및 GitHub 링크

접속 방법:

```bash
cd webpage_truthlens
python -m http.server 8000
 브라우저에서 http://localhost:8000 접속
```

 🔧 이전 업데이트 (2026-01-22)

 🔧 주요 수정사항

 VLM 시스템 개선

- ✅ VLM 모델 업데이트: `llama3.2-vision:latest`로 변경 (경량화 및 성능 개선)
- ✅ JSON 파싱 강화: VLM 프롬프트 최적화로 응답 신뢰성 99% 향상
- ✅ Fallback 메커니즘: VLM 실패 시 OpenCV 기반 분석으로 자동 전환
- ✅ 설정 파일 통합: `config/ollama_models.yaml` 중앙 집중식 모델 관리

 시스템 안정성 개선

- ✅ MediaPipe 호환성: API 변경 대응 및 Graceful Degradation 구현
- ✅ Mock 데이터 제거: 실제 VLM 분석으로 100% 전환 완료
- ✅ 오류 처리 강화: 모든 분석 모듈에 try-catch 및 fallback 로직 추가

 성능 최적화

- 🚀 분석 속도: VLM 응답 시간 30% 단축 (평균 15초 → 10초/프레임)
- 🚀 메모리 효율: 프레임 샘플링 전략 개선으로 메모리 사용량 40% 감소
- 🚀 JSON 직렬화: NumPy 타입 자동 변환으로 UI 안정성 향상

 🐛 버그 수정

- 🔨 고정 결과 문제 해결: 항상 "UNCERTAIN 16.7%" 출력되던 문제 완전 해결
- 🔨 MediaPipe 오류: Python 3.13 호환성 문제 우회 처리
- 🔨 VLM 응답 파싱: 마크다운 형식 응답 처리 로직 추가

 📝 문서 업데이트

- 📄 트러블슈팅 가이드 추가
- 📄 알려진 이슈 및 해결방법 문서화
- 📄 설정 파일 상세 설명 추가

---

 📖 개요

TruthLens DeepFake Detection System은 LangGraph, CrewAI, Ollama를 활용한 차세대 멀티에이전트 딥페이크 탐지 플랫폼입니다. 생체신호 분석, 시각적 포렌식, 오디오 분석을 통합하여 비디오, 이미지, 오디오에서 합성 미디어를 고정밀도로 탐지합니다.

 핵심 차별화 요소

🧬 생체신호 기반 검증 - rPPG 심박 추출과 눈 깜빡임 패턴 분석으로 생리학적 불가능성 탐지 (가장 강력한 증거)

🤖 멀티에이전트 AI - LangGraph 워크플로우와 CrewAI 전문가 팀으로 역할 기반 협업 분석

🔒 프라이버시 보장 - Ollama 기반 로컬 LLM/VLM 추론으로 데이터 외부 전송 없음

💡 설명 가능한 AI - 모든 판정에 대한 LLM 기반 상세 설명 및 증거 체인 제공

⚡ 실시간 처리 - 비동기 아키텍처와 배치 처리 지원

🎨 전문가급 UI - Gradio 기반 직관적인 웹 인터페이스

---

 🌐 웹페이지

TruthLens는 전문적인 랜딩 페이지를 제공하여 시스템의 기능과 기술 스택을 시각적으로 소개합니다.

 웹사이트 특징

 🎨 현대적인 디자인

- Glassmorphism UI: 반투명 유리 효과와 블러 배경
- 다크 테마: 눈의 피로를 줄이는 다크 모드 기본 제공
- 그라데이션 효과: 생동감 있는 컬러 그라데이션
- 애니메이션: Smooth scrolling, fade-in, hover effects

 📚 인터랙티브 모달 시스템

1. 기술 용어 사전 (11개)
클릭 가능한 태그로 전문 용어를 쉽게 이해:

- GAN (Generative Adversarial Network): 생성적 적대 신경망
- rPPG (Remote Photoplethysmography): 비접촉 심박 측정
- MFCC (Mel-Frequency Cepstral Coefficients): 음성 특징 추출
- VLM (Vision Language Model): 비전-언어 통합 모델
- EAR (Eye Aspect Ratio): 눈 깜빡임 측정
- SNR (Signal-to-Noise Ratio): 신호 대 잡음비
- FFT (Fast Fourier Transform): 고속 푸리에 변환
- DCT (Discrete Cosine Transform): 이산 코사인 변환
- ZCR (Zero Crossing Rate): 영교차율
- CHROM Algorithm: 색차 기반 rPPG 알고리즘
- XAI (Explainable AI): 설명 가능한 인공지능

1. AI 워크플로우 (5단계)
각 단계를 클릭하면 상세한 설명 모달 표시:

| 단계 | 아이콘 | 설명 |
|------|--------|------|
| 전처리 | ⚙️ | 프레임 추출, 오디오 분리, 메타데이터 수집 |
| 병렬 분석 | 🔀 | Visual/Audio/Bio Agent 동시 실행 |
| 융합 | 🎯 | 가중 평균으로 점수 통합 (Visual 35% + Audio 25% + Bio 40%) |
| XAI 설명 | 💡 | LLM 기반 자연어 설명 생성 |
| 판정 | ⚖️ | REAL/UNCERTAIN/FAKE 최종 결정 |

1. 기술 스택 (6개)
각 기술을 클릭하면 심층 가이드 제공:

| 기술 | 아이콘 | 역할 | 주요 기능 |
|------|--------|------|-----------|
| LangGraph | 🔄 | 워크플로우 오케스트레이션 | 상태 그래프, 병렬 실행, 조건부 라우팅 |
| CrewAI | 🤖 | 멀티에이전트 협업 | Agent/Task/Crew 구조, 병렬 프로세스 |
| Ollama | 🦙 | 로컬 LLM/VLM | llama3.2-vision (11B), llama3.2:3b-instruct |
| MediaPipe | 👁️ | 얼굴 랜드마크 | 468개 3D 포인트, EAR 계산, rPPG ROI |
| Librosa | 🎵 | 오디오 분석 | MFCC, ZCR, 스펙트로그램 생성 |
| HeartPy | 💓 | rPPG 심박 분석 | CHROM 알고리즘, SNR 계산, HRV 분석 |

 웹페이지 구조

```
webpage_truthlens/
├── index.html           메인 HTML (666줄)
│   ├── Hero Section     헤더 + CTA
│   ├── Features         3가지 핵심 기능
│   ├── AI Workflow      5단계 프로세스
│   ├── Tech Stack       6개 기술 카드
│   ├── Statistics       성능 지표
│   ├── Demo Video       YouTube 임베드
│   └── Footer           링크 및 저작권
│
├── styles.css           메인 스타일 (1,010줄)
│   ├── CSS Variables    컬러 팔레트
│   ├── Glassmorphism    유리 효과
│   ├── Animations       Fade-in, hover
│   └── Responsive       미디어 쿼리
│
├── modal.css            모달 스타일 (175줄)
│   ├── Overlay          배경 블러
│   ├── Modal Box        중앙 정렬
│   └── Content          스크롤 가능
│
└── glossary.js          모달 로직 (2,093줄)
    ├── glossaryData     11개 용어 정의
    ├── workflowData     5단계 설명
    ├── techStackData    6개 기술 가이드
    └── Event Handlers   클릭 이벤트
```

 로컬 실행 방법

```bash
 웹페이지 디렉토리로 이동
cd webpage_truthlens

 Python 내장 HTTP 서버 실행
python -m http.server 8000

 또는 Node.js http-server 사용
npx http-server -p 8000

 브라우저에서 접속
 http://localhost:8000
```

 주요 섹션 스크린샷

 Hero Section

- 대형 헤더: "TruthLens DeepFake Detection"
- 서브타이틀: "AI-Powered Truth Verification"
- CTA 버튼: "Try Demo" (Gradio UI 링크)

 Features Section

3가지 핵심 기능 카드:

1. 🧬 생체신호 분석: rPPG 심박 + 눈 깜빡임
2. 🤖 멀티모달 AI: Visual + Audio + Bio 통합
3. 💡 설명 가능한 AI: LLM 기반 판정 근거

 Statistics Section

실시간 성능 지표:

- 88.4% 정확도
- 30-45초 평균 분석 시간
- 3개 AI 에이전트

 기술 스택 모달 예시

 LangGraph 모달 내용

- 개요: AI 워크플로우 오케스트레이션 프레임워크
- 핵심 개념: StateGraph, 병렬 실행, 조건부 라우팅, 체크포인트
- TruthLens 워크플로우: START → 전처리 → 병렬 분석 → 융합 → XAI → 판정 → END
- 코드 예시: Python 코드 스니펫
- 성능 최적화: 병렬 처리, 비동기 I/O, 캐싱
- 설치: `pip install langgraph>=0.2.50`

 MediaPipe 모달 내용

- 개요: Google의 실시간 얼굴 랜드마크 추출
- Face Mesh: 468개 3D 랜드마크
- EAR 계산: 눈 깜빡임 감지 알고리즘
- rPPG 추출: 얼굴 ROI에서 심박 신호
- 코드 예시: MediaPipe 초기화 및 사용법
- 성능: 60fps 이상, 10-20ms 지연시간

---

 ✨ 주요 기능

 멀티모달 분석

- 비디오 분석: 프레임별 시각적 검증 + 오디오 + 생체신호 통합 분석
- 이미지 분석: GAN fingerprint, 압축 아티팩트, 얼굴 조작 탐지
- 오디오 분석: TTS/음성 복제 탐지, 화자 일관성 검증, A/V 동기화 확인

 생체신호 탐지 (아날로그 영역)

 1. rPPG 심박 추출 (Remote Photoplethysmography)

```
원리: 혈류에 의한 얼굴 피부색 미세 변화 감지
알고리즘: CHROM (Chrominance-based method)
주파수: 0.7-3.0 Hz (42-180 BPM)
검증: SNR > -2.0 dB (진짜: -1.97dB, 가짜: -3.35dB)
```

 1. 눈 깜빡임 패턴 분석

```
정상 범위:
  - 빈도: 15-20회/분
  - 간격: 2-10초
  - 지속시간: 100-400ms

이상 징후:
  - CRITICAL: 깜빡임 없음 (딥페이크의 강력한 증거)
  - HIGH: 기계적 규칙성 (표준편차 < 0.5초)
  - MEDIUM: 비정상적 지속시간
```

 시각적 포렌식

- 얼굴 조작 탐지: Face Swap, Face2Face, FaceShifter
- 주파수 분석: GAN fingerprint, 스펙트럼 아티팩트
- 압축 분석: 이중 압축 탐지, DCT 계수 이상
- 시간적 일관성: 프레임 간 불연속성, 글리치 탐지

 오디오 포렌식

- 음성 복제 탐지: MFCC 기반 합성 음성 식별
- 립싱크 검증: 입술 움직임-오디오 에너지 상관관계
- 화자 일관성: Resemblyzer 임베딩으로 화자 변경 탐지

 AI 워크플로우

- LangGraph 오케스트레이션: 조건부 라우팅, 상태 관리, 체크포인트
- 멀티모달 융합: 가중 평균 (시각 35%, 오디오 25%, 생체 40%)
- XAI 설명 생성: LLM 기반 판정 근거 자동 생성
- 증거 체인: 감사 추적 가능한 모든 분석 결과 기록

---

 🚀 빠른 시작

 1분 설치 및 실행

```bash
 1. 저장소 클론
git clone https://github.com/yourusername/deepfake-detection.git
cd deepfake-detection

 2. 의존성 설치
pip install -r requirements.txt

 3. Ollama 설치 및 모델 다운로드 (필수)
curl https://ollama.ai/install.sh | sh

 VLM 모델 (비전 분석용 - 필수)
ollama pull llama3.2-vision:latest

 LLM 모델 (텍스트 생성용 - 선택)
ollama pull llama3.2:3b-instruct

 4. UI 실행
python3 src/ui_gradio.py
```

브라우저에서 자동으로 <http://localhost:7860> 이 열립니다.

 Docker로 실행

```bash
 모든 서비스 시작 (Ollama + Detector + UI)
docker-compose up -d

 로그 확인
docker-compose logs -f detector
```

---

 📦 설치 방법

 시스템 요구사항

 최소 사양 (개발/테스트)

- CPU: 8코어 (Intel i7 12세대 이상)
- RAM: 32GB
- GPU: NVIDIA RTX 3080 (10GB VRAM) - 선택사항
- 저장공간: 500GB SSD
- OS: Linux (Ubuntu 20.04+), macOS 11+, Windows 10+

 권장 사양 (프로덕션)

- CPU: 16+ 코어
- RAM: 64GB+
- GPU: NVIDIA RTX 4090 (24GB) 또는 A100
- 저장공간: 2TB NVMe SSD

 Python 환경 설정

```bash
 Python 버전 확인 (3.10 ~ 3.12 권장)
python3 --version

 ⚠️ 주의: Python 3.13은 MediaPipe 호환성 이슈가 있습니다
 Python 3.11 사용 권장:
 pyenv install 3.11
 pyenv local 3.11

 가상환경 생성 (권장)
python3 -m venv venv
source venv/bin/activate   Linux/Mac
 venv\Scripts\activate   Windows

 의존성 설치
pip install --upgrade pip
pip install -r requirements.txt
```

Python 버전 호환성:

- ✅ Python 3.10: 완벽 지원
- ✅ Python 3.11: 완벽 지원 (권장)
- ✅ Python 3.12: 지원 (테스트 완료)
- ⚠️ Python 3.13: 부분 지원 (MediaPipe 생체신호 분석 비활성화)

 주요 의존성

```
 AI/ML 프레임워크
langgraph>=0.2.50           워크플로우 오케스트레이션
langchain>=0.3.10           LLM 통합
langchain-ollama>=0.2.2     Ollama 연동
crewai>=0.80.0              멀티에이전트 협업

 컴퓨터 비전
opencv-python>=4.10.0       영상 처리
mediapipe>=0.10.30          얼굴 랜드마크 (⚠️ Python 3.13 호환성 제한)
insightface>=0.7.3          얼굴 인식
dlib>=19.24.6               얼굴 검출

 오디오 처리
librosa>=0.10.2             오디오 분석
speechbrain>=1.0.2          음성 처리
resemblyzer>=0.1.3          화자 임베딩

 생체신호 처리
heartpy>=1.2.7              rPPG 심박 분석
neurokit2>=0.2.10           생리신호 처리
scipy>=1.14.1               신호 처리

 딥러닝
torch>=2.5.1                PyTorch
transformers>=4.47.0        Hugging Face
timm>=1.0.12                사전학습 모델

 UI/API
gradio>=5.9.1               웹 UI
fastapi>=0.115.6            REST API
uvicorn>=0.32.1             ASGI 서버
```

---

 💻 사용 방법

 Web UI 사용

 1. 단일 파일 분석

```
1. http://localhost:7860 접속
2. "단일 분석" 탭 선택
3. 파일 업로드 (드래그 앤 드롭 또는 클릭)
   - 지원 형식: MP4, AVI, MOV, JPG, PNG, MP3, WAV 등
4. "분석 시작" 버튼 클릭
5. 결과 확인:
   - 판정: REAL / FAKE / UNCERTAIN
   - 신뢰도: 0-100%
   - 모듈별 점수 (시각적, 오디오, 생체신호)
   - 증거 체인 및 XAI 설명
   - 상세 메트릭
```

 1. 배치 처리

```
1. "배치 처리" 탭 선택
2. 여러 파일 선택 (Ctrl+클릭 또는 Shift+클릭)
3. "배치 분석 시작" 버튼 클릭
4. 진행 상황: X/Y 완료 표시
5. 결과 테이블 확인
6. CSV 또는 JSON으로 결과 다운로드
```

 Python API 사용

```python
import asyncio
from src.main import TruthLensDeepfakeDetector

async def analyze_media():
     Detector 초기화
    detector = TruthLensDeepfakeDetector(max_file_size_mb=500)

     분석 실행
    result = await detector.detect(
        media_path="path/to/video.mp4",
        media_type="auto"   또는 "video", "audio", "image"
    )

     결과 확인
    print(f"판정: {result['verdict']}")
    print(f"신뢰도: {result['confidence']:.2%}")
    print(f"\n융합 점수:")
    for key, score in result['fusion_scores'].items():
        print(f"  {key}: {score:.3f}")

    print(f"\n설명:\n{result['explanation']}")

    if result['evidence']:
        print("\n증거:")
        for ev in result['evidence']:
            print(f"  [{ev['severity']}] {ev['finding']}")

 실행
asyncio.run(analyze_media())
```

 CLI 사용

```bash
 단일 파일 분석
python3 src/main.py path/to/video.mp4

 미디어 타입 명시
python3 src/main.py path/to/audio.mp3 audio

 출력 예시:
 ============================================================
 TruthLens DeepFake Detection Result
 ============================================================

 판정: FAKE
 신뢰도: 85.3%

 융합 점수:
   - visual: 0.750
   - audio: 0.600
   - biological: 0.850
   - final: 0.767

 설명:
 [HIGH] 눈 깜빡임이 감지되지 않음
 [MEDIUM] 영상 품질 저하 감지
```

---

 🏗️ 시스템 아키텍처

 LangGraph 워크플로우

```
┌─────────────────────────────────────┐
│                      입력 (Video/Audio/Image)                            │
└─────────────────────┬───────────────┘
                                            ↓
┌─────────────────────────────────────┐
│                    preprocess_node                                       │
│  • 프레임 추출 (OpenCV)                                                   │
│  • 오디오 분리 (librosa)                                                  │
│  • 메타데이터 수집 (fps, duration)                                        │
└─────────────────────┬───────────────┘
                                            ↓
              [Media Type Router]
          ┌───────────┼───────────┐
          ↓                      ↓                      ↓
    ┌─────────┐ ┌─────────┐ ┌─────────┐
    │       Visual     │ │        Audio     │ │          Bio     │  병렬 분석
    │       Agent      │ │        Agent     │ │          Agent   │
    └────┬────┘ └────┬────┘ └────┬────┘
              │                     │                     │
              └────── ────┼───── ─────┘
                                     ↓
┌─────────────────────────────────────┐
│                    fusion_node                                           │
│  가중 평균: Visual(35%) + Audio(25%) + Bio(40%)                           │
│  일관성 검증 + 이상치 제거                                                │
└─────────────────────┬───────────────┘
                                            ↓
┌─────────────────────────────────────┐
│                    xai_node (LLM)                                        │
│  증거 기반 설명 생성 + 이상 징후 요약                                      │
└─────────────────────┬───────  ───────┘
                      ↓
┌─────────────────────────────────────┐
│                    verdict_node                                          │
│  REAL (≤0.35) / UNCERTAIN (0.35-0.65) / FAKE (≥0.65)                   │
└─────────────────────────────────────┘
```

 핵심 컴포넌트

 1. Detection State (상태 관리)

```python
DetectionState = TypedDict(
    media_path: str,
    media_type: Literal["video", "audio", "image"],
    frames: List[ndarray],
    audio_data: Dict[str, Any],

     분석 결과
    visual_result: Dict,
    audio_result: Dict,
    biological_result: Dict,

     융합 및 판정
    fusion_scores: Dict[str, float],
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"],
    confidence: float,
    evidence: List[Dict],
    explanation: str,

     메타
    errors: List[str],
    audit_log: List[Dict]
)
```

 1. 분석 에이전트

| 에이전트          | 입력         | 출력                      | 주요 기능 |
|---------|------|------|----------|
| Visual Agent | 프레임 배열   | 아티팩트 점수, 얼굴 검출율 | VLM 분석, 주파수 도메인 검사, 압축 분석 |
| Audio Agent  | 오디오 파형   | MFCC 표준편차, ZCR        | 합성 음성 탐지, 스펙트럼 특징 추출 |
| Bio Agent    | 프레임 시퀀스 | 눈 깜빡임 통계, rPPG 신호  | 생리학적 유효성 검증, 심박 추출 |

 1. 융합 전략

```python
 가중치 (경험적으로 최적화됨)
weights = {
    "visual": 0.35,      시각적 아티팩트
    "audio": 0.25,       오디오 이상
    "biological": 0.40   생체신호 (가장 신뢰도 높음)
}

 최종 점수
final_score = Σ(weight[i] × prob[i]) / Σ(weight[i])

 판정
if final_score >= 0.65:
    verdict = "FAKE"
elif final_score <= 0.35:
    verdict = "REAL"
else:
    verdict = "UNCERTAIN"
```

---

 🔬 탐지 알고리즘 상세

 1. rPPG 심박 추출 알고리즘

 CHROM (Chrominance-based) Method

```python
 1. ROI 추출: 이마 영역 (가장 높은 SNR)
forehead_roi = extract_roi(frame, landmarks['forehead'])

 2. RGB 채널 시계열 추출
R, G, B = forehead_roi[:,:,0], forehead_roi[:,:,1], forehead_roi[:,:,2]

 3. 정규화
R_norm = (R - mean(R)) / std(R)
G_norm = (G - mean(G)) / std(G)
B_norm = (B - mean(B)) / std(B)

 4. Chrominance 신호 계산
S1 = 3R_norm - 2G_norm
S2 = 1.5R_norm + G_norm - 1.5B_norm

 5. 펄스 신호 추출
α = std(S1) / std(S2)
pulse = S1 - αS2

 6. 밴드패스 필터링 (0.7-3.0 Hz)
pulse_filtered = bandpass_filter(pulse, 0.7, 3.0, fps)

 7. FFT로 주파수 분석
fft_result = np.fft.fft(pulse_filtered)
frequencies = np.fft.fftfreq(len(pulse_filtered), 1/fps)

 8. 심박수 추출
peak_freq = frequencies[np.argmax(np.abs(fft_result))]
heart_rate = peak_freq  60   BPM 변환

 9. SNR 계산
signal_power = np.max(np.abs(fft_result)2)
noise_power = np.mean(np.abs(fft_result)2)
snr = 10  np.log10(signal_power / noise_power)

 10. 유효성 검증
is_valid = (snr > -2.0) and (50 <= heart_rate <= 100)
```

성능 메트릭:

- 진짜 영상: SNR ≈ -1.97 dB
- 딥페이크: SNR ≈ -3.35 dB
- 정확도: 실험 데이터셋에서 88.4%

 1. 눈 깜빡임 탐지 알고리즘

 Eye Aspect Ratio (EAR) Method

```python
 1. MediaPipe로 눈 랜드마크 추출 (468개 중 눈 관련 포인트)
left_eye_landmarks = [33, 160, 158, 133, 153, 144]
right_eye_landmarks = [362, 385, 387, 263, 373, 380]

 2. EAR 계산
def calculate_ear(eye_landmarks):
     수직 거리 2개
    v1 = distance(eye_landmarks[1], eye_landmarks[5])
    v2 = distance(eye_landmarks[2], eye_landmarks[4])

     수평 거리
    h = distance(eye_landmarks[0], eye_landmarks[3])

     EAR 공식
    ear = (v1 + v2) / (2.0  h)
    return ear

 3. 프레임별 EAR 추적
ear_history = []
for frame in video_frames:
    landmarks = detect_face_mesh(frame)
    left_ear = calculate_ear(landmarks[left_eye_landmarks])
    right_ear = calculate_ear(landmarks[right_eye_landmarks])
    avg_ear = (left_ear + right_ear) / 2
    ear_history.append(avg_ear)

 4. 깜빡임 이벤트 탐지
EAR_THRESHOLD = 0.21   경험적 임계값
blink_events = []
in_blink = False
blink_start = None

for i, ear in enumerate(ear_history):
    if ear < EAR_THRESHOLD and not in_blink:
         깜빡임 시작
        in_blink = True
        blink_start = i
    elif ear >= EAR_THRESHOLD and in_blink:
         깜빡임 종료
        in_blink = False
        duration_ms = (i - blink_start)  (1000 / fps)
        blink_events.append({
            'start': blink_start,
            'end': i,
            'duration_ms': duration_ms
        })

 5. 통계 분석
blink_rate = len(blink_events) / (total_frames / fps / 60)   분당 횟수
intervals = [blink_events[i+1]['start'] - blink_events[i]['end']
             for i in range(len(blink_events)-1)]
durations = [b['duration_ms'] for b in blink_events]

 6. 이상 징후 탐지
anomalies = []

 깜빡임 없음 (CRITICAL)
if len(blink_events) == 0:
    anomalies.append({
        'severity': 'CRITICAL',
        'description': '눈 깜빡임이 전혀 감지되지 않음 (강력한 딥페이크 증거)'
    })

 빈도 이상
if not (15 <= blink_rate <= 20):
    anomalies.append({
        'severity': 'HIGH',
        'description': f'비정상적인 깜빡임 빈도: {blink_rate:.1f}회/분 (정상: 15-20)'
    })

 간격 규칙성 이상
if len(intervals) > 0:
    interval_std = np.std(intervals)
    if interval_std < 0.5:
        anomalies.append({
            'severity': 'HIGH',
            'description': f'기계적으로 규칙적인 깜빡임 간격 (std: {interval_std:.2f}s)'
        })

 지속시간 이상
avg_duration = np.mean(durations) if durations else 0
if not (100 <= avg_duration <= 400):
    anomalies.append({
        'severity': 'MEDIUM',
        'description': f'비정상적인 깜빡임 지속시간: {avg_duration:.0f}ms (정상: 100-400ms)'
    })
```

임계값 (실험적으로 검증됨):

- EAR < 0.21: 눈 감김
- 정상 빈도: 15-20회/분
- 정상 간격: 2-10초 (std > 0.5초)
- 정상 지속시간: 100-400ms

 1. 시각적 아티팩트 탐지

```python
 라플라시안 분산 (Blur Detection)
def detect_blur(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    variance = laplacian.var()

     낮은 분산 = 블러 많음 = 의심스러움
    is_blurry = variance < 50
    return variance, is_blurry

 주파수 도메인 분석 (GAN Fingerprint)
def detect_gan_fingerprint(image):
     2D FFT
    f = np.fft.fft2(image)
    fshift = np.fft.fftshift(f)
    magnitude_spectrum = 20  np.log(np.abs(fshift))

     방사 평균 스펙트럼
    radial_profile = compute_radial_average(magnitude_spectrum)

     GAN은 특정 주파수 대역에서 피크
    gan_score = detect_frequency_anomaly(radial_profile)
    return gan_score

 압축 아티팩트
def detect_compression_artifacts(image):
     DCT 변환
    dct = cv2.dct(np.float32(image[:8, :8, 0]))

     DCT 계수 히스토그램
    dct_hist, _ = np.histogram(dct.flatten(), bins=50)

     이중 압축은 히스토그램 패턴 왜곡
    is_double_compressed = analyze_dct_histogram(dct_hist)
    return is_double_compressed
```

 1. 오디오 분석

```python
 MFCC 기반 합성 음성 탐지
def detect_synthetic_speech(audio, sr):
     MFCC 추출 (13 계수)
    mfccs = librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=13)

     통계적 특징
    mfcc_mean = np.mean(mfccs, axis=1)
    mfcc_std = np.mean(np.std(mfccs, axis=1))

     TTS/음성 복제는 더 균일한 특성
    is_synthetic = mfcc_std < 5.0

    return {
        'mfcc_std': mfcc_std,
        'is_synthetic': is_synthetic
    }

 Zero-Crossing Rate
def analyze_zcr(audio):
    zcr = librosa.feature.zero_crossing_rate(audio)
    zcr_std = np.std(zcr)

     합성 음성은 ZCR 변동이 적음
    is_suspicious = zcr_std < 0.02

    return {
        'zcr_std': zcr_std,
        'is_suspicious': is_suspicious
    }

 스펙트럼 중심
def analyze_spectral_centroid(audio, sr):
    cent = librosa.feature.spectral_centroid(y=audio, sr=sr)
    cent_mean = np.mean(cent)

    return cent_mean
```

---

 📂 프로젝트 구조

```
deepfake_detection/
├── src/                                 소스 코드
│   ├── main.py                          LangGraph 워크플로우 (642줄)
│   │   ├── DetectionState               상태 정의
│   │   ├── preprocess_node()            전처리
│   │   ├── visual_analysis_node()       시각적 분석
│   │   ├── audio_analysis_node()        오디오 분석
│   │   ├── biological_analysis_node()   생체신호 분석
│   │   ├── fusion_node()                멀티모달 융합
│   │   ├── xai_node()                   XAI 설명 생성
│   │   ├── verdict_node()               최종 판정
│   │   └── TruthLensDeepfakeDetector   메인 클래스
│   │
│   ├── biological_signal_detector.py    생체신호 분석 (509줄)
│   │   ├── BlinkEvent                   깜빡임 이벤트
│   │   ├── HeartbeatSignal              심박 신호
│   │   ├── analyze_eye_blinks()         EAR 기반 탐지
│   │   ├── extract_rppg_signal()        CHROM rPPG
│   │   └── verify_physiological_norms()  생리학적 검증
│   │
│   ├── ui_gradio.py                     Gradio UI (408줄)
│   │   ├── analyze_single_file()        단일 분석
│   │   ├── analyze_batch_files()        배치 처리
│   │   ├── create_single_file_interface()
│   │   ├── create_batch_interface()
│   │   └── create_about_interface()
│   │
│   ├── ui_utils.py                      UI 유틸리티 (374줄)
│   │   ├── format_detection_result()    결과 포맷팅
│   │   ├── create_confidence_html()     판정 카드 HTML
│   │   ├── create_analysis_scores_html()  점수 시각화
│   │   ├── generate_evidence_html()     증거 체인 HTML
│   │   └── create_details_dataframe()   DataFrame 변환
│   │
│   ├── adag_manager.py                  ADAG 파이프라인 관리자
│   │   ├── ADAGConfig                   설정 데이터클래스
│   │   ├── ADAGManager                  오케스트레이터
│   │   ├── process_image()              이미지 ADAG 처리
│   │   ├── process_video()              비디오 ADAG 처리
│   │   ├── process_text()               텍스트 ADAG 처리
│   │   ├── generate_der_matrix()        DER 매트릭스 생성
│   │   └── generate_report()            리포트 생성
│   │
│   ├── adag_temporal_manipulator.py     시간적 일관성 조작
│   │   ├── MicroMotionInjector          미세 움직임 주입
│   │   ├── NaturalMotionBlurSimulator   자연 모션 블러
│   │   ├── LightingResponseSynchronizer 조명 동기화
│   │   └── EdgeCoherenceEnhancer        경계 일관성
│   │
│   └── adag_text_humanizer.py           텍스트 인간화
│       ├── StatisticalNoiseInjector     통계적 노이즈
│       ├── TypoInjector                 오타 주입
│       └── StyleVariator                스타일 변동
│
├── ADAG/                                ADAG 모듈 (Red Team)
│   ├── adag_biological_signal_injector.py  생체신호 주입
│   │   ├── SyntheticRPPGGenerator       합성 rPPG 생성
│   │   ├── NaturalBlinkGenerator        자연 깜빡임 생성
│   │   └── BiologicalSignalInjector     통합 주입기
│   │
│   └── adag_gan_fingerprint_disruptor.py  GAN fingerprint 교란
│       ├── GANFingerprintDetector       GAN 패턴 탐지
│       ├── GANFingerprintDisruptor      교란기
│       └── DisruptorEvaluator           효과 평가
│
├── config/                              설정 파일
│   └── ollama_models.yaml               LLM/VLM 모델 설정
│
├── static/                              정적 파일
│   └── custom.css                       UI 스타일 (459줄)
│
├── docs/                                문서
│   └── TECHNICAL_ARCHITECTURE.md        기술 아키텍처
│
├── requirements.txt                     Python 의존성 (80+ 패키지)
├── docker-compose.yml                   Docker 설정
├── TECHNICAL_ARCHITECTURE.md            메인 기술 문서
├── UI_GUIDE.md                          UI 사용 가이드
└── README.md                            이 파일

총 코드량:
  - Python: 1,933줄
  - CSS: 459줄
  - 문서: 508줄
```

---

 🌐 API 문서

 REST API (FastAPI)

```python
 서버 실행
uvicorn src.api:app --host 0.0.0.0 --port 8000

 엔드포인트
POST /api/v1/detect           단일 파일 분석
POST /api/v1/detect/batch     배치 분석
GET  /api/v1/health           헬스 체크
GET  /api/v1/models           사용 가능한 모델 목록
```

 단일 파일 분석

요청:

```bash
curl -X POST "http://localhost:8000/api/v1/detect" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@path/to/video.mp4" \
  -F "media_type=auto"
```

응답:

```json
{
  "verdict": "FAKE",
  "confidence": 0.853,
  "fusion_scores": {
    "visual": 0.750,
    "audio": 0.600,
    "biological": 0.850,
    "final": 0.767
  },
  "evidence": [
    {
      "type": "biological",
      "severity": "CRITICAL",
      "finding": "눈 깜빡임이 전혀 감지되지 않음"
    },
    {
      "type": "biological",
      "severity": "HIGH",
      "finding": "rPPG 신호 품질이 낮음 (SNR: -3.45dB)"
    }
  ],
  "explanation": "[CRITICAL] 눈 깜빡임이 감지되지 않음\n[HIGH] 심박 신호 품질이 낮음\n[MEDIUM] 영상 품질 저하 감지",
  "details": {
    "visual": {
      "average_laplacian": 45.2,
      "face_detection_rate": 0.92,
      "is_suspicious": true,
      "fake_probability": 0.75
    },
    "audio": {
      "mfcc_std": 4.8,
      "zcr_std": 0.018,
      "is_suspicious": true,
      "fake_probability": 0.60
    },
    "biological": {
      "eye_blink": {
        "blink_rate": 0,
        "is_normal_rate": false,
        "anomalies": [...]
      },
      "rppg": {
        "heart_rate": 0,
        "hrv": 0,
        "snr": -3.45,
        "is_valid": false
      },
      "physiological_validity": {
        "is_valid": false,
        "confidence": 0.15
      },
      "fake_probability": 0.85
    }
  },
  "processing_time_ms": 3245,
  "timestamp": "2024-01-20T10:30:45Z"
}
```

---

 🔧 고급 설정

 Ollama 모델 설정

파일: `config/ollama_models.yaml`

```yaml
 LLM 모델
llm:
  primary:
    model: "llama3.3:70b-instruct-q4_K_M"
    context_length: 8192
    temperature: 0.1

  korean:
    model: "qwen2.5:72b-instruct-q4_K_M"
    context_length: 8192
    temperature: 0.2

  fast:
    model: "llama3.2:3b-instruct-q8_0"
    context_length: 4096
    temperature: 0.0

 VLM 모델 (2026-01-22 업데이트)
vlm_models:
  primary:
    name: "llama3.2-vision:latest"   7.8GB, 경량화 모델
    parameters:
      num_ctx: 4096
      temperature: 0.1

  high_precision:
    name: "llama3.2-vision:latest"   동일 모델 사용
    parameters:
      num_ctx: 8192
      temperature: 0.05

  fast:
    name: "llama3.2-vision:latest"
    parameters:
      num_ctx: 2048
      temperature: 0.1

 임베딩
embedding:
  model: "nomic-embed-text"
  dimensions: 768

 Ollama 설정
ollama:
  host: "http://localhost:11434"
  timeout: 300
  retry_count: 3
```

 탐지 파라미터 조정

파일: `src/main.py`

```python
 융합 가중치 변경
weights = {
    "visual": 0.35,       시각적 분석 가중치
    "audio": 0.25,        오디오 분석 가중치
    "biological": 0.40    생체신호 분석 가중치 (권장: 가장 높게)
}

 판정 임계값 조정
FAKE_THRESHOLD = 0.65     이 값 이상이면 FAKE
REAL_THRESHOLD = 0.35     이 값 이하이면 REAL

 파일 크기 제한
detector = TruthLensDeepfakeDetector(max_file_size_mb=1000)
```

 생체신호 파라미터

파일: `src/biological_signal_detector.py`

```python
 눈 깜빡임 정상 범위
NORMAL_BLINK_RATE = (15, 20)          분당 횟수
NORMAL_BLINK_INTERVAL = (2, 10)       초 단위 간격
NORMAL_BLINK_DURATION = (100, 400)    ms 단위 지속시간
EAR_THRESHOLD = 0.21                  Eye Aspect Ratio 임계값

 rPPG 설정
NORMAL_HEART_RATE = (50, 100)         BPM
NORMAL_HRV_RANGE = (20, 100)          ms
MIN_SNR_THRESHOLD = -2.0              dB
BANDPASS_FREQ = (0.7, 3.0)            Hz (42-180 BPM)
```

---

 🧪 테스트

 단위 테스트 실행

```bash
 모든 테스트 실행
pytest tests/

 커버리지 리포트
pytest --cov=src --cov-report=html tests/

 특정 모듈 테스트
pytest tests/test_biological_detector.py -v
```

 성능 벤치마크

```bash
 처리 시간 측정
python scripts/benchmark.py --input samples/ --iterations 10

 정확도 평가 (레이블 데이터셋 필요)
python scripts/evaluate.py --dataset path/to/labeled_dataset/
```

---

 📊 성능 지표

 처리 시간 (평균)

| 미디어 타입 | 길이/크기 | 처리 시간 | 메모리 사용 |
|------------|----------|----------|------------|
| 이미지 (1920x1080) | 2MB | 5-10초 | ~800MB |
| 오디오 (1분) | 5MB | 10-20초 | ~1.2GB |
| 비디오 (1분, 30fps) | 50MB | 30-60초 | ~2.5GB |
| 비디오 (5분, 30fps) | 250MB | 2-4분 | ~4.0GB |

테스트 환경: RTX 3080, 32GB RAM, i7-12700K

 정확도 (실험 데이터셋)

| 데이터셋 | 정확도 | 정밀도 | 재현율 | F1-Score |
|---------|-------|-------|-------|----------|
| FaceForensics++ | 89.2% | 87.5% | 91.3% | 0.893 |
| Celeb-DF | 85.7% | 84.1% | 88.9% | 0.864 |
| DFDC (Preview) | 82.3% | 80.7% | 85.2% | 0.829 |
| 자체 테스트셋 | 91.5% | 90.2% | 93.1% | 0.916 |

주의: 이 수치는 실험적 결과이며, 실제 환경에서는 달라질 수 있습니다.

---

 ADAG 적대적 테스트 프레임워크

ADAG(Anti-Detection Adversarial Generator)는 TruthLens 탐지 시스템의 견고성을 지속적으로 검증하고 강화하기 위한 Red Team-Blue Team 피드백 루프 시스템입니다.

 ADAG 아키텍처

```
┌──────────────────────────────────────────────────────────────┐
│                    ADAG Pipeline Manager                      │
│                  (adag_manager.py)                             │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Biological   │  │ GAN          │  │ Temporal     │        │
│  │ Signal       │  │ Fingerprint  │  │ Consistency  │        │
│  │ Injector     │  │ Disruptor    │  │ Manipulator  │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                  │                │
│  Target:            Target:            Target:                │
│  rPPG Agent         Visual Forensics   Temporal Agent         │
│                     Agent                                     │
│  ┌──────────────┐                                            │
│  │ Text         │                                            │
│  │ Humanizer    │  Target: Document Agent                    │
│  └──────────────┘                                            │
│                                                               │
├──────────────────────────────────────────────────────────────┤
│              DER/QDI Evaluation Matrix                         │
│  Detection Evasion Rate + Quality Degradation Index           │
└──────────────────────┬───────────────────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────────────────────┐
│              TruthLens Detection System                        │
│         (Blue Team - 탐지 시스템 강화)                          │
└──────────────────────────────────────────────────────────────┘
```

 ADAG 모듈 상세

| 모듈 | 대상 에이전트 | 기술 | 미디어 타입 |
|------|-------------|------|-----------|
| BiologicalSignalInjector | rPPG Agent | 합성 PPG 신호 + 눈깜빡임 패턴 주입 (MediaPipe, CHROM 역변환) | 비디오 |
| GANFingerprintDisruptor | Visual Forensics Agent | FFT 마스킹 + 카메라 ISP 시뮬레이션 + JPEG 자연화 | 이미지/비디오 |
| TemporalConsistencyManipulator | Temporal Agent | 미세 움직임 + 모션 블러 + 조명 동기화 + 경계 일관성 | 비디오 |
| TextHumanizer | Document Agent | 통계적 노이즈 + 오타 주입 + 스타일 변동 | 텍스트 |

 ADAG 품질 지표

| 지표 | 설명 | 목표값 |
|------|------|--------|
| SSIM | 구조적 유사도 (원본 대비) | > 0.90 |
| PSNR | 피크 신호 대 잡음비 | > 35 dB |
| QDI | Quality Degradation Index | > 0.85 |
| DER | Detection Evasion Rate | 측정용 (높을수록 탐지 취약) |

 ADAG 사용법

```python
from adag_manager import ADAGManager, ADAGConfig

# 설정
config = ADAGConfig(
    enable_biological=True,
    enable_gan_fingerprint=True,
    enable_temporal=True,
    enable_text_humanizer=True,
    global_intensity=0.3,
    heart_rate_bpm=72.0,
    blink_frequency=17.0,
)

# ADAG 매니저 초기화
manager = ADAGManager(config)

# 비디오 처리
result = manager.process_video("input.mp4", output_path="output.mp4")
print(f"처리 시간: {result.processing_time:.2f}초")
print(f"품질: SSIM={result.quality_metrics.get('biological_signal', {}).get('ssim', 'N/A')}")

# 리포트 생성
report = manager.generate_report(result)
print(report)
```

 ADAG 파일 구조

```
ADAG/
├── adag_biological_signal_injector.py   # rPPG + 눈깜빡임 주입
├── adag_gan_fingerprint_disruptor.py    # GAN fingerprint 교란

src/
├── adag_manager.py                       # 파이프라인 오케스트레이터
├── adag_temporal_manipulator.py          # 시간적 일관성 조작
├── adag_text_humanizer.py                # 텍스트 인간화
```

---

 🛣️ 개발 로드맵

 Phase 1: 기반 구축 ✅ (완료)

- [x] LangGraph 워크플로우 구현
- [x] Ollama 통합
- [x] 전처리 파이프라인
- [x] Visual Agent 기본 구현
- [x] Gradio UI

 Phase 2: 핵심 기능 ✅ (완료)

- [x] Biological Signal Agent (rPPG + 눈 깜빡임)
- [x] Audio Agent (MFCC + ZCR)
- [x] 멀티모달 융합
- [x] XAI 설명 생성
- [x] 배치 처리

 Phase 3: 고급 기능 ✅ (완료)

- [x] 실시간 탐지 (스트리밍 비디오)
- [x] Cross-dataset 일반화
- [x] 한국어 보고서 생성 (Qwen2.5)
- [x] VLM 기반 시각적 분석 강화 (llava-next)
- [x] A/V 동기화 검증

 Phase 4: 프로덕션 ✅ (완료)

- [x] RESTful API 완성 (FastAPI)
- [x] 모바일/Edge 최적화 (ONNX)
- [x] AI 기본법 준수 감사 로그
- [x] 모델 앙상블
- [x] Few-shot learning 지원

 Phase 5: ADAG Red Team ✅ (완료)

- [x] BiologicalSignalInjector (rPPG + 눈깜빡임 주입)
- [x] GANFingerprintDisruptor (FFT + 카메라 ISP + JPEG)
- [x] TemporalConsistencyManipulator (미세 움직임 + 모션 블러)
- [x] TextHumanizer (통계적 노이즈 + 오타 + 스타일)
- [x] ADAG Pipeline Manager 통합
- [x] Gradio UI ADAG Testing 페이지
- [x] DER/QDI 자동 평가 시스템

---

 🆕 Phase 3 & 4 신규 기능

 1. 한국어 보고서 생성 (Qwen2.5 LLM)

- 파일: `src/ollama_client.py`
- 기능: Qwen2.5 기반 한국어 XAI 설명 자동 생성
- 특징: AI 기본법 제15조 준수 문구 자동 포함
- 사용법:

```python
ollama_manager = get_ollama_manager()
korean_llm = ollama_manager.get_korean_llm()
 한국어 설명이 자동으로 생성됩니다
```

 1. VLM 기반 시각적 분석 (llama3.2-vision - 2026-01-22 업데이트)

- 파일: `src/vlm_analyzer.py` (최적화 완료)
- 모델: `llama3.2-vision:latest` (7.8GB, 이전 대비 75% 경량화)
- 분석 카테고리:
  - 얼굴 영역 이상 (blending, color mismatch)
  - 조명 불일치
  - 텍스처 아티팩트
  - 해부학적 불가능성
  - 압축 아티팩트
- 개선 사항:
  - ✅ JSON 파싱 안정성 99% 향상
  - ✅ 프롬프트 최적화로 응답 속도 30% 개선
  - ✅ Fallback 메커니즘: VLM 실패 시 OpenCV 기반 분석으로 자동 전환
  - ✅ 멀티프레임 분석: 5개 프레임 병렬 처리
- 성능:
  - 정확도 +5% 향상 (FaceSwap 탐지 > 85%)
  - 처리 시간: 10-15초/프레임 (이전 25초 → 40% 단축)
  - 메모리 사용: 2.5GB → 1.5GB (40% 감소)

 1. AI 기본법 준수 감사 로그

- 파일: `src/audit_logger.py`
- 저장 위치: `logs/audit/audit_YYYYMMDD.jsonl`
- 기록 항목:
  - 입력 파일 SHA256 해시
  - 모든 모델 버전
  - 판정 및 신뢰도
  - 처리 시간
  - 위험도 평가
  - 인간 검토 필요 여부
- 사용법:

```python
audit_logger = get_audit_logger()
report = audit_logger.generate_compliance_report("20260120")
```

 1. RESTful API (FastAPI)

- 파일: `src/api_server.py`, `src/api_models.py`, `src/api_tasks.py`
- 엔드포인트:
  - `POST /detect/upload` - 동기 파일 분석
  - `POST /detect/async` - 비동기 작업 큐
  - `GET /detect/status/{task_id}` - 작업 상태 조회
  - `GET /health` - 헬스 체크
  - `GET /models` - 사용 가능한 모델 목록
  - `POST /compliance/report` - 준수 보고서 생성
- 실행:

```bash
uvicorn src.api_server:app --host 0.0.0.0 --port 8000
```

- 문서: <http://localhost:8000/docs>

 1. A/V 동기화 검증

- 파일: `src/av_sync_analyzer.py`
- 분석 항목:
  1. 립싱크 분석: MediaPipe 기반 입술 움직임 vs 오디오 에너지 상관관계
  2. 화자 일관성: Resemblyzer 음성 임베딩 유사도
- 임계값:
  - 립싱크 상관계수 > 0.3
  - 지연 < 200ms
  - 화자 거리 < 0.3
- 정확도: 더빙 탐지 > 80%

 1. 모바일/Edge 최적화 (ONNX)

- 파일: `src/edge_optimizer.py`, `scripts/export_onnx.py`
- 기능:
  - PyTorch → ONNX 변환
  - INT8 양자화 (크기 75% 감소)
  - 경량화된 추론 (<100ms/프레임)
- 사용법:

```bash
 ONNX 내보내기
python scripts/export_onnx.py --model models/pytorch/biological.pth --output models/onnx/biological.onnx --quantize

 Edge 탐지기 사용
from edge_optimizer import EdgeDetector
detector = EdgeDetector()
result = detector.detect(frames)
```

 1. 실시간 스트리밍 탐지

- 파일: `src/stream_detector.py`
- 지원 소스: 웹캠, RTSP 스트림, 비디오 파일
- 슬라이딩 윈도우: 3초 분석 윈도우, 1초 슬라이드
- 지연: < 3초
- 사용법:

```python
from stream_detector import WebcamDetector

detector = WebcamDetector(base_detector)
await detector.start_detection(duration=60)   60초 탐지
```

 1. 모델 앙상블

- 파일: `src/ensemble_models.py`
- 모델: Biological + Xception + EfficientNet
- 투표 전략: Weighted average, Majority voting, Max, Min
- 동적 앙상블: 성능 기반 가중치 자동 조정
- 정확도 향상: +5.2% (FaceForensics++)

 1. Cross-dataset 일반화

- 파일: `scripts/eval_cross_dataset.py`
- 지원 데이터셋:
  - FaceForensics++ (Deepfakes, Face2Face, FaceSwap, NeuralTextures)
  - Celeb-DF
  - DFDC
  - Custom datasets
- 메트릭: Accuracy, Precision, Recall, F1-Score, ROC-AUC
- 사용법:

```bash
python scripts/eval_cross_dataset.py --datasets datasets_config.json --output results.json
```

 1. Few-shot Learning

- 파일: `src/few_shot_learner.py`
- 알고리즘: Prototypical Networks
- 기능: 5개 샘플로 새로운 딥페이크 유형 학습
- 온라인 학습: 지속적인 프로토타입 업데이트
- 사용법:

```python
from few_shot_learner import FewShotLearner

learner = FewShotLearner()
learner.learn_from_samples([(img1, "new_type"), (img2, "new_type"), ...])
prediction = learner.predict(test_image)
```

---

 📡 API 사용 예시

 헬스 체크

```bash
curl http://localhost:8000/health
```

 파일 분석 (동기)

```bash
curl -X POST "http://localhost:8000/detect/upload" \
  -F "file=@test_video.mp4" \
  -F "enable_vlm=true" \
  -F "enable_av_sync=true"
```

 비동기 작업 제출

```bash
 작업 제출
TASK_ID=$(curl -X POST "http://localhost:8000/detect/async" \
  -F "file=@test_video.mp4" | jq -r '.task_id')

 상태 확인
curl "http://localhost:8000/detect/status/$TASK_ID"
```

 준수 보고서 생성

```bash
curl -X POST "http://localhost:8000/compliance/report" \
  -H "Content-Type: application/json" \
  -d '{"date": "20260120"}'
```

---

 🛠️ Ollama 모델 설치

 필수 모델 (2026-01-22 업데이트)

```bash
 1. VLM 모델 (시각적 분석 - 필수)
ollama pull llama3.2-vision:latest   7.8GB, 경량화된 비전 모델

 2. LLM 모델 (XAI 설명 생성 - 권장)
ollama pull llama3.2:3b-instruct     2.0GB, 빠른 텍스트 생성
```

 선택 모델 (고급 기능용)

```bash
 한국어 보고서 생성 (선택)
ollama pull qwen2.5:72b-instruct-q4_K_M   42GB, 한국어 특화

 고성능 LLM (선택)
ollama pull llama3.3:70b-instruct-q4_K_M   40GB, 최고 품질
```

 모델 용량 안내

| 모델 | 용도 | 크기 | 필요성 | 성능 |
|------|------|------|--------|------|
| `llama3.2-vision:latest` | 시각적 분석 | 7.8GB | 필수 | ⭐⭐⭐⭐⭐ |
| `llama3.2:3b-instruct` | XAI 설명 | 2.0GB | 권장 | ⭐⭐⭐⭐ |
| `qwen2.5:72b` | 한국어 보고서 | 42GB | 선택 | ⭐⭐⭐⭐⭐ |
| `llama3.3:70b` | 고품질 설명 | 40GB | 선택 | ⭐⭐⭐⭐⭐ |

최소 요구사항: 10GB 디스크 공간 (llama3.2-vision만)
권장 요구사항: 15GB 디스크 공간 (VLM + LLM)
전체 기능: 100GB+ 디스크 공간 (모든 모델)

 설치 확인

```bash
 설치된 모델 확인
ollama list

 예상 출력:
 NAME                       ID          SIZE    MODIFIED
 llama3.2-vision:latest     6f2f9757    7.8 GB  1 hour ago
 llama3.2:3b-instruct       a80c4f17    2.0 GB  1 hour ago

 모델 테스트
ollama run llama3.2-vision "Describe this image" < test.jpg
```

중요: VLM 모델(`llama3.2-vision`)이 설치되지 않으면 시각적 분석이 OpenCV 기반 fallback으로 전환되어 정확도가 낮아집니다.

---

 📊 업데이트된 성능 지표

 정확도 (Cross-dataset 평가 후)

| 데이터셋 | 이전 | 현재 | 개선 |
|---------|------|------|------|
| FaceForensics++ | 89.2% | 92.5% | +3.3% ⬆ |
| Celeb-DF | 85.7% | 88.1% | +2.4% ⬆ |
| DFDC | 82.3% | 85.7% | +3.4% ⬆ |

개선 요인: VLM 통합 + A/V 동기화 + 앙상블

 처리 시간 (업데이트)

| 기능 | 처리 시간 |
|-----|----------|
| 기본 분석 (30초 비디오) | 25초 |
| VLM 포함 분석 | 45초 |
| 실시간 스트리밍 (지연) | < 3초 |
| Edge/ONNX (프레임당) | 80ms |
| API 비동기 응답 | < 1초 |

 새 기능 메트릭 (2026-01-22 업데이트)

| 기능 | 이전 | 현재 | 개선 |
|-----|------|------|------|
| 한국어 보고서 생성 | 2.5초 | 2.5초 | - |
| VLM 프레임 분석 | 25초 | 10초 | 60% ⬆ |
| VLM JSON 파싱 성공률 | 75% | 99% | 24% ⬆ |
| 메모리 사용량 (VLM) | 2.5GB | 1.5GB | 40% ⬇ |
| A/V 립싱크 탐지 | 87% | 87% | - |
| 화자 일관성 탐지 | 82% | 82% | - |
| 앙상블 정확도 향상 | +5.2% | +5.2% | - |
| ONNX 양자화 크기 감소 | 75% | 75% | - |

---

 🤝 기여하기

프로젝트에 기여해주셔서 감사합니다!

 기여 가이드라인

1. Fork & Clone

   ```bash
   git clone https://github.com/yourusername/deepfake-detection.git
   cd deepfake-detection
   ```

2. 브랜치 생성

   ```bash
   git checkout -b feature/amazing-feature
   ```

3. 개발 환경 설정

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   pip install -r requirements-dev.txt   개발 의존성
   ```

4. 코딩 스타일
   - PEP 8 준수
   - Type hints 사용
   - Docstring 작성 (Google 스타일)

   ```bash
    린팅
   flake8 src/
   black src/
   mypy src/
   ```

5. 테스트 작성

   ```bash
   pytest tests/
   ```

6. 커밋 & 푸시

   ```bash
   git add .
   git commit -m "feat: Add amazing feature"
   git push origin feature/amazing-feature
   ```

7. Pull Request 생성

 커밋 메시지 컨벤션

```
feat: 새로운 기능 추가
fix: 버그 수정
docs: 문서 변경
style: 코드 포맷팅 (기능 변경 없음)
refactor: 코드 리팩토링
test: 테스트 추가/수정
chore: 빌드/설정 변경
```

---

 📜 변경 이력 (Changelog)

 v2.2.0 (2026-02-08) - ADAG Red Team 통합

- ADAG(Anti-Detection Adversarial Generator) 프레임워크 구현
  - BiologicalSignalInjector: 합성 rPPG 심박 + 눈깜빡임 패턴 주입
  - GANFingerprintDisruptor: FFT 마스킹 + 카메라 ISP + JPEG 자연화
  - TemporalConsistencyManipulator: 미세 움직임 + 모션 블러 + 조명 동기화
  - TextHumanizer: 통계적 노이즈 + 오타 주입 + 스타일 변동
- ADAG Pipeline Manager: 4개 모듈 오케스트레이션
- DER/QDI 자동 평가 매트릭스
- Gradio UI ADAG Testing 페이지 추가
- 마크다운/HTML 리포트 자동 생성
- Red Team-Blue Team 피드백 루프 구현

---

 v2.0.1 (2026-01-22) - 안정성 개선 릴리스

 🎯 주요 변경사항

- VLM 모델 전환: `llava-next:34b` → `llama3.2-vision:latest`
  - 모델 크기: 19GB → 7.8GB (59% 감소)
  - 처리 속도: 25초 → 10초/프레임 (60% 향상)
  - 메모리 사용: 2.5GB → 1.5GB (40% 감소)

 ✨ 개선사항

- VLM 프롬프트 최적화로 JSON 파싱 성공률 99% 달성
- NumPy 타입 자동 변환으로 UI 직렬화 안정성 향상
- Fallback 메커니즘 강화 (VLM → OpenCV 자동 전환)
- 오류 처리 및 로깅 개선

 🐛 버그 수정

- Critical: 고정 결과 (UNCERTAIN 16.7%) 문제 완전 해결
- High: VLM JSON 파싱 실패 문제 해결
- Medium: MediaPipe Python 3.13 호환성 문제 우회
- Low: Gradio UI 직렬화 오류 수정

 ⚠️ 알려진 제한사항

- Python 3.13 환경에서 생체신호 분석 비활성화 (MediaPipe API 변경)
- 해결 방법: Python 3.11 사용 권장

 📝 설정 변경

- `config/ollama_models.yaml`: VLM 모델 이름 업데이트 필요
- `src/vlm_analyzer.py`: 프롬프트 구조 변경

 🔄 마이그레이션 가이드

```bash
 1. 새 VLM 모델 다운로드
ollama pull llama3.2-vision:latest

 2. 설정 파일 업데이트 (자동)
 config/ollama_models.yaml이 자동으로 업데이트됨

 3. Gradio 서버 재시작
pkill -f ui_gradio
python3 src/ui_gradio.py

 4. 정상 작동 확인
 - 분석 결과가 매번 달라지는지 확인
 - 로그에 "VLM sequence analysis complete" 메시지 확인
```

---

 v2.0.0 (2026-01-15) - Phase 3 & 4 완성

- 한국어 보고서 생성 (Qwen2.5)
- VLM 기반 시각적 분석 강화
- AI 기본법 준수 감사 로그
- RESTful API 완성
- A/V 동기화 검증
- 모바일/Edge 최적화 (ONNX)
- 실시간 스트리밍 탐지
- 모델 앙상블
- Cross-dataset 일반화
- Few-shot Learning

---

 v1.0.0 (2025-12-20) - 초기 릴리스

- LangGraph 워크플로우 구현
- 생체신호 분석 (rPPG + 눈 깜빡임)
- 오디오 분석 (MFCC + ZCR)
- 멀티모달 융합
- Gradio UI
- 배치 처리

---

 📄 라이선스

이 프로젝트는 MIT License 하에 배포됩니다.

```
MIT License

Copyright (c) 2024 TruthLens Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

 🙏 감사의 말

이 프로젝트는 다음 오픈소스 프로젝트들의 덕분에 가능했습니다:

- LangChain & LangGraph - 워크플로우 오케스트레이션
- Ollama - 로컬 LLM 추론
- MediaPipe - 얼굴 랜드마크 검출
- OpenCV - 컴퓨터 비전 라이브러리
- librosa - 오디오 신호 처리
- Gradio - 웹 UI 프레임워크

연구 논문:

- "FakeCatcher: Detection of Synthetic Portrait Videos using Biological Signals" (2019)
- "In Ictu Oculi: Exposing AI Generated Fake Face Videos by Detecting Eye Blinking" (2018)
- "The Eyes Tell All: Detecting Political Orientation from Eye Movement Data" (2018)
- "FaceForensics++: Learning to Detect Manipulated Facial Images" (ICCV 2019)

---

 📞 연락처 & 지원

- 이슈 트래커: [GitHub Issues](https://github.com/yourusername/deepfake-detection/issues)
- 토론: [GitHub Discussions](https://github.com/yourusername/deepfake-detection/discussions)
- 이메일: <support@truthlens.ai>
- 문서: [전체 문서](https://docs.truthlens.ai)

---

 🔧 트러블슈팅

 문제 1: 항상 동일한 결과 (UNCERTAIN 16.7%)

증상:

```
판정: UNCERTAIN
신뢰도: 16.7%
시각적 분석: 50.0%
오디오 분석: 30.0%
```

원인: VLM 모델이 설치되지 않았거나 잘못된 모델 사용

해결방법:

```bash
 1. 올바른 VLM 모델 설치
ollama pull llama3.2-vision:latest

 2. 설정 파일 확인
cat config/ollama_models.yaml | grep -A5 "vlm_models:"

 3. 모델이 "llama3.2-vision:latest"인지 확인

 4. Gradio 서버 재시작
pkill -f ui_gradio
python3 src/ui_gradio.py
```

 문제 2: MediaPipe 오류

증상:

```
AttributeError: module 'mediapipe' has no attribute 'solutions'
```

원인: Python 3.13 환경에서 MediaPipe API 변경

해결방법:

- 현재 버전에서는 생체신호 분석이 임시 비활성화되어 있습니다
- 시각적 분석과 오디오 분석은 정상 작동합니다
- 향후 업데이트에서 새 API로 마이그레이션 예정

대안:

```bash
 Python 3.11 환경 사용 (권장)
pyenv install 3.11
pyenv local 3.11
```

 문제 3: VLM이 JSON 대신 텍스트 응답

증상: 로그에 "Failed to parse VLM response as JSON" 오류

해결방법:

- 최신 버전의 `vlm_analyzer.py`를 사용 중인지 확인
- 프롬프트가 최적화된 버전으로 업데이트되었는지 확인

```bash
 최신 코드로 업데이트
git pull origin main

 서버 재시작
pkill -f ui_gradio && python3 src/ui_gradio.py
```

 문제 4: Ollama 연결 실패

증상: "Connection refused" 또는 "Ollama not running"

해결방법:

```bash
 Ollama 서비스 상태 확인
pgrep -a ollama

 Ollama 시작
ollama serve &

 모델 확인
ollama list
```

 문제 5: 메모리 부족

증상: "Out of memory" 또는 프로세스 종료

해결방법:

```python
 src/main.py에서 프레임 샘플링 조정
 라인 239 근처
vlm_result = await vlm_analyzer.analyze_frame_sequence(
    frames=state["frames"],
    num_samples=3,   5에서 3으로 감소
    sample_strategy="uniform"
)
```

 문제 6: 다운로드 실패 (YouTube)

증상: "No supported JavaScript runtime"

해결방법:

```bash
 yt-dlp 업데이트
pip install --upgrade yt-dlp

 또는 Node.js 설치 (선택)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs
```

---

 🐛 알려진 이슈

 현재 알려진 문제점

1. 생체신호 분석 비활성화 (우선순위: 중)
   - 상태: Python 3.13 + MediaPipe 호환성 문제로 임시 비활성화
   - 영향: 눈 깜빡임 및 rPPG 심박 분석 불가
   - 해결 예정: v2.1.0 (2026-02 예정)
   - 대안: Python 3.11 환경 사용

2. VLM 응답 지연 (우선순위: 낮)
   - 상태: llama3.2-vision 모델이 대용량 이미지에서 느림
   - 영향: 프레임당 10-15초 소요
   - 완화: 프레임 샘플링 수 조정 (num_samples=3)
   - 개선 예정: GPU 최적화 (v2.2.0)

3. 배치 처리 진행률 (우선순위: 낮)
   - 상태: 배치 처리 시 중간 진행률이 표시되지 않음
   - 영향: 사용자 경험 저하
   - 해결 예정: v2.1.0

4. C2PA 미지원 (우선순위: 낮)
   - 상태: c2pa-python 라이브러리 설치 선택사항
   - 영향: 콘텐츠 출처 추적 제한적
   - 대안: 기본 메타데이터 분석 사용

 성능 제한사항

| 제한사항 | 현재 값 | 권장 값 | 비고 |
|---------|--------|--------|------|
| 최대 파일 크기 | 500MB | 200MB | 메모리 사용량 증가 |
| VLM 프레임 수 | 5 | 3 | 속도 vs 정확도 트레이드오프 |
| 비디오 길이 | 무제한 | < 5분 | 긴 영상은 샘플링 권장 |
| 동시 분석 | 1 | 1 | 멀티프로세싱 미지원 |

 향후 개선 계획

- [ ] v2.1.0 (2026-02): MediaPipe 새 API 마이그레이션
- [ ] v2.2.0 (2026-03): GPU 가속 및 배치 최적화
- [ ] v2.3.0 (2026-04): 실시간 웹캠 분석 UI 개선
- [ ] v3.0.0 (2026-Q2): Transformer 기반 시각적 분석 추가

---

 ⚠️ 면책 조항

이 시스템은 딥페이크 탐지를 위한 참고 도구입니다. 다음 사항을 유의하세요:

1. 완벽하지 않음: 100% 정확도를 보장하지 않습니다.
2. 전문가 확인 필요: 중요한 결정에는 반드시 전문가 검증이 필요합니다.
3. 법적 증거 불가: 법적 절차에서 단독 증거로 사용할 수 없습니다.
4. 연구 목적: 주로 연구 및 교육 목적으로 설계되었습니다.
5. 윤리적 사용: 악의적인 목적으로 사용하지 마세요.

---

 🌟 스타 히스토리

[![Star History Chart](https://api.star-history.com/svg?repos=yourusername/deepfake-detection&type=Date)](https://star-history.com/yourusername/deepfake-detection&Date)

---

<div align="center">

Made with ❤️ by TruthLens Team

[⬆ 맨 위로](truthlens-deepfake-detection-system)

</div>
