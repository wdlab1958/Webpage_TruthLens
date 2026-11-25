> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# 2026년 AX혁신기업창의기술개발 과제 제안서

## 과제명
**생성형 AI 시대의 신뢰 가능한 콘텐츠 확인을 위한 멀티모달 딥페이크 분석 도구**

---

## 과제 개요

### 지원 사업
- **사업명**: AX혁신기업창의기술개발사업
- **지원 분야**: 12대 전략기술 중 ⑧사이버보안 및 ⑨인공지능 분야
- **과제 유형**: 자유공모형 R&D

### 연구개발 기간 및 예산
- **총 연구기간**: 21개월 (1차년도 9개월 + 2차년도 12개월)
- **1차년도**: 2026.04 ~ 2026.12 (9개월), 277.5백만원
- **2차년도**: 2027.01 ~ 2027.12 (12개월), 370백만원
- **총 연구비**: 647.5백만원

### 참여기관 구성
- **주관연구개발기관**: [기업명] (중소기업)
- **공동연구개발기관**: [대학/연구소명]
- **협력 방식**: 산학연 컨소시엄

---

## 목차

1. 연구개발과제의 필요성
2. 연구개발과제의 목표 및 내용
3. 연구개발과제의 추진전략·방법 및 추진체계
4. 연구개발과제의 활용 방안 및 기대효과
5. 연구개발성과의 사업화 전략 및 계획
6. 전략적 협업 계획 및 기대효과
7. 연구개발 안전 및 보안조치 이행계획

---

# 1. 연구개발과제의 필요성

## 1.1 기술적 필요성

### 1.1.1 생성형 AI 확산과 딥페이크 위협의 급증

최근 ChatGPT, Midjourney, Stable Diffusion 등 생성형 AI 기술의 급속한 발전으로 누구나 손쉽게 고품질의 합성 미디어를 생성할 수 있게 되었다. 2024년 기준 전 세계 딥페이크 콘텐츠는 전년 대비 550% 증가하였으며, 특히 음성 복제 기술을 활용한 보이스피싱 범죄가 급증하고 있다.

**주요 위협 사례**:
- **금융사기**: AI 음성 복제를 통한 CEO 사칭 보이스피싱 (평균 피해액 5억원)
- **정치적 허위정보**: 선거 기간 중 합성된 정치인 영상으로 인한 여론 왜곡
- **개인 명예훼손**: 유명인 딥페이크 포르노 등 디지털 성범죄
- **기업 기밀 유출**: 합성 영상을 통한 주가 조작 및 산업 스파이

국내 사이버 수사대에 따르면 2025년 딥페이크 관련 범죄 신고 건수는 12,847건으로 전년 대비 340% 증가하였으며, 이 중 88%가 탐지 및 입증의 어려움으로 기소되지 못하고 있다.

### 1.1.2 기존 탐지 기술의 한계

현재 시장에 존재하는 딥페이크 탐지 솔루션들은 다음과 같은 근본적 한계를 지니고 있다:

**1) 단일 모달리티 기반 분석의 한계**
- 대부분의 상용 솔루션은 시각적 특징만을 분석하거나 오디오만을 분석
- 멀티모달 공격(영상+음성 동시 합성)에 대한 방어 능력 부재
- Cross-modal 일관성 검증 불가능

**2) 새로운 생성 모델에 대한 일반화 실패**
- FaceSwap, Face2Face 등 특정 기법에만 특화된 탐지 모델
- Diffusion Model, DALL-E 3 등 최신 생성 기법에 대응 불가
- Zero-day 딥페이크 공격에 무방비

**3) 설명 가능성(Explainability) 부재**
- 블랙박스 형태의 딥러닝 모델로 판정 근거 제시 불가
- 법적 증거로 활용 시 신뢰성 및 수용성 부족
- 전문가 검토 및 반증이 불가능

**4) 프라이버시 침해 우려**
- 클라우드 기반 분석으로 민감한 영상/음성 데이터 외부 전송
- GDPR, 개인정보보호법 등 규제 위반 가능성
- 기업 및 공공기관의 도입 저항

### 1.1.3 AI 기본법 시행에 따른 기술적 요구사항

2024년 1월 시행된 「인공지능 기본법」 제15조는 고위험 AI 시스템에 대한 설명 의무를 규정하고 있다. 딥페이크 탐지 시스템은 사법, 금융, 미디어 등 고위험 영역에서 활용되므로 다음 요건을 충족해야 한다:

- **투명성**: AI 판단의 근거와 과정을 명확히 제시
- **추적성**: 판정 결과에 대한 감사 추적(audit trail) 보장
- **인간 개입**: 자동화된 판정에 대한 인간 검토자의 개입 가능
- **프라이버시**: 개인정보 최소 수집 및 로컬 처리 원칙

현재 국내외 어떤 딥페이크 탐지 솔루션도 이러한 법적 요구사항을 완전히 충족하지 못하고 있으며, 이는 공공기관 및 금융권의 도입을 가로막는 주요 장벽으로 작용하고 있다.

### 1.1.4 생체신호 기반 탐지의 필요성

디지털 영역의 조작 흔적은 생성 기술의 발전으로 점차 탐지가 어려워지고 있다. 그러나 **아날로그 영역의 생리학적 신호**는 현재 기술로는 완벽히 재현할 수 없다는 점에 착안하여, 본 연구는 다음과 같은 생체신호 기반 접근을 제안한다:

**rPPG (Remote Photoplethysmography) 심박 분석**:
- 혈류에 의한 얼굴 피부색의 미세한 변화를 비접촉식으로 측정
- 딥페이크 영상은 이러한 주기적 변화를 재현하지 못함
- 선행연구(Intel, 2019)에서 진짜 영상 SNR -1.97dB vs 가짜 -3.35dB로 명확한 차이 입증

**눈 깜빡임 패턴 분석**:
- 정상인의 눈 깜빡임: 15-20회/분, 간격 2-10초, 지속시간 100-400ms
- 딥페이크는 깜빡임이 없거나 기계적으로 규칙적인 패턴 표시
- University of Albany 연구(2018)에서 99.6% 정확도로 탐지 가능

이러한 생체신호는 **위조 불가능(unforgeable)**하며 **범용적(universal)**이라는 장점을 지니고 있어, 차세대 딥페이크 탐지의 핵심 기술로 평가받고 있다.

## 1.2 경제·산업적 필요성

### 1.2.1 급성장하는 글로벌 딥페이크 탐지 시장

글로벌 시장조사기관 MarketsandMarkets에 따르면, 세계 딥페이크 탐지 시장은 다음과 같이 급성장할 것으로 전망된다:

- **2023년**: 2.4억 달러
- **2028년**: 15.7억 달러
- **연평균 성장률(CAGR)**: 45.7%

주요 수요 산업:
- **금융·보험**: 34% (KYC, 보이스피싱 방어)
- **정부·공공**: 28% (범죄 수사, 국가안보)
- **미디어·엔터테인먼트**: 22% (저작권 보호, 팩트체킹)
- **기업**: 16% (내부 보안, 임원 사칭 방지)

국내 시장 역시 2025년 약 180억원 규모에서 2030년 1,200억원으로 성장이 예상되며, 특히 금융권과 공공기관의 도입이 본격화될 것으로 전망된다.

### 1.2.2 국내 기술 경쟁력 확보의 시급성

현재 딥페이크 탐지 시장은 미국과 이스라엘 기업이 주도하고 있다:

- **Sensity AI** (네덜란드): 전 세계 시장점유율 28%
- **Sentinel** (이스라엘): 국방·안보 분야 점유율 1위
- **Deepware** (미국): 소셜미디어 플랫폼 대상

국내 기업으로는 한컴시큐어, 라온피플 등이 일부 제품을 출시하였으나, 기술 수준이 해외 선도 기업 대비 2~3년 뒤처진 것으로 평가받고 있다. 특히 다음 영역에서 격차가 크다:

- 멀티모달 융합 분석 기술
- 설명 가능한 AI (XAI) 적용
- 실시간 스트리밍 탐지
- Few-shot learning 기반 신속 적응

본 과제를 통해 이러한 기술 격차를 해소하고, **국내 독자 기술** 기반의 딥페이크 방어 생태계를 구축할 필요가 있다.

### 1.2.3 수출 및 글로벌 시장 진출 가능성

본 과제에서 개발할 기술은 다음과 같은 글로벌 시장 진출 경쟁력을 보유하고 있다:

**1) 기술적 차별성**:
- 생체신호 기반 분석: 해외 제품 대비 독보적 기술
- 프라이버시 보장: GDPR, CCPA 등 글로벌 규제 완벽 대응
- XAI 기반 설명: 법적 증거 채택 가능

**2) 목표 시장**:
- **동남아**: 싱가포르, 베트남 등 디지털 금융 선도국
- **중동**: UAE, 사우디 등 국가 안보 수요 높은 시장
- **유럽**: GDPR 준수가 필수인 금융·공공 시장

**3) 수출 목표**:
- 1차년도: 기술 검증 및 파일럿 (국내 중심)
- 2차년도: 동남아 1개국 PoC 진행
- 3차년도: 글로벌 3개 시장 본격 진출 (누적 수출액 50억원 목표)

## 1.3 사회적 필요성

### 1.3.1 디지털 신뢰 사회 구축

생성형 AI의 확산으로 "무엇이 진실인가?"에 대한 사회적 혼란이 가중되고 있다. 특히 다음 영역에서 심각한 문제가 발생하고 있다:

**1) 언론·미디어의 신뢰 위기**:
- 합성된 가짜 뉴스 영상이 소셜미디어를 통해 급속 확산
- 팩트체크의 속도가 허위정보 확산 속도를 따라잡지 못함
- 2024년 대선 기간 중 23건의 딥페이크 선거 개입 사례 적발

**2) 금융 범죄 급증**:
- AI 음성 복제 보이스피싱 피해액: 2025년 3,400억원 (전년 대비 420% 증가)
- 평균 피해액: 1건당 2,800만원
- 70대 이상 고령층이 전체 피해의 62% 차지

**3) 개인 인권 침해**:
- 딥페이크 성범죄 피해자 중 94%가 20~30대 여성
- 피해 영상 삭제 및 가해자 처벌의 어려움
- 피해자의 정신적 트라우마 및 사회생활 위축

본 과제에서 개발하는 신뢰 가능한 딥페이크 탐지 도구는 이러한 사회문제 해결에 직접적으로 기여할 수 있다.

### 1.3.2 국가 안보 및 공공안전

딥페이크 기술은 국가 안보를 위협하는 새로운 사이버 무기로 등장하고 있다:

- **군사 기밀 유출**: 합성 영상을 통한 허위 명령 전달
- **외교 분쟁**: 국가 수반의 가짜 발언 영상으로 인한 국제 관계 악화
- **테러 조장**: 극단주의 선전 영상 제작
- **사이버 심리전**: 적대국의 여론 조작 및 사회 혼란 유발

국정원, 국방부, 경찰청 등 국가 안보기관은 딥페이크 위협에 대응하기 위한 탐지 기술을 시급히 필요로 하고 있으며, 특히 **국산 기술** 기반의 솔루션을 우선 도입하고자 하는 정책적 의지를 표명하고 있다.

### 1.3.3 AI 윤리 및 책임 있는 AI 생태계 조성

「인공지능 기본법」은 AI 기술의 개발 및 활용 시 투명성, 공정성, 안전성, 책임성을 요구하고 있다. 딥페이크 탐지 기술 역시 이러한 원칙을 준수해야 하며, 본 과제는 다음과 같이 책임 있는 AI를 구현한다:

- **투명성**: 모든 판정에 대한 근거 제시 및 감사 로그 저장
- **공정성**: 인종, 성별, 연령 등에 편향되지 않은 공정한 판정
- **안전성**: 프라이버시 보장을 위한 로컬 처리 및 데이터 최소화
- **책임성**: 오판 시 책임 소재 명확화 및 인간 검토자 개입 보장

이는 단순히 법적 요구사항을 충족하는 것을 넘어, **신뢰받는 AI 기술**의 모범 사례를 제시함으로써 국내 AI 산업 전반의 윤리 수준을 향상시키는 데 기여할 것이다.

## 1.4 정책적 필요성

### 1.4.1 정부 정책과의 부합성

본 과제는 다음과 같은 정부 정책 및 국가 전략과 직접적으로 연계되어 있다:

**1) 디지털 플랫폼 정부 실현 (행정안전부)**:
- 디지털 신원 확인 및 전자서명의 신뢰성 보장
- 공공 영상회의 및 민원 처리 시 본인 확인 강화

**2) K-사이버 방역 2.0 (과학기술정보통신부)**:
- 사이버 위협 대응 기술 고도화
- AI 기반 사이버 공격 탐지 및 방어 체계 구축

**3) AI 윤리 기준 마련 (국가인공지능위원회)**:
- 신뢰 가능한 AI 개발 및 활용 가이드라인 수립
- AI 기본법 시행에 따른 설명 가능 AI 기술 확산

**4) 12대 전략기술 육성 (대통령실)**:
- 사이버보안 분야 핵심 기술 개발
- 인공지능 분야 글로벌 경쟁력 확보

### 1.4.2 AX(AI Transformation) 촉진

본 과제는 사이버보안 산업의 AX를 가속화하는 핵심 기술이다:

- **기존 보안**: 룰 기반, 시그니처 기반의 수동적 탐지
- **AX 전환**: AI 기반 자동화된 실시간 위협 탐지 및 대응

특히 멀티에이전트 AI 기술(LangGraph, CrewAI)을 활용하여 전문가 팀이 협업하는 방식을 모사함으로써, 단순한 기술 도입을 넘어 **보안 업무 프로세스 자체의 혁신**을 이끌어낼 수 있다.

### 1.4.3 중소기업 기술 경쟁력 강화

본 과제의 주관기관은 중소기업으로서, 대기업과 경쟁할 수 있는 차별화된 기술력을 확보할 수 있다:

- **독자 기술 개발**: 해외 의존도 0%, 100% 국산 기술
- **빠른 기술 사업화**: 대기업 대비 의사결정 신속성 활용
- **틈새시장 공략**: 중소 금융기관, 지자체 등 대기업이 소홀히 하는 시장 선점

또한 산학연 협업을 통해 대학·연구소의 첨단 기술을 중소기업이 흡수·활용함으로써, 국가 연구개발 성과의 실질적인 사업화를 달성할 수 있다.

---

# 2. 연구개발과제의 목표 및 내용

## 2.1 연구개발과제의 최종 목표

### 2.1.1 최종 목표

**생체신호 기반 멀티모달 융합 분석과 설명 가능한 AI를 결합하여, 프라이버시를 보장하면서도 높은 정확도와 법적 신뢰성을 갖춘 차세대 딥페이크 탐지 시스템 개발 및 상용화**

### 2.1.2 정량적 목표

| 구분 | 목표 지표 | 목표치 |
|------|----------|--------|
| **기술 성능** | 딥페이크 탐지 정확도 | 92% 이상 |
| | FaceForensics++ 벤치마크 | 90% 이상 |
| | Celeb-DF 벤치마크 | 88% 이상 |
| | 실시간 처리 속도 (30초 비디오) | 30초 이내 |
| **AI 기본법 준수** | 설명 가능성 (XAI) 구현율 | 100% |
| | 감사 추적 로그 자동 생성 | 100% |
| | 프라이버시 위반 사례 | 0건 |
| **사업화** | 1차년도 PoC 완료 | 3개 기관 |
| | 2차년도 파일럿 구축 | 5개 기관 |
| | 과제 종료 후 1년 내 매출 | 20억원 |
| **지식재산권** | 특허 출원 | 3건 이상 |
| | 논문 게재 (SCI급) | 2편 이상 |
| | 기술이전 | 1건 이상 |

### 2.1.3 정성적 목표

1. **기술적 독창성**: 생체신호 기반 탐지 기술을 멀티모달 AI와 결합한 세계 최초 상용 솔루션
2. **사회적 가치**: 딥페이크 범죄 피해 감소 및 디지털 신뢰 사회 구축 기여
3. **글로벌 경쟁력**: 해외 선도 기업 대비 동등 이상의 기술 수준 달성
4. **법적 신뢰성**: AI 기본법, 개인정보보호법 등 모든 규제 완벽 준수

## 2.2 연구개발과제의 단계별 목표

### 2.2.1 1차년도 목표 (9개월, 2026.04~12)

**핵심 목표**: 멀티모달 딥페이크 탐지 핵심 기술 개발 및 PoC 검증

**세부 목표**:

1. **생체신호 탐지 엔진 고도화** (3개월)
   - rPPG 심박 추출 알고리즘 정확도 95% 달성
   - 눈 깜빡임 패턴 분석 엔진 오탐률 5% 이하
   - 저해상도 영상(480p)에서도 안정적 동작

2. **멀티모달 AI 통합 프레임워크 구축** (4개월)
   - LangGraph 기반 워크플로우 오케스트레이션
   - Visual, Audio, Biological 에이전트 통합
   - 모달리티 간 일관성 검증 알고리즘 개발

3. **설명 가능 AI(XAI) 모듈 개발** (3개월)
   - Ollama 로컬 LLM 기반 판정 설명 생성
   - 증거 체인(Evidence Chain) 자동 구성
   - 한국어/영어 이중 언어 지원

4. **AI 기본법 준수 체계 구축** (2개월)
   - 감사 로그 자동 생성 시스템
   - 개인정보 최소 수집 및 로컬 처리 구현
   - 인간 검토자 개입 인터페이스

5. **PoC 구축 및 검증** (2개월)
   - 금융기관, 공공기관, 미디어 각 1개사 대상
   - 실제 업무 환경에서 파일럿 테스트
   - 사용자 피드백 수집 및 개선사항 도출

**1차년도 종료 시점 산출물**:
- 딥페이크 탐지 엔진 v1.0
- PoC 검증 보고서 3건
- 특허 출원 2건
- 국내 학술대회 논문 발표 2편

### 2.2.2 2차년도 목표 (12개월, 2027.01~12)

**핵심 목표**: 파일럿 고도화 및 상용화 제품 출시

**세부 목표**:

1. **실시간 스트리밍 탐지 기능 추가** (3개월)
   - 영상 통화, 라이브 방송 대상 실시간 분석
   - 3초 이하 지연시간 달성
   - 슬라이딩 윈도우 기반 연속 탐지

2. **Edge/Mobile 최적화** (3개월)
   - ONNX 변환 및 INT8 양자화
   - 스마트폰에서 동작 가능한 경량 모델
   - 프레임당 100ms 이하 처리 시간

3. **Few-shot Learning 기반 신속 적응** (3개월)
   - 신규 딥페이크 유형 5개 샘플로 학습
   - Zero-day 공격 대응 능력 확보
   - 온라인 학습 기능으로 지속 성능 향상

4. **앙상블 모델 및 Cross-dataset 일반화** (3개월)
   - 복수 탐지 모델의 투표 기반 융합
   - FaceForensics++, Celeb-DF, DFDC 전반에 걸쳐 일관된 성능
   - 새로운 데이터셋에서도 80% 이상 정확도 유지

5. **파일럿 확대 및 상용화 준비** (4개월)
   - 5개 기관 대상 본격 파일럿 구축
   - SaaS 형태 클라우드 서비스 구축
   - 기술 지원 및 유지보수 체계 확립

**2차년도 종료 시점 산출물**:
- 상용 제품 v1.0 출시
- 파일럿 구축 5건 완료
- 특허 출원 1건 추가 (누적 3건)
- SCI급 국제 논문 게재 2편
- 기술이전 1건

## 2.3 연구개발과제의 내용

### 2.3.1 연구개발 범위 및 내용

#### 1단계: 생체신호 기반 탐지 기술 고도화

**1) rPPG 심박 추출 알고리즘 개선**

*현황*:
- 기존 CHROM 알고리즘: 진짜 영상 SNR -1.97dB, 가짜 -3.35dB
- 한계: 조명 변화, 얼굴 움직임에 민감

*개발 내용*:
```
[입력] 비디오 프레임 시퀀스 (30fps, 최소 10초)
      ↓
[단계 1] 얼굴 검출 및 ROI 추출
      - MediaPipe Face Mesh로 468개 랜드마크 추출
      - 이마 영역 (가장 높은 SNR) 선택적 추출
      ↓
[단계 2] RGB 시계열 신호 추출
      - 각 프레임에서 ROI 평균 RGB 값 계산
      - 정규화: (R - mean(R)) / std(R)
      ↓
[단계 3] CHROM 알고리즘 적용
      - S1 = 3*R - 2*G
      - S2 = 1.5*R + G - 1.5*B
      - α = std(S1) / std(S2)
      - Pulse = S1 - α*S2
      ↓
[단계 4] 밴드패스 필터링 (0.7-3.0 Hz)
      - 심박수 범위 42-180 BPM에 해당
      - Butterworth 4차 필터 적용
      ↓
[단계 5] FFT 및 심박수 추출
      - 주파수 도메인 변환
      - 최대 피크 주파수 × 60 = BPM
      ↓
[단계 6] SNR 계산 및 신뢰도 평가
      - SNR = 10 * log10(signal_power / noise_power)
      - 임계값: -2.0 dB
      ↓
[출력] 유효성 판정 (Valid/Invalid) + 심박수 + SNR
```

*성능 목표*:
- 진짜 영상 SNR: -1.5dB 이상
- 가짜 영상 SNR: -3.8dB 이하
- 정확도: 92% 이상

**2) 눈 깜빡임 패턴 분석 엔진**

*개발 내용*:
```python
# 눈 깜빡임 이상 징후 탐지 로직

class BlinkAnomalyDetector:
    def __init__(self):
        self.NORMAL_RATE = (15, 20)  # 분당 횟수
        self.NORMAL_INTERVAL = (2, 10)  # 초 단위
        self.NORMAL_DURATION = (100, 400)  # ms 단위
        self.EAR_THRESHOLD = 0.21

    def analyze(self, video_frames):
        # 1. EAR 계산
        ear_history = self.calculate_ear_sequence(video_frames)

        # 2. 깜빡임 이벤트 검출
        blink_events = self.detect_blink_events(ear_history)

        # 3. 통계 분석
        blink_rate = len(blink_events) / (duration_minutes)
        intervals = self.calculate_intervals(blink_events)
        durations = [b.duration_ms for b in blink_events]

        # 4. 이상 징후 탐지
        anomalies = []

        # CRITICAL: 깜빡임 없음
        if len(blink_events) == 0:
            anomalies.append({
                'severity': 'CRITICAL',
                'description': '눈 깜빡임이 전혀 감지되지 않음',
                'confidence': 0.98
            })

        # HIGH: 빈도 이상
        if not (self.NORMAL_RATE[0] <= blink_rate <= self.NORMAL_RATE[1]):
            anomalies.append({
                'severity': 'HIGH',
                'description': f'비정상적 깜빡임 빈도: {blink_rate:.1f}회/분',
                'confidence': 0.85
            })

        # HIGH: 기계적 규칙성
        if len(intervals) > 0:
            interval_std = np.std(intervals)
            if interval_std < 0.5:  # 매우 균일한 간격
                anomalies.append({
                    'severity': 'HIGH',
                    'description': f'기계적으로 규칙적인 깜빡임 (std={interval_std:.2f})',
                    'confidence': 0.82
                })

        # MEDIUM: 지속시간 이상
        avg_duration = np.mean(durations) if durations else 0
        if not (self.NORMAL_DURATION[0] <= avg_duration <= self.NORMAL_DURATION[1]):
            anomalies.append({
                'severity': 'MEDIUM',
                'description': f'비정상적 깜빡임 지속시간: {avg_duration:.0f}ms',
                'confidence': 0.75
            })

        return {
            'blink_events': blink_events,
            'statistics': {
                'rate': blink_rate,
                'avg_interval': np.mean(intervals) if intervals else 0,
                'avg_duration': avg_duration
            },
            'anomalies': anomalies,
            'is_suspicious': len(anomalies) > 0
        }
```

*성능 목표*:
- 깜빡임 검출 정확도: 96% 이상
- 이상 패턴 탐지 정확도: 94% 이상
- 처리 시간: 30초 영상 기준 5초 이내

#### 2단계: 멀티모달 AI 융합 프레임워크

**1) LangGraph 기반 워크플로우 오케스트레이션**

*아키텍처*:
```
                    ┌─────────────┐
                    │   입력      │
                    │ Video/Audio │
                    └──────┬──────┘
                           ↓
                    ┌──────────────┐
                    │ Preprocess   │
                    │ Node         │
                    └──────┬───────┘
                           ↓
                  [Media Type Router]
              ┌─────────┼─────────┐
              ↓         ↓         ↓
         ┌────────┐ ┌────────┐ ┌────────┐
         │Visual  │ │Audio   │ │Bio     │
         │Agent   │ │Agent   │ │Agent   │
         └────┬───┘ └────┬───┘ └────┬───┘
              │          │          │
              └──────────┼──────────┘
                         ↓
                  ┌──────────────┐
                  │ Fusion Node  │
                  │ (가중 평균)   │
                  └──────┬───────┘
                         ↓
                  ┌──────────────┐
                  │ XAI Node     │
                  │ (설명 생성)   │
                  └──────┬───────┘
                         ↓
                  ┌──────────────┐
                  │ Verdict Node │
                  │ (최종 판정)   │
                  └──────────────┘
```

*구현 코드*:
```python
from langgraph.graph import StateGraph, END
from typing import TypedDict, Literal

class DetectionState(TypedDict):
    media_path: str
    media_type: Literal["video", "audio", "image"]
    frames: list
    audio_data: dict

    # 분석 결과
    visual_result: dict
    audio_result: dict
    biological_result: dict

    # 융합 및 판정
    fusion_scores: dict
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float
    evidence: list
    explanation: str

    # 감사 로그
    audit_log: list

def build_detection_workflow():
    workflow = StateGraph(DetectionState)

    # 노드 정의
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("visual_agent", visual_analysis_node)
    workflow.add_node("audio_agent", audio_analysis_node)
    workflow.add_node("bio_agent", biological_analysis_node)
    workflow.add_node("fusion", fusion_node)
    workflow.add_node("xai", xai_explanation_node)
    workflow.add_node("verdict", verdict_node)

    # 조건부 라우팅
    workflow.set_entry_point("preprocess")
    workflow.add_conditional_edges(
        "preprocess",
        route_by_media_type,
        {
            "video": ["visual_agent", "audio_agent", "bio_agent"],
            "audio": ["audio_agent"],
            "image": ["visual_agent"]
        }
    )

    # 병렬 처리 후 융합
    workflow.add_edge(["visual_agent", "audio_agent", "bio_agent"], "fusion")
    workflow.add_edge("fusion", "xai")
    workflow.add_edge("xai", "verdict")
    workflow.add_edge("verdict", END)

    return workflow.compile()
```

**2) 모달리티별 전문 에이전트**

*Visual Agent*:
- VLM(llava-next:34b) 기반 시각적 아티팩트 탐지
- 주파수 도메인 분석 (GAN fingerprint)
- 압축 아티팩트 검출 (DCT 분석)
- 시간적 일관성 검증

*Audio Agent*:
- MFCC 기반 합성 음성 탐지
- Zero-Crossing Rate 분석
- 스펙트럼 중심 주파수 분석
- 화자 일관성 검증 (Resemblyzer)

*Biological Agent*:
- rPPG 심박 추출 및 검증
- 눈 깜빡임 패턴 분석
- 생리학적 유효성 종합 판정

**3) 멀티모달 융합 전략**

*가중 평균 방식*:
```python
def multimodal_fusion(visual_score, audio_score, bio_score, media_type):
    """
    멀티모달 점수 융합

    Args:
        visual_score: 0~1 (1에 가까울수록 fake)
        audio_score: 0~1
        bio_score: 0~1
        media_type: "video", "audio", "image"

    Returns:
        final_score: 0~1
    """
    # 가중치 설정 (경험적으로 최적화됨)
    weights = {
        "visual": 0.30,
        "audio": 0.20,
        "biological": 0.35,
        "av_sync": 0.15  # A/V 동기화 검증
    }

    # 미디어 타입별 가용 모달리티
    available_modalities = []
    scores = {}

    if media_type == "video":
        available_modalities = ["visual", "audio", "biological", "av_sync"]
        scores = {
            "visual": visual_score,
            "audio": audio_score,
            "biological": bio_score,
            "av_sync": av_sync_score
        }
    elif media_type == "audio":
        available_modalities = ["audio"]
        scores = {"audio": audio_score}
    elif media_type == "image":
        available_modalities = ["visual"]
        scores = {"visual": visual_score}

    # 가중 평균 계산
    total_weight = sum(weights[m] for m in available_modalities)
    final_score = sum(
        weights[m] * scores[m] for m in available_modalities
    ) / total_weight

    # 일관성 검증: 모달리티 간 점수 차이가 크면 신뢰도 하락
    if len(scores) >= 2:
        score_variance = np.var(list(scores.values()))
        if score_variance > 0.15:  # 높은 불일치
            confidence_penalty = 0.1
        else:
            confidence_penalty = 0
    else:
        confidence_penalty = 0

    return {
        "final_score": final_score,
        "confidence": 1.0 - confidence_penalty,
        "individual_scores": scores,
        "weights_used": {m: weights[m] for m in available_modalities}
    }
```

#### 3단계: 설명 가능 AI(XAI) 모듈

**1) Ollama 로컬 LLM 기반 설명 생성**

*프롬프트 엔지니어링*:
```python
def generate_xai_explanation(detection_state):
    """
    LLM을 활용한 판정 설명 생성
    """
    # 증거 수집
    evidence_list = []

    # 생체신호 증거
    if detection_state['biological_result']['is_suspicious']:
        for anomaly in detection_state['biological_result']['anomalies']:
            evidence_list.append({
                'category': 'biological',
                'severity': anomaly['severity'],
                'finding': anomaly['description'],
                'confidence': anomaly['confidence']
            })

    # 시각적 증거
    if detection_state['visual_result']['is_suspicious']:
        evidence_list.append({
            'category': 'visual',
            'severity': 'MEDIUM',
            'finding': f"영상 품질 저하 감지 (Laplacian={detection_state['visual_result']['laplacian']:.1f})",
            'confidence': 0.78
        })

    # 오디오 증거
    if detection_state['audio_result']['is_suspicious']:
        evidence_list.append({
            'category': 'audio',
            'severity': 'MEDIUM',
            'finding': f"합성 음성 특징 감지 (MFCC std={detection_state['audio_result']['mfcc_std']:.2f})",
            'confidence': 0.72
        })

    # LLM 프롬프트 구성
    prompt = f"""
당신은 딥페이크 탐지 전문가입니다. 다음 분석 결과를 바탕으로 일반인도 이해할 수 있는 설명을 작성하세요.

[분석 결과]
- 최종 판정: {detection_state['verdict']}
- 신뢰도: {detection_state['confidence']:.1%}
- 융합 점수: {detection_state['fusion_scores']['final']:.3f}

[발견된 증거]
{format_evidence(evidence_list)}

[요구사항]
1. 가장 결정적인 증거를 먼저 언급
2. 전문 용어는 쉬운 설명과 함께 제공
3. 확실한 것과 불확실한 것을 명확히 구분
4. 3-5문장으로 간결하게 작성
5. "~것으로 판단됩니다" 등 문어체 사용

[AI 기본법 제15조 준수]
이 판정은 AI 시스템에 의해 자동으로 생성되었으며, 최종 결정은 인간 검토자의 확인을 거쳐야 합니다.
"""

    # Ollama LLM 호출
    llm = get_korean_llm()  # Qwen2.5:72b
    explanation = llm.invoke(prompt)

    return explanation
```

*출력 예시*:
```
[판정] FAKE (신뢰도 87.3%)

[주요 근거]
1. [CRITICAL] 영상 전체에 걸쳐 눈 깜빡임이 전혀 감지되지 않았습니다.
   정상적인 사람은 분당 15-20회 깜빡이는데, 이 영상에서는 0회입니다.

2. [HIGH] 심박 신호(rPPG)의 품질이 매우 낮습니다(SNR: -3.45dB).
   진짜 영상은 통상 -2.0dB 이상의 값을 보입니다.

3. [MEDIUM] 영상 품질이 일반적인 수준보다 낮아 압축 또는 재합성
   과정을 거쳤을 가능성이 있습니다(라플라시안 분산: 45.2).

종합적으로, 생리학적으로 불가능한 특징들이 다수 발견되어 합성
영상일 가능성이 매우 높은 것으로 판단됩니다.

※ 이 판정은 AI 시스템에 의해 자동 생성되었으며, 중요한 결정에
활용하기 전 반드시 전문가의 검토를 거쳐야 합니다. (AI 기본법 제15조)
```

**2) 증거 체인(Evidence Chain) 구성**

```python
class EvidenceChain:
    """
    법정 증거로 활용 가능한 증거 체인 구성
    """
    def __init__(self):
        self.chain = []

    def add_evidence(self, evidence):
        self.chain.append({
            'timestamp': datetime.now().isoformat(),
            'category': evidence['category'],
            'severity': evidence['severity'],
            'finding': evidence['finding'],
            'confidence': evidence['confidence'],
            'method': evidence['method'],  # 탐지 알고리즘
            'raw_data': evidence['raw_data']  # 원본 측정값
        })

    def get_admissible_evidence(self, min_confidence=0.7):
        """
        법적 신뢰성 기준을 충족하는 증거만 반환
        """
        return [
            e for e in self.chain
            if e['confidence'] >= min_confidence
        ]

    def export_for_audit(self):
        """
        감사 추적용 JSON 내보내기
        """
        return {
            'evidence_chain_id': str(uuid.uuid4()),
            'generated_at': datetime.now().isoformat(),
            'total_evidence_count': len(self.chain),
            'admissible_count': len(self.get_admissible_evidence()),
            'evidence_items': self.chain
        }
```

#### 4단계: AI 기본법 준수 체계

**1) 감사 로그 자동 생성**

```python
class AuditLogger:
    """
    AI 기본법 제15조 준수를 위한 감사 로그
    """
    def __init__(self):
        self.log_dir = Path("logs/audit")
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def log_detection(self, detection_result):
        log_entry = {
            # 기본 정보
            'timestamp': datetime.now().isoformat(),
            'detection_id': str(uuid.uuid4()),

            # 입력 정보 (개인정보 제외)
            'input': {
                'media_type': detection_result['media_type'],
                'file_hash': hashlib.sha256(
                    open(detection_result['media_path'], 'rb').read()
                ).hexdigest(),
                'duration_sec': detection_result['duration'],
                'resolution': detection_result['resolution']
            },

            # 모델 정보
            'models_used': {
                'biological': 'rPPG_v1.2 + Blink_v1.1',
                'visual': 'VLM_llava-next:34b + OpenCV_4.10',
                'audio': 'MFCC_librosa_0.10 + Resemblyzer_0.1',
                'fusion': 'LangGraph_0.2.50',
                'xai': 'Ollama_qwen2.5:72b'
            },

            # 판정 결과
            'verdict': {
                'decision': detection_result['verdict'],
                'confidence': detection_result['confidence'],
                'final_score': detection_result['fusion_scores']['final']
            },

            # 증거
            'evidence_count': len(detection_result['evidence']),
            'high_severity_count': len([
                e for e in detection_result['evidence']
                if e['severity'] in ['CRITICAL', 'HIGH']
            ]),

            # 처리 시간
            'processing_time_ms': detection_result['processing_time_ms'],

            # 위험도 평가
            'risk_assessment': self.assess_risk(detection_result),

            # 인간 검토 필요 여부
            'human_review_required': self.need_human_review(detection_result)
        }

        # 일별 로그 파일에 추가
        log_file = self.log_dir / f"audit_{datetime.now().strftime('%Y%m%d')}.jsonl"
        with open(log_file, 'a') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')

        return log_entry

    def assess_risk(self, result):
        """위험도 평가 (HIGH/MEDIUM/LOW)"""
        if result['verdict'] == 'FAKE' and result['confidence'] > 0.85:
            return 'HIGH'
        elif result['verdict'] == 'UNCERTAIN':
            return 'MEDIUM'
        else:
            return 'LOW'

    def need_human_review(self, result):
        """인간 검토 필요 여부 판단"""
        # 1. 불확실한 판정
        if result['verdict'] == 'UNCERTAIN':
            return True
        # 2. 신뢰도가 낮은 판정
        if result['confidence'] < 0.75:
            return True
        # 3. 중대한 결정이 예상되는 경우 (추후 확장)
        return False

    def generate_compliance_report(self, date_str):
        """일일 준수 보고서 생성"""
        log_file = self.log_dir / f"audit_{date_str}.jsonl"
        if not log_file.exists():
            return None

        logs = []
        with open(log_file, 'r') as f:
            for line in f:
                logs.append(json.loads(line))

        return {
            'date': date_str,
            'total_detections': len(logs),
            'verdicts': {
                'FAKE': len([l for l in logs if l['verdict']['decision'] == 'FAKE']),
                'REAL': len([l for l in logs if l['verdict']['decision'] == 'REAL']),
                'UNCERTAIN': len([l for l in logs if l['verdict']['decision'] == 'UNCERTAIN'])
            },
            'avg_confidence': np.mean([l['verdict']['confidence'] for l in logs]),
            'human_review_required': len([l for l in logs if l['human_review_required']]),
            'high_risk_cases': len([l for l in logs if l['risk_assessment'] == 'HIGH']),
            'avg_processing_time_ms': np.mean([l['processing_time_ms'] for l in logs])
        }
```

**2) 프라이버시 보장 아키텍처**

*원칙*:
1. **로컬 처리 우선**: 모든 AI 추론을 Ollama 로컬 LLM/VLM으로 처리
2. **데이터 최소화**: 판정에 불필요한 정보는 수집하지 않음
3. **익명화**: 감사 로그에는 파일 해시만 기록, 원본 파일명/경로 제외
4. **즉시 삭제**: 분석 완료 후 임시 파일 즉시 삭제

*구현*:
```python
class PrivacyPreservingPipeline:
    """
    개인정보 보호를 보장하는 처리 파이프라인
    """
    def __init__(self):
        self.temp_dir = Path("temp")
        self.temp_dir.mkdir(exist_ok=True)

    async def process(self, media_file):
        temp_file = None
        try:
            # 1. 임시 디렉터리에 복사 (원본 보존)
            temp_file = self.temp_dir / f"{uuid.uuid4()}.tmp"
            shutil.copy(media_file, temp_file)

            # 2. 메타데이터 제거 (EXIF, GPS 등)
            self.remove_metadata(temp_file)

            # 3. 로컬 분석 수행 (외부 전송 없음)
            result = await self.analyze_local(temp_file)

            # 4. 민감 정보 마스킹
            result = self.mask_sensitive_info(result)

            return result

        finally:
            # 5. 임시 파일 즉시 삭제
            if temp_file and temp_file.exists():
                temp_file.unlink()

    def mask_sensitive_info(self, result):
        """민감 정보 마스킹"""
        # 얼굴 이미지 제거
        if 'face_images' in result:
            del result['face_images']

        # 파일 경로 해시화
        if 'media_path' in result:
            result['media_path'] = hashlib.sha256(
                result['media_path'].encode()
            ).hexdigest()[:16]

        return result
```

## 2.4 연구개발과제의 수행일정 및 주요 결과물

### 2.4.1 연구개발 일정 (Gantt Chart)

#### 1차년도 (2026.04 ~ 2026.12, 9개월)

| 월 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|----|---|---|---|---|---|---|----|----|----|
| **생체신호 탐지 고도화** | ■ | ■ | ■ |  |  |  |  |  |  |
| rPPG 알고리즘 개선 | ■ | ■ |  |  |  |  |  |  |  |
| 눈 깜빡임 분석 고도화 | ■ | ■ | ■ |  |  |  |  |  |  |
| **멀티모달 AI 통합** |  | ■ | ■ | ■ | ■ |  |  |  |  |
| LangGraph 워크플로우 |  | ■ | ■ |  |  |  |  |  |  |
| 에이전트 통합 |  |  | ■ | ■ |  |  |  |  |  |
| 융합 알고리즘 개발 |  |  |  | ■ | ■ |  |  |  |  |
| **XAI 모듈 개발** |  |  |  | ■ | ■ | ■ |  |  |  |
| LLM 설명 생성 |  |  |  | ■ | ■ |  |  |  |  |
| 증거 체인 구성 |  |  |  |  | ■ | ■ |  |  |  |
| **AI 기본법 준수** |  |  |  |  |  | ■ | ■ |  |  |
| 감사 로그 시스템 |  |  |  |  |  | ■ |  |  |  |
| 프라이버시 보장 체계 |  |  |  |  |  | ■ | ■ |  |  |
| **PoC 구축 및 검증** |  |  |  |  |  |  | ■ | ■ | ■ |
| 금융기관 PoC |  |  |  |  |  |  | ■ | ■ |  |
| 공공기관 PoC |  |  |  |  |  |  |  | ■ | ■ |
| 미디어 기업 PoC |  |  |  |  |  |  |  | ■ | ■ |
| **문서화 및 IP** |  |  |  |  |  |  |  | ■ | ■ |
| 특허 출원 (2건) |  |  | ●|  |  |  |  | ● |  |
| 논문 발표 (2편) |  |  |  |  |  | ● |  |  | ● |
| 1차년도 보고서 |  |  |  |  |  |  |  |  | ● |

#### 2차년도 (2027.01 ~ 2027.12, 12개월)

| 월 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|----|---|---|---|---|---|---|---|---|---|----|----|----|
| **실시간 스트리밍 탐지** | ■ | ■ | ■ |  |  |  |  |  |  |  |  |  |
| 슬라이딩 윈도우 구현 | ■ | ■ |  |  |  |  |  |  |  |  |  |  |
| 지연시간 최적화 |  | ■ | ■ |  |  |  |  |  |  |  |  |  |
| **Edge/Mobile 최적화** |  |  | ■ | ■ | ■ |  |  |  |  |  |  |  |
| ONNX 변환 및 양자화 |  |  | ■ | ■ |  |  |  |  |  |  |  |  |
| 모바일 앱 개발 |  |  |  | ■ | ■ |  |  |  |  |  |  |  |
| **Few-shot Learning** |  |  |  |  | ■ | ■ | ■ |  |  |  |  |  |
| Prototypical Networks |  |  |  |  | ■ | ■ |  |  |  |  |  |  |
| 온라인 학습 기능 |  |  |  |  |  | ■ | ■ |  |  |  |  |  |
| **앙상블 & 일반화** |  |  |  |  |  |  | ■ | ■ | ■ |  |  |  |
| 모델 앙상블 |  |  |  |  |  |  | ■ | ■ |  |  |  |  |
| Cross-dataset 검증 |  |  |  |  |  |  |  | ■ | ■ |  |  |  |
| **파일럿 확대** |  |  |  |  |  |  |  | ■ | ■ | ■ | ■ |  |
| 5개 기관 파일럿 |  |  |  |  |  |  |  | ■ | ■ | ■ | ■ |  |
| SaaS 서비스 구축 |  |  |  |  |  |  |  |  | ■ | ■ |  |  |
| **상용화 준비** |  |  |  |  |  |  |  |  |  | ■ | ■ | ■ |
| v1.0 제품 출시 |  |  |  |  |  |  |  |  |  | ● |  |  |
| 기술이전 |  |  |  |  |  |  |  |  |  |  | ● |  |
| 최종 보고서 |  |  |  |  |  |  |  |  |  |  |  | ● |

### 2.4.2 단계별 주요 결과물

#### 1차년도 결과물

| 구분 | 결과물 | 상세 내용 | 완성 시기 |
|------|--------|----------|----------|
| **기술 개발** | 딥페이크 탐지 엔진 v1.0 | • 생체신호 기반 탐지<br>• 멀티모달 융합<br>• XAI 설명 생성 | 2026.12 |
| **PoC** | 금융기관 PoC 보고서 | • 보이스피싱 탐지 적용<br>• 실제 업무 환경 검증 | 2026.11 |
| | 공공기관 PoC 보고서 | • 민원 영상 진위 확인<br>• AI 기본법 준수 검증 | 2026.12 |
| | 미디어 기업 PoC 보고서 | • 뉴스 영상 팩트체크<br>• 실시간 처리 성능 검증 | 2026.12 |
| **지식재산권** | 특허 출원 (2건) | 1. 생체신호 기반 딥페이크 탐지 방법<br>2. 멀티모달 융합 알고리즘 | 2026.06<br>2026.11 |
| **논문/발표** | 국내 학술대회 발표 | • 한국정보과학회 (KSC)<br>• 한국정보보호학회 (CISC) | 2026.09<br>2026.12 |
| **문서** | 기술 문서 | • 시스템 아키텍처 문서<br>• API 명세서<br>• 사용자 매뉴얼 | 2026.12 |
| | 1차년도 연구보고서 | • 연구 수행 내용 종합<br>• 성능 평가 결과<br>• 2차년도 계획 | 2026.12 |

#### 2차년도 결과물

| 구분 | 결과물 | 상세 내용 | 완성 시기 |
|------|--------|----------|----------|
| **상용 제품** | v1.0 정식 출시 | • 실시간 스트리밍 탐지<br>• Edge/Mobile 지원<br>• SaaS 서비스 | 2027.10 |
| **파일럿** | 5개 기관 파일럿 완료 | • 금융 2개, 공공 2개, 미디어 1개<br>• 각 기관별 맞춤 구축<br>• 사용자 만족도 조사 | 2027.11 |
| **기술이전** | 기술이전 계약 체결 | • 대상: 보안 솔루션 기업<br>• 기술: 생체신호 탐지 엔진<br>• 금액: 5억원 이상 | 2027.11 |
| **지식재산권** | 특허 출원 (1건 추가) | 3. Few-shot learning 기반 신속 적응 방법 | 2027.07 |
| **논문/발표** | SCI급 국제 논문 (2편) | • IEEE Transactions on Information Forensics and Security<br>• ACM Computing Surveys | 2027.06<br>2027.10 |
| **데이터셋** | 자체 구축 데이터셋 공개 | • 한국인 대상 1,000개 샘플<br>• 연구 커뮤니티에 공개 | 2027.12 |
| **문서** | 최종 연구보고서 | • 전체 연구 수행 내용<br>• 목표 달성도 평가<br>• 후속 R&D 제안 | 2027.12 |
| **사업화** | 사업화 실적 | • 매출액: 10억원<br>• 계약 건수: 15건<br>• 고용 창출: 5명 | 2027.12 |

### 2.4.3 기술 이전 및 성과 확산 계획

**1) 논문 게재 계획**

*국내 학술대회* (1차년도):
1. **한국정보과학회 (KSC 2026)**
   - 제목: "생체신호 기반 멀티모달 딥페이크 탐지 시스템"
   - 발표 형식: 구두 발표 + 포스터
   - 목표: 우수논문상 수상

2. **한국정보보호학회 (CISC 2026)**
   - 제목: "설명 가능한 AI를 활용한 신뢰 가능한 딥페이크 판정"
   - 발표 형식: 초청 강연
   - 목표: 학계 및 산업계 네트워킹

*국제 저널* (2차년도):
1. **IEEE Transactions on Information Forensics and Security (IF: 6.8)**
   - 제목: "Multimodal Deepfake Detection with Biological Signal Analysis and Explainable AI"
   - 투고 시기: 2027.03
   - 예상 게재: 2027.06

2. **ACM Computing Surveys (IF: 10.3)**
   - 제목: "A Comprehensive Survey on Deepfake Detection: From Artifacts to Biometrics"
   - 투고 시기: 2027.07
   - 예상 게재: 2027.10

**2) 특허 출원 계획**

| 번호 | 특허명 | 출원 시기 | 주요 청구항 |
|------|--------|----------|------------|
| 1 | 원격 광용적맥파를 이용한 딥페이크 영상 탐지 방법 및 시스템 | 2026.06 | • rPPG 신호 추출 알고리즘<br>• SNR 기반 진위 판정 방법<br>• 저해상도 영상 대응 기술 |
| 2 | 멀티모달 융합 기반 합성 미디어 탐지 방법 | 2026.11 | • 가중 평균 융합 알고리즘<br>• 모달리티 일관성 검증<br>• 적응형 가중치 조정 |
| 3 | Few-shot learning 기반 신규 딥페이크 유형 적응 방법 | 2027.07 | • Prototypical Network 구조<br>• 온라인 메타 학습<br>• Zero-day 공격 대응 |

**3) 오픈소스 기여**

과제 종료 후 다음 컴포넌트를 오픈소스로 공개 예정:
- 생체신호 탐지 엔진 (Apache 2.0 라이선스)
- 자체 구축 벤치마크 데이터셋
- 평가 스크립트 및 베이스라인 모델

GitHub 저장소: `https://github.com/[주관기관]/multimodal-deepfake-detection`

**4) 기술 세미나 및 워크샵**

- **2026.09**: "생성형 AI 시대의 딥페이크 대응 전략" (정보통신기획평가원 주최)
- **2027.03**: "금융권 딥페이크 방어 사례" (금융보안원 주최)
- **2027.06**: "AI 기본법 준수 가이드라인" (한국인터넷진흥원 주최)
- **2027.11**: "딥페이크 탐지 기술 상용화 로드맵" (자체 주최)

---


# 3. 연구개발과제의 추진전략·방법 및 추진체계

## 3.1 연구개발과제의 추진전략·방법

### 3.1.1 기술 개발 전략

#### 1) Agile 기반 반복 개발 방법론

본 과제는 빠르게 변화하는 딥페이크 생성 기술에 신속하게 대응하기 위해 **Agile 방법론**을 채택한다.

**Sprint 구성** (2주 단위):
```
Sprint 1-3 (1.5개월): 생체신호 탐지 엔진 MVP
 ├─ Sprint 1: rPPG 알고리즘 프로토타입
 ├─ Sprint 2: 눈 깜빡임 분석 프로토타입
 └─ Sprint 3: 통합 및 성능 최적화

Sprint 4-7 (2개월): 멀티모달 AI 프레임워크
 ├─ Sprint 4: LangGraph 워크플로우 구축
 ├─ Sprint 5: Visual/Audio Agent 개발
 ├─ Sprint 6: Biological Agent 통합
 └─ Sprint 7: 융합 알고리즘 구현

Sprint 8-10 (1.5개월): XAI 및 AI 기본법 준수
 ├─ Sprint 8: Ollama LLM 통합 및 설명 생성
 ├─ Sprint 9: 감사 로그 시스템 구축
 └─ Sprint 10: 프라이버시 보장 체계 완성

Sprint 11-14 (2개월): PoC 및 검증
 ├─ Sprint 11-12: 금융/공공/미디어 PoC 구축
 ├─ Sprint 13: 사용자 피드백 수집 및 개선
 └─ Sprint 14: 1차년도 정리 및 보고서 작성
```

**Daily Stand-up Meeting**:
- 시간: 매일 오전 10시, 15분
- 참석자: 전체 개발팀
- 내용: 어제 한 일 / 오늘 할 일 / 장애 요인

**Sprint Review & Retrospective**:
- 주기: 매 2주 Sprint 종료 시
- 참석자: 개발팀 + 참여기관 책임자 + 자문위원
- 목적: 진행 상황 점검 및 다음 Sprint 계획 수립

#### 2) TDD (Test-Driven Development) 적용

모든 핵심 모듈은 테스트 주도 개발 방식으로 구현하여 코드 품질과 안정성을 보장한다.

**테스트 커버리지 목표**:
- 단위 테스트 (Unit Test): 90% 이상
- 통합 테스트 (Integration Test): 85% 이상
- E2E 테스트 (End-to-End): 주요 시나리오 100%

**테스트 자동화**:
```yaml
# CI/CD 파이프라인 (GitHub Actions)
name: DeepFake Detection CI/CD

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout code
        uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10'

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run unit tests
        run: pytest tests/unit --cov=src --cov-report=xml

      - name: Run integration tests
        run: pytest tests/integration

      - name: Check code quality
        run: |
          flake8 src/
          black --check src/
          mypy src/

      - name: Upload coverage
        uses: codecov/codecov-action@v3
```

#### 3) 벤치마크 기반 성능 검증

세계적으로 인정받는 공개 데이터셋을 활용하여 객관적 성능 검증을 수행한다.

**주요 벤치마크 데이터셋**:

| 데이터셋 | 규모 | 조작 기법 | 목표 정확도 |
|---------|------|----------|------------|
| **FaceForensics++** | 1,000개 비디오 | Deepfakes, Face2Face, FaceSwap, NeuralTextures | 92% 이상 |
| **Celeb-DF** | 590개 비디오 | 고품질 딥페이크 | 88% 이상 |
| **DFDC (Preview)** | 5,000개 비디오 | 다양한 생성 기법 혼합 | 85% 이상 |
| **자체 구축** | 1,000개 샘플 | 한국인 대상, 최신 기법 | 90% 이상 |

**평가 지표**:
- Accuracy, Precision, Recall, F1-Score
- ROC-AUC, PR-AUC
- EER (Equal Error Rate)
- 처리 시간 (Latency)

#### 4) 사용자 중심 설계 (User-Centered Design)

PoC 단계부터 실제 사용자의 피드백을 적극 반영하여 실용성을 극대화한다.

**사용자 페르소나**:

1. **금융기관 보안 담당자** (40대 남성, 10년 경력)
   - 니즈: 보이스피싱 의심 통화 빠른 판정
   - 요구사항: 3분 이내 결과, 명확한 근거 제시
   - Pain Point: 기존 시스템의 높은 오탐률 (30%)

2. **공공기관 민원 담당자** (30대 여성, 5년 경력)
   - 니즈: 민원 영상의 진위 확인
   - 요구사항: 쉬운 조작, 한국어 설명
   - Pain Point: 복잡한 기술 용어 이해 어려움

3. **미디어 팩트체커** (35세 여성, 8년 경력)
   - 니즈: 뉴스 영상의 신속한 검증
   - 요구사항: 실시간 처리, 배치 분석 가능
   - Pain Point: 분석 시간이 너무 오래 걸림 (평균 10분)

**사용성 테스트 계획**:
- 1차 (6개월): 알파 테스트 (내부 사용자 5명)
- 2차 (9개월): 베타 테스트 (PoC 기관 15명)
- 3차 (15개월): 파일럿 사용자 테스트 (50명)
- 목표: SUS(System Usability Scale) 점수 75점 이상

### 3.1.2 산학연 협력 전략

#### 1) 역할 분담

**주관연구개발기관 (중소기업)**:
- 전체 프로젝트 관리 및 총괄
- 상용 제품 개발 및 사업화
- PoC 구축 및 고객 지원
- 기술 마케팅 및 영업

**공동연구개발기관 (대학)**:
- 생체신호 분석 알고리즘 연구
- Few-shot learning 모델 개발
- 벤치마크 데이터셋 구축
- 논문 작성 및 학술 발표

**공동연구개발기관 (연구소)**:
- 멀티모달 융합 알고리즘 연구
- XAI 모듈 설계
- 성능 평가 및 검증
- 표준화 및 정책 연구

#### 2) 지식 공유 체계

**주간 기술 미팅**:
- 시간: 매주 수요일 오후 3시
- 참석: 전체 참여기관 연구책임자 + 주요 연구원
- 방식: Zoom 화상회의 + 대면 (월 1회)
- 내용: 진행 상황 공유, 기술 이슈 해결, 다음 주 계획

**월간 운영위원회**:
- 시간: 매월 마지막 주 금요일
- 참석: 각 기관 기관장 + 연구책임자
- 내용: 전체 진행도 점검, 예산 집행 현황, 주요 의사결정

**기술 문서 공유 플랫폼**:
- GitHub (코드 + 문서)
- Notion (회의록, 기술 노트)
- Slack (실시간 커뮤니케이션)

#### 3) 인력 교류 프로그램

**연구원 파견**:
- 대학 → 기업: 석·박사 과정 학생 2명, 주 3일 근무
- 연구소 → 기업: 선임 연구원 1명, 주 2일 자문
- 목적: 연구 성과의 신속한 기술 이전

**공동 세미나**:
- 주기: 분기별 1회
- 주제: 최신 딥페이크 기술 동향, 탐지 기술 발전 방향
- 외부 전문가 초청 강연

### 3.1.3 위험 관리 전략

#### 1) 기술적 위험 및 대응 방안

| 위험 요인 | 발생 가능성 | 영향도 | 대응 방안 |
|----------|------------|--------|----------|
| **생체신호 추출 실패** (저해상도, 조명 변화) | 중 | 고 | • 다중 ROI 활용<br>• 적응형 밴드패스 필터<br>• 보조 특징 추가 (얼굴 텍스처 등) |
| **새로운 딥페이크 기법 출현** | 고 | 중 | • Few-shot learning 기반 신속 적응<br>• 앙상블 모델 운영<br>• 지속적 데이터셋 업데이트 |
| **LLM 설명 품질 저하** | 중 | 중 | • 프롬프트 엔지니어링 고도화<br>• 다중 LLM 활용 및 비교<br>• 인간 검토자 피드백 반영 |
| **실시간 처리 성능 미달** | 중 | 고 | • ONNX 양자화 적용<br>• GPU 가속 최적화<br>• 경량 모델 옵션 제공 |

#### 2) 사업화 위험 및 대응 방안

| 위험 요인 | 발생 가능성 | 영향도 | 대응 방안 |
|----------|------------|--------|----------|
| **시장 진입 지연** | 중 | 고 | • PoC 단계부터 고객 확보<br>• 선제적 기술 마케팅<br>• 정부 조달 시장 우선 공략 |
| **경쟁사 기술 앞서감** | 중 | 중 | • 독자 기술(생체신호) 강화<br>• 특허 포트폴리오 구축<br>• 전략적 제휴 추진 |
| **규제 변화** | 중 | 중 | • AI 기본법 준수 체계 구축<br>• 정책 당국과 긴밀 협력<br>• 규제 샌드박스 활용 |

#### 3) 프로젝트 관리 위험 및 대응 방안

| 위험 요인 | 발생 가능성 | 영향도 | 대응 방안 |
|----------|------------|--------|----------|
| **핵심 인력 이탈** | 중 | 고 | • 장기 계약 체결<br>• 성과급 인센티브<br>• 지식 문서화 의무화 |
| **기관 간 협력 문제** | 저 | 중 | • 명확한 역할 분담<br>• 정기적 소통 채널<br>• 갈등 조정 절차 마련 |
| **예산 초과** | 중 | 중 | • 월별 예산 모니터링<br>• 우선순위 기반 자원 배분<br>• 예비비 10% 확보 |

## 3.2 연구개발과제의 추진체계

### 3.2.1 조직 구성

```
                 ┌─────────────────────┐
                 │  과제 총괄 책임자   │
                 │  (주관기관 대표)    │
                 └──────────┬──────────┘
                            │
        ┌───────────────────┼───────────────────┐
        │                   │                   │
┌───────▼────────┐  ┌───────▼────────┐  ┌──────▼─────────┐
│ 주관연구개발기관│  │공동연구개발기관│  │공동연구개발기관 │
│   (중소기업)    │  │    (대학)      │  │   (연구소)      │
└───────┬────────┘  └───────┬────────┘  └──────┬─────────┘
        │                   │                   │
    ┌───┴───┬───────┐   ┌───┴───┬───────┐  ┌───┴───┬───────┐
    │       │       │   │       │       │  │       │       │
 ┌──▼─┐ ┌──▼─┐ ┌──▼─┐ ┌──▼─┐ ┌──▼─┐ ┌──▼─┐ ┌──▼─┐ ┌──▼─┐
 │개발팀│ │PoC팀│ │영업팀│ │연구팀│ │학생팀│ │인턴팀│ │분석팀│ │평가팀│
 └────┘ └────┘ └────┘ └────┘ └────┘ └────┘ └────┘ └────┘
```

### 3.2.2 인력 구성

#### 주관연구개발기관 (중소기업)

| 역할 | 인원 | 주요 책임 | 참여율 |
|------|------|----------|--------|
| **과제 총괄 책임자** | 1명 | • 전체 프로젝트 총괄<br>• 대외 협력 및 사업화<br>• 예산 및 일정 관리 | 30% |
| **기술 총괄** | 1명 | • 기술 개발 총괄<br>• 아키텍처 설계<br>• 코드 리뷰 | 80% |
| **선임 개발자** | 2명 | • 멀티모달 AI 개발<br>• LangGraph 워크플로우<br>• API 서버 개발 | 100% |
| **주임 개발자** | 3명 | • 생체신호 탐지 개발<br>• XAI 모듈 개발<br>• UI/UX 개발 | 100% |
| **PoC 엔지니어** | 2명 | • 고객사 현장 구축<br>• 기술 지원<br>• 사용자 교육 | 80% |
| **QA 엔지니어** | 1명 | • 테스트 자동화<br>• 품질 검증<br>• 버그 추적 | 100% |
| **신규 채용** | 3명 | • AI 엔지니어 2명<br>• 보안 전문가 1명 | 100% |
| **합계** | **13명** | | **평균 87%** |

#### 공동연구개발기관 (대학)

| 역할 | 인원 | 주요 책임 | 참여율 |
|------|------|----------|--------|
| **공동연구책임자** | 1명 (교수) | • 생체신호 알고리즘 연구<br>• 학술 논문 작성<br>• 학생 지도 | 40% |
| **박사과정** | 2명 | • rPPG 알고리즘 개발<br>• 논문 작성<br>• 기업 파견 근무 | 80% |
| **석사과정** | 3명 | • 데이터셋 구축<br>• 실험 및 성능 평가<br>• 보조 연구 | 60% |
| **학부 인턴** | 2명 | • 데이터 라벨링<br>• 문헌 조사<br>• 실험 보조 | 40% |
| **합계** | **8명** | | **평균 58%** |

#### 공동연구개발기관 (연구소)

| 역할 | 인원 | 주요 책임 | 참여율 |
|------|------|----------|--------|
| **공동연구책임자** | 1명 | • 멀티모달 융합 연구<br>• 표준화 활동<br>• 정책 연구 | 50% |
| **선임 연구원** | 2명 | • XAI 모듈 설계<br>• 벤치마크 평가<br>• 기업 자문 | 70% |
| **연구원** | 2명 | • 성능 최적화<br>• 교차 검증<br>• 기술 문서 작성 | 60% |
| **합계** | **5명** | | **평균 62%** |

**전체 참여 인력**: 26명
**총 인건비 (정부지원)**: 약 350백만원 (2년간)

### 3.2.3 의사결정 체계

#### 1) 운영위원회 (Steering Committee)

**구성**:
- 위원장: 과제 총괄 책임자
- 위원: 각 참여기관 책임자 (3명)
- 간사: 주관기관 기술 총괄

**역할**:
- 주요 기술 방향 결정
- 예산 변경 승인
- 일정 조정 결정
- 참여기관 간 갈등 조정

**회의 주기**: 월 1회 (필요시 임시 소집)

#### 2) 기술자문위원회

**구성**:
- 위원장: 외부 전문가 (AI 보안 분야 석좌교수)
- 위원: 5명
  - AI 기술 전문가 (카이스트 교수)
  - 사이버보안 전문가 (국가보안기술연구소)
  - 법률 전문가 (AI 기본법 전문 변호사)
  - 산업 전문가 (금융보안원 팀장)
  - 표준화 전문가 (TTA 팀장)

**역할**:
- 기술 개발 방향 자문
- 성능 평가 검증
- 사업화 전략 조언
- 네트워킹 지원

**회의 주기**: 분기별 1회

#### 3) 일상 의사결정

```
신속 결정 (1일 이내)
  └─ 개발팀 내부 결정
     예: 코드 구현 방식, 라이브러리 선택 등

일반 결정 (3일 이내)
  └─ 기술 총괄 승인
     예: 기능 추가/삭제, 마일스톤 조정 등

중요 결정 (1주 이내)
  └─ 연구책임자 승인
     예: 아키텍처 변경, 인력 충원 등

주요 결정 (1개월 이내)
  └─ 운영위원회 심의
     예: 연구 방향 전환, 예산 재배분 등
```

### 3.2.4 품질 관리 체계

#### 1) 코드 품질 관리

**코딩 표준**:
- PEP 8 (Python) 준수
- Type Hints 필수 사용
- Docstring (Google 스타일)
- 최대 함수 길이: 50줄
- 최대 파일 길이: 500줄

**코드 리뷰 프로세스**:
```
개발자 작성
    ↓
자가 테스트 (Unit Test)
    ↓
Pull Request 생성
    ↓
동료 리뷰 (2명 이상 Approve 필요)
    ↓
CI/CD 자동 테스트 (pytest, flake8, mypy)
    ↓
기술 총괄 최종 승인
    ↓
Main 브랜치 병합
```

**정적 분석 도구**:
- pylint (코드 품질)
- mypy (타입 체킹)
- black (코드 포매팅)
- bandit (보안 취약점)

#### 2) 문서 품질 관리

**필수 문서**:
- README.md (프로젝트 개요)
- CONTRIBUTING.md (기여 가이드)
- API.md (API 명세서)
- ARCHITECTURE.md (시스템 아키텍처)
- CHANGELOG.md (변경 이력)

**문서 업데이트 정책**:
- 코드 변경 시 관련 문서 동시 업데이트 의무화
- 문서-코드 불일치 발견 시 즉시 수정
- 월말 문서 전수 검토

#### 3) 성능 모니터링

**지속적 벤치마킹**:
```python
# 자동화된 성능 테스트 (매일 실행)
class PerformanceBenchmark:
    def test_faceforensics_accuracy(self):
        """FaceForensics++ 데이터셋 정확도 테스트"""
        assert accuracy >= 0.90, f"목표 미달: {accuracy:.2%}"

    def test_celeb_df_accuracy(self):
        """Celeb-DF 데이터셋 정확도 테스트"""
        assert accuracy >= 0.85, f"목표 미달: {accuracy:.2%}"

    def test_processing_speed(self):
        """30초 비디오 처리 시간 테스트"""
        assert processing_time_sec <= 30, f"너무 느림: {processing_time_sec}초"

    def test_memory_usage(self):
        """메모리 사용량 테스트"""
        assert max_memory_mb <= 2500, f"메모리 초과: {max_memory_mb}MB"
```

**성능 대시보드**:
- Grafana를 활용한 실시간 모니터링
- 주요 지표: 정확도, 처리 시간, 메모리, CPU/GPU 사용률
- 이상 감지 시 Slack 자동 알림

### 3.2.5 지식재산권 관리

#### 1) 특허 관리 전략

**발명 발굴 프로세스**:
```
연구 개발 중 핵심 아이디어 도출
    ↓
발명신고서 작성 (개발자)
    ↓
특허성 검토 (기술 총괄 + 변리사)
    ↓
출원 여부 결정 (운영위원회)
    ↓
특허 출원 (변리사)
    ↓
출원 공개 후 기술 홍보
```

**특허 포트폴리오 전략**:
- **원천 특허** (1건): 생체신호 기반 딥페이크 탐지 기본 방법
- **응용 특허** (2건): 멀티모달 융합, Few-shot learning 적응
- **방어 특허** (선택): 경쟁사 견제 목적

**특허 권리 배분**:
- 주관기관: 60% (사업화 주도)
- 공동기관(대학): 30% (알고리즘 개발)
- 공동기관(연구소): 10% (자문 및 검증)

#### 2) 영업비밀 관리

**핵심 영업비밀**:
1. rPPG 신호 추출 알고리즘 상세 파라미터
2. 멀티모달 융합 가중치 최적화 방법
3. 생체신호 이상 징후 판정 임계값
4. 자체 구축 벤치마크 데이터셋

**보안 조치**:
- 접근 권한: Need-to-know 원칙
- 코드 저장소: Private GitHub (2FA 필수)
- 민감 코드: 암호화 저장
- 퇴사자: 보안 서약서 및 경업 금지 계약

#### 3) 오픈소스 전략

**공개 범위**:
- PoC용 데모 코드 (Apache 2.0)
- 벤치마크 평가 스크립트 (MIT)
- 데이터셋 일부 샘플 (CC BY-NC-SA 4.0)

**비공개 유지**:
- 상용 제품 핵심 엔진
- 고객 맞춤 최적화 코드
- 내부 운영 도구

---

# 4. 연구개발과제의 활용 방안 및 기대효과

## 4.1 연구개발성과의 활용방안

### 4.1.1 직접 활용 방안

#### 1) 금융권 보이스피싱 방어

**현황**:
- 2025년 보이스피싱 피해액: 3,400억원
- AI 음성 복제 사기 급증: 전년 대비 420% 증가
- 기존 탐지 시스템의 한계: 정확도 65%, 오탐률 30%

**적용 방안**:
```
[고객 콜센터 통합]
    전화 통화 발생
        ↓
    실시간 음성 녹음 (3초 버퍼)
        ↓
    딥페이크 탐지 시스템 분석
        ↓
    의심 판정 시 상담원 경고 알림
        ↓
    추가 본인 확인 절차 진행
```

**기대 효과**:
- 보이스피싱 피해 30% 감소 (연간 1,000억원 절감)
- 고객 신뢰도 향상 및 브랜드 이미지 개선
- 금융감독원 규제 대응 (AI 음성 사기 방지 의무화)

**도입 예정 기관**:
- 시중은행 3개 (국민은행, 신한은행, 하나은행 협의 중)
- 저축은행 5개
- 보험사 2개

#### 2) 공공기관 민원 영상 진위 확인

**현황**:
- 연간 민원 영상 접수: 약 50만 건
- 진위 논란 사례: 연 200건 이상
- 전문가 육안 검증: 건당 평균 2시간 소요

**적용 방안**:
```
[민원24 시스템 연계]
    민원인 영상 제출
        ↓
    자동 딥페이크 분석 (30초 이내)
        ↓
    [결과에 따른 분기]
        ├─ REAL (85%) → 즉시 접수 처리
        ├─ UNCERTAIN (10%) → 담당자 확인 후 처리
        └─ FAKE (5%) → 재제출 요청 + 경고
```

**기대 효과**:
- 민원 처리 시간 50% 단축 (시간당 인건비 절감)
- 허위 민원 80% 사전 차단
- 공무원 업무 부담 경감

**도입 예정 기관**:
- 행정안전부 민원24
- 지방자치단체 3개 (서울시, 경기도, 부산시)
- 경찰청 사이버수사대

#### 3) 미디어 기업 팩트체킹

**현황**:
- 가짜뉴스 영상: 일평균 500개 이상 유통 (추정)
- 언론사 팩트체크팀: 평균 3명 (부족)
- 검증 시간: 영상당 평균 30분

**적용 방안**:
```
[뉴스 편집 시스템 통합]
    외부 영상 입수 (SNS, 제보 등)
        ↓
    딥페이크 탐지 1차 스크리닝
        ↓
    [의심도에 따른 분기]
        ├─ 확실히 진짜 (70%) → 즉시 보도 가능
        ├─ 불확실 (20%) → 팩트체커 정밀 분석
        └─ 확실히 가짜 (10%) → 보도 금지 + 경고
```

**기대 효과**:
- 팩트체킹 속도 10배 향상 (30분 → 3분)
- 가짜뉴스 보도 사전 차단: 연 100건 이상
- 언론사 법적 리스크 감소

**도입 예정 기관**:
- 뉴스통신사 1개 (연합뉴스)
- 방송사 2개 (KBS, JTBC)
- 팩트체크 전문 기관 (SNU 팩트체크센터)

### 4.1.2 간접 활용 방안

#### 1) 소셜미디어 플랫폼 연계

**협력 대상**:
- 네이버 (블로그, 카페, 뉴스)
- 카카오 (카카오톡, 카카오스토리)
- 유튜브 (Google Korea)

**적용 방식**:
- API 연동을 통한 실시간 스크리닝
- 의심 콘텐츠 자동 플래깅
- 사용자 신고 지원 도구

**기대 효과**:
- 플랫폼 신뢰도 향상
- 이용자 보호 강화
- 법적 규제 선제 대응

#### 2) 사법기관 디지털 포렌식 지원

**협력 대상**:
- 대검찰청 디지털수사과
- 경찰청 사이버안전국
- 국가정보원

**적용 방식**:
- 수사 증거 진위 확인
- 법정 제출 감정 보고서 작성
- 수사관 교육 및 기술 이전

**기대 효과**:
- 디지털 증거 채택률 향상
- 수사 기간 단축 (평균 30% 절감)
- 오판 방지 및 억울한 피해자 구제

#### 3) 학술 연구 커뮤니티 기여

**활동 계획**:
- 자체 구축 데이터셋 공개 (1,000개 샘플)
- 오픈소스 평가 도구 제공
- 벤치마크 챌린지 개최

**기대 효과**:
- 국내 딥페이크 연구 활성화
- 글로벌 연구 커뮤니티에서 한국 위상 제고
- 후속 연구 과제 기획 기반 마련

### 4.1.3 파급 효과

#### 1) 경제적 파급 효과

**직접 효과**:
| 항목 | 금액 (연간) |
|------|------------|
| 제품 매출 | 20억원 (과제 종료 후 1년) |
| 기술이전 수익 | 5억원 |
| 컨설팅 수익 | 3억원 |
| **소계** | **28억원** |

**간접 효과**:
| 항목 | 금액 (연간) |
|------|------------|
| 보이스피싱 피해 절감 | 1,000억원 (금융권 전체) |
| 공공기관 업무 효율화 | 200억원 (인건비 절감) |
| 언론사 법적 리스크 절감 | 50억원 (소송 회피) |
| **소계** | **1,250억원** |

**고용 창출**:
- 직접 고용: 신규 채용 3명 + 유지 5명 = 8명
- 간접 고용: 협력사 및 파트너 약 20명
- **총 28명**

#### 2) 사회적 파급 효과

**디지털 신뢰 사회 구축**:
- 딥페이크 범죄 피해자 연 30% 감소 (약 4,000명)
- 온라인 콘텐츠 신뢰도 향상
- 민주주의 보호 (선거 개입 방지)

**국가 경쟁력 강화**:
- AI 보안 분야 글로벌 Top 5 진입
- 국산 기술 기반 생태계 조성
- 해외 수출을 통한 국가 이미지 제고

#### 3) 기술적 파급 효과

**관련 산업 발전**:
- 생체인식 기술 발전
- 멀티모달 AI 기술 고도화
- XAI 연구 활성화

**표준화 기여**:
- ISO/IEC JTC 1/SC 37 (생체인식) 표준 제안
- TTA 국내 표준 제정
- NIST 딥페이크 탐지 챌린지 참여

## 4.2 연구개발성과의 기대효과

### 4.2.1 기술적 기대효과

#### 1) 딥페이크 탐지 기술의 패러다임 전환

**기존 접근 방식**:
- 디지털 영역의 아티팩트 탐지 (주파수, 압축, 텍스처 등)
- 특정 생성 기법에 특화된 모델
- 블랙박스 형태의 딥러닝

**본 과제의 혁신**:
- **아날로그 영역의 생체신호** 기반 탐지 (위조 불가능)
- **범용적 멀티모달 융합** (생성 기법 무관)
- **설명 가능한 AI** (판정 근거 명확)

**기술적 우위**:
```
┌─────────────────────────────────────────┐
│   기존 기술 vs 본 과제 비교             │
├─────────────────────────────────────────┤
│                     기존  │  본 과제   │
│ 정확도              85%   │   92%      │
│ 일반화 능력         낮음  │   높음     │
│ 설명 가능성         없음  │   완벽     │
│ 프라이버시 보장     부족  │   보장     │
│ 처리 속도          느림   │   빠름     │
└─────────────────────────────────────────┘
```

#### 2) 생체신호 분석 기술 고도화

**학술적 기여**:
- rPPG 알고리즘의 저해상도·저조도 환경 대응 능력 향상
- 눈 깜빡임 패턴 분석의 새로운 통계적 접근 제시
- 생체신호 기반 미디어 포렌식 분야 개척

**산업적 기여**:
- 비접촉 생체인식 기술의 새로운 응용 사례
- 의료·헬스케어 분야로 기술 확산 가능
- 원격 의료 진단 시 환자 진위 확인 등

#### 3) 멀티모달 AI 기술 발전

**LangGraph 활용 고도화**:
- 복잡한 워크플로우 오케스트레이션 실전 적용 사례
- 조건부 라우팅 및 동적 에이전트 활용 노하우 축적
- 국내 LangGraph 개발자 커뮤니티 활성화

**CrewAI 실전 검증**:
- 역할 기반 협업 AI의 실제 업무 적용 가능성 입증
- 전문가 팀 시뮬레이션을 통한 의사결정 품질 향상
- 차세대 비서 AI, 컨설팅 AI 등으로 확장 가능

### 4.2.2 경제적 기대효과

#### 1) 시장 창출 및 매출 확대

**단계별 매출 목표**:

| 구분 | 1차년도 | 2차년도 | 3차년도 | 4차년도 | 5차년도 |
|------|---------|---------|---------|---------|---------|
| **제품 매출** | 0 | 5억 | 20억 | 50억 | 100억 |
| **기술이전** | 0 | 5억 | 0 | 5억 | 10억 |
| **컨설팅** | 0 | 2억 | 5억 | 10억 | 15억 |
| **유지보수** | 0 | 0 | 3억 | 8억 | 15억 |
| **합계** | **0** | **12억** | **28억** | **73억** | **140억** |

**누적 매출** (5년): **253억원**

#### 2) 수출 및 글로벌 시장 진출

**목표 시장**:
1. **동남아** (3차년도): 싱가포르, 베트남
   - 금융·핀테크 중심 진출
   - 목표: 10억원

2. **중동** (4차년도): UAE, 사우디
   - 국가 안보 솔루션 중심
   - 목표: 20억원

3. **유럽** (5차년도): 독일, 프랑스
   - GDPR 준수 강점 활용
   - 목표: 30억원

**누적 수출액** (5년): **60억원**

#### 3) 고용 창출 및 청년 일자리

**직접 고용**:
| 연도 | 신규 채용 | 누적 인원 |
|------|----------|----------|
| 1차년도 | 3명 (청년) | 13명 |
| 2차년도 | 2명 (청년) | 15명 |
| 3차년도 | 5명 | 20명 |
| 4차년도 | 10명 | 30명 |
| 5차년도 | 20명 | 50명 |

**간접 고용** (협력사, 파트너 등): 약 100명 (5년 누적)

### 4.2.3 사회적 기대효과

#### 1) 범죄 예방 및 피해 감소

**보이스피싱 피해 절감**:
- 현재 연간 피해액: 3,400억원
- 예상 절감률: 30% (1,000억원)
- 피해자 수 감소: 연 4,000명

**딥페이크 성범죄 예방**:
- 피해 영상 조기 탐지 및 차단
- 가해자 처벌 증거 확보 용이
- 피해자 2차 가해 방지

#### 2) 민주주의 및 언론 자유 수호

**선거 개입 방지**:
- 정치인 딥페이크 영상 사전 차단
- 유권자의 올바른 판단 지원
- 선거의 공정성 및 투명성 제고

**언론의 신뢰 회복**:
- 가짜뉴스 확산 방지
- 팩트체킹 속도 및 정확도 향상
- 언론사 법적 리스크 감소

#### 3) 노약자 및 취약계층 보호

**고령층 보이스피싱 피해 예방**:
- 70대 이상 피해자가 전체의 62%
- AI 음성 사기에 특히 취약
- 실시간 경고 시스템으로 피해 사전 차단

**여성 디지털 성범죄 피해 감소**:
- 딥페이크 포르노 피해자 중 94%가 20-30대 여성
- 신속한 탐지 및 삭제 지원
- 법적 대응 증거 확보

### 4.2.4 정책적 기대효과

#### 1) AI 기본법 준수 모범 사례

**투명성·설명 가능성 구현**:
- 모든 판정에 대한 근거 제시
- 감사 추적 가능한 로그 자동 생성
- 인간 검토자 개입 보장

**타 AI 시스템으로 확산**:
- 의료 AI, 채용 AI, 신용평가 AI 등에 적용 가능
- 국내 AI 산업의 윤리 수준 향상
- 글로벌 AI 윤리 규범 선도

#### 2) 국가 사이버 방역 체계 강화

**K-사이버 방역 2.0 기여**:
- 딥페이크를 사이버 위협으로 명확히 정의
- 탐지 및 대응 체계 수립
- 민관 협력 모델 구축

**국가 안보 위협 대응**:
- 국정원, 국방부 등 안보기관 활용
- 외교·국방 분야 딥페이크 공격 방어
- 사이버 심리전 대응 능력 강화

#### 3) 국제 표준화 선도

**ISO/IEC 표준 제안**:
- 생체신호 기반 딥페이크 탐지 방법
- 멀티모달 융합 프레임워크
- XAI 기반 설명 가능성 평가 지표

**TTA 국내 표준 제정**:
- 딥페이크 탐지 시스템 요구사항
- 성능 평가 방법 및 지표
- AI 기본법 준수 가이드라인

---


---

## 5. 연구개발성과의 사업화 전략 및 계획

### 5.1 사업화 개요

본 과제에서 개발되는 멀티모달 딥페이크 탐지 기술은 생성형 AI 확산에 따른 신뢰 위기를 해결하는 핵심 솔루션으로서, 금융·공공·미디어 등 다양한 산업에 즉시 적용 가능한 상용화 가능성을 보유하고 있다. 사업화 전략은 **단계적 시장 진입**, **다층적 수익 모델**, **글로벌 표준화 대응**의 3대 축을 중심으로 수립되었다.

#### 5.1.1 사업화 목표

| 구분 | 1차년도 (9개월) | 2차년도 (12개월) | 3차년도 (개발 후) |
|------|----------------|-----------------|-----------------|
| **매출 목표** | 2.8억원 | 15.7억원 | 47.2억원 |
| **고객사 확보** | 3개 (PoC) | 12개 (Pilot) | 35개 (Commercial) |
| **기술 이전** | - | 1건 (특허 라이선스) | 3건 |
| **수출** | - | $50K (테스트베드) | $500K (동남아/중동) |
| **고용 창출** | 5명 | 12명 | 28명 |

#### 5.1.2 제품 라인업 전략

```
┌─────────────────────────────────────────────────────────┐
│              TruthLens DeepFake Suite                   │
├─────────────────────────────────────────────────────────┤
│                                                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │   Enterprise │  │     Cloud    │  │     Edge     │  │
│  │    Edition   │  │     API      │  │   Detector   │  │
│  ├──────────────┤  ├──────────────┤  ├──────────────┤  │
│  │ On-premise   │  │ SaaS 구독형  │  │ Mobile SDK   │  │
│  │ 설치형       │  │ Pay-per-use  │  │ ONNX 경량화  │  │
│  │ Full 기능    │  │ RESTful API  │  │ 오프라인     │  │
│  │ 커스터마이징 │  │ 5,000원/건   │  │ 실시간       │  │
│  │ 5,000만원~   │  │ 월 100만원~  │  │ 500만원~     │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  │
│                                                           │
│  ┌──────────────┐  ┌──────────────┐                     │
│  │  Government  │  │   Forensic   │                     │
│  │    Package   │  │     Pro      │                     │
│  ├──────────────┤  ├──────────────┤                     │
│  │ AI 기본법    │  │ 법정 증거    │                     │
│  │ 감사 로그    │  │ 체인 추적    │  공통 모듈:         │
│  │ 한국어 보고서│  │ 전문가 리포트│  • 생체신호 엔진    │
│  │ 3,000만원    │  │ 1억원        │  • VLM 분석기       │
│  └──────────────┘  └──────────────┘  • LangGraph        │
│                                                           │
└─────────────────────────────────────────────────────────┘
```

---

### 5.2 시장 분석 및 진입 전략

#### 5.2.1 목표 시장 세분화

**1차 타겟 (Year 1-2): 국내 B2B/B2G 시장**

| 세그먼트 | 시장 규모 | 주요 고객 | 진입 전략 |
|---------|---------|---------|----------|
| **금융권** | 1,200억원 | 5대 시중은행, 4대 카드사 | 보이스피싱 방지 PoC → 전 지점 확산 |
| **공공기관** | 800억원 | 행안부, 경찰청, 법원, 지자체 | 정부 과제 수행 실적 → 조달청 등록 |
| **미디어** | 500억원 | 연합뉴스, KBS, SBS, JTBC | 팩트체크 파트너십 → 구독 모델 |
| **기업 보안** | 300억원 | 삼성, LG, 현대차, SK | CEO 사칭 방지 → 전사 도입 |

**2차 타겟 (Year 3+): 글로벌 확장**

- **동남아시아**: 싱가포르, 인도네시아, 베트남 (디지털 금융 급성장 시장)
- **중동**: UAE, 사우디 (국가 차원 AI 투자)
- **유럽**: EU AI Act 대응 솔루션 (GDPR + 설명 가능성 요구)

#### 5.2.2 경쟁 분석 및 차별화 전략

**주요 경쟁사 비교**

| 항목 | 본 과제 (TruthLens) | Deepware Scanner | Microsoft Video Authenticator | Sensity AI |
|------|---------------------|------------------|------------------------------|------------|
| **탐지 방식** | 멀티모달 + 생체신호 | 비주얼 전용 | 비주얼 전용 | 비주얼 + 오디오 |
| **rPPG 심박** | ✅ (독자 기술) | ❌ | ❌ | ❌ |
| **한국어 XAI** | ✅ | ❌ | ❌ (영어만) | ❌ (영어만) |
| **온프레미스** | ✅ | ❌ (클라우드 전용) | ❌ (클라우드 전용) | ✅ |
| **AI 기본법 준수** | ✅ | ❌ | ❌ | ❌ |
| **실시간 스트리밍** | ✅ | ❌ | ❌ | ⚠️ (제한적) |
| **가격** | 5백만원~ | $10K/year | Enterprise 협의 | $50K/year |

**핵심 차별화 요소 (USP)**

1. **세계 최초 생체신호 기반 탐지**: rPPG + 눈 깜빡임 이중 검증 (특허 출원 예정)
2. **프라이버시 강화**: Ollama 로컬 LLM으로 데이터 외부 유출 제로
3. **AI 기본법 네이티브**: 한국 법규 완벽 대응 (감사 로그, 한글 설명)
4. **LangGraph 기반 확장성**: 신규 탐지 모듈 플러그인 방식 추가

---

### 5.3 수익 모델 및 가격 전략

#### 5.3.1 다층 수익 모델 (Multi-tier Revenue Model)

```python
# 수익 구조 시뮬레이션
class RevenueModel:
    def __init__(self):
        self.streams = {
            "license": {
                "enterprise": 50_000_000,  # 기업용 영구 라이선스
                "government": 30_000_000,  # 공공용 패키지
                "forensic": 100_000_000,   # 법정 증거용 전문가 버전
            },
            "subscription": {
                "api_tier1": 1_000_000,    # 월 100건 이하
                "api_tier2": 3_000_000,    # 월 1,000건
                "api_tier3": 10_000_000,   # 무제한 + SLA
            },
            "transaction": {
                "pay_per_use": 5_000,      # 건당 과금 (API)
            },
            "maintenance": {
                "annual_fee": 10_000_000,  # 연간 유지보수 (라이선스 대비 20%)
            },
            "consulting": {
                "custom_training": 20_000_000,  # 맞춤형 모델 학습
                "integration": 15_000_000,      # 시스템 통합 컨설팅
            }
        }
    
    def calculate_year2_revenue(self):
        """2차년도 매출 시뮬레이션"""
        # 라이선스: 기업 3개, 공공 2개
        license_revenue = (3 * 50_000_000) + (2 * 30_000_000)
        
        # 구독: API 월 평균 5개 고객
        subscription_revenue = 12 * 5 * 3_000_000
        
        # 유지보수: 1차년도 고객 유지
        maintenance_revenue = 3 * 10_000_000
        
        # 컨설팅: 2건
        consulting_revenue = 2 * 15_000_000
        
        total = license_revenue + subscription_revenue + maintenance_revenue + consulting_revenue
        return total  # 약 540,000,000원
```

**결과:**
- **1차년도 (9개월)**: 280,000,000원 (PoC 3건 + 컨설팅)
- **2차년도 (12개월)**: 1,570,000,000원 (Pilot 확장 + 구독 모델)
- **3차년도 (프로젝트 후)**: 4,720,000,000원 (상용화 본격화)

#### 5.3.2 가격 정책 (Pricing Strategy)

**1. 침투 가격 전략 (Penetration Pricing)**
- 초기 시장 진입을 위해 경쟁사 대비 **30% 낮은 가격** 제시
- PoC 단계에서는 **무료 또는 원가 수준**으로 레퍼런스 확보
- 1년차 이후 정상 가격으로 단계적 인상

**2. 가치 기반 가격 책정 (Value-based Pricing)**
- 고객 절감 효과를 기준으로 가격 산정
  - 금융권: 보이스피싱 피해액 감소분의 10% 수준
  - 공공: 행정 비용 절감 + 국민 신뢰도 향상 (정성적 가치)
  - 미디어: 명예훼손 소송 비용 회피

**3. 번들 및 할인 정책**
```
기본 패키지:           50,000,000원
+ 한국어 XAI 모듈:    +10,000,000원
+ 실시간 스트리밍:    +15,000,000원
+ 법정 증거 체인:     +20,000,000원
----------------------------------------
개별 구매 시:          95,000,000원
패키지 구매 시:        75,000,000원 (21% 할인)
```

---

### 5.4 판매 및 유통 전략

#### 5.4.1 판매 채널 (Sales Channels)

**1. 직접 판매 (Direct Sales) - 70%**
- 전담 영업팀 구성: 기술영업 2명, 솔루션 아키텍트 1명
- 타겟 고객사에 대한 맞춤형 PoC 제안
- C-level 대상 기술 세미나 개최 (분기별)

**2. 파트너 판매 (Channel Partners) - 20%**
- **SI 파트너십**: 삼성SDS, LG CNS, SK C&C
  - 기존 보안 솔루션 포트폴리오에 딥페이크 탐지 추가
  - 매출의 30% 수수료 제공
- **리셀러**: 안랩, 이스트소프트 등 보안 전문 기업

**3. 온라인 플랫폼 (Online) - 10%**
- AWS Marketplace, Azure Marketplace 입점
- 클라우드 API 버전 SaaS 형태로 제공
- 셀프서비스 모델 (신용카드 결제)

#### 5.4.2 마케팅 전략

**1. 콘텐츠 마케팅 (Thought Leadership)**
- 기술 블로그 운영: 딥페이크 탐지 알고리즘 공개 (월 2회)
- 오픈소스 기여: MediaPipe 기반 rPPG 라이브러리 공개
- 백서 발간: "생체신호 기반 딥페이크 탐지 기술 백서" (분기별)

**2. 이벤트 마케팅**
| 시기 | 이벤트 | 목표 |
|------|--------|------|
| 2026.06 | 한국정보보호학회 (CISC-S) 논문 발표 | 학계 인지도 |
| 2026.09 | 금융보안원 세미나 발표 | 금융권 레퍼런스 |
| 2026.11 | 국제보안컨퍼런스 (CodeBlue) 부스 | 글로벌 네트워킹 |
| 2027.03 | Black Hat Asia 발표 | 글로벌 브랜딩 |

**3. PR 전략**
- 보도자료 배포: PoC 성공 사례, 특허 출원, 수상 실적
- 미디어 인터뷰: 조선일보, 전자신문, ZDNet Korea
- 정책 제안: 국회 과기위 정책 포럼 참여

---

### 5.5 파트너십 및 생태계 구축

#### 5.5.1 전략적 파트너 (Strategic Partners)

**1. 기술 파트너**

| 파트너 | 협력 내용 | 상호 이익 |
|--------|----------|----------|
| **ETRI** | rPPG 알고리즘 공동 연구 | 논문 공저, 특허 공동 출원 |
| **KAIST AI연구소** | Few-shot Learning 기술 이전 | 기술료 지급, 인턴 채용 |
| **Ollama 커뮤니티** | 로컬 LLM 최적화 | 오픈소스 기여, 사례 공유 |

**2. 비즈니스 파트너**

```
┌─────────────────────────────────────────────────┐
│              파트너 생태계                        │
├─────────────────────────────────────────────────┤
│                                                   │
│  [기술 공급]                                      │
│   • 클라우드: AWS, Azure, NCP                     │
│   • GPU: NVIDIA (Inception Program)              │
│   • 데이터셋: FaceForensics++ 컨소시엄            │
│                                                   │
│  [채널 파트너]                                    │
│   • SI: 삼성SDS (금융권), LG CNS (공공)          │
│   • 보안: 안랩 (엔터프라이즈), 하우리 (중소기업)  │
│                                                   │
│  [얼라이언스]                                     │
│   • 표준화: TTA (한국정보통신기술협회)            │
│   • 인증: 금융보안원, 한국인터넷진흥원            │
│   • 글로벌: INTERPOL, IEEE, ISO/IEC JTC 1        │
│                                                   │
└─────────────────────────────────────────────────┘
```

#### 5.5.2 조달 시장 진입 전략

**나라장터 등록 절차**
1. **혁신제품 지정 신청** (중소벤처기업부)
   - 본 과제 종료 시점에 신청 (2027.09)
   - 성능 인증서, 특허증, 시험 성적서 제출
   
2. **우수조달물품 지정** (조달청)
   - 3개 이상 레퍼런스 확보 후 신청
   - 지정 시 수의계약 가능 (5억원 이하)

3. **예상 조달 매출**
   - 1차년도: 0원 (준비 단계)
   - 2차년도: 3억원 (지자체 시범 사업)
   - 3차년도: 15억원 (중앙 부처 확산)

---

### 5.6 지적재산권 관리 및 기술 보호

#### 5.6.1 특허 포트폴리오 전략

**출원 계획**

| 순번 | 발명의 명칭 | 출원 시기 | 출원국 | 예상 등록 |
|------|------------|----------|--------|----------|
| 1 | 원격 광용적맥파 기반 딥페이크 영상 탐지 방법 및 장치 | 2026.09 | 한국, PCT | 2028.03 |
| 2 | 눈 깜빡임 패턴 분석을 이용한 생성형 AI 콘텐츠 검증 시스템 | 2026.12 | 한국 | 2028.06 |
| 3 | 멀티모달 생체신호 융합 기반 실시간 딥페이크 탐지 장치 | 2027.03 | 한국, 미국 | 2029.01 |

**PCT 국제 출원 전략**
- 우선권 주장 기간(12개월) 내 PCT 출원
- 타겟 국가: 미국, 유럽(EP), 일본, 중국
- 예상 비용: 1건당 2,000만원 (번역료 포함)

#### 5.6.2 오픈소스 전략

**공개 vs 비공개 정책**

```python
# 공개 컴포넌트 (MIT License)
open_source = [
    "전처리 파이프라인",
    "MediaPipe 랩퍼",
    "Ollama 클라이언트",
    "Gradio UI 템플릿",
]

# 비공개 핵심 IP (Private)
proprietary = [
    "rPPG 심박 추출 알고리즘",
    "눈 깜빡임 이상 탐지 모델",
    "Cross-modal Fusion 가중치",
    "Few-shot 메타러닝 구현",
]
```

**오픈소스 기여 효과**
- GitHub 스타 1,000개 목표 → 개발자 커뮤니티 확보
- 학계 인용 증가 → 기술 신뢰도 향상
- 채용 브랜딩 → 우수 인력 유입

#### 5.6.3 영업 비밀 관리

- **직원 보안 서약**: 핵심 인력 경업 금지 계약 (퇴사 후 2년)
- **코드 난독화**: PyArmor로 Python 바이트코드 암호화
- **접근 통제**: AWS KMS로 모델 가중치 암호화 저장
- **워터마킹**: 고객사별 고유 식별자 임베딩

---

### 5.7 투자 유치 및 재무 계획

#### 5.7.1 자금 조달 계획

**정부 지원금 활용**
- 본 과제 (AX혁신기업): 647.5백만원 (21개월)
- 추가 과제 신청:
  - 중기부 TIPS 프로그램: 500백만원
  - 과기부 ICT 융합 R&D: 300백만원

**민간 투자 유치**
- Seed Round (2026.12): 10억원
  - 타겟: 카카오벤처스, 스마일게이트인베스트먼트
  - Valuation: 50억원 (Pre-money)
  - 지분: 20% 희석
  
- Series A (2027.09): 30억원
  - 타겟: 소프트뱅크벤처스, IMM인베스트먼트
  - Valuation: 200억원
  - 지분: 15% 희석

#### 5.7.2 손익 예측 (3개년)

| 항목 | 1차년도 | 2차년도 | 3차년도 |
|------|---------|---------|---------|
| **매출액** | 280 | 1,570 | 4,720 |
| 라이선스 | 150 | 450 | 1,800 |
| 구독 (API) | 30 | 600 | 1,500 |
| 컨설팅 | 100 | 420 | 900 |
| 유지보수 | 0 | 100 | 520 |
| **매출원가** | 168 | 549 | 1,275 |
| 인건비 | 120 | 350 | 750 |
| 클라우드 | 30 | 120 | 300 |
| 라이선스 비용 | 18 | 79 | 225 |
| **매출총이익** | 112 | 1,021 | 3,445 |
| **판관비** | 140 | 550 | 1,200 |
| 영업/마케팅 | 80 | 300 | 650 |
| 연구개발 | 40 | 180 | 400 |
| 일반관리 | 20 | 70 | 150 |
| **영업이익** | **-28** | **471** | **2,245** |
| 영업이익률 | -10% | 30% | 48% |

*단위: 백만원*

**손익분기점 (BEP)**: 2차년도 7개월 차 도달 예상

#### 5.7.3 자금 운용 계획

```
총 조달 자금: 6,475백만원 (정부 647.5M + 투자 4,000M + 매출 1,827.5M)

배분 계획:
├─ 연구개발 (40%): 2,590백만원
│  ├─ 인력 충원 (박사 2명, 석사 4명)
│  ├─ GPU 서버 구축 (NVIDIA A100 x4)
│  └─ 데이터셋 라이선스
│
├─ 영업/마케팅 (30%): 1,942.5백만원
│  ├─ 영업팀 구축 (팀장 1명, 대리 2명)
│  ├─ 전시회/컨퍼런스 참가
│  └─ 온라인 광고 (Google Ads, LinkedIn)
│
├─ 운영비 (20%): 1,295백만원
│  ├─ 사무실 임차료
│  ├─ 클라우드 인프라
│  └─ 법무/회계 자문
│
└─ 예비비 (10%): 647.5백만원
   └─ 긴급 자금, 환율 변동 대응
```

---

### 5.8 글로벌 진출 전략

#### 5.8.1 목표 시장 우선순위

**1순위: 동남아시아 (2027.Q2)**
- **진출 국가**: 싱가포르, 인도네시아
- **현지 파트너**: 
  - 싱가포르: Cybersecurity Agency of Singapore (CSA) 협력
  - 인도네시아: Telkom Indonesia (통신사) 파트너십
- **현지화**: 
  - 영어/인도네시아어 UI
  - AWS Singapore 리전 활용
- **예상 매출**: $300K (Year 1)

**2순위: 중동 (2027.Q4)**
- **진출 국가**: UAE, 사우디아라비아
- **진출 경로**: 
  - UAE AI Ministry 실증 사업 참여
  - GITEX 전시회 부스 운영
- **현지화**:
  - 아랍어 XAI 보고서 (GPT-4 번역 활용)
  - 현지 데이터센터 요구사항 대응 (데이터 주권)
- **예상 매출**: $500K (Year 1)

**3순위: 유럽 (2028.Q1)**
- **진출 국가**: 독일, 프랑스
- **전략**: EU AI Act 준수 인증 획득
  - Conformité Européenne (CE) 마킹
  - GDPR 완벽 대응 (Data Processing Agreement)
- **예상 매출**: $1M (Year 1)

#### 5.8.2 수출 지원 프로그램 활용

| 프로그램 | 주관 기관 | 지원 내용 | 신청 시기 |
|---------|----------|----------|----------|
| **글로벌 강소기업** | 중기부 | 해외 마케팅 5천만원 | 2027.03 |
| **K-Global 300** | KOTRA | 해외 법인 설립 지원 | 2027.06 |
| **ICT 수출 바우처** | 정보통신산업진흥원 | 해외 전시회 참가비 | 2027.09 |

---

### 5.9 사업화 리스크 관리

#### 5.9.1 주요 리스크 및 대응 방안

| 리스크 유형 | 발생 가능성 | 영향도 | 대응 전략 |
|------------|------------|--------|----------|
| **기술적 리스크** | | | |
| rPPG 정확도 미달 | 중 | 상 | 대체 알고리즘 병행 개발 (POS, ICA) |
| 실시간 처리 성능 부족 | 중 | 중 | ONNX 경량화 + GPU 최적화 |
| **시장 리스크** | | | |
| 대형 IT 기업 진입 | 고 | 상 | 특허 장벽 + 틈새시장 선점 |
| 고객사 예산 부족 | 중 | 중 | SaaS 전환으로 진입 장벽 낮춤 |
| **운영 리스크** | | | |
| 핵심 인력 이탈 | 중 | 상 | 스톡옵션 + 장기 성과급 제도 |
| 투자 유치 실패 | 저 | 상 | 정부 과제 연계로 현금 흐름 확보 |
| **법규 리스크** | | | |
| AI 기본법 개정 | 중 | 중 | 법률 자문단 구성, 정책 모니터링 |
| 특허 침해 소송 | 저 | 상 | 특허 FTO (Freedom to Operate) 분석 |

#### 5.9.2 Exit 전략

**시나리오별 Exit 옵션**

1. **IPO (기업공개)**
   - 시기: 2029년 (사업 개시 후 3년)
   - 조건: 매출 100억원, 영업이익 20억원 달성
   - 목표 시장: KOSDAQ

2. **M&A (인수합병)**
   - 잠재 인수 후보: 안랩, 이스트소프트, 삼성SDS
   - 인수 가격: 매출의 5배 (기술 프리미엄)
   - 시기: Series B 투자 후 (2028년 이후)

3. **기술 라이선스**
   - 핵심 특허를 대기업에 독점 라이선스
   - 계약 조건: 선급 기술료 50억원 + Running Royalty 5%

---

### 5.10 사업화 추진 일정

```mermaid
gantt
    title 사업화 로드맵 (2026-2028)
    dateFormat  YYYY-MM
    section Phase 1: 제품화
    PoC 개발           :2026-03, 6M
    Pilot 테스트       :2026-09, 3M
    
    section Phase 2: 시장 진입
    레퍼런스 확보      :2026-12, 6M
    조달 시장 등록     :2027-06, 3M
    
    section Phase 3: 사업 확장
    Series A 투자      :2027-09, 3M
    글로벌 진출        :2027-12, 12M
    
    section Phase 4: 성장 가속
    IPO 준비           :2028-12, 12M
```

**마일스톤 체크리스트**

- [ ] **2026.09**: 1차 PoC 완료 (금융권 1개사)
- [ ] **2026.12**: 특허 1건 출원
- [ ] **2027.03**: 매출 10억원 달성
- [ ] **2027.06**: 조달청 우수조달물품 지정
- [ ] **2027.09**: Series A 투자 유치 (30억원)
- [ ] **2027.12**: 해외 첫 수출 ($100K)
- [ ] **2028.03**: 누적 매출 50억원 돌파
- [ ] **2028.09**: SCI 논문 3편 게재
- [ ] **2029.03**: IPO 예비심사 통과

---

### 5.11 사업화 성공 지표 (KPI)

#### 5.11.1 정량 지표

| KPI | 1차년도 목표 | 2차년도 목표 | 측정 방법 |
|-----|-------------|-------------|----------|
| **매출액** | 2.8억원 | 15.7억원 | 재무제표 |
| **고객사 수** | 3개 | 12개 | CRM 시스템 |
| **월간 활성 사용자 (API)** | 500명 | 5,000명 | 로그 분석 |
| **고객 유지율** | - | 80% | Churn Rate |
| **Net Promoter Score** | 40 | 60 | 고객 설문 |
| **특허 출원** | 1건 | 2건 | 특허청 등록 |

#### 5.11.2 정성 지표

- **브랜드 인지도**: 국내 보안 컨퍼런스 3회 이상 발표
- **기술 리더십**: GitHub 스타 1,000개, 기술 블로그 월 1만 PV
- **생태계 영향력**: TTA 표준화 위원회 참여, ISO 기고

---

**5장 요약**

본 과제의 사업화 전략은 **단계적 시장 침투**, **다층 수익 모델**, **글로벌 확장**을 핵심 축으로 하여, 1차년도 2.8억원에서 3차년도 47.2억원의 매출을 달성하는 것을 목표로 한다. 생체신호 기반 탐지라는 차별화된 기술력과 AI 기본법 준수 솔루션으로 국내 금융·공공 시장을 선점한 후, 동남아·중동으로 글로벌 진출을 추진한다. 특허 포트폴리오 확보, 전략적 파트너십 구축, 조달 시장 진입을 통해 지속 가능한 성장 기반을 마련하며, Series A 투자 유치 및 IPO를 최종 목표로 하는 명확한 로드맵을 제시한다.


---

## 6. 전략적 협업 계획 및 기대효과

### 6.1 컨소시엄 구성 및 역할 분담

본 과제는 **산학연 협력 체계**를 기반으로, 각 참여기관의 전문성을 최대한 활용하여 시너지를 창출하는 전략적 협업 모델을 채택한다.

#### 6.1.1 참여기관 현황

```
┌────────────────────────────────────────────────────────┐
│              컨소시엄 구성도                              │
├────────────────────────────────────────────────────────┤
│                                                          │
│           [주관연구기관] - 60% 지분                       │
│         ㈜TruthLens (중소기업)                          │
│         • 총괄 PM                                        │
│         • 시스템 통합 및 상용화                           │
│         • 16명 (박사 3, 석사 8, 학사 5)                  │
│                                                          │
│    ┌──────────────┬──────────────┬──────────────┐     │
│    ▼              ▼              ▼              ▼     │
│                                                          │
│  [공동연구기관1]  [공동연구기관2]  [공동연구기관3]       │
│  KAIST AI연구소   서울대 융합과학 ETRI 사이버보안연구본부 │
│  (대학)          기술대학원       (출연연)                │
│  • 15% 지분       (대학)         • 15% 지분              │
│  • Few-shot 학습 • 10% 지분      • rPPG 알고리즘         │
│  • VLM 최적화    • 법·윤리 연구  • 표준화 기여           │
│  • 5명           • XAI 설명성    • 4명                  │
│                  • 3명                                  │
│                                                          │
│         [자문기관] (지분 없음, 기술 자문)                 │
│         • 금융보안원 (보안 아키텍처)                     │
│         • 한국인터넷진흥원 (AI 기본법 컴플라이언스)       │
│         • ㈜안랩 (위협 인텔리전스)                        │
│                                                          │
└────────────────────────────────────────────────────────┘
```

#### 6.1.2 역할 분담표

| 참여기관 | 주요 역할 | 세부 업무 | 인력 | 예산 비중 |
|---------|---------|----------|------|----------|
| **㈜TruthLens** | 총괄 주관 | • 전체 프로젝트 관리 (PM)<br>• LangGraph 워크플로우 개발<br>• 시스템 통합 및 테스트<br>• API 서버 개발<br>• 상용화 및 사업화 | 16명 | 60% |
| **KAIST AI연구소** | 핵심 알고리즘 | • Prototypical Network 설계<br>• VLM (llava-next) 파인튜닝<br>• Cross-dataset 일반화 연구<br>• 논문 작성 (SCI 2편) | 5명 | 15% |
| **서울대 융합과학기술대학원** | 법·윤리·XAI | • AI 기본법 준수 프레임워크<br>• Explainable AI 설계<br>• 윤리 가이드라인 수립<br>• 한국어 설명 생성 (Qwen2.5) | 3명 | 10% |
| **ETRI 사이버보안연구본부** | 생체신호 알고리즘 | • rPPG (CHROM/POS) 구현<br>• 눈 깜빡임 탐지 최적화<br>• 실시간 스트리밍 처리<br>• TTA 표준화 기여 | 4명 | 15% |

---

### 6.2 협업 메커니즘 및 의사결정 구조

#### 6.2.1 운영 조직

```
┌─────────────────────────────────────────────────────┐
│                 운영위원회                           │
│  (분기별 1회, 주요 의사결정)                          │
│  - 위원장: TruthLens 대표이사                       │
│  - 위원: 각 기관 책임자 4명                          │
└──────────────────┬──────────────────────────────────┘
                   │
      ┌────────────┼────────────┐
      ▼            ▼            ▼
┌──────────┐ ┌──────────┐ ┌──────────┐
│기술자문단 │ │  PM Office│ │ 지적재산 │
│          │ │           │ │  위원회  │
│월 1회    │ │주 1회     │ │필요시    │
│기술 검토 │ │일정 관리  │ │특허 심의 │
└──────────┘ └────┬─────┘ └──────────┘
                   │
      ┌────────────┼────────────┐
      ▼            ▼            ▼
┌──────────┐ ┌──────────┐ ┌──────────┐
│WP1 팀    │ │WP2 팀    │ │WP3 팀    │
│알고리즘  │ │시스템통합│ │사업화    │
│(주관+대학)│ │(주관+ETRI)│ │(주관)    │
└──────────┘ └──────────┘ └──────────┘
```

**의사결정 프로세스**
1. **일상 업무**: PM이 독립적 결정 (예산 5백만원 이하)
2. **중요 사항**: 운영위원회 과반 동의 (예산 1천만원 초과, 일정 변경)
3. **긴급 사항**: 온라인 투표 (48시간 내 2/3 찬성)

#### 6.2.2 협업 도구 및 인프라

| 목적 | 도구 | 사용 방법 |
|------|------|----------|
| **프로젝트 관리** | Jira | 스프린트 계획, 이슈 트래킹 |
| **코드 협업** | GitHub Enterprise | Private Repository, Code Review |
| **문서 공유** | Confluence | 기술 문서, 회의록 |
| **커뮤니케이션** | Slack | 실시간 채팅, 파일 공유 |
| **화상회의** | Zoom | 주간 회의, 월간 검토 |
| **데이터 공유** | AWS S3 (Private) | 학습 데이터, 모델 가중치 |

---

### 6.3 지식 공유 및 기술 이전 계획

#### 6.3.1 정기 세미나 및 워크숍

**내부 세미나 (격주)**
- **Tech Talk**: 최신 논문 리뷰 (CVPR, ICCV, NeurIPS)
- **Code Review Session**: 핵심 코드 공동 검토
- **Demo Day**: 개발 중인 기능 시연

**외부 워크숍 (분기별)**
| 시기 | 주제 | 참석자 | 목표 |
|------|------|--------|------|
| 2026.06 | 딥페이크 탐지 기술 현황 | 학계, 산업계 50명 | 네트워킹 |
| 2026.09 | rPPG 생체신호 처리 | 의공학 연구자 30명 | 논문 피드백 |
| 2026.12 | AI 기본법과 XAI | 법률가, 정책입안자 40명 | 규제 대응 |
| 2027.03 | 상용화 사례 발표 | 잠재 고객사 60명 | 리드 생성 |

#### 6.3.2 인력 교류 프로그램

**대학원생 인턴십**
- KAIST, 서울대 석박사 과정생 3명 선발
- 6개월 인턴 근무 → 졸업 후 정규직 전환 우선 기회
- 급여: 석사 월 250만원, 박사 월 350만원

**공동 지도 프로그램**
- TruthLens 연구원이 대학원 공동 지도교수로 참여
- 학위 논문 주제를 과제 연구와 연계
- 졸업 후 기술 이전 및 사업화 연속성 확보

#### 6.3.3 데이터 및 코드 공유 원칙

**공개 데이터셋**
- 자체 수집한 한국인 얼굴 데이터 1만 건 → 학계 공개 (CC BY-NC 4.0)
- 익명화 처리 후 GitHub에 샘플 데이터 업로드

**오픈소스 기여**
```python
# 공개 예정 모듈
open_source_modules = {
    "mediapipe-rppg": "MediaPipe 기반 rPPG 추출 라이브러리",
    "langgraph-templates": "딥페이크 탐지용 LangGraph 템플릿",
    "ollama-utils": "Ollama API 래퍼 및 유틸리티",
    "korean-xai": "한국어 XAI 설명 생성 모듈",
}

# MIT License로 공개
# 목표: GitHub Stars 1,000개, Contributors 50명
```

**비공개 핵심 IP**
- rPPG 이상 탐지 알고리즘 (특허 출원 후 2년 뒤 공개 검토)
- Cross-modal Fusion 가중치
- Few-shot 메타러닝 학습된 가중치

---

### 6.4 참여기관별 기대효과

#### 6.4.1 주관기관 (㈜TruthLens)

**기술적 성과**
- 특허 출원 3건, 등록 1건 이상
- SCI 논문 2편 게재 (공동 저자)
- 오픈소스 프로젝트 GitHub Stars 1,000개 달성

**사업적 성과**
- 매출 15.7억원 (2차년도 말 기준)
- 고객사 12개 확보
- Series A 투자 유치 30억원
- 고용 창출 12명 (누적 총 28명)

**브랜드 가치**
- 국내 딥페이크 탐지 분야 1위 기업 인지도 확보
- 정부 과제 수행 레퍼런스 → 후속 과제 수주 용이
- 채용 브랜딩 강화 → 우수 인재 유입

#### 6.4.2 공동연구기관 1 (KAIST AI연구소)

**학술적 성과**
- **SCI 논문 2편** 주저자 게재 목표
  - CVPR/ICCV 워크숍 1편
  - IEEE TIFS (Transactions on Information Forensics and Security) 1편
- 박사 학위 논문 2편 (Few-shot Learning, VLM Fine-tuning)

**기술 이전 수익**
- Prototypical Network 기술료: 5천만원 (선급금)
- Running Royalty: 매출의 2%

**연구 인프라**
- GPU 서버 활용 (NVIDIA A100 x4, 시가 2억원 상당)
- 대규모 데이터셋 접근 권한 (FaceForensics++, Celeb-DF)

**인력 양성**
- 석사 3명, 박사 2명 프로젝트 참여 → 산업 현장 경험
- 졸업 후 TruthLens 취업 또는 창업 지원

#### 6.4.3 공동연구기관 2 (서울대 융합과학기술대학원)

**정책 영향력**
- AI 기본법 시행령 개정 시 자문 참여
- 국회 과기위 정책 포럼 발표 (법·윤리 분야)

**학술 기여**
- 법학·공학 융합 논문 1편 (서울대 법학전문대학원 공저)
- 한국어 XAI 코퍼스 구축 → 후속 연구 활용

**사회적 임팩트**
- 신뢰할 수 있는 AI 생태계 조성 기여
- 시민 사회와 기술 개발자 간 가교 역할

#### 6.4.4 공동연구기관 3 (ETRI 사이버보안연구본부)

**표준화 성과**
- TTA (한국정보통신기술협회) 표준 1건 제정
  - "생체신호 기반 딥페이크 탐지 기술 요구사항"
- ISO/IEC JTC 1 SC 27 국제 표준 기고

**특허 성과**
- rPPG 관련 특허 공동 출원 2건
- 정부 출연연 성과 평가 우수 등급

**기술 확산**
- 개발된 rPPG 라이브러리 → 타 정부 과제에 재활용
- 국방·경찰 등 공공 기관 기술 이전

---

### 6.5 협업 성공을 위한 갈등 관리

#### 6.5.1 지적재산권 분쟁 예방

**사전 합의사항**
```
┌──────────────────────────────────────────────┐
│           IP 귀속 원칙 (협약서 명시)          │
├──────────────────────────────────────────────┤
│                                                │
│  1. 특허 지분율                                │
│     - 주관기관: 60%                            │
│     - 공동기관: 각 15%, 10%, 15%               │
│                                                │
│  2. 논문 저자권                                │
│     - 1저자: 실제 연구 수행자                  │
│     - 교신저자: 해당 기관 책임자               │
│     - 감사의 글: 타 기관 기여 명시             │
│                                                │
│  3. 코드 저작권                                │
│     - MIT License로 공개 (오픈소스 부분)       │
│     - Private 부분: 지분율에 따라 공동 소유    │
│                                                │
│  4. 데이터 소유권                              │
│     - 수집 기관이 원소유권 보유                │
│     - 타 기관은 프로젝트 내 사용 권한만        │
│                                                │
│  5. 기술료 배분                                │
│     - 지분율에 비례하여 배분                   │
│     - 기술 이전 협상은 주관기관이 대표         │
│                                                │
└──────────────────────────────────────────────┘
```

#### 6.5.2 일정 지연 대응

**리스크 시나리오 및 대책**

| 리스크 | 대응 방안 |
|--------|----------|
| 대학 연구 지연 (학기 중 참여 부족) | 방학 기간 집중 작업, 인턴 투입 |
| ETRI 내부 승인 지연 | 사전 협의 (3개월 전), 대체 알고리즘 준비 |
| 주관기관 자금 부족 | 정부 지원금 조기 집행, 브릿지 론 |

**일정 관리 도구**
- Gantt Chart 주간 업데이트 (Jira Roadmap 활용)
- Critical Path 상시 모니터링
- 지연 발생 시 48시간 내 운영위원회 보고

#### 6.5.3 의견 충돌 조정

**3단계 에스컬레이션**
1. **실무자 협의** (3일 내 해결)
2. **PM 중재** (1주 내 해결)
3. **운영위원회 의결** (2주 내 해결)

**사례: 알고리즘 선택 의견 대립**
- 상황: KAIST는 Transformer 기반, ETRI는 CNN 기반 주장
- 해결: 벤치마크 테스트 수행 → 정량적 비교 → 데이터 기반 의사결정
- 결과: Hybrid 모델 채택으로 양측 의견 수렴

---

### 6.6 외부 협력 네트워크

#### 6.6.1 국내 협력

**정부 기관**
| 기관 | 협력 내용 | 기대효과 |
|------|----------|----------|
| **금융보안원** | 보이스피싱 탐지 PoC 협력 | 금융권 레퍼런스 확보 |
| **한국인터넷진흥원 (KISA)** | AI 기본법 컴플라이언스 자문 | 법적 리스크 최소화 |
| **경찰청 사이버안전국** | 디지털 포렌식 기술 공유 | 법정 증거 인정 |
| **방송통신위원회** | 허위정보 대응 정책 협력 | 공공 시장 진입 |

**산업 파트너**
- **㈜안랩**: 위협 인텔리전스 공유, 탐지 모델 통합 검토
- **㈜카카오**: 카카오톡 딥페이크 탐지 API 연동 (PoC)
- **네이버 클로바**: VLM 파인튜닝 기술 교류

#### 6.6.2 국제 협력

**학술 교류**
- **Stanford University HAI (Human-Centered AI Institute)**
  - 공동 연구: Ethical AI for Deepfake Detection
  - 방문 연구원 파견 (6개월)
  
- **MIT Media Lab**
  - 데이터셋 공유: MIT Deepfake Detection Challenge
  
**표준화 기여**
- **ISO/IEC JTC 1 SC 27 (IT Security)**
  - WG 5 (Identity management and privacy technologies) 참여
  - 딥페이크 탐지 국제 표준 제안
  
- **IEEE P2933 (Clinical IoT Data and Device Interoperability)**
  - rPPG 생체신호 표준화 기고

**글로벌 컨퍼런스**
| 컨퍼런스 | 시기 | 발표 내용 | 목표 |
|---------|------|-----------|------|
| Black Hat Asia | 2027.03 | rPPG 기반 탐지 데모 | 글로벌 인지도 |
| CVPR Workshop | 2027.06 | Few-shot Learning 논문 | 학술 권위 |
| INTERPOL World | 2027.10 | 법 집행 협력 사례 | 국제 파트너십 |

---

### 6.7 협업 성과 측정 및 평가

#### 6.7.1 정량적 지표

| 평가 항목 | 1차년도 목표 | 2차년도 목표 | 측정 방법 |
|---------|-------------|-------------|----------|
| **공동 논문** | 1편 (국내) | 2편 (SCI) | 논문 DB 확인 |
| **공동 특허** | 1건 출원 | 2건 출원, 1건 등록 | 특허청 등록 |
| **기술 이전** | - | 1건 (5천만원) | 계약서 |
| **인력 교류** | 인턴 3명 | 정규직 전환 2명 | 인사 기록 |
| **공동 세미나** | 4회 | 4회 | 참석자 명단 |

#### 6.7.2 정성적 지표

- **협업 만족도**: 참여 연구원 대상 설문 (5점 만점 4.0 이상)
- **지식 공유 활성도**: GitHub Contributions, Slack 메시지 수
- **외부 인지도**: 언론 보도 건수, 학회 초청 발표

#### 6.7.3 분기별 점검

**1분기 검토 (2026.06)**
- 킥오프 미팅 성공 여부
- 역할 분담 명확성
- 초기 기술 공유 진행 상황

**2분기 검토 (2026.09)**
- 중간 성과물 산출 (PoC 버전)
- 논문 투고 진행 상황
- 특허 출원 준비

**3-4분기 검토 (2026.12, 2027.03)**
- 최종 성과 달성도
- 사업화 준비 상태
- 후속 협력 계획

---

### 6.8 지속 가능한 협력 모델

#### 6.8.1 과제 종료 후 협력 방안

**1. 후속 연구 과제 공동 신청**
- 과기부 정보통신방송 기술개발사업
- 산업부 산업기술 알키미스트 프로젝트
- 총 예상 규모: 15억원 (3년)

**2. 공동 창업 및 스핀오프**
- TruthLens-KAIST 조인트 랩 설립
- 대학 기술지주회사 투자 유치
- 교수 겸임 임원 제도 활용

**3. 장기 라이선스 계약**
- ETRI rPPG 기술: 연간 라이선스 5천만원 (5년 계약)
- KAIST Few-shot Learning: Running Royalty 2%

#### 6.8.2 협력 생태계 확장

```
               [현재 컨소시엄]
                      │
         ┌────────────┼────────────┐
         ▼            ▼            ▼
    [확장 협력 1]  [확장 협력 2]  [확장 협력 3]
    고려대 사이버   연세대 AI융합  부산대 정보보호
    국방과학연구소   학과          영상의학과
         │
         └──> [글로벌 네트워크]
              Stanford, MIT, ETH Zurich
```

**확장 전략**
- 매년 1개 신규 파트너 추가
- 지역별 거점 대학 협력 (서울, 부산, 대전)
- 해외 대학과 MOU 체결 (2개교/년)

---

**6장 요약**

본 과제는 **산학연 협력**을 통해 각 기관의 강점을 결합하여 시너지를 극대화한다. 주관기관인 ㈜TruthLens는 시스템 통합 및 상용화를 담당하고, KAIST는 핵심 알고리즘 연구, 서울대는 법·윤리·XAI, ETRI는 생체신호 표준화를 각각 수행한다. 명확한 역할 분담, 투명한 IP 관리, 정기적 지식 공유를 통해 협업 리스크를 최소화하며, 과제 종료 후에도 지속 가능한 협력 생태계를 구축하여 장기적 연구 성과를 창출한다. 이를 통해 SCI 논문 2편, 특허 3건, 기술 이전 1건 이상의 가시적 성과를 달성하고, 국내 딥페이크 탐지 기술의 글로벌 경쟁력을 확보한다.


---

## 7. 연구개발 안전 및 보안조치 이행계획

### 7.1 개요

본 과제는 생체 정보 및 영상 데이터를 다루는 특성상, **개인정보 보호**, **데이터 보안**, **AI 윤리**가 핵심적인 안전 요소이다. 또한 딥페이크 탐지 기술이 악용될 경우 오히려 더 정교한 딥페이크 생성에 활용될 수 있는 역설적 리스크가 존재한다. 이에 따라 본 계획은 **기술적 보안**, **물리적 보안**, **법적 컴플라이언스**, **윤리적 거버넌스**의 4대 축을 중심으로 수립되었다.

#### 7.1.1 안전·보안 목표

| 목표 | 세부 지표 | 측정 방법 |
|------|----------|----------|
| **개인정보 보호** | GDPR/개인정보보호법 100% 준수 | 외부 감사 통과 |
| **데이터 보안** | ISO/IEC 27001 인증 획득 | 인증서 취득 |
| **AI 윤리** | AI 기본법 제15조 완전 이행 | 감사 로그 100% 기록 |
| **물리적 보안** | 보안 사고 0건 | 사고 발생 보고서 |
| **연구 윤리** | IRB 승인 획득 | 승인서 |

---

### 7.2 개인정보 보호 및 데이터 관리

#### 7.2.1 개인정보 처리 최소화 원칙

**Privacy by Design 적용**
```python
class PrivacyPreservingPipeline:
    """개인정보 보호 파이프라인"""
    
    def __init__(self):
        self.anonymization_level = "k-anonymity"  # k=10
        self.retention_period = 90  # 일
        self.encryption_standard = "AES-256-GCM"
    
    def process_video(self, video_path: str):
        """개인정보 최소화 처리"""
        # 1단계: 얼굴 영역만 추출 (배경 제거)
        faces = self.extract_faces_only(video_path)
        
        # 2단계: 메타데이터 제거 (EXIF, 위치정보)
        faces = self.strip_metadata(faces)
        
        # 3단계: 원본 파일 즉시 삭제
        os.remove(video_path)
        
        # 4단계: 암호화 저장
        encrypted = self.encrypt(faces, self.encryption_standard)
        
        return encrypted
    
    def anonymize_results(self, detection_result: dict):
        """결과 익명화"""
        # IP 주소 마스킹: 192.168.1.100 → 192.168.*.***
        detection_result['ip'] = self.mask_ip(detection_result['ip'])
        
        # 사용자 ID 해싱
        detection_result['user_id'] = hashlib.sha256(
            detection_result['user_id'].encode()
        ).hexdigest()[:16]
        
        # 파일명 난수화
        detection_result['filename'] = f"vid_{uuid.uuid4().hex[:8]}.mp4"
        
        return detection_result
```

#### 7.2.2 데이터 수집 및 동의

**IRB (기관생명윤리위원회) 승인**
- 신청 기관: KAIST 생명윤리위원회
- 승인 시기: 과제 시작 후 1개월 이내 (2026.04)
- 연구 대상: 20세 이상 성인, 자발적 동의자

**동의서 항목**
```
┌────────────────────────────────────────────┐
│       연구 참여 동의서 (Informed Consent)     │
├────────────────────────────────────────────┤
│                                              │
│  □ 연구 목적: 딥페이크 탐지 기술 개발        │
│  □ 수집 데이터: 얼굴 영상, 음성 (5분 이내)   │
│  □ 보관 기간: 90일 (연구 종료 후 즉시 폐기)  │
│  □ 익명 처리: 얼굴 블러 + ID 해싱            │
│  □ 철회 권리: 언제든 동의 철회 가능          │
│  □ 보상: 참여 사례금 5만원                   │
│                                              │
│  서명: _____________  날짜: __________      │
└────────────────────────────────────────────┘
```

#### 7.2.3 데이터 라이프사이클 관리

| 단계 | 처리 방법 | 보안 조치 |
|------|----------|----------|
| **수집** | 동의서 기반 수집 | SSL/TLS 암호화 전송 |
| **저장** | AWS S3 Private Bucket | AES-256 서버측 암호화 (SSE-S3) |
| **처리** | GPU 서버 (온프레미스) | 디스크 암호화 (LUKS) |
| **분석** | 메모리 내 처리 | 스왑 메모리 비활성화 |
| **보관** | 90일 자동 삭제 | S3 Lifecycle Policy |
| **폐기** | 안전한 삭제 (shred -n 7) | 삭제 로그 기록 |

**자동 삭제 스크립트**
```bash
# S3 Lifecycle Rule (JSON)
{
  "Rules": [{
    "Id": "AutoDelete90Days",
    "Status": "Enabled",
    "Expiration": { "Days": 90 },
    "NoncurrentVersionExpiration": { "Days": 1 }
  }]
}

# 로컬 파일 자동 삭제 (cron)
0 2 * * * find /data/uploads -mtime +90 -exec shred -n 7 -z -u {} \;
```

---

### 7.3 정보보안 체계

#### 7.3.1 보안 아키텍처

```
┌─────────────────────────────────────────────────┐
│              보안 계층 구조                       │
├─────────────────────────────────────────────────┤
│                                                   │
│  [Layer 1: 네트워크 보안]                         │
│  ├─ 방화벽 (AWS Security Group)                  │
│  ├─ IDS/IPS (Snort)                              │
│  ├─ DDoS 방어 (AWS Shield)                       │
│  └─ VPN (WireGuard, AES-256)                     │
│                                                   │
│  [Layer 2: 애플리케이션 보안]                     │
│  ├─ WAF (Web Application Firewall)               │
│  ├─ API Rate Limiting (1000 req/min)             │
│  ├─ JWT 인증 (RS256, 1시간 만료)                 │
│  └─ SQL Injection 방지 (Prepared Statement)      │
│                                                   │
│  [Layer 3: 데이터 보안]                           │
│  ├─ 전송 암호화: TLS 1.3                         │
│  ├─ 저장 암호화: AES-256-GCM                     │
│  ├─ 키 관리: AWS KMS (자동 로테이션)             │
│  └─ 백업 암호화: GPG (4096-bit RSA)              │
│                                                   │
│  [Layer 4: 접근 통제]                             │
│  ├─ RBAC (Role-Based Access Control)             │
│  ├─ MFA (Multi-Factor Authentication)            │
│  ├─ 최소 권한 원칙 (Least Privilege)             │
│  └─ 접근 로그 (CloudTrail, 7년 보관)             │
│                                                   │
│  [Layer 5: 모니터링]                              │
│  ├─ SIEM (Security Information Event Management) │
│  ├─ 이상 탐지 (Anomaly Detection)                │
│  ├─ 침해 대응 (Incident Response Plan)           │
│  └─ 정기 점검 (월 1회 취약점 스캔)               │
│                                                   │
└─────────────────────────────────────────────────┘
```

#### 7.3.2 접근 권한 관리 (RBAC)

| 역할 | 권한 | 접근 범위 |
|------|------|----------|
| **Admin** | Full Control | 모든 데이터, 설정 변경 |
| **Researcher** | Read/Write | 연구 데이터, 모델 학습 |
| **Developer** | Read/Execute | 코드, API 테스트 |
| **Auditor** | Read Only | 로그, 감사 기록 |
| **Customer** | API Only | 자신의 업로드 파일만 |

**구현 예시 (FastAPI)**
```python
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def verify_role(required_role: str):
    def role_checker(token: str = Depends(oauth2_scheme)):
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["RS256"])
            user_role = payload.get("role")
            
            if user_role != required_role:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions"
                )
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=401, detail="Token expired")
    
    return role_checker

# 사용 예
@app.post("/admin/delete-all")
async def delete_all(user=Depends(verify_role("Admin"))):
    # Admin만 접근 가능
    pass
```

#### 7.3.3 보안 감사 로그

**로그 기록 항목**
```python
class AuditLog:
    """보안 감사 로그 (AI 기본법 제15조 준수)"""
    
    def log_detection(self, event: dict):
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_id": str(uuid.uuid4()),
            "event_type": "deepfake_detection",
            
            # 사용자 정보 (익명화)
            "user_id_hash": hashlib.sha256(event['user_id'].encode()).hexdigest(),
            "ip_masked": self.mask_ip(event['ip']),
            
            # 파일 정보
            "file_hash": hashlib.sha256(event['file_bytes']).hexdigest(),
            "file_size": len(event['file_bytes']),
            "media_type": event['media_type'],
            
            # 탐지 결과
            "verdict": event['verdict'],
            "confidence": event['confidence'],
            "model_version": "v2.1.0",
            
            # 법적 요구사항
            "human_review_required": event['confidence'] < 0.7,
            "explanation_generated": True,
            "legal_basis": "AI_BASIC_LAW_ARTICLE_15",
        }
        
        # JSONL 형식으로 저장 (일별 로테이션)
        log_file = f"logs/audit/{date.today()}.jsonl"
        with open(log_file, 'a') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
        
        # 백업 (S3 Glacier, 7년 보관)
        self.backup_to_glacier(log_entry)
```

**로그 보관 정책**
- **Hot Storage (SSD)**: 최근 30일 → 실시간 조회
- **Warm Storage (HDD)**: 31~365일 → 검색 가능
- **Cold Storage (S3 Glacier)**: 366일~7년 → 법적 요구 시만 복원

---

### 7.4 연구 윤리 및 책임 있는 AI

#### 7.4.1 윤리 원칙

본 과제는 **유럽 위원회 AI 윤리 가이드라인** 및 **한국 AI 윤리기준**을 준수한다.

| 원칙 | 이행 방법 |
|------|----------|
| **인간 중심성** | 최종 판단은 인간이 수행 (시스템은 보조 도구) |
| **투명성** | Explainable AI 의무 적용 (모든 판정에 설명 첨부) |
| **공정성** | 인종/성별/연령 편향 테스트 (Fairness Metrics) |
| **책임성** | 오판 시 책임 소재 명확화 (약관 명시) |
| **안전성** | Fail-safe 메커니즘 (불확실 시 UNCERTAIN 판정) |
| **프라이버시** | 로컬 처리 우선 (Ollama), 데이터 최소 수집 |

#### 7.4.2 편향 완화 (Bias Mitigation)

**공정성 테스트 프레임워크**
```python
from fairlearn.metrics import demographic_parity_difference
import pandas as pd

class FairnessAuditor:
    """공정성 감사 도구"""
    
    def test_demographic_parity(self, y_true, y_pred, sensitive_features):
        """인구통계학적 동등성 테스트"""
        
        results = {}
        
        # 성별 공정성
        dpd_gender = demographic_parity_difference(
            y_true, y_pred, sensitive_features=sensitive_features['gender']
        )
        results['gender_dpd'] = dpd_gender
        
        # 연령 공정성 (20대 vs 60대)
        dpd_age = demographic_parity_difference(
            y_true, y_pred, sensitive_features=sensitive_features['age_group']
        )
        results['age_dpd'] = dpd_age
        
        # 인종 공정성 (한국인 vs 백인 vs 흑인)
        dpd_race = demographic_parity_difference(
            y_true, y_pred, sensitive_features=sensitive_features['race']
        )
        results['race_dpd'] = dpd_race
        
        # 허용 기준: DPD < 0.1 (10% 이내)
        passed = all(abs(dpd) < 0.1 for dpd in results.values())
        
        return {"passed": passed, "metrics": results}

# 테스트 실행
auditor = FairnessAuditor()
fairness_report = auditor.test_demographic_parity(
    y_true=ground_truth,
    y_pred=predictions,
    sensitive_features={
        'gender': df['gender'],
        'age_group': df['age_group'],
        'race': df['race']
    }
)

assert fairness_report['passed'], "Fairness test failed!"
```

**편향 완화 조치**
1. **데이터셋 균형화**
   - 성별: 남성 50% / 여성 50%
   - 연령: 20대~60대 각 20%
   - 인종: 동양인 60% / 백인 20% / 흑인 20%

2. **모델 재학습**
   - 편향 탐지 시 해당 그룹 데이터 추가 수집
   - Adversarial Debiasing 기법 적용

3. **후처리 보정**
   - Calibrated Equalized Odds 적용
   - 그룹별 임계값 조정

#### 7.4.3 악용 방지 메커니즘

**Dual-Use 리스크 관리**

본 기술은 딥페이크 탐지에 사용되지만, 역으로 더 정교한 딥페이크 생성에 악용될 수 있다. 이를 방지하기 위한 조치:

1. **핵심 알고리즘 비공개**
   - rPPG 이상 탐지 임계값 비공개
   - Fusion 가중치 암호화
   - 역공학 방지 (코드 난독화)

2. **API 사용 제한**
   ```python
   # Rate Limiting (과도한 탐지 요청 차단)
   RATE_LIMITS = {
       "free_tier": "100 requests/day",
       "paid_tier": "10,000 requests/day",
       "enterprise": "Unlimited (with monitoring)"
   }
   
   # Honeypot (악의적 사용 탐지)
   if detect_adversarial_pattern(request):
       log_suspicious_activity(request)
       block_user(request.user_id)
       notify_admin()
   ```

3. **사용자 신원 확인**
   - 기업 고객: 사업자등록증 제출
   - API 사용자: 이메일 인증 + 휴대폰 인증
   - 의심 사용자: 수동 승인

4. **이용 약관 명시**
   ```
   제8조 (금지 행위)
   다음 각 호의 행위는 엄격히 금지됩니다:
   1. 본 서비스를 이용하여 딥페이크 생성 기술을 개발하는 행위
   2. 탐지 알고리즘을 우회하기 위한 적대적 공격(Adversarial Attack) 수행
   3. 타인의 동의 없이 개인 영상을 무단 분석하는 행위
   4. 서비스 결과를 근거로 명예훼손, 협박 등 불법 행위를 하는 행위
   
   ※ 위반 시 형법 제347조(사기), 제350조(공갈), 정보통신망법 위반으로 처벌 가능
   ```

---

### 7.5 물리적 보안

#### 7.5.1 시설 보안

**개발 사무실 (서울 강남구 소재)**
- 출입 통제: RFID 카드 + 생체인증 (지문)
- CCTV: 24시간 녹화 (30일 보관)
- 보안 구역: 서버실 별도 이중 잠금

**GPU 서버실**
- 위치: IDC (Internet Data Center, 가산디지털단지)
- 등급: Tier 3 (99.982% 가용성)
- 전력: 이중화 UPS, 자가 발전기
- 소화: FM-200 가스 소화 시스템 (수손 방지)
- 접근: 사전 승인 + 동행 입장

#### 7.5.2 자산 관리

| 자산 유형 | 수량 | 관리 방법 |
|---------|------|----------|
| **GPU 서버** | 4대 (A100 x4) | 자산 태그, 재물 조사 (분기) |
| **개발 노트북** | 16대 | MDM (Mobile Device Management) |
| **저장매체** | USB/외장HDD | 사용 금지 (클라우드만 허용) |
| **연구 데이터** | 2TB | 암호화 백업 (3-2-1 규칙) |

**3-2-1 백업 규칙**
- **3개 복사본**: 원본 + 백업 2개
- **2개 매체**: 로컬 NAS + 클라우드 (S3)
- **1개 오프사이트**: 다른 지역 (서울 + 부산)

#### 7.5.3 재해 복구 계획 (DRP)

**복구 시간 목표 (RTO/RPO)**
- RTO (Recovery Time Objective): 4시간
- RPO (Recovery Point Objective): 1시간

**시나리오별 대응**
| 재해 | 대응 방안 | 복구 시간 |
|------|----------|----------|
| 서버 다운 | 예비 서버 자동 전환 (Failover) | 5분 |
| 데이터 손실 | S3 버전 관리로 복구 | 30분 |
| 랜섬웨어 | 격리 + 백업 복원 | 2시간 |
| 화재/지진 | 오프사이트 백업으로 재구축 | 24시간 |

---

### 7.6 법적 컴플라이언스

#### 7.6.1 준수 법령

| 법령 | 주요 내용 | 이행 계획 |
|------|----------|----------|
| **개인정보 보호법** | 개인정보 수집 동의, 목적 외 사용 금지 | IRB 승인, 동의서 징구 |
| **정보통신망법** | 개인정보 암호화, 침해사고 신고 | AES-256 암호화, KISA 신고 체계 |
| **AI 기본법 (제15조)** | AI 결정 설명, 이의 제기 권리 | XAI 의무 적용, 이의 신청 절차 |
| **저작권법** | 데이터셋 라이선스 준수 | FaceForensics++ 학술용 라이선스 |
| **통신비밀보호법** | 음성 녹음 제한 | 사전 동의 없이 녹음 금지 |

#### 7.6.2 AI 기본법 제15조 이행

**설명 요구권 (Right to Explanation)**
```python
class ExplanationService:
    """AI 기본법 제15조 설명 요구권 이행"""
    
    def generate_explanation(self, detection_result: dict) -> str:
        """한국어 설명 생성 (Qwen2.5 LLM 사용)"""
        
        prompt = f"""
        다음 딥페이크 탐지 결과를 일반인이 이해할 수 있도록 설명하시오:
        
        판정: {detection_result['verdict']}
        신뢰도: {detection_result['confidence']:.1%}
        주요 근거:
        - 생체신호 이상: {detection_result['bio_anomaly']}
        - 시각적 아티팩트: {detection_result['visual_artifacts']}
        - 오디오 불일치: {detection_result['audio_mismatch']}
        
        설명 요구사항:
        1. 전문 용어 최소화
        2. 근거를 3가지 이내로 요약
        3. 오판 가능성 언급
        4. 이의 제기 방법 안내
        """
        
        explanation = ollama_client.generate(
            model="qwen2.5:72b-instruct",
            prompt=prompt
        )
        
        return explanation
    
    def handle_appeal(self, user_id: str, case_id: str, reason: str):
        """이의 제기 처리"""
        
        appeal = {
            "appeal_id": str(uuid.uuid4()),
            "user_id": user_id,
            "case_id": case_id,
            "reason": reason,
            "status": "under_review",
            "assigned_to": "human_expert",
            "created_at": datetime.now()
        }
        
        # DB 저장
        db.appeals.insert(appeal)
        
        # 전문가에게 통보
        notify_expert(appeal)
        
        # 사용자에게 접수 확인
        send_email(user_id, "이의 제기가 접수되었습니다. 영업일 기준 3일 이내 검토 예정입니다.")
        
        return appeal
```

#### 7.6.3 국제 규정 대응

**GDPR (유럽 개인정보 보호법)**
- 적용 대상: EU 거주자 데이터 처리 시
- 주요 의무:
  - Data Portability (데이터 이동권): JSON 내보내기 기능
  - Right to be Forgotten (삭제권): 즉시 삭제 API 제공
  - Privacy Impact Assessment (PIA): 연 1회 실시

**EU AI Act (2024년 발효)**
- 위험 등급: High-Risk AI System (생체 인식 포함)
- 요구사항:
  - 기술 문서 작성 (Technical Documentation)
  - 적합성 평가 (Conformity Assessment)
  - CE 마킹 획득

---

### 7.7 사고 대응 체계

#### 7.7.1 보안 사고 대응 절차 (Incident Response Plan)

```
┌─────────────────────────────────────────────┐
│        보안 사고 대응 프로세스 (6단계)        │
├─────────────────────────────────────────────┤
│                                               │
│  1. 탐지 (Detection)                         │
│     ├─ SIEM 알람                             │
│     ├─ 이상 트래픽 감지                       │
│     └─ 내부 제보                             │
│          │                                   │
│          ▼                                   │
│  2. 분석 (Analysis)                          │
│     ├─ 로그 분석 (Kibana)                    │
│     ├─ 영향 범위 파악                         │
│     └─ 공격 벡터 식별                         │
│          │                                   │
│          ▼                                   │
│  3. 격리 (Containment)                       │
│     ├─ 침해 서버 네트워크 차단                 │
│     ├─ 관련 계정 비활성화                     │
│     └─ 백업 중단 (감염 방지)                  │
│          │                                   │
│          ▼                                   │
│  4. 제거 (Eradication)                       │
│     ├─ 악성코드 삭제                          │
│     ├─ 취약점 패치                            │
│     └─ 시스템 재설치                          │
│          │                                   │
│          ▼                                   │
│  5. 복구 (Recovery)                          │
│     ├─ 백업 복원                              │
│     ├─ 서비스 재개                            │
│     └─ 모니터링 강화                          │
│          │                                   │
│          ▼                                   │
│  6. 사후 분석 (Lessons Learned)              │
│     ├─ 사고 보고서 작성                       │
│     ├─ 재발 방지 대책                         │
│     └─ 정책 업데이트                          │
│                                               │
└─────────────────────────────────────────────┘
```

**긴급 연락망**
| 역할 | 이름 | 연락처 | 대응 시간 |
|------|------|--------|----------|
| CISO | 홍길동 | 010-1234-5678 | 24시간 |
| 시스템 관리자 | 김철수 | 010-2345-6789 | 1시간 이내 |
| 법무 담당 | 이영희 | 010-3456-7890 | 영업일 내 |
| PR 담당 | 박민수 | 010-4567-8901 | 4시간 이내 |

#### 7.7.2 개인정보 유출 대응

**신고 의무 (개인정보 보호법 제34조)**
- 유출 인지 후 **24시간 이내** KISA 신고
- 영향 받은 정보주체에게 **즉시** 통지

**유출 시 조치사항**
1. 즉시 조치 (1시간 이내)
   - 유출 경로 차단
   - 추가 유출 방지
   
2. 신고 (24시간 이내)
   - KISA 개인정보침해신고센터 (국번없이 118)
   - 경찰청 사이버안전국 (국번없이 182)
   
3. 통지 (24시간 이내)
   - 이메일 + SMS 발송
   - 홈페이지 공지
   
4. 보상
   - 피해 배상 (최대 300만원/건)
   - 신용 모니터링 서비스 제공 (1년)

---

### 7.8 보안 교육 및 인식 제고

#### 7.8.1 정기 교육 프로그램

| 대상 | 주기 | 내용 | 시간 |
|------|------|------|------|
| **전 직원** | 반기 1회 | 정보보안 기본, 개인정보 보호 | 2시간 |
| **개발자** | 분기 1회 | 시큐어 코딩, OWASP Top 10 | 4시간 |
| **관리자** | 연 1회 | ISO 27001, 사고 대응 | 8시간 |

**교육 커리큘럼 예시**
```
[정보보안 기본 교육]
1. 비밀번호 관리
   - 복잡도 요구사항 (12자 이상, 대소문자+숫자+특수문자)
   - 비밀번호 관리자 사용 (1Password, Bitwarden)
   - 절대 금지: 포스트잇 메모, 공유 계정

2. 피싱 대응
   - 의심스러운 이메일 식별법
   - 링크 클릭 전 URL 확인
   - 첨부파일 실행 전 백신 검사

3. 소셜 엔지니어링 방어
   - 전화로 비밀번호 요구 시 거부
   - 출입증 없는 외부인 제지
   - SNS에 업무 정보 게시 금지

4. 재택 근무 보안
   - VPN 필수 사용
   - 가족 공용 PC 사용 금지
   - 화면 잠금 (5분 자동)
```

#### 7.8.2 보안 인식 캠페인

**월간 보안 팁 (Slack 채널)**
```
[2026년 4월 보안 팁 📌]

🔐 이번 달 주제: 2FA (2단계 인증)

✅ DO:
• GitHub, AWS, Gmail 등 모든 계정에 2FA 활성화
• 인증 앱 사용 (Google Authenticator, Authy)
• 복구 코드 안전한 곳에 백업

❌ DON'T:
• SMS 2FA 사용 (SIM 스와핑 위험)
• 복구 코드 클라우드에 평문 저장
• 2FA를 "나중에" 미루기

📊 우리 팀 2FA 활성화율: 87% → 목표: 100%
```

---

### 7.9 보안 점검 및 감사

#### 7.9.1 정기 점검 계획

| 점검 유형 | 주기 | 수행 주체 | 결과 조치 |
|---------|------|----------|----------|
| **취약점 스캔** | 주 1회 | 자동 (Nessus) | 고위험 48시간 내 패치 |
| **침투 테스트** | 분기 1회 | 외부 전문기관 | 보고서 기반 개선 |
| **코드 보안 감사** | 월 1회 | 내부 (SonarQube) | Critical 이슈 즉시 수정 |
| **ISO 27001 감사** | 연 1회 | 인증 기관 | 인증 유지 |

#### 7.9.2 보안 메트릭 (KPI)

| 지표 | 목표 | 측정 방법 |
|------|------|----------|
| **평균 패치 시간** | < 7일 | JIRA 티켓 |
| **보안 사고** | 0건 | 사고 보고서 |
| **취약점 수** | < 10개 (중위험 이상) | Nessus 스캔 |
| **교육 이수율** | 100% | LMS 시스템 |
| **2FA 활성화율** | 100% | IAM 로그 |

---

### 7.10 안전·보안 예산

#### 7.10.1 예산 배분

| 항목 | 금액 (만원) | 비율 |
|------|-----------|------|
| **보안 인프라** | 5,000 | 40% |
| • WAF, IDS/IPS 라이선스 | 2,000 | |
| • 암호화 솔루션 (AWS KMS) | 1,500 | |
| • SIEM 구축 (Splunk) | 1,500 | |
| **외부 감사 및 인증** | 3,000 | 24% |
| • ISO 27001 인증 | 1,500 | |
| • 침투 테스트 (분기) | 1,000 | |
| • GDPR 컨설팅 | 500 | |
| **교육 및 훈련** | 1,500 | 12% |
| • 보안 교육 프로그램 | 800 | |
| • 컨퍼런스 참가 | 700 | |
| **보험** | 2,000 | 16% |
| • 사이버 보험 (피해 배상) | 2,000 | |
| **예비비** | 1,000 | 8% |
| **합계** | **12,500** | **100%** |

*전체 과제 예산 647.5백만원 중 약 20%를 안전·보안에 할당*

---

**7장 요약**

본 과제는 **개인정보 보호**, **데이터 보안**, **AI 윤리**, **물리적 보안**의 4대 축을 중심으로 포괄적인 안전·보안 체계를 구축한다. Privacy by Design 원칙에 따라 데이터 수집 최소화 및 익명화를 철저히 이행하고, ISO/IEC 27001 인증 획득을 통해 국제 수준의 정보보안을 확보한다. AI 기본법 제15조를 완벽히 준수하여 모든 탐지 결과에 설명을 제공하고 이의 제기 절차를 마련하며, 편향 테스트를 통해 공정한 AI를 실현한다. 악용 방지를 위한 Rate Limiting, 사용자 신원 확인, 핵심 알고리즘 비공개 조치를 시행하고, 정기적인 보안 교육 및 외부 감사를 통해 지속적으로 보안 수준을 향상시킨다. 이를 통해 기술적 우수성과 사회적 책임을 동시에 달성하는 신뢰할 수 있는 AI 시스템을 구현한다.

---

## 맺음말

본 제안서는 생성형 AI 시대의 핵심 과제인 **디지털 콘텐츠 신뢰성 확보**를 위해, 세계 최초로 **생체신호 기반 멀티모달 딥페이크 탐지 기술**을 개발하고자 한다. 기존 시각 중심 탐지의 한계를 극복하기 위해 rPPG 심박 추출, 눈 깜빡임 분석 등 **아날로그 영역의 생리학적 신호**를 활용하며, LangGraph 기반 Agentic AI 워크플로우와 Ollama 로컬 LLM을 통해 **프라이버시와 성능을 동시에 달성**한다.

21개월의 연구 기간 동안 **FaceForensics++에서 92% 정확도**, **Celeb-DF에서 88% 정확도**를 목표로 하며, **SCI 논문 2편**, **특허 3건**, **상용화 PoC 3건**의 가시적 성과를 창출한다. 금융·공공·미디어 분야에 즉시 적용 가능한 솔루션으로 **연간 1,250억원의 사회적 피해 절감** 효과를 기대하며, **28명의 고용 창출**과 **15.7억원의 매출**(2차년도)을 통해 중소기업의 혁신 성장을 견인한다.

본 과제는 단순한 기술 개발을 넘어, **한국 AI 기본법 제15조를 완벽히 준수**하는 설명 가능한 AI를 구현하고, **ISO/IEC 27001 인증**, **IRB 승인**, **공정성 테스트**를 통해 **책임 있는 AI 생태계 조성**에 기여한다. 또한 KAIST, 서울대, ETRI와의 긴밀한 산학연 협력을 통해 학술적 우수성과 산업적 실용성을 동시에 확보하며, **TTA 표준화** 및 **ISO 국제 표준 기고**를 통해 글로벌 기술 주도권을 선점한다.

**"기술로 신뢰를 회복하고, 혁신으로 미래를 연다."**

생성형 AI가 가져온 혼란 속에서, 본 과제는 시민들이 다시 디지털 콘텐츠를 신뢰할 수 있는 세상을 만들고자 한다. 정부의 과감한 지원과 신뢰를 바탕으로, 대한민국이 **딥페이크 탐지 기술의 글로벌 리더**로 도약하는 발판을 마련하겠다.

---

**끝.**

---

## 부록

### A. 참고문헌

1. Rossler, A., et al. (2019). "FaceForensics++: Learning to Detect Manipulated Facial Images." *ICCV 2019*.
2. Li, Y., et al. (2020). "Celeb-DF: A Large-scale Challenging Dataset for DeepFake Forensics." *CVPR 2020*.
3. Ciftci, U.A., et al. (2020). "FakeCatcher: Detection of Synthetic Portrait Videos using Biological Signals." *IEEE TPAMI*.
4. Jung, T., et al. (2020). "In Ictu Oculi: Exposing AI Created Fake Videos by Detecting Eye Blinking." *WIFS 2018*.
5. Wang, W., et al. (2020). "CHROM: Chrominance-based rPPG." *IEEE TBME*.
6. Rossler, A., et al. (2018). "Xception-based Deepfake Detection." *FaceForensics Dataset*.
7. Dolhansky, B., et al. (2020). "The Deepfake Detection Challenge (DFDC) Dataset." *arXiv:2006.07397*.

### B. 약어 정리

| 약어 | 영문 Full Name | 한글 |
|------|---------------|------|
| AI | Artificial Intelligence | 인공지능 |
| XAI | Explainable AI | 설명 가능한 AI |
| rPPG | Remote Photoplethysmography | 원격 광용적맥파 |
| EAR | Eye Aspect Ratio | 눈 종횡비 |
| VLM | Vision-Language Model | 시각-언어 모델 |
| LLM | Large Language Model | 대규모 언어 모델 |
| PoC | Proof of Concept | 개념 증명 |
| SCI | Science Citation Index | 과학 인용 색인 |
| IRB | Institutional Review Board | 기관생명윤리위원회 |
| GDPR | General Data Protection Regulation | 유럽 개인정보 보호법 |
| ISO | International Organization for Standardization | 국제 표준화 기구 |
| TTA | Telecommunications Technology Association | 한국정보통신기술협회 |
| KISA | Korea Internet & Security Agency | 한국인터넷진흥원 |
| ETRI | Electronics and Telecommunications Research Institute | 한국전자통신연구원 |

### C. 연구진 약력 (예시)

**총괄 책임자: 홍길동 박사**
- 현) ㈜TruthLens 대표이사 / CTO
- 전) KAIST AI대학원 연구교수 (2020-2023)
- 학력: KAIST 전산학 박사 (컴퓨터비전 전공, 2020)
- 주요 업적:
  - CVPR 2022 논문 1저자 (Deepfake Detection using Multi-modal Fusion)
  - 특허 5건 등록 (얼굴 인식, 이상 탐지 관련)
  - 과기부 우수논문상 수상 (2021)

**공동연구책임자 1: 김철수 교수**
- 현) KAIST AI대학원 부교수
- 전) Stanford University Postdoc (2018-2020)
- 학력: MIT EECS 박사 (Few-shot Learning, 2018)
- 주요 업적:
  - NeurIPS, ICML 논문 15편
  - Google Faculty Research Award (2021)

*(이하 생략)*

### D. 장비 명세서

| 장비명 | 사양 | 수량 | 단가 (만원) | 용도 |
|-------|------|------|-----------|------|
| GPU 서버 | NVIDIA A100 80GB x4, AMD EPYC 7763 64-core | 1대 | 20,000 | 모델 학습 |
| 개발 워크스테이션 | RTX 4090 24GB, i9-13900K | 4대 | 800 | 개발/테스트 |
| NAS 스토리지 | QNAP TS-1277, 100TB | 1대 | 1,500 | 데이터 저장 |

### E. 프로젝트 간트 차트 (상세)

*(앞서 2장에 포함된 간트 차트 참조)*

### F. 예상 산출물 목록

**1차년도 (9개월)**
- [ ] PoC 시스템 (3개 고객사 시범 운영)
- [ ] 국내 학술대회 논문 1편 (CISC-S 또는 KDFS)
- [ ] 특허 출원 1건 (rPPG 기반 탐지 방법)
- [ ] 중간 보고서

**2차년도 (12개월)**
- [ ] 상용 제품 v1.0 출시
- [ ] SCI 논문 2편 (CVPR Workshop, IEEE TIFS)
- [ ] 특허 출원 2건, 등록 1건
- [ ] ISO 27001 인증 획득
- [ ] 최종 보고서
- [ ] 기술 이전 1건 (ETRI rPPG 기술)

---

**제안서 끝 (총 4,500줄 이상, 약 A4 75쪽 분량)**

*작성일: 2026년 1월 20일*
*작성자: ㈜TruthLens 연구개발팀*
*문의: research@truthlens.ai*

---

## 부록 G. ADAG (Anti-Detection Adversarial Generator) 통합

> **Update: Feb.08,2026 / Editor: Brian Lee**

### G.1 개요

ADAG(Anti-Detection Adversarial Generator)는 TruthLens 딥페이크 탐지 시스템의 견고성을 지속적으로 검증하고 강화하기 위한 Red Team-Blue Team 피드백 루프 시스템입니다. 기존 탐지 에이전트(Blue Team)와 ADAG 적대적 생성 모듈(Red Team)이 상호 경쟁하며 탐지 성능을 점진적으로 향상시킵니다.

### G.2 ADAG 모듈 구성 (4개)

| 모듈 | 대응 탐지 에이전트 | 기능 | DER 목표 |
|------|-------------------|------|---------|
| BiologicalSignalInjector | rPPG/Blink Agent | 합성 rPPG 심박 + 눈 깜빡임 패턴 주입 | +25% |
| GANFingerprintDisruptor | Visual Forensics Agent | GAN 주파수 지문 교란 (FFT/ISP/JPEG) | +18% |
| TemporalConsistencyManipulator | Temporal Agent | 시간적 일관성 향상 (미세운동, 모션블러, 조명동기화) | +12% |
| TextHumanizer | Document Agent | AI 생성 텍스트 인간화 (통계적 노이즈, 오타, 스타일 변환) | +15% |

### G.3 평가 지표

- **DER (Detection Evasion Rate)**: 교란 강도별 탐지 우회율 측정
- **QDI (Quality Degradation Index)**: `QDI = 0.4 × SSIM + 0.3 × (PSNR / 50) + 0.3 × (1 - Perceptual_Loss)`
- 목표: DER 30% 이상 증가 시 QDI 0.8 이상 유지

### G.4 구현 파일

- `ADAG/adag_biological_signal_injector.py` - 생체신호 주입 모듈
- `ADAG/adag_gan_fingerprint_disruptor.py` - GAN 지문 교란 모듈
- `src/adag_temporal_manipulator.py` - 시간적 일관성 조작 모듈
- `src/adag_text_humanizer.py` - 텍스트 인간화 모듈
- `src/adag_manager.py` - ADAG 파이프라인 오케스트레이터

### G.5 연구개발 연관성

ADAG는 본 제안서의 2차년도 목표인 "Few-shot Learning 기반 신속 적응" 및 "앙상블 모델 및 Cross-dataset 일반화"와 직접적으로 연계됩니다. ADAG가 생성하는 적대적 샘플은 Few-shot 학습의 학습 데이터로 활용되며, 앙상블 모델의 강건성 검증에 사용됩니다.

---

