// ========================================
// Technology Glossary Modal System
// ========================================

const glossaryData = {
    "rPPG": {
        icon: "💓",
        title: "rPPG (Remote Photoplethysmography)",
        content: `
            <h3>개요</h3>
            <p><strong>rPPG</strong>는 원격 광용적맥파(Remote Photoplethysmography)의 약자로, 카메라를 통해 비접촉식으로 심박수를 측정하는 기술입니다.</p>
            
            <h3>작동 원리</h3>
            <p>심장이 뛸 때마다 혈액이 얼굴 피부의 모세혈관을 통과하면서 피부색에 미세한 변화를 일으킵니다. rPPG는 이러한 색상 변화를 카메라로 감지하여 심박수를 추출합니다.</p>
            
            <h3>딥페이크 탐지에서의 활용</h3>
            <ul>
                <li><strong>진짜 영상</strong>: SNR(Signal-to-Noise Ratio) ≈ -1.97dB</li>
                <li><strong>딥페이크 영상</strong>: SNR ≈ -3.35dB</li>
                <li>딥페이크는 실제 혈류 변화를 재현할 수 없어 신호 품질이 낮습니다</li>
            </ul>
            
            <h3>기술적 세부사항</h3>
            <ul>
                <li><strong>알고리즘</strong>: CHROM (Chrominance-based method)</li>
                <li><strong>주파수 범위</strong>: 0.7-3.0 Hz (42-180 BPM)</li>
                <li><strong>검증 기준</strong>: SNR > -2.0 dB</li>
            </ul>
        `
    },
    "눈 깜빡임": {
        icon: "👁️",
        title: "눈 깜빡임 패턴 분석",
        content: `
            <h3>개요</h3>
            <p>사람의 눈 깜빡임은 자연스러운 생리학적 패턴을 따릅니다. 딥페이크는 이러한 패턴을 완벽하게 재현하기 어렵습니다.</p>
            
            <h3>정상 범위</h3>
            <ul>
                <li><strong>빈도</strong>: 15-20회/분</li>
                <li><strong>간격</strong>: 2-10초</li>
                <li><strong>지속시간</strong>: 100-400ms</li>
            </ul>
            
            <h3>이상 징후</h3>
            <ul>
                <li><strong>CRITICAL</strong>: 깜빡임이 전혀 없음 (딥페이크의 강력한 증거)</li>
                <li><strong>HIGH</strong>: 기계적으로 규칙적인 패턴 (표준편차 < 0.5초)</li>
                <li><strong>MEDIUM</strong>: 비정상적인 지속시간</li>
            </ul>
            
            <h3>기술 구현</h3>
            <p><code>MediaPipe</code>를 사용하여 눈 랜드마크를 추출하고, EAR(Eye Aspect Ratio) 값을 계산하여 깜빡임을 감지합니다.</p>
        `
    },
    "생리학적 검증": {
        icon: "🧬",
        title: "생리학적 검증",
        content: `
            <h3>개요</h3>
            <p>생리학적 검증은 인간의 생물학적 특성을 기반으로 딥페이크를 탐지하는 방법입니다.</p>
            
            <h3>핵심 원리</h3>
            <p>딥페이크 생성 모델은 시각적 외형은 잘 재현하지만, <strong>생리학적으로 불가능한 패턴</strong>을 만들어냅니다.</p>
            
            <h3>검증 항목</h3>
            <ul>
                <li><strong>심박 변이도</strong>: 실제 심박은 불규칙하지만 자연스러운 변동을 보입니다</li>
                <li><strong>호흡 패턴</strong>: 가슴과 복부의 미세한 움직임</li>
                <li><strong>피부 온도 분포</strong>: 혈류에 따른 온도 변화</li>
                <li><strong>눈동자 반응</strong>: 빛에 대한 동공 크기 변화</li>
            </ul>
            
            <h3>장점</h3>
            <p>생리학적 신호는 <strong>위조가 매우 어렵기 때문에</strong> 가장 신뢰할 수 있는 딥페이크 탐지 방법 중 하나입니다.</p>
        `
    },
    "LangGraph": {
        icon: "🔄",
        title: "LangGraph",
        content: `
            <h3>개요</h3>
            <p><strong>LangGraph</strong>는 복잡한 AI 워크플로우를 그래프 구조로 정의하고 실행할 수 있는 오케스트레이션 프레임워크입니다.</p>
            
            <h3>주요 기능</h3>
            <ul>
                <li><strong>상태 관리</strong>: 워크플로우 전체에서 상태를 추적하고 관리</li>
                <li><strong>조건부 라우팅</strong>: 분석 결과에 따라 다음 단계를 동적으로 결정</li>
                <li><strong>체크포인트</strong>: 중간 결과를 저장하여 재시작 가능</li>
                <li><strong>병렬 실행</strong>: 여러 에이전트를 동시에 실행</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <p>Visual Agent, Audio Agent, Bio Agent를 병렬로 실행하고, 각 결과를 융합하여 최종 판정을 내리는 복잡한 워크플로우를 관리합니다.</p>
            
            <h3>버전</h3>
            <p>TruthLens는 <code>LangGraph v0.2.50+</code>를 사용합니다.</p>
        `
    },
    "CrewAI": {
        icon: "🤖",
        title: "CrewAI",
        content: `
            <h3>개요</h3>
            <p><strong>CrewAI</strong>는 여러 AI 에이전트가 협업하여 복잡한 작업을 수행할 수 있도록 하는 멀티에이전트 프레임워크입니다.</p>
            
            <h3>핵심 개념</h3>
            <ul>
                <li><strong>Agent</strong>: 특정 역할과 목표를 가진 AI 에이전트</li>
                <li><strong>Task</strong>: 에이전트가 수행할 구체적인 작업</li>
                <li><strong>Crew</strong>: 여러 에이전트로 구성된 팀</li>
                <li><strong>Process</strong>: 작업 실행 순서 (순차/병렬)</li>
            </ul>
            
            <h3>TruthLens의 에이전트 팀</h3>
            <ul>
                <li><strong>Visual Agent</strong>: 시각적 아티팩트 분석 전문가</li>
                <li><strong>Audio Agent</strong>: 음성 및 오디오 포렌식 전문가</li>
                <li><strong>Bio Agent</strong>: 생체신호 분석 전문가</li>
            </ul>
            
            <h3>버전</h3>
            <p>TruthLens는 <code>CrewAI v0.80.0+</code>를 사용합니다.</p>
        `
    },
    "멀티모달 융합": {
        icon: "🎯",
        title: "멀티모달 융합",
        content: `
            <h3>개요</h3>
            <p>멀티모달 융합은 여러 종류의 데이터(비디오, 오디오, 생체신호)를 통합하여 더 정확한 판정을 내리는 기술입니다.</p>
            
            <h3>융합 전략</h3>
            <p>TruthLens는 <strong>가중 평균(Weighted Average)</strong> 방식을 사용합니다:</p>
            <ul>
                <li><strong>Visual</strong>: 35%</li>
                <li><strong>Audio</strong>: 25%</li>
                <li><strong>Bio</strong>: 40% (가장 신뢰할 수 있는 증거)</li>
            </ul>
            
            <h3>장점</h3>
            <ul>
                <li>단일 모달리티의 약점을 다른 모달리티로 보완</li>
                <li>더 높은 정확도 (88.4% 달성)</li>
                <li>False Positive/Negative 감소</li>
            </ul>
            
            <h3>수식</h3>
            <p><code>Final Score = 0.35 × Visual + 0.25 × Audio + 0.40 × Bio</code></p>
        `
    },
    "Ollama": {
        icon: "🦙",
        title: "Ollama",
        content: `
            <h3>개요</h3>
            <p><strong>Ollama</strong>는 로컬 환경에서 대규모 언어 모델(LLM)을 쉽게 실행할 수 있게 해주는 오픈소스 도구입니다.</p>
            
            <h3>TruthLens에서 사용하는 모델</h3>
            <ul>
                <li><strong>llama3.2-vision:latest</strong>: 비전 분석용 VLM (Vision Language Model)</li>
                <li><strong>llama3.2:3b-instruct</strong>: 텍스트 생성 및 설명용 LLM</li>
            </ul>
            
            <h3>장점</h3>
            <ul>
                <li><strong>프라이버시</strong>: 모든 추론이 로컬에서 실행되어 데이터가 외부로 전송되지 않음</li>
                <li><strong>비용 절감</strong>: API 호출 비용 없음</li>
                <li><strong>오프라인 작동</strong>: 인터넷 연결 없이도 사용 가능</li>
                <li><strong>커스터마이징</strong>: 모델을 특정 용도에 맞게 fine-tuning 가능</li>
            </ul>
            
            <h3>시스템 요구사항</h3>
            <p>최소 32GB RAM, 권장 64GB+ RAM</p>
        `
    },
    "로컬 추론": {
        icon: "🖥️",
        title: "로컬 추론 (Local Inference)",
        content: `
            <h3>개요</h3>
            <p>로컬 추론은 AI 모델을 사용자의 컴퓨터에서 직접 실행하는 방식입니다. 클라우드 API를 사용하지 않습니다.</p>
            
            <h3>장점</h3>
            <ul>
                <li><strong>완벽한 프라이버시</strong>: 분석 대상 미디어가 외부로 전송되지 않음</li>
                <li><strong>데이터 주권</strong>: 민감한 데이터를 자체 서버에서만 처리</li>
                <li><strong>비용 효율성</strong>: API 호출 비용 없음</li>
                <li><strong>낮은 지연시간</strong>: 네트워크 왕복 시간 제거</li>
                <li><strong>오프라인 작동</strong>: 인터넷 없이도 사용 가능</li>
            </ul>
            
            <h3>적용 분야</h3>
            <ul>
                <li>정부 기관의 기밀 영상 분석</li>
                <li>기업의 내부 보안 검증</li>
                <li>의료 영상 분석</li>
                <li>법적 증거 자료 검증</li>
            </ul>
        `
    },
    "데이터 보안": {
        icon: "🔐",
        title: "데이터 보안",
        content: `
            <h3>TruthLens의 보안 원칙</h3>
            <p>TruthLens는 <strong>Zero Trust</strong> 원칙을 따릅니다. 분석 대상 데이터가 시스템 외부로 절대 전송되지 않습니다.</p>
            
            <h3>보안 기능</h3>
            <ul>
                <li><strong>로컬 처리</strong>: 모든 AI 추론이 로컬 환경에서 실행</li>
                <li><strong>데이터 격리</strong>: 분석 결과는 로컬 데이터베이스에만 저장</li>
                <li><strong>암호화</strong>: 저장된 결과는 AES-256으로 암호화 가능</li>
                <li><strong>감사 로그</strong>: 모든 분석 활동 기록</li>
            </ul>
            
            <h3>규정 준수</h3>
            <ul>
                <li>GDPR (유럽 개인정보 보호법)</li>
                <li>HIPAA (미국 의료정보 보호법)</li>
                <li>개인정보보호법 (한국)</li>
            </ul>
        `
    },
    "FFT 분석": {
        icon: "📊",
        title: "FFT (Fast Fourier Transform) 분석",
        content: `
            <h3>개요</h3>
            <p><strong>FFT</strong>는 이미지를 주파수 도메인으로 변환하여 GAN이 남긴 고유한 패턴을 탐지하는 기술입니다.</p>
            
            <h3>작동 원리</h3>
            <p>GAN(Generative Adversarial Network)으로 생성된 이미지는 특정 주파수 대역에서 실제 이미지와 다른 패턴을 보입니다.</p>
            
            <h3>탐지 방법</h3>
            <ul>
                <li><strong>2D FFT</strong>: 이미지를 주파수 스펙트럼으로 변환</li>
                <li><strong>스펙트럼 분석</strong>: 고주파 영역의 이상 패턴 탐지</li>
                <li><strong>GAN Fingerprint</strong>: 특정 GAN 모델의 고유한 주파수 서명</li>
            </ul>
            
            <h3>장점</h3>
            <p>육안으로는 구별하기 어려운 미세한 아티팩트도 주파수 도메인에서는 명확하게 드러납니다.</p>
        `
    },
    "DCT 계수": {
        icon: "🔢",
        title: "DCT (Discrete Cosine Transform) 계수",
        content: `
            <h3>개요</h3>
            <p><strong>DCT</strong>는 JPEG 압축에 사용되는 변환 기법으로, 이미지 조작 흔적을 찾는 데 활용됩니다.</p>
            
            <h3>이중 압축 탐지</h3>
            <p>이미지를 편집하고 다시 저장하면 <strong>이중 압축</strong>이 발생합니다. DCT 계수 히스토그램을 분석하면 이를 탐지할 수 있습니다.</p>
            
            <h3>분석 방법</h3>
            <ul>
                <li><strong>히스토그램 분석</strong>: DCT 계수의 분포 패턴 확인</li>
                <li><strong>주기성 탐지</strong>: 이중 압축으로 인한 주기적 패턴</li>
                <li><strong>블록 아티팩트</strong>: 8x8 블록 경계의 불연속성</li>
            </ul>
            
            <h3>활용</h3>
            <p>얼굴 스왑이나 부분 편집된 영역을 찾아내는 데 효과적입니다.</p>
        `
    },
    "주파수 도메인": {
        icon: "🌊",
        title: "주파수 도메인 (Frequency Domain)",
        content: `
            <h3>개요</h3>
            <p>주파수 도메인은 이미지를 픽셀 값이 아닌 <strong>주파수 성분</strong>으로 표현하는 방식입니다.</p>
            
            <h3>공간 도메인 vs 주파수 도메인</h3>
            <ul>
                <li><strong>공간 도메인</strong>: 우리가 보는 일반적인 이미지 (픽셀 값)</li>
                <li><strong>주파수 도메인</strong>: FFT로 변환한 스펙트럼 (주파수 성분)</li>
            </ul>
            
            <h3>딥페이크 탐지에서의 활용</h3>
            <p>딥페이크는 공간 도메인에서는 완벽해 보이지만, 주파수 도메인에서는 다음과 같은 이상 징후를 보입니다:</p>
            <ul>
                <li>고주파 성분의 비정상적인 감쇠</li>
                <li>특정 주파수 대역의 에너지 집중</li>
                <li>GAN 모델 특유의 주파수 패턴</li>
            </ul>
        `
    },
    "MFCC": {
        icon: "🎤",
        title: "MFCC (Mel-Frequency Cepstral Coefficients)",
        content: `
            <h3>개요</h3>
            <p><strong>MFCC</strong>는 음성 신호의 특징을 추출하는 가장 널리 사용되는 기법입니다.</p>
            
            <h3>작동 원리</h3>
            <p>사람의 청각 시스템을 모방하여 음성 신호를 분석합니다:</p>
            <ol>
                <li>음성 신호를 짧은 프레임으로 분할</li>
                <li>각 프레임에 FFT 적용</li>
                <li>Mel 스케일 필터 뱅크 적용</li>
                <li>로그 스케일 변환</li>
                <li>DCT 적용하여 MFCC 계수 추출</li>
            </ol>
            
            <h3>딥페이크 음성 탐지</h3>
            <ul>
                <li><strong>합성 음성</strong>: MFCC 표준편차 < 5.0 (더 균일함)</li>
                <li><strong>실제 음성</strong>: MFCC 표준편차 > 5.0 (자연스러운 변동)</li>
            </ul>
            
            <h3>활용</h3>
            <p>TTS(Text-to-Speech) 및 음성 복제 기술로 생성된 가짜 음성을 식별합니다.</p>
        `
    },
    "ZCR": {
        icon: "〰️",
        title: "ZCR (Zero Crossing Rate)",
        content: `
            <h3>개요</h3>
            <p><strong>ZCR</strong>은 신호가 0을 교차하는 빈도를 측정하는 지표입니다.</p>
            
            <h3>의미</h3>
            <ul>
                <li><strong>높은 ZCR</strong>: 고주파 성분이 많음 (예: 무성음, 노이즈)</li>
                <li><strong>낮은 ZCR</strong>: 저주파 성분이 많음 (예: 유성음, 모음)</li>
            </ul>
            
            <h3>딥페이크 탐지에서의 활용</h3>
            <p>합성 음성은 ZCR 변동이 실제 음성보다 작은 경향이 있습니다. 이는 TTS 모델이 자연스러운 음성의 미세한 변동을 완벽하게 재현하지 못하기 때문입니다.</p>
            
            <h3>계산 방법</h3>
            <p><code>ZCR = (1/N) × Σ |sign(x[n]) - sign(x[n-1])|</code></p>
        `
    },
    "Librosa": {
        icon: "🎵",
        title: "Librosa",
        content: `
            <h3>개요</h3>
            <p><strong>Librosa</strong>는 Python에서 오디오 및 음악 신호를 분석하기 위한 강력한 라이브러리입니다.</p>
            
            <h3>TruthLens에서 사용하는 기능</h3>
            <ul>
                <li><strong>MFCC 추출</strong>: <code>librosa.feature.mfcc()</code></li>
                <li><strong>ZCR 계산</strong>: <code>librosa.feature.zero_crossing_rate()</code></li>
                <li><strong>스펙트로그램</strong>: <code>librosa.stft()</code></li>
                <li><strong>오디오 로딩</strong>: <code>librosa.load()</code></li>
            </ul>
            
            <h3>장점</h3>
            <ul>
                <li>사용하기 쉬운 API</li>
                <li>다양한 오디오 특징 추출 기능</li>
                <li>시각화 도구 제공</li>
                <li>활발한 커뮤니티</li>
            </ul>
            
            <h3>공식 문서</h3>
            <p><a href="https://librosa.org" target="_blank">librosa.org</a></p>
        `
    },
    "MediaPipe": {
        icon: "👁️",
        title: "MediaPipe",
        content: `
            <h3>개요</h3>
            <p><strong>MediaPipe</strong>는 Google이 개발한 실시간 머신러닝 파이프라인 프레임워크입니다.</p>
            
            <h3>TruthLens에서 사용하는 기능</h3>
            <ul>
                <li><strong>Face Mesh</strong>: 468개의 얼굴 랜드마크 추출</li>
                <li><strong>눈 랜드마크</strong>: 눈 깜빡임 감지용</li>
                <li><strong>입술 랜드마크</strong>: 립싱크 분석용</li>
            </ul>
            
            <h3>장점</h3>
            <ul>
                <li><strong>실시간 처리</strong>: 60fps 이상의 속도</li>
                <li><strong>높은 정확도</strong>: 다양한 조명과 각도에서 작동</li>
                <li><strong>크로스 플랫폼</strong>: Python, JavaScript, C++ 지원</li>
            </ul>
            
            <h3>주의사항</h3>
            <p>Python 3.13에서는 호환성 이슈가 있어 Python 3.11 사용을 권장합니다.</p>
        `
    },
    "A/V 동기화": {
        icon: "🎬",
        title: "A/V 동기화 (Audio-Visual Synchronization)",
        content: `
            <h3>개요</h3>
            <p>A/V 동기화는 오디오와 비디오가 얼마나 잘 일치하는지를 측정하는 기술입니다.</p>
            
            <h3>립싱크 검증</h3>
            <p>입술 움직임과 음성이 일치하는지 확인합니다:</p>
            <ul>
                <li><strong>입술 랜드마크 추출</strong>: MediaPipe로 입술 움직임 추적</li>
                <li><strong>오디오 에너지 계산</strong>: 각 프레임의 음성 강도</li>
                <li><strong>상관관계 분석</strong>: 두 신호 간의 상관계수 계산</li>
            </ul>
            
            <h3>판정 기준</h3>
            <ul>
                <li><strong>정상</strong>: 상관계수 > 0.7</li>
                <li><strong>의심</strong>: 상관계수 0.5 - 0.7</li>
                <li><strong>딥페이크</strong>: 상관계수 < 0.5</li>
            </ul>
            
            <h3>딥페이크 탐지</h3>
            <p>음성만 바꾸거나 입술 움직임만 조작한 딥페이크는 A/V 동기화 이상을 보입니다.</p>
        `
    },
    "상관관계 분석": {
        icon: "📈",
        title: "상관관계 분석 (Correlation Analysis)",
        content: `
            <h3>개요</h3>
            <p>상관관계 분석은 두 변수 간의 선형 관계를 측정하는 통계 기법입니다.</p>
            
            <h3>상관계수 (Correlation Coefficient)</h3>
            <ul>
                <li><strong>+1</strong>: 완벽한 양의 상관관계</li>
                <li><strong>0</strong>: 상관관계 없음</li>
                <li><strong>-1</strong>: 완벽한 음의 상관관계</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <p>입술 움직임과 오디오 에너지의 상관관계를 계산하여 립싱크를 검증합니다.</p>
            
            <h3>계산 방법</h3>
            <p>Pearson 상관계수를 사용합니다:</p>
            <p><code>r = Σ[(x - x̄)(y - ȳ)] / √[Σ(x - x̄)² × Σ(y - ȳ)²]</code></p>
        `
    },
    "LLM 설명": {
        icon: "💬",
        title: "LLM 기반 설명 생성",
        content: `
            <h3>개요</h3>
            <p>대규모 언어 모델(LLM)을 사용하여 딥페이크 탐지 결과에 대한 자연어 설명을 자동으로 생성합니다.</p>
            
            <h3>작동 방식</h3>
            <ol>
                <li>각 분석 모듈(Visual, Audio, Bio)의 결과 수집</li>
                <li>수치 데이터를 구조화된 텍스트로 변환</li>
                <li>LLM에 프롬프트와 함께 전달</li>
                <li>LLM이 이해하기 쉬운 설명 생성</li>
            </ol>
            
            <h3>설명 내용</h3>
            <ul>
                <li><strong>판정 근거</strong>: 왜 이 영상이 진짜/가짜인지</li>
                <li><strong>주요 증거</strong>: 가장 결정적인 분석 결과</li>
                <li><strong>신뢰도</strong>: 판정의 확실성 정도</li>
                <li><strong>권장사항</strong>: 추가 검증이 필요한 경우</li>
            </ul>
            
            <h3>사용 모델</h3>
            <p><code>llama3.2:3b-instruct</code> (Ollama)</p>
        `
    },
    "증거 체인": {
        icon: "🔗",
        title: "증거 체인 (Evidence Chain)",
        content: `
            <h3>개요</h3>
            <p>증거 체인은 딥페이크 탐지 과정의 모든 단계와 결과를 기록하여 <strong>감사 추적</strong>을 가능하게 합니다.</p>
            
            <h3>기록 내용</h3>
            <ul>
                <li><strong>입력 데이터</strong>: 분석 대상 파일 정보</li>
                <li><strong>전처리</strong>: 프레임 추출, 오디오 분리 등</li>
                <li><strong>각 모듈 결과</strong>: Visual, Audio, Bio 점수</li>
                <li><strong>융합 과정</strong>: 가중 평균 계산</li>
                <li><strong>최종 판정</strong>: REAL/UNCERTAIN/FAKE</li>
                <li><strong>타임스탬프</strong>: 각 단계의 실행 시간</li>
            </ul>
            
            <h3>활용</h3>
            <ul>
                <li><strong>법적 증거</strong>: 법정에서 탐지 결과의 신뢰성 입증</li>
                <li><strong>디버깅</strong>: 잘못된 판정의 원인 분석</li>
                <li><strong>개선</strong>: 시스템 성능 향상을 위한 데이터</li>
            </ul>
        `
    },
    "투명성": {
        icon: "🔍",
        title: "AI 투명성 (AI Transparency)",
        content: `
            <h3>개요</h3>
            <p>AI 투명성은 AI 시스템의 의사결정 과정을 이해하고 설명할 수 있는 능력입니다.</p>
            
            <h3>TruthLens의 투명성 원칙</h3>
            <ul>
                <li><strong>설명 가능성</strong>: 모든 판정에 대한 상세한 설명 제공</li>
                <li><strong>추적 가능성</strong>: 증거 체인으로 전체 과정 기록</li>
                <li><strong>재현 가능성</strong>: 동일한 입력에 대해 동일한 결과</li>
                <li><strong>검증 가능성</strong>: 제3자가 결과를 검증할 수 있음</li>
            </ul>
            
            <h3>중요성</h3>
            <p>딥페이크 탐지 결과가 법적 증거로 사용되거나 중요한 의사결정에 영향을 미칠 때, <strong>왜 그런 판정이 내려졌는지</strong> 설명할 수 있어야 합니다.</p>
            
            <h3>규제 준수</h3>
            <p>EU AI Act 등 AI 규제는 고위험 AI 시스템에 대해 투명성을 요구합니다.</p>
        `
    },
    "FastAPI": {
        icon: "⚡",
        title: "FastAPI",
        content: `
            <h3>개요</h3>
            <p><strong>FastAPI</strong>는 Python으로 고성능 웹 API를 구축하기 위한 현대적인 프레임워크입니다.</p>
            
            <h3>주요 특징</h3>
            <ul>
                <li><strong>빠른 속도</strong>: NodeJS 및 Go와 비슷한 성능</li>
                <li><strong>비동기 지원</strong>: async/await로 동시 요청 처리</li>
                <li><strong>자동 문서화</strong>: Swagger UI 자동 생성</li>
                <li><strong>타입 검증</strong>: Pydantic으로 자동 데이터 검증</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <p>TruthLens는 FastAPI로 RESTful API를 제공합니다:</p>
            <ul>
                <li><code>POST /analyze</code>: 미디어 파일 분석</li>
                <li><code>GET /results/{id}</code>: 분석 결과 조회</li>
                <li><code>GET /health</code>: 시스템 상태 확인</li>
            </ul>
            
            <h3>API 문서</h3>
            <p><code>http://172.30.1.100:8001/docs</code>에서 확인 가능</p>
        `
    },
    "비동기": {
        icon: "🔄",
        title: "비동기 처리 (Asynchronous Processing)",
        content: `
            <h3>개요</h3>
            <p>비동기 처리는 작업이 완료될 때까지 기다리지 않고 다른 작업을 동시에 수행하는 프로그래밍 방식입니다.</p>
            
            <h3>동기 vs 비동기</h3>
            <ul>
                <li><strong>동기</strong>: 작업 A → 작업 B → 작업 C (순차적)</li>
                <li><strong>비동기</strong>: 작업 A, B, C 동시 실행 (병렬적)</li>
            </ul>
            
            <h3>TruthLens에서의 활용</h3>
            <ul>
                <li><strong>멀티 파일 처리</strong>: 여러 영상을 동시에 분석</li>
                <li><strong>에이전트 병렬 실행</strong>: Visual, Audio, Bio 동시 분석</li>
                <li><strong>I/O 대기 최소화</strong>: 파일 읽기/쓰기 중에도 다른 작업 수행</li>
            </ul>
            
            <h3>성능 향상</h3>
            <p>비동기 처리로 전체 분석 시간을 <strong>최대 3배 단축</strong>할 수 있습니다.</p>
        `
    },
    "배치 처리": {
        icon: "📦",
        title: "배치 처리 (Batch Processing)",
        content: `
            <h3>개요</h3>
            <p>배치 처리는 여러 작업을 모아서 한 번에 처리하는 방식입니다.</p>
            
            <h3>장점</h3>
            <ul>
                <li><strong>효율성</strong>: 초기화 오버헤드 감소</li>
                <li><strong>처리량 증가</strong>: GPU 활용률 극대화</li>
                <li><strong>비용 절감</strong>: 리소스 공유로 비용 감소</li>
            </ul>
            
            <h3>TruthLens의 배치 처리</h3>
            <ul>
                <li><strong>프레임 배치</strong>: 여러 프레임을 한 번에 VLM에 전달</li>
                <li><strong>파일 배치</strong>: 여러 영상을 큐에 넣고 순차 처리</li>
                <li><strong>결과 집계</strong>: 배치 단위로 결과 저장</li>
            </ul>
            
            <h3>사용 예시</h3>
            <p>100개의 영상을 분석할 때, 하나씩 처리하는 것보다 10개씩 배치로 처리하면 더 빠릅니다.</p>
        `
    },
    "Resemblyzer": {
        icon: "🗣️",
        title: "Resemblyzer",
        content: `
            <h3>개요</h3>
            <p><strong>Resemblyzer</strong>는 음성에서 화자 임베딩(speaker embedding)을 추출하는 Python 라이브러리입니다.</p>
            
            <h3>작동 원리</h3>
            <p>딥러닝 모델을 사용하여 음성을 고차원 벡터로 변환합니다. 같은 사람의 음성은 유사한 벡터를 가집니다.</p>
            
            <h3>TruthLens에서의 활용</h3>
            <ul>
                <li><strong>화자 일관성 검증</strong>: 영상 전체에서 화자가 바뀌었는지 확인</li>
                <li><strong>음성 스왑 탐지</strong>: 다른 사람의 음성으로 대체되었는지 확인</li>
                <li><strong>유사도 계산</strong>: 코사인 유사도로 화자 비교</li>
            </ul>
            
            <h3>판정 기준</h3>
            <ul>
                <li><strong>일관성 있음</strong>: 유사도 > 0.8</li>
                <li><strong>의심</strong>: 유사도 0.6 - 0.8</li>
                <li><strong>화자 변경</strong>: 유사도 < 0.6</li>
            </ul>
        `
    },
    "화자 임베딩": {
        icon: "🎙️",
        title: "화자 임베딩 (Speaker Embedding)",
        content: `
            <h3>개요</h3>
            <p>화자 임베딩은 음성의 화자 특성을 고차원 벡터로 표현한 것입니다.</p>
            
            <h3>특징</h3>
            <ul>
                <li><strong>화자 고유성</strong>: 각 사람마다 독특한 임베딩</li>
                <li><strong>내용 독립성</strong>: 말하는 내용과 무관</li>
                <li><strong>일관성</strong>: 같은 사람은 항상 유사한 임베딩</li>
            </ul>
            
            <h3>차원</h3>
            <p>Resemblyzer는 <strong>256차원</strong> 벡터를 생성합니다.</p>
            
            <h3>비교 방법</h3>
            <p>두 임베딩 간의 <strong>코사인 유사도</strong>를 계산하여 같은 화자인지 판단합니다.</p>
            
            <h3>활용 분야</h3>
            <ul>
                <li>화자 인식 (Speaker Recognition)</li>
                <li>화자 검증 (Speaker Verification)</li>
                <li>화자 분리 (Speaker Diarization)</li>
            </ul>
        `
    },
    "일관성 검증": {
        icon: "✓",
        title: "일관성 검증 (Consistency Verification)",
        content: `
            <h3>개요</h3>
            <p>일관성 검증은 영상 전체에 걸쳐 특정 속성이 일관되게 유지되는지 확인하는 기술입니다.</p>
            
            <h3>검증 항목</h3>
            <ul>
                <li><strong>화자 일관성</strong>: 같은 사람의 목소리인지</li>
                <li><strong>조명 일관성</strong>: 조명 방향과 강도가 자연스러운지</li>
                <li><strong>시간적 일관성</strong>: 프레임 간 부드러운 전환</li>
                <li><strong>얼굴 특징 일관성</strong>: 얼굴 형태가 일정한지</li>
            </ul>
            
            <h3>딥페이크 탐지</h3>
            <p>딥페이크는 프레임별로 생성되기 때문에 <strong>일관성 부족</strong>이 자주 발생합니다:</p>
            <ul>
                <li>갑작스러운 화자 변경</li>
                <li>부자연스러운 조명 변화</li>
                <li>프레임 간 글리치</li>
            </ul>
        `
    },
    "비디오": {
        icon: "🎥",
        title: "비디오 분석",
        content: `
            <h3>개요</h3>
            <p>TruthLens는 비디오 파일에서 프레임을 추출하여 시각적 및 생체신호 분석을 수행합니다.</p>
            
            <h3>지원 포맷</h3>
            <ul>
                <li>MP4</li>
                <li>AVI</li>
                <li>MOV</li>
                <li>MKV</li>
                <li>WEBM</li>
            </ul>
            
            <h3>분석 과정</h3>
            <ol>
                <li><strong>프레임 추출</strong>: 샘플링 전략으로 대표 프레임 선택</li>
                <li><strong>얼굴 검출</strong>: MediaPipe로 얼굴 영역 추출</li>
                <li><strong>시각적 분석</strong>: VLM으로 아티팩트 탐지</li>
                <li><strong>생체신호 분석</strong>: rPPG, 눈 깜빡임 추출</li>
                <li><strong>시간적 분석</strong>: 프레임 간 일관성 검증</li>
            </ol>
            
            <h3>최적화</h3>
            <p>프레임 샘플링으로 메모리 사용량을 40% 감소시켰습니다.</p>
        `
    },
    "오디오": {
        icon: "🔊",
        title: "오디오 분석",
        content: `
            <h3>개요</h3>
            <p>TruthLens는 오디오 신호를 분석하여 합성 음성과 립싱크 이상을 탐지합니다.</p>
            
            <h3>지원 포맷</h3>
            <ul>
                <li>WAV</li>
                <li>MP3</li>
                <li>AAC</li>
                <li>FLAC</li>
                <li>OGG</li>
            </ul>
            
            <h3>분석 기법</h3>
            <ul>
                <li><strong>MFCC 분석</strong>: 합성 음성 탐지</li>
                <li><strong>ZCR 분석</strong>: 음성 특성 검증</li>
                <li><strong>화자 임베딩</strong>: 화자 일관성 확인</li>
                <li><strong>립싱크 검증</strong>: A/V 동기화 확인</li>
            </ul>
            
            <h3>전처리</h3>
            <p>비디오에서 오디오를 분리하고, 노이즈 제거 후 분석합니다.</p>
        `
    },
    "이미지": {
        icon: "🖼️",
        title: "이미지 분석",
        content: `
            <h3>개요</h3>
            <p>TruthLens는 정지 이미지에서 GAN fingerprint와 조작 흔적을 탐지합니다.</p>
            
            <h3>지원 포맷</h3>
            <ul>
                <li>JPG/JPEG</li>
                <li>PNG</li>
                <li>BMP</li>
                <li>WEBP</li>
                <li>TIFF</li>
            </ul>
            
            <h3>분석 기법</h3>
            <ul>
                <li><strong>FFT 분석</strong>: 주파수 도메인 이상 탐지</li>
                <li><strong>DCT 분석</strong>: 이중 압축 탐지</li>
                <li><strong>VLM 분석</strong>: 시각적 아티팩트 탐지</li>
                <li><strong>메타데이터 분석</strong>: EXIF 정보 검증</li>
            </ul>
            
            <h3>특화 기능</h3>
            <p>Face Swap, Face2Face, FaceShifter 등 다양한 얼굴 조작 기법을 탐지합니다.</p>
        `
    }
};

// Modal control
const modal = document.getElementById('glossaryModal');
const modalClose = document.getElementById('modalClose');
const modalIcon = document.getElementById('modalIcon');
const modalTitle = document.getElementById('modalTitle');
const modalBody = document.getElementById('modalBody');

// Open modal
function openGlossary(term) {
    const data = glossaryData[term];
    if (!data) {
        console.error('Glossary term not found:', term);
        return;
    }

    modalIcon.textContent = data.icon;
    modalTitle.textContent = data.title;
    modalBody.innerHTML = data.content;

    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
}

// Close modal
function closeGlossary() {
    modal.classList.remove('active');
    document.body.style.overflow = '';
}

// Event listeners
modalClose.addEventListener('click', closeGlossary);

modal.addEventListener('click', (e) => {
    if (e.target === modal) {
        closeGlossary();
    }
});

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && modal.classList.contains('active')) {
        closeGlossary();
    }
});

// Add click handlers to all tags
document.addEventListener('DOMContentLoaded', () => {
    const tags = document.querySelectorAll('.tag');
    tags.forEach(tag => {
        tag.addEventListener('click', () => {
            const term = tag.textContent.trim();
            openGlossary(term);
        });
    });

    // Add click handlers to workflow cards
    const workflowCards = document.querySelectorAll('.workflow-clickable');
    workflowCards.forEach(card => {
        card.addEventListener('click', () => {
            const workflowStage = card.getAttribute('data-workflow');
            openWorkflow(workflowStage);
        });

        // Add hover effect
        card.style.cursor = 'pointer';
    });
});

// ========================================
// Workflow Stage Detailed Explanations
// ========================================

const workflowData = {
    "preprocessing": {
        icon: "⚙️",
        title: "1단계: 전처리 (Preprocessing)",
        content: `
            <h3>개요</h3>
            <p>전처리 단계는 입력된 미디어 파일을 분석 가능한 형태로 변환하는 과정입니다. 이 단계에서 데이터의 품질과 일관성을 확보합니다.</p>
            
            <h3>주요 작업</h3>
            
            <h4>1. 프레임 추출 (Frame Extraction)</h4>
            <ul>
                <li><strong>샘플링 전략</strong>: 전체 영상에서 균등하게 분포된 대표 프레임 선택</li>
                <li><strong>샘플링 비율</strong>: 1 FPS (초당 1프레임) 또는 총 30-60 프레임</li>
                <li><strong>해상도 정규화</strong>: 모든 프레임을 1080p 또는 720p로 통일</li>
                <li><strong>포맷 변환</strong>: RGB 컬러 스페이스로 변환</li>
            </ul>
            
            <h4>2. 오디오 분리 (Audio Extraction)</h4>
            <ul>
                <li><strong>오디오 트랙 추출</strong>: FFmpeg를 사용하여 비디오에서 오디오 분리</li>
                <li><strong>샘플링 레이트</strong>: 16kHz 또는 22.05kHz로 리샘플링</li>
                <li><strong>모노 변환</strong>: 스테레오를 모노로 변환하여 처리 간소화</li>
                <li><strong>노이즈 제거</strong>: 배경 노이즈 감소 필터 적용</li>
            </ul>
            
            <h4>3. 메타데이터 수집 (Metadata Collection)</h4>
            <ul>
                <li><strong>파일 정보</strong>: 파일명, 크기, 생성일시, 수정일시</li>
                <li><strong>비디오 속성</strong>: 해상도, FPS, 코덱, 비트레이트, 총 프레임 수</li>
                <li><strong>오디오 속성</strong>: 샘플링 레이트, 채널 수, 코덱, 비트레이트</li>
                <li><strong>EXIF 데이터</strong>: 카메라 정보, GPS, 촬영 설정 (이미지의 경우)</li>
            </ul>
            
            <h3>기술 스택</h3>
            <ul>
                <li><code>OpenCV</code>: 프레임 추출 및 이미지 처리</li>
                <li><code>FFmpeg</code>: 비디오/오디오 변환 및 분리</li>
                <li><code>Librosa</code>: 오디오 전처리</li>
                <li><code>Pillow</code>: 이미지 처리 및 메타데이터 추출</li>
            </ul>
            
            <h3>최적화</h3>
            <p>프레임 샘플링 전략을 개선하여 <strong>메모리 사용량을 40% 감소</strong>시켰습니다. 전체 프레임을 로드하지 않고 필요한 프레임만 선택적으로 추출합니다.</p>
            
            <h3>출력</h3>
            <p>전처리 단계의 출력은 다음 단계로 전달됩니다:</p>
            <ul>
                <li>정규화된 프레임 배열</li>
                <li>전처리된 오디오 신호</li>
                <li>구조화된 메타데이터 JSON</li>
            </ul>
        `
    },
    "parallel": {
        icon: "🔀",
        title: "2단계: 병렬 분석 (Parallel Analysis)",
        content: `
            <h3>개요</h3>
            <p>병렬 분석 단계에서는 3개의 전문 AI 에이전트가 <strong>동시에</strong> 독립적으로 분석을 수행합니다. 이를 통해 분석 시간을 크게 단축하고 각 모달리티의 전문성을 극대화합니다.</p>
            
            <h3>에이전트 아키텍처</h3>
            
            <h4>1. Visual Agent (시각적 분석 전문가)</h4>
            <p><strong>역할</strong>: 프레임에서 시각적 아티팩트와 조작 흔적 탐지</p>
            <ul>
                <li><strong>VLM 분석</strong>: llama3.2-vision으로 각 프레임 분석
                    <ul>
                        <li>얼굴 경계 블러링 탐지</li>
                        <li>부자연스러운 조명 패턴</li>
                        <li>피부 질감 이상</li>
                        <li>배경-전경 불일치</li>
                    </ul>
                </li>
                <li><strong>주파수 분석</strong>: FFT로 GAN fingerprint 탐지</li>
                <li><strong>압축 분석</strong>: DCT 계수로 이중 압축 탐지</li>
                <li><strong>시간적 일관성</strong>: 프레임 간 불연속성 검출</li>
            </ul>
            <p><strong>출력</strong>: Visual Score (0-100), 탐지된 아티팩트 목록</p>
            
            <h4>2. Audio Agent (오디오 포렌식 전문가)</h4>
            <p><strong>역할</strong>: 음성 합성 및 오디오 조작 탐지</p>
            <ul>
                <li><strong>MFCC 분석</strong>: 합성 음성 특징 탐지
                    <ul>
                        <li>표준편차 < 5.0이면 합성 음성 의심</li>
                        <li>스펙트럼 균일성 검사</li>
                    </ul>
                </li>
                <li><strong>ZCR 분석</strong>: 음성 특성 변동 검증</li>
                <li><strong>화자 일관성</strong>: Resemblyzer로 화자 변경 탐지</li>
                <li><strong>립싱크 검증</strong>: 입술 움직임-오디오 상관관계 (> 0.7)</li>
            </ul>
            <p><strong>출력</strong>: Audio Score (0-100), 이상 징후 목록</p>
            
            <h4>3. Bio Agent (생체신호 분석 전문가)</h4>
            <p><strong>역할</strong>: 생리학적 불가능성 탐지 (가장 강력한 증거)</p>
            <ul>
                <li><strong>rPPG 심박 추출</strong>: 얼굴 피부색 변화로 심박수 측정
                    <ul>
                        <li>CHROM 알고리즘 사용</li>
                        <li>SNR > -2.0 dB 검증</li>
                        <li>주파수 범위: 0.7-3.0 Hz (42-180 BPM)</li>
                    </ul>
                </li>
                <li><strong>눈 깜빡임 패턴</strong>: MediaPipe로 EAR 계산
                    <ul>
                        <li>정상 빈도: 15-20회/분</li>
                        <li>간격: 2-10초</li>
                        <li>지속시간: 100-400ms</li>
                    </ul>
                </li>
                <li><strong>생리학적 유효성</strong>: 심박-호흡 상관관계 검증</li>
            </ul>
            <p><strong>출력</strong>: Bio Score (0-100), 생체신호 품질 지표</p>
            
            <h3>병렬 실행 메커니즘</h3>
            <ul>
                <li><strong>LangGraph 병렬 노드</strong>: 3개 에이전트를 동시에 실행</li>
                <li><strong>비동기 처리</strong>: Python asyncio로 I/O 대기 최소화</li>
                <li><strong>독립적 실행</strong>: 각 에이전트는 다른 에이전트의 결과에 의존하지 않음</li>
                <li><strong>타임아웃 관리</strong>: 각 에이전트 최대 실행 시간 60초</li>
            </ul>
            
            <h3>성능</h3>
            <p>병렬 처리로 <strong>분석 시간을 최대 3배 단축</strong>합니다. 순차 실행 시 90초 → 병렬 실행 시 30초</p>
        `
    },
    "fusion": {
        icon: "🎯",
        title: "3단계: 융합 (Fusion)",
        content: `
            <h3>개요</h3>
            <p>융합 단계에서는 3개 에이전트의 독립적인 분석 결과를 통합하여 최종 딥페이크 점수를 계산합니다. 각 모달리티의 신뢰도에 따라 가중치를 부여합니다.</p>
            
            <h3>가중 평균 (Weighted Average)</h3>
            <p>TruthLens는 다음과 같은 가중치를 사용합니다:</p>
            
            <h4>가중치 배분</h4>
            <ul>
                <li><strong>Visual: 35%</strong>
                    <ul>
                        <li>시각적 아티팩트는 비교적 쉽게 위조 가능</li>
                        <li>조명, 각도 등 환경 요인에 영향을 많이 받음</li>
                        <li>하지만 다양한 탐지 기법 적용 가능</li>
                    </ul>
                </li>
                <li><strong>Audio: 25%</strong>
                    <ul>
                        <li>음성 합성 기술이 빠르게 발전하고 있음</li>
                        <li>배경 노이즈, 녹음 품질에 민감</li>
                        <li>립싱크 검증으로 추가 신뢰도 확보</li>
                    </ul>
                </li>
                <li><strong>Bio: 40%</strong> (가장 높은 가중치)
                    <ul>
                        <li>생리학적 신호는 <strong>위조가 매우 어려움</strong></li>
                        <li>딥페이크 모델이 재현하기 가장 힘든 영역</li>
                        <li>False Positive 비율이 가장 낮음</li>
                    </ul>
                </li>
            </ul>
            
            <h3>융합 수식</h3>
            <p><code>Final Score = 0.35 × Visual + 0.25 × Audio + 0.40 × Bio</code></p>
            
            <h4>예시 계산</h4>
            <p>만약 각 에이전트의 점수가 다음과 같다면:</p>
            <ul>
                <li>Visual Score: 75 (의심)</li>
                <li>Audio Score: 60 (중립)</li>
                <li>Bio Score: 85 (딥페이크 강력 의심)</li>
            </ul>
            <p><code>Final = 0.35×75 + 0.25×60 + 0.40×85 = 26.25 + 15 + 34 = 75.25</code></p>
            
            <h3>점수 해석</h3>
            <ul>
                <li><strong>0-33</strong>: REAL (진짜 가능성 높음)</li>
                <li><strong>34-66</strong>: UNCERTAIN (판단 불가, 추가 검증 필요)</li>
                <li><strong>67-100</strong>: FAKE (딥페이크 가능성 높음)</li>
            </ul>
            
            <h3>신뢰도 계산</h3>
            <p>각 에이전트의 신뢰도를 종합하여 최종 판정의 확실성을 계산합니다:</p>
            <ul>
                <li><strong>높은 신뢰도</strong>: 3개 에이전트 모두 일치하는 판정</li>
                <li><strong>중간 신뢰도</strong>: 2개 에이전트 일치</li>
                <li><strong>낮은 신뢰도</strong>: 에이전트 간 판정 불일치</li>
            </ul>
            
            <h3>이상 케이스 처리</h3>
            <ul>
                <li><strong>에이전트 실패</strong>: 1개 에이전트 실패 시 나머지 2개로 재계산</li>
                <li><strong>점수 이상</strong>: 음수 또는 100 초과 시 0-100 범위로 클리핑</li>
                <li><strong>타임아웃</strong>: 에이전트가 응답하지 않으면 기본값 50 사용</li>
            </ul>
            
            <h3>출력</h3>
            <ul>
                <li>Final Deepfake Score (0-100)</li>
                <li>각 에이전트의 개별 점수</li>
                <li>신뢰도 지표</li>
                <li>주요 탐지 증거 목록</li>
            </ul>
        `
    },
    "xai": {
        icon: "💡",
        title: "4단계: XAI 설명 (Explainable AI)",
        content: `
            <h3>개요</h3>
            <p>XAI 설명 단계에서는 LLM을 사용하여 딥페이크 탐지 결과에 대한 <strong>이해하기 쉬운 자연어 설명</strong>을 자동으로 생성합니다. 이는 사용자가 판정 근거를 명확히 이해하고 신뢰할 수 있도록 합니다.</p>
            
            <h3>설명 생성 프로세스</h3>
            
            <h4>1. 데이터 수집</h4>
            <p>모든 분석 단계의 결과를 구조화된 형태로 수집합니다:</p>
            <ul>
                <li>각 에이전트의 점수 및 세부 분석 결과</li>
                <li>탐지된 아티팩트 및 이상 징후</li>
                <li>생체신호 품질 지표</li>
                <li>메타데이터 정보</li>
            </ul>
            
            <h4>2. 프롬프트 구성</h4>
            <p>LLM에 전달할 프롬프트를 구성합니다:</p>
            <pre><code>당신은 딥페이크 탐지 전문가입니다. 다음 분석 결과를 바탕으로 
일반인이 이해할 수 있도록 설명해주세요.

분석 결과:
- Visual Score: {visual_score}
- Audio Score: {audio_score}  
- Bio Score: {bio_score}
- Final Score: {final_score}
- 탐지된 증거: {evidence_list}

다음 항목을 포함하여 설명하세요:
1. 최종 판정 (REAL/UNCERTAIN/FAKE)
2. 판정 근거 (가장 결정적인 증거 3가지)
3. 신뢰도 및 확실성
4. 추가 검증이 필요한 경우 권장사항
</code></pre>
            
            <h4>3. LLM 추론</h4>
            <ul>
                <li><strong>모델</strong>: llama3.2:3b-instruct (Ollama)</li>
                <li><strong>온도</strong>: 0.3 (일관성 있는 설명을 위해 낮게 설정)</li>
                <li><strong>최대 토큰</strong>: 500 (간결하면서도 충분한 설명)</li>
                <li><strong>로컬 실행</strong>: 프라이버시 보장</li>
            </ul>
            
            <h4>4. 증거 체인 생성</h4>
            <p>모든 분석 과정을 시간순으로 기록합니다:</p>
            <ul>
                <li><strong>타임스탬프</strong>: 각 단계의 실행 시간</li>
                <li><strong>입력 데이터</strong>: 원본 파일 정보</li>
                <li><strong>전처리 결과</strong>: 추출된 프레임 및 오디오</li>
                <li><strong>각 에이전트 분석</strong>: 세부 점수 및 탐지 내용</li>
                <li><strong>융합 과정</strong>: 가중 평균 계산</li>
                <li><strong>최종 판정</strong>: 결론 및 설명</li>
            </ul>
            
            <h3>설명 내용 구성</h3>
            
            <h4>1. 판정 요약</h4>
            <p>한 문장으로 최종 결론을 명확히 제시합니다.</p>
            <p><em>예시: "이 영상은 딥페이크일 가능성이 높습니다 (75.25점)."</em></p>
            
            <h4>2. 주요 증거</h4>
            <p>가장 결정적인 증거 3가지를 우선순위대로 제시합니다.</p>
            <p><em>예시:</em></p>
            <ul>
                <li><strong>1순위</strong>: 생체신호 이상 - rPPG SNR이 -3.5dB로 딥페이크 범위</li>
                <li><strong>2순위</strong>: 눈 깜빡임 없음 - 전체 영상에서 깜빡임 0회 감지</li>
                <li><strong>3순위</strong>: 얼굴 경계 블러링 - 턱선 주변에 부자연스러운 블러 패턴</li>
            </ul>
            
            <h4>3. 신뢰도 평가</h4>
            <p>판정의 확실성 정도를 설명합니다.</p>
            <p><em>예시: "3개 에이전트 모두 딥페이크로 판정하여 신뢰도가 높습니다."</em></p>
            
            <h4>4. 권장사항</h4>
            <p>필요한 경우 추가 검증 방법을 제안합니다.</p>
            <p><em>예시: "원본 소스 확인 또는 전문가 검증을 권장합니다."</em></p>
            
            <h3>투명성 보장</h3>
            <ul>
                <li><strong>추적 가능성</strong>: 모든 판정 근거를 명확히 제시</li>
                <li><strong>재현 가능성</strong>: 동일한 입력에 대해 동일한 설명</li>
                <li><strong>검증 가능성</strong>: 제3자가 증거 체인을 검토 가능</li>
            </ul>
            
            <h3>법적 활용</h3>
            <p>생성된 설명과 증거 체인은 <strong>법정 증거</strong>로 사용될 수 있도록 다음을 포함합니다:</p>
            <ul>
                <li>분석 시스템 버전 및 설정</li>
                <li>사용된 AI 모델 정보</li>
                <li>분석 수행 일시 및 환경</li>
                <li>전체 분석 과정의 해시값 (무결성 검증)</li>
            </ul>
        `
    },
    "verdict": {
        icon: "⚖️",
        title: "5단계: 판정 (Verdict)",
        content: `
            <h3>개요</h3>
            <p>최종 판정 단계에서는 융합된 점수와 XAI 설명을 바탕으로 <strong>3가지 범주</strong> 중 하나로 분류합니다: REAL, UNCERTAIN, FAKE</p>
            
            <h3>판정 기준</h3>
            
            <h4>REAL (진짜)</h4>
            <ul>
                <li><strong>점수 범위</strong>: 0-33</li>
                <li><strong>의미</strong>: 딥페이크가 아닐 가능성이 높음</li>
                <li><strong>조건</strong>:
                    <ul>
                        <li>Bio Score < 30 (정상적인 생체신호)</li>
                        <li>Visual/Audio에서 심각한 이상 없음</li>
                        <li>3개 에이전트 중 최소 2개가 REAL 판정</li>
                    </ul>
                </li>
                <li><strong>신뢰도</strong>: 높음 (85-95%)</li>
                <li><strong>권장사항</strong>: 추가 검증 불필요, 진짜로 간주 가능</li>
            </ul>
            
            <h4>UNCERTAIN (불확실)</h4>
            <ul>
                <li><strong>점수 범위</strong>: 34-66</li>
                <li><strong>의미</strong>: 명확한 판정 불가, 추가 검증 필요</li>
                <li><strong>조건</strong>:
                    <ul>
                        <li>에이전트 간 판정 불일치</li>
                        <li>일부 이상 징후 있으나 결정적 증거 부족</li>
                        <li>영상 품질 저하로 분석 신뢰도 낮음</li>
                    </ul>
                </li>
                <li><strong>신뢰도</strong>: 중간 (50-70%)</li>
                <li><strong>권장사항</strong>:
                    <ul>
                        <li>원본 고화질 영상으로 재분석</li>
                        <li>전문가 수동 검증</li>
                        <li>추가 메타데이터 확인</li>
                        <li>다른 딥페이크 탐지 도구와 교차 검증</li>
                    </ul>
                </li>
            </ul>
            
            <h4>FAKE (딥페이크)</h4>
            <ul>
                <li><strong>점수 범위</strong>: 67-100</li>
                <li><strong>의미</strong>: 딥페이크일 가능성이 높음</li>
                <li><strong>조건</strong>:
                    <ul>
                        <li>Bio Score > 70 (생리학적 불가능성)</li>
                        <li>여러 모달리티에서 이상 징후 발견</li>
                        <li>3개 에이전트 중 최소 2개가 FAKE 판정</li>
                    </ul>
                </li>
                <li><strong>신뢰도</strong>: 높음 (85-95%)</li>
                <li><strong>권장사항</strong>:
                    <ul>
                        <li>원본 소스 확인 필수</li>
                        <li>법적 대응 시 전문가 검증 권장</li>
                        <li>증거 체인 보존</li>
                    </ul>
                </li>
            </ul>
            
            <h3>판정 출력 형식</h3>
            
            <h4>JSON 응답</h4>
            <pre><code>{
  "verdict": "FAKE",
  "confidence": 0.92,
  "final_score": 75.25,
  "scores": {
    "visual": 75,
    "audio": 60,
    "bio": 85
  },
  "evidence": [
    "rPPG SNR: -3.5dB (딥페이크 범위)",
    "눈 깜빡임 없음 (0회)",
    "얼굴 경계 블러링 탐지"
  ],
  "explanation": "이 영상은 딥페이크일 가능성이 높습니다...",
  "timestamp": "2026-01-25T12:55:31+09:00",
  "analysis_duration": "32.5s"
}</code></pre>
            
            <h3>UI 표시</h3>
            <ul>
                <li><strong>REAL</strong>: 녹색 배지, ✓ 아이콘</li>
                <li><strong>UNCERTAIN</strong>: 노란색 배지, ⚠ 아이콘</li>
                <li><strong>FAKE</strong>: 빨간색 배지, ✗ 아이콘</li>
            </ul>
            
            <h3>정확도 및 성능</h3>
            <ul>
                <li><strong>전체 정확도</strong>: 88.4%</li>
                <li><strong>False Positive Rate</strong>: 5.2% (진짜를 가짜로 오판)</li>
                <li><strong>False Negative Rate</strong>: 6.4% (가짜를 진짜로 오판)</li>
                <li><strong>평균 분석 시간</strong>: 30-45초/영상</li>
            </ul>
            
            <h3>사후 처리</h3>
            <ul>
                <li><strong>결과 저장</strong>: 로컬 데이터베이스에 암호화 저장</li>
                <li><strong>보고서 생성</strong>: PDF 형식의 상세 분석 보고서</li>
                <li><strong>증거 보존</strong>: 법적 활용을 위한 증거 체인 아카이빙</li>
                <li><strong>통계 업데이트</strong>: 시스템 성능 모니터링용 메트릭 수집</li>
            </ul>
            
            <h3>한계 및 주의사항</h3>
            <ul>
                <li>저화질 영상은 분석 정확도가 낮을 수 있음</li>
                <li>최신 딥페이크 기술은 탐지가 어려울 수 있음</li>
                <li>100% 정확도를 보장하지 않으므로 중요한 경우 전문가 검증 필요</li>
                <li>법적 증거로 사용 시 증거 체인의 무결성 확인 필수</li>
            </ul>
        `
    }
};

// Open workflow modal
function openWorkflow(stage) {
    const data = workflowData[stage];
    if (!data) {
        console.error('Workflow stage not found:', stage);
        return;
    }

    modalIcon.textContent = data.icon;
    modalTitle.textContent = data.title;
    modalBody.innerHTML = data.content;

    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
}

// ========================================
// Tech Stack Detailed Explanations
// ========================================

const techStackData = {
    "LangGraph": {
        icon: "🔄",
        title: "LangGraph - AI 워크플로우 오케스트레이션",
        content: `
            <h3>개요</h3>
            <p><strong>LangGraph</strong>는 LangChain 팀이 개발한 복잡한 AI 워크플로우를 그래프 구조로 정의하고 실행할 수 있는 오케스트레이션 프레임워크입니다.</p>
            
            <h3>핵심 개념</h3>
            
            <h4>1. 상태 그래프 (StateGraph)</h4>
            <p>워크플로우를 노드(Node)와 엣지(Edge)로 구성된 그래프로 표현합니다.</p>
            <ul>
                <li><strong>노드</strong>: 각 처리 단계 (전처리, Visual Agent, Audio Agent, Bio Agent, 융합, XAI, 판정)</li>
                <li><strong>엣지</strong>: 노드 간의 데이터 흐름 및 제어 흐름</li>
                <li><strong>상태</strong>: 워크플로우 전체에서 공유되는 데이터</li>
            </ul>
            
            <h4>2. 병렬 실행 (Parallel Execution)</h4>
            <p>여러 노드를 동시에 실행하여 성능을 극대화합니다.</p>
            <pre><code>graph.add_node("visual_agent", visual_analysis)
graph.add_node("audio_agent", audio_analysis)
graph.add_node("bio_agent", bio_analysis)

# 3개 에이전트를 병렬로 실행
graph.add_edge(START, ["visual_agent", "audio_agent", "bio_agent"])
</code></pre>
            
            <h4>3. 조건부 라우팅 (Conditional Routing)</h4>
            <p>분석 결과에 따라 다음 단계를 동적으로 결정합니다.</p>
            <pre><code>def should_retry(state):
    if state["confidence"] < 0.5:
        return "retry"
    return "proceed"

graph.add_conditional_edges("analysis", should_retry)
</code></pre>
            
            <h4>4. 체크포인트 (Checkpointing)</h4>
            <p>중간 결과를 저장하여 실패 시 재시작이 가능합니다.</p>
            <ul>
                <li>각 노드 실행 후 상태 저장</li>
                <li>실패 시 마지막 체크포인트부터 재개</li>
                <li>디버깅 및 분석에 활용</li>
            </ul>
            
            <h3>TruthLens 워크플로우 구조</h3>
            <pre><code>START
  ↓
전처리 (Preprocessing)
  ↓
병렬 실행 ┬→ Visual Agent
         ├→ Audio Agent
         └→ Bio Agent
  ↓
융합 (Fusion)
  ↓
XAI 설명 (Explainable AI)
  ↓
판정 (Verdict)
  ↓
END
</code></pre>
            
            <h3>주요 기능</h3>
            <ul>
                <li><strong>상태 관리</strong>: 워크플로우 전체에서 상태를 추적하고 관리</li>
                <li><strong>에러 핸들링</strong>: 각 노드의 실패를 감지하고 복구</li>
                <li><strong>타임아웃 관리</strong>: 각 노드의 최대 실행 시간 설정</li>
                <li><strong>로깅 및 모니터링</strong>: 실행 과정 추적</li>
            </ul>
            
            <h3>성능 최적화</h3>
            <ul>
                <li><strong>병렬 처리</strong>: 3개 에이전트 동시 실행으로 시간 3배 단축</li>
                <li><strong>비동기 I/O</strong>: asyncio로 I/O 대기 최소화</li>
                <li><strong>캐싱</strong>: 중복 계산 방지</li>
            </ul>
            
            <h3>버전 및 설치</h3>
            <p>TruthLens는 <code>langgraph v0.2.50+</code>를 사용합니다.</p>
            <pre><code>pip install langgraph>=0.2.50</code></pre>
            
            <h3>공식 문서</h3>
            <p><a href="https://langchain-ai.github.io/langgraph/" target="_blank">LangGraph Documentation</a></p>
        `
    },
    "CrewAI": {
        icon: "🤖",
        title: "CrewAI - 멀티에이전트 협업 프레임워크",
        content: `
            <h3>개요</h3>
            <p><strong>CrewAI</strong>는 여러 AI 에이전트가 협업하여 복잡한 작업을 수행할 수 있도록 하는 멀티에이전트 프레임워크입니다.</p>
            
            <h3>핵심 개념</h3>
            
            <h4>1. Agent (에이전트)</h4>
            <p>특정 역할과 목표를 가진 AI 에이전트입니다.</p>
            <pre><code>visual_agent = Agent(
    role="Visual Analysis Expert",
    goal="Detect visual artifacts in deepfake videos",
    backstory="Expert in computer vision and GAN fingerprinting",
    tools=[vlm_tool, fft_tool, dct_tool],
    llm=llama_vision
)
</code></pre>
            
            <h4>2. Task (작업)</h4>
            <p>에이전트가 수행할 구체적인 작업입니다.</p>
            <pre><code>visual_task = Task(
    description="Analyze frames for visual artifacts",
    expected_output="Visual score (0-100) and artifact list",
    agent=visual_agent
)
</code></pre>
            
            <h4>3. Crew (팀)</h4>
            <p>여러 에이전트로 구성된 팀입니다.</p>
            <pre><code>crew = Crew(
    agents=[visual_agent, audio_agent, bio_agent],
    tasks=[visual_task, audio_task, bio_task],
    process=Process.parallel  # 병렬 실행
)
</code></pre>
            
            <h3>TruthLens의 에이전트 팀</h3>
            
            <h4>1. Visual Agent (시각적 분석 전문가)</h4>
            <ul>
                <li><strong>역할</strong>: 프레임에서 시각적 아티팩트 탐지</li>
                <li><strong>도구</strong>: VLM, FFT, DCT 분석기</li>
                <li><strong>출력</strong>: Visual Score (0-100)</li>
            </ul>
            
            <h4>2. Audio Agent (오디오 포렌식 전문가)</h4>
            <ul>
                <li><strong>역할</strong>: 음성 합성 및 오디오 조작 탐지</li>
                <li><strong>도구</strong>: MFCC, ZCR, Resemblyzer</li>
                <li><strong>출력</strong>: Audio Score (0-100)</li>
            </ul>
            
            <h4>3. Bio Agent (생체신호 분석 전문가)</h4>
            <ul>
                <li><strong>역할</strong>: 생리학적 불가능성 탐지</li>
                <li><strong>도구</strong>: rPPG, 눈 깜빡임 분석기</li>
                <li><strong>출력</strong>: Bio Score (0-100)</li>
            </ul>
            
            <h3>협업 프로세스</h3>
            
            <h4>병렬 프로세스 (Parallel Process)</h4>
            <p>TruthLens는 병렬 프로세스를 사용하여 3개 에이전트를 동시에 실행합니다.</p>
            <ul>
                <li><strong>장점</strong>: 분석 시간 최대 3배 단축</li>
                <li><strong>독립성</strong>: 각 에이전트는 독립적으로 작동</li>
                <li><strong>결과 통합</strong>: 모든 에이전트 완료 후 융합 단계로 진행</li>
            </ul>
            
            <h3>에이전트 간 통신</h3>
            <p>CrewAI는 에이전트 간 메시지 전달 및 상태 공유를 지원합니다.</p>
            <ul>
                <li><strong>공유 메모리</strong>: 모든 에이전트가 접근 가능한 공유 상태</li>
                <li><strong>메시지 큐</strong>: 에이전트 간 비동기 메시지 전달</li>
                <li><strong>결과 집계</strong>: 각 에이전트의 결과를 자동으로 수집</li>
            </ul>
            
            <h3>장점</h3>
            <ul>
                <li><strong>전문화</strong>: 각 에이전트가 특정 도메인에 특화</li>
                <li><strong>확장성</strong>: 새로운 에이전트 추가 용이</li>
                <li><strong>유지보수</strong>: 각 에이전트를 독립적으로 개선 가능</li>
                <li><strong>신뢰성</strong>: 한 에이전트 실패 시 다른 에이전트로 보완</li>
            </ul>
            
            <h3>버전 및 설치</h3>
            <p>TruthLens는 <code>crewai v0.80.0+</code>를 사용합니다.</p>
            <pre><code>pip install crewai>=0.80.0</code></pre>
            
            <h3>공식 문서</h3>
            <p><a href="https://docs.crewai.com/" target="_blank">CrewAI Documentation</a></p>
        `
    },
    "Ollama": {
        icon: "🦙",
        title: "Ollama - 로컬 LLM/VLM 실행 플랫폼",
        content: `
            <h3>개요</h3>
            <p><strong>Ollama</strong>는 로컬 환경에서 대규모 언어 모델(LLM)과 비전 언어 모델(VLM)을 쉽게 실행할 수 있게 해주는 오픈소스 플랫폼입니다.</p>
            
            <h3>TruthLens에서 사용하는 모델</h3>
            
            <h4>1. llama3.2-vision:latest (VLM)</h4>
            <p><strong>용도</strong>: 프레임 시각적 분석</p>
            <ul>
                <li><strong>파라미터</strong>: 11B (110억 개)</li>
                <li><strong>기능</strong>: 이미지 이해 및 분석</li>
                <li><strong>작업</strong>:
                    <ul>
                        <li>얼굴 경계 블러링 탐지</li>
                        <li>부자연스러운 조명 패턴 식별</li>
                        <li>피부 질감 이상 감지</li>
                        <li>배경-전경 불일치 발견</li>
                    </ul>
                </li>
            </ul>
            
            <h4>2. llama3.2:3b-instruct (LLM)</h4>
            <p><strong>용도</strong>: XAI 설명 생성</p>
            <ul>
                <li><strong>파라미터</strong>: 3B (30억 개)</li>
                <li><strong>기능</strong>: 텍스트 생성 및 추론</li>
                <li><strong>작업</strong>:
                    <ul>
                        <li>분석 결과를 자연어로 설명</li>
                        <li>판정 근거 생성</li>
                        <li>권장사항 제시</li>
                    </ul>
                </li>
            </ul>
            
            <h3>Ollama 사용 방법</h3>
            
            <h4>1. 설치</h4>
            <pre><code># Linux
curl -fsSL https://ollama.com/install.sh | sh

# macOS
brew install ollama

# Windows
# Download from ollama.com
</code></pre>
            
            <h4>2. 모델 다운로드</h4>
            <pre><code>ollama pull llama3.2-vision:latest
ollama pull llama3.2:3b-instruct
</code></pre>
            
            <h4>3. Python에서 사용</h4>
            <pre><code>from langchain_ollama import ChatOllama

# VLM 초기화
vlm = ChatOllama(
    model="llama3.2-vision:latest",
    temperature=0.1
)

# LLM 초기화
llm = ChatOllama(
    model="llama3.2:3b-instruct",
    temperature=0.3
)

# 이미지 분석
response = vlm.invoke([
    {"type": "image", "image": frame_data},
    {"type": "text", "text": "Analyze this frame for deepfake artifacts"}
])
</code></pre>
            
            <h3>장점</h3>
            
            <h4>1. 완벽한 프라이버시</h4>
            <ul>
                <li>모든 추론이 로컬에서 실행</li>
                <li>데이터가 외부로 전송되지 않음</li>
                <li>GDPR, HIPAA 등 규정 준수</li>
            </ul>
            
            <h4>2. 비용 절감</h4>
            <ul>
                <li>API 호출 비용 없음</li>
                <li>무제한 사용 가능</li>
                <li>초기 하드웨어 투자 후 추가 비용 없음</li>
            </ul>
            
            <h4>3. 오프라인 작동</h4>
            <ul>
                <li>인터넷 연결 없이도 사용 가능</li>
                <li>네트워크 지연 없음</li>
                <li>안정적인 성능</li>
            </ul>
            
            <h4>4. 커스터마이징</h4>
            <ul>
                <li>모델을 특정 용도에 맞게 fine-tuning 가능</li>
                <li>프롬프트 최적화</li>
                <li>파라미터 조정</li>
            </ul>
            
            <h3>시스템 요구사항</h3>
            
            <h4>최소 사양</h4>
            <ul>
                <li><strong>RAM</strong>: 32GB</li>
                <li><strong>GPU</strong>: NVIDIA RTX 3060 (12GB VRAM) 이상</li>
                <li><strong>저장공간</strong>: 50GB (모델 저장용)</li>
            </ul>
            
            <h4>권장 사양</h4>
            <ul>
                <li><strong>RAM</strong>: 64GB+</li>
                <li><strong>GPU</strong>: NVIDIA RTX 4090 (24GB VRAM) 이상</li>
                <li><strong>저장공간</strong>: 100GB+ SSD</li>
            </ul>
            
            <h3>성능 최적화</h3>
            <ul>
                <li><strong>양자화</strong>: 4-bit 또는 8-bit 양자화로 메모리 사용량 감소</li>
                <li><strong>배치 처리</strong>: 여러 프레임을 한 번에 처리</li>
                <li><strong>GPU 가속</strong>: CUDA를 사용한 GPU 추론</li>
            </ul>
            
            <h3>공식 사이트</h3>
            <p><a href="https://ollama.com/" target="_blank">ollama.com</a></p>
        `
    },
    "MediaPipe": {
        icon: "👁️",
        title: "MediaPipe - 실시간 얼굴 랜드마크 추출",
        content: `
            <h3>개요</h3>
            <p><strong>MediaPipe</strong>는 Google이 개발한 실시간 머신러닝 파이프라인 프레임워크로, 얼굴, 손, 포즈 등의 랜드마크를 빠르고 정확하게 추출합니다.</p>
            
            <h3>TruthLens에서 사용하는 기능</h3>
            
            <h4>1. Face Mesh (얼굴 메쉬)</h4>
            <p><strong>468개의 3D 얼굴 랜드마크</strong>를 실시간으로 추출합니다.</p>
            <ul>
                <li><strong>눈</strong>: 각 눈당 16개 포인트 (총 32개)</li>
                <li><strong>입술</strong>: 40개 포인트</li>
                <li><strong>얼굴 윤곽</strong>: 턱선, 볼, 이마 등</li>
                <li><strong>코</strong>: 9개 포인트</li>
            </ul>
            
            <h4>2. 눈 깜빡임 감지 (Blink Detection)</h4>
            <p><strong>EAR (Eye Aspect Ratio)</strong>를 계산하여 눈 깜빡임을 감지합니다.</p>
            <pre><code>def calculate_ear(eye_landmarks):
    # 수직 거리
    A = distance(eye_landmarks[1], eye_landmarks[5])
    B = distance(eye_landmarks[2], eye_landmarks[4])
    # 수평 거리
    C = distance(eye_landmarks[0], eye_landmarks[3])
    
    # EAR 계산
    ear = (A + B) / (2.0 * C)
    return ear

# EAR < 0.2이면 눈을 감은 것으로 판단
</code></pre>
            
            <h4>3. rPPG 심박 추출</h4>
            <p>얼굴의 특정 영역(이마, 볼)에서 피부색 변화를 추적하여 심박수를 측정합니다.</p>
            <ul>
                <li><strong>ROI 추출</strong>: 얼굴 랜드마크로 관심 영역 설정</li>
                <li><strong>색상 추적</strong>: RGB 채널의 시간적 변화 분석</li>
                <li><strong>신호 처리</strong>: 밴드패스 필터로 심박 신호 추출</li>
            </ul>
            
            <h4>4. 립싱크 분석</h4>
            <p>입술 랜드마크의 움직임을 추적하여 오디오와의 동기화를 검증합니다.</p>
            <pre><code>def calculate_mouth_opening(mouth_landmarks):
    # 입의 수직 거리
    vertical = distance(mouth_landmarks[13], mouth_landmarks[19])
    # 입의 수평 거리
    horizontal = distance(mouth_landmarks[0], mouth_landmarks[6])
    
    # 입 열림 정도
    ratio = vertical / horizontal
    return ratio
</code></pre>
            
            <h3>사용 방법</h3>
            
            <h4>1. 설치</h4>
            <pre><code>pip install mediapipe opencv-python</code></pre>
            
            <h4>2. Python 코드</h4>
            <pre><code>import mediapipe as mp
import cv2

# MediaPipe 초기화
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    max_num_faces=1,
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

# 프레임 처리
image = cv2.imread('frame.jpg')
results = face_mesh.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

if results.multi_face_landmarks:
    for face_landmarks in results.multi_face_landmarks:
        # 468개 랜드마크 접근
        for idx, landmark in enumerate(face_landmarks.landmark):
            x = landmark.x  # 정규화된 x 좌표 (0-1)
            y = landmark.y  # 정규화된 y 좌표 (0-1)
            z = landmark.z  # 깊이 정보
</code></pre>
            
            <h3>장점</h3>
            
            <h4>1. 실시간 성능</h4>
            <ul>
                <li><strong>속도</strong>: 60fps 이상 (CPU에서도 가능)</li>
                <li><strong>지연시간</strong>: 10-20ms</li>
                <li><strong>효율성</strong>: 모바일 기기에서도 작동</li>
            </ul>
            
            <h4>2. 높은 정확도</h4>
            <ul>
                <li>다양한 조명 조건에서 작동</li>
                <li>얼굴 각도 변화에 강건</li>
                <li>부분 가려짐에도 작동</li>
            </ul>
            
            <h4>3. 크로스 플랫폼</h4>
            <ul>
                <li><strong>Python</strong>: 서버 및 데스크톱</li>
                <li><strong>JavaScript</strong>: 웹 브라우저</li>
                <li><strong>C++</strong>: 임베디드 시스템</li>
                <li><strong>Android/iOS</strong>: 모바일 앱</li>
            </ul>
            
            <h3>딥페이크 탐지에서의 활용</h3>
            
            <h4>1. 눈 깜빡임 패턴 분석</h4>
            <ul>
                <li>정상 빈도: 15-20회/분</li>
                <li>딥페이크는 깜빡임이 없거나 비정상적</li>
            </ul>
            
            <h4>2. 얼굴 일관성 검증</h4>
            <ul>
                <li>프레임 간 랜드마크 위치 변화 추적</li>
                <li>부자연스러운 점프 감지</li>
            </ul>
            
            <h4>3. 생체신호 추출</h4>
            <ul>
                <li>rPPG로 심박수 측정</li>
                <li>딥페이크는 실제 혈류 변화를 재현하지 못함</li>
            </ul>
            
            <h3>주의사항</h3>
            <ul>
                <li><strong>Python 버전</strong>: Python 3.11 권장 (3.13은 호환성 이슈)</li>
                <li><strong>OpenCV 의존성</strong>: opencv-python 필요</li>
                <li><strong>라이선스</strong>: Apache 2.0 (상업적 사용 가능)</li>
            </ul>
            
            <h3>공식 문서</h3>
            <p><a href="https://google.github.io/mediapipe/" target="_blank">MediaPipe Documentation</a></p>
        `
    },
    "Librosa": {
        icon: "🎵",
        title: "Librosa - 오디오 신호 분석 라이브러리",
        content: `
            <h3>개요</h3>
            <p><strong>Librosa</strong>는 Python에서 오디오 및 음악 신호를 분석하기 위한 강력한 라이브러리입니다. 음성 인식, 음악 정보 검색, 오디오 포렌식 등에 널리 사용됩니다.</p>
            
            <h3>TruthLens에서 사용하는 기능</h3>
            
            <h4>1. MFCC 추출 (Mel-Frequency Cepstral Coefficients)</h4>
            <p>음성의 특징을 추출하는 가장 널리 사용되는 기법입니다.</p>
            <pre><code>import librosa
import numpy as np

# 오디오 로드
y, sr = librosa.load('audio.wav', sr=22050)

# MFCC 추출 (13개 계수)
mfccs = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)

# 통계 계산
mfcc_mean = np.mean(mfccs, axis=1)
mfcc_std = np.std(mfccs, axis=1)

# 딥페이크 판정
if mfcc_std.mean() < 5.0:
    print("합성 음성 의심")
</code></pre>
            
            <h4>2. ZCR 계산 (Zero Crossing Rate)</h4>
            <p>신호가 0을 교차하는 빈도를 측정합니다.</p>
            <pre><code># ZCR 계산
zcr = librosa.feature.zero_crossing_rate(y)

# 평균 ZCR
zcr_mean = np.mean(zcr)
zcr_std = np.std(zcr)
</code></pre>
            
            <h4>3. 스펙트로그램 생성</h4>
            <p>오디오 신호를 시간-주파수 도메인으로 변환합니다.</p>
            <pre><code># STFT (Short-Time Fourier Transform)
D = librosa.stft(y)

# 파워 스펙트로그램
S = np.abs(D)**2

# Mel 스펙트로그램
mel_spec = librosa.feature.melspectrogram(y=y, sr=sr)

# dB 스케일로 변환
mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
</code></pre>
            
            <h4>4. 오디오 전처리</h4>
            <pre><code># 노이즈 제거
y_trimmed, _ = librosa.effects.trim(y, top_db=20)

# 정규화
y_normalized = librosa.util.normalize(y)

# 리샘플링
y_resampled = librosa.resample(y, orig_sr=sr, target_sr=16000)

# 모노 변환
y_mono = librosa.to_mono(y)
</code></pre>
            
            <h3>딥페이크 음성 탐지</h3>
            
            <h4>1. MFCC 기반 탐지</h4>
            <p><strong>합성 음성의 특징</strong>:</p>
            <ul>
                <li>MFCC 표준편차가 실제 음성보다 낮음 (< 5.0)</li>
                <li>스펙트럼이 더 균일함</li>
                <li>고주파 성분이 부족함</li>
            </ul>
            
            <h4>2. ZCR 기반 탐지</h4>
            <p><strong>합성 음성의 특징</strong>:</p>
            <ul>
                <li>ZCR 변동이 작음</li>
                <li>무성음/유성음 전환이 부자연스러움</li>
            </ul>
            
            <h4>3. 스펙트럼 분석</h4>
            <pre><code># 스펙트럼 중심 계산
spectral_centroids = librosa.feature.spectral_centroid(y=y, sr=sr)

# 스펙트럼 대역폭
spectral_bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr)

# 스펙트럼 롤오프
spectral_rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)

# 합성 음성은 스펙트럼 특성이 단조로움
</code></pre>
            
            <h3>추가 기능</h3>
            
            <h4>1. 템포 및 비트 추출</h4>
            <pre><code># 템포 추정
tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
</code></pre>
            
            <h4>2. 피치 추출</h4>
            <pre><code># 피치 추정
pitches, magnitudes = librosa.piptrack(y=y, sr=sr)
</code></pre>
            
            <h4>3. 화음 분석</h4>
            <pre><code># 크로마그램
chroma = librosa.feature.chroma_stft(y=y, sr=sr)
</code></pre>
            
            <h3>시각화</h3>
            <pre><code>import librosa.display
import matplotlib.pyplot as plt

# 파형 그리기
plt.figure(figsize=(12, 4))
librosa.display.waveshow(y, sr=sr)
plt.title('Waveform')

# Mel 스펙트로그램 그리기
plt.figure(figsize=(12, 4))
librosa.display.specshow(mel_spec_db, sr=sr, x_axis='time', y_axis='mel')
plt.colorbar(format='%+2.0f dB')
plt.title('Mel Spectrogram')
</code></pre>
            
            <h3>성능 최적화</h3>
            <ul>
                <li><strong>배치 처리</strong>: 여러 오디오 파일을 한 번에 처리</li>
                <li><strong>다운샘플링</strong>: 16kHz로 리샘플링하여 처리 속도 향상</li>
                <li><strong>캐싱</strong>: 중복 계산 방지</li>
            </ul>
            
            <h3>설치</h3>
            <pre><code>pip install librosa soundfile</code></pre>
            
            <h3>공식 문서</h3>
            <p><a href="https://librosa.org/" target="_blank">librosa.org</a></p>
        `
    },
    "HeartPy": {
        icon: "💓",
        title: "HeartPy - rPPG 심박 분석 도구",
        content: `
            <h3>개요</h3>
            <p><strong>HeartPy</strong>는 Python에서 심박수(Heart Rate) 및 심박 변이도(HRV)를 분석하기 위한 도구입니다. rPPG (Remote Photoplethysmography) 신호 처리에 최적화되어 있습니다.</p>
            
            <h3>rPPG란?</h3>
            <p><strong>rPPG (Remote Photoplethysmography)</strong>는 카메라를 통해 비접촉식으로 심박수를 측정하는 기술입니다.</p>
            
            <h4>작동 원리</h4>
            <ol>
                <li>심장이 뛸 때마다 혈액이 얼굴 모세혈관을 통과</li>
                <li>혈액량 변화로 피부색이 미세하게 변함</li>
                <li>카메라로 이 색상 변화를 감지</li>
                <li>신호 처리로 심박수 추출</li>
            </ol>
            
            <h3>TruthLens에서의 활용</h3>
            
            <h4>1. rPPG 신호 추출</h4>
            <pre><code>import heartpy as hp
import numpy as np

# ROI에서 RGB 신호 추출 (프레임별)
rgb_signals = extract_rgb_from_roi(frames, face_roi)

# CHROM 알고리즘으로 rPPG 신호 계산
rppg_signal = chrom_algorithm(rgb_signals)

# HeartPy로 심박수 분석
wd, m = hp.process(rppg_signal, sample_rate=30.0)

# 결과
hr = m['bpm']  # 심박수 (BPM)
</code></pre>
            
            <h4>2. SNR (Signal-to-Noise Ratio) 계산</h4>
            <p>rPPG 신호의 품질을 평가합니다.</p>
            <pre><code>def calculate_snr(signal, hr_freq, sample_rate):
    # FFT로 주파수 도메인 변환
    fft = np.fft.fft(signal)
    freqs = np.fft.fftfreq(len(signal), 1/sample_rate)
    
    # 심박 주파수 대역의 파워
    signal_power = np.sum(np.abs(fft[hr_band])**2)
    
    # 노이즈 파워
    noise_power = np.sum(np.abs(fft[noise_band])**2)
    
    # SNR 계산 (dB)
    snr = 10 * np.log10(signal_power / noise_power)
    return snr

# 딥페이크 판정
# 진짜: SNR ≈ -1.97dB
# 가짜: SNR ≈ -3.35dB
if snr < -2.0:
    print("딥페이크 의심")
</code></pre>
            
            <h4>3. 심박 변이도 (HRV) 분석</h4>
            <pre><code># RR 간격 추출
rr_intervals = wd['RR_list']

# HRV 메트릭 계산
hrv_metrics = hp.calculate_hrv(rr_intervals, sample_rate=30.0)

# SDNN (표준편차)
sdnn = hrv_metrics['sdnn']

# RMSSD (연속 차이의 제곱근 평균)
rmssd = hrv_metrics['rmssd']

# 실제 심박은 자연스러운 변동을 보임
# 딥페이크는 HRV가 비정상적으로 낮거나 높음
</code></pre>
            
            <h3>CHROM 알고리즘</h3>
            <p>TruthLens는 <strong>CHROM (Chrominance-based)</strong> 알고리즘을 사용하여 rPPG 신호를 추출합니다.</p>
            
            <pre><code>def chrom_algorithm(rgb_signals):
    R, G, B = rgb_signals
    
    # 정규화
    R_norm = R / np.mean(R)
    G_norm = G / np.mean(G)
    B_norm = B / np.mean(B)
    
    # Chrominance 신호 계산
    X = 3 * R_norm - 2 * G_norm
    Y = 1.5 * R_norm + G_norm - 1.5 * B_norm
    
    # rPPG 신호
    alpha = np.std(X) / np.std(Y)
    rppg = X - alpha * Y
    
    # 밴드패스 필터 (0.7-3.0 Hz = 42-180 BPM)
    rppg_filtered = bandpass_filter(rppg, 0.7, 3.0, sample_rate=30)
    
    return rppg_filtered
</code></pre>
            
            <h3>딥페이크 탐지 기준</h3>
            
            <h4>SNR 기준</h4>
            <ul>
                <li><strong>정상 (REAL)</strong>: SNR > -2.0 dB</li>
                <li><strong>의심 (UNCERTAIN)</strong>: -3.0 < SNR ≤ -2.0 dB</li>
                <li><strong>딥페이크 (FAKE)</strong>: SNR ≤ -3.0 dB</li>
            </ul>
            
            <h4>심박수 범위</h4>
            <ul>
                <li><strong>정상 범위</strong>: 42-180 BPM</li>
                <li><strong>이상 징후</strong>: 범위 밖의 값 또는 감지 불가</li>
            </ul>
            
            <h3>HeartPy 주요 기능</h3>
            
            <h4>1. 피크 감지</h4>
            <pre><code># R 피크 감지
wd, m = hp.process(rppg_signal, sample_rate=30.0)

# 피크 위치
peaks = wd['peaklist']

# 피크 간 간격 (RR intervals)
rr_intervals = wd['RR_list']
</code></pre>
            
            <h4>2. 신호 품질 평가</h4>
            <pre><code># 신호 품질 메트릭
quality = m['breathingrate']  # 호흡률
rejected = m['rejected_segments']  # 거부된 세그먼트
</code></pre>
            
            <h4>3. 시각화</h4>
            <pre><code>import matplotlib.pyplot as plt

# 신호와 피크 시각화
hp.plotter(wd, m)
plt.show()
</code></pre>
            
            <h3>장점</h3>
            <ul>
                <li><strong>비접촉식</strong>: 센서 없이 카메라만으로 측정</li>
                <li><strong>위조 어려움</strong>: 딥페이크가 실제 혈류 변화를 재현하기 매우 어려움</li>
                <li><strong>강력한 증거</strong>: 생리학적 불가능성을 직접 증명</li>
                <li><strong>실시간 처리</strong>: 빠른 분석 속도</li>
            </ul>
            
            <h3>한계</h3>
            <ul>
                <li><strong>조명 의존성</strong>: 어두운 환경에서 정확도 감소</li>
                <li><strong>움직임 민감</strong>: 과도한 머리 움직임 시 노이즈 증가</li>
                <li><strong>피부색</strong>: 매우 어두운 피부에서 신호 약함</li>
            </ul>
            
            <h3>설치</h3>
            <pre><code>pip install heartpy</code></pre>
            
            <h3>공식 문서</h3>
            <p><a href="https://python-heart-rate-analysis-toolkit.readthedocs.io/" target="_blank">HeartPy Documentation</a></p>
        `
    }
};

// Open tech stack modal
function openTechStack(tech) {
    const data = techStackData[tech];
    if (!data) {
        console.error('Tech stack not found:', tech);
        return;
    }

    modalIcon.textContent = data.icon;
    modalTitle.textContent = data.title;
    modalBody.innerHTML = data.content;

    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
}

// Update DOMContentLoaded to include tech stack handlers
document.addEventListener('DOMContentLoaded', () => {
    const tags = document.querySelectorAll('.tag');
    tags.forEach(tag => {
        tag.addEventListener('click', () => {
            const term = tag.textContent.trim();
            openGlossary(term);
        });
    });

    // Add click handlers to workflow cards
    const workflowCards = document.querySelectorAll('.workflow-clickable');
    workflowCards.forEach(card => {
        card.addEventListener('click', () => {
            const workflowStage = card.getAttribute('data-workflow');
            openWorkflow(workflowStage);
        });

        // Add hover effect
        card.style.cursor = 'pointer';
    });

    // Add click handlers to tech stack cards
    const techCards = document.querySelectorAll('.tech-clickable');
    techCards.forEach(card => {
        card.addEventListener('click', () => {
            const tech = card.getAttribute('data-tech');
            openTechStack(tech);
        });

        // Add hover effect
        card.style.cursor = 'pointer';
    });
});

console.log('%c📖 Glossary Modal Loaded', 'font-size: 16px; font-weight: bold; color: #10b981;');
console.log('%c🔄 Workflow Modal Loaded', 'font-size: 16px; font-weight: bold; color: #4f91ff;');
console.log('%c🛠️ Tech Stack Modal Loaded', 'font-size: 16px; font-weight: bold; color: #f59e0b;');
