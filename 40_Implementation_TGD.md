> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens Module #40: T-GD (Transfer Learning for Generative Detection) 구현 계획서

> **문서 번호**: A3-TL-TGD-IMPL-2026-040
> **기준 설계서**: TruthLens_TGD_Implementation_Design.docx (v1.0)
> **작성일**: 2026-04-08
> **대상 시스템**: TruthLens LangGraph 40-Module Pipeline (Module #40)

---

## 1. 개요

### 1.1 배경

TruthLens_TGD_Implementation_Design.docx 설계서에서는 T-GD를 "Module #39"로 기술하고 있으나, 현재 TruthLens 시스템은 이미 **39개 탐지 모듈**이 구현되어 있다 (TruthLens_Power.md 기준 Module #01 ~ #39). 따라서 T-GD는 **Module #40**으로 배정하여 구현한다.

### 1.2 T-GD 기술 개요

T-GD(Transfer Learning for Generative Detection)는 사전 학습된 ViT-L/CLIP backbone 위에 **Dual-Head Architecture**(Detection Head + Attribution Head)를 구축하여:

- **Detection**: 합성 여부 판별 (AUROC 95%+ 목표)
- **Attribution**: 생성 모델 출처 특정 (500개 모델 커버, 98%+ 정확도)
- **Legal Evidence Score (LES)**: 법적 증거력 정량화 (0~100점)

를 동시에 수행하는 전이 학습 기반 탐지 기술이다.

### 1.3 기존 모듈과의 관계

| 구분 | 기존 TruthLens (Module #01~#39) | T-GD Module #40 |
|------|-------------------------------|-----------------|
| Detection AUROC | ~88% | 95%+ 목표 |
| Model Attribution | 미지원 | 98%+ (500개 모델) |
| rPPG 우회 대응 | ~50% 회피 허용 | ~15% 이하 억제 |
| 법적 증거력 | Binary 탐지 결과 | 생성 모델 계보 명시 (LES 점수) |
| 추론 속도 | ~0.8s/frame | ~0.5s/frame (TensorRT) |

---

## 2. 아키텍처 설계

### 2.1 Dual-Head Architecture

```
┌─────────────────────────────────────────────────────────┐
│          TruthLens LangGraph StateGraph                 │
│                                                         │
│  Module #01~#39  ──►  Module #40 (TGD-Enhanced)        │
│  (기존 파이프라인)          │                            │
│                            ▼                            │
│                  ┌─────────────────┐                    │
│                  │  T-GD Backbone  │  (Shared Weights)  │
│                  │  ViT-L / CLIP   │                    │
│                  └────────┬────────┘                    │
│                    ┌──────┴──────┐                      │
│                    ▼             ▼                      │
│           ┌──────────────┐  ┌──────────────┐           │
│           │ Detection    │  │ Attribution  │           │
│           │ Head         │  │ Head         │           │
│           │ AUROC 95%+   │  │ 98%+ Acc.    │           │
│           └──────┬───────┘  └──────┬───────┘           │
│                  └────────┬────────┘                    │
│                           ▼                             │
│                  ┌─────────────────┐                    │
│                  │  Fusion Engine  │                    │
│                  │ + Confidence    │                    │
│                  │   Calibration   │                    │
│                  └────────┬────────┘                    │
│                           ▼                             │
│                  TruthLensState 출력                    │
└─────────────────────────────────────────────────────────┘
```

**설계 철학**: Detection과 Attribution을 공유 backbone 위에 분리된 Head로 구성한다. ADAG Red Team의 단일 계층 우회 공격에 대한 방어 심도(Defense in Depth)를 확보한다.

### 2.2 TruthLensState 확장 스키마

```python
class TruthLensState(TypedDict):
    # 기존 필드
    media: MediaFrame
    module_results: Dict[str, Any]

    # T-GD 확장 필드 (Module #40)
    tgd_detection: TGDDetectionResult      # AUROC score, binary decision
    tgd_attribution: TGDAttributionResult  # model_family, confidence, lineage
    tgd_features: torch.Tensor             # shared backbone features
    adversarial_flags: List[str]           # ADAG Red Team 탐지 마커

class TGDAttributionResult(TypedDict):
    attributed_model: str           # e.g. 'StableDiffusion-XL-1.0'
    model_family: str               # e.g. 'Diffusion-UNet'
    confidence: float               # 0.0 ~ 1.0
    top_k_candidates: List[Dict]    # Top-5 후보
    generation_artifacts: Dict      # 주파수/통계적 특징
    legal_evidence_score: float     # 법적 증거력 점수 (0~100)
```

### 2.3 데이터 흐름

```
입력 미디어
    ↓
Module #01~#39 (기존 파이프라인)
    ↓
Module #40 (TGD-Enhanced)
    ├─ T-GD Backbone (ViT-L/CLIP) → Feature 추출 [B, 1024]
    ├─ Detection Head → is_synthetic, confidence, raw_logit
    ├─ Attribution Head → attributed_model, top5_candidates
    ├─ Fusion Engine → 기존 모듈 + T-GD 앙상블
    └─ LES Calculator → legal_evidence_score
    ↓
최종 판정 (ForensicVerdict)
```

---

## 3. 구현 방법론 및 단계별 절차

### Phase 1 — 환경 구축 및 Backbone 통합 (Week 1–3)

#### 3.1 목표
- T-GD 사전 학습 모델 환경 구축 및 wdlab-Z790 인프라 배포
- Module #40 클래스 골격 구현 및 기존 LangGraph StateGraph 연결 검증
- Baseline 성능 측정

#### 3.2 환경 구성

**의존성 설치** (wdlab-Z790: Ubuntu 24.04, CUDA 12.x):
```bash
pip install torch==2.3.0+cu121 torchvision
pip install transformers==4.41.0
pip install timm==0.9.16        # ViT backbone
pip install open-clip-torch     # CLIP transfer
pip install einops faiss-gpu
pip install tgd-detector==1.0.0  # Attribution head 포함
```

**모델 가중치 디렉토리 구조**:
```
/opt/truthlens/
├── models/
│   ├── tgd_backbone/
│   │   ├── vit_large_patch16_224.pt   # Shared backbone
│   │   └── clip_vit_l14.pt
│   ├── detection_head/
│   │   └── detection_head_v1.pt
│   └── attribution_head/
│       ├── attribution_head_v1.pt
│       └── model_registry.json        # 500개 모델 DB
└── truthlens/
    └── modules/
        └── module_40_tgd.py
```

#### 3.3 Module #40 기본 구조 구현

**파일**: `services/ai-core/src/detectors/tgd_enhanced_detector.py`

```python
class TGDEnhancedFingerprinter:
    """
    Module #40: T-GD Enhanced Deepfake Fingerprinter
    Phase 1: Backbone 로딩 및 기본 forward pass 검증
    Phase 2: Detection Head 연결
    Phase 3: Attribution Head 연결 + Fusion
    Phase 4: 최적화 및 법적 증거 모듈
    """
    def __init__(self, config: Dict[str, Any]):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.config = config
        self._load_backbone()

    def _load_backbone(self):
        import timm
        self.backbone = timm.create_model(
            'vit_large_patch16_224',
            pretrained=False,
            num_classes=0  # Feature extractor only
        )
        ckpt = torch.load(self.config['backbone_path'], map_location=self.device)
        self.backbone.load_state_dict(ckpt['backbone'])
        self.backbone.eval().to(self.device)

    def extract_features(self, frames: torch.Tensor) -> torch.Tensor:
        with torch.no_grad():
            return self.backbone(frames)  # [B, 1024]
```

#### 3.4 Phase 1 완료 기준 (Gate)

| 마일스톤 | 세부 내용 |
|----------|----------|
| M1-1 | wdlab-Z790에서 T-GD backbone inference 성공 |
| M1-2 | 임의 영상 입력 → [B, 1024] feature 정상 출력 |
| M1-3 | 기존 Module #39 출력 → Module #40 입력 흐름 검증 |
| M1-4 | 기존 AUROC 측정 및 기록 (회귀 기준 확보) |

---

### Phase 2 — Detection Head 통합 및 튜닝 (Week 4–7)

#### 3.5 목표
- T-GD Detection Head를 Module #40에 연결하여 AUROC 95%+ 달성
- BiologicalSignalInjector 및 GANFingerprintDisruptor 대응 내성 검증
- A/B 테스트: 기존 탐지 결과와 T-GD 결과 병렬 비교

#### 3.6 Detection Head 구현

```python
class DetectionHead(nn.Module):
    def __init__(self, feature_dim=1024, hidden_dim=512):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(feature_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, 256),
            nn.GELU(),
            nn.Linear(256, 1)  # Binary logit
        )
        self.calibrator = TemperatureScaling()

    def forward(self, features: torch.Tensor) -> Dict[str, torch.Tensor]:
        logit = self.mlp(features)
        prob = torch.sigmoid(logit)
        calibrated = self.calibrator(prob)
        return {
            'is_synthetic': (calibrated > 0.5).squeeze(),
            'confidence': calibrated.squeeze(),
            'raw_logit': logit.squeeze()
        }
```

#### 3.7 Fine-tuning 전략

**데이터셋 구성**:

| 데이터셋 | 실제(Real) | 생성(Fake) | 특이사항 |
|---------|-----------|-----------|---------|
| FF++ (FaceForensics++) | 1,000 | 4,000 | 4가지 조작 방식 |
| DFDC | 1,200 | 3,600 | 다양한 딥페이크 기법 |
| TruthLens 내부 DB | 800 | 2,400 | 뷰티필터 포함 |
| ADAG Red Team 생성 | 0 | 600 | 적대적 샘플 |
| **합계** | **3,000** | **10,600** | **총 13,600 샘플** |

**학습 설정**:
```python
training_config = {
    'backbone_lr':    1e-5,   # Backbone은 낮은 LR (pretrained 보존)
    'head_lr':        1e-4,   # Detection head는 높은 LR
    'batch_size':     32,
    'epochs':         20,
    'warmup_steps':   500,
    'loss': 'focal',          # 불균형 데이터 대응 (Focal Loss)
    'class_weights': [1.0, 3.0],
    'augmentation': {
        'compression': [60, 95],
        'noise_sigma': [0.0, 0.05],
        'blur_radius': [0.0, 1.5],
    }
}
```

#### 3.8 ADAG Red Team 대응 검증

T-GD Detection Head는 rPPG 신호가 아닌 **공간-주파수 도메인 특징**을 사용하므로, BiologicalSignalInjector의 신호 위조 공격에 직교(orthogonal)한 방어를 제공한다.

| 공격 모듈 | 기존 회피율 | T-GD 적용 후 목표 | 대응 원리 |
|----------|-----------|-----------------|----------|
| BiologicalSignalInjector | ~50% | <15% | 공간 주파수 특징 직교 방어 |
| GANFingerprintDisruptor | ~30% | <10% | Attribution head 별도 추적 |
| TemporalManipulator | ~25% | <12% | 시계열 일관성 검증 강화 |
| TextHumanizer | N/A | 탐지 범위 외 | 텍스트 모달 별도 처리 |

#### 3.9 Phase 2 완료 기준 (Gate)

| 마일스톤 | 세부 내용 |
|----------|----------|
| M2-1 | 검증셋 기준 AUROC 95.0% 이상 |
| M2-2 | ADAG 4종 공격 평균 회피율 15% 미만 |
| M2-3 | 기존 대비 False Positive율 동등 이하 유지 |
| M2-4 | 단일 GPU 기준 0.6s/frame 이하 |

---

### Phase 3 — Attribution Head 통합 (Week 8–12)

#### 3.10 목표
- 500개 생성 모델 커버 Attribution Head 통합 및 98%+ 정확도 달성
- 법적 증거력 점수(LES) 산출 모듈 구현
- Fusion Engine으로 Detection + Attribution 결과 통합 출력

#### 3.11 Attribution Head 구현

```python
class AttributionHead(nn.Module):
    def __init__(self, feature_dim=1024, num_models=500):
        super().__init__()
        # Prototype-based classifier (zero-shot 일반화)
        self.prototypes = nn.Parameter(torch.randn(num_models, feature_dim))
        self.temperature = nn.Parameter(torch.tensor(0.07))

    def forward(self, features: torch.Tensor) -> Dict:
        norm_feat = F.normalize(features, dim=-1)
        norm_proto = F.normalize(self.prototypes, dim=-1)
        sim = (norm_feat @ norm_proto.T) / self.temperature
        probs = F.softmax(sim, dim=-1)

        top5 = torch.topk(probs, k=5, dim=-1)
        return {
            'attributed_model_id': top5.indices[:, 0],
            'confidence': top5.values[:, 0],
            'top5_candidates': {
                'indices': top5.indices,
                'scores': top5.values
            }
        }
```

#### 3.12 Model Registry 설계

```json
{
  "models": [
    {
      "id": 0,
      "name": "StableDiffusion-XL-1.0",
      "family": "Diffusion-UNet",
      "organization": "Stability AI",
      "release_date": "2023-07",
      "known_artifacts": ["spectral_peak_8Hz", "texture_repetition"],
      "legal_category": "Commercial",
      "fingerprint_hash": "a3f9b2c1..."
    },
    // ... 500개 모델
  ]
}
```

#### 3.13 법적 증거력 점수 (LES) 산출

LES(Legal Evidence Score)는 0~100점 스케일로 탐지 결과의 법적 활용 가능성을 정량화한다. 국과수 포렌식 보고서 요건을 참조하여 설계하며, 수사기관 제출 기준 LES >= 75점 권장.

```python
def calculate_legal_evidence_score(detection_result, attribution_result):
    score = 0.0

    # 1. Detection 확신도 (최대 30점)
    det_conf = detection_result['confidence']
    score += min(30.0, det_conf * 35.0)

    # 2. Attribution 확신도 (최대 35점)
    attr_conf = attribution_result['confidence']
    score += min(35.0, attr_conf * 40.0)

    # 3. Top-1 vs Top-2 마진 (최대 20점)
    margin = top1_score - top2_score
    score += min(20.0, margin * 50.0)

    # 4. 다중 검출기 합의 (최대 15점)
    consensus = sum(1 for m in cross_module_results if m['is_synthetic'])
    score += (consensus / total_modules) * 15.0

    return round(score, 2)
```

#### 3.14 Fusion Engine

```python
def fusion_engine(detection: Dict, attribution: Dict, state: TruthLensState) -> Dict:
    """Detection + Attribution + 기존 모듈 결과 통합"""
    legacy_vote = aggregate_legacy_modules(state.module_results)

    weights = {
        'tgd_detection': 0.45,   # T-GD가 주 판정자
        'legacy_modules': 0.35,  # 기존 파이프라인 보조
        'tgd_attribution': 0.20, # Attribution은 보조 증거
    }

    final_decision = weighted_vote(
        tgd=detection['is_synthetic'],
        legacy=legacy_vote,
        weights=weights
    )

    les = calculate_legal_evidence_score(detection, attribution)

    return {
        'verdict': 'SYNTHETIC' if final_decision else 'AUTHENTIC',
        'tgd_detection_confidence': detection['confidence'],
        'attributed_model': attribution['attributed_model'],
        'attributed_model_confidence': attribution['confidence'],
        'legal_evidence_score': les,
        'report_ready': les >= 75.0,
    }
```

#### 3.15 Phase 3 완료 기준 (Gate)

| 마일스톤 | 세부 내용 |
|----------|----------|
| M3-1 | Top-1 Attribution 정확도 98.0% 이상 (Known 500 모델) |
| M3-2 | 법적 증거력 점수 자동 산출 및 리포트 생성 |
| M3-3 | Detection + Attribution 앙상블 AUROC 기존 대비 향상 |
| M3-4 | 국과수 포렌식 리포트 형식 JSON/PDF 출력 |

---

### Phase 4 — 최적화 및 프로덕션 배포 (Week 13–16)

#### 3.16 목표
- 추론 속도 0.5s/frame 이하 달성 (TensorRT FP16 최적화)
- Redis 캐싱 및 Qdrant 벡터 DB 연동으로 실시간 처리 최적화
- MoltBot Telegram 알림 연동 (attribution 결과 포함)
- 컨소시엄 공동 검증 환경 구축

#### 3.17 TensorRT 최적화

```python
import torch_tensorrt

def optimize_for_production(model, input_shape=(1, 3, 224, 224)):
    example_input = torch.randn(input_shape).cuda()
    optimized = torch_tensorrt.compile(
        model,
        inputs=[torch_tensorrt.Input(input_shape)],
        enabled_precisions={torch.float16},
        workspace_size=1 << 30,
    )
    return optimized

# 기대 성능 (wdlab-Z790, RTX 4090 24GB 기준)
# Backbone inference: ~8ms/frame  (FP32: ~18ms)
# Detection head:     ~2ms/frame
# Attribution head:   ~5ms/frame
# Fusion + 후처리:   ~5ms/frame
# 합계 목표:         ~20ms/frame (50fps 실시간)
```

#### 3.18 Qdrant 벡터 DB 연동

```python
class AttributionVectorDB:
    """실시간 attribution을 위한 벡터 유사도 검색"""
    def __init__(self):
        self.client = QdrantClient(host='10.10.10.77', port=6333)
        self._ensure_collection()

    def _ensure_collection(self):
        self.client.recreate_collection(
            collection_name='model_fingerprints',
            vectors_config=VectorParams(size=1024, distance=Distance.COSINE),
        )

    def search_attribution(self, feature: list, top_k=5):
        results = self.client.search(
            collection_name='model_fingerprints',
            query_vector=feature,
            limit=top_k,
            with_payload=True
        )
        return [{'model': r.payload['model_name'], 'score': r.score}
                for r in results]
```

#### 3.19 MoltBot Telegram 알림 통합

```python
def send_detection_alert(result: Dict, media_path: str):
    les = result['legal_evidence_score']
    verdict = result['verdict']

    msg = (
        f'🔍 *TruthLens 탐지 결과*\n'
        f'━━━━━━━━━━━━━━━\n'
        f'판정: *{verdict}*\n'
        f'탐지 신뢰도: {result["tgd_detection_confidence"]:.1%}\n'
        f'\n🏷️ *모델 출처 분석*\n'
        f'추정 모델: `{result["attributed_model"]}`\n'
        f'Attribution 신뢰도: {result["attributed_model_confidence"]:.1%}\n'
        f'\n⚖️ 법적 증거력 점수: *{les:.1f}/100*\n'
        f'보고서 제출 가능: {"✅ 가능" if les >= 75 else "⚠️ 보강 필요"}'
    )
    moltbot.send_message(msg, parse_mode='Markdown')
```

#### 3.20 Phase 4 완료 기준 (Gate)

| 마일스톤 | 세부 내용 |
|----------|----------|
| M4-1 | End-to-end 0.5s/frame 이하 (단일 GPU) |
| M4-2 | 72시간 연속 운영 무중단 달성 |
| M4-3 | 탐지 결과 Telegram 실시간 알림 정상 동작 |
| M4-4 | 남서울대·상명대·UDForm 공동 테스트 완료 |
| M4-5 | API 명세서, 운영 매뉴얼, 정부 과제 보고서 완료 |

---

## 4. 구현 파일 구조

```
services/ai-core/src/
├── detectors/
│   └── tgd_enhanced_detector.py      # Module #40 메인 클래스
├── agents/
│   └── langgraph_orchestrator.py     # StateGraph에 Module #40 노드 추가
├── core/
│   ├── tgd_model_registry.py         # 500개 모델 레지스트리
│   └── legal_evidence_scorer.py      # LES 산출 모듈
├── reporters/
│   └── forensic_report_tgd.py        # T-GD 포렌식 리포트 생성
config/
├── tgd_config.yaml                   # T-GD 설정 파일
└── model_registry.json               # 500개 모델 DB
```

---

## 5. 전체 구현 일정 (16주)

| Week | Phase | 주요 작업 | 담당 | 산출물 |
|------|-------|----------|------|--------|
| W1 | Phase 1 | 인프라 환경 구축, 의존성 설치 | AI/ML팀 | 환경 구성 보고서 |
| W2 | Phase 1 | T-GD Backbone 로딩 및 검증 | AI/ML팀 | Backbone 성능 리포트 |
| W3 | Phase 1 | StateGraph 연결 및 Baseline 측정 | AI/ML팀 | Baseline AUROC 문서 |
| W4–5 | Phase 2 | Detection Head 구현 및 데이터 준비 | AI/ML팀 | 학습 데이터셋 v1 |
| W6 | Phase 2 | Fine-tuning 및 ADAG 대응 검증 | AI/ML팀 | Detection 성능 리포트 |
| W7 | Phase 2 | A/B 테스트 및 Phase Gate 검토 | 팀 전체 | Phase 2 Gate 결과 |
| W8–9 | Phase 3 | Attribution Head 구현 | AI/ML팀 | Attribution 모듈 |
| W10 | Phase 3 | Model Registry 500개 구축 | AI/ML팀 | Registry JSON |
| W11 | Phase 3 | LES 산출 모듈 + Fusion Engine | AI/ML팀 | Fusion 결과 |
| W12 | Phase 3 | 포렌식 리포트 생성 및 Phase Gate | 팀 전체 | Phase 3 Gate 결과 |
| W13 | Phase 4 | TensorRT 최적화 | AI/ML팀 | 최적화 Benchmark |
| W14 | Phase 4 | Qdrant 연동 + MoltBot 통합 | AI/ML팀 | 통합 테스트 결과 |
| W15 | Phase 4 | 컨소시엄 공동 검증 | 전체 | 컨소시엄 검증 보고서 |
| W16 | Phase 4 | 문서화, 최종 검토 및 배포 | 전체 | 최종 배포 패키지 |

---

## 6. 리스크 및 완화 전략

| 리스크 | 확률 | 영향 | 완화 전략 |
|--------|------|------|----------|
| T-GD 가중치 라이선스 이슈 | 중 | 높음 | 오픈소스 대안(CLIP, DINO) 백업 준비 |
| Attribution 500 모델 DB 구축 지연 | 높음 | 중간 | 초기 100개 모델로 축소 출시 후 점진적 확장 |
| GPU 메모리 부족 (24GB 초과) | 중 | 중간 | FP16 + gradient checkpoint로 메모리 절감 |
| 컨소시엄 데이터 공유 이슈 | 중 | 중간 | 연합 학습(Federated Learning) 대안 검토 |
| ADAG 신규 공격 패턴 출현 | 높음 | 높음 | Red Team 주기적 업데이트 및 모델 재학습 파이프라인 |

---

## 7. 기대 효과

### 7.1 기술적 성과 (KPI)

| KPI | 현재 | 목표 (Phase 4 완료) | 측정 방법 |
|-----|------|-------------------|----------|
| Detection AUROC | ~88% | ≥95% | FF++, DFDC 검증셋 |
| Attribution Top-1 Acc. | 미지원 | ≥98% | Known 500 모델 테스트셋 |
| rPPG 우회 차단율 | ~50% | ≥85% | ADAG BiologicalSignalInjector |
| 추론 속도 | ~0.8s | ≤0.5s/frame | wdlab-Z790 단일 GPU |
| 법적 증거력(LES) | N/A | ≥75점 달성률 80%+ | 수사기관 요건 기준 |

### 7.2 사업적 기대 효과

1. **정부 R&D 과제 경쟁력**: 국내 유일 Attribution 기술로 과제 심사 차별화
2. **법적 증거력 제공**: 국과수·수사기관 연계 가능성 — 신규 시장 개척
3. **SaaS 모델 확장**: '딥페이크 탐지'에서 '생성 AI 포렌식 플랫폼'으로 포지셔닝 전환
4. **컨소시엄 강화**: Attribution DB 공동 구축으로 남서울대·상명대·UDForm 협력 심화

### 7.3 TruthLens 플랫폼 전체 강화 효과

| 영역 | Module #40 적용 전 | Module #40 적용 후 |
|------|-------------------|-------------------|
| **탐지 모듈** | 39개 (6개 도메인) | 40개 (7번째 도메인: Attribution) |
| **멀티에이전트** | 15개 프레임워크, 100+ 에이전트 | 기존 프레임워크에 T-GD 노드 추가 |
| **법적 활용** | Binary 판정만 가능 | LES 기반 수사기관 제출 가능한 포렌식 보고서 |
| **ADAG 대응** | 일부 공격 50% 회피 가능 | 다차원 방어로 회피율 15% 이하 억제 |
| **출처 추적** | C2PA/SynthID 메타데이터 의존 | 생성 모델 계보까지 특정 가능 |
| **경쟁 차별화** | 탐지 플랫폼 | **생성 AI 포렌식 플랫폼** (국내 최초) |

### 7.4 최종 포지셔닝

> **TruthLens + T-GD Attribution = 국내 최초 '생성 AI 포렌식' 플랫폼.**
> 단순 탐지를 넘어 **'누가, 어떤 도구로, 어떻게 만들었는가'**를 법적 수준으로 증명하는 기술 — 이것이 시장 차별화의 핵심이다.

---

## 부록 A. 참고 기술 및 외부 리소스

- T-GD: Transfer Learning for Generative Detection — 원본 연구 논문
- LangGraph StateGraph 공식 문서 (LangChain-AI GitHub)
- FaceForensics++: Learning to Detect Manipulated Facial Images (Rossler et al.)
- DFDC: The DeepFake Detection Challenge Dataset (Facebook AI)
- TensorRT Developer Guide — NVIDIA (FP16 최적화)
- Qdrant 벡터 DB 공식 문서 (qdrant.tech)

## 부록 B. 용어 정의

| 용어 | 정의 |
|------|------|
| T-GD | Transfer learning for Generative Detection — 전이 학습 기반 생성물 탐지 기법 |
| AUROC | Area Under the ROC Curve — 탐지 성능 지표 (1.0이 최고) |
| Attribution | 생성물의 원본 모델을 특정하는 기술 (Model Fingerprinting) |
| LES | Legal Evidence Score — 법적 증거력 정량 점수 (0~100) |
| ADAG | Adversarial DeepFake Attack Generation — TruthLens Red Team 프레임워크 |
| LangGraph | LangChain의 StateGraph 기반 멀티 에이전트 파이프라인 프레임워크 |
| Prototype | Attribution Head의 클래스별 대표 특징 벡터 |
| Gate | Phase 완료 조건 — 미달 시 다음 Phase 진입 불가 |

---

> *본 문서 끝*
> *작성: AI/ML Research Division, WDLAB@2023-2026 Co., Ltd.*
