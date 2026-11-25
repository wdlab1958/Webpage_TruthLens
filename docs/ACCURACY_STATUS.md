# TruthLens 정확도 현황 (Accuracy Status)

**기준일: 2026-11-26 · 제품 버전 4.5.0**

## 1. 결론

**TruthLens 의 탐지 정확도는 검증되지 않았다(미검증).**
공개 벤치마크(FaceForensics++, Celeb-DF, DFDC, ASVspoof 등)에 대한 재현 가능한 측정 결과는 **없다.**
이 문서와 평가 하네스가 만든 리포트(`dataset_sha256` 포함) 외의 정확도 수치는 인용해서는 안 된다.

이유:

| 항목 | 상태 |
|---|---|
| 라이선스가 확보된 벤치마크 데이터셋 | 저장소·설치 환경에 없음 |
| 학습된 딥러닝 탐지기 체크포인트(ViT/DIRE/SeDID/블렌딩/오디오 E2E/보코더 등) | 없음 — `GET /health/models` 에서 `NOT_INSTALLED` |
| 실제 판정에 기여하는 모듈 | VLM(Ollama), 생체신호(rPPG·눈깜빡임), A/V 동기화, OCR·텍스트, 교차모달, Few-shot(CLIP), 포렌식 트래커 — `GET /health/models` 의 `verdict_capable` |

## 2. 지금까지 기록된 측정 (전부)

| 날짜 | 대상 버전 | 표본 | 결과 | 재현 가능 여부 | 출처 |
|---|---|---|---|---|---|
| 2026-04-13 | v4.3 계열 | **6건** (영상) | 정판 1 · 오판 2 · 판정 보류 3 → **실질 정확도 16.7 %** (판정된 3건 기준 33.3 %) | 아니오 — 입력 파일·라벨 매니페스트가 보존되지 않음 | `Test_Report_260413.md` |
| 2026-11-26 | 4.5.0 (pipeline 2.1.0-phase1) | **1건** (영상, 라벨 fake — README 의 "AI 생성" 표기에 따른 소유자 라벨) | §2.1 참조 | 예 (하네스 리포트, `dataset_sha256` 기록) — 단 **표본 1건은 정확도 측정이 아니라 하네스 동작 확인**이다 | `docs/eval/smoke_20261126.{json,md}` |

2026-04-13 측정 이후 판정 로직이 여러 번 바뀌었으므로(v4.4.x 캘리브레이션, Phase 1 판정 의미 재정의) 16.7 % 는
현재 버전의 정확도가 **아니다.** 현재 버전의 정확도는 알 수 없다.

### 2.1 2026-11-26 스모크 실행

`scripts/run_eval.py` 로 로컬에 있던 영상 1건을 **실제 파이프라인**(in-process, Ollama `gemma3:4b`/`gemma3:latest`/`qwen2.5:7b`)에 통과시켰다.

| 항목 | 값 |
|---|---|
| 표본 수 | **1** (fake 1, real 0) — 파일 `christmas_photo_shoot.webm` (1.6 MB) |
| 결과 | 판정 **UNCERTAIN / INCONCLUSIVE** (`p_fake` 0.558) → **판정 보류 1건, 정판 0건** |
| 정확도(전체 기준) | 0 / 1 — **표본 1건이므로 정확도로 인용할 수 없다** |
| 판정 보류율 | 1 / 1 |
| AUROC, precision, 판정 기준 정확도 | 계산 불가(`null`) — 단일 표본·단일 클래스 |
| 모듈 상태 | visual·audio·biological·av_sync·few_shot·ocr_text = OK, **cross_modal = FAILED** |
| 지연 | 약 26초 (GPU 12 GB, 타 프로세스 7.6 GB 사용 중) |
| dataset_sha256 | `8c790b2dd5d0bd5d1121d5bf8bfb4c0dca985f83cfc293213254ebaeeb74727c` |

이 실행이 보여 주는 것은 "하네스가 실제 모델로 끝까지 돌고 리포트를 만든다"는 사실뿐이다.
로컬에는 라벨이 붙은 진본·위조 표본 세트가 없어(업로드 폴더의 과거 파일은 라벨이 없다) 그 이상의 측정은 하지 못했다.
같은 파일을 그 직전에 한 번 더 돌렸는데, 작업 디렉터리 때문에 모델 설정 파일을 찾지 못해 내장 기본값(MiniCPM-V)으로 실행되었고 그때도 판정 보류였다(`p_fake` 0.461). 설정 경로가 작업 디렉터리에 의존하던 문제를 고친 뒤 다시 실행한 결과가 위 표다.

## 3. 삭제·정정된 수치

아래 수치는 재현 가능한 측정이 없어 2026-11-26 에 삭제하거나 "미검증/목표치"로 표시했다.

| 위치 | 과거 표기 | 조치 |
|---|---|---|
| `README.md` "정확도 (실험 데이터셋)" | FaceForensics++ 92.5 % · Celeb-DF 88.1 % · DFDC 85.7 % (정밀도·재현율·F1 포함) | 표 삭제, 미검증 고지로 교체 |
| `README.md` v4.0 "기대 효과" | 탐지 정확도 ~85 % → 92-95 % 등 | "목표치(미검증)" 표기 |
| `README.md` 기능 설명 | "GAN 핑거프린트 97 %+ 분류", "98 %+ 정확도", "생성 품질 80 %+ 저하", "평균 탐지율 88.9 %", "Detection Head (95 %+)", "기본 모듈 94 % ↔ Student 88 %" | "미검증 목표치" 표기 또는 삭제 |
| `docs/compliance/model_card.md` §4~6 | 학습 데이터 목록, FF++ 97.2 % / AUC 0.992 등 평가표, 피부색·성별 편차 ±3 %/±2 % | 삭제 — 학습·평가·편향 분석이 수행된 기록이 없음 |
| API `GET /ai/agents/comparison` | langgraph 0.93 · crewai 0.91 · autogen 0.90 · GoT 0.94 (고정값) | 삭제 — 전부 `null` / `UNMEASURED` |
| API `GET /ai/detect/analytics` | `accuracy`·`f1_score`·`precision` 키로 신뢰도 통계를 반환 | `accuracy: null`, 키를 `mean_confidence`·`decided_rate`·`abstention_rate` 로 정정 |
| API `/ai/distillation/*`, `/ai/realtime/models` | teacher 0.94~0.85, student = teacher×0.94, 파일 모델 0.88/0.89 | 전부 `null` (`metrics_source: "unmeasured"`) |
| 대시보드 BI "정확도" 카드, 멀티에이전트 "Expected Improvement Matrix" | 신뢰도 평균을 정확도로 표시 / ~85 % → 92-95 % | "정확도 미검증" 표시 / "목표치 — 미검증" |
| 그 밖의 기획·제안·마케팅 문서(`*.md`) | 다수의 목표·기대 수치 | 문서 머리에 미검증 고지 배너 추가 (§5 목록) |

## 4. 정확도를 측정하는 방법 (재현 가능한 절차)

```bash
# 1) 라벨이 있는 매니페스트를 만든다 (CSV 또는 JSONL)
cat > eval/my_set.csv <<CSV
path,label,modality
media/clip001.mp4,fake,video
media/photo17.jpg,real,image
media/voice03.wav,fake,audio
CSV

# 2) 실제 파이프라인으로 평가한다 (모델·Ollama 가 떠 있어야 한다)
venv/bin/python scripts/run_eval.py --manifest eval/my_set.csv --out eval/results/my_set.json
#    → eval/results/my_set.json + my_set.md

# 가동 중인 서버로 평가하려면
venv/bin/python scripts/run_eval.py --manifest eval/my_set.csv --out r.json --api http://127.0.0.1:8002 --token <JWT>
```

리포트에 들어가는 것: 혼동행렬(FAKE/REAL/판정 보류/오류), 정확도(전체 기준·판정된 표본 기준), precision/recall/F1,
AUROC(점수가 있는 표본), **판정 보류율**, 모달리티별 분해, 제품·파이프라인 버전, `model_versions`, `config_hash`,
**`dataset_sha256`**(파일 내용 해시 + 라벨로 계산 — 같은 데이터면 어디서 돌려도 같은 값), 표본별 결과.
계산할 수 없는 지표(단일 클래스의 AUROC 등)는 `null` 로 남는다. 수치를 만들어 내는 코드는 없다.

하네스 자체의 정확성은 `services/ai-core/tests/test_eval_harness.py`(스텁 탐지기, 13개 테스트)가 검증한다.

### 인용 규칙

정확도를 문서·제안서·UI 에 쓸 때는 반드시 **표본 수, 데이터셋 이름과 `dataset_sha256`, 제품·파이프라인 버전, 판정 보류율**을
함께 적는다. 이 네 가지가 없는 수치는 "미검증"이다.

## 5. 미검증 고지 배너가 추가된 문서

- `2026_rnd_deepfake-II.md`
- `2026_rnd_deepfake.md`
- `40_Implementation_TGD.md`
- `AI-Expo_Senario.md`
- `Fakecheck_vs_TruthLens_비교자료.md`
- `Fusion_Simulation_Rev2.md`
- `Multi_Agent_TruthLens.md`
- `Ontology_TruthLens.md`
- `PHASE3_PHASE5_SUMMARY.md`
- `README_UPDATE.md`
- `Rev3_Plan_TruthLens.md`
- `TruthLens_Guide_Rev4.md`
- `TruthLens_Marketing_Report.md`
- `TruthLens_Presentation.md`
- `TruthLens_Request.md`
- `TruthLens_Users_Guide_Rev3.md`
- `TruthLens_Users_Guide_Rev4.md`
- `docs/TruthLens_점검결과_및_Phase별_구현계획서.md`

측정 기록인 `Test_Report_260413.md` 는 배너 없이 그대로 두었다 (위 §2 의 유일한 과거 측정).

`.docx` / `.pdf` / `.pptx` / `.xlsx` 형식의 문서는 수정하지 않았다 — 같은 종류의 수치가 남아 있을 수 있으므로
외부 배포 전에 별도 검토가 필요하다 (`docs/RELEASE_READINESS.md` 잔여 항목).
