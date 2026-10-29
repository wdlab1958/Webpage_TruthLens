# TruthLens 판정·신뢰도 의미 정의 (Phase 1-1 · 1-2 · 1-4 · 1-6 · 1-7)

| 항목 | 내용 |
|---|---|
| 구현 | `services/ai-core/src/core/module_result.py`, `core/versioning.py`, `agents/langgraph_orchestrator.py` (`fusion_node`, `verdict_node`, `detect`) |
| 파이프라인 버전 | `PIPELINE_VERSION = 2.1.0-phase1` |
| 해소 결함 | H-01 (비결정성), H-02 (자유서술 파싱), H-03 (confidence 의미 불일치), H-04 (센티넬 증거), H-05 (av_sync 모순), H-06 (cross_modal 기본값), H-07 (프레임 과소), C-04 (few_shot) |

## 1. ModuleResult 표준 스키마

모든 탐지 노드 출력은 융합 전에 아래 스키마로 정규화된다.

```json
{"module": "biological", "version": "2.1.0-phase1",
 "status": "OK | INSUFFICIENT | FAILED | SKIPPED | NOT_IMPLEMENTED",
 "p_fake": 0.37, "uncertainty": 0.41, "evidence": [...], "latency_ms": 812,
 "input_hash": "<sha256>", "reason": ""}
```

| 상태 | 의미 | 융합 | 근거 |
|---|---|---|---|
| OK | 정상 산출 | 포함 | 포함 |
| INSUFFICIENT | 입력 부족 (프레임·길이·얼굴 미검출·rPPG 산출 불가·깜빡임 표본 부족) | **제외** | **제외** |
| FAILED | 오류·타임아웃·구조화 출력 파싱 실패 | 제외 | 제외 |
| SKIPPED | 모달리티 해당 없음 (오디오 전용 등) | 제외 | 제외 |
| NOT_IMPLEMENTED | 코드만 존재, 판정 경로 미연결 | 제외 | 제외 |

* `p_fake` 는 항상 **[0.01, 0.99]** 로 클리핑된다. 0.0 / 1.0 은 금지.
* INSUFFICIENT 규칙: rPPG SNR 센티넬(≤ −50 dB) + 깜빡임 표본 부족(관측 < 30 s 또는 이벤트 < 5 또는 얼굴 검출률 < 50 %) → 생체 모듈 INSUFFICIENT. cross_modal 은 프레임/오디오 텍스트가 없으면 SKIPPED/INSUFFICIENT (0.6 고정값 폐지).

## 2. 동적 가중치 재정규화

기본 가중치 `visual 0.25 · audio 0.15 · biological 0.30 · av_sync 0.15 · few_shot 0.10 · ocr_text 0.05`.
OK 모듈의 가중치만으로 합이 1 이 되도록 재정규화한다.

```
coverage = Σ(base weight of OK modules) / Σ(all base weights)
coverage < 0.40  →  INSUFFICIENT_EVIDENCE  →  verdict_v2 = INCONCLUSIVE
```

## 3. VerdictV2 와 레거시 매핑

| verdict_v2 | 조건 (p_fake) | legacy `verdict` |
|---|---|---|
| MANIPULATED | ≥ 0.85 | FAKE |
| LIKELY_MANIPULATED | ≥ 0.62 | FAKE |
| INCONCLUSIVE | 그 외, 또는 INSUFFICIENT_EVIDENCE | UNCERTAIN |
| LIKELY_AUTHENTIC | ≤ 0.38 | REAL |
| AUTHENTIC | ≤ 0.15 | REAL |

API 응답·이력·감사기록에는 `verdict`(레거시) 와 `verdict_v2` 가 함께 실린다.

## 4. p_fake 와 confidence 의 분리 (H-03)

| 필드 | 정의 |
|---|---|
| `p_fake` | 융합된 조작 확률 (보정 대상). 0.01–0.99 |
| `uncertainty` | `0.6·(1−coverage) + 0.4·min(1, 2·std(p_i of OK modules))`, 0.01–0.99 |
| `confidence` | `1 − uncertainty`. **p_fake 와 독립**이며 1.0 이 될 수 없다 |
| `human_review_required` | `confidence < 0.7` 또는 INSUFFICIENT_EVIDENCE 또는 LLM 의견 충돌 |

즉 "final 0.40 → UNCERTAIN 인데 confidence 0.99" 같은 조합은 더 이상 나오지 않는다. 낮은 coverage·모듈 간 불일치는 confidence 를 낮춘다.

## 5. LLM 의 역할 (Phase 1-4)

* 기본값 `TRUTHLENS_LLM_DECIDES=0`: **판정은 수치 경로가 결정**한다. CrewAI 토론은 호출하지 않고 결정론적 규칙 근거(`_fallback_verdict`)만 사용한다.
* `TRUTHLENS_LLM_OPINION=1`: CrewAI 의견을 생성하되 `llm_opinion` 으로만 기록한다. 수치 판정과 충돌하면 `human_review_required=true` + `review_reason` 으로 HITL 큐로 보낸다.
* `TRUTHLENS_LLM_DECIDES=1`: 레거시 동작(LLM 판정). 감사 목적 외 권장하지 않음.
* VLM 은 Ollama `format`(JSON Schema, `detectors/visual/vlm_schema.py`) 로 구조화 출력이 강제되고, `TRUTHLENS_STRICT_STRUCTURED_OUTPUT=1`(기본) 에서는 파싱·스키마 실패 프레임을 FAILED 로 처리한다. 자유서술 정규식 점수 추정·텍스트 기반 점수 보정은 비활성.

## 6. 결정론 (Phase 1-3)

* LLM/VLM: temperature 0, seed 42 (`TRUTHLENS_DETERMINISTIC_LLM`, `TRUTHLENS_LLM_SEED`).
* 프레임 선택: 균등 그리드 ∪ 장면전환 상위 (32×32 썸네일 차분, 무작위성 없음). 최소 32 프레임 (`TRUTHLENS_MIN_SAMPLED_FRAMES`), VLM 은 그 중 5 프레임 (`TRUTHLENS_VLM_FRAMES`).
* 결과 캐시: 키 = `sha256(media_sha256 | PIPELINE_VERSION | model_versions | config_hash)`. 동일 입력 재분석은 저장된 결과를 비트 단위로 동일하게 반환 (`cache_hit=true`). `options.force_reanalyze=true` 로 우회.
* LangGraph thread_id 도 입력 sha256 기반.

## 7. 감사 체인 확장 (Phase 1-9)

`AuditRecord` 에 `pipeline_version`, `config_hash`, `verdict_v2`, `p_fake`, `uncertainty`, `insufficient_evidence`, `module_results`(전체 ModuleResult), `cache_hit` 가 추가되어 해시체인에 포함된다.

## 8. A/V 동기 규약 (H-05)

* 판정 플래그는 `is_suspicious = fake_probability > 0.6` 하나뿐이며 `summary`·`severity` 는 이 플래그에서 파생된다.
* `delay_ms` 부호: **+ = 오디오가 영상보다 앞섬, − = 영상이 앞섬** (`delay_sign_convention` 필드로 응답에 명시). `delay_abs_ms`, `delay_direction` 병기.
