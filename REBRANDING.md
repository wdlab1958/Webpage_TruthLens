# 프로젝트 리브랜딩 완료

## 변경 사항

**이전 이름**: AgentForge DeepFake Detection
**새 이름**: TruthLens DeepFake Detection

**변경 날짜**: 2026-01-21

---

## 변경된 파일 목록

### 📄 문서 파일 (8개)
- ✅ `README.md`
- ✅ `IMPLEMENTATION_SUMMARY.md`
- ✅ `TECHNICAL_ARCHITECTURE.md`
- ✅ `INSTALLATION_GUIDE.md`
- ✅ `USER_GUIDE.md`
- ✅ `FEATURES.md`
- ✅ `README_UPDATE.md`
- ✅ `2026_rnd_deepfake.md` (제안서)

### 🐍 Python 소스 파일 (8개)
- ✅ `src/main.py` - 클래스명: `TruthLensDeepfakeDetector`
- ✅ `src/ui_gradio.py`
- ✅ `src/biological_signal_detector.py`
- ✅ `src/ollama_client.py`
- ✅ `src/vlm_analyzer.py`
- ✅ `src/media_downloader.py`
- ✅ `src/xai_explainer.py`
- ✅ `test_installation.py`

### 🔗 URL 및 이메일
- ✅ `support@agentforge.ai` → `support@truthlens.ai`
- ✅ `research@agentforge.ai` → `research@truthlens.ai`
- ✅ `https://docs.agentforge.ai` → `https://docs.truthlens.ai`

---

## 주요 변경 내용

### 1. 프로젝트 타이틀
```markdown
# AgentForge DeepFake Detection System
↓
# TruthLens DeepFake Detection System
```

### 2. Python 클래스명
```python
class AgentForgeDeepfakeDetector:
↓
class TruthLensDeepfakeDetector:
```

### 3. UI 타이틀
```python
title="AgentForge DeepFake Detection"
↓
title="TruthLens DeepFake Detection"
```

### 4. 문서 헤더
모든 마크다운 문서의 제목과 본문에서 "AgentForge" → "TruthLens"

---

## 검증 결과

### ✅ 변경 완료 확인
- Python 파일에서 TruthLens 발견: **8개 파일**
- 문서 파일에서 TruthLens 발견: **8개 파일**
- AgentForge 잔존 여부: **0건** (email/URL 제외)

### 📋 파일 상태
```bash
# README.md
# TruthLens DeepFake Detection System ✅

# main.py
class TruthLensDeepfakeDetector: ✅

# ui_gradio.py
title="TruthLens DeepFake Detection" ✅
```

---

## 사용자 영향

### ⚠️ 주의사항

#### 1. Python 코드 업데이트 필요
기존 코드:
```python
from main import AgentForgeDeepfakeDetector
detector = AgentForgeDeepfakeDetector()
```

**새 코드:**
```python
from main import TruthLensDeepfakeDetector
detector = TruthLensDeepfakeDetector()
```

#### 2. 문서 참조
모든 문서에서 프로젝트 이름이 **TruthLens**로 변경되었습니다.

#### 3. 연락처
- 새 이메일: `support@truthlens.ai`
- 새 문서 사이트: `https://docs.truthlens.ai`

---

## 마이그레이션 가이드

### 기존 사용자

1. **코드 업데이트**
   ```bash
   # 프로젝트 디렉토리에서
   find . -name "*.py" -type f -exec sed -i 's/AgentForge/TruthLens/g' {} \;
   ```

2. **Import 수정**
   ```python
   # Before
   from main import AgentForgeDeepfakeDetector

   # After
   from main import TruthLensDeepfakeDetector
   ```

3. **설정 파일 확인**
   - `.env` 파일이 있다면 변수명 확인
   - 로그 파일 경로 확인

### 새 사용자

변경 사항 없음 - 최신 문서를 따르세요:
- [설치 가이드](INSTALLATION_GUIDE.md)
- [사용자 가이드](USER_GUIDE.md)

---

## FAQ

### Q: 기존 코드가 작동하지 않습니다.
**A**: `AgentForgeDeepfakeDetector`를 `TruthLensDeepfakeDetector`로 변경하세요.

### Q: 이전 이름으로 되돌릴 수 있나요?
**A**: 가능합니다. 다음 명령어로 복원:
```bash
find . -name "*.py" -o -name "*.md" | xargs sed -i 's/TruthLens/AgentForge/g'
find . -name "*.py" -o -name "*.md" | xargs sed -i 's/truthlens\.ai/agentforge.ai/g'
```

### Q: 로고나 이미지는 어떻게 하나요?
**A**: 별도로 업데이트가 필요합니다. 디자인 팀에 문의하세요.

---

## 체크리스트

프로젝트 리브랜딩 완료 확인:

- [x] README.md 업데이트
- [x] 모든 문서 파일 업데이트
- [x] Python 소스 코드 업데이트
- [x] 클래스명 변경
- [x] 이메일 주소 변경
- [x] URL 변경
- [x] UI 타이틀 변경
- [x] 테스트 스크립트 업데이트
- [x] 변경 사항 검증
- [ ] 로고/이미지 업데이트 (필요시)
- [ ] 도메인 등록 (truthlens.ai)
- [ ] CI/CD 파이프라인 업데이트 (필요시)

---

## 다음 단계

1. ✅ 모든 파일 변경 완료
2. ⏳ 테스트 실행 권장
   ```bash
   python test_installation.py
   ```
3. ⏳ UI 실행 확인
   ```bash
   python src/ui_gradio.py
   ```
4. ⏳ 문서 최종 검토

---

---

## 후속 업데이트

> **Update: Feb.08,2026 / Editor: Brian Lee**

### ADAG 모듈 통합 (2026-02-08)

TruthLens로 리브랜딩 이후, ADAG(Anti-Detection Adversarial Generator) Red Team 테스트 모듈이 통합되었습니다.

**추가된 파일:**
- `ADAG/adag_biological_signal_injector.py`
- `ADAG/adag_gan_fingerprint_disruptor.py`
- `src/adag_temporal_manipulator.py`
- `src/adag_text_humanizer.py`
- `src/adag_manager.py`

**UI 변경:**
- 사이드바에 "ADAG 테스트" 메뉴 추가 (RED TEAM 섹션)
- ADAG 전용 테스트 페이지 구현

모든 신규 파일은 "TruthLens" 네이밍 규칙을 따릅니다.

---

**리브랜딩 완료!** 🎉

TruthLens DeepFake Detection으로 새롭게 시작합니다.
