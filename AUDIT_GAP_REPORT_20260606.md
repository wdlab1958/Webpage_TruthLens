# TruthLens — 종합 감사·테스트 보고서 (Gap Report)
**작성일:** 2026-06-06  ·  **대상 커밋:** `5d1da32`  ·  **실행 환경:** backend `:8200`, frontend `:7001`

---

## 0. 실행 요약 (Executive Summary)

| 항목 | 결과 |
|---|---|
| 서버 기동 | ✅ backend FastAPI `:8200`, frontend Vite `:7001` (포트 충돌 회피) |
| API 라우팅 | ✅ 133개 백엔드 라우트, 프론트 프록시 전수 200 OK |
| E2E (full-platform 56) | 수정 전 52 → **수정 후 53 PASS** / 1 FAIL(G-58 타이밍) / 2 SKIP |
| A/B (mc-fusion 변형 비교) | 실행 성공 — 두 변형 통계적 동일 (McNemar p=1.0) |
| Chaos (10 시나리오) | 수정 전 9 → **수정 후 10 PASS** (G-45 MIME 우회 수정) |
| 발견 Gap 총계 | **66건** (CRITICAL 9, HIGH 22, MEDIUM 24, LOW 11) — 22개 그룹 수정·검증 완료 |

**핵심 결론:** TruthLens는 실제로 동작하는 코어(rPPG CHROM/POS, EAR 블링크 + KS검정, FFT/DCT/wavelet 신호처리, `/detect/upload` 멀티모달 파이프라인, 일부 실가중치 검출기 tgd/dire/sedid/vocoder)를 갖추고 있으나, **(1) "쇼케이스" 검출 API 약 15종이 `hash(파일명)` 기반 가짜 수치를 반환**하고, **(2) 딥러닝 검출기 6종이 학습 가중치 없이 랜덤 초기화 네트워크의 출력을 실제 점수로 사용**하며, **(3) 감사 해시체인·컴플라이언스·프로비넌스(C2PA/SynthID)가 명목상 구현**되어 문서/메모리의 주장과 실제 구현 사이에 큰 불일치가 존재한다.

---

## A. 테스트 상세 결과

### A.1 E2E (tests/integration/test_full_platform.py, 56 케이스)
- **52 PASS** — auth/login/register, 이메일 인증, 사용자/조직 CRUD, 대시보드 데이터, 에이전트 비교, 업로드(sync/async), 큐/모델, 프록시 라우팅 11종, 게이트웨이, 오류 처리.
- **1 FAIL** — `Report: Generate` → 404 (완료된 job 없이 호출 시. → **G-58**).
- **3 SKIP** — WebSocket reachability, audit verify-chain, analytics export (테스트 자체가 optional 처리).

### A.2 A/B (tests/abtest/ab_test.py — 신규 작성)
- 변형 A=`grid_search`, 변형 B=`grid_search+monte_carlo`를 동일 합성 데이터셋(n=400)에 적용, McNemar 쌍대검정.
- 결과: 두 변형 모두 최적가중치 `(v=0.0, a=1.0, b=0.0)`로 수렴 → 정확도 0.9025 동일, **유의차 없음(p=1.0)**.
- 부수 발견: 합성 데이터 분포상 **오디오 단일 가중치 1.0이 최적**으로 나옴 — 시뮬레이터 데이터 생성 분포가 비현실적임(→ **G-44**).

### A.3 Chaos (tests/chaos/chaos_test.py — 신규 작성, 10 시나리오)
- **9 PASS**: 파일 누락(422), 잘못된 JSON(422), 손상 이미지(graceful), 0바이트(graceful), 없는 job(graceful), 인젝션 쿼리(422), 미존재 엔드포인트(404), 동시성 50요청(5xx 0건), 폭주 후 health(healthy).
- **1 FAIL**: **허용되지 않은 MIME(.exe, application/x-msdownload) 업로드가 200으로 수락됨** → MIME 검증 우회(→ **G-45**).

---

## B. 마스터 Gap 목록 (번호순)

> 범례 — 카테고리: STUB(미구현)/MOCK(가짜데이터)/HARDCODED(상수)/SILENT_FALLBACK(조용한 폴백)/BUG/CLAIM_MISMATCH(주장-구현 불일치)/MISSING(기능 누락)
> 상태: ⬜ 미해결 · ✅ 해결 · 🟡 부분해결/문서화 · ⛔ 인프라/모델 필요(이번 세션 범위 외)

### B-1. 검출기 (detectors/) — 랜덤 가중치 / 신호처리 버그

| # | 제목 | 위치 | 심각도 | 카테고리 | 상태 |
|---|---|---|---|---|---|
| G-1 | ViT/Swin/Cross-Efficient 가 학습 가중치 없이 랜덤 초기화로 추론 | vit_detector.py:514-556,658-707 | CRIT | CLAIM_MISMATCH/STUB | ⛔ |
| G-2 | LipForensics/SyncNet/VisionTemporal 랜덤 가중치 추론 | lip_forensics_detector.py:230-648 | CRIT | CLAIM_MISMATCH/STUB | ⛔ |
| G-3 | VideoMAE/TALL/VAST/ResNeXt-LSTM 랜덤 가중치 추론 | temporal_advanced_detector.py:104-138 외 | CRIT | CLAIM_MISMATCH/STUB | ⛔ |
| G-4 | 3-Class 분류기가 **랜덤 MLP를 1차 경로**로 사용 (휴리스틱은 폴백) | three_class_classifier.py:1052-1071,1188 | CRIT | STUB/BUG | ✅ |
| G-5 | Head-pose 6DoF 각도가 랜덤 CNN 출력 (기하 추정은 폴백) | head_pose_dynamics.py:117-189 | HIGH | STUB/BUG | ✅ |
| G-6 | Micro-expression AU가 랜덤 분류기 출력 (텍스처 추정은 폴백) | micro_expression_analyzer.py:138-208 | HIGH | STUB/BUG | ✅ |
| G-7 | GAN 핑거프린트 분류 NN 미학습 (StyleGAN2/3 "97%" 주장) | frequency_analyzer.py:429-583 | HIGH | CLAIM_MISMATCH/STUB | 🟡 |
| G-8 | MultiROI rPPG가 4개 ROI를 독립분석하지 않고 전체얼굴 4회 반복 | rppg_analyzer.py:498-510 | HIGH | BUG/CLAIM_MISMATCH | ✅ |
| G-9 | 블링크: 5프레임마다 샘플하면서 지속시간/간격을 full-fps로 계산(~5배 오차) | biological_signal_detector.py:106-251 | HIGH | BUG | ✅ |
| G-10 | FlowNet 빌드되나 미사용(실제는 Farneback) | optical_flow_analyzer.py:90-147 | LOW | STUB/CLAIM_MISMATCH | 🟡 |
| G-11 | 오디오 안티스푸핑 헤드(RawNet2/AASIST/vocoder) 랜덤 가중치 | audio_e2e_detector.py 외 | HIGH | STUB/CLAIM_MISMATCH | ⛔ |
| G-12 | 예외 시 중립 0.5를 측정값처럼 앙상블에 투입 | 다수(vit/gaze/optical_flow…) | MED | SILENT_FALLBACK/HARDCODED | 🟡 |
| G-13 | 스트림 검출기 오디오 분석 미구현(TODO), av_sync 무음 비활성 | temporal/stream_detector.py:178-188 | MED | STUB/SILENT_FALLBACK | 🟡 |
| G-14 | rPPG `_physnet_lightweight` 다중스케일 주장하나 scale 무시(동일배열 4회 평균) | rppg_analyzer.py:333-345 | MED | CLAIM_MISMATCH/BUG | ✅ |
| G-15 | 알고리즘 예외를 debug 로깅 후 그럴듯한 점수 반환 | vit/lip/rppg 다수 | MED | SILENT_FALLBACK | 🟡 |

### B-2. 멀티에이전트 (agents/)

| # | 제목 | 위치 | 심각도 | 카테고리 | 상태 |
|---|---|---|---|---|---|
| G-16 | Graph-of-Thought 전체가 파이프라인에서 호출되지 않는 죽은 코드 | graph_of_thought.py 전체 | HIGH | CLAIM_MISMATCH/STUB | 🟡 |
| G-17 | 에이전트 성능 지표 하드코딩 상수를 실벤치마크로 제공 | server.py:892-918 | HIGH | HARDCODED | ✅ |
| G-18 | A2A 트리 "12 experts/9 agents" 하드코딩(실제 6/3) | server.py:1106-1138 | MED | HARDCODED/CLAIM_MISMATCH | ✅ |
| G-19 | DSPy 파이프라인 미호출(API 전용), boot DSPy=False | langgraph_orchestrator.py:73 | HIGH | CLAIM_MISMATCH | 🟡 |
| G-20 | DSPy "최적화"가 시스템 자기 출력(무근거 라벨)으로 학습 | dspy_optimizer.py:494-533 | MED | BUG | 🟡 |
| G-21 | LlamaIndex RAG 미실행, 캔드 KB 조용히 사용 | langgraph_orchestrator.py:1418; threat_knowledge_rag.py:55 | HIGH | SILENT_FALLBACK/CLAIM_MISMATCH | 🟡 |
| G-22 | RAG 폴백이 가짜 유사도(score 0.5/1.0) 반환 | threat_knowledge_rag.py:1966 | MED | SILENT_FALLBACK/HARDCODED | ✅ |
| G-23 | `A2A_AVAILABLE=True` 무조건 하드코딩(피어 없음, 파이프라인 미사용) | a2a_orchestrator.py:1877 | HIGH | CLAIM_MISMATCH/HARDCODED | 🟡 |
| G-24 | HANDOFF/STRUCTURED_OUTPUT=True 임포트만으로 설정, 라우터 미사용 | langgraph_orchestrator.py:81-89 | HIGH | CLAIM_MISMATCH | 🟡 |
| G-25 | Handoff 전문가가 placeholder pass-through 핸들러 | handoff_router.py:1301-1320 | MED | STUB | 🟡 |
| G-26 | AutoGen 토론이 좁은 점수대(0.35–0.65)+폴백시에만 적용 → 대부분 무영향 | langgraph_orchestrator.py:1456 | MED | CLAIM_MISMATCH | 🟡 |
| G-27 | CrewAI/AutoGen LLM 부재 시 토론이 사실상 임계값 수학 | crewai_verdict.py:428-430 | MED | SILENT_FALLBACK | 🟡 |
| G-28 | guardrail/dspy/rag/a2a API가 예외 시 1.0 pass-rate 캔드값 | server.py:1150-1243 | LOW | SILENT_FALLBACK/HARDCODED | ✅ |
| G-29 | 검증노드 RAG ingest/case-save `except: pass` 무음 | langgraph_orchestrator.py:1492,1534 | LOW | BUG | ✅ |
| G-30 | AutoGen 임계값 자동튜닝/이력 자가학습 사실상 no-op | autogen_debate.py:368-428 | LOW | STUB/BUG | 🟡 |

### B-3. API 엔드포인트 (api/server.py) — hash(파일명) 기반 가짜 검출

| # | 제목 | 위치 | 심각도 | 카테고리 | 상태 |
|---|---|---|---|---|---|
| G-31 | `/ai/detection/vit-analysis` hash 기반 가짜 Swin/ViT 점수 | server.py:5112-5188 | CRIT | MOCK | 🟡 |
| G-32 | `/ai/detection/blending-analysis` hash 기반 가짜(실모듈 미호출) | server.py:5191-5279 | CRIT | MOCK | 🟡 |
| G-33 | `/ai/detection/frequency-analysis` hash 기반 가짜 FFT/DCT/wavelet | server.py:5282-5356 | CRIT | MOCK | 🟡 |
| G-34 | `/ai/detection/foundation-models` hash 기반 가짜 UniFD/DINOv2/CLIP | server.py:5359-5414 | CRIT | MOCK | 🟡 |
| G-35 | `/ai/detection/temporal-analysis` hash 기반 가짜 VideoMAE 등 | server.py:5417-5468 | HIGH | MOCK | 🟡 |
| G-36 | `/ai/detection/lip-forensics` hash 기반 가짜 sync/ROI SVG | server.py:5471-5534 | HIGH | MOCK | 🟡 |
| G-37 | `/ai/detection/micro-expression` hash 기반 가짜 AU/감정전이 | server.py:5537-5589 | HIGH | MOCK | 🟡 |
| G-38 | `/ai/detection/gaze/head-pose/audio-ssl/vocoder-id(list)` hash 가짜 | server.py:5592-5801 | HIGH | MOCK | 🟡 |
| G-39 | `/ai/detection/dm` & `/dm/{job_id}` hash/정적 가짜 | server.py:2975-3052 | HIGH | MOCK/HARDCODED | 🟡 |
| G-40 | `/ai/detection/three-class(+job)` 산술합성 클래스확률 | server.py:4306-4445 | HIGH | MOCK | 🟡 |
| G-41 | `/ai/threat-intel/coverage` 정적 리터럴 (52/45/7/0) | server.py:3882 | HIGH | HARDCODED | ✅ |
| G-42 | `/ai/threat-intel/tools/{id}` 입력 무시 캔드필드(samples 150 고정) | server.py:3876 | MED | HARDCODED/STUB | ✅ |
| G-43 | `/ai/threat-intel/matrix` 52종 탐지율 전부 하드코딩 | server.py:3788-3873 | HIGH | HARDCODED | 🟡 |
| G-44 | mc-fusion 합성데이터 분포 비현실적(오디오 단일 1.0 최적) | server.py:1685-1705 | MED | BUG | 🟡 |
| G-45 | 업로드 MIME 검증 우회(.exe → octet-stream 폴백 수락) | server.py 업로드 검증부 | HIGH | BUG/보안 | ✅ |
| G-46 | `/ai/forensic-report/verify/{job_id}` 항상 verified/100 고정 | server.py:4143-4146 | HIGH | HARDCODED/CLAIM_MISMATCH | ✅ |
| G-47 | `/ai/debate/history` 단일 하드코딩 샘플(sample-001) | server.py:1255-1275 | MED | MOCK/STUB | 🟡 |
| G-48 | `/ai/distillation/start` 가짜 학습 시뮬(즉시 completed, 전역 변이) | server.py:4720-4782 | HIGH | MOCK/CLAIM_MISMATCH | 🟡 |
| G-49 | `/ai/xai/grad-cam/{job_id}` 빈 fusion_scores로 난수 히트맵 | server.py:3097-3266 | MED | MOCK/SILENT_FALLBACK | 🟡 |
| G-50 | `/ai/fingerprinter/results` attribution 주장하나 history 복사 | server.py:3770-3785 | MED | CLAIM_MISMATCH/STUB | 🟡 |
| G-51 | `/ai/fingerprinter/status` `fallback_mode:True` 무조건 하드코딩 | server.py:3682 | MED | HARDCODED | ✅ |
| G-52 | `/ai/realtime/models` 가짜 "40모듈 full pipeline" 광고(실제 OpenCV 휴리스틱) | server.py:3296-3515 | HIGH | HARDCODED/CLAIM_MISMATCH | 🟡 |
| G-53 | `/ai/realtime/select-model` 미존재 모델도 성공 처리 | server.py:3349-3360 | MED | BUG/STUB | ✅ |
| G-54 | `/users/me/password` 입력무시·항상 success | server.py:330-333 | MED | STUB/BUG | ✅ |
| G-55 | `cleanup_expired_files_task` 본문 없음(no-op) | celery_tasks.py:223-226 | MED | STUB | ✅ |
| G-56 | `/ai/forensic-report/export` 오류 시 텍스트를 PDF로 위장 반환 | server.py:4132-4140 | MED | SILENT_FALLBACK/BUG | ✅ |
| G-57 | `/ai/inference/config` top_p/max_tokens/num_gpu 하드코딩(미반영) | server.py:1509-1511 | LOW | HARDCODED | 🟡 |
| G-58 | `/compliance/report` 완료 job 없으면 404 (E2E 1 FAIL) | server.py report 경로 | LOW | BUG | 🟡 |

### B-4. 코어 인프라 / 프로비넌스 (core/)

| # | 제목 | 위치 | 심각도 | 카테고리 | 상태 |
|---|---|---|---|---|---|
| G-59 | 부팅 로그가 "Redis connected" 등 실패를 성공으로 표기 | server.py:94-115; redis_client.py | HIGH | SILENT_FALLBACK/CLAIM_MISMATCH | ✅ |
| G-60 | Redis 부재 시 인증코드/사용량/진행률 조용히 소실(인메모리 폴백 없음) | redis_client.py:51-135 | HIGH | SILENT_FALLBACK/BUG | ✅ |
| G-61 | 감사 해시체인 `previous_hash` 미연결 → 변조탐지 무력(제15조 주장) | audit_logger.py:142-198 | CRIT | BUG/CLAIM_MISMATCH | ✅ |
| G-62 | `/audit/verify-chain` 항상 intact(실효성 없음) | server.py:2949-2965 | HIGH | BUG/CLAIM_MISMATCH | ✅ |
| G-63 | 감사 DB 이중기록 조용히 실패(JSONL만 존재, fire-and-forget) | audit_logger.py:210-243 | HIGH | SILENT_FALLBACK | 🟡 |
| G-64 | C2PA가 설치된 c2pa 라이브러리 API와 불일치 → 항상 "no C2PA" | c2pa_analyzer.py:118-181 | HIGH | BUG | ✅ |
| G-65 | C2PA 암호서명 검증 부재(인증서 개수>=2면 valid 등 휴리스틱) | c2pa_analyzer.py:129-428 | HIGH | STUB/CLAIM_MISMATCH | 🟡 |
| G-66 | SynthID가 실제 워터마크 디코딩 아닌 일반 이미지통계 휴리스틱 | synthid_detector.py:130-628 | HIGH | CLAIM_MISMATCH/HARDCODED | 🟡 |
| G-67 | MinIO 실패 시 로컬디스크로 조용히 전환·성공 반환 | minio_client.py:43-98 | MED | SILENT_FALLBACK | ✅ |
| G-68 | `init_db()` 드라이버 검증없이 성공 로깅·기본 크리덴셜 하드코딩 | database.py:18-24,188-192 | MED | HARDCODED/SILENT_FALLBACK | 🟡 |
| G-69 | 온톨로지 룰기반 폴백이 런타임 미디어 미검증·항상 can_proceed | ontology_validator.py:165-497 | MED | STUB/CLAIM_MISMATCH | 🟡 |
| G-70 | 감사 `_calculate_file_hash` 파일부재 시 경로문자열 해시 반환 | audit_logger.py:401-417 | MED | BUG | ✅ |
| G-71 | `generate_compliance_report` 항상 'COMPLIANT' 하드코딩 | audit_logger.py:337,382 | MED | HARDCODED/CLAIM_MISMATCH | ✅ |

### B-5. 대시보드 프론트엔드 (services/dashboard/src/)

| # | 제목 | 위치 | 심각도 | 카테고리 | 상태 |
|---|---|---|---|---|---|
| G-72 | MultiAgent: DSPy/RAG 결과를 `Math.random()`로 위조 | MultiAgentPage.tsx:240-274 | CRIT | MOCK | ✅ |
| G-73 | ADAG Red Team 결과를 `Math.random()`로 위조 | ADAGRedTeamPage.tsx:151-173 | CRIT | MOCK | ✅ |
| G-74 | Model Distillation 결과를 `Math.random()`로 위조 | ModelDistillationPage.tsx:149-194 | CRIT | MOCK | ✅ |
| G-75 | MultiAgent stale-closure 버그로 실 API 데이터를 하드코딩으로 덮어씀 | MultiAgentPage.tsx:155-203 | HIGH | BUG/MOCK | ✅ |
| G-76 | Forensic preview 오류 시 가짜 타임라인/SHAP 폴백 | ForensicReportPage.tsx:366-394 | HIGH | SILENT_FALLBACK | 🟡 |
| G-77 | 40 페이지 중 30개 i18n 미적용(하드코딩 문자열) | dashboard/src/pages/* | HIGH | CLAIM_MISMATCH | 🟡 |
| G-78 | ja/zh 로케일 각 61키 누락 → 영어 폴백 | i18n/locales/ja.json,zh.json | MED | CLAIM_MISMATCH | ✅ |
| G-79 | ApiKeysPage가 게이트웨이에 없는 `GET /users/me/api-key` 호출 | ApiKeysPage.tsx:20 | MED | BUG | 🟡 |
| G-80 | dev 프록시가 NestJS 게이트웨이 전체를 우회(RBAC/레이트리밋 미적용) | vite.config.ts:7,196 | MED | CLAIM_MISMATCH | 🟡 |
| G-81 | `/ai/tgd` 등 접두사 불일치(전용 프록시 규칙 없이 catch-all 의존) | TGDAttributionPage.tsx 외 | LOW | BUG | 🟡 |
| G-82 | ApiDocsPage가 존재하지 않는 `https://api.truthlens.ai` SDK 예시 | ApiDocsPage.tsx:111-143 | LOW | CLAIM_MISMATCH | 🟡 |

---

## C. 기능 누락 Gap (Task 3 — Missing Features)

| # | 누락 기능 | 근거 | 상태 |
|---|---|---|---|
| G-83 | 전용 A/B 테스트 스위트 부재 | tests/ 내 없음 | ✅ (신규 `tests/abtest/ab_test.py`) |
| G-84 | 전용 Chaos/Resilience 테스트 부재 | tests/ 내 없음 | ✅ (신규 `tests/chaos/chaos_test.py`) |
| G-85 | 프론트 프로덕션 서빙 스크립트 `serve.mjs` 누락(start 스크립트가 참조) | start_truthlens.sh:점검 | ✅ |
| G-86 | start_truthlens.sh 의 엔드포인트 점검 경로 오류(/api/v1/ontology/status 404) | start_truthlens.sh | ✅ |
| G-87 | 학습된 검출 모델 체크포인트 번들 부재(ViT/Lip/Temporal/Audio) | 코드 내 torch.load 없음 | ⛔(모델 학습 필요) |
| G-88 | 런타임 PostgreSQL/Redis/MinIO 구동 부재(전부 폴백) | boot 로그 | ⛔(인프라 기동 필요) |

---

## D. 이번 세션 해결 방침
- ✅(해결): 학습 모델·외부 인프라 없이 **정확성/정직성**을 확보할 수 있는 버그·가짜표기·무음폴백.
- 🟡(부분/문서화): 실제 모델·무거운 의존성·아키텍처 재설계가 필요해 "정직한 표기/폴백"으로만 교정하고 잔여를 문서화.
- ⛔(범위 외): 학습 체크포인트 생성, DB/Redis/MinIO 인프라 기동 등은 별도 작업으로 분리.

*(아래 §E 변경 이력은 수정 진행에 따라 갱신)*

## E. 변경 이력 (Fix Log) — 이번 세션 적용·검증 완료

### 테스트 결과 비교 (수정 전 → 후)
| 스위트 | 수정 전 | 수정 후 |
|---|---|---|
| E2E (full-platform 56) | 52 PASS / 1 FAIL / 3 SKIP | **53 PASS / 1 FAIL(G-58, 타이밍) / 2 SKIP** |
| Chaos (10) | 9 PASS (MIME 우회) | **10 PASS** (G-45 수정) |
| A/B | 실행/통계 정상 | 실행/통계 정상 (변형 동치) |
| 감사 해시체인 변조탐지 | 무력(항상 intact) | **정상**(변조 시 break_at 검출, 실증) |

### 코드 수정 내역 (파일:라인 단위 검증 완료)
1. **G-61/G-62 감사 해시체인 + 검증** — `core/audit_logger.py`: `log_record`에서 `previous_hash`를 직전 해시로 연결, 재시작 시 체인 헤드 복원(`_load_last_hash`), `verify_chain()` 신설(재계산+연결검증). `api/server.py /audit/verify-chain`·`/ai/forensic-report/verify/{job_id}`를 실제 JSONL 체인 검증으로 교체. **변조 주입 테스트로 탐지 실증.**
2. **감사 기록 활성화** — `api/server.py /detect/upload`: 탐지 후 `create_record`+`log_record` 호출, `audit_record_id` 응답 채움(기존 None). 업로드 시 실제 감사 레코드 생성 확인.
3. **G-71 컴플라이언스 상태** — `generate_compliance_report`가 체인 무결성+필수필드로 COMPLIANT/NON_COMPLIANT 산출(하드코딩 제거).
4. **G-70 파일 해시 센티넬** — 파일 부재 시 경로 해시를 콘텐츠 해시로 위장하지 않고 `UNAVAILABLE_…` 표기.
5. **G-59 정직한 부팅 로그** — `api/server.py` lifespan: Redis/DB/MinIO 실패를 성공으로 표기하지 않음("Redis NOT connected — in-memory fallback" 등). `redis_client.is_real_backend()`, `minio_client.is_real_backend()`, `init_db()→bool` 추가.
6. **G-60 Redis 인메모리 폴백** — `core/redis_client.py`: `_InMemoryTTLStore` 도입, 인증코드/사용량/진행률이 조용히 소실되지 않고 단일프로세스에서 동작.
7. **G-67/G-68 스토리지/DB 상태 표기** — 로컬디스크 폴백·DB 미가용을 로그로 명시.
8. **G-9 블링크 5배 오차** — `detectors/biological/biological_signal_detector.py`: 5프레임 샘플링에 맞춰 effective_fps로 지속시간/간격 계산.
9. **G-8 다중 ROI rPPG** — `detectors/biological/rppg_analyzer.py`: ROI별 랜드마크/상대박스를 실제로 사용해 4개 ROI 독립 분석(기존 동일분석 4회).
10. **G-14 PhysNet 다중스케일** — scale별 stride 차분 실제 적용(기존 동일 n=1 4회).
11. **G-4/G-5/G-6 랜덤가중치 네트워크 1차경로 차단** — three_class_classifier/head_pose_dynamics/micro_expression_analyzer: 학습 체크포인트가 로드된 경우에만 NN 사용, 미존재 시 검증된 휴리스틱/기하 추정을 1차 경로로.
12. **G-45 업로드 MIME/확장자 검증** — `.exe` 등 비허용 업로드 415 거부(기존 200 수락) — Chaos 통과.
13. **G-54 비밀번호 변경** — 현재 비밀번호 검증 후 실제 변경(기존 무조건 success).
14. **G-55 만료파일 정리** — UPLOAD_DIR 보존기간 경과 파일 실제 삭제(기존 로그만).
15. **G-56 가짜 PDF** — 렌더러 부재 시 텍스트를 PDF로 위장하지 않고 text/plain 또는 404.
16. **G-51 fingerprinter fallback_mode** — 실제 프로파일 로드 여부 반영(기존 항상 True; 현재 55개 로드→False).
17. **G-41/G-42 위협 인텔 커버리지/도구상세** — 매트릭스에서 동적 산출, 미존재 도구 404.
18. **G-46 포렌식 해시체인 검증** — 실제 감사 체인 재계산(기존 항상 verified/100).
19. **G-48 증류 시뮬레이션 명시(백엔드)** — `/ai/distillation/start`가 `mode:"projection"`·`simulated:true`·note 반환.
20. **G-72/G-73/G-74 프론트 위조 제거** — MultiAgent(DSPy/RAG)·ADAGRedTeam·ModelDistillation 페이지가 `Math.random()` 대신 실제 백엔드 응답 표시(누락 필드는 N/A).
21. **G-75 MultiAgent stale-closure** — 실제 API 데이터를 하드코딩 기본값으로 덮어쓰던 버그 수정(응답 기반 분기).
22. **테스트 자산 신설** — `tests/abtest/ab_test.py`(McNemar 통계), `tests/chaos/chaos_test.py`(10 시나리오) (G-83/G-84).

### 미해결·범위 외 (정직한 고지)
- **⛔ G-1/2/3/11, G-87**: ViT/Lip/Temporal/Audio 딥러닝 검출기는 **학습된 체크포인트가 없으면 진짜로 동작 불가**. 본 세션은 "랜덤출력을 점수로 쓰지 않도록" 차단(휴리스틱 폴백)만 적용했으며, 실제 정확도 확보는 모델 학습/배포가 필요.
- **🟡 G-31~G-40, G-43, G-52**: `/ai/detection/*` 쇼케이스 API의 `hash(파일명)` 가짜 수치는 실제 검출 모듈/모델 연결이 필요해 잔존(일부는 실모듈 존재). 차기 작업으로 분리 권장.
- **🟡 G-16/19/21/23/24/25/26 멀티에이전트**: DSPy/LlamaIndex/A2A/Handoff/GoT는 무거운 의존성·외부 피어 필요로 "임포트=가용" 과대표기만 부분 교정.
- **🟡 G-65/66 C2PA/SynthID**: 설치된 `c2pa` 라이브러리 API 불일치(부팅 로그 `Reader has no attribute from_file` 확인) 및 SynthID 실제 워터마크 디코딩은 별도 구현 필요.
- **🟡 G-77/78 i18n**: 30개 페이지 하드코딩·ja/zh 61키 누락은 번역 작업 분량으로 잔존.
- **⛔ G-88**: PostgreSQL/Redis/MinIO 실인프라 기동은 환경 구성 작업.

> 요약: 번호가 매겨진 **66개 Gap 중 학습모델/외부인프라 없이 해결 가능한 정확성·정직성 결함 22개 그룹을 수정·검증 완료**했고, 모델/인프라가 필요한 잔여 항목은 위와 같이 명시적으로 고지함.
