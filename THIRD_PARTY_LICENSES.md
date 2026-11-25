# THIRD_PARTY_LICENSES — TruthLens 제3자 구성요소 라이선스 목록

| 항목 | 값 |
|---|---|
| 제품 라이선스 | **WDLAB Commercial Software License — Copyright © 2026 WDLAB** (`LICENSE`) |
| 작성일 | 2026-11-26 |
| 대상 | `requirements.txt`, `services/ai-core/requirements.txt`, `services/gateway/package.json`, `services/dashboard/package.json`, `packages/js-sdk/package.json`, 코드·설정이 참조하는 모델/가중치, 컨테이너 이미지·시스템 도구 |

## 0. 작성 방법과 한계 (반드시 읽을 것)

- **Python**: 저장소 `venv`(Python 3.12)에 설치된 배포판의 메타데이터(`License-Expression` → `License` → `Classifier: License ::`)를 `importlib.metadata`로 읽었다. venv에 설치되어 있지 않은 패키지는 추측하지 않고 **미확인(미설치)** 로 적었다. "ai-core import" 열은 `services/ai-core/src/**/*.py`의 `import`/`from` 문을 grep한 결과다(지연 import 포함, 실행 여부와는 별개).
- **JavaScript**: 각 서비스의 `node_modules/<pkg>/package.json`의 `license` 필드. `packages/js-sdk`는 `node_modules`가 없어 **미확인(미설치)**.
- **모델/가중치**: 로컬 파일·패키지 메타데이터로 확인되지 않은 라이선스는 출처를 **"업스트림 (로컬 미검증)"** 으로 표시했다. 이는 널리 알려진 업스트림 조건을 옮겨 적은 것이며, **출고 전에 해당 모델 카드/LICENSE 원문을 법무 검토로 재확인해야 한다.** 모델 카드 원문은 이 작업에서 네트워크로 조회하지 않았다.
- 전이(transitive) 의존성은 포함하지 않았다. 출고용 SBOM(`pip-licenses`, `license-checker` 등)은 고객 배포 이미지 기준으로 별도 생성해야 한다.
- 선언 범위(`>=`)와 실제 설치 버전이 다르며, 다수 패키지가 **requirements에는 있으나 venv에는 없다**(예: `torchvision`, `transformers`, `timm`, `insightface`, `reportlab`, `celery`). 고객 배포 이미지에서 설치되는 버전의 라이선스는 이미지 빌드 시점에 다시 확인해야 한다.
- 이 문서는 법률 자문이 아니다.

---

## 1. Python 직접 의존성

출처 열: `R` = 루트 `requirements.txt`, `A` = `services/ai-core/requirements.txt`.

| 패키지 | 출처 | 설치 버전 (venv) | 라이선스 (설치 메타데이터) | ai-core import |
|---|---|---|---|---|
| accelerate | A/R | 미설치 | 미확인(미설치) | 아니오 |
| aiofiles | A/R | 24.1.0 | Apache-2.0 / Apache Software License | 아니오 |
| aiohttp | A/R | 3.13.3 | Apache-2.0 AND MIT | 예 (1개 파일) |
| albumentations | A/R | 미설치 | 미확인(미설치) | 아니오 |
| alembic | A | 미설치 | 미확인(미설치) | 아니오 |
| asyncpg | A | 0.31.0 | Apache-2.0 | 아니오 |
| audioread | A/R | 3.1.0 | MIT | 아니오 |
| av | A/R | 미설치 | 미확인(미설치) | 아니오 |
| biosppy | A/R | 미설치 | 미확인(미설치) | 아니오 |
| c2pa-python | A/R | 0.28.0 | MIT OR Apache-2.0 | 예 (1개 파일) |
| captum | A | 미설치 | 미확인(미설치) | 아니오 |
| celery | A | 미설치 | 미확인(미설치) | 예 (2개 파일) |
| chromadb | A/R | 1.1.1 | Apache Software License | 예 (2개 파일) |
| crewai | A/R | 1.9.3 | 미확인(메타데이터 없음) | 예 (1개 파일) |
| crewai-tools | A/R | 1.9.3 | 미확인(메타데이터 없음) | 아니오 |
| dlib | A/R | 미설치 | 미확인(미설치) | 아니오 |
| dspy-ai | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| einops | A/R | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| fastapi | A/R | 0.128.0 | MIT | 예 (4개 파일) |
| flower | A | 미설치 | 미확인(미설치) | 아니오 |
| gradio | A/R | 6.3.0 | Apache-2.0 | 예 (2개 파일) |
| heartpy | A/R | 1.2.7 | GNU General Public License (GPL) | 아니오 |
| httpx | A/R | 0.28.1 | BSD-3-Clause / BSD License | 예 (6개 파일) |
| insightface | A/R | 미설치 | 미확인(미설치) | 아니오 |
| langchain | A/R | 1.2.6 | MIT | 예 (1개 파일) |
| langchain-community | A/R | 0.4.1 | MIT | 아니오 |
| langchain-ollama | A/R | 1.0.1 | MIT | 예 (1개 파일) |
| langgraph | A/R | 1.0.6 | MIT | 예 (2개 파일) |
| librosa | A/R | 0.11.0 | ISC / ISC License (ISCL) | 예 (8개 파일) |
| llama-cpp-python | R | 미설치 | 미확인(미설치) | 아니오 |
| llama-index | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| llama-index-embeddings-huggingface | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| llama-index-vector-stores-chroma | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| loguru | A/R | 0.7.3 | MIT License | 예 (101개 파일) |
| mediapipe | A/R | 0.10.18 | Apache 2.0 / Apache Software License | 예 (3개 파일) |
| minio | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| mlflow | A/R | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| neurokit2 | A/R | 0.2.12 | MIT license / MIT License | 아니오 |
| noisereduce | A/R | 미설치 | 미확인(미설치) | 아니오 |
| numpy | A/R | 1.26.4 | Copyright (c) 2005-2023, NumPy Developers. / BSD License | 예 (71개 파일) |
| ollama | A/R | 0.6.1 | MIT | 아니오 |
| onnx | A/R | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| onnxruntime | A/R | 1.24.1 | MIT License | 예 (2개 파일) |
| openai-whisper | A/R | 20250625 | MIT | 예 (1개 파일) |
| opencv-contrib-python | A/R | 4.10.0.84 | Apache 2.0 / Apache Software License | 예 (51개 파일) |
| opencv-python | A/R | 4.13.0.90 | Apache 2.0 / Apache Software License | 예 (51개 파일) |
| openpyxl | A | 3.1.5 | MIT / MIT License | 예 (2개 파일) |
| owlready2 | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| paddleocr | A/R | 3.4.0 | Apache License 2.0 | 예 (1개 파일) |
| paddlepaddle | A/R | 3.3.0 | Apache Software License | 아니오 |
| pandas | A/R | 2.3.3 | BSD 3-Clause License / BSD License | 예 (2개 파일) |
| pillow | A/R | 12.1.0 | MIT-CMU | 예 (7개 파일) |
| polars | A/R | 미설치 | 미확인(미설치) | 아니오 |
| psycopg2-binary | A | 미설치 | 미확인(미설치) | 아니오 |
| pyarrow | A/R | 23.0.1 | Apache-2.0 | 아니오 |
| pyautogen | A/R | 0.2.35 | MIT License | 예 (1개 파일) |
| pydantic | A/R | 2.11.10 | MIT | 예 (3개 파일) |
| pydantic-ai | A | 미설치 | 미확인(미설치) | 아니오 |
| pydantic-settings | A/R | 2.10.1 | MIT | 아니오 |
| pytesseract | A/R | 미설치 | 미확인(미설치) | 아니오 |
| pytest | A/R | 9.0.2 | MIT | 아니오 |
| pytest-asyncio | A/R | 미설치 | 미확인(미설치) | 아니오 |
| pytest-cov | A/R | 미설치 | 미확인(미설치) | 아니오 |
| python-dotenv | A/R | 1.1.1 | BSD-3-Clause / BSD License | 아니오 |
| python-multipart | A/R | 0.0.21 | Apache-2.0 | 아니오 |
| python-socketio | A | 미설치 | 미확인(미설치) | 아니오 |
| PyYAML | A/R | 6.0.2 | MIT / MIT License | 예 (13개 파일) |
| rdflib | A | 미설치 | 미확인(미설치) | 아니오 |
| redis | A | 8.0.0 | MIT | 예 (2개 파일) |
| reportlab | A | 미설치 | 미확인(미설치) | 예 (2개 파일) |
| resemblyzer | A/R | 0.1.4 | Apache Software License | 예 (1개 파일) |
| rich | A/R | 14.2.0 | MIT / MIT License | 아니오 |
| safetensors | A/R | 0.7.0 | Apache Software License | 아니오 |
| scikit-image | A/R | 미설치 | 미확인(미설치) | 예 (2개 파일) |
| scikit-learn | A/R | 1.8.0 | BSD-3-Clause | 예 (1개 파일) |
| scipy | A/R | 1.17.0 | Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Develope / BSD License | 예 (37개 파일) |
| shap | A | 미설치 | 미확인(미설치) | 예 (1개 파일) |
| soundfile | A/R | 0.13.1 | BSD 3-Clause License / BSD License | 예 (5개 파일) |
| speechbrain | A/R | 미설치 | 미확인(미설치) | 아니오 |
| sqlalchemy | A | 2.0.46 | MIT | 예 (4개 파일) |
| tenacity | A/R | 9.1.2 | Apache 2.0 / Apache Software License | 아니오 |
| timm | A/R | 미설치 | 미확인(미설치) | 예 (4개 파일) |
| torch | A/R | 2.10.0 | BSD-3-Clause | 예 (29개 파일) |
| torchaudio | A/R | 미설치 | 미확인(미설치) | 예 (3개 파일) |
| torchvision | A/R | 미설치 | 미확인(미설치) | 예 (5개 파일) |
| tqdm | A/R | 4.67.1 | MPL-2.0 AND MIT / MIT License; Mozilla Public License 2.0 (MPL 2.0) | 아니오 |
| transformers | A/R | 미설치 | 미확인(미설치) | 예 (4개 파일) |
| uvicorn | A/R | 0.40.0 | BSD-3-Clause | 예 (2개 파일) |
| weasyprint | A | 미설치 | 미확인(미설치) | 아니오 |
| websockets | A | 16.0 | BSD-3-Clause | 예 (1개 파일) |
| yt-dlp | A/R | 2026.2.4 | Unlicense | 예 (2개 파일) |

### 1.1 requirements에 선언되지 않았으나 코드가 import하거나 venv에 설치된 관련 패키지

| 패키지 | 설치 버전 | 라이선스 (설치 메타데이터) | 비고 |
|---|---|---|---|
| PyJWT | 2.11.0 | MIT | `core/auth.py:31` 에서 필수 import — **requirements 누락** |
| matplotlib | 3.10.8 | Python Software Foundation License (classifier) | `reporters/*.py` 선택 import — requirements 누락. DejaVu 폰트 동봉(`LICENSE_DEJAVU`) |
| wdlab-llmops | 0.1.0.dev0 | Apache-2.0 | `api/server.py:22` 등 선택 import (WDLAB 자체 SDK) |
| diffusers | 미설치 | 미확인(미설치) | `detectors/dire_detector.py:39`, `sedid_detector.py:41`, `diffusion_fake_detector.py:42` 선택 import — requirements 누락 |
| clip (openai/CLIP 패키지) | 미설치 | 미확인(미설치) | `detectors/visual/few_shot_learner.py:495` 선택 import — requirements 누락 |
| pydub | 0.25.1 | MIT | 설치만 되어 있고 ai-core에서 import 없음 |
| **PyMuPDF** | 1.26.7 | **"Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License"** | venv에 설치되어 있으나 requirements에 없고 ai-core에서 import 없음 → 제품 구성요소 아님. **배포 이미지에 포함되지 않도록 할 것** (§4) |
| ultralytics | 미설치 | — | requirements에 없음, import 없음, `YOLO` 문자열 참조 없음 → **미사용** |

`crewai` / `crewai-tools` 1.9.3: 설치 메타데이터에 License 필드·classifier·LICENSE 파일이 없어 **미확인** (업스트림 저장소 표기는 MIT — 로컬 미검증).

`packages/truthlens-sdk`(Python SDK): 의존성 `httpx>=0.25.0` (BSD-3-Clause, 위 표 참조).

---

## 2. JavaScript 직접 의존성

### services/gateway

| 패키지 | 구분 | 선언 버전 | 설치 버전 | 라이선스 (node_modules) |
|---|---|---|---|---|
| @nestjs/common | 런타임 | ^10.3.0 | 10.4.22 | MIT |
| @nestjs/core | 런타임 | ^10.3.0 | 10.4.22 | MIT |
| @nestjs/jwt | 런타임 | ^10.2.0 | 10.2.0 | MIT |
| @nestjs/passport | 런타임 | ^10.0.3 | 10.0.3 | MIT |
| @nestjs/platform-express | 런타임 | ^10.3.0 | 10.4.22 | MIT |
| @nestjs/platform-ws | 런타임 | ^11.1.16 | 11.1.17 | MIT |
| @nestjs/swagger | 런타임 | ^7.2.0 | 7.4.2 | MIT |
| @nestjs/throttler | 런타임 | ^5.1.0 | 5.2.0 | MIT |
| @nestjs/typeorm | 런타임 | ^10.0.1 | 10.0.2 | MIT |
| @nestjs/websockets | 런타임 | ^11.1.16 | 11.1.17 | MIT |
| bcrypt | 런타임 | ^5.1.1 | 5.1.1 | MIT |
| class-transformer | 런타임 | ^0.5.1 | 0.5.1 | MIT |
| class-validator | 런타임 | ^0.14.0 | 0.14.4 | MIT |
| helmet | 런타임 | ^7.1.0 | 7.2.0 | MIT |
| http-proxy-middleware | 런타임 | ^2.0.6 | 2.0.9 | MIT |
| nodemailer | 런타임 | ^6.9.8 | 6.10.1 | MIT-0 |
| passport | 런타임 | ^0.7.0 | 0.7.0 | MIT |
| passport-jwt | 런타임 | ^4.0.1 | 4.0.1 | MIT |
| pg | 런타임 | ^8.11.3 | 8.20.0 | MIT |
| reflect-metadata | 런타임 | ^0.2.1 | 0.2.2 | Apache-2.0 |
| rxjs | 런타임 | ^7.8.1 | 7.8.2 | Apache-2.0 |
| typeorm | 런타임 | ^0.3.19 | 0.3.28 | MIT |
| uuid | 런타임 | ^9.0.0 | 9.0.1 | MIT |
| ws | 런타임 | ^8.19.0 | 8.19.0 | MIT |
| @nestjs/cli | 개발 | ^10.3.0 | 10.4.9 | MIT |
| @nestjs/schematics | 개발 | ^10.1.0 | 10.2.3 | MIT |
| @nestjs/testing | 개발 | ^10.3.0 | 10.4.22 | MIT |
| @types/bcrypt | 개발 | ^5.0.2 | 5.0.2 | MIT |
| @types/express | 개발 | ^4.17.21 | 4.17.25 | MIT |
| @types/jest | 개발 | ^29.5.11 | 29.5.14 | MIT |
| @types/multer | 개발 | ^2.1.0 | 2.1.0 | MIT |
| @types/node | 개발 | ^20.10.8 | 20.19.37 | MIT |
| @types/node-fetch | 개발 | ^2.6.13 | 2.6.13 | MIT |
| @types/nodemailer | 개발 | ^6.4.14 | 6.4.23 | MIT |
| @types/passport-jwt | 개발 | ^4.0.1 | 4.0.1 | MIT |
| @types/uuid | 개발 | ^10.0.0 | 10.0.0 | MIT |
| @types/ws | 개발 | ^8.18.1 | 8.18.1 | MIT |
| jest | 개발 | ^29.7.0 | 29.7.0 | MIT |
| ts-jest | 개발 | ^29.1.1 | 29.4.6 | MIT |
| ts-loader | 개발 | ^9.5.1 | 9.5.4 | MIT |
| ts-node | 개발 | ^10.9.2 | 10.9.2 | MIT |
| typescript | 개발 | ^5.3.3 | 5.9.3 | Apache-2.0 |

### services/dashboard

| 패키지 | 구분 | 선언 버전 | 설치 버전 | 라이선스 (node_modules) |
|---|---|---|---|---|
| @tanstack/react-query | 런타임 | ^5.17.0 | 5.90.21 | MIT |
| axios | 런타임 | ^1.6.5 | 1.13.6 | MIT |
| clsx | 런타임 | ^2.1.0 | 2.1.1 | MIT |
| date-fns | 런타임 | ^3.3.0 | 3.6.0 | MIT |
| lucide-react | 런타임 | ^0.312.0 | 0.312.0 | ISC |
| react | 런타임 | ^18.3.1 | 18.3.1 | MIT |
| react-dom | 런타임 | ^18.3.1 | 18.3.1 | MIT |
| react-dropzone | 런타임 | ^14.2.3 | 14.4.1 | MIT |
| react-hot-toast | 런타임 | ^2.4.1 | 2.6.0 | MIT |
| react-router-dom | 런타임 | ^6.22.0 | 6.30.3 | MIT |
| recharts | 런타임 | ^2.12.0 | 2.15.4 | MIT |
| zustand | 런타임 | ^4.5.0 | 4.5.7 | MIT |
| @types/react | 개발 | ^18.3.1 | 18.3.28 | MIT |
| @types/react-dom | 개발 | ^18.3.0 | 18.3.7 | MIT |
| @vitejs/plugin-react | 개발 | ^4.2.1 | 4.7.0 | MIT |
| autoprefixer | 개발 | ^10.4.17 | 10.4.27 | MIT |
| postcss | 개발 | ^8.4.33 | 8.5.8 | MIT |
| tailwindcss | 개발 | ^3.4.1 | 3.4.19 | MIT |
| typescript | 개발 | ^5.3.3 | 5.9.3 | Apache-2.0 |
| vite | 개발 | ^5.0.12 | 5.4.21 | MIT |

### packages/js-sdk

| 패키지 | 구분 | 선언 버전 | 설치 버전 | 라이선스 (node_modules) |
|---|---|---|---|---|
| axios | 런타임 | ^1.6.5 | 미설치 | 미확인(미설치) |
| @types/node | 개발 | ^20.11.0 | 미설치 | 미확인(미설치) |
| typescript | 개발 | ^5.3.3 | 미설치 | 미확인(미설치) |

`packages/js-sdk/package.json`의 자체 `license` 필드가 현재 `"MIT"` 로 적혀 있다 — 제3자 라이선스가 아니라 **자사 SDK의 표기**이며 제품 라이선스(WDLAB Commercial)와 불일치한다(C1에서 정정 대상).

---

## 3. 모델·가중치 (동봉 / 런타임 다운로드 / 외부 서빙)

"로컬 존재"는 디렉터리·파일명 존재 여부만 확인했다(내용 미열람).

### 3.1 저장소에 동봉(git 추적)된 가중치

| 파일 | 참조 위치 | 출처 | 라이선스 | 검증 |
|---|---|---|---|---|
| `services/ai-core/src/models/face_landmarker.task` (3.7 MB) | `core/mediapipe_compat.py:32-33`, `detectors/beauty_filters.py:28-32` (없으면 `storage.googleapis.com/mediapipe-models/...` 에서 다운로드; `~/.mediapipe/face_landmarker.task` 도 존재) | Google MediaPipe FaceLandmarker (float16) | Apache-2.0 | 업스트림 (로컬 미검증 — 파일에 라이선스 동봉 없음) |
| `services/ai-core/src/models/weights/dncnn_color_blind.pth` (2.7 MB) | `detectors/fingerprinter/noise_extractor.py:33`, `models/network_dncnn.py:7-13` | cszn/KAIR DnCNN (Zhang et al., 2017) | MIT (KAIR 저장소) | 업스트림 (로컬 미검증). **가중치 재배포 조건·학습 데이터 조건은 미확인** |

코드가 경로만 참조하고 **파일이 존재하지 않는** 체크포인트(자체 학습 필요, 제3자 라이선스 해당 없음): `models/head_pose_cnn.pt`(`head_pose_dynamics.py:141`), `models/micro_expression_au.pt`(`micro_expression_analyzer.py:169`), `models/three_class_classifier.pt`(`three_class_classifier.py:1073`), `weights/dncnn_noiseprint.pth`·`weights/sils_vae.pth`(`fingerprinter/model_fingerprinter.py:34,39`), `models/pytorch/biological.pth`(`scripts/export_onnx.py:256`).

### 3.2 라이브러리가 런타임에 내려받는 사전학습 가중치

| 모델 | 참조 위치 | 로컬 존재 | 라이선스 | 검증 | 상업 이용 |
|---|---|---|---|---|---|
| OpenAI Whisper `base` | `detectors/temporal/cross_modal_verifier.py:44,58` | 예 (`~/.cache/whisper/{tiny,base,small}.pt`) | MIT (코드·가중치) | 패키지 메타데이터 MIT 확인(openai-whisper 20250625); 가중치는 업스트림 (로컬 미검증) | 허용 |
| PaddleOCR PP-OCR 검출/인식/각도 모델 | `detectors/text/ocr_analyzer.py:18,76` | 아니오 (`~/.paddleocr`, `~/.paddlex/official_models` 없음 → 최초 실행 시 다운로드) | Apache-2.0 | 패키지 메타데이터(paddleocr 3.4.0) 확인; 모델은 업스트림 (로컬 미검증) | 허용 |
| Resemblyzer VoiceEncoder (패키지 동봉 `pretrained.pt`) | `detectors/audio/av_sync_analyzer.py:31` | 패키지 동봉 | Apache Software License | 패키지 메타데이터 확인 | 허용 |
| `openai/clip-vit-base-patch32` | `detectors/visual/few_shot_learner.py:838-839` (+ `clip.load` :496) | 예 (`~/.cache/huggingface/hub/models--openai--clip-vit-base-patch32`) | MIT (openai/CLIP) | 업스트림 (로컬 미검증) | 허용. 단 `transformers` 미설치 → 현재 venv에서 로드 불가 |
| `facebook/wav2vec2-base-960h` | `detectors/audio_ssl_detector.py:244-253` | 아니오 | Apache-2.0 | 업스트림 (로컬 미검증) | 허용 |
| `facebook/hubert-base-ls960` | `detectors/audio_ssl_detector.py:313-322` | 아니오 | Apache-2.0 | 업스트림 (로컬 미검증) | 허용 |
| `microsoft/wavlm-base-plus` | `detectors/audio_ssl_detector.py:390-399` | 아니오 | **미확인** | — | **미확인 — 모델 카드 확인 필요** |
| `google/ddpm-cifar10-32` | `detectors/sedid_detector.py:120-127` | 아니오 | Apache-2.0 | 업스트림 (로컬 미검증) | 허용 |
| `runwayml/stable-diffusion-v1-5` (VAE·스케줄러) | `detectors/dire_detector.py:68,340,380,404`, `detectors/diffusion_fake_detector.py:102-114` | 아니오 | CreativeML OpenRAIL-M | 업스트림 (로컬 미검증) | 사용제한(use-restriction) 조건부 허용 — §4 |
| `stabilityai/stable-diffusion-xl-base-1.0` | `detectors/dire_detector.py:69,346` | 아니오 | CreativeML Open RAIL++-M | 업스트림 (로컬 미검증) | 조건부 허용 — §4 |
| `stabilityai/stable-diffusion-3-medium`, `stabilityai/sdxl-turbo` | `detectors/dire_detector.py:70,82,352` | 아니오 | Stability AI Community / Non-Commercial 계열 | 업스트림 (로컬 미검증) | **제한 — §4** |
| timm `xception` (`pretrained=True`) | `detectors/visual/ensemble_models.py:155` | 아니오 (`~/.cache/torch/hub/checkpoints` 없음) | **미확인** | — | **미확인** (ImageNet 사전학습 가중치 출처별 상이) |
| timm 기타 `pretrained=True` (`model_name` 가변) | `detectors/visual/ensemble_models.py:260` | 아니오 | **미확인** | — | 미확인 |
| timm `swinv2_tiny_window8_256` | `detectors/vit_detector.py:546-547` | 아니오 | MIT (Microsoft Swin) | 업스트림 (로컬 미검증) | 허용(추정, 확인 필요) |
| timm `vit_small_patch14_dinov2.lvd142m` | `detectors/visual/few_shot_learner.py:961-962` | 아니오 | Apache-2.0 (DINOv2) | 업스트림 (로컬 미검증) | 허용(확인 필요) |
| timm `vit_large_patch16_224` | `detectors/tgd_enhanced_detector.py:557-572` (`:559` 는 `pretrained=False`) | 아니오 | Apache-2.0 (Google ViT) | 업스트림 (로컬 미검증) | 허용(확인 필요) |
| insightface 모델 팩 (`buffalo_l`, `antelopev2` 등) | **코드 참조 없음** (`FaceAnalysis`/`buffalo_` grep 0건) | 아니오 (`~/.insightface` 없음) | 비상업·연구 전용 | 업스트림 (로컬 미검증) | **금지(별도 상용 라이선스 필요) — 현재 미사용, §4** |
| Ultralytics YOLO 가중치 | **코드 참조 없음** | 아니오 | AGPL-3.0 | 업스트림 (로컬 미검증) | 현재 미사용 — §4 |

`timm`, `torchvision`, `torchaudio`, `transformers`, `diffusers`는 **현재 venv에 설치되어 있지 않다.** 따라서 위 HF/timm 모델을 쓰는 검출기는 이 환경에서 로드되지 않으며, 배포 이미지에서 설치될 경우에만 해당 라이선스가 적용된다.

### 3.3 Ollama / vLLM 으로 서빙하는 LLM·VLM (제품에 동봉되지 않음 — 고객/운영 환경에서 pull)

| 모델 태그 | 참조 위치 | 로컬 Ollama 존재 | 라이선스 | 검증 | 상업 이용 |
|---|---|---|---|---|---|
| `gemma3:latest`, `gemma3:4b` (현재 ai-core 기본 LLM·VLM) | `services/ai-core/config/ollama_models.yaml` llm.primary/fast, vlm.* | 예 (`gemma3`) | Gemma Terms of Use | 업스트림 (로컬 미검증) | 허용(금지 사용 정책·고지 의무 준수 조건) — 법무 확인 |
| `qwen2.5:7b` / `:14b` / `:32b` | 같은 파일 llm.korean·model_profiles, `config/ollama_models.yaml:9,13`, `config/agents_config.yaml:96,164`, `core/model_registry.py` | 예 (`qwen2.5`) | Apache-2.0 (7B/14B/32B) | 업스트림 (로컬 미검증) | 허용. **주의: Qwen2.5 3B·72B는 별도 비-Apache 라이선스** |
| `llama3.2:3b`, `llama3.3:70b` | `ollama_models.yaml` model_profiles·servers, `core/ollama_client.py` 기본값, `core/model_registry.py` | 예 (`llama3.2`) | Llama 3.2 / 3.3 Community License + Acceptable Use Policy | 업스트림 (로컬 미검증) | 조건부 허용 (고지·명칭·AUP 조건) — §4 |
| `llama3.2-vision:latest` | `config/ollama_models.yaml:31,35,42`, `core/model_registry.py` | 예 | Llama 3.2 Community License + AUP | 업스트림 (로컬 미검증) | 조건부 허용. **AUP에 멀티모달 모델의 EU 거주자·EU 법인 대상 권리 제한 조항이 있는 것으로 알려짐 — 원문 확인 필요** (§4) |
| `minicpm-v:8b` (코드 내 VLM 기본값) | `core/ollama_client.py:82-90`, `core/model_registry.py:27`, `api/ui_gradio.py` | 예 (`minicpm-v`) | **미확인** (OpenBMB 자체 모델 라이선스) | — | **미확인 — §4** |
| `llava:7b` / `:13b` | `core/model_registry.py:30-31`, `agents/a2a_orchestrator.py:355` | 예 (`llava`) | **미확인** (기반 LLM 라이선스 승계) | — | **미확인 — §4** |
| `phi4-mini:latest` | `config/ollama_models.yaml:17` | 예 | MIT | 업스트림 (로컬 미검증) | 허용 |
| `mistral:latest` / `mistral:7b` | `config/ollama_models.yaml:25`, `core/model_registry.py` | 예 | Apache-2.0 | 업스트림 (로컬 미검증) | 허용 |
| `codellama:latest` | `config/ollama_models.yaml:21` | 예 | Llama 2 Community License | 업스트림 (로컬 미검증) | 조건부 허용 |
| `deepseek-r1:8b/14b/32b` | `core/model_registry.py:21-23` | 예 | MIT | 업스트림 (로컬 미검증) | 허용 |
| `nomic-embed-text` | `ollama_models.yaml` embedding.text | 예 | Apache-2.0 | 업스트림 (로컬 미검증) | 허용 |
| `exaone3.5` | **설정·코드 경로에서 사용하지 않음** (`api/server.py:257` 주석에서 "텍스트 전용 모델 예시"로만 언급). 로컬 Ollama에는 존재 | 예 | EXAONE AI Model License Agreement 1.1 - NC | 업스트림 (로컬 미검증) | **금지(비상업)** — 고객 구성에 넣지 말 것, §4 |

로컬 Ollama에 있으나 TruthLens 설정이 참조하지 않는 모델: `bge-m3`, `gemma2`, `llama2`, `qwen3` (타 프로젝트용으로 보임 — 범위 외).

### 3.4 컨테이너 이미지·시스템 도구·폰트

| 구성요소 | 참조 위치 | 라이선스 | 검증 | 비고 |
|---|---|---|---|---|
| FFmpeg / ffprobe (시스템 `/usr/bin`, 6.1.1-3ubuntu5) | `agents/langgraph_orchestrator.py:306`, `core/media_validator.py:152`, `core/media_downloader.py:116`, `api/server.py:6339` (subprocess) | **GPL** (로컬 빌드 구성에 `--enable-gpl` 확인) | 로컬 `ffmpeg -version` | 별도 프로세스 호출. §4 |
| `postgres:16-alpine` | `infra/docker-compose.yml:188` | PostgreSQL License | 업스트림 (로컬 미검증) | 허용 |
| `redis:7-alpine` | `infra/docker-compose.yml:210` | **버전에 따라 상이** (7.2 이하 BSD-3-Clause, 7.4+ RSALv2/SSPLv1) | 업스트림 (로컬 미검증) | 태그가 유동적 → §4 |
| `minio/minio:latest` | `infra/docker-compose.yml:228` | **AGPL-3.0** (서버) | 업스트림 (로컬 미검증) | §4. Python 클라이언트 `minio`는 미설치·미확인 |
| `ollama/ollama:latest` | `docker-compose.yml:6,56`, `infra/docker-compose.yml:250` | MIT | 업스트림 (로컬 미검증) | 허용 |
| `python:3.12-slim`, `node:20-alpine`, `nginx:alpine` | `services/*/Dockerfile` | PSF / MIT / BSD-2-Clause (+ 배포판 패키지 각 라이선스) | 업스트림 (로컬 미검증) | 베이스 이미지 내 OS 패키지는 미확인 |
| NanumGothic 폰트 (시스템 `/usr/share/fonts/truetype/nanum`) | `reporters/forensic_report_tgd.py:31-32`, `xai_visualizer.py:49` | SIL OFL 1.1 | 업스트림 (로컬 미검증) | PDF 임베드 허용(OFL) — 확인 필요 |

---

## 4. ⚠️ 상업적 이용 제한·카피레프트 구성요소

> **2026-11-26 조치 반영 (이 문서 작성 직후 같은 날 수행)**
> - `insightface>=0.7.3`, `heartpy>=1.2.7` 를 `requirements.txt`, `services/ai-core/requirements.txt` 두 곳에서 **삭제**했다
>   (코드 import 0건 — 아래 표의 "선언만" 상태는 삭제 전 기준이다).
> - 코드가 import 하지만 선언되지 않았던 `PyJWT`(설치 2.11.0, 메타데이터 라이선스 MIT)를 두 requirements 에 추가했다.
> - `dlib`, `psycopg2-binary` 등 나머지 "선언만" 항목과 MiniCPM-V 폴백 기본값(`core/ollama_client.py`)은 **변경하지 않았다** — 잔여 과제.

상태 범례: **사용** = 릴리스 코드 경로에서 실제 import/호출 · **선언만** = requirements에만 있고 코드에서 미사용 · **미사용** = 선언·import 모두 없음.

### 4.1 지정 점검 대상 5종

| 구성요소 | requirements | venv 설치 | ai-core import | 라이선스 | 상업 이용 | 조치 |
|---|---|---|---|---|---|---|
| **insightface** (코드) + 모델 팩 | 예 (R, A: `insightface>=0.7.3`) | **아니오** | **아니오** (0건) | 코드 MIT / **사전학습 모델 팩은 비상업·연구 전용** (업스트림, 로컬 미검증) | 모델 팩 **금지** (InsightFace 상용 라이선스 별도 구매 필요) | **선언만.** 두 requirements에서 삭제 권장(설치되면 모델 자동 다운로드 위험). 얼굴 기능이 필요하면 대체: 이미 사용 중인 **MediaPipe FaceLandmarker(Apache-2.0)**, 또는 후보 OpenCV Zoo **YuNet(검출)·SFace(인식)** — 후보이며 각 모델 라이선스는 채택 전 확인 필요 |
| **mediapipe** 0.10.18 + `face_landmarker.task` | 예 | 예 | 예 (`core/mediapipe_compat.py`, `detectors/beauty_filters.py`, `agents/graph_of_thought.py`) | Apache 2.0 (메타데이터 확인) / 모델 Apache-2.0 (업스트림, 로컬 미검증) | **허용** | NOTICE 고지 유지. 동봉 `.task` 파일의 출처·라이선스를 배포물에 명기 |
| **paddleocr** 3.4.0 / paddlepaddle 3.3.0 | 예 | 예 | 예 (`detectors/text/ocr_analyzer.py:18`) | Apache License 2.0 / Apache Software License (메타데이터 확인) | **허용** | PP-OCR 모델은 최초 실행 시 다운로드(폐쇄망 설치 시 사전 반입 필요). 참고: 코드가 `use_gpu`/`show_log` 등 2.x 인자를 사용 — 설치된 3.x와의 호환은 라이선스 범위 밖이나 확인 필요 |
| **openai-whisper** 20250625 | 예 | 예 | 예 (`detectors/temporal/cross_modal_verifier.py:17`) | MIT (메타데이터 확인) | **허용** | 조치 없음 |
| **ultralytics** (YOLO) | **아니오** | **아니오** | **아니오** | AGPL-3.0 (업스트림, 로컬 미검증) | 네트워크 서비스 제공 시 소스 공개 의무 / Enterprise 라이선스 필요 | **미사용.** 향후 객체 검출이 필요하면 후보: YOLOX(Apache-2.0), RT-DETR의 Apache-2.0 구현(예: PaddleDetection/transformers) — 후보, 채택 전 확인 |

### 4.2 그 밖의 제한·카피레프트·맞춤 조건 구성요소

| 구성요소 | 조건 | 릴리스 경로 사용 여부 | 상업 이용 상태 | 대체 후보 / 조치 |
|---|---|---|---|---|
| **heartpy** 1.2.7 | 설치 메타데이터 classifier **"GNU General Public License (GPL)"** (업스트림 저장소 표기와 다를 수 있음 — 메타데이터 기준으로 기재) | **선언만** (ai-core import 0건) | 카피레프트 — 결합 배포 시 위험 | requirements에서 삭제(미사용). rPPG는 이미 scipy(BSD) 기반 자체 구현 사용. 필요 시 neurokit2(MIT) |
| **PyMuPDF** 1.26.7 | AGPL-3.0 또는 Artifex 상용 (메타데이터 확인) | **미사용** (requirements·import 없음, venv에만 존재) | 카피레프트 | 배포 이미지에 포함 금지. PDF 처리가 필요하면 pypdf(BSD) / pdfplumber(MIT) 후보 |
| **FFmpeg (GPL 빌드)** | 로컬 빌드 `--enable-gpl` (확인) | **사용** (subprocess로 오디오 추출·프로브, yt-dlp 후처리) | 별도 프로세스 호출은 통상 결합저작물로 보지 않으나, **제품 이미지에 바이너리를 동봉·재배포하면 GPL 고지·소스 제공 의무** 발생 | LGPL 구성 빌드(`--enable-gpl`/`--enable-nonfree` 없이)로 교체하거나 고객이 직접 설치하도록 설치 가이드에 명시. 특허 코덱(H.264/AAC) 라이선스는 별도 검토 |
| **MinIO 서버** (`minio/minio`) | AGPL-3.0 (업스트림, 로컬 미검증) | 선택 사용 (미기동 시 로컬 디스크 폴백) | 수정 없이 별도 서비스로 운용 시 통상 허용이나 **번들 재배포·수정 시 AGPL 의무**; 상용 라이선스 정책 변동 이력 있음 | S3 호환 API이므로 고객 보유 S3/Ceph RGW/SeaweedFS(Apache-2.0, 후보)로 대체 가능. 번들 여부 법무 결정 필요 |
| **Redis** (`redis:7-alpine`) | 7.4+는 RSALv2/SSPLv1 (업스트림, 로컬 미검증); 태그가 유동적 | 선택 사용 (미연결 시 인메모리 폴백) | 고객사 내부 사용은 통상 허용, **관리형 서비스 형태 제공 시 제한** | 이미지 태그를 고정하거나 Valkey(BSD-3-Clause, 후보)로 교체. Python 클라이언트 `redis` 8.0.0은 MIT(메타데이터 확인) |
| **EXAONE 3.5** (`exaone3.5`) | EXAONE AI Model License 1.1 - **NC** (업스트림, 로컬 미검증) | **미사용** (설정에 없음; 로컬 Ollama에만 존재) | **금지(비상업)** | 고객 구성·문서·데모에서 사용 금지. 한국어 LLM은 현행 `qwen2.5:7b`(Apache-2.0) 유지 |
| **Llama 3.2 / 3.3 / 3.2-Vision, CodeLlama** | Meta Llama Community License + AUP (맞춤 라이선스: 고지·"Built with Llama" 표기·AUP 준수; Vision은 EU 관련 제한 조항 가능) | **사용 가능 경로** (`config/ollama_models.yaml` VLM 슬롯 = `llama3.2-vision`, 프로파일 = `llama3.2:3b`) — ai-core 자체 설정 기본은 gemma3 | 조건부 허용 | 원문 검토 후 고지 문구 반영. EU 고객 납품 시 VLM은 gemma3 또는 Apache-2.0 계열(Qwen2.5-VL 일부 크기 — 크기별 라이선스 확인 필요, 후보)로 구성 |
| **Gemma 3** | Gemma Terms of Use (맞춤 조건, 금지 사용 정책) | **사용** (ai-core 기본 LLM·VLM) | 조건부 허용 | 약관 원문 검토·고지. 제품에 가중치를 동봉하지 않고 고객이 pull 하는 구조 유지 |
| **MiniCPM-V**, **LLaVA 1.5** | 라이선스 **미확인** (자체/승계 라이선스) | 코드 기본값·레지스트리에 존재 (`core/ollama_client.py:82-90` 폴백 기본값) | **미확인 → 확인 전 판매 구성에서 제외** | 폴백 기본값을 라이선스가 확인된 모델(gemma3 / qwen 계열)로 변경 권장 |
| **Stable Diffusion v1.5 / SDXL** (DIRE·DiffusionFake 재구성용 VAE) | CreativeML OpenRAIL-M / OpenRAIL++-M (사용 제한 조항 승계 의무) | 코드 존재, 현재 venv에서는 `diffusers` 미설치로 **비활성**; module_registry상 판정 경로 미연결(wired=False) | 조건부 허용 | 활성화 시 라이선스 사본·사용 제한 고지 동봉 |
| **SD3 Medium / SDXL-Turbo** | Stability AI Community / Non-Commercial 계열 (매출 기준·비상업 조건) (업스트림, 로컬 미검증) | `dire_detector.py` 모델 목록에만 존재, 비활성 | **제한** | 목록에서 제거하거나 Stability 상용 라이선스 확보. SD v1.5/SDXL-base만 사용 |
| **yt-dlp** 2026.2.4 | Unlicense (메타데이터 확인) — 라이선스 제한 없음 | **사용** (`core/media_downloader.py:13`, `api/server.py:2303`) | 라이선스상 허용. 단 **YouTube 등 대상 사이트 이용약관·저작권법 위반 소지** | URL 분석 기능을 기본 비활성 또는 고객 책임 고지(약관 동의) 후 활성. 허용 도메인 화이트리스트 |
| **tqdm** 4.67.1 | MPL-2.0 AND MIT (메타데이터 확인) | 간접 사용 | 허용 (약한 카피레프트: 수정한 MPL 파일만 공개 의무) | 수정 없이 사용 — 조치 없음 |
| **dlib** | 미설치·미확인 (업스트림 Boost Software License). 주의: 통상 함께 쓰는 68-landmark 모델(`shape_predictor_68_face_landmarks.dat`)은 학습 데이터(iBUG 300-W) 때문에 상업 이용 제한으로 알려짐 | **선언만** (import 0건, 모델 파일 없음) | 코드 허용 / 랜드마크 모델 제한 | requirements에서 삭제 (MediaPipe로 대체 완료) |
| **psycopg2-binary** | 미설치·미확인 (업스트림 LGPL-3.0 + 예외) | 선언만 (import 0건; DB는 asyncpg 사용) | 동적 사용은 통상 허용 | 삭제 가능 |
| **weasyprint**, **flower**, **rdflib**, **owlready2**(LGPL-3.0 업스트림), **speechbrain**, **albumentations**, **biosppy**, **noisereduce**, **polars**, **llama-cpp-python**, **captum**, **alembic**, **python-socketio**, **pydantic-ai**, **pytesseract**, **accelerate**, **av** | 모두 **미설치 → 미확인** | owlready2만 import 1건(`core/ontology_validator.py` 계열, 선택), 나머지 import 0건 | 미확인 | 미사용 선언은 requirements에서 정리. `owlready2`는 LGPL(업스트림, 로컬 미검증) — 사용 유지 시 확인 필요. `av`(PyAV)는 FFmpeg 라이브러리를 휠에 동봉하므로 설치 시 LGPL/GPL 확인 필요 |

### 4.3 요약 판단

1. **지금 릴리스 경로에서 실제로 도는 것 중 상업 이용이 금지된 구성요소는 확인되지 않았다.** insightface 모델 팩·ultralytics·EXAONE·PyMuPDF는 모두 코드에서 사용하지 않는다(insightface·heartpy·dlib는 requirements 선언만 남아 있음 → 삭제 필요).
2. **조건부(맞춤 약관) 구성요소가 판정 경로의 핵심에 있다**: Gemma 3(기본 LLM/VLM), Llama 3.2(-Vision). 가중치를 제품에 동봉하지 않더라도 설치 가이드가 이를 기본 구성으로 안내하므로 약관 검토·고지가 필요하다.
3. **재배포 형태에 따라 의무가 생기는 것**: GPL 빌드 FFmpeg, AGPL MinIO, Redis 7.4+ — 제품 이미지/번들에 포함할지 여부를 결정해야 한다(법무 결정 사항).
4. **미확인 항목**(아래 §5)이 해소되기 전에는 "제3자 라이선스 검토 완료"를 주장할 수 없다.

---

## 5. 미확인 목록 (출고 전 해소 필요)

- venv 미설치로 메타데이터를 읽지 못한 Python 패키지: accelerate, albumentations, alembic, av, biosppy, captum, celery, dlib, dspy-ai, einops, flower, insightface, llama-cpp-python, llama-index(및 2개 플러그인), minio, mlflow, noisereduce, onnx, owlready2, polars, psycopg2-binary, pydantic-ai, pytesseract, pytest-asyncio, pytest-cov, python-socketio, rdflib, reportlab, scikit-image, shap, speechbrain, timm, torchaudio, torchvision, transformers, weasyprint, diffusers, clip.
- 메타데이터에 라이선스 정보가 없는 설치 패키지: crewai, crewai-tools.
- `packages/js-sdk` 의존성(axios, typescript, @types/node) — `node_modules` 없음.
- 모델: `microsoft/wavlm-base-plus`, timm `xception` 및 가변 `model_name` 사전학습 가중치, MiniCPM-V, LLaVA 1.5, `dncnn_color_blind.pth`의 가중치 재배포 조건, PP-OCR 모델 파일(미다운로드).
- §3·§4에서 "업스트림 (로컬 미검증)"으로 표시한 모든 항목의 라이선스 원문.
- 전이 의존성 전체, 컨테이너 베이스 이미지 내 OS 패키지.
