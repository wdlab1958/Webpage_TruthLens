# TruthLens 분석관 매뉴얼 (Analyst Manual)

**버전:** 2.0
**작성일:** 2026-03-06

---

## 1. 시작하기

### 1.1 로그인
1. 브라우저에서 `http://서버주소` 접속
2. 이메일/비밀번호 입력 후 Sign In
3. 최초 사용 시 Register로 계정 생성

### 1.2 대시보드 구성
- **분석 (Analyze):** 미디어 업로드 및 URL 분석
- **분석 이력 (History):** 과거 분석 결과 조회
- **BI 대시보드:** 통계 및 성능 차트
- **설정 (Settings):** 언어, 프로필, 이메일 인증
- **API 문서:** REST API 가이드 및 SDK 예시

---

## 2. 분석 모드

| 모드 | 소요 시간 | 모달리티 | 적합한 사용 |
|------|:---------:|:--------:|------------|
| 신속 (Rapid) | ~10초 | Visual + Audio | 빠른 사전 검증 |
| 표준 (Standard) | ~30초 | 5개 모달리티 | 일반 분석 |
| 정밀 (Precise) | ~2분 | 7개 모달리티 + AI Agent | 상세 분석, 법적 증거 |

---

## 3. 파일 업로드 분석

1. **분석** 페이지로 이동
2. 분석 모드 선택 (신속/표준/정밀)
3. 파일을 드래그 앤 드롭 또는 클릭하여 업로드
4. 지원 형식:
   - 비디오: MP4, AVI, MOV, MKV, WebM
   - 이미지: JPEG, PNG, GIF, WebP
   - 오디오: MP3, WAV, OGG
5. 최대 크기: 500MB

---

## 4. URL 분석

1. 분석 모드 선택
2. URL 입력란에 미디어 URL 입력
3. "분석 시작" 클릭
4. YouTube, 직접 링크 등 지원

---

## 5. 결과 해석

### 5.1 판정 (Verdict)
| 판정 | 의미 | 색상 |
|------|------|:----:|
| REAL (진본) | 조작 흔적 미발견 | 녹색 |
| FAKE (딥페이크) | 조작 흔적 탐지 | 빨강 |
| UNCERTAIN (판정 불가) | 확신 부족, 전문가 리뷰 권장 | 노랑 |

### 5.2 신뢰도 (Confidence)
- 0-50%: 낮은 확신 → 추가 분석 필요
- 50-70%: 중간 확신 → 참고용
- 70-90%: 높은 확신 → 신뢰 가능
- 90%+: 매우 높은 확신

### 5.3 모달리티 점수
레이더 차트로 각 모달리티별 탐지 점수 확인:
- **Visual:** 얼굴 GAN 아티팩트, 노이즈 패턴
- **Audio:** 스펙트로그램 이상, MFCC 불일치
- **Biosignal:** rPPG 생체신호, 눈깜빡임 패턴
- **Temporal:** 프레임 간 일관성
- **Text/OCR:** 텍스트 일관성
- **C2PA:** 콘텐츠 출처 인증
- **SynthID:** AI 생성 워터마크

### 5.4 증거 체인
각 모달리티에서 발견된 증거를 점수와 함께 표시:
- 빨강 (70%+): 강한 조작 증거
- 노랑 (40-70%): 의심스러운 징후
- 녹색 (40% 미만): 정상 범위

---

## 6. 보고서 생성

### PDF 보고서
- 결과 페이지에서 "PDF" 버튼 클릭
- 6페이지 구성: 판정 요약, 모달리티 분석, 증거 체인, XAI 설명, 컴플라이언스
- 4개 언어 지원 (한국어, 영어, 일본어, 중국어)

### Excel 보고서
- 결과 페이지에서 "Excel" 버튼 클릭
- 상세 수치 데이터 포함

---

## 7. 분석 이력

- **History** 메뉴에서 과거 분석 결과 조회
- 검색: 키워드로 필터링
- 페이지네이션: 20건 단위
- 결과 클릭: 상세 결과 페이지로 이동

---

## 8. BI 대시보드

- **총 분석 수:** 전체 분석 실행 횟수
- **탐지된 페이크:** FAKE 판정 수
- **평균 응답 시간:** API 평균 처리 시간
- **정확도:** 모델 정확도 (벤치마크 기준)
- **일별 요청:** 30일간 일별 추이 차트
- **판정 분포:** REAL/FAKE/UNCERTAIN 비율 파이차트
- **모델 성능 추이:** 정확도/F1/정밀도 시계열

---

## 9. API 연동

### Python SDK
```bash
pip install truthlens-sdk
```

```python
from truthlens import TruthLensClient

client = TruthLensClient(
    base_url="https://api.truthlens.ai",
    api_key="tl_your_api_key"
)

result = client.analyze("video.mp4", mode="standard")
print(f"Verdict: {result.verdict} ({result.confidence:.1%})")
```

### REST API
```bash
curl -X POST /api/v1/detect/upload \
  -H "X-API-Key: tl_your_key" \
  -F "file=@video.mp4" \
  -F "analysis_mode=standard"
```

API 키는 Settings → API Keys에서 발급/재생성 가능

---

## 10. FAQ

**Q: 분석 결과가 UNCERTAIN인 경우?**
A: 모델이 충분한 확신을 갖지 못한 상태입니다. 정밀(Precise) 모드로 재분석하거나 전문가 리뷰를 권장합니다.

**Q: 분석이 오래 걸리는 경우?**
A: 정밀 모드는 최대 2분 소요됩니다. 대용량 파일의 경우 더 걸릴 수 있습니다.

**Q: 지원하지 않는 파일 형식이 있나요?**
A: 현재 주요 비디오/이미지/오디오 형식을 지원합니다. RAW 파일 등은 변환 후 업로드하세요.

**Q: API 키를 분실했을 경우?**
A: Settings → API Keys에서 새 키를 재생성하세요. 기존 키는 즉시 무효화됩니다.
