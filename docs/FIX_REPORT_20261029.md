# TruthLens 웹 검증 수정 지시서(FIX-01~06) 구현 결과 보고

| 항목 | 내용 |
|---|---|
| 기준 문서 | `docs/TruthLens_FIX_ORDER_2026-10-29.md` (근거 ADR: `docs/ADR_INDEX.md` 001·006·021·022·025·032·033, 신규 037) |
| 보고일 | 2026-10-29 |
| 검증 환경 | ai-core `127.0.0.1:8002` · gateway `:8130` · dashboard(Vite dev) `http://192.168.45.206:7001` · Ollama gemma3:4b |
| 결과 요약 | **FIX-01~06 전부 구현.** 유닛 694 passed / 0 failed, E2E 73/73 passed, 웹 38 라우트 순회 JS 오류 0 · 4xx/5xx 0 · NaN/undefined 0 |

## 1. 항목별 구현

### FIX-01 [P0] ADAG 실패 실행의 fail-closed 처리 — 완료
- `harness_runner.py`: 에이전트가 산출물(`adversarial_path`)을 내지 못하면 **SUT 를 호출하지 않고** `status="failed"`, `adversarial_detection=null`, `evaluation={evaluable:false, reason}` 로 기록. 성공 실행은 `evaluation.evaluable=true` 에만 `evasion_success`/`evasion_rate_pct` 존재. composite 는 전원 성공 `done` / 일부 `partial` / 전원 실패 `failed`.
- `summary` 재정의: `total_tests`, `evaluable_tests`(신규), `failed_tests`(신규), `partial_tests`, `evasion_count`, `evasion_rate_pct = evasion_count / evaluable_tests × 100`(분모 0 → `null`), `mean_der_pct`(과거 "평균 DER" 를 별도 지표로 분리), `most_vulnerable`(평가 가능 실행만, 없으면 `null`), `per_agent`, `definition`.
- 19.61 % 의 출처: 구 코드는 **실패 실행에도 붙어 있던 실행 단위 DER(신뢰도 하락률)의 산술평균**을 `evasion_rate_pct` 로 반환했다(`sum(der)/total_runs`). 회피 성공 수와 무관한 값이었다.
- 과거 저장분 11건: 파일(`services/logs/adag_results.json`)은 수정하지 않고 **조회 시 `normalize_result()` 로 재정규화**(`normalized: true`). 결과: 10건 `failed`/평가 불가, 1건 평가 가능(회피 0) → `evasion_rate_pct = 0.0`(분모 1).
- NaN/±Inf 는 저장·응답 모두 `null` 로 정규화(`sanitize_json`). 수정 이전에 저장된 `Infinity` 1건이 `allow_nan=False` 저장을 통째로 막던 것도 확인해 저장 시 기존 목록까지 재정규화한다(회귀 테스트 `test_persist_sanitizes_legacy_infinity`). 실제로 탐지기 결과 `forensic_result.device_fingerprint.sensor_noise_pattern.spectral_flatness = inf` 가 응답 500 을 일으키던 것을 확인·차단.
- 단일 실행 조회 `GET /ai/adag/results/{run_id}` 신설(대시보드 폴링용, 미저장 시 `{status:"pending"}`).

### FIX-02 [P0] ADAG 공격 에이전트 입력 타입 오류 — 완료
- `agents.py` 래퍼가 하위 모듈의 실제 반환 타입을 사용하도록 전면 수정: `TextHumanizer.humanize()→str`, `TemporalConsistencyManipulator.manipulate()→List[ndarray]`, `GANFingerprintDisruptor.disrupt()→ndarray`, `BiologicalSignalInjector.inject_all_signals(ndarray)`. 이전 코드는 전부 dict 를 가정해 `.get` 을 호출했다(점검에서 본 4개 예외의 원인).
- 프레임은 `_frames_to_array()` 로 `(N,H,W,3) uint8` 검증 후 전달(`astype` 오류 해소).
- 미디어 타입 게이트: `resolve_media_type()`(명시값 > text_content > 확장자, 모르면 `unknown`)과 에이전트 `media_types` 를 실행 전에 대조 → 불일치 시 `unsupported_media_type` 으로 `failed`. API `/ai/adag/run` 은 명시 경로 불일치 415, 텍스트 전용 에이전트에 텍스트 없음 400, 경로 미지정 시 **지원 타입의 최근 업로드만** 자동 선택(테스트 파일 제외).
- 품질 지표 SSIM/PSNR 은 하드코딩 상수(`0.95/38.0`, `0.92/35.0`) 대신 실측(ADR-021).
- 예외: 응답에는 `클래스명: 메시지`, traceback 은 Loguru 로그에만.
- 라이브 실행 결과(각 1회):

  | 에이전트 | 입력 | 공격 | 품질(실측) | SUT 평가 | 소요 |
  |---|---|---|---|---|---|
  | TextHumanizer | text_content | 성공(`_th.txt`) | preservation 1.0 (변경 없음) | **평가 불가** — `/detect` 가 텍스트를 받지 않음 | 0 s |
  | GANFingerprintDisruptor | PNG 업로드 | 성공 | SSIM 0.94 · PSNR 14.1 | 평가 가능, FAKE→FAKE, 회피 실패(DER −0.4 %) | 9 s |
  | TemporalManipulator | mp4 | 성공 | SSIM 0.999 · PSNR 56.0 · 10프레임 | 평가 가능, UNCERTAIN→UNCERTAIN, 회피 성공(DER 30.2 %) | 49 s |
  | BiologicalSignalInjector | mp4 | 성공 | SSIM 1.000 · PSNR 87.8 | 평가 가능, UNCERTAIN→UNCERTAIN, 회피 성공(DER 30.9 %) | 29 s |

  점검 당시 4개 예외(`'str'/'list'/'ndarray' has no attribute 'get'`, `'list' has no attribute 'astype'`)는 재현되지 않는다. 라이브 summary: 총 17 · 평가 가능 5 · 실패 10 · 회피 2 → `evasion_rate_pct` 40.0, 분모 명시.
  **주의**: BSI 는 SSIM 1.000(사실상 동일 영상)인데도 SUT 신뢰도가 0.66→0.46 으로 떨어져 "회피 성공"으로 집계됐다. 공격 효과가 아니라 영상 SUT 의 실행 간 분산일 가능성이 크다. 동일 파일 2회 탐지(대조군)로 분산을 측정해 evaluator 의 회피 판정 임계값에 반영해야 한다(부록 A 추가).

### FIX-03 [P1] `/adag-redteam` 응답 매핑 — 완료
- 원인: 컴포넌트가 `res.data.items` 와 `summary.evasion_rate`(0~1) 를 읽었으나 API 는 `results` 와 `summary.evasion_rate_pct` 를 반환 → 빈 목록 + `NaN%`.
- `ADAGRedTeamPage.tsx` 재작성: 응답 타입 `AdagResultsResponse/AdagRun/AdagSummary/AdagEvaluation`(discriminated union) 정의, 목록은 `results`, 회피율은 `summary.evasion_rate_pct` 를 **계산 없이** 표시, `null` 이면 `—` + "평가 가능한 실행 없음". 행에 상태(완료/부분 성공/실패/오류/시간 초과)·공격 체인·실패 사유 열 추가.
- "테스트 실행" 은 큐 응답 후 `/adag/results/{run_id}` 를 폴링해 **실제 결과**로 보고서를 그린다(이전에는 존재하지 않는 `confidence_before` 등을 읽어 NaN 이 생겼다).
- SDK/Postman: `packages/truthlens-sdk`, `packages/js-sdk`, `docs/postman` 에 ADAG 호출이 없어 갱신 대상 없음(grep 확인).

### FIX-04 [P1] 테스트 조직 데이터 노출 — 완료
- 원인 차단: `tests/conftest.py` 가 세션마다 `logs/admin_db.json` 을 임시 디렉터리로 복사하고 `TRUTHLENS_ADMIN_DB_PATH` 로 서버를 그 복사본에 연결 → 유닛 테스트는 dev 저장소에 쓰지 않는다(테스트로 검증: `test_pytest_uses_temp_admin_db`). E2E 는 생성한 조직을 마지막에 삭제한다.
- 태깅: `_is_test_org(name, description)` 패턴으로 생성 시 `is_test` 부여(요청에 `is_test` 명시 시 우선). 기동 시 미태깅 레코드 소급 태깅 — 24건 중 22건 태깅, **삭제 없음**.
- 조회: `GET /organizations` 기본 제외, `?include_test=true` 포함. `/organizations/me`·quota 는 테스트 조직을 선택하지 않는다. 관리 화면에 "테스트 데이터 표시" 토글(기본 off, 숨김 건수 표시)과 `테스트` 배지.
- 검증: 기본 화면 2행(Default Organization, WDLAB@2023-2026), 토글 on 시 전체 행 + 배지.

### FIX-05 [P2] T-GD 모델 수 표기 — 완료
- 부제·탭의 "500" 하드코딩 제거 → `registry.total_models` 표시. 탭의 "(500)" 은 검색 상한이 아니라 하드코딩 문구였다(검색 API 상한은 100건).
- ADR-033 점검 결과: 기본 레지스트리가 500개를 맞추려고 `Diffusion-Model-012` 류 **존재하지 않는 모델 338개**를 생성하고 있었다. 로드 시 제외(`placeholders_excluded`)하고 패딩 루프를 삭제했다. `/ai/tgd/registry` 에 `source_breakdown {curated, crawled_huggingface}` 추가, 화면에 "검증 등록 162 · HF 크롤링 288 · 플레이스홀더 338개 제외" 표시. 현재 총 450.

### FIX-06 [P2] i18n 누락 — 완료
- `/settings`: 이름·이메일·역할·비밀번호 입력 placeholder·버튼·토스트를 `settings.*` 키로 이전. `/adag-redteam`: 전 문구를 `adag.*` 70 키로 이전. ko/en/ja/zh 4개 로케일 모두 채움.
- 점검 스크립트 `services/dashboard/scripts/check-i18n-literals.mjs` (`npm run i18n:check`, `--strict` 시 exit 1): JSX 텍스트·placeholder/title 의 영문 2단어 이상 리터럴 검출. 두 페이지는 0건. **저장소 전체는 27개 파일 118건** 잔존(이번 범위 밖, 목록은 스크립트 출력 참조).

## 2. 테스트 결과

| 테스트 | 결과 |
|---|---|
| ai-core 유닛 전체 | 694 passed / 0 failed (신규 `tests/test_adag_harness.py` 17, `tests/test_org_test_data.py` 5) |
| 유닛·E2E 실행 후 dev 저장소 조직 수 | 실행 전후 동일 25건(테스트 태그 23) — 유닛은 임시 DB, E2E 는 자체 정리 |
| E2E | 73/73 passed (신규: FIX-01/03 스키마, FIX-02 미디어 게이트, FIX-04 숨김·삭제) |
| 웹 38 라우트 순회 (Chrome, 로그인 상태) | 38/38 렌더링, uncaught error 0, unhandled rejection 0, console.error 0, fetch/XHR 4xx·5xx 0, 본문 NaN 0 · undefined 0 |
| `/adag-redteam` | 목록 17행 표시, summary 가 API 와 일치, `NaN` 0건 |
| `/admin/organizations` | 기본 2행, 토글 on 시 전체(테스트 배지 표시) |
| `/tgd-attribution` | 부제·탭·카드 모두 450 (API 값) |
| `/settings` (한국어) | 이름/이메일/역할/비밀번호 변경 한국어, 영문 하드코딩 0 |
| 대시보드 `tsc --noEmit` | 신규 오류 0 (기존 2파일 오류는 범위 밖) · `npx vite build` 성공 |

## 3. 커밋에 대하여

지시서 공통 완료 조건 1(FIX 별 커밋)은 수행하지 않았다. 작업 트리에 Phase 0~2 구현분(`server.py` 등 동일 파일)이 아직 커밋되지 않은 채 섞여 있어 FIX 단위로 분리된 커밋을 만들 수 없다. Phase 0~2 분을 먼저 커밋한 뒤 본 보고서의 FIX 단위로 나누어 커밋하는 것을 권한다.

## 4. 남은 과제 (ADR 부록 A 반영)

- TextHumanizer 는 공격은 성공하지만 SUT(`/detect`)가 `.txt` 를 받지 않아 `evaluable=false`. 텍스트 모달리티 탐지 경로 연결 필요.
- 탐지 결과 내 `spectral_flatness: inf` 는 ADAG 응답에서만 `null` 처리. 원천(forensic tracker) 수정 필요.
- i18n 잔존 118건(27 파일).
- 영상 SUT 의 실행 간 신뢰도 분산(동일 영상 DER 30 %)이 회피 판정을 오염시킨다. 대조군 측정 후 임계값 재설정 필요.
- `/ai/adag/results` 의 과거 11건은 조회 시 재정규화일 뿐 파일은 구 포맷. 감사 체인 연동 시 재계산 레코드를 별도 저장해야 한다.
