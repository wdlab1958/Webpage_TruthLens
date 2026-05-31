# TruthLens Dashboard 사용자 가이드

**Version 2.8.0** | **Update: March 6, 2026** | **Editor: Brian Lee**

---

## 목차

1. [개요](#1-개요)
2. [로그인 및 인증](#2-로그인-및-인증)
3. [미디어 분석 (Analyze)](#3-미디어-분석-analyze)
4. [분석 결과 (Results)](#4-분석-결과-results)
5. [분석 이력 (History)](#5-분석-이력-history)
6. [BI 대시보드](#6-bi-대시보드)
7. [관리자 기능 (Admin)](#7-관리자-기능-admin)
8. [Agent Settings](#8-agent-settings)
9. [AutoGen Debate System](#9-autogen-debate-system)
10. [LLM / Ollama Settings](#10-llm--ollama-settings)
11. [ADAG Red Team](#11-adag-red-team)
12. [설정 (Settings)](#12-설정-settings)
13. [API 문서 (API Docs)](#13-api-문서-api-docs)

---

## 1. 개요

TruthLens Dashboard는 멀티모달 에이전틱 AI 기반 딥페이크 탐지 시스템의 웹 관리 인터페이스이다. 본 대시보드는 미디어 분석, 결과 조회, BI 통계, 멀티 에이전트 설정, LLM 관리, 적대적 테스트 등 시스템의 전 기능을 제공한다.

### 시스템 구성

| 구성 요소 | 포트 | 설명 |
|-----------|------|------|
| Dashboard (React) | 7001 | 사용자 웹 인터페이스 |
| AI Core (FastAPI) | 7000 | 백엔드 API 서버 |
| Ollama | 11434 | 로컬 LLM/VLM 추론 서버 |

### 네비게이션 메뉴 구조

대시보드 좌측 사이드바는 다음과 같은 메뉴 구조로 구성되어 있다.

**Detection (탐지)**
- Analyze — 미디어 파일 또는 URL 분석
- History — 분석 이력 조회
- BI Dashboard — 통계 및 성능 지표

**Management (관리) — Admin/Analyst 권한 전용**
- Admin — 사용자 관리
- Organizations — 조직 및 구독 관리
- API Keys — API 키 관리

**Agentic AI (에이전틱 AI)**
- Agent Settings — LangGraph 파이프라인 및 CrewAI 에이전트 설정
- AutoGen Debate — 적대적 토론 시스템 설정
- LLM / Ollama — LLM 모델 관리 및 성능 설정
- ADAG Red Team — 적대적 테스트 실행 및 결과 조회

**System (시스템)**
- Settings — 언어, 프로필, 비밀번호 관리
- API Docs — API 문서 및 SDK 예제

### 사용자 역할

| 역할 | 권한 |
|------|------|
| ADMIN | 전체 기능 접근 (사용자 관리, 조직 관리 포함) |
| ANALYST | 분석, 이력, BI, 에이전트 설정 접근 |
| VIEWER | 분석 및 결과 조회만 가능 |

---

## 2. 로그인 및 인증

### 로그인

1. 브라우저에서 대시보드 URL에 접속하면 로그인 화면이 표시된다.
2. 등록된 이메일 주소와 비밀번호를 입력한 후 **Sign In** 버튼을 클릭한다.
3. 인증 성공 시 메인 분석 화면으로 이동한다.

### 회원가입

1. 로그인 화면 하단의 **Create Account** 링크를 클릭한다.
2. 이름, 이메일, 비밀번호(8자 이상)를 입력한 후 **Create Account** 버튼을 클릭한다.
3. 가입 완료 시 자동으로 로그인 처리된다.

### 세션 관리

- 인증 토큰은 브라우저 로컬 스토리지에 저장된다.
- 토큰이 만료되거나 서버에서 401 응답을 반환하면 자동으로 로그인 화면으로 리다이렉트된다.

---

## 3. 미디어 분석 (Analyze)

메뉴 경로: **Detection > Analyze** (홈 화면)

### 분석 모드 선택

화면 상단에 3가지 분석 모드 버튼이 제공된다.

| 모드 | 설명 |
|------|------|
| **Rapid** | 빠른 분석. 주요 탐지 모듈만 실행하여 신속한 결과를 반환한다. |
| **Standard** | 표준 분석. 전체 탐지 파이프라인을 실행한다. (기본값) |
| **Precise** | 정밀 분석. 모든 모듈을 최대 정밀도로 실행하며, 처리 시간이 가장 길다. |

### 파일 업로드 분석

1. 화면 중앙의 드롭존 영역에 파일을 드래그 앤 드롭하거나, 클릭하여 파일 선택 대화상자를 연다.
2. 지원 형식은 다음과 같다.
   - **비디오**: MP4, AVI, MOV, MKV, WebM
   - **이미지**: JPG, JPEG, PNG, GIF, WebP
   - **오디오**: MP3, WAV, OGG
3. 최대 파일 크기는 500MB이다.
4. 파일 선택 후 자동으로 분석이 시작되며, 진행률이 실시간으로 표시된다.

### URL 분석

1. 화면 하단의 URL 입력 필드에 분석 대상 미디어의 URL을 입력한다.
2. YouTube, Vimeo, TikTok 등 주요 동영상 플랫폼 URL을 지원한다.
3. **분석** 버튼을 클릭하면 서버에서 자동으로 미디어를 다운로드한 후 분석을 시작한다.
4. YouTube 등 동영상 플랫폼 URL의 경우 yt-dlp를 사용하여 실제 동영상 파일을 다운로드한다.

### 진행 상태 모니터링

- 분석이 시작되면 드롭존 영역이 진행 상태 표시로 전환된다.
- 진행률(%), 현재 처리 단계, 진행 바가 실시간으로 갱신된다.
- WebSocket 연결을 통해 실시간 업데이트를 수신하며, WebSocket 연결이 불가능한 경우 2초 간격의 폴링으로 대체된다.
- 분석 완료 시 자동으로 결과 화면으로 이동한다.

---

## 4. 분석 결과 (Results)

분석이 완료되면 자동으로 결과 화면이 표시된다. 분석 이력에서 항목을 클릭하여 과거 결과를 다시 조회할 수도 있다.

### 판정 카드

화면 최상단에 판정 결과가 대형 카드 형태로 표시된다.

| 판정 | 의미 | 색상 |
|------|------|------|
| **REAL** | 진본으로 판정됨 | 녹색 |
| **FAKE** | 위조(딥페이크)로 판정됨 | 적색 |
| **UNCERTAIN** | 판정 불가 (추가 검증 필요) | 황색 |

판정 카드에는 다음 정보가 포함된다.
- 판정 결과 (REAL / FAKE / UNCERTAIN)
- 신뢰도 (0~100%)
- 처리 시간 (초 단위)

### 모달리티 점수 레이더 차트

판정에 기여한 각 분석 모듈(모달리티)의 개별 점수가 레이더 차트로 시각화된다. 모달리티에는 visual, audio, biological, av_sync 등이 포함되며, 각 축의 값이 클수록 해당 모달리티에서 위조 가능성이 높게 평가된 것이다.

### 증거 체인 (Evidence Chain)

분석 과정에서 발견된 개별 증거 항목이 목록으로 표시된다. 각 항목에는 다음 정보가 포함된다.
- **모달리티** — 해당 증거를 발견한 분석 모듈
- **발견 사항** — 구체적인 이상 징후 설명
- **점수** — 해당 증거의 위험도 (0~100%, 70% 이상 적색, 40~70% 황색, 40% 미만 녹색)

### 설명 (Explanation)

LLM이 생성한 분석 결과에 대한 종합적인 자연어 설명이 표시된다. 발견된 이상 징후와 판정 근거를 요약하여 제공한다.

### 리포트 다운로드

판정 카드 우측에 두 가지 다운로드 버튼이 제공된다.
- **PDF** — 분석 보고서를 PDF 형식으로 다운로드
- **Excel** — 상세 데이터를 Excel 형식으로 다운로드

---

## 5. 분석 이력 (History)

메뉴 경로: **Detection > History**

### 이력 테이블

과거 수행한 모든 분석 결과가 테이블 형태로 표시된다. 10초마다 자동으로 새로고침된다.

| 컬럼 | 설명 |
|------|------|
| Date | 분석 수행 일시 |
| Type | 미디어 유형 (video, image, audio, auto) |
| Verdict | 판정 결과 (아이콘 포함) |
| Confidence | 신뢰도 (%) |
| Time | 처리 소요 시간 (초) |

### 검색 및 페이지네이션

- 화면 우측 상단의 검색 필드를 사용하여 이력을 필터링할 수 있다.
- 페이지당 20개 항목이 표시되며, 하단의 이전/다음 버튼으로 페이지를 이동한다.
- 테이블의 행을 클릭하면 해당 분석의 상세 결과 화면으로 이동한다.

---

## 6. BI 대시보드

메뉴 경로: **Detection > BI Dashboard**

BI 대시보드는 시스템의 분석 통계와 성능 지표를 실시간으로 표시한다. 모든 데이터는 10초 간격으로 자동 갱신되며, 우측 상단에 마지막 갱신 시각이 표시된다.

### KPI 카드 (4개)

| 지표 | 설명 |
|------|------|
| **Total Analyses** | 누적 분석 건수 |
| **Fakes Detected** | FAKE 판정 건수 |
| **Avg Response** | 평균 분석 소요 시간 |
| **Accuracy** | 평균 신뢰도 (전체 분석의 confidence 평균) |

### 일일 요청 막대 차트

최근 30일간의 일별 분석 건수가 막대 차트로 표시된다.

### 판정 분포 파이 차트

전체 분석 결과의 REAL / FAKE / UNCERTAIN 비율이 파이 차트로 시각화된다.

### 모델 성능 추이 라인 차트

일별 accuracy, f1_score, precision 추이가 선형 차트로 표시된다. 최근 30일간의 데이터가 표시된다.

---

## 7. 관리자 기능 (Admin)

ADMIN 역할을 가진 사용자만 접근 가능한 영역이다.

### 7.1 사용자 관리 (Admin)

메뉴 경로: **Management > Admin**

등록된 전체 사용자 목록이 표시된다. 각 사용자의 역할을 변경할 수 있다.

- **역할 변경**: 각 행의 드롭다운에서 ADMIN, ANALYST, VIEWER 중 선택 후 저장된다.
- 자기 자신의 역할은 변경할 수 없다.

### 7.2 조직 관리 (Organizations)

메뉴 경로: **Management > Organizations**

조직 생성 및 구독 플랜을 관리한다.

- **New Organization**: 조직명과 설명을 입력하여 새 조직을 생성한다.
- **Plan**: FREE, BASIC, PROFESSIONAL, ENTERPRISE 중 선택한다.
- **Monthly Quota**: 월별 분석 허용량을 설정한다.
- **Usage**: 현재 사용량이 진행 바로 표시된다. 70% 미만 녹색, 70~90% 황색, 90% 초과 적색으로 표시된다.

### 7.3 API 키 관리 (API Keys)

메뉴 경로: **Management > API Keys**

- 현재 발급된 API 키를 조회할 수 있으며, 기본적으로 마스킹 처리되어 있다.
- **Show/Hide**: 키 전문을 표시하거나 마스킹한다.
- **Copy**: 클립보드에 복사한다.
- **Regenerate**: 기존 키를 무효화하고 새 키를 발급한다. 기존 키를 사용하는 모든 클라이언트는 새 키로 교체해야 한다.

---

## 8. Agent Settings

메뉴 경로: **Agentic AI > Agent Settings**

멀티 에이전트 AI 파이프라인의 세부 설정을 관리하는 화면이다. Pipeline, Experts, Fusion의 3개 탭으로 구성되어 있다.

### 8.1 Pipeline 탭 (LangGraph 오케스트레이션)

#### LangGraph Pipeline Orchestration

| 파라미터 | 유형 | 기본값 | 설명 |
|---------|------|--------|------|
| **Enable Checkpoint** | 체크박스 | OFF | MemorySaver 체크포인트 시스템을 활성화한다. 활성화 시 파이프라인의 중간 상태가 자동 저장되어, 장애 발생 시 마지막 체크포인트에서 분석을 재개할 수 있다. |
| **Human Review** | 체크박스 | OFF | Human-in-the-Loop(HITL) 기능을 활성화한다. 활성화 시 불확실 구간의 분석 결과에 대해 인간 전문가의 검토를 요청한다. |
| **Review Threshold** | 슬라이더 | 0.40 | HITL 기능이 활성화된 경우, 이 임계값 이상의 불확실도를 가진 분석 결과에 대해 인간 검토가 요청된다. 범위: 0.00~1.00. 값이 낮을수록 더 많은 결과가 인간 검토 대상이 된다. |

#### Node-Detection Task Mapping

LangGraph 파이프라인을 구성하는 12개 노드의 활성/비활성 상태를 개별적으로 제어한다.

| 노드 | 기능 |
|------|------|
| **Preprocess** | 미디어 전처리 (프레임 추출, 오디오 분리, 메타데이터 수집) |
| **Visual Analysis** | 시각적 포렌식 분석 (GAN fingerprint, 압축 아티팩트, 얼굴 조작 탐지) |
| **Audio Analysis** | 오디오 포렌식 분석 (음성 복제 탐지, 스펙트럼 분석) |
| **Biological Signals** | 생체 신호 분석 (rPPG 심박 추출, 눈 깜빡임 패턴) |
| **Fusion** | 다중 모달리티 점수의 가중치 융합 |
| **AutoGen Debate** | 불확실 구간에서의 적대적 토론 실행 |
| **Explainability (XAI)** | LLM 기반 분석 결과 설명 생성 |
| **Verdict** | 최종 판정 결정 (REAL / FAKE / UNCERTAIN) |
| **C2PA Provenance** | C2PA 콘텐츠 출처 검증 (디지털 출처 추적) |
| **SynthID Detection** | Google SynthID 워터마크 탐지 |
| **Forensic Logging** | AI 기본법 준수 감사 로그 기록 |
| **Tracking Report** | 추적 보고서 생성 |

#### Pipeline Flow

활성화된 노드의 처리 흐름이 시각적으로 표시된다. 비활성화된 노드는 취소선으로 표시된다.

#### Conditional Routing Logic

미디어 유형에 따른 분석 노드 라우팅 로직이 표시된다.

| 미디어 유형 | 실행 노드 |
|------------|----------|
| Video | visual, audio, biological |
| Audio | audio |
| Image | visual |

### 8.2 Experts 탭 (CrewAI 전문가 에이전트)

#### CrewAI Configuration

| 파라미터 | 유형 | 기본값 | 설명 |
|---------|------|--------|------|
| **Process Mode** | 드롭다운 | sequential | 에이전트 실행 방식을 결정한다. **sequential**은 에이전트를 순차적으로 실행하며, **hierarchical**는 계층적으로 실행한다. sequential 모드에서는 각 에이전트가 이전 에이전트의 결과를 참조하여 분석하고, hierarchical 모드에서는 Chief Analyst가 하위 에이전트에게 작업을 분배한다. |
| **Max Iterations** | 숫자 | 3 | 각 에이전트가 LLM과 상호작용하는 최대 반복 횟수이다. 범위: 1~10. 값을 높이면 더 정교한 분석이 가능하나 처리 시간이 증가한다. |
| **Verbose** | 체크박스 | OFF | CrewAI 내부 로그를 상세하게 출력한다. 디버깅 용도로 사용된다. |
| **Enable Memory** | 체크박스 | ON | SQLite 기반 메모리 시스템을 활성화한다. 활성화 시 이전 분석 결과를 학습하여 향후 판정의 정확도를 향상시킨다. |

#### Expert Agent Cards (6개)

각 전문가 에이전트의 역할, 목표, 배경을 커스터마이징할 수 있다.

| 에이전트 | 역할 | 기본 목표 |
|---------|------|----------|
| **Visual Forensics Expert** | 시각적 포렌식 전문가 | GAN fingerprint, 압축 아노말리, 얼굴 조작 흔적 분석 |
| **Audio Forensics Expert** | 오디오 포렌식 전문가 | 음성 복제, TTS 아티팩트, 오디오-비주얼 동기화 이상 분석 |
| **Biometric Analyst** | 생체 인식 분석가 | rPPG 심박, 눈 깜빡임 패턴, 생리학적 일관성 평가 |
| **OCR/Document Expert** | OCR/문서 전문가 | 텍스트 오버레이, 자막, 문서 진위성, 폰트 일관성 분석 |
| **Audio-Visual Sync Expert** | 오디오-비주얼 동기화 전문가 | 립싱크 정확도, 화자 일관성, 크로스모달 코히어런스 분석 |
| **Chief Analyst** | 수석 분석가 | 모든 전문가 분석을 종합하여 최종 판정 및 증거 체인 생성 |

각 에이전트 카드에서 편집 가능한 필드는 다음과 같다.

| 필드 | 설명 |
|------|------|
| **Role** | 에이전트의 역할 명칭. LLM 프롬프트에서 에이전트의 정체성을 정의한다. |
| **Goal** | 에이전트의 분석 목표. 무엇을 분석해야 하는지를 구체적으로 기술한다. |
| **Backstory** | 에이전트의 배경 이야기. LLM이 전문성의 깊이와 관점을 형성하는 데 사용된다. |

### 8.3 Fusion 탭 (융합 가중치)

#### Fusion Weight Configuration

3개 핵심 분석 모달리티의 융합 가중치를 조절한다. 가중치의 합계는 반드시 100%가 되어야 하며, 하나의 슬라이더를 조절하면 나머지 가중치가 비례적으로 자동 재조정된다.

| 파라미터 | 기본값 | 설명 |
|---------|--------|------|
| **Visual** | 35% | 시각적 분석 결과의 최종 점수 기여 비율이다. GAN fingerprint, 얼굴 조작, 압축 아티팩트 등의 시각적 증거에 대한 가중치를 설정한다. |
| **Audio** | 25% | 오디오 분석 결과의 최종 점수 기여 비율이다. 음성 복제, TTS 탐지, 스펙트럼 이상 등의 오디오 증거에 대한 가중치를 설정한다. |
| **Biological** | 40% | 생체 신호 분석 결과의 최종 점수 기여 비율이다. rPPG 심박, 눈 깜빡임 패턴 등 가장 위조하기 어려운 생체 증거에 대한 가중치를 설정한다. 기본값이 가장 높게 설정되어 있는 이유는 생체 신호가 딥페이크 탐지에서 가장 신뢰도가 높은 증거이기 때문이다. |

---

## 9. AutoGen Debate System

메뉴 경로: **Agentic AI > AutoGen Debate**

분석 결과가 불확실 구간에 위치할 때 자동으로 실행되는 적대적 토론 시스템의 설정을 관리한다. Prosecutor(검사)와 Defense(변호인) 에이전트가 FAKE/REAL 여부를 놓고 논쟁한 뒤 Judge(판사)가 최종 판결을 내린다.

### 9.1 Debate Configuration

| 파라미터 | 유형 | 기본값 | 설명 |
|---------|------|--------|------|
| **Model Name** | 텍스트 | llama3.2:3b | 토론에 사용되는 Ollama LLM 모델명이다. 모델의 크기가 클수록 논증의 품질이 향상되나 처리 시간이 증가한다. |
| **Max Rounds** | 숫자 | 3 | 토론의 최대 라운드 수이다. 범위: 1~10. 한 라운드는 Prosecutor의 주장, Defense의 반론, 필요시 Judge의 개입으로 구성된다. 라운드가 많을수록 더 심층적인 논증이 이루어지나 처리 시간이 비례하여 증가한다. |
| **Debate Mode** | 드롭다운 | 1v1 | 토론 방식을 결정한다. **1v1**은 Prosecutor 1인과 Defense 1인의 일대일 토론이며, **Group Chat**은 Visual/Audio/Bio 영역별 Prosecutor 3인과 Defense 3인 총 6인이 참여하는 합동 토론이다. Group Chat 모드가 더 정교한 분석을 제공하나 처리 시간이 길어진다. |
| **Threshold Low** | 슬라이더 | 0.35 | 토론 개시를 위한 하한 임계값이다. 범위: 0.00~0.50. fusion 점수가 이 값 이상이고 Threshold High 이하인 경우(불확실 구간)에 토론이 자동 개시된다. 값을 낮추면 더 많은 분석에서 토론이 실행된다. |
| **Threshold High** | 슬라이더 | 0.65 | 토론 개시를 위한 상한 임계값이다. 범위: 0.50~1.00. Threshold Low와 함께 불확실 구간을 정의한다. 예를 들어 Threshold Low=0.35, High=0.65일 때, fusion 점수가 0.35~0.65 사이인 경우에만 토론이 실행된다. |
| **Always Debate** | 체크박스 | OFF | 활성화 시 fusion 점수와 무관하게 모든 분석에서 토론이 실행된다. 정확도를 극대화하고자 할 때 사용하나, 분석 시간이 크게 증가한다. |

### 9.2 1v1 Debate Agents

1v1 모드에서 사용되는 3개 에이전트의 이름과 시스템 메시지를 편집할 수 있다.

| 에이전트 | 역할 | 기본 시스템 메시지 |
|---------|------|------------------|
| **Prosecutor** | 검사 (FAKE 주장) | "You are the Prosecutor in a deepfake detection debate. Your role is to argue that the media content is FAKE." |
| **Defense Attorney** | 변호인 (REAL 주장) | "You are the Defense Attorney in a deepfake detection debate. Your role is to argue that the media content is REAL." |
| **Judge** | 판사 (최종 판결) | "You are the Judge presiding over a deepfake detection debate. After hearing arguments, render a final verdict." |

### 9.3 Group Chat Agents

Group Chat 모드에서 사용되는 6개 에이전트이다.

| 에이전트 | 역할 |
|---------|------|
| **Visual_Prosecutor** | 시각적 증거를 근거로 FAKE를 주장 |
| **Audio_Prosecutor** | 오디오 증거를 근거로 FAKE를 주장 |
| **Bio_Prosecutor** | 생체 신호 증거를 근거로 FAKE를 주장 |
| **Visual_Defense** | 시각적 증거의 정상성을 주장 |
| **Audio_Defense** | 오디오 증거의 정상성을 주장 |
| **Bio_Defense** | 생체 신호의 정상성을 주장 |

각 에이전트의 Name과 System Message를 편집하여 논증 방향과 전문성을 커스터마이징할 수 있다.

### 9.4 Debate History

과거 실행된 토론 이력이 테이블로 표시된다.

| 컬럼 | 설명 |
|------|------|
| Job ID | 분석 작업 고유 ID |
| Date | 토론 실행 일시 |
| Initial Score | 토론 전 fusion 점수 |
| Verdict | 토론 결과 판정 (FAKE/REAL/UNCERTAIN) |
| Confidence | 토론 후 신뢰도 |
| Rounds | 실행된 토론 라운드 수 |

행 우측의 펼침 버튼을 클릭하면 해당 토론의 전체 대화 내역(Transcript)이 표시된다. 에이전트별로 색상이 구분되어 표시된다 (Prosecutor: 적색, Defense: 청색, Judge: 보라색).

---

## 10. LLM / Ollama Settings

메뉴 경로: **Agentic AI > LLM / Ollama**

Ollama 기반 로컬 LLM/VLM 모델의 연결, 모델 관리, 성능 파라미터를 설정한다.

### 10.1 Ollama Connection

| 파라미터 | 유형 | 기본값 | 설명 |
|---------|------|--------|------|
| **Server URL** | 텍스트 | http://localhost:11434 | Ollama 서버의 URL이다. 원격 서버를 사용하는 경우 해당 서버의 URL로 변경한다. |

연결 상태가 Connected(녹색) 또는 Disconnected(적색)로 표시된다. **Test** 버튼을 클릭하여 연결을 검증할 수 있다.

### 10.2 Available Models

Ollama 서버에 설치된 모델 목록이 테이블로 표시된다.

- **Pull Model**: 모델 이름(예: `llama3.2:3b`)을 입력하고 **Pull Model** 버튼을 클릭하면 Ollama 레지스트리에서 해당 모델을 다운로드한다.
- **Delete**: 각 모델의 삭제 버튼을 클릭하여 로컬에서 모델을 제거한다.

### 10.3 Model Assignments

각 용도별로 사용할 모델을 지정한다.

| 파라미터 | 기본값 | 설명 |
|---------|--------|------|
| **LLM Model** | llama3.2:3b | CrewAI 전문가 분석, AutoGen 토론, XAI 설명 생성에 사용되는 텍스트 생성 모델이다. 모델이 클수록 분석 품질이 향상되나 처리 시간과 메모리 사용량이 증가한다. |
| **VLM Model** | llava:7b | 이미지 및 비디오 프레임의 시각적 분석에 사용되는 비전-언어 모델(Vision Language Model)이다. 시각적 아티팩트, GAN fingerprint, 얼굴 조작 흔적 등을 분석한다. |
| **Embedding Model** | nomic-embed-text | RAG(Retrieval-Augmented Generation) 기반 유사 사례 검색과 CrewAI 메모리 시스템에서 벡터 임베딩 생성에 사용되는 모델이다. |

### 10.4 Performance Settings

| 파라미터 | 유형 | 기본값 | 범위 | 설명 |
|---------|------|--------|------|------|
| **Context Window** | 숫자 | 4096 | 1024~ | LLM이 한 번에 처리할 수 있는 최대 토큰 수이다. 값이 클수록 더 긴 분석 컨텍스트를 처리할 수 있으나 메모리 사용량이 증가한다. |
| **Temperature** | 슬라이더 | 0.10 | 0.00~2.00 | LLM 응답의 무작위성을 제어한다. 값이 낮을수록 결정적이고 일관된 응답을 생성하며, 높을수록 다양하고 창의적인 응답을 생성한다. 딥페이크 탐지에서는 일관성이 중요하므로 낮은 값(0.05~0.2)을 권장한다. |
| **Top P** | 슬라이더 | 0.90 | 0.00~1.00 | 누적 확률 기반 토큰 샘플링 범위이다. 값이 낮을수록 높은 확률의 토큰만 선택하여 보수적인 응답을 생성한다. Temperature와 함께 응답 다양성을 제어한다. |
| **Max Tokens** | 숫자 | 2048 | 256~ | LLM이 한 번의 응답에서 생성할 수 있는 최대 토큰 수이다. 분석 설명이 잘리는 경우 이 값을 높인다. |
| **GPU Layers** | 숫자 | -1 | -1~ | GPU에 로드할 모델 레이어 수이다. **-1**은 자동으로 가용 VRAM에 맞게 설정한다. **0**은 CPU만 사용한다. GPU VRAM이 충분한 경우 높은 값을 설정하면 추론 속도가 향상된다. |

---

## 11. ADAG Red Team

메뉴 경로: **Agentic AI > ADAG Red Team**

ADAG(Anti-Detection Adversarial Generator)는 TruthLens 탐지 시스템의 견고성을 검증하기 위한 적대적 테스트(Red Team) 프레임워크이다. 다양한 공격 기법을 사용하여 탐지 시스템의 취약점을 사전에 파악하고 방어력을 강화한다.

### 11.1 ADAG System Status

시스템 연결 상태, 버전 정보, 마지막 동기화 시각이 표시된다. **Refresh** 버튼으로 상태를 갱신한다.

### 11.2 Attack Modules (4개)

각 모듈은 개별적으로 활성/비활성 전환이 가능하며, 활성화된 모듈의 파라미터를 세부 조정할 수 있다.

#### Biological Signal Injector

TruthLens의 생체 신호 탐지(rPPG, 눈 깜빡임)를 우회하기 위해 가짜 생체 신호를 주입하는 모듈이다.

| 파라미터 | 유형 | 기본값 | 범위 | 설명 |
|---------|------|--------|------|------|
| **Target Heart Rate Min** | 숫자 | 60 | 40~120 BPM | 주입할 가짜 rPPG 심박 신호의 최소 심박수이다. 정상 성인의 안정 시 심박수 범위(60~100 BPM)에 맞추어 설정한다. |
| **Target Heart Rate Max** | 숫자 | 80 | 50~150 BPM | 주입할 가짜 rPPG 심박 신호의 최대 심박수이다. Min과 Max 사이에서 자연스러운 심박 변동을 시뮬레이션한다. |
| **Blink Frequency** | 숫자 | 15 | 5~30 회/분 | 주입할 가짜 눈 깜빡임의 분당 빈도이다. 정상 범위(15~20회/분)에 맞추면 탐지 우회 가능성이 높아진다. |

#### GAN Fingerprint Disruptor

GAN(Generative Adversarial Network)이 생성한 고유 주파수 패턴(fingerprint)을 제거하거나 변조하여 시각적 포렌식 탐지를 우회하는 모듈이다.

| 파라미터 | 유형 | 기본값 | 범위 | 설명 |
|---------|------|--------|------|------|
| **Disruption Strength** | 슬라이더 | 0.50 | 0.00~1.00 | GAN fingerprint 교란 강도이다. 값이 높을수록 더 강하게 fingerprint를 제거하나, 이미지 품질 저하가 심해진다. 0.3~0.6 범위가 품질과 우회 효과의 균형점이다. |
| **Target Architecture** | 드롭다운 | StyleGAN | StyleGAN, ProGAN, StarGAN, DALL-E, Midjourney | 공격 대상 GAN 아키텍처이다. 각 GAN은 고유한 주파수 패턴을 생성하므로, 대상 아키텍처에 맞는 교란 전략이 적용된다. |

#### Temporal Manipulator

비디오의 프레임 간 시간적 일관성을 조작하여 시간적 분석 기반 탐지를 우회하는 모듈이다.

| 파라미터 | 유형 | 기본값 | 범위 | 설명 |
|---------|------|--------|------|------|
| **Frame Skip Min** | 숫자 | 1 | 0~5 | 프레임 건너뛰기 최소값이다. 미세한 프레임 건너뛰기로 시간적 불연속성 탐지를 교란한다. |
| **Frame Skip Max** | 숫자 | 3 | 1~10 | 프레임 건너뛰기 최대값이다. Min과 Max 사이에서 무작위로 프레임을 건너뛰어 자연스러운 변동을 시뮬레이션한다. |
| **Temporal Smoothing** | 슬라이더 | 0.70 | 0.00~1.00 | 시간적 스무딩 강도이다. 값이 높을수록 프레임 간 전환이 부드러워져 시간적 불연속성 탐지를 우회하기 쉬워지나, 원본과의 차이가 커진다. |

#### Text Humanizer

AI가 생성한 텍스트를 인간이 작성한 것처럼 변조하여 AI 생성 텍스트 탐지를 우회하는 모듈이다. 기본적으로 비활성화되어 있다.

| 파라미터 | 유형 | 기본값 | 범위 | 설명 |
|---------|------|--------|------|------|
| **Humanization Level** | 슬라이더 | 0.80 | 0.00~1.00 | 텍스트 인간화 강도이다. 값이 높을수록 더 많은 인간적 특성(오타, 구어체 표현, 불규칙한 문장 구조 등)이 주입된다. |
| **Writing Style** | 드롭다운 | casual | casual, formal, academic, conversational | 목표 문체이다. casual은 일상적 문체, formal은 공식적 문체, academic은 학술적 문체, conversational은 대화체를 적용한다. |

### 11.3 Run Red Team Test

1. **Attack Type** 드롭다운에서 실행할 공격 모듈을 선택한다.
2. **Execute Test** 버튼을 클릭하면 선택된 공격 모듈의 현재 파라미터 설정으로 테스트가 실행된다.
3. 테스트가 큐에 등록되며, 결과는 하단의 Results 테이블에 자동으로 반영된다.

### 11.4 Red Team Results

#### Summary Cards

| 지표 | 설명 |
|------|------|
| **Total Tests** | 수행된 전체 테스트 건수 |
| **Evasion Rate** | 탐지 우회 성공률 (%). 50% 초과 시 적색으로 표시되며 해당 모듈의 방어력 강화가 필요함을 의미한다. |
| **Most Vulnerable** | 가장 취약한 탐지 모듈명 |

#### Results Table

| 컬럼 | 설명 |
|------|------|
| Test ID | 테스트 고유 ID |
| Date | 테스트 실행 일시 |
| Attack Type | 사용된 공격 모듈 |
| Original | 공격 전 원본 판정 (FAKE/REAL) |
| Post-Attack | 공격 후 판정 (FAKE/REAL) |
| Evasion | 우회 성공 여부 (Evaded: 적색, Blocked: 녹색) |

---

## 12. 설정 (Settings)

메뉴 경로: **System > Settings**

### 언어 설정

4개 언어 중 하나를 선택한다. 선택 즉시 전체 인터페이스 언어가 변경된다.
- 한국어 (ko)
- English (en)
- 日本語 (ja)
- 中文 (zh)

### 프로필 정보

현재 로그인한 사용자의 이름, 이메일, 역할이 표시된다. 이 정보는 읽기 전용이다.

### 이메일 인증

1. **인증 코드 요청** 버튼을 클릭하면 등록된 이메일로 6자리 인증 코드가 발송된다.
2. 수신한 코드를 입력 필드에 입력한 후 **인증** 버튼을 클릭한다.

### 비밀번호 변경

1. 현재 비밀번호를 입력한다.
2. 새 비밀번호(8자 이상)를 입력한다.
3. 새 비밀번호를 확인 입력한 후 **Change Password** 버튼을 클릭한다.

---

## 13. API 문서 (API Docs)

메뉴 경로: **System > API Docs**

### SDK 코드 예제

Python, TypeScript, cURL 3가지 언어의 SDK 사용 예제가 제공된다. 각 코드 블록 우측의 복사 버튼으로 클립보드에 복사할 수 있다.

### API 엔드포인트 목록

시스템에서 제공하는 전체 REST API 엔드포인트가 표 형태로 정리되어 있다. 각 항목에는 HTTP 메서드(GET/POST/PUT/DELETE), 경로, 인증 필요 여부, 설명이 포함되어 있다.

### 인증 방식

| 방식 | 헤더 | 설명 |
|------|------|------|
| Bearer Token | `Authorization: Bearer <token>` | 로그인 후 발급되는 JWT 토큰 |
| API Key | `X-API-Key: <key>` | API Keys 페이지에서 발급된 키 |

---

## 부록: 판정 기준

### Fusion Score 기반 판정

| 점수 범위 | 판정 | 의미 |
|----------|------|------|
| 0.65 이상 | FAKE | 위조 가능성이 높다고 판정 |
| 0.35 ~ 0.65 | UNCERTAIN | 불확실 구간 (AutoGen 토론 트리거) |
| 0.35 이하 | REAL | 진본으로 판정 |

### Confidence Score 산출

```
confidence = abs(final_prob - 0.5) * 2
```

final_prob가 0.5(완전 불확실)에서 멀어질수록 confidence가 높아진다. 0.0 또는 1.0에 가까울수록 confidence는 100%에 근접한다.

---

*본 문서는 TruthLens Dashboard v2.8.0 기준으로 작성되었다.*
*WDLAB@2023-2026 WDLAB@2023-2026 Working Group | Editor: Brian Lee | March 6, 2026*
