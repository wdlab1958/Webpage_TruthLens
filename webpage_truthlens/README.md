# TruthLens DeepFake Detection System - Landing Page

<div align="center">

![Status](https://img.shields.io/badge/status-active-success.svg)
![Version](https://img.shields.io/badge/version-2.2.0-blue.svg)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?logo=css3&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![Three.js](https://img.shields.io/badge/Three.js-000000?logo=threedotjs&logoColor=white)

**TruthLens 딥페이크 탐지 시스템의 프로페셔널 랜딩 페이지**

[라이브 데모](#라이브-데모) •
[프로젝트 구조](#프로젝트-구조) •
[기능 소개](#주요-기능) •
[실행 방법](#실행-방법) •
[기술 스택](#기술-스택)

</div>

---

## 프로젝트 개요

이 디렉토리는 **TruthLens DeepFake Detection System**의 프로모션용 랜딩 웹페이지입니다. Glassmorphism 디자인과 3D 애니메이션을 활용한 프리미엄 인터페이스로, TruthLens 시스템의 핵심 기능과 기술 아키텍처를 소개합니다.

### TruthLens란?

TruthLens는 **차세대 멀티모달 AI 기반 딥페이크 탐지 플랫폼**입니다.

- **LangGraph** 워크플로우 오케스트레이션 + **CrewAI** 멀티에이전트 협업
- **Ollama** 기반 로컬 LLM/VLM 추론 (100% 프라이버시 보장)
- 생체신호(rPPG, 눈 깜빡임) + 시각 포렌식 + 오디오 분석의 멀티모달 융합
- **88.4% 탐지 정확도** 달성
- **ADAG** Red Team-Blue Team 적대적 테스트 프레임워크 내장

---

## 프로젝트 구조

```
webpage_truthlens/
├── index.html              # 메인 HTML (735줄) - 전체 페이지 레이아웃
├── styles.css              # 핵심 스타일시트 (Glassmorphism 디자인)
├── modal.css               # 모달 팝업 전용 스타일
├── script.js               # 메인 인터랙션 (네비게이션, 스크롤, 통계 애니메이션)
├── glossary.js             # 기술 용어 사전 & 테크스택 상세 가이드
├── glossary_new_terms.js   # 추가 용어 확장 모듈
├── animation3d.js          # Three.js 기반 3D 히어로 애니메이션
├── assets/                 # 이미지 및 아이콘 리소스
└── README.md               # 이 문서
```

---

## 주요 기능

### 1. 페이지 섹션 구성

| 섹션 | 설명 |
|------|------|
| **Hero** | 3D 파티클 애니메이션 배경, 핵심 지표(88.4% 정확도, 로컬 LLM, 멀티모달) 표시 |
| **핵심 기능 (Features)** | 14개 탐지 기능 카드 (생체신호, 멀티에이전트, VLM, GAN, MFCC, 립싱크, XAI, OCR 등) |
| **탐지 기술 (Detection)** | 생체신호/시각 포렌식/오디오 포렌식 3개 블록의 상세 기술 설명 |
| **AI 워크플로우 (Architecture)** | 5단계 분석 파이프라인 다이어그램 + 6개 기술 스택 소개 |
| **통계 (Statistics)** | 스크롤 트리거 카운팅 애니메이션 (정확도, 포맷 수, 모듈 수 등) |
| **라이브 데모 (Demo)** | Gradio UI 및 FastAPI 문서 링크 |
| **Footer** | 제품/리소스/기술 링크 모음 |

### 2. 인터랙티브 기술 용어 사전

클릭 가능한 키워드(태그, 기술 스택 카드, 워크플로우 카드)를 선택하면 모달 팝업으로 상세 설명을 제공합니다.

**용어 사전 (glossary.js):**
- **rPPG** - 원격 광용적맥파 기술 원리 및 딥페이크 탐지 활용법
- **눈 깜빡임** - EAR(Eye Aspect Ratio) 기반 패턴 분석
- **GAN Fingerprint** - FFT/DCT 주파수 도메인 분석
- **MFCC** - Mel-Frequency Cepstral Coefficients 음성 분석
- **XAI** - 설명 가능한 AI 증거 체인 시스템
- **립싱크** - A/V 동기화 상관관계 분석
- 기타: MediaPipe, 딥페이크, 화자 임베딩, OCR, 문서 포렌식

**기술 스택 상세 가이드:**
- LangGraph, CrewAI, Ollama, MediaPipe, Librosa, HeartPy

**워크플로우 단계별 해설:**
- 전처리 → 병렬 분석 → 융합 → XAI 설명 → 최종 판정

### 3. 3D 히어로 애니메이션

Three.js를 활용한 파티클 시스템 애니메이션으로 히어로 섹션에 몰입감을 제공합니다.

### 4. 반응형 디자인

- 데스크톱/태블릿/모바일 대응
- 모바일 햄버거 메뉴
- Glassmorphism 카드 디자인 (반투명 유리 효과)

---

## 기술 스택

| 기술 | 용도 |
|------|------|
| **HTML5** | 시맨틱 마크업, 페이지 구조 |
| **CSS3** | Glassmorphism, 그라디언트, 애니메이션, 반응형 레이아웃 |
| **JavaScript (ES6+)** | DOM 조작, 이벤트 핸들링, 인터랙션 |
| **Three.js r128** | WebGL 기반 3D 파티클 히어로 애니메이션 |
| **Google Fonts (Inter)** | 타이포그래피 (300~900 weight) |

---

## 실행 방법

### 정적 파일 서빙 (간단)

별도의 빌드 과정 없이 정적 HTML 파일을 직접 서빙합니다.

```bash
# Python 내장 HTTP 서버 사용
cd webpage_truthlens
python3 -m http.server 8080

# 또는 Node.js npx 사용
npx serve .
```

브라우저에서 `http://localhost:8080` 접속

### 직접 열기

```bash
# 파일을 브라우저에서 직접 열기 (3D 애니메이션은 CDN 로드 필요)
open index.html        # macOS
xdg-open index.html    # Linux
```

> **참고**: Three.js는 CDN(`cdnjs.cloudflare.com`)에서 로드되므로 인터넷 연결이 필요합니다.

---

## 라이브 데모

랜딩 페이지에서 아래 링크를 통해 TruthLens 시스템에 직접 접속할 수 있습니다.

| 서비스 | URL | 설명 |
|--------|-----|------|
| **Gradio UI** | `http://<서버IP>:8888` | 딥페이크 탐지 웹 인터페이스 |
| **FastAPI Docs** | `http://<서버IP>:8888/docs` | REST API 문서 (OpenAPI/Swagger) |

---

## TruthLens 시스템 아키텍처 요약

랜딩 페이지에서 소개하는 TruthLens의 핵심 분석 파이프라인:

```
[입력: 비디오/이미지/오디오/URL]
         ↓
[1. 전처리] 프레임 추출, 얼굴 ROI, 오디오 분리, 메타데이터 수집
         ↓
[2. 병렬 분석] LangGraph 오케스트레이터
  ├── Visual Agent (VLM 기반 시각 포렌식)
  ├── Audio Agent  (MFCC, 립싱크, 화자 일관성)
  └── Bio Agent    (rPPG 심박, 눈 깜빡임 패턴)
         ↓
[3. 멀티모달 융합] Visual(35%) + Audio(25%) + Bio(40%)
         ↓
[4. XAI 설명 생성] Qwen2.5 LLM 기반 한국어 증거 체인
         ↓
[5. 최종 판정] REAL / UNCERTAIN / FAKE + 신뢰도 + 증거 체인
```

### 핵심 탐지 기술 (14개)

| # | 기능 | 핵심 기술 |
|---|------|-----------|
| 01 | 생체신호 기반 검증 | rPPG (CHROM), Eye Aspect Ratio |
| 02 | 멀티에이전트 AI 협업 | LangGraph, CrewAI |
| 03 | 프라이버시 보장 | Ollama 로컬 LLM/VLM |
| 04 | GAN Fingerprint 탐지 | 2D FFT, DCT 분석 |
| 05 | 음성 복제 탐지 | MFCC, ZCR, Librosa |
| 06 | 립싱크 검증 | MediaPipe, A/V 상관관계 |
| 07 | 설명 가능한 AI (XAI) | LLM 기반 증거 체인 |
| 08 | 실시간 비동기 처리 | FastAPI, 배치 처리 |
| 09 | 화자 일관성 검증 | Resemblyzer, 코사인 유사도 |
| 10 | 멀티모달 통합 분석 | 가중 앙상블 융합 |
| 11 | OCR 기반 텍스트 추출 | PaddleOCR |
| 12 | 자막 조작 탐지 | Whisper, 크로스 모달 비교 |
| 13 | 문서 위조 탐지 | 폰트/레이아웃 포렌식 |
| 14 | 한국어 리포트 생성 | Qwen2.5 LLM |

---

## 상위 프로젝트

이 랜딩 페이지는 TruthLens 프로젝트의 하위 디렉토리입니다. 전체 시스템에 대한 자세한 내용은 상위 디렉토리의 문서를 참조하세요.

| 문서 | 설명 |
|------|------|
| [`../README.md`](../README.md) | 프로젝트 전체 README |
| [`../TECHNICAL_ARCHITECTURE.md`](../TECHNICAL_ARCHITECTURE.md) | 상세 기술 아키텍처 |
| [`../FEATURES.md`](../FEATURES.md) | 기능 명세서 |
| [`../INSTALLATION_GUIDE.md`](../INSTALLATION_GUIDE.md) | 설치 가이드 |
| [`../USER_GUIDE.md`](../USER_GUIDE.md) | 사용자 가이드 |
| [`../IMPLEMENTATION_SUMMARY.md`](../IMPLEMENTATION_SUMMARY.md) | 구현 요약 |

---

## 브라우저 호환성

| 브라우저 | 지원 | 비고 |
|----------|------|------|
| Chrome 90+ | O | 권장 |
| Firefox 88+ | O | |
| Safari 14+ | O | |
| Edge 90+ | O | |
| Mobile Chrome/Safari | O | 반응형 대응 |

> WebGL 지원이 필요합니다 (Three.js 3D 애니메이션).

---

<div align="center">

**TruthLens DeepFake Detection System** | v2.2.0

Copyright 2026 TruthLens. All rights reserved.

</div>
