# 개별 탐지 패널 14종 — 구현과 실측 결과 (2026-12-13)

대시보드의 개별 탐지 화면 14개(`/ai/detection/*`)는 2026-11-26 하드닝 이후 "모델 미설치 — 판정 불가"만 반환했다.
이번 단계에서 **공개 사전학습 모델 + 공개 데이터 실측** 방침으로 14개를 모두 실제 분석 도구로 바꿨다.
점수의 의미는 모델 카드(`services/ai-core/model_cards/detection/*.json`)의 held-out 실측값으로만 말한다.

- 릴리스 범위: `detection_panels` 는 여전히 판매 릴리스 제외(`TRUTHLENS_ENABLE_EXPERIMENTAL=1` 에서만 열림).
- 종합 판정(VerdictV2)에는 연결하지 않았다. 패널은 독립 분석 도구다. 연결은 MC Fusion 단계에서 실측 후 결정한다.

## 1. 패널 종류

| 종류 | 패널 | 출력 |
|---|---|---|
| model | dm, vit-analysis, foundation-models, audio-ssl | 구성 모델별 p_fake, 앙상블 점수. 모델 카드가 허용할 때만 REAL/FAKE/UNCERTAIN |
| composite | three-class | 실제/얼굴 조작/완전 합성 확률 (판정 꺼짐) |
| signal | frequency-analysis, blending-analysis, temporal-analysis, lip-forensics, micro-expression, gaze-analysis, head-pose, audio-forensics, vocoder-id | 측정값·그래프만. 확률·판정 없음 |

## 2. 사용 모델 (HF 고정 리비전, 상용 가능 라이선스만)

| id | 저장소 | 라이선스 | 구조 | 패널 |
|---|---|---|---|---|
| aigen_swin_umm | umm-maybe/AI-image-detector | CC-BY-4.0 | Swin | dm, three-class |
| aigen_swinv2_hs | haywoodsloan/ai-image-detector-deploy | Apache-2.0 | SwinV2 | dm, three-class |
| univfd_clip_l14 | openai/clip-vit-large-patch14 + UnivFD 선형 헤드 | MIT | CLIP ViT-L/14 | foundation-models |
| deepfake_vit_v2 | prithivMLmods/Deep-Fake-Detector-v2-Model | Apache-2.0 | ViT-B/16 | vit-analysis, three-class |
| deepfake_vit_dima | dima806/deepfake_vs_real_image_detection | Apache-2.0 | ViT-B/16 | vit-analysis, three-class |
| audio_w2v2_melody | MelodyMachine/Deepfake-audio-detection-V2 | Apache-2.0 | wav2vec2-base | audio-ssl |
| audio_w2v2_mo | mo-thecreator/Deepfake-audio-detection | Apache-2.0 | wav2vec2-base | audio-ssl |
| audio_xlsr_gustking | Gustking/wav2vec2-large-xlsr-deepfake-audio-classification | Apache-2.0 | XLS-R | audio-ssl |
| audio_w2v2_gary | garystafford/wav2vec2-deepfake-voice-detector | Apache-2.0 | wav2vec2-base | audio-ssl (평가 데이터로 학습 → 앙상블 제외) |

비상업 라이선스 모델(예: Organika/sdxl-detector, CC-BY-NC)은 넣지 않았다.
설치: `PYTHONPATH=src python -m detectors.panels.models --download` (요청 처리 중에는 네트워크를 쓰지 않음, `local_files_only`).

## 3. 평가 방법

- 데이터 (`prepare_eval_data.py`, 저장소 미포함): DeepFakeFace(OpenRAIL; wiki 실제 / insight 얼굴 교체 / inpainting / text2img 각 150),
  DiffusionDB part-000001(CC0, 300), Wikimedia Commons Quality images(2020년 이전 촬영 JPEG 300, 파일별 라이선스 기록),
  garystafford/deepfake-audio-detection(CC-BY-4.0, 실제 150 / TTS 6종 150).
- 전처리: 모든 이미지를 짧은 변 512 → 중앙 크롭 → JPEG q90 으로 통일(포맷 차이로 맞히는 것 방지).
- 분할: 파일 이름 sha1 짝수 = tune(앙상블 구성·임계값 결정), 홀수 = heldout(보고). **아래 수치는 모두 heldout**.
- 임계값: tune 에서 FAKE 정밀도 ≥ 0.90 인 가장 낮은 값, REAL NPV ≥ 0.90 인 가장 높은 값. 사이는 UNCERTAIN.
- 판정 허용 기준(모두 충족): AUC ≥ 0.85, FAKE 정밀도 ≥ 0.85, 실제→FAKE 오탐률 ≤ 0.10, 판정 비율 ≥ 0.30.
- 재현: `PYTHONPATH=src python -m detectors.panels.evaluate data/eval/panels`

## 4. 결과 (heldout)

| 패널 | n | AUC | EER | 판정 비율 | 판정 정확도 | 실제→FAKE 오탐 | 판정 |
|---|---|---|---|---|---|---|---|
| dm (Swin 2종 평균) | 452 | **0.895** | 19.3% | 73.5% | 90.4% | **5.3%** | **허용** (FAKE ≥ 0.4257, REAL ≤ 0.1275) |
| foundation-models (UnivFD) | 452 | 0.757 | 29.2% | — | — | — | 꺼짐 (정밀도 0.90 임계값 없음) |
| vit-analysis (ViT 2종) | 177 | 0.544 | 47.5% | — | — | — | 꺼짐 (사실상 구분 못 함) |
| audio-ssl (mo + Gustking) | 151 | 0.890 | 23.5% | 74.8% | 89.4% | 15.7% | 꺼짐 (오탐률 기준 초과) |
| three-class | 308 | 3범주 정확도 0.529 · 합성 AUC 0.755 · 조작 AUC 0.590 | | | | | 꺼짐 |

세부:
- **dm**: 구성 모델별 AUC — haywoodsloan SwinV2 0.918, umm-maybe Swin 0.704. 부분집합별 FAKE 판정 비율 — DiffusionDB 87.4%,
  DFF text2img 54.2%, Commons 실제 사진 3.4%, DFF 실제 인물 9.1%. 인물 사진의 오탐이 풍경·사물 사진보다 높다.
- **audio-ssl**: 구성 모델 AUC — Gustking 0.895, mo-thecreator 0.839, MelodyMachine 0.441(앙상블 제외), garystafford 0.9998(학습 데이터와 동일 분포, 앙상블 제외).
- **vit-analysis**: 얼굴 검출 커버리지 76.9%. 공개 얼굴 딥페이크 ViT 는 SD 기반 얼굴 교체·인페인팅에 일반화하지 못했다.

## 5. 측정 전용 패널

판정하지 않는다. 카드에는 참고 정보만 있다.
- 이미지·음성 측정값의 실제/가짜 분리도(heldout AUC, 0.5 = 무관):
  - frequency: spectral_slope 0.359, high_freq_ratio 0.299, periodic_peaks 0.500
  - audio-forensics: digital_silence_ratio 0.809, bandwidth_cutoff_hz 0.750, f0_jitter 0.655, noise_floor_db 0.135(낮을수록 가짜 쪽)
  - vocoder-id: high_band_energy 0.506, spectral_ripple_peak 0.335, phase_coherence 0.351
  - blending: 네 측정값 모두 0.46~0.50 (분리 안 됨)
- 영상 측정 4종(temporal, micro-expression, gaze, head-pose): 실제 인물 영상(Commons) 23개 구간의 5/50/95 백분위를
  "실제 영상 기준 범위"로 제공. 화면은 범위 밖 측정값에 "범위 밖" 표시만 한다(판정 근거 아님). 가짜 영상 비교 데이터는 없다.
- lip-forensics: 평가 없음(음성 포함 비교 영상 미확보).
- vocoder-id: 보코더 종류 귀속은 하지 않는다(상용 가능한 공개 귀속 모델 없음).

## 6. 한계

- 생성 이미지는 Stable Diffusion 1.x 계열만 평가. SDXL·Flux·Midjourney·GPT 이미지, SNS 재압축 조건 미평가.
- 음성은 영어·TTS 6종만. 한국어 음성, 음성 변환(VC) 미평가.
- 얼굴 조작은 DeepFakeFace 한 종류. FaceForensics++/Celeb-DF/DFDC 미평가(라이선스 동의 필요).
- 영상 입력은 프레임 8장 평균 — 영상 단위 실측 아님.
- 표본이 작다(heldout 150~450). 신뢰구간은 아직 내지 않았다.

## 7. 구성 파일

- `services/ai-core/src/detectors/panels/` — media, models, signals, runner, evaluate, prepare_eval_data
- `services/ai-core/src/api/panel_routes.py` — `GET /ai/detection/panels`, `GET /ai/detection/{panel}`, `GET /ai/detection/{panel}/{id}`, `POST /ai/detection/{panel}/analyze`(ANALYST)
- `services/dashboard/src/components/DetectionPanel.tsx` — 14개 화면 공용
- 결과 저장 `logs/panel_results/`(최근 200건, 업로드 파일은 분석 후 삭제, 보존기간은 분석 이력과 같음)
