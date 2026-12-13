# 실시간 모니터 (Phase 6) — 구현 및 실측 결과

작성: 2026-12-13 · 코드: `services/ai-core/src/realtime/`, `src/api/realtime_routes.py`, `services/dashboard/src/pages/RealtimeMonitorPage.tsx`
릴리스 범위: **실험 기능 유지** (`TRUTHLENS_ENABLE_EXPERIMENTAL=1` 에서만 노출). 남은 조건은 맨 아래 참고.

## 1. 구현 내용

| 구성 | 내용 |
|---|---|
| 전송 | WebRTC(aiortc, 서버 5fps 샘플링 · 데이터채널 결과 push · 외부 STUN 미사용/LAN 직결) + HTTP 프레임 업로드 폴백(2fps) |
| 주입공격탐지(IAD) | 가상카메라 장치 라벨, 카메라 프레임 타이밍 변동계수(rVFC/RTP 타임스탬프), 동일 프레임 반복, 루프 재생, 센서 노이즈(약), 노이즈 잔차 상관(약). 확률이 아닌 측정값으로 보고. 강한 신호 1개 또는 약한 신호 2개 이상이면 `suspicious` |
| 챌린지-응답 | 서버가 무작위 순서(고개 좌/우·들기, 입 벌리기, 미소)를 지시하고 FaceMesh 기하(yaw·pitch·입 벌림·입 너비)로 수행·응답시간 검증. 단계당 6초 |
| 판정 | 학습된 프레임 분류 모델(ONNX+모델 카드, `models/realtime/`)이 있을 때만 슬라이딩 윈도우(16) 점수. **없으면 점수를 만들지 않음**(`no_model`) |
| 뷰티필터 | 시험용 필터(4종) 적용은 정답 라벨로만 기록하고, 탐지는 '세션 기준선 대비 얼굴 질감 하락'으로만 판단. 세션별 혼동행렬(자가시험) 집계 |
| 지연 SLO | 세션별 서버 처리시간 p50/p95 |
| 평가 로그 | 세션 종료 시 `logs/realtime_sessions/YYYYMMDD.jsonl` 에 신호 요약 + 평가 라벨(genuine / attack:*) 기록 → FPR 산출 입력 |

제거한 것: 기존 경험칙 점수(선명도·윤곽선)와 **"필터를 적용했다는 사실로 점수를 올리던" 로직**, 학습되지 않은 무작위 가중치 CNN 경로, 증류 '추정' 모델 목록.

## 2. 실측 결과 (`python -m realtime.eval_iad`, 2026-12-13)

원천: Wikimedia Commons 공개 영상 7편(퍼블릭 도메인 / CC BY 3.0 / CC BY-SA 4.0)에서 얼굴이 연속으로 보이는 8초 구간 23개.
출처·라이선스는 `services/ai-core/data/eval/realtime_src/SOURCES.json`(저장소 미포함).

### 2.1 주입 시나리오 탐지율 (n=23 각)

| 시나리오 | 이상적 등간격 타이밍 | 타이밍 지터 σ=2ms | 주로 잡은 신호 |
|---|---|---|---|
| 정지 이미지 주입 | 1.00 | **1.00** | 동일 프레임 반복 |
| 1.5초 영상 루프 재생 | 1.00 | **1.00** | 루프 재생 |
| 가상카메라 장치 라벨 | 1.00 | **1.00** | 가상카메라 장치 |
| 정지 이미지 + 노이즈 | 1.00 | **0.00** | (타이밍만) — 회피 사례 |
| 영상 1회 재생 | 1.00 | **0.00** | (타이밍만) — 회피 사례 |

해석: 내용 기반 신호로는 '녹화 영상을 한 번 재생'과 '실제 카메라'를 구분할 수 없다. 이 공격은 타이밍·장치 신호와 **챌린지-응답**으로 막는다.

### 2.2 챌린지-응답

| 입력 | 통과율 (낮을수록 좋음) |
|---|---|
| 정지 이미지 | 0/23 |
| 녹화 영상 재생 | 0/23 |

### 2.3 뷰티필터 탐지 (세션 도중 필터를 켠 경우, 강도 0.6)

임계값(질감 비 ≤ 0.80)은 원천 영상 절반(tune)에서 정했고, 아래 수치는 **나머지 절반(held-out)** 결과다.

| 필터 | 탐지율 |
|---|---|
| Mesh Warp | 0.685 |
| Frequency Separation | 0.838 |
| Semantic Segmentation | 0.157 |
| GAN-lite | 0.102 |
| 무필터 오탐률 | 0.102 (22/216) |

한계: 세션 시작부터 필터가 켜져 있으면 기준선이 오염되어 탐지할 수 없다. 단일 프레임 절대값(얼굴/배경 질감비·피부 균일도)은 장면 의존성이 커서 판정에 쓰지 않는다.

### 2.4 지연

- 평가 하네스(필터 적용·FaceMesh·IAD 포함, 이 서버 CPU): p50 55.6ms · p95 94.7ms (n=3,560)
- WebRTC 종단 시험(필터 없음→Freq Sep, 5fps, 70프레임): p50 10.7ms · p95 41.0ms. 연결·데이터채널·경보(주입/필터/라이브니스)·챌린지 실패 판정 정상

## 3. 남은 조건 (판매 릴리스 편입 전)

1. **정상 카메라 오탐률(FPR) 미측정** — 실제 카메라 세션이 필요하다. 대시보드에서 평가 라벨 '정상 카메라'로 세션을 녹화·종료하면 `eval_iad` 가 자동 집계한다.
2. **실시간 프레임 분류 모델 미설치** — 다음 단계(공개 사전학습 탐지 모델 연결·실측)에서 `models/realtime/<id>.onnx` + 모델 카드로 추가한다.
3. 실제 가상카메라 드라이버(OBS·v4l2loopback) 경유 타이밍은 시뮬레이션과 다를 수 있다 — 실기기 공격 세션(평가 라벨 `attack:*`)으로 재측정 필요.

## 4. 재현

```bash
cd services/ai-core
PYTHONPATH=src ../../venv/bin/python -m realtime.prepare_eval_sources data/eval/realtime_src
PYTHONPATH=src ../../venv/bin/python -m realtime.eval_iad --videos data/eval/realtime_src/segments
# 결과: logs/realtime_eval/latest.json  (대시보드 실시간 모니터 하단 '오프라인 실측 리포트'에 표시)
PYTHONPATH=src ../../venv/bin/python -m pytest tests/test_realtime.py
```
