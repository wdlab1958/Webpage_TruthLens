// New OCR and Korean Report Terms (Phase 3 & 5)
const newGlossaryTerms = {
    "PaddleOCR": {
        icon: "📝",
        title: "PaddleOCR",
        content: `
            <h3>개요</h3>
            <p><strong>PaddleOCR</strong>은 PaddlePaddle 기반의 고성능 OCR(Optical Character Recognition) 라이브러리입니다.</p>
            
            <h3>주요 기능</h3>
            <ul>
                <li><strong>다국어 지원</strong>: 한국어, 영어, 중국어 등 80+ 언어</li>
                <li><strong>고속 처리</strong>: 5-10 frames/sec</li>
                <li><strong>높은 정확도</strong>: 85-95% (한국어 텍스트)</li>
                <li><strong>바운딩 박스</strong>: 텍스트 위치 정보 제공</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <ul>
                <li><strong>자막 추출</strong>: 영상에서 자막 텍스트 추출</li>
                <li><strong>문서 분석</strong>: 신분증, 계약서 등의 텍스트 인식</li>
                <li><strong>시간적 추적</strong>: 프레임별 텍스트 변화 감지</li>
            </ul>
            
            <h3>성능</h3>
            <p>메모리: ~2GB RAM, 속도: 5-10 fps</p>
        `
    },
    "텍스트 추출": {
        icon: "🔤",
        title: "텍스트 추출 (Text Extraction)",
        content: `
            <h3>개요</h3>
            <p>이미지나 영상에서 텍스트를 자동으로 인식하고 추출하는 기술입니다.</p>
            
            <h3>추출 정보</h3>
            <ul>
                <li><strong>텍스트 내용</strong>: 인식된 문자열</li>
                <li><strong>바운딩 박스</strong>: 텍스트 위치 좌표</li>
                <li><strong>신뢰도</strong>: 인식 정확도 (0.0 ~ 1.0)</li>
                <li><strong>타임스탬프</strong>: 영상에서의 시간 정보</li>
            </ul>
            
            <h3>딥페이크 탐지 활용</h3>
            <ul>
                <li>자막과 음성의 불일치 탐지</li>
                <li>문서 위조 흔적 발견</li>
                <li>텍스트 조작 패턴 분석</li>
            </ul>
        `
    },
    "바운딩 박스": {
        icon: "📦",
        title: "바운딩 박스 (Bounding Box)",
        content: `
            <h3>개요</h3>
            <p>객체나 텍스트를 둘러싸는 사각형 영역의 좌표 정보입니다.</p>
            
            <h3>좌표 형식</h3>
            <p>4개의 점으로 표현: [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]</p>
            
            <h3>활용</h3>
            <ul>
                <li><strong>위치 추적</strong>: 프레임 간 텍스트 이동 감지</li>
                <li><strong>크기 분석</strong>: 텍스트 크기 변화 탐지</li>
                <li><strong>영역 분석</strong>: 텍스트 주변의 시각적 아티팩트 검사</li>
            </ul>
        `
    },
    "Whisper": {
        icon: "🎤",
        title: "Whisper (OpenAI)",
        content: `
            <h3>개요</h3>
            <p><strong>Whisper</strong>는 OpenAI가 개발한 자동 음성 인식(ASR) 모델입니다.</p>
            
            <h3>모델 크기</h3>
            <ul>
                <li><strong>tiny</strong>: 39M 파라미터, 가장 빠름</li>
                <li><strong>base</strong>: 74M 파라미터, TruthLens 기본 사용</li>
                <li><strong>small</strong>: 244M 파라미터</li>
                <li><strong>medium</strong>: 769M 파라미터</li>
                <li><strong>large</strong>: 1550M 파라미터, 가장 정확</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <ul>
                <li><strong>오디오 전사</strong>: 음성을 텍스트로 변환</li>
                <li><strong>자막 검증</strong>: OCR 자막과 비교</li>
                <li><strong>타임스탬프</strong>: 세그먼트별 시간 정보 제공</li>
            </ul>
            
            <h3>성능</h3>
            <p>base 모델: ~1x realtime, 메모리: ~4GB RAM</p>
        `
    },
    "크로스 모달": {
        icon: "🔀",
        title: "크로스 모달 검증 (Cross-Modal Verification)",
        content: `
            <h3>개요</h3>
            <p>서로 다른 종류의 데이터(오디오, 비디오, 텍스트)를 비교하여 일관성을 검증하는 기술입니다.</p>
            
            <h3>검증 유형</h3>
            <ul>
                <li><strong>Audio-Text</strong>: 음성 전사 vs OCR 자막</li>
                <li><strong>Visual-Text</strong>: VLM 분석 vs 추출 텍스트</li>
                <li><strong>Temporal</strong>: 시간에 따른 텍스트 일관성</li>
            </ul>
            
            <h3>탐지 기준</h3>
            <ul>
                <li><strong>일치</strong>: 유사도 > 70%</li>
                <li><strong>의심</strong>: 유사도 50-70%</li>
                <li><strong>불일치</strong>: 유사도 < 50% (조작 가능성)</li>
            </ul>
            
            <h3>장점</h3>
            <p>단일 모달리티로는 찾기 어려운 교묘한 조작도 탐지할 수 있습니다.</p>
        `
    },
    "자막 검증": {
        icon: "💬",
        title: "자막 검증 (Subtitle Verification)",
        content: `
            <h3>개요</h3>
            <p>영상의 자막이 실제 음성과 일치하는지 확인하는 기술입니다.</p>
            
            <h3>검증 과정</h3>
            <ol>
                <li><strong>OCR 추출</strong>: 영상에서 자막 텍스트 추출</li>
                <li><strong>음성 전사</strong>: Whisper로 오디오를 텍스트로 변환</li>
                <li><strong>비교 분석</strong>: 두 텍스트의 유사도 계산</li>
                <li><strong>판정</strong>: 불일치 시 조작 의심</li>
            </ol>
            
            <h3>탐지 사례</h3>
            <ul>
                <li>가짜 뉴스 영상의 조작된 자막</li>
                <li>번역 오류를 악용한 왜곡</li>
                <li>맥락을 바꾸는 자막 편집</li>
            </ul>
        `
    },
    "문서 포렌식": {
        icon: "🔍",
        title: "문서 포렌식 (Document Forensics)",
        content: `
            <h3>개요</h3>
            <p>문서 이미지의 진위를 검증하고 위조 흔적을 찾는 기술입니다.</p>
            
            <h3>분석 항목</h3>
            <ul>
                <li><strong>폰트 일관성</strong>: 텍스트 높이 변동 계수 분석</li>
                <li><strong>정렬 상태</strong>: Y 좌표 표준편차 계산</li>
                <li><strong>레이아웃</strong>: 문서 구조의 이상 패턴</li>
                <li><strong>AI 생성 텍스트</strong>: 기계적 패턴 탐지</li>
            </ul>
            
            <h3>대상 문서</h3>
            <ul>
                <li>신분증 (주민등록증, 운전면허증)</li>
                <li>계약서 및 증명서</li>
                <li>금융 문서</li>
            </ul>
            
            <h3>위조 징후</h3>
            <p>폰트 불일치, 정렬 오류, 깨진 문자, 숨겨진 유니코드 등</p>
        `
    },
    "폰트 분석": {
        icon: "🔠",
        title: "폰트 분석 (Font Analysis)",
        content: `
            <h3>개요</h3>
            <p>문서 내 텍스트의 폰트 일관성을 분석하여 위조를 탐지합니다.</p>
            
            <h3>분석 방법</h3>
            <ul>
                <li><strong>높이 분포</strong>: 텍스트 높이의 변동 계수</li>
                <li><strong>간격 분석</strong>: 글자 간격의 일관성</li>
                <li><strong>스타일 검증</strong>: 볼드, 이탤릭 등의 일관성</li>
            </ul>
            
            <h3>판정 기준</h3>
            <ul>
                <li><strong>정상</strong>: 변동 계수 < 0.2</li>
                <li><strong>의심</strong>: 변동 계수 0.2 - 0.3</li>
                <li><strong>위조</strong>: 변동 계수 > 0.3</li>
            </ul>
            
            <h3>활용</h3>
            <p>편집 소프트웨어로 일부 텍스트만 수정한 경우 폰트 불일치가 발생합니다.</p>
        `
    },
    "AI 텍스트 탐지": {
        icon: "🤖",
        title: "AI 생성 텍스트 탐지",
        content: `
            <h3>개요</h3>
            <p>AI(GPT, Claude 등)가 생성한 텍스트를 식별하는 기술입니다.</p>
            
            <h3>AI 텍스트 특징</h3>
            <ul>
                <li><strong>문장 길이 일관성</strong>: 변동 계수 < 0.2</li>
                <li><strong>완벽한 문법</strong>: 오류가 거의 없음</li>
                <li><strong>반복 패턴</strong>: 특정 구조의 반복</li>
                <li><strong>자연스러움 부족</strong>: 미세한 어색함</li>
            </ul>
            
            <h3>탐지 방법</h3>
            <ul>
                <li>문장 길이 분포 분석</li>
                <li>어휘 다양성 측정</li>
                <li>문법 완벽도 검사</li>
            </ul>
            
            <h3>활용 사례</h3>
            <p>AI로 생성된 가짜 리뷰, 뉴스 기사, 계약서 등을 탐지합니다.</p>
        `
    },
    "Qwen2.5": {
        icon: "🇰🇷",
        title: "Qwen2.5 (통의천문)",
        content: `
            <h3>개요</h3>
            <p><strong>Qwen2.5</strong>는 Alibaba Cloud가 개발한 다국어 대규모 언어 모델입니다.</p>
            
            <h3>모델 크기</h3>
            <ul>
                <li><strong>0.5B</strong>: 초경량 모델</li>
                <li><strong>1.5B</strong>: 경량 모델</li>
                <li><strong>7B</strong>: TruthLens 기본 사용</li>
                <li><strong>14B, 32B, 72B</strong>: 대규모 모델</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <ul>
                <li><strong>한국어 리포트</strong>: 상세한 분석 보고서 생성</li>
                <li><strong>요약</strong>: 핵심 내용 3-5문장 요약</li>
                <li><strong>증거 체인</strong>: 논리적 설명 생성</li>
                <li><strong>권장사항</strong>: 사용자 조치 제안</li>
            </ul>
            
            <h3>성능</h3>
            <p>7B 모델: 메모리 4.3GB, 생성 속도 ~10초/리포트</p>
            
            <h3>특징</h3>
            <p>한국어, 영어, 중국어 등 다국어 지원, 높은 품질의 텍스트 생성</p>
        `
    },
    "한국어": {
        icon: "🇰🇷",
        title: "한국어 리포트",
        content: `
            <h3>개요</h3>
            <p>딥페이크 분석 결과를 한국어로 상세하게 설명하는 보고서입니다.</p>
            
            <h3>리포트 구성</h3>
            <ul>
                <li><strong>요약 보고서</strong>: 3-5문장 핵심 요약</li>
                <li><strong>상세 분석</strong>: 모듈별 발견사항</li>
                <li><strong>증거 체인</strong>: 증거 간 논리적 연결</li>
                <li><strong>권장사항</strong>: 구체적인 조치 제안</li>
            </ul>
            
            <h3>특징</h3>
            <ul>
                <li>전문 용어를 쉽게 풀어서 설명</li>
                <li>일반인도 이해할 수 있는 표현</li>
                <li>증거 기반의 객관적 서술</li>
                <li>마크다운 형식으로 가독성 향상</li>
            </ul>
            
            <h3>생성 모델</h3>
            <p>Qwen2.5:7b를 사용하여 자동 생성</p>
        `
    },
    "자동 리포트": {
        icon: "📄",
        title: "자동 리포트 생성",
        content: `
            <h3>개요</h3>
            <p>AI가 분석 결과를 바탕으로 전문가 수준의 보고서를 자동으로 작성합니다.</p>
            
            <h3>생성 과정</h3>
            <ol>
                <li><strong>데이터 수집</strong>: 모든 분석 모듈의 결과 집계</li>
                <li><strong>템플릿 적용</strong>: 보고서 구조 생성</li>
                <li><strong>LLM 생성</strong>: Qwen2.5로 자연어 설명 작성</li>
                <li><strong>후처리</strong>: 마크다운 포맷팅</li>
            </ol>
            
            <h3>장점</h3>
            <ul>
                <li><strong>시간 절약</strong>: 수동 작성 대비 10배 빠름</li>
                <li><strong>일관성</strong>: 항상 동일한 품질 유지</li>
                <li><strong>다국어</strong>: 한국어/영어 동시 지원</li>
            </ul>
            
            <h3>활용</h3>
            <p>법적 증거 자료, 감사 보고서, 고객 리포트 등</p>
        `
    }
};

// Merge with existing glossaryData
Object.assign(glossaryData, newGlossaryTerms);

console.log("✅ New glossary terms loaded:", Object.keys(newGlossaryTerms).join(", "));
