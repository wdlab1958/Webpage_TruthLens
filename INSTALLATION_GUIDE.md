# TruthLens DeepFake Detection - 설치 가이드

> ⚠️ **구판 (2026-11-26)** — 현행 기준 문서는 [`docs/INSTALL.md`](docs/INSTALL.md) 다 (사양, 필수 비밀값, 첫 관리자 생성, 백업·복구).
> 아래 내용 중 사양과 보안 설정은 `docs/INSTALL.md` 가 우선한다. 라이선스: WDLAB Commercial Software License — Copyright © 2026 WDLAB

## 시스템 요구사항

### 최소 요구사항
- **OS**: Ubuntu 20.04+ / macOS 12+ / Windows 10+
- **CPU**: 8코어 이상
- **RAM**: 16GB 이상
- **GPU**: NVIDIA GPU (CUDA 지원) 권장 (선택사항)
- **Storage**: 50GB 이상
- **Python**: 3.10 이상

### 권장 요구사항
- **CPU**: 16코어 이상
- **RAM**: 32GB 이상
- **GPU**: NVIDIA 12GB VRAM (개발·평가, Ollama) / 24GB+ VRAM (운영, vLLM) — `docs/INSTALL.md` §1
- **Storage**: 100GB SSD

---

## 설치 단계

### 1. 저장소 클론

```bash
git clone https://github.com/your-org/deepfake-detection.git
cd deepfake-detection
```

### 2. Python 가상환경 생성

```bash
# Python 3.10+ 확인
python3 --version

# 가상환경 생성
python3 -m venv venv

# 가상환경 활성화
# Linux/macOS:
source venv/bin/activate

# Windows:
venv\Scripts\activate
```

### 3. 의존성 패키지 설치

```bash
# pip 업그레이드
pip install --upgrade pip

# 필수 패키지 설치
pip install -r requirements.txt
```

**주의사항:**
- `mediapipe` 등 일부 패키지는 설치 시간이 오래 걸릴 수 있습니다
- CUDA가 있는 경우 PyTorch GPU 버전이 자동 설치됩니다
- M1/M2 Mac의 경우 일부 패키지 컴파일이 필요할 수 있습니다

### 4. Ollama 설치 및 모델 다운로드

#### Ollama 설치

**Linux:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**macOS:**
```bash
brew install ollama
```

**Windows:**
- https://ollama.com/download 에서 설치 파일 다운로드

#### Ollama 서비스 시작

```bash
# 백그라운드에서 Ollama 서버 시작
ollama serve &

# 또는 별도 터미널에서
ollama serve
```

#### 필수 모델 다운로드

```bash
# 한국어 LLM (XAI 설명 생성용)
ollama pull qwen2.5:72b-instruct-q4_K_M

# 경량 모델 (선택사항)
ollama pull llama3.2:3b-instruct-q8_0

# VLM (Vision-Language Model) - 선택사항
ollama pull llava-next:34b-q4_K_M
```

**참고:**
- `qwen2.5:72b`는 약 42GB 크기입니다
- 네트워크 속도에 따라 다운로드에 시간이 소요됩니다
- VLM 모델은 선택사항이며, 없으면 OpenCV fallback 사용

### 5. ffmpeg 설치 (비디오 처리용)

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

**Windows:**
- https://ffmpeg.org/download.html 에서 다운로드
- PATH에 추가

### 6. 디렉토리 구조 확인

```bash
# 필요한 디렉토리 생성
mkdir -p logs/audit
mkdir -p data/uploads
mkdir -p data/models
mkdir -p temp
```

### 7. ADAG 모듈 확인 (적대적 테스트용)

ADAG(Anti-Detection Adversarial Generator)는 탐지 시스템 검증을 위한 Red Team 프레임워크입니다.

```bash
# ADAG 모듈 확인
ls ADAG/
# 출력: adag_biological_signal_injector.py  adag_gan_fingerprint_disruptor.py

ls src/adag_*.py
# 출력: src/adag_manager.py  src/adag_temporal_manipulator.py  src/adag_text_humanizer.py

# ADAG 의존성 확인 (대부분 기본 requirements.txt에 포함)
python3 -c "import cv2, numpy, scipy, mediapipe; print('ADAG dependencies OK')"
```

**ADAG 추가 의존성:**
- `mediapipe>=0.10.18` - BiologicalSignalInjector의 Face Mesh (이미 requirements.txt에 포함)
- `scipy>=1.14.1` - FFT, 가우시안 필터링 (이미 requirements.txt에 포함)
- `opencv-python>=4.10.0` - 영상 처리 (이미 requirements.txt에 포함)
- `scikit-image>=0.24.0` - SSIM 계산 (BiologicalSignalInjector 평가용, 선택사항)

---

## 실행 방법

### 1. Gradio UI 실행

```bash
# Ollama 서버가 실행 중인지 확인
ollama list

# Gradio UI 시작
python src/ui_gradio.py
```

브라우저에서 http://localhost:7860 접속

### 2. FastAPI 서버 실행 (API 모드)

```bash
uvicorn src.api_server:app --host 0.0.0.0 --port 8000 --reload
```

API 문서: http://localhost:8000/docs

### 3. CLI 테스트

```python
# Python 인터프리터에서
from main import TruthLensDeepfakeDetector
import asyncio

detector = TruthLensDeepfakeDetector()
result = asyncio.run(detector.detect("path/to/video.mp4"))
print(result)
```

---

## 새로운 기능 사용법

### YouTube URL 분석

**Gradio UI:**
1. "단일 분석" 탭 선택
2. "🔗 URL 입력" 탭 클릭
3. YouTube URL 입력
4. "분석 시작" 버튼 클릭

**지원 플랫폼:**
- YouTube (youtube.com, youtu.be)
- Twitter/X (twitter.com, x.com)
- Facebook
- Instagram
- TikTok
- Vimeo
- 1000+ 기타 사이트

**배치 처리:**
1. "배치 처리" 탭 선택
2. "🔗 여러 URL" 탭 클릭
3. 각 줄에 하나씩 URL 입력
4. "배치 분석 시작" 클릭

### API를 통한 URL 분석

```python
import requests

# URL 분석 요청
response = requests.post(
    "http://localhost:8000/detect/url",
    json={
        "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "quality": "720p"
    }
)

result = response.json()
print(result["verdict"])
print(result["explanation"])
```

---

## 문제 해결

### Ollama 연결 실패

```bash
# Ollama 서비스 상태 확인
ps aux | grep ollama

# 재시작
killall ollama
ollama serve &
```

### GPU 메모리 부족

```python
# src/main.py에서 배치 사이즈 조정
BATCH_SIZE = 8  # 더 작은 값으로 변경
```

### yt-dlp 다운로드 실패

```bash
# yt-dlp 업데이트
pip install --upgrade yt-dlp

# 특정 품질 다운로드 실패 시 낮은 품질로 시도
# UI에서 자동으로 fallback 처리됨
```

### MediaPipe 설치 오류 (M1/M2 Mac)

```bash
# Rosetta 사용
arch -x86_64 pip install mediapipe
```

---

## 고급 설정

### 1. 환경 변수 설정

`.env` 파일 생성:

```bash
# Ollama 서버 주소
OLLAMA_HOST=http://localhost:11434

# 로그 레벨
LOG_LEVEL=INFO

# 다운로드 디렉토리
DOWNLOAD_DIR=/tmp/deepfake_downloads

# GPU 사용 여부
USE_GPU=true

# 동시 처리 수
MAX_CONCURRENT_TASKS=4
```

### 2. 모델 캐시 설정

```python
# src/main.py
CACHE_DIR = Path.home() / ".cache" / "deepfake_models"
```

### 3. 감사 로그 보관 기간

```python
# src/audit_logger.py
LOG_RETENTION_DAYS = 365  # 1년 보관
```

---

## 성능 최적화

### GPU 가속

```bash
# PyTorch CUDA 확인
python -c "import torch; print(torch.cuda.is_available())"

# GPU 메모리 확인
nvidia-smi
```

### 멀티프로세싱

```python
# 병렬 처리 워커 수 조정
WORKERS = 4  # CPU 코어 수에 맞게 조정
```

---

## 다음 단계

1. [사용자 가이드](USER_GUIDE.md) 참조
2. [API 문서](http://localhost:8000/docs) 확인
3. [기술 아키텍처](TECHNICAL_ARCHITECTURE.md) 이해

---

## 문의

- GitHub Issues: https://github.com/your-org/deepfake-detection/issues
- Email: support@truthlens.ai
- 문서: https://docs.truthlens.ai

---

**설치 완료!** 🎉

이제 Gradio UI를 실행하거나 API를 사용하여 딥페이크 탐지를 시작할 수 있습니다.
