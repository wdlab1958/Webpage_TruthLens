# TruthLens 웹 검증 결과 수정 지시서

- 작성일: 2026-10-29
- 대상: TruthLens 모노레포 (ai-core / gateway / dashboard)
- 근거: `docs/ADR_INDEX.md` (ADR-001, 006, 021, 022, 025, 032, 033)
- 검증 환경: `http://192.168.45.206:7001` (dev), 관리자 계정 로그인 상태
- 검증 방법: 사이드바 라우트 38개 SPA 순회 2회, uncaught error / unhandled rejection / `console.error` / fetch·XHR 4xx·5xx 수집, 본문 이상 문자열 검사, 이상 페이지는 API 응답 직접 대조

## 0. 요약

| 우선순위 | ID | 영역 | 관련 ADR | 증상 |
|---|---|---|---|---|
| P0 | FIX-01 | ai-core ADAG | ADR-001, ADR-006, ADR-032 | 실패한 공격 실행이 `done`으로 기록되고 회피율 평가·집계에 포함됨 |
| P0 | FIX-02 | ai-core ADAG 에이전트 | ADR-006, ADR-032 | 4개 공격 모듈에서 입력 타입 불일치 예외 |
| P1 | FIX-03 | dashboard `/adag-redteam` | ADR-032 | API는 정상 응답인데 UI가 `NaN%`, "No test results yet." 표시 |
| P1 | FIX-04 | 조직 데이터 / 테스트 | ADR-022 | `/admin/organizations` 24행 중 22행이 테스트 조직, 기본 노출 |
| P2 | FIX-05 | dashboard `/tgd-attribution` | ADR-021, ADR-033 | 헤더 "500개" vs 등록 모델 788개 |
| P2 | FIX-06 | dashboard i18n | ADR-025 | 설정·ADAG 페이지 영문 하드코딩 |

정상 확인 항목: 38개 페이지 렌더링, JS 런타임 오류 0건, 네트워크 실패 0건, 커스텀 404(ADR-036), 4개 언어 선택(ADR-025), 딥링크 직접 로드.

작업 순서는 FIX-01 → FIX-02 → FIX-03 → FIX-04 → FIX-05 → FIX-06 으로 진행한다. 각 FIX 완료 시 해당 검증 절차를 통과해야 다음으로 넘어간다.

---

## FIX-01 [P0] ADAG 실패 실행의 fail-closed 처리

### 관찰된 사실
`GET /api/v1/adag/results` 응답 (2026-10-29 09:4x 기준):

- `summary`: `total_tests: 11`, `evasion_count: 2`, `evasion_rate_pct: 19.61`, `most_vulnerable: "BiologicalSignalInjector"`
- 11건 모두 `status: "done"`, 그중 `agent_results[].success == false` 가 10건
- `error: "No frames loaded"`, `adversarial_path: null` 인 실행에도 `evaluation.evasion_rate_pct: 16.67`, `original_verdict/adversarial_verdict: "UNCERTAIN"` 이 채워져 있음
- `evasion_count / total_tests = 2 / 11 = 18.18%` 인데 `evasion_rate_pct` 는 19.61 — 산식 불일치

### 원칙 위반
- ADR-001: 검증 불가 입력은 판정을 생성하지 않는다. 공격 산출물이 없으면 적대적 탐지 판정과 회피율도 생성하면 안 된다.
- ADR-006: 모듈 실패는 표준 ModuleResult 의 실패 상태로 표현하고, 상위 집계에서 제외되어야 한다.

### 수정 지시
1. 실행 상태를 분리한다.
   - 모든 `agent_results[].success == false` → run `status: "failed"`
   - 일부만 성공 → `status: "partial"`
   - `status: "done"` 은 전 에이전트 성공일 때만
2. `adversarial_path` 가 null 이거나 에이전트가 실패한 경우:
   - `adversarial_detection` 을 생성하지 않는다 (`null`).
   - `evaluation` 은 `null` 로 두거나 `{"evaluable": false, "reason": "<error>"}` 형태로만 기록한다. `evasion_rate_pct`, `evasion_success` 필드를 채우지 않는다.
3. `summary` 집계를 다시 정의한다.
   - `total_tests`: 전체 실행 수 (참고용)
   - `evaluable_tests`: 평가 가능한 실행 수 (신규)
   - `failed_tests`: 실패 실행 수 (신규)
   - `evasion_count`: 평가 가능 실행 중 회피 성공 수
   - `evasion_rate_pct = evasion_count / evaluable_tests * 100`, `evaluable_tests == 0` 이면 `null` (0 이나 NaN 금지, ADR-008 센티넬 금지와 동일 취지)
   - `most_vulnerable` 도 평가 가능 실행만으로 산출, 없으면 `null`
4. 현재 19.61 이 어떤 산식에서 나오는지 코드에서 확인하고, 실행 단위 `evaluation.evasion_rate_pct` 의 평균 등 다른 정의를 쓰고 있었다면 제거하거나 별도 필드명으로 분리한다.
5. 기존 저장 결과 11건에 대해 위 규칙으로 재계산하는 마이그레이션(또는 조회 시 재계산)을 적용한다. 원본 기록은 수정하지 말고, 해시체인 감사 로그(ADR-007)가 걸려 있다면 재계산 결과를 새 레코드로 남긴다.

### 찾을 위치 (추정, 확인 후 진행)
- `ai-core` 내 `adag` 라우터: `/ai/adag/results` 또는 `/api/v1/adag/results` 핸들러
- ADAG harness 의 run 실행·평가 함수 (`evaluation`, `evasion_rate_pct` 를 grep)
- Celery Beat 레드팀 태스크 (ADR-032)

### 검증
- 단위 테스트: 에이전트 실패 → `status=="failed"`, `evaluation` 에 `evasion_rate_pct` 없음
- 단위 테스트: 평가 가능 0건 → `summary.evasion_rate_pct is None`
- 단위 테스트: 평가 가능 3건 중 1건 회피 → `33.33`
- `truthlens-eval` 회귀 게이트(ADR-020) 통과

---

## FIX-02 [P0] ADAG 공격 에이전트 입력 타입 오류

### 관찰된 예외 (`agent_results[].error`)

| 에이전트 | 오류 |
|---|---|
| TextHumanizer | `'str' object has no attribute 'get'` |
| TemporalManipulator | `'list' object has no attribute 'get'` |
| GANFingerprintDisruptor | `'numpy.ndarray' object has no attribute 'get'` |
| BiologicalSignalInjector | `'list' object has no attribute 'astype'` |
| BiologicalSignalInjector | `No frames loaded` (입력: `..._empty.jpg`) |
| BiologicalSignalInjector | `null` (성공 1건) |

### 해석
- 앞의 3건은 에이전트가 dict(설정 또는 ModuleResult)를 기대하는데 원시 값(str/list/ndarray)을 받고 있다. harness → agent 호출 인터페이스가 맞지 않는다.
- `astype` 오류는 프레임 리스트를 `np.ndarray` 로 변환하지 않고 넘긴 것이다.
- `No frames loaded` 는 이미지(`.jpg`) 를 video 전용 에이전트에 넣은 것이다. 상태 응답상 BSI 의 `media_types` 는 `["video"]` 다.

### 수정 지시
1. harness 에서 에이전트 호출부를 찾아 각 에이전트의 입력 시그니처를 하나로 통일한다. 입력은 dataclass 또는 pydantic 모델로 정의하고, 에이전트 내부에서 `.get` 으로 dict 를 가정하지 않는다.
2. 프레임 입력은 호출 전에 `np.asarray(frames)` 로 변환하고 dtype·shape 을 검증한다.
3. 실행 전에 `media_types` 와 입력 파일의 실제 미디어 타입을 대조한다. 맞지 않으면 실행하지 않고 `failed` + `reason: "unsupported_media_type"` 으로 기록한다 (fail-closed).
4. 에이전트 예외는 `str(e)` 만 남기지 말고 예외 클래스명과 traceback 요약을 로그(Loguru)에 남긴다. API 응답에는 클래스명과 메시지만 노출한다.

### 검증
- 에이전트 4종 각각에 대해 지원 미디어 샘플 1건씩 실행해 `success: true` 확인
- 미지원 미디어 입력 시 `failed / unsupported_media_type` 확인
- `/adag-redteam` 에서 Execute Test 로 4종 각 1회 실행 후 결과 목록 반영 확인

---

## FIX-03 [P1] `/adag-redteam` 화면의 응답 매핑 오류

### 관찰된 사실
- API 응답 최상위 키: `results`, `total`, `page`, `limit`, `summary`
- 화면: Total Tests `11`(정상), Evasion Rate `NaN%`, 결과 목록 "No test results yet."
- 콘솔·네트워크 오류 없음. 즉 응답 구조와 컴포넌트가 읽는 키가 다르다.

### 수정 지시
1. ADAG 페이지 컴포넌트와 해당 API 클라이언트/스토어(Zustand)에서 결과 응답을 읽는 부분을 찾는다.
2. 결과 목록은 `response.results` 를, 회피율은 `response.summary.evasion_rate_pct` 를 읽도록 맞춘다. 실제로 어떤 키를 읽고 있었는지 커밋 메시지에 기록한다.
3. FIX-01 이후 `evasion_rate_pct` 가 `null` 일 수 있으므로 `null` 이면 `—` 와 "평가 가능한 실행 없음" 을 표시한다. 숫자 계산은 프론트에서 하지 않는다 (ADR-021: 측정값만 표시).
4. 목록 각 행에 run `status`(done/partial/failed), 에이전트, 실패 사유를 표시한다.
5. 응답 타입을 TypeScript 타입(또는 JSDoc)으로 정의해, 키 불일치가 빌드 단계에서 잡히도록 한다. Python SDK·JS SDK·Postman 컬렉션(ADR-027)에도 같은 스키마 변경을 반영한다.

### 검증
- 현재 데이터 기준: 목록 11행 표시, `NaN` 문자열 0건
- FIX-01 적용 후: 실패 행은 failed 로 표시, 회피율은 평가 가능 실행 기준 값 또는 `—`
- 브라우저에서 `document.body.innerText.includes('NaN') === false`

---

## FIX-04 [P1] 테스트 조직 데이터 노출

### 관찰된 사실
- `/admin/organizations` 전체 24행 중 22행이 `Test Org <숫자>` / `Unit test org`
- 실제 조직은 `Default Organization`, `WDLAB@2023-2026` 2개뿐

### 원칙 위반
- ADR-022: 테스트 데이터는 기록 시점에 태깅하고 기본 숨김

### 수정 지시
1. 원인 차단: 조직을 생성하는 유닛 테스트를 찾아(`"Unit test org"` grep) dev 저장소(JSON 파일 저장소, ADR-017)가 아닌 임시 디렉터리나 fixture 저장소를 쓰도록 바꾼다. 테스트 종료 시 정리(teardown)한다.
2. 태깅: 조직 레코드에 테스트 데이터 태그 필드(ADR-022 에서 이미 쓰는 필드명 사용, 예: `is_test` / `data_origin`)를 적용한다. 테스트 경로로 생성된 조직은 생성 시점에 태깅한다.
3. 조회: `GET /api/v1/organizations` 는 기본적으로 테스트 데이터를 제외하고, `?include_test=true` 일 때만 포함한다. 관리 화면에는 "테스트 데이터 표시" 토글을 둔다 (기본 off).
4. 기존 22건 정리: 삭제하지 말고 태그를 부여해 숨긴다. 삭제가 필요하면 별도 확인 후 진행한다.

### 검증
- 테스트 스위트 실행 전후 dev 저장소 조직 수가 동일
- `/admin/organizations` 기본 화면 2행, 토글 on 시 24행

---

## FIX-05 [P2] T-GD 출처 분석 모델 수 표기

### 관찰된 사실
- 부제: "500개 AI 생성 모델 레지스트리 + 분석 이력 출처 추적"
- 카드: 등록 모델 788개, 패밀리 12개
- 모달리티 합계: Image 550 + Video 118 + Audio 70 + Text 50 = 788 (일치)
- 탭: "모델 검색 (500)"

### 수정 지시
1. 부제의 "500개" 하드코딩 문구를 제거하고, 레지스트리 API 의 실제 개수를 쓰거나 숫자 없는 문구로 바꾼다 (ADR-021).
2. 탭의 "(500)" 이 검색 결과 상한인지 모델 수인지 코드에서 확인한다. 상한이면 "최대 500건" 처럼 의미가 드러나게 바꾸고, 모델 수라면 788 을 쓴다.
3. ADR-033 에 따라 788개 매핑이 실제 존재하는 모델 레지스트리 항목인지 확인하는 기동 self-test(ADR-014)가 있는지 점검하고, 없으면 추가를 검토한다.

### 검증
- 화면의 모델 수 표기가 모두 API 값과 일치

---

## FIX-06 [P2] i18n 누락

### 관찰된 사실 (한국어 선택 상태)
- `/settings`: `Name`, `Email`, `Role`, `Change Password` 영문
- `/adag-redteam`: 페이지 전체 영문 (Red Team Results, Total Tests, Evasion Rate, Execute Test, 모듈 설명 등)

### 수정 지시
1. 두 페이지의 하드코딩 문자열을 i18n 키로 옮기고 ko/en/ja/zh 4개 언어 리소스를 채운다 (ADR-025).
2. 다른 페이지에도 같은 문제가 있는지 확인하기 위해, 컴포넌트 JSX 안의 영문 리터럴을 찾는 lint 규칙 또는 스크립트를 추가한다.

### 검증
- 4개 언어 각각으로 두 페이지 확인, 하드코딩 영문 0건

---

## 공통 완료 조건

1. 각 FIX 는 별도 커밋으로 나누고, 커밋 메시지에 FIX ID 와 관련 ADR 번호를 적는다.
2. FIX-01, FIX-03 은 API 스키마가 바뀌므로 `docs/ADR_INDEX.md` 의 ADR-032 항목 "결과" 란에 변경 사항을 추가한다. 필요하면 신규 ADR 로 분리한다.
3. 모든 FIX 완료 후 웹 전체 재검증:
   - 38개 라우트 순회, JS 오류 0건, 네트워크 4xx/5xx 0건
   - 본문에 `NaN`, `undefined` 0건
   - `/adag-redteam` 결과 목록과 summary 가 API 응답과 일치
   - `/admin/organizations` 기본 화면에 테스트 데이터 없음
4. `truthlens-eval` 회귀 게이트(ADR-020) 통과.

## 참고: 범위 밖 / 미확인

- `docs/ADR_INDEX.md` 원문은 이번 검증에서 열람하지 못했고, 요약 목록을 기준으로 대조했다.
- WebSocket 인증, HttpOnly 쿠키 전환 등 부록 A 의 열린 결정은 이번 검증 범위가 아니다.
- 각 페이지의 버튼 실행(분석 업로드, 시뮬레이션 실행 등) 기능 테스트는 ADAG 를 제외하고 수행하지 않았다. 렌더링과 초기 데이터 로드만 확인했다.
