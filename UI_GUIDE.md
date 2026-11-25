# TruthLens DeepFake Detection UI 사용 가이드

## 구현 완료 사항

다음 파일들이 성공적으로 구현되었습니다:

1. **src/ui_utils.py** - UI 유틸리티 함수
   - 결과 포맷팅
   - HTML 생성
   - DataFrame 변환
   - 시스템 정보

2. **src/ui_gradio.py** - 메인 Gradio UI
   - 단일 파일 분석 인터페이스
   - 배치 처리 인터페이스
   - About 페이지
   - 실시간 진행 상태

3. **static/custom.css** - 커스텀 스타일
   - 전문적인 UI 디자인
   - 반응형 레이아웃
   - 다크모드 지원

4. **src/main.py (개선)** - 백엔드 통합
   - 파일 검증
   - 에러 핸들링 강화
   - 사용자 친화적 오류 메시지

## 실행 방법

### 1. 의존성 설치 확인

```bash
# requirements.txt에 명시된 패키지들이 설치되어 있는지 확인
pip install -r requirements.txt

# 주요 패키지:
# - gradio>=5.9.1
# - langgraph>=0.2.50
# - opencv-python>=4.10.0
# - librosa>=0.10.2
# 등...
```

### 2. UI 실행

```bash
# 프로젝트 루트 디렉토리에서
cd /home/wdlab/ai_project/deepfake_detection

# UI 실행
python3 src/ui_gradio.py
```

### 3. 브라우저 접속

UI가 시작되면 자동으로 브라우저가 열리거나, 다음 주소로 접속합니다:

```
http://localhost:7860
```

### 4. 외부 접속 (선택사항)

외부에서 접속하려면 ui_gradio.py의 launch 설정을 수정:

```python
demo.launch(
    server_name="0.0.0.0",  # 모든 인터페이스에서 접속 허용
    server_port=7860,
    share=True  # Gradio 공유 링크 생성
)
```

## UI 기능 사용법

### 📁 단일 분석 탭

1. **파일 업로드**
   - "파일 업로드" 버튼 클릭 또는 드래그 앤 드롭
   - 지원 형식: MP4, AVI, MOV, JPG, PNG, MP3, WAV 등

2. **분석 시작**
   - "분석 시작" 버튼 클릭
   - 진행 상태가 실시간으로 표시됩니다

3. **결과 확인**
   - **판정 결과**: REAL/FAKE/UNCERTAIN
   - **신뢰도**: 0-100% 점수
   - **분석 점수**: 시각적, 오디오, 생체신호 각 모듈별 점수
   - **증거 체인**: 발견된 이상 징후 목록
   - **상세 분석**: 각 메트릭의 구체적인 값
   - **원본 데이터**: JSON 형식의 전체 결과

### 📊 배치 처리 탭

1. **여러 파일 선택**
   - "여러 파일 선택" 버튼으로 다중 선택
   - 한 번에 여러 파일 업로드 가능

2. **배치 분석 시작**
   - "배치 분석 시작" 버튼 클릭
   - 진행 상황: X/Y 완료 형태로 표시

3. **결과 확인**
   - 테이블 형식으로 모든 파일의 결과 표시
   - 각 파일별 판정, 신뢰도, 처리시간 확인

4. **결과 다운로드**
   - CSV 또는 JSON 형식으로 결과 다운로드

### ADAG Testing 탭

ADAG(Anti-Detection Adversarial Generator) 적대적 테스트 페이지입니다.

1. **미디어 입력**
   - "파일 업로드" - 이미지 또는 비디오 파일 업로드
   - "텍스트 입력" - AI 생성 텍스트 붙여넣기

2. **모듈 선택**
   - BiologicalSignalInjector (비디오용): rPPG 심박 + 눈깜빡임 주입
   - GANFingerprintDisruptor (이미지/비디오용): GAN 패턴 교란
   - TemporalConsistencyManipulator (비디오용): 시간적 일관성 조작
   - TextHumanizer (텍스트용): AI 텍스트 인간화

3. **강도 조절**
   - 글로벌 강도 슬라이더 (0.01-0.1)
   - 심박수 설정 (60-100 BPM)
   - 깜빡임 빈도 설정 (10-25/분)

4. **결과 확인**
   - 처리 상태 (성공/실패)
   - 처리 시간
   - 적용 모듈 목록
   - 품질 지표 (SSIM, PSNR, QDI)
   - Red Team 권고사항
   - 출력 파일 다운로드 (비디오/이미지)
   - 인간화된 텍스트 (텍스트 입력 시)

### ℹ️ About 탭

- 시스템 개요
- 탐지 알고리즘 설명
- 기술 아키텍처
- 사용 가이드

## 주요 기능

### ✅ 멀티모달 분석
- **시각적 분석**: 얼굴 조작, 아티팩트 탐지
- **오디오 분석**: 음성 복제, TTS 탐지
- **생체신호 분석**: rPPG 심박, 눈 깜빡임 패턴

### ✅ 실시간 진행 상태
- 파일 로딩
- 전처리
- 각 모듈 분석
- 결과 생성

### ✅ 시각화
- 색상 코딩 (녹색=진짜, 빨강=가짜, 주황=불확실)
- 진행 바
- 점수 차트
- 증거 체인

### ✅ 배치 처리
- 여러 파일 동시 분석
- 결과 테이블
- CSV/JSON 다운로드

## 문제 해결

### 1. 모듈을 찾을 수 없음 (ModuleNotFoundError)

```bash
# 필요한 패키지 설치
pip install gradio langgraph langchain opencv-python librosa
```

### 2. 포트가 이미 사용 중

```python
# ui_gradio.py에서 포트 변경
demo.launch(server_port=7861)  # 다른 포트 사용
```

### 3. CUDA/GPU 오류

시스템에 GPU가 없는 경우 CPU 모드로 실행됩니다. 성능이 저하될 수 있지만 정상 작동합니다.

### 4. 파일이 너무 큼

기본 최대 파일 크기는 500MB입니다. 변경하려면:

```python
# ui_gradio.py에서
detector = TruthLensDeepfakeDetector(max_file_size_mb=1000)
```

## 성능 최적화

### 권장 사양
- CPU: 8코어 이상
- RAM: 32GB 이상
- GPU: NVIDIA RTX 3080 이상 (선택사항)

### 처리 시간 예상
- 이미지: 5-10초
- 오디오 (1분): 10-20초
- 비디오 (1분): 30-60초

## 주의사항

1. **참고 용도**: 이 시스템은 참고 도구이며, 최종 판단은 전문가와 함께 해야 합니다.

2. **고화질 권장**: 고화질 미디어가 더 정확한 결과를 제공합니다.

3. **처리 시간**: 대용량 비디오는 처리 시간이 오래 걸릴 수 있습니다.

4. **개인정보**: 업로드된 파일은 분석 후 자동으로 삭제됩니다.

## 다음 단계

### 개발자를 위한 커스터마이징

1. **UI 스타일 변경**
   ```
   static/custom.css 수정
   ```

2. **새로운 분석 모듈 추가**
   ```
   src/main.py에 새 노드 추가
   ```

3. **결과 포맷 변경**
   ```
   src/ui_utils.py에서 포맷팅 함수 수정
   ```

## 문의 및 지원

문제가 발생하거나 질문이 있으시면:
- 로그 파일 확인: 콘솔 출력을 참고
- GitHub Issues 또는 프로젝트 문서 참조

---

WDLAB Commercial Software License — Copyright © 2026 WDLAB
