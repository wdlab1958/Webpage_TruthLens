# TruthLens 엔지니어링 감사 보고서

- 수행자: Claude (Claude Code)
- 일자: 2026-05-31
- 대상: `/home/ubuntu-02/ai_project/TruthLens`
- 수신: Brian

---

## 개요

본 감사는 읽기 전용 검사와 시간 제한(timeout 60~300초)을 건 가벼운 빌드/임포트/테스트 실행으로 진행하였다.
TruthLens 는 약 12GB 규모의 멀티스택 프로젝트이며, 크게 두 개의 실행 계층으로 구성되어 있다.

1. `src/` — 구형 모놀리스. Gradio UI + FastAPI 를 한 포트에 합치는 `src/unified_server.py` 가 진입점. 패키지 경로 없이 `api_server`, `ui_gradio` 등을 직접 임포트한다.
2. `services/ai-core/` — 신형 마이크로서비스. FastAPI 서버 `services/ai-core/src/api/server.py` (`api.*`, `core.*` 패키지). 프런트는 `services/dashboard/` (React/Vite/TS), 게이트웨이는 `services/gateway/` (NestJS/TS). `start_truthlens.sh` 가 운영용 기동 스크립트.

언어/프레임워크: Python 3.12 (FastAPI, Gradio 6.3, PyTorch 2.10+cu128, LangGraph/CrewAI/AutoGen, MediaPipe), TypeScript/Node 22 (React/Vite, NestJS), Docker(`docker-compose.yml`), GitHub Actions(`.github/`).

검증의 한계:
- 실제로 **실행하여 확인(확인)** 한 범위는 (a) venv 임포트 가능성, (b) `services/ai-core/tests/` 단위·라우팅 테스트 실행, (c) `src/unified_server` 및 `api.server` 모듈 임포트, (d) README 기동 명령 경로 검증에 한정된다.
- 통합 테스트(`tests/integration`), E2E(`tests/e2e`, Playwright), 부하 테스트(`tests/load`, locust)는 **실행하지 않았다**. 모두 기동 중인 서버(:7000/:7001/:8000)를 전제로 하기 때문이다.
- 전체 ML 파이프라인(딥페이크 실제 추론, Ollama/vLLM, PaddleOCR, transformers 등)은 모델 다운로드·대용량 자원이 필요하여 **실행하지 않았다**. 따라서 탐지 정확도·성능 수치는 일절 검증하지 못했다.
- 본 환경에는 GPU(NVIDIA RTX 5070, CUDA 사용 가능)가 존재함을 확인하였으나, 장시간 GPU 작업은 의도적으로 회피하였다.

---

## 실행·테스트 결과

### 환경 확인 (확인)
- `venv/` 는 다른 프로젝트 경로(`DeepFake-main/venv`)에서 생성되어 `venv/bin/pip` 의 셔뱅이 깨져 있다. 단, `venv/bin/python3.12` 직접 호출 시 site-packages(584개)는 정상 사용 가능하다. 본 감사의 모든 명령은 `venv/bin/python3.12` 로 실행하였다.
- 주요 의존성 임포트 확인: `gradio 6.3.0`, `fastapi 0.128.0`, `torch 2.10.0+cu128`(`cuda.is_available()=True`), `cv2 4.10.0`, `mediapipe` 정상. `transformers` 는 **미설치**(텍스트 포렌식 기능은 graceful degrade).

### ai-core 단위/라우팅 테스트 (확인)
명령: `cd services/ai-core && venv/bin/python3.12 -m pytest tests/ -q`

결과(최종, 수정 후): **97 passed, 6 failed (약 41초)**.
- 통과: `test_metrics.py`, `test_i18n.py`, `test_security.py`, `test_api.py`(인증/조직/탐지 스텁 등 대부분), `test_rev3_api_routing.py` 대부분.
- 실패 6건(전부 `test_rev3_api_routing.py`):
  - `TestXAI::test_xai_deep_dive` — 응답 키 불일치(`shap_values` 등)
  - `TestRealtimeMonitor::test_realtime_status`
  - `TestThreeClass::test_three_class_detail`
  - `TestDefense::test_defense_status` — `supported_models` 키가 응답 최상위가 아니라 `status` 하위로 이동됨
  - `TestDistillation::test_distillation_status` — 응답이 `status` 대신 `capabilities`/`distilled_models` 등으로 변경됨
  - `TestProxyPathMapping::test_all_get_endpoints` — `/ai/detection/three-class/test-job` 가 200 기대인데 404 반환

  실패 6건은 모두 엔드포인트가 200(또는 404)을 반환하되 **응답 스키마가 테스트가 기대하는 키 이름과 어긋난** 경우이다(크래시 아님).

### 진입점 임포트 (확인)
- `cd src && venv/bin/python3.12 -c "import unified_server"` → `UNIFIED_IMPORT_OK`. PaddleOCR/transformers 미설치 경고는 graceful degrade 로 처리됨. Gradio 6.0 호환 경고 1건 관찰(아래 미해결 항목 참조).
- `cd services/ai-core && PYTHONPATH=src venv/bin/python3.12 -c "import api.server"` → `AICORE_IMPORT_OK` (Admin DB 4 users 로드).

### 노드/빌드 산출물 (확인)
- Node 22.22.2 / npm 10.9.7 존재. `services/dashboard/dist/` 및 `services/gateway/dist/*.js` 빌드 산출물 존재(기빌드 상태). 신규 `npm install`/`npm run build` 는 실행하지 않았다.

---

## 발견된 문제점

### [확인] 1. README 백엔드 기동 명령이 동작하지 않음 — 심각도: 낮음
- 위치: `README.md` 1486–1487행.
- 내용: `cd services/ai-core` 후 `python3 -m uvicorn api.server:app` 를 안내하나, `api`/`core` 패키지는 `services/ai-core/src/` 아래에 있어 `PYTHONPATH` 없이는 실패한다.
- 증거: `cd services/ai-core && python3.12 -c "import api.server"` → `ModuleNotFoundError: No module named 'api'`. `PYTHONPATH=src` 추가 시 정상 임포트.
- 참고: 운영 기동 스크립트 `start_truthlens.sh`(151–152행)는 `PYTHONPATH="$AI_CORE_DIR/src"` 를 올바르게 설정하므로 실제 운영 경로는 문제없다. README 빠른시작 명령만 잘못됨.

### [확인] 2. `test_api.py::test_register` 의 테스트 격리 결함 (flaky) — 심각도: 중간(테스트 한정)
- 위치: `services/ai-core/tests/test_api.py` (수정 전 35–44행).
- 내용: `/auth/register` 는 사용자 정보를 `logs/admin_db.json` 에 **영구 저장**한다(`server.py` 200–283행, `_save_admin_db`). 테스트가 고정 이메일 `test_unit@test.com` 을 사용하여, 최초 실행은 200으로 통과하나 **재실행 시 409(이미 등록됨)** 로 실패한다.
- 증거: 부분 실행 시 `assert 409 == 200` 실패 관찰. `logs/admin_db.json` 에 `test_unit@test.com` 영구 기록됨을 직접 확인(grep 1건).

### [확인] 3. venv 이식성 깨짐 — 심각도: 낮음
- 위치: `venv/bin/pip` 셔뱅 = `/home/ubuntu-02/ai_project/DeepFake-main/venv/bin/python3`, `venv/pyvenv.cfg` 의 생성 경로도 동일.
- 내용: venv 가 다른 프로젝트에서 복사·이동되어 `pip` 직접 호출 불가(`python3.12 -m pip` 도 미동작). 패키지 사용 자체는 가능하나 의존성 추가/갱신이 막혀 있다.

### [추정] 4. rev3 라우팅 테스트 6건 실패 = 테스트-구현 스키마 드리프트 — 심각도: 중간
- 정적 판단: 엔드포인트는 200/404 를 정상 반환하므로 서버 동작 자체는 살아 있다. 테스트가 참조하는 응답 키(`supported_models`, `status`, `shap_values` 등)와 현재 구현의 응답 형태가 어긋난 것으로 보인다. 어느 쪽(테스트 vs 구현)이 정답 계약인지 단정할 근거가 없어 **추정**으로 분류한다. `/ai/detection/three-class/test-job` 404 는 더미 job 라우트 미구현일 가능성이 있으나 미확인.

### [추정] 5. Gradio 6.0 호환성 경고 — 심각도: 낮음
- 위치: `src/ui_gradio.py` 1539행.
- 내용: `gr.Blocks(theme=, css=, js=)` 파라미터가 Gradio 6.0 에서 `launch()` 로 이동됨. 임포트 시 UserWarning 발생. `create_ui()` 는 정상 반환되었으나, 실제 `launch()` 동작에서 테마/CSS/JS 가 무시될 가능성이 있다(실 기동 미수행으로 미확인).

### [추정] 6. `requirements.txt` 와 설치 실태 불일치 — 심각도: 중간
- 정적 판단: `services/ai-core/requirements.txt` 는 transformers/paddleocr 등을 필수로 명시하나 현재 venv 에는 transformers 가 없다. 신규 환경에서 README 의 루트 `requirements.txt` 만 설치하면 일부 기능이 조용히 비활성화될 수 있다(코드가 graceful degrade 처리).

---

## 조치한 내용

### 조치 1 — README 백엔드 기동 명령 수정 (확인 완료)
- 파일: `README.md` 1485–1487행.
- 변경: `python3 -m uvicorn api.server:app ...` → `PYTHONPATH=src python3 -m uvicorn api.server:app ...` (설명 주석 1줄 추가).
- 검증: `cd services/ai-core && PYTHONPATH=src venv/bin/python3.12 -c "import api.server"` → `README_CMD_PATH_OK` 정상 임포트 확인.

### 조치 2 — `test_register` 결정적(idempotent) 수정 (확인 완료)
- 파일: `services/ai-core/tests/test_api.py`.
- 변경: 고정 이메일 대신 실행마다 고유 이메일(`test_unit_{uuid8}@test.com`) 사용. `import uuid` 추가. 단언(assert) 의도(200 + access_token + 이메일 에코)는 그대로 유지.
- 검증: `test_api.py::TestAuthEndpoints` 를 **연속 2회** 실행 → 두 번 모두 `4 passed`. 전체 스위트 최종 `97 passed, 6 failed` 로, `test_register` 가 더 이상 재실행에서 깨지지 않음을 확인.
- 잔여 영향(고지): `/auth/register` 자체가 `logs/admin_db.json` 에 영구 기록하는 구조이므로, 테스트 실행 시 dev DB 에 사용자가 누적된다. 본 감사 중 생성한 `test_unit*` 사용자들은 모두 삭제하였고, `logs/admin_db.json` 의 기존 사용자 수(4명)·구조는 감사 전 상태로 복원하였다.

적용하지 않은 것은 아래 "미해결·위험 항목" 참조.

---

## 미해결·위험 항목

1. **rev3 라우팅 테스트 6건 실패** — 미적용.
   사유: 응답 스키마 계약의 정답이 무엇인지(테스트를 고칠지, 구현을 고칠지) 확인 불가. 테스트 단언을 임의로 현재 응답에 맞추면 실제 회귀를 은폐할 위험이 있어, 함부로 수정하지 않았다. 권고: API 응답 스펙 문서와 대조하여 테스트 또는 핸들러 중 한쪽을 명시적으로 정렬할 것. `/ai/detection/three-class/test-job` 404 는 별도 확인 필요.

2. **venv 이식성 깨짐** — 미적용.
   사유: venv 재생성/패키지 재설치는 네트워크 대용량 다운로드를 수반하고, 잘못 건드리면 현재 동작 중인 584개 패키지 환경을 훼손할 위험이 있다. 권고: 프로젝트 내부에 새 venv 를 깨끗이 재생성 후 `requirements.txt` 설치(특히 transformers 누락 보완).

3. **Gradio 6.0 `Blocks` 파라미터 경고** — 미적용.
   사유: 실 UI 기동 없이 영향(테마/CSS 무시 여부)을 확정할 수 없어 정적 추정에 머문다. 권고: 실 환경에서 `launch()` 로 파라미터 이동 후 UI 회귀 확인.

4. **통합/E2E/부하 테스트** — 미실행.
   사유: 기동 중인 ai-core(:7000)/dashboard(:7001)/gateway(:8000) 와 PostgreSQL/Redis/MinIO 등 외부 서비스가 전제. 본 감사 제약(장시간 서버 비기동) 상 실행하지 않았다.

5. **ML 파이프라인 정확도/성능** — 미검증.
   사유: 모델 다운로드·GPU 장시간 추론 필요. 본 보고서는 탐지 성능에 대해 어떤 주장도 하지 않는다.

---

## 종합 판단

ai-core 백엔드는 임포트·단위/라우팅 테스트 수준에서 살아 있으며(97/103 통과), 실패 6건은 크래시가 아닌 테스트-스키마 드리프트로 보이고, 확인된 결함은 모두 경미(문서 명령 오류·테스트 격리·venv 이식성)하여 저위험 2건을 수정·검증 완료하였으나, 실제 탐지 성능과 통합/E2E 동작은 이 환경에서 검증하지 못했다.
