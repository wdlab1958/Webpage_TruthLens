# TruthLens 릴리스 범위 (Release Scope)

**기준일: 2026-11-26 · 제품 버전 4.5.0 · 단일 출처: `services/ai-core/src/core/release_scope.py` (`GET /release/scope`)**

판매 릴리스에 **포함되는 것**과 **제외되는 것**을 정한다. 제외 기능은 기본 설정에서

* API 가 `501 {"status": "FEATURE_NOT_IN_RELEASE", ...}` 를 반환하고,
* 대시보드 메뉴에서 숨겨지며, 주소를 직접 입력해도 화면 대신 "릴리스 범위 외 기능" 안내가 나온다.

동작하는 척하는 버튼은 남기지 않는다. 검증: `services/ai-core/tests/test_release_scope.py`.

## 1. 포함 (판매 릴리스)

| 기능 | API | 화면 |
|---|---|---|
| 인증·권한(JWT/API Key, ADMIN/ANALYST/VIEWER), 사용자·조직·API 키 관리 | `/auth/*`, `/users*`, `/organizations*` | 로그인, 관리자, 조직, API 키, 설정 |
| 영상·이미지·오디오 업로드/URL 분석, 작업 상태, 판정(VerdictV2 · 판정 보류 포함) | `/detect/*`, `/queue/*`, `/ws/*` | 분석, 결과 |
| 분석 이력, 사용량·판정 분포 통계 | `/ai/detect/*`, `/ai/usage/*`, `/analytics/*` | 분석 이력, BI |
| 분석 보고서(PDF/HTML/Excel), 포렌식 보고서 내보내기(PDF/HTML/JSON/TXT), 컴플라이언스 보고서, 감사 해시체인 검증 | `/report/*`, `/ai/forensic-report/*`, `/compliance/*`, `/audit/*` | 포렌식 보고서 |
| 헬스체크, 모듈 self-test, **모델 인벤토리**, Prometheus 지표 | `/health`, `/health/modules`, `/health/models`, `/metrics`, `/models`, `/release/scope` | — |
| LLM/VLM(Ollama·vLLM) 모델 설정, 파이프라인·에이전트 설정, 토론 이력 | `/ai/ollama/*`, `/ai/inference/*`, `/ai/pipeline/*`, `/ai/agents/config`, `/ai/autogen/*`, `/ai/debate/*`, `/ai/multi-agent/{frameworks,config,agent-tree,guardrails,optimizations,rag,a2a}` | LLM 설정, 에이전트 설정, 토론, 멀티 에이전트 |
| 콘텐츠 핑거프린트 DB, 생성모델 핑거프린터(노이즈 잔차) | `/ai/fingerprint-db*`, `/ai/fingerprinter/*` | 핑거프린트 DB, 모델 핑거프린터 |
| 위협 인텔리전스 매트릭스·수집, 온톨로지 파이프라인 현황 | `/ai/threat-intel/*`, `/ai/ontology/*` | 위협 인텔, 온톨로지 |
| 개인정보 보존기간·삭제 | `/admin/retention*`, `DELETE /ai/detect/history*` | — |
| 평가 하네스 (CLI) | `scripts/run_eval.py`, `truthlens-eval` | — |

판정에 실제로 기여하는 탐지 모듈은 `GET /health/models` 의 `verdict_capable` 목록이 전부다
(2026-11-26 로컬 확인: VLM, Few-shot(CLIP), A/V 동기화, rPPG·눈깜빡임·생체신호, 교차모달, 포렌식 트래커, OCR, 텍스트 포렌식 — 설치된 모델에 따라 달라진다).

## 2. 제외 (기본 비활성 · UI 숨김)

| 기능 | 구현계획서 Phase | 제외 이유 | API 접두사 | 화면 |
|---|---|---|---|---|
| 개별 탐지 워크스페이스 14종 + 3-Class (DM, ViT, 블렌딩, 주파수, 파운데이션, 시간, 립, 미세표정, 시선, 헤드포즈, 오디오 SSL·포렌식·보코더) | Phase 3 | 학습된 탐지 체크포인트 미설치, 판정 경로 미연결. 과거에는 파일명 해시로 만든 합성 수치를 보여 주었다 — **삭제됨** | `/ai/detection/*` | 14 + 1개 |
| XAI 심층 분석 (Grad-CAM, Bayesian 불확실성) | Phase 4 | 실제 Grad-CAM/어텐션 계산 미구현. 합성 히트맵·난수 분산은 삭제, 모듈 점수만 남김 | `/ai/xai/*` | XAI 심층 분석 |
| 실시간 모니터 | Phase 6 | WebRTC·IAD·챌린지-응답 구현 및 시뮬레이션 실측 완료(docs/REALTIME_MONITOR.md). 남은 조건: 실시간 프레임 분류 모델 미설치, 정상 카메라 FPR 미측정 | `/ai/realtime/*` | 실시간 모니터 |
| 모델 증류 / ONNX·TensorRT | Phase 3·7 | 실제 학습을 하지 않는 추정 화면 | `/ai/distillation/*` | 모델 증류 |
| MC Fusion 가중치 시뮬레이션·적용 | Phase 2·3 | 합성(난수) 데이터 시뮬레이션. "적용"은 설정 파일에 저장만 되고 판정 파이프라인은 그 값을 읽지 않는다 | `/ai/mc-fusion/*` | MC 시뮬레이션 |
| ADAG 레드팀 (적대적 회피 생성) | Phase 7 | 내부 연구 도구. 고객 배포 대상 아님 | `/ai/adag/*` | ADAG 레드팀 |
| 선제 방어 (적대적 섭동 보호) | — | 보호 효과 실측 검증 없음 | `/ai/defense/*` | 선제 방어 |
| T-GD 생성원 귀속 | Phase 3 | 백본/귀속 헤드 학습 가중치 미설치 | `/ai/tgd/*` | T-GD 귀속 |
| 에이전트 프레임워크 비교·벤치마크, DSPy 최적화 | Phase 2 | 벤치마크 실행기 없음 — 고정 수치는 삭제 | `/ai/agents/{comparison,benchmark}`, `/ai/multi-agent/dspy/*` | — |
| **C2PA 서명 검증** | Phase 5 | `c2pa-python` 설치 시 매니페스트 판독까지만. 서명자 신뢰 목록 대조·폐기 확인 없음. 미설치 시 JUMBF 표식 문자열 탐색만. 결과에 `verification` 수준이 표기되고 판정 융합에 쓰이지 않는다 | (분석 결과의 `c2pa_result`) | — |
| **SynthID 워터마크 검증** | Phase 5 | Google 공식 디코더 미연동. 현재 구현은 DCT/FFT/LSB 통계 휴리스틱이며 결과는 `verification: "HEURISTIC_NOT_SYNTHID"` 로 표기, 판정 융합에 쓰이지 않는다 | (분석 결과의 `synthid_result`) | — |
| 대시보드 다국어(en/ja/zh) 전 화면 | — | 한국어 UI 만 릴리스 대상. `npm run i18n:check` 기준 27개 파일 118개 영어 하드코딩 문구와 다수의 한국어 하드코딩이 남아 있다 | — | — |
| Docker Compose / Helm 배포 | — | 매니페스트는 제공되지만 이 릴리스에서 빌드·기동 검증을 하지 않았다 (기본 비밀값은 제거됨). 지원 설치 경로는 `docs/INSTALL.md` 의 베어메탈 절차 | `infra/*` | — |
| 레거시 Gradio UI, 루트 `src/` 사본 | — | 유지보수 대상 아님 | — | — |

구현계획서의 **Phase 3~7 은 전부 미구현**이며 위 표의 제외 항목으로 나타난다.

## 3. 실험 기능 스위치 (개발·시연 전용)

```
TRUTHLENS_ENABLE_EXPERIMENTAL=1
```

* 제외 기능의 API 를 열고(응답 헤더 `X-TruthLens-Experimental: true`) 메뉴에 "실험 기능 · 릴리스 범위 외" 배지와 함께 표시한다.
* 기동 시 경고 로그가 남는다. **운영 배포에서는 설정하지 않는다.**
* 이 스위치를 켜도 `/ai/detection/*` 14+1개 패널은 점수를 만들지 않는다 — 항상 `모델 미설치 — 판정 불가`.
* 합성 데모 수치를 보여 주던 `TRUTHLENS_DEMO_PANELS=badge` 모드는 제거되었다.

## 4. 사용 한계

모든 판정 응답과 보고서에는 **"판정 보조 — 단독 증거로 사용할 수 없음"** 고지가 들어간다 (`usage_notice` 필드, 보고서 표지·각 페이지 하단).
정확도는 검증되지 않았다 — `docs/ACCURACY_STATUS.md`.
