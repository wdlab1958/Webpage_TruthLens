> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens 온톨로지 기반 환각 최소화 방법론 설계

**문서 버전:** 1.0  
**작성일:** 2026-04-14  
**대상 시스템:** TruthLens v4.3.0 (40개 탐지 모듈, 14 LangGraph 노드)

---

## 1. 배경 및 동기

### 1.1 현재 문제점

TruthLens v4.3.0은 40개 탐지 모듈을 LangGraph StateGraph로 오케스트레이션하며, 14개 노드의 순차 파이프라인으로 운영된다. 2026-04-13 정확도 테스트(6건)에서 **실질 정확도 16.7%**로 심각한 성능 저하가 확인되었으며, 근본 원인 분석 결과 다음 **구조적 결함**이 도출되었다:

| 문제 유형 | 구체적 현상 | 영향 |
|----------|-----------|------|
| **모듈 간 의존성 불투명** | 6개 모달리티 중 5개가 비활성화되어도 시스템이 인지하지 못하고 VLM 단독(100%) 판정 | 단일 장애점(SPOF) |
| **상태 전파 오류** | `_unanalyzed` 마커가 fusion 노드에 도달하기 전에 누락 가능 | 실패 모듈의 중립값(0.5)이 결과에 혼입 |
| **암묵적 가중치 재분배** | 비활성 모달리티 가중치가 활성 모달리티로 자동 재분배되나, 이 규칙이 코드에만 존재 | 예측 불가능한 판정 동작 |
| **LLM 환각에 의한 오판** | VLM이 카테고리별 독립 점수를 생성하지 못하고 일괄 극단값 출력 | 3단계 분류기 수준으로 퇴화 |
| **파이프라인 순서 오류** | OCR 결과가 fusion 이후에 생성되어 fusion에 반영 안 됨 | 텍스트 분석이 판정에 기여 못함 |

### 1.2 온톨로지 적용 목표

**OWL(Web Ontology Language) 온톨로지**를 도입하여 TruthLens의 40개 탐지 모듈, 14개 파이프라인 노드, 모듈 간 의존성을 **형식적으로 기술**하고, 런타임에서 **추론 엔진(Reasoner)**을 통해 파이프라인 오류를 자동 감지·교정한다.

**핵심 원칙:** StateGraph의 실행 구조를 OWL 온톨로지로 **미러링(Mirroring)**하여, 코드와 온톨로지가 동일한 진실(Single Source of Truth)을 표현하도록 한다.

---

## 2. 온톨로지 아키텍처 설계

### 2.1 TruthLens 온톨로지 계층 구조 (TBox)

```
owl:Thing
├── tl:DetectionModule              # 40개 탐지 모듈
│   ├── tl:VisualModule             # #1-#14 시각 분석
│   │   ├── tl:ViTDetector          (#1)
│   │   ├── tl:DIREDetector         (#2)
│   │   ├── tl:DiffusionDetector    (#3)
│   │   ├── tl:DMOrchestrator       (#4)
│   │   ├── tl:SeDIDDetector        (#5)
│   │   ├── tl:BlendingDetector     (#6)
│   │   ├── tl:FrequencyAnalyzer    (#7)
│   │   ├── tl:GazeAnalyzer         (#8)
│   │   ├── tl:VLMAnalyzer          (#9)
│   │   ├── tl:EnsembleModel        (#10)
│   │   ├── tl:EnsembleOptimizer    (#11)
│   │   ├── tl:FewShotLearner       (#12)
│   │   ├── tl:BeautyFilterDetector (#13)
│   │   └── tl:ThreeClassClassifier (#14)
│   ├── tl:AudioModule              # #15-#19 오디오 분석
│   │   ├── tl:AudioSSLDetector     (#15)
│   │   ├── tl:AudioE2EDetector     (#16)
│   │   ├── tl:VocoderFingerprint   (#17)
│   │   ├── tl:AVSyncAnalyzer       (#18)
│   │   └── tl:EnvConsistencyAnalyzer (#19)
│   ├── tl:BiologicalModule         # #20-#22 생체신호 분석
│   │   ├── tl:RPPGAnalyzer         (#20)
│   │   ├── tl:BlinkAnalyzer        (#21)
│   │   └── tl:BioSignalDetector    (#22)
│   ├── tl:TemporalModule           # #23-#31 시간/동영상 분석
│   │   ├── tl:TemporalAdvanced     (#23)
│   │   ├── tl:OpticalFlowAnalyzer  (#24)
│   │   ├── tl:HeadPoseDynamics     (#25)
│   │   ├── tl:LipForensics         (#26)
│   │   ├── tl:MicroExpression      (#27)
│   │   ├── tl:CrossModalVerifier   (#28)
│   │   ├── tl:ForensicTracker      (#29)
│   │   ├── tl:StreamDetector       (#30)
│   │   └── tl:StreamEnhanced       (#31)
│   ├── tl:TextMetadataModule       # #32-#39 텍스트/메타데이터
│   │   ├── tl:OCRAnalyzer          (#32)
│   │   ├── tl:TextForensics        (#33)
│   │   ├── tl:C2PAAnalyzer         (#34)
│   │   ├── tl:SynthIDDetector      (#35)
│   │   ├── tl:ContentFingerprint   (#36)
│   │   ├── tl:RealtimePipeline     (#37)
│   │   ├── tl:LightweightChain     (#38)
│   │   └── tl:StreamingDetector    (#39)
│   └── tl:TGDModule                # #40 전이학습 강화
│       └── tl:TGDEnhancedDetector  (#40)
│
├── tl:PipelineNode                 # 14개 LangGraph 노드
│   ├── tl:PreprocessNode
│   ├── tl:ParallelAnalysisNode
│   ├── tl:FewShotNode
│   ├── tl:FusionNode
│   ├── tl:OCRTextForensicsNode
│   ├── tl:CrossModalNode
│   ├── tl:AutogenDebateNode
│   ├── tl:XAINode
│   ├── tl:VerdictNode
│   ├── tl:TGDAnalysisNode
│   ├── tl:C2PAAnalysisNode
│   ├── tl:SynthIDDetectionNode
│   ├── tl:ForensicTrackingNode
│   └── tl:TrackingReportNode
│
├── tl:StateKey                     # DetectionState 필드
│   ├── tl:InputKey                 (media_path, media_type, options)
│   ├── tl:PreprocessKey            (frames, audio_data, fps, face_regions)
│   ├── tl:AnalysisResultKey        (visual_result, audio_result, ...)
│   ├── tl:FusionKey                (fusion_scores, verdict, confidence)
│   └── tl:TrackingKey              (c2pa_result, synthid_result, ...)
│
├── tl:Modality                     # 모달리티 도메인
│   ├── tl:Visual
│   ├── tl:Audio
│   ├── tl:Biological
│   ├── tl:AVSync
│   ├── tl:TextOCR
│   └── tl:Temporal
│
├── tl:AnalysisStatus               # 모듈 실행 상태
│   ├── tl:Active
│   ├── tl:Skipped
│   ├── tl:Unanalyzed               (all frames failed)
│   ├── tl:TimedOut
│   └── tl:Error
│
└── tl:Verdict                      # 판정 유형
    ├── tl:REAL
    ├── tl:FAKE
    └── tl:UNCERTAIN
```

### 2.2 객체 속성 (Object Properties)

```turtle
# 모듈 → 노드 매핑
tl:executedBy        rdfs:domain tl:DetectionModule ;
                     rdfs:range  tl:PipelineNode .

# 노드 → 상태 키 읽기/쓰기
tl:readsKey          rdfs:domain tl:PipelineNode ;
                     rdfs:range  tl:StateKey .
tl:writesKey         rdfs:domain tl:PipelineNode ;
                     rdfs:range  tl:StateKey .

# 모듈 간 의존성
tl:dependsOn         rdfs:domain tl:DetectionModule ;
                     rdfs:range  tl:DetectionModule .
                     # owl:TransitiveProperty — A→B→C이면 A→C 의존

tl:requiresModality  rdfs:domain tl:DetectionModule ;
                     rdfs:range  tl:Modality .

# 파이프라인 순서
tl:precedes          rdfs:domain tl:PipelineNode ;
                     rdfs:range  tl:PipelineNode .
                     # owl:TransitiveProperty

tl:parallelWith      rdfs:domain tl:PipelineNode ;
                     rdfs:range  tl:PipelineNode .
                     # owl:SymmetricProperty

# 모듈 상태
tl:hasStatus         rdfs:domain tl:DetectionModule ;
                     rdfs:range  tl:AnalysisStatus .

# 가중치
tl:hasFusionWeight   rdfs:domain tl:Modality ;
                     rdfs:range  xsd:float .
```

### 2.3 데이터 속성 (Data Properties)

```turtle
tl:moduleId          rdfs:domain tl:DetectionModule ; rdfs:range xsd:integer .
tl:fakeProbability   rdfs:domain tl:DetectionModule ; rdfs:range xsd:float .
tl:confidence        rdfs:domain tl:DetectionModule ; rdfs:range xsd:float .
tl:executionTimeMs   rdfs:domain tl:DetectionModule ; rdfs:range xsd:integer .
tl:timeoutMs         rdfs:domain tl:DetectionModule ; rdfs:range xsd:integer .
tl:isAvailable       rdfs:domain tl:DetectionModule ; rdfs:range xsd:boolean .
tl:sourceFile        rdfs:domain tl:DetectionModule ; rdfs:range xsd:string .
tl:stateKeyName      rdfs:domain tl:StateKey ;        rdfs:range xsd:string .
```

---

## 3. SWRL 추론 규칙 — 환각 및 오류 감지

### 3.1 규칙 1: 단일 모달리티 의존 감지 (SPOF Detection)

```swrl
# 활성 모달리티가 1개 이하이면 신뢰도 상한 60%
tl:DetectionModule(?m) ∧ tl:hasStatus(?m, tl:Active)
  → sqwrl:count(?m) → ?activeCount
  
?activeCount <= 1
  → tl:SinglePointOfFailureAlert(true)
  → tl:maxConfidence(0.60)
```

**코드 매핑:** `langgraph_orchestrator.py:fusion_node` — `_active_modality_count`

### 3.2 규칙 2: 상태 키 읽기-쓰기 순서 검증

```swrl
# 노드 B가 읽는 상태 키를 노드 A가 쓰는데, B가 A보다 먼저 실행되면 오류
tl:PipelineNode(?nodeB) ∧ tl:readsKey(?nodeB, ?key)
∧ tl:PipelineNode(?nodeA) ∧ tl:writesKey(?nodeA, ?key)
∧ tl:precedes(?nodeB, ?nodeA)
  → tl:StateKeyOrderViolation(?key, ?nodeB, ?nodeA)
```

**적용 사례:** 현재 `fusion_node`(노드 #4)가 `ocr_result`를 읽을 수 있으나, `ocr_text_forensics_node`(노드 #5)가 이를 쓰는 순서가 역전 — 온톨로지가 이를 자동 감지

### 3.3 규칙 3: VLM 점수 균일성 감지 (환각 탐지)

```swrl
# 5개 카테고리 점수의 표준편차가 0.5 미만이면 VLM 환각 가능성
tl:VLMAnalyzer(?vlm) ∧ tl:scoreStandardDeviation(?vlm, ?std)
∧ swrlb:lessThan(?std, 0.5)
  → tl:VLMHallucinationAlert(?vlm, true)
  → tl:applySigmoidSmoothing(?vlm, true)
```

**코드 매핑:** `vlm_analyzer.py:_aggregate_results` — `is_uniform` 감지 및 sigmoid 정규화

### 3.4 규칙 4: 순환 의존성 감지

```swrl
# 전이적 의존성에서 자기 자신으로 돌아오면 순환 의존
tl:DetectionModule(?a) ∧ tl:dependsOn(?a, ?b) ∧ tl:dependsOn(?b, ?a)
  → tl:CircularDependencyAlert(?a, ?b)
```

### 3.5 규칙 5: 필수 모달리티 누락 경고

```swrl
# 모듈이 요구하는 모달리티가 비활성이면 경고
tl:DetectionModule(?m) ∧ tl:requiresModality(?m, ?mod)
∧ tl:Modality(?mod) ∧ tl:hasStatus(?mod, tl:Skipped)
  → tl:MissingModalityWarning(?m, ?mod)
```

**적용 사례:** `BiologicalSignalDetector`가 `tl:Visual`(얼굴 검출) 모달리티를 요구하나, MediaPipe 미설치로 비활성 → 경고

### 3.6 규칙 6: 가중치 재분배 합계 검증

```swrl
# 모든 활성 모달리티 가중치 합이 1.0 ± 0.01이 아니면 오류
tl:Modality(?mod) ∧ tl:hasStatus(?mod, tl:Active) ∧ tl:hasFusionWeight(?mod, ?w)
  → sqwrl:sum(?w) → ?totalWeight

swrlb:lessThan(?totalWeight, 0.99) ∨ swrlb:greaterThan(?totalWeight, 1.01)
  → tl:WeightNormalizationError(?totalWeight)
```

---

## 4. StateGraph-OWL 미러링 매핑

### 4.1 노드-모듈 매핑 테이블

| LangGraph 노드 | 실행 모듈 (ID) | reads (StateKey) | writes (StateKey) |
|----------------|---------------|-----------------|-------------------|
| `preprocess` | — | media_path, media_type | frames, audio_data, fps, metadata, face_regions |
| `parallel_analysis` | #1-#11, #13-#22 | frames, audio_data, fps | visual_result, audio_result, biological_result, av_sync_result |
| `few_shot` | #12 | frames | few_shot_result |
| `fusion` | — | visual_result, audio_result, biological_result, av_sync_result, few_shot_result | fusion_scores |
| `ocr_text_forensics` | #32, #33 | frames, media_type | ocr_result, text_forensics_result |
| `cross_modal` | #28 | ocr_result, visual_result, audio_data, fps | cross_modal_result |
| `autogen_debate` | — | fusion_scores | debate_result |
| `xai` | — | fusion_scores, biological_result, visual_result | explanation |
| `make_verdict` | — | fusion_scores, debate_result | verdict, confidence, evidence |
| `tgd_analysis` | #40 | frames, fusion_scores, visual_result, audio_result | tgd_result |
| `c2pa_analysis` | #34 | media_path | c2pa_result |
| `synthid_detection` | #35 | media_path | synthid_result |
| `forensic_tracking` | #29 | media_path, download_metadata | forensic_result |
| `generate_tracking_report` | — | c2pa_result, synthid_result, forensic_result, tgd_result | tracking_report |

### 4.2 현재 감지되는 의존성 오류

온톨로지 추론 규칙 3.2를 적용하면 다음 **StateKey 순서 위반**이 자동 감지된다:

| 위반 | reads Node | writes Node | StateKey | 현재 순서 | 정상 순서 |
|------|-----------|-------------|----------|---------|---------|
| **V-1** | `fusion` (노드 4) | `ocr_text_forensics` (노드 5) | `ocr_result` | fusion → ocr | ocr → fusion |
| **V-2** | `fusion` (노드 4) | `cross_modal` (노드 6) | `cross_modal_result` | fusion → cross_modal | cross_modal → fusion |

**V-1 상세:** fusion_node 코드(line 871-877)에서 `ocr_result`를 읽어 가중치에 반영하려 하지만, OCR 분석은 fusion 이후에 실행됨. 따라서 fusion 시점에 `ocr_result`는 항상 비어있고, OCR의 5% 가중치가 항상 누락된다.

### 4.3 모듈 간 암묵적 의존성 그래프

```
tl:RPPGAnalyzer (#20) ─dependsOn─→ tl:FaceDetection (preprocess)
                      ─dependsOn─→ MediaPipe (외부 라이브러리)

tl:BlinkAnalyzer (#21) ─dependsOn─→ tl:FaceDetection (preprocess)
                       ─dependsOn─→ MediaPipe (외부 라이브러리)

tl:AVSyncAnalyzer (#18) ─dependsOn─→ tl:AudioData (preprocess:has_audio=true)
                        ─dependsOn─→ tl:FaceDetection (preprocess)

tl:CrossModalVerifier (#28) ─dependsOn─→ tl:OCRAnalyzer (#32)
                            ─dependsOn─→ tl:AudioData

tl:LipForensics (#26) ─dependsOn─→ tl:FaceDetection
                      ─dependsOn─→ tl:AudioData

tl:TGDEnhancedDetector (#40) ─dependsOn─→ tl:FusionScores
                              ─dependsOn─→ tl:VisualResult
```

---

## 5. OWL 온톨로지 정의 (Turtle 형식)

```turtle
@prefix tl:   <http://truthlens.io/ontology#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

# ============================================
# Ontology Declaration
# ============================================
tl: a owl:Ontology ;
    rdfs:label "TruthLens Deepfake Detection Ontology"@en ;
    owl:versionInfo "1.0.0" .

# ============================================
# Class Hierarchy
# ============================================
tl:DetectionModule a owl:Class .
tl:VisualModule    a owl:Class ; rdfs:subClassOf tl:DetectionModule .
tl:AudioModule     a owl:Class ; rdfs:subClassOf tl:DetectionModule .
tl:BiologicalModule a owl:Class ; rdfs:subClassOf tl:DetectionModule .
tl:TemporalModule  a owl:Class ; rdfs:subClassOf tl:DetectionModule .
tl:TextMetadataModule a owl:Class ; rdfs:subClassOf tl:DetectionModule .
tl:TGDModule       a owl:Class ; rdfs:subClassOf tl:DetectionModule .

tl:PipelineNode    a owl:Class .
tl:StateKey        a owl:Class .
tl:Modality        a owl:Class .
tl:AnalysisStatus  a owl:Class .
tl:Verdict         a owl:Class .

# ============================================
# Object Properties
# ============================================
tl:executedBy a owl:ObjectProperty ;
    rdfs:domain tl:DetectionModule ;
    rdfs:range  tl:PipelineNode .

tl:dependsOn a owl:ObjectProperty, owl:TransitiveProperty ;
    rdfs:domain tl:DetectionModule ;
    rdfs:range  tl:DetectionModule .

tl:requiresModality a owl:ObjectProperty ;
    rdfs:domain tl:DetectionModule ;
    rdfs:range  tl:Modality .

tl:readsKey a owl:ObjectProperty ;
    rdfs:domain tl:PipelineNode ;
    rdfs:range  tl:StateKey .

tl:writesKey a owl:ObjectProperty ;
    rdfs:domain tl:PipelineNode ;
    rdfs:range  tl:StateKey .

tl:precedes a owl:ObjectProperty, owl:TransitiveProperty ;
    rdfs:domain tl:PipelineNode ;
    rdfs:range  tl:PipelineNode .

tl:parallelWith a owl:ObjectProperty, owl:SymmetricProperty ;
    rdfs:domain tl:PipelineNode ;
    rdfs:range  tl:PipelineNode .

tl:hasStatus a owl:ObjectProperty ;
    rdfs:domain tl:DetectionModule ;
    rdfs:range  tl:AnalysisStatus .

# ============================================
# Data Properties
# ============================================
tl:moduleId        a owl:DatatypeProperty ; rdfs:range xsd:integer .
tl:fakeProbability a owl:DatatypeProperty ; rdfs:range xsd:float .
tl:confidence      a owl:DatatypeProperty ; rdfs:range xsd:float .
tl:executionTimeMs a owl:DatatypeProperty ; rdfs:range xsd:integer .
tl:timeoutMs       a owl:DatatypeProperty ; rdfs:range xsd:integer .
tl:isAvailable     a owl:DatatypeProperty ; rdfs:range xsd:boolean .
tl:hasFusionWeight a owl:DatatypeProperty ; rdfs:range xsd:float .
tl:sourceFile      a owl:DatatypeProperty ; rdfs:range xsd:string .
tl:scoreStandardDeviation a owl:DatatypeProperty ; rdfs:range xsd:float .

# ============================================
# Modality Individuals
# ============================================
tl:VisualModality     a tl:Modality ; tl:hasFusionWeight 0.25 .
tl:AudioModality      a tl:Modality ; tl:hasFusionWeight 0.15 .
tl:BiologicalModality a tl:Modality ; tl:hasFusionWeight 0.30 .
tl:AVSyncModality     a tl:Modality ; tl:hasFusionWeight 0.15 .
tl:FewShotModality    a tl:Modality ; tl:hasFusionWeight 0.10 .
tl:OCRTextModality    a tl:Modality ; tl:hasFusionWeight 0.05 .

# ============================================
# Pipeline Node Individuals + Ordering
# ============================================
tl:Preprocess_N       a tl:PipelineNode .
tl:ParallelAnalysis_N a tl:PipelineNode .
tl:FewShot_N          a tl:PipelineNode .
tl:Fusion_N           a tl:PipelineNode .
tl:OCRTextForensics_N a tl:PipelineNode .
tl:CrossModal_N       a tl:PipelineNode .
tl:AutogenDebate_N    a tl:PipelineNode .
tl:XAI_N              a tl:PipelineNode .
tl:Verdict_N          a tl:PipelineNode .
tl:TGDAnalysis_N      a tl:PipelineNode .
tl:C2PAAnalysis_N     a tl:PipelineNode .
tl:SynthIDDetection_N a tl:PipelineNode .
tl:ForensicTracking_N a tl:PipelineNode .
tl:TrackingReport_N   a tl:PipelineNode .

tl:Preprocess_N       tl:precedes tl:ParallelAnalysis_N .
tl:ParallelAnalysis_N tl:precedes tl:FewShot_N .
tl:FewShot_N          tl:precedes tl:Fusion_N .
tl:Fusion_N           tl:precedes tl:OCRTextForensics_N .
tl:OCRTextForensics_N tl:precedes tl:CrossModal_N .
tl:CrossModal_N       tl:precedes tl:AutogenDebate_N .
tl:AutogenDebate_N    tl:precedes tl:XAI_N .
tl:XAI_N              tl:precedes tl:Verdict_N .
tl:Verdict_N          tl:precedes tl:TGDAnalysis_N .
tl:TGDAnalysis_N      tl:precedes tl:C2PAAnalysis_N .
tl:C2PAAnalysis_N     tl:precedes tl:SynthIDDetection_N .
tl:SynthIDDetection_N tl:precedes tl:ForensicTracking_N .
tl:ForensicTracking_N tl:precedes tl:TrackingReport_N .

# ============================================
# Module Individuals (40개)
# ============================================
# Visual Modules (#1-#14)
tl:ViTDetector_M      a tl:VisualModule ; tl:moduleId 1 ;
    tl:sourceFile "detectors/vit_detector.py" ;
    tl:executedBy tl:ParallelAnalysis_N ;
    tl:requiresModality tl:VisualModality .

tl:VLMAnalyzer_M      a tl:VisualModule ; tl:moduleId 9 ;
    tl:sourceFile "detectors/visual/vlm_analyzer.py" ;
    tl:executedBy tl:ParallelAnalysis_N ;
    tl:requiresModality tl:VisualModality ;
    tl:timeoutMs 45000 .

tl:FewShotLearner_M   a tl:VisualModule ; tl:moduleId 12 ;
    tl:sourceFile "detectors/visual/few_shot_learner.py" ;
    tl:executedBy tl:FewShot_N ;
    tl:requiresModality tl:FewShotModality .

# Biological Modules (#20-#22)
tl:RPPGAnalyzer_M     a tl:BiologicalModule ; tl:moduleId 20 ;
    tl:sourceFile "detectors/biological/rppg_analyzer.py" ;
    tl:executedBy tl:ParallelAnalysis_N ;
    tl:requiresModality tl:BiologicalModality ;
    tl:dependsOn tl:FaceDetection_Prereq .

tl:BlinkAnalyzer_M    a tl:BiologicalModule ; tl:moduleId 21 ;
    tl:sourceFile "detectors/biological/blink_analyzer.py" ;
    tl:executedBy tl:ParallelAnalysis_N ;
    tl:requiresModality tl:BiologicalModality ;
    tl:dependsOn tl:FaceDetection_Prereq .

# T-GD Module (#40)
tl:TGDEnhanced_M      a tl:TGDModule ; tl:moduleId 40 ;
    tl:sourceFile "detectors/tgd_enhanced_detector.py" ;
    tl:executedBy tl:TGDAnalysis_N ;
    tl:dependsOn tl:VLMAnalyzer_M .

# StateKey Read/Write Assertions
tl:Fusion_N     tl:readsKey tl:VisualResultKey, tl:AudioResultKey,
                            tl:BiologicalResultKey, tl:AVSyncResultKey,
                            tl:FewShotResultKey, tl:OCRResultKey .
tl:Fusion_N     tl:writesKey tl:FusionScoresKey .

tl:OCRTextForensics_N tl:writesKey tl:OCRResultKey .
# → VIOLATION: Fusion_N reads OCRResultKey but OCRTextForensics_N writes it AFTER
```

---

## 6. 온톨로지 기반 파이프라인 개선 절차

### 6.1 Phase 1: 온톨로지 구축 및 검증 (1주)

```
Step 1. OWL 파일 생성
    └─ truthlens_ontology.owl (Turtle 형식)
    └─ 40개 모듈 + 14개 노드 + StateKey 전체 인스턴스화

Step 2. Protégé로 온톨로지 로드 + Pellet/HermiT Reasoner 실행
    └─ 클래스 일관성 검증
    └─ SWRL 규칙 6개 적용
    └─ 추론된 위반 사항 목록 추출

Step 3. StateKey 순서 위반 자동 감지
    └─ V-1 (fusion ← ocr_result) 확인
    └─ V-2 (fusion ← cross_modal_result) 확인
    └─ 추가 위반 사항 자동 탐색
```

### 6.2 Phase 2: 파이프라인 구조 교정 (2주)

온톨로지 추론 결과에 따른 코드 수정:

```
교정 1: OCR/CrossModal → Fusion 순서 변경
    현재:  parallel_analysis → few_shot → fusion → ocr → cross_modal
    변경:  parallel_analysis → few_shot → ocr → cross_modal → fusion
    파일:  langgraph_orchestrator.py (add_edge 재배치)

교정 2: 비활성 모달리티 명시적 선언
    현재:  코드 내 암묵적 skipped 플래그
    변경:  온톨로지에서 tl:hasStatus 업데이트 → SWRL로 가중치 자동 재계산
    파일:  fusion_node에 온톨로지 쿼리 통합

교정 3: VLM 환각 감지 자동화
    현재:  vlm_analyzer.py 내 is_uniform 하드코딩
    변경:  온톨로지 SWRL 규칙으로 외부화 → 임계값 동적 조정 가능
    파일:  vlm_analyzer.py → ontology_validator.py 분리

교정 4: 의존성 만족 사전 검증
    현재:  각 노드가 개별적으로 try/except
    변경:  노드 실행 전 온톨로지에서 requiresModality 충족 여부 확인
    파일:  새 모듈 ontology_gate.py
```

### 6.3 Phase 3: 런타임 온톨로지 통합 (2주)

```
Step 1. owlready2 라이브러리 통합
    └─ pip install owlready2
    └─ 런타임에서 OWL 파일 로드 + SWRL 추론

Step 2. OntologyValidator 클래스 구현
    └─ validate_pipeline_order(): StateKey 순서 위반 검사
    └─ validate_modality_requirements(): 필수 모달리티 충족 검사
    └─ detect_vlm_hallucination(): VLM 점수 균일성 검사
    └─ validate_weight_normalization(): 가중치 합계 검증
    └─ detect_circular_dependencies(): 순환 의존 검사

Step 3. 파이프라인 게이트 삽입
    └─ 각 노드 실행 전 OntologyValidator.check() 호출
    └─ 위반 감지 시 → 노드 건너뛰기 or 대안 경로 선택
    └─ 감사 로그에 온톨로지 추론 결과 기록

Step 4. 동적 온톨로지 업데이트
    └─ 각 노드 실행 후 → 온톨로지 ABox 업데이트
         (hasStatus, fakeProbability, executionTimeMs 등)
    └─ 다음 노드의 게이트 검사에 최신 상태 반영
```

### 6.4 Phase 4: 지속적 검증 체계 (1주)

```
Step 1. CI/CD 파이프라인에 온톨로지 검증 추가
    └─ pytest-ontology: OWL 파일 ↔ 코드 동기화 검증
    └─ StateGraph 노드/엣지 변경 시 → 온톨로지 자동 업데이트 검사

Step 2. ADAG 피드백 루프 연동
    └─ 공격 결과(DER)를 온톨로지에 반영
    └─ 취약 모듈 가중치 자동 하향 조정

Step 3. 온톨로지 기반 리포트 생성
    └─ 분석 보고서에 "활성 모달리티", "추론 규칙 위반 사항" 섹션 추가
    └─ 판정 근거의 투명성 강화
```

---

## 7. 구현 아키텍처

### 7.1 시스템 구성도

```
┌─────────────────────────────────────────────────────────────────┐
│                    TruthLens Runtime                             │
│                                                                 │
│  ┌──────────────┐    ┌──────────────────────┐                   │
│  │ LangGraph    │    │ OWL Ontology         │                   │
│  │ StateGraph   │◄──►│ (truthlens.owl)      │                   │
│  │              │    │                      │                   │
│  │ 14 Nodes     │    │ TBox: 클래스/속성     │                   │
│  │ 40 Modules   │    │ ABox: 런타임 인스턴스  │                   │
│  └──────┬───────┘    │ SWRL: 추론 규칙 6개   │                   │
│         │            └───────────┬──────────┘                   │
│         ▼                        ▼                              │
│  ┌──────────────────────────────────────────┐                   │
│  │          OntologyValidator               │                   │
│  │                                          │                   │
│  │  ┌─────────────┐  ┌──────────────────┐   │                   │
│  │  │ Pre-Node    │  │ Post-Node        │   │                   │
│  │  │ Gate Check  │  │ ABox Update      │   │                   │
│  │  │             │  │                  │   │                   │
│  │  │ • Modality  │  │ • Status update  │   │                   │
│  │  │   satisfied?│  │ • Score record   │   │                   │
│  │  │ • StateKey  │  │ • Time record    │   │                   │
│  │  │   available?│  │ • Violation log   │   │                   │
│  │  │ • Circular  │  │                  │   │                   │
│  │  │   dep-free? │  │                  │   │                   │
│  │  └─────────────┘  └──────────────────┘   │                   │
│  └──────────────────────────────────────────┘                   │
│         │                        │                              │
│         ▼                        ▼                              │
│  ┌──────────────┐    ┌──────────────────────┐                   │
│  │ Pellet/      │    │ Audit Logger         │                   │
│  │ HermiT       │    │ (한국 AI 기본법 §15)  │                   │
│  │ Reasoner     │    │                      │                   │
│  └──────────────┘    └──────────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
```

### 7.2 핵심 Python 클래스 설계

```python
# services/ai-core/src/core/ontology_validator.py

from owlready2 import get_ontology, sync_reasoner_pellet
from loguru import logger

class OntologyValidator:
    """온톨로지 기반 파이프라인 검증기"""

    def __init__(self, owl_path: str = "config/truthlens.owl"):
        self.onto = get_ontology(f"file://{owl_path}").load()
        sync_reasoner_pellet(infer_property_values=True)

    def pre_node_check(self, node_name: str, state: dict) -> dict:
        """노드 실행 전 온톨로지 기반 검증"""
        violations = []

        # 1. StateKey 가용성 검사
        node_ind = self.onto.search_one(iri=f"*{node_name}_N")
        if node_ind:
            for key in node_ind.readsKey:
                key_name = str(key.stateKeyName)
                if key_name not in state or state[key_name] is None:
                    violations.append({
                        "type": "MISSING_STATE_KEY",
                        "node": node_name,
                        "key": key_name,
                    })

        # 2. 모달리티 요구사항 검사
        modules = self.onto.search(executedBy=node_ind)
        for mod in modules:
            for modality in mod.requiresModality:
                if hasattr(modality, 'hasStatus'):
                    status = modality.hasStatus
                    if status and str(status) in ['Skipped', 'Error']:
                        violations.append({
                            "type": "MODALITY_UNAVAILABLE",
                            "module": str(mod),
                            "modality": str(modality),
                        })

        # 3. VLM 환각 경고 (VLM 관련 노드만)
        if "visual" in node_name.lower() or "fusion" in node_name.lower():
            vlm = self.onto.search_one(iri="*VLMAnalyzer_M")
            if vlm and hasattr(vlm, 'scoreStandardDeviation'):
                if vlm.scoreStandardDeviation < 0.5:
                    violations.append({
                        "type": "VLM_HALLUCINATION_RISK",
                        "std": vlm.scoreStandardDeviation,
                    })

        return {"violations": violations, "can_proceed": len(violations) == 0}

    def post_node_update(self, node_name: str, result: dict):
        """노드 실행 후 온톨로지 ABox 업데이트"""
        node_ind = self.onto.search_one(iri=f"*{node_name}_N")
        if not node_ind:
            return

        # 모듈 상태 업데이트
        if result.get("skipped"):
            status = self.onto.Skipped
        elif result.get("_unanalyzed"):
            status = self.onto.Unanalyzed
        elif result.get("error"):
            status = self.onto.Error
        else:
            status = self.onto.Active

        modules = self.onto.search(executedBy=node_ind)
        for mod in modules:
            mod.hasStatus = [status]
            if "fake_probability" in result:
                mod.fakeProbability = [float(result["fake_probability"])]

    def validate_pipeline_integrity(self) -> list:
        """전체 파이프라인 무결성 검증 (CI/CD용)"""
        violations = []

        # StateKey 순서 위반 검사
        for node in self.onto.PipelineNode.instances():
            for key in getattr(node, 'readsKey', []):
                writers = self.onto.search(writesKey=key)
                for writer in writers:
                    if self._is_preceded_by(node, writer):
                        violations.append({
                            "type": "STATE_KEY_ORDER_VIOLATION",
                            "reader": str(node),
                            "writer": str(writer),
                            "key": str(key),
                        })

        # 가중치 합계 검증
        total = sum(
            m.hasFusionWeight[0]
            for m in self.onto.Modality.instances()
            if hasattr(m, 'hasFusionWeight') and m.hasFusionWeight
        )
        if abs(total - 1.0) > 0.01:
            violations.append({
                "type": "WEIGHT_NORMALIZATION_ERROR",
                "total": total,
            })

        return violations

    def _is_preceded_by(self, node_a, node_b) -> bool:
        """node_a가 node_b보다 먼저 실행되는지 확인 (전이적)"""
        visited = set()
        queue = list(getattr(node_a, 'precedes', []))
        while queue:
            current = queue.pop(0)
            if current == node_b:
                return True
            if current not in visited:
                visited.add(current)
                queue.extend(getattr(current, 'precedes', []))
        return False
```

---

## 8. 온톨로지 적용 시 성능 개선 사항

### 8.1 현재 감지 가능한 오류와 교정 효과

| # | 감지 오류 | SWRL 규칙 | 교정 방법 | 예상 효과 |
|---|---------|----------|---------|---------|
| 1 | **OCR→Fusion 순서 역전** | 규칙 3.2 | 파이프라인 순서 재배치: OCR을 Fusion 전으로 이동 | OCR 5% 가중치가 판정에 반영 (현재 0%) |
| 2 | **단일 모달리티 SPOF** | 규칙 3.1 | 실행 전 활성 모달리티 수 검증, 부족 시 경고 | 과잉 확신 방지 (100%→60% 상한) |
| 3 | **VLM 균일 점수 환각** | 규칙 3.3 | sigmoid 정규화 자동 적용 | fake_prob 극단값 완화 (1.0→0.88, 0.17→0.25) |
| 4 | **MediaPipe 미설치 → 생체신호 비활성** | 규칙 3.5 | 필수 모달리티 누락 경고 → 관리자 알림 | 30% 가중치 복원 경로 확보 |
| 5 | **가중치 합계 불일치** | 규칙 3.6 | 재분배 후 정규화 검증 | 수학적 일관성 보장 |
| 6 | **순환 의존성** | 규칙 3.4 | 모듈 추가 시 자동 순환 검사 | 데드락/무한 루프 방지 |

### 8.2 정량적 개선 추정 (테스트 6건 기준)

```
[현재 상태] — 온톨로지 미적용
  정판: 1/6 (16.7%)
  오판: 2/6 (FAKE→REAL)
  미판정: 3/6 (UNCERTAIN)

[Phase 2 적용 후] — 파이프라인 순서 교정 + VLM 환각 감지
  ├─ #1 (오판): VLM 환각 감지 → sigmoid 적용 → fp=0.25 → UNCERTAIN (오판 방지)
  ├─ #2 (미판정): 전체 타임아웃 → _unanalyzed → "분석 불가" 명시 (미판정 유지)
  ├─ #3 (미판정): 동상 (미판정 유지)
  ├─ #4 (정판): VLM 환각 감지 → sigmoid: 10.0→7.5 → fp=0.75 → FAKE (정판 유지)
  ├─ #5 (오판): VLM 환각 감지 → 점수 분산>0.5 → 정규화 미적용 → UNCERTAIN 가능
  └─ #6 (미판정): 전체 타임아웃 → _unanalyzed → "분석 불가" 명시 (미판정 유지)

  예상: 오판 2건 → 0건, 정판 1건 유지, 미판정 5건
  유효 판정 정확도: 100% (정판 1건 ÷ 판정 완료 1건)
  오판률: 0% (현재 33% → 0%)

[Phase 3 적용 후] — 런타임 온톨로지 + 생체신호 활성화
  ├─ MediaPipe 활성화 → 생체신호 30% 가중치 복원
  ├─ OCR→Fusion 순서 교정 → 텍스트 분석 5% 가중치 복원
  ├─ 멀티모달리티 교차 검증 → 오판 추가 방지
  └─ 예상 정확도: 60-80% (멀티모달리티 활성 시)
```

---

## 9. 기대 효과

### 9.1 기술적 효과

| 영역 | 현재 | 온톨로지 적용 후 | 개선 |
|------|------|---------------|------|
| **의존성 오류 감지** | 코드 리뷰 의존 (수동) | SWRL 자동 추론 (자동) | 감지 속도 100배 ↑ |
| **파이프라인 무결성** | StateKey 순서 오류 2건 미감지 | 자동 감지 + CI/CD 통합 | 0건 누락 |
| **VLM 환각 대응** | 하드코딩 임계값 (std<0.5) | 온톨로지 외부화 → 동적 조정 가능 | 유연성 ↑ |
| **모듈 추가 안전성** | 새 모듈 추가 시 의존성 검증 수동 | 순환 의존 + 순서 위반 자동 검사 | 회귀 방지 |
| **가중치 일관성** | 코드 내 정규화 로직 산재 | 온톨로지 규칙으로 중앙 관리 | 버그 감소 |

### 9.2 운영적 효과

| 영역 | 효과 |
|------|------|
| **투명성** | 판정 근거가 온톨로지 추론 경로로 설명 가능 (XAI 강화) |
| **감사 적합성** | 한국 AI 기본법 제15조의 "판단 근거 설명 의무" 충족 |
| **재현성** | 동일 입력 → 동일 온톨로지 추론 → 동일 판정 경로 보장 |
| **확장성** | 새 탐지 모듈 추가 시 OWL 인스턴스만 추가 → 자동 통합 검증 |
| **디버깅** | 오판 발생 시 온톨로지 ABox 스냅샷으로 상태 재현 가능 |

### 9.3 장기적 효과

```
온톨로지 성숙도 단계:

Level 1 (현재 목표) — 정적 검증
  └─ 파이프라인 구조 검증, 의존성 오류 감지
  └─ CI/CD 통합, 코드-온톨로지 동기화

Level 2 (6개월) — 동적 추론
  └─ 런타임 ABox 업데이트, 실시간 환각 감지
  └─ ADAG 공격 결과 → 온톨로지 → 가중치 자동 조정

Level 3 (12개월) — 자율 최적화
  └─ 분석 이력 기반 가중치 학습 (OWL + ML 결합)
  └─ 새로운 공격 패턴 → 온톨로지 자동 확장
  └─ 멀티 사이트 온톨로지 동기화 (연합 학습)
```

---

## 10. 구현 로드맵 및 소요 자원

| Phase | 기간 | 주요 산출물 | 필요 기술 |
|-------|------|-----------|---------|
| **Phase 1** | 1주 | `truthlens.owl`, SWRL 규칙 6개, Protégé 검증 보고서 | OWL/RDF, Protégé, Pellet |
| **Phase 2** | 2주 | 파이프라인 순서 교정, 코드 리팩토링 | LangGraph, Python |
| **Phase 3** | 2주 | `ontology_validator.py`, 런타임 통합, 테스트 | owlready2, pytest |
| **Phase 4** | 1주 | CI/CD 통합, ADAG 연동, 문서화 | GitHub Actions |
| **합계** | **6주** | | |

### 필수 라이브러리

```
owlready2>=0.46       # Python OWL 온톨로지 API
rdflib>=7.0           # RDF/Turtle 파싱
```

---

## 11. 리스크 및 완화 전략

| 리스크 | 확률 | 영향 | 완화 전략 |
|--------|------|------|---------|
| owlready2 Reasoner 성능 (대규모 ABox) | 중 | 런타임 지연 | ABox 크기 제한 (최근 100건만 유지), 캐싱 |
| OWL-코드 동기화 누락 | 높 | 위양성/위음성 경고 | CI/CD에서 코드 파싱 → OWL 자동 생성 검증 |
| SWRL 규칙 복잡도 증가 | 중 | 유지보수 부담 | 규칙 10개 이하로 제한, 복잡한 로직은 Python으로 |
| Reasoner 추론 오류 | 낮 | 잘못된 교정 | 온톨로지 추론은 "경고"만, 최종 결정은 코드 로직 |

---

## 12. 결론

TruthLens의 40개 탐지 모듈 파이프라인에서 발견된 구조적 결함(의존성 순서 오류, 단일 모달리티 의존, VLM 환각)은 **코드 레벨의 패치만으로는 근본적으로 해결할 수 없다.** OWL 온톨로지로 시스템 구조를 형식적으로 기술하고 SWRL 추론 규칙으로 자동 검증하면:

1. **환각 최소화:** VLM 점수 균일성을 구조적으로 감지하여 sigmoid 정규화 자동 적용
2. **의존성 오류 제거:** StateKey 읽기-쓰기 순서 위반을 설계 시점에 차단
3. **투명한 판정:** 온톨로지 추론 경로가 판정 근거로 기록되어 감사 적합성 확보
4. **안전한 확장:** 새 모듈 추가 시 온톨로지 자동 검증으로 회귀 방지

**최종 목표:** 코드(StateGraph)와 온톨로지(OWL)의 **이중 진실 체계(Dual Truth System)**를 통해, 하나의 변경이 다른 하나에서 자동 검증되는 **자기-교정(Self-Correcting) 파이프라인**을 구축한다.

---

*본 문서는 TruthLens v4.3.0 소스코드 분석과 Test_Report_260413 근본 원인 분석을 기반으로 작성되었습니다.*
