"""
tgd_enhanced_detector.py - Module #40: T-GD Enhanced Deepfake Fingerprinter

Transfer Learning for Generative Detection (T-GD)
Dual-Head Architecture: Detection Head + Attribution Head

Phase 1: ViT-L/CLIP Backbone 로딩 및 Feature 추출
Phase 2: Detection Head (AUROC 95%+)
Phase 3: Attribution Head (500개 모델, 98%+ Acc) + Fusion Engine
Phase 4: TensorRT 최적화 + Qdrant 벡터 DB + MoltBot Telegram

설계서: TruthLens_TGD_Implementation_Design.docx (v1.0)
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from loguru import logger

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    torch = None  # type: ignore
    nn = None  # type: ignore
    F = None  # type: ignore
    logger.warning("PyTorch not available — T-GD module disabled")

try:
    import timm
    TIMM_AVAILABLE = True
except ImportError:
    TIMM_AVAILABLE = False
    logger.warning("timm not available — ViT backbone disabled, using fallback")

try:
    from qdrant_client import QdrantClient
    from qdrant_client.models import VectorParams, Distance, PointStruct
    QDRANT_AVAILABLE = True
except ImportError:
    QDRANT_AVAILABLE = False
    logger.info("Qdrant client not available — vector DB search disabled")

try:
    import torch_tensorrt
    TENSORRT_AVAILABLE = True
except ImportError:
    TENSORRT_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False


# ─────────────────────────────────────────────
# 데이터 클래스
# ─────────────────────────────────────────────
@dataclass
class TGDDetectionResult:
    """T-GD Detection Head 결과"""
    is_synthetic: bool = False
    confidence: float = 0.5
    raw_logit: float = 0.0
    detection_time_ms: float = 0.0


@dataclass
class TGDAttributionResult:
    """T-GD Attribution Head 결과"""
    attributed_model: str = "Unknown"
    model_family: str = "Unknown"
    confidence: float = 0.0
    top_k_candidates: List[Dict[str, Any]] = field(default_factory=list)
    generation_artifacts: Dict[str, Any] = field(default_factory=dict)
    legal_evidence_score: float = 0.0


@dataclass
class TGDFusionResult:
    """T-GD + Legacy 모듈 Fusion 결과"""
    verdict: str = "UNCERTAIN"
    tgd_detection_confidence: float = 0.0
    attributed_model: str = "Unknown"
    attributed_model_confidence: float = 0.0
    legal_evidence_score: float = 0.0
    report_ready: bool = False
    fusion_details: Dict[str, Any] = field(default_factory=dict)


# ─────────────────────────────────────────────
# PyTorch Neural Network Components
# (Defined only when torch is available)
# ─────────────────────────────────────────────
TemperatureScaling = None
DetectionHead = None
AttributionHead = None

if TORCH_AVAILABLE:
    class _TemperatureScaling(nn.Module):
        """학습 가능한 온도 스케일링 — Detection Head 확신도 교정"""
        def __init__(self):
            super().__init__()
            self.temperature = nn.Parameter(torch.ones(1) * 1.5)

        def forward(self, logits):
            return torch.sigmoid(logits / self.temperature)

    class _DetectionHead(nn.Module):
        """T-GD Detection Head — AUROC 95%+ 목표"""
        def __init__(self, feature_dim: int = 1024, hidden_dim: int = 512):
            super().__init__()
            self.mlp = nn.Sequential(
                nn.Linear(feature_dim, hidden_dim),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(hidden_dim, 256),
                nn.GELU(),
                nn.Dropout(0.05),
                nn.Linear(256, 1),
            )
            self.calibrator = _TemperatureScaling()

        def forward(self, features):
            logit = self.mlp(features)
            calibrated = self.calibrator(logit)
            return {
                "is_synthetic": (calibrated > 0.5).squeeze(-1),
                "confidence": calibrated.squeeze(-1),
                "raw_logit": logit.squeeze(-1),
            }

    class _AttributionHead(nn.Module):
        """T-GD Attribution Head — 500개 생성 모델 출처 특정"""
        def __init__(self, feature_dim: int = 1024, num_models: int = 500):
            super().__init__()
            self.num_models = num_models
            self.prototypes = nn.Parameter(torch.randn(num_models, feature_dim))
            self.temperature = nn.Parameter(torch.tensor(0.07))

        def forward(self, features):
            norm_feat = F.normalize(features, dim=-1)
            norm_proto = F.normalize(self.prototypes, dim=-1)
            sim = (norm_feat @ norm_proto.T) / self.temperature
            probs = F.softmax(sim, dim=-1)
            top5 = torch.topk(probs, k=min(5, self.num_models), dim=-1)
            return {
                "attributed_model_id": top5.indices[:, 0],
                "confidence": top5.values[:, 0],
                "top5_indices": top5.indices,
                "top5_scores": top5.values,
                "all_probs": probs,
            }

    TemperatureScaling = _TemperatureScaling
    DetectionHead = _DetectionHead
    AttributionHead = _AttributionHead


# ─────────────────────────────────────────────
# Frequency Artifact Analyzer
# ─────────────────────────────────────────────
class FrequencyArtifactAnalyzer:
    """주파수 도메인 생성 아티팩트 분석기

    FFT/DCT 기반 스펙트럼 피크, 텍스처 반복 패턴 등 탐지.
    """

    @staticmethod
    def analyze(frame: np.ndarray) -> Dict[str, Any]:
        artifacts = {}
        try:
            if len(frame.shape) == 3:
                gray = np.mean(frame, axis=2)
            else:
                gray = frame.astype(np.float32)

            # FFT 분석
            f_transform = np.fft.fft2(gray)
            f_shift = np.fft.fftshift(f_transform)
            magnitude = np.abs(f_shift)
            log_magnitude = np.log1p(magnitude)

            # 스펙트럼 피크 탐지
            mean_mag = np.mean(log_magnitude)
            std_mag = np.std(log_magnitude)
            peak_threshold = mean_mag + 3 * std_mag
            peak_count = int(np.sum(log_magnitude > peak_threshold))

            # 고주파 에너지 비율
            h, w = gray.shape
            center_h, center_w = h // 2, w // 2
            mask_size = min(h, w) // 4
            low_freq = log_magnitude[
                center_h - mask_size:center_h + mask_size,
                center_w - mask_size:center_w + mask_size,
            ]
            total_energy = np.sum(log_magnitude)
            low_energy = np.sum(low_freq)
            high_freq_ratio = 1.0 - (low_energy / max(total_energy, 1e-8))

            artifacts = {
                "spectral_peak_count": peak_count,
                "high_freq_ratio": float(high_freq_ratio),
                "mean_magnitude": float(mean_mag),
                "std_magnitude": float(std_mag),
                "anomaly_score": float(min(1.0, peak_count / 100.0 + high_freq_ratio)),
            }
        except Exception as e:
            logger.warning(f"Frequency analysis failed: {e}")
            artifacts = {"error": str(e), "anomaly_score": 0.0}

        return artifacts


# ─────────────────────────────────────────────
# Qdrant Vector DB (Attribution)
# ─────────────────────────────────────────────
class AttributionVectorDB:
    """실시간 attribution을 위한 벡터 유사도 검색

    Qdrant 벡터 DB에 모델 핑거프린트를 저장하고,
    추출된 feature를 쿼리하여 가장 유사한 모델을 검색.
    """

    def __init__(self, host: str = "localhost", port: int = 6333):
        self._available = False
        self._client = None
        self._collection = "model_fingerprints"

        if not QDRANT_AVAILABLE:
            logger.info("Qdrant not available — vector search disabled")
            return

        try:
            self._client = QdrantClient(host=host, port=port, timeout=5)
            self._ensure_collection()
            self._available = True
            logger.info(f"Qdrant connected: {host}:{port}")
        except Exception as e:
            logger.warning(f"Qdrant connection failed: {e} — using fallback cosine search")

    def _ensure_collection(self):
        collections = [c.name for c in self._client.get_collections().collections]
        if self._collection not in collections:
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config=VectorParams(size=1024, distance=Distance.COSINE),
            )
            logger.info(f"Created Qdrant collection: {self._collection}")

    def upsert_fingerprints(self, model_entries: List[Dict[str, Any]]):
        """모델 핑거프린트 벡터 업서트"""
        if not self._available:
            return

        points = []
        for entry in model_entries:
            point = PointStruct(
                id=entry["id"],
                vector=entry["fingerprint_vector"],
                payload={
                    "model_name": entry["name"],
                    "family": entry["family"],
                    "organization": entry.get("organization", "Unknown"),
                },
            )
            points.append(point)

        if points:
            self._client.upsert(collection_name=self._collection, points=points)
            logger.info(f"Upserted {len(points)} fingerprints to Qdrant")

    def search_attribution(self, feature: List[float], top_k: int = 5) -> List[Dict]:
        """벡터 유사도 기반 모델 검색"""
        if not self._available:
            return []

        try:
            results = self._client.search(
                collection_name=self._collection,
                query_vector=feature,
                limit=top_k,
                with_payload=True,
            )
            return [
                {
                    "model": r.payload.get("model_name", "Unknown"),
                    "family": r.payload.get("family", "Unknown"),
                    "score": float(r.score),
                }
                for r in results
            ]
        except Exception as e:
            logger.warning(f"Qdrant search failed: {e}")
            return []

    @property
    def available(self) -> bool:
        return self._available


# ─────────────────────────────────────────────
# MoltBot Telegram Alert
# ─────────────────────────────────────────────
class MoltBotTelegramAlert:
    """탐지 결과 Telegram 실시간 알림

    MoltBot을 통해 Detection + Attribution 결과를 즉시 전송.
    """

    def __init__(self, bot_token: str = "", chat_id: str = ""):
        self._bot_token = bot_token or ""
        self._chat_id = chat_id or ""
        self._enabled = bool(self._bot_token and self._chat_id)
        if self._enabled:
            logger.info("MoltBot Telegram alert enabled")
        else:
            logger.info("MoltBot Telegram alert disabled (no token/chat_id)")

    async def send_detection_alert(self, result: Dict[str, Any], media_path: str = ""):
        """탐지 결과 알림 전송"""
        if not self._enabled:
            logger.debug("Telegram alert skipped (not configured)")
            return

        les = result.get("legal_evidence_score", 0)
        verdict = result.get("verdict", "UNKNOWN")
        det_conf = result.get("tgd_detection_confidence", 0)
        attr_model = result.get("attributed_model", "Unknown")
        attr_conf = result.get("attributed_model_confidence", 0)

        msg = (
            f"*TruthLens Module #40 T-GD 탐지 결과*\n"
            f"━━━━━━━━━━━━━━━\n"
            f"판정: *{verdict}*\n"
            f"탐지 신뢰도: {det_conf:.1%}\n"
            f"\n*모델 출처 분석*\n"
            f"추정 모델: `{attr_model}`\n"
            f"Attribution 신뢰도: {attr_conf:.1%}\n"
            f"\n법적 증거력 점수: *{les:.1f}/100*\n"
            f'보고서 제출 가능: {"가능" if les >= 75 else "보강 필요"}'
        )

        try:
            import httpx
            url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(url, json={
                    "chat_id": self._chat_id,
                    "text": msg,
                    "parse_mode": "Markdown",
                })
            logger.info("Telegram alert sent successfully")
        except Exception as e:
            logger.warning(f"Telegram alert failed: {e}")


# ─────────────────────────────────────────────
# Legal Evidence Score (LES) Calculator
# ─────────────────────────────────────────────
def calculate_legal_evidence_score(
    detection_result: Dict[str, Any],
    attribution_result: Dict[str, Any],
    cross_module_results: Optional[List[Dict[str, Any]]] = None,
) -> float:
    """법적 증거력 점수(LES) 산출 — 0~100점

    국과수 포렌식 보고서 요건 참조.
    수사기관 제출 기준: LES >= 75점 권장.

    Args:
        detection_result: Detection Head 결과
        attribution_result: Attribution Head 결과
        cross_module_results: 기존 39모듈 탐지 결과 리스트

    Returns:
        LES score (0.0 ~ 100.0)
    """
    score = 0.0

    # 1. Detection 확신도 (최대 30점)
    det_conf = detection_result.get("confidence", 0.0)
    score += min(30.0, det_conf * 35.0)

    # 2. Attribution 확신도 (최대 35점)
    attr_conf = attribution_result.get("confidence", 0.0)
    score += min(35.0, attr_conf * 40.0)

    # 3. Top-1 vs Top-2 마진 (최대 20점)
    top_k = attribution_result.get("top_k_candidates", [])
    if len(top_k) >= 2:
        margin = top_k[0].get("score", 0) - top_k[1].get("score", 0)
        score += min(20.0, margin * 50.0)
    elif len(top_k) == 1:
        score += 15.0  # 단일 후보면 마진 기여 제한

    # 4. 다중 검출기 합의 (최대 15점)
    if cross_module_results:
        consensus = sum(
            1 for m in cross_module_results
            if m.get("is_synthetic") or m.get("fake_probability", 0) > 0.5
        )
        total = len(cross_module_results)
        if total > 0:
            score += (consensus / total) * 15.0

    return round(min(100.0, max(0.0, score)), 2)


# ─────────────────────────────────────────────
# Fusion Engine
# ─────────────────────────────────────────────
def fusion_engine(
    detection: Dict[str, Any],
    attribution: Dict[str, Any],
    legacy_module_results: Dict[str, Any],
) -> TGDFusionResult:
    """Detection + Attribution + 기존 모듈 결과 통합

    가중 투표 기반 최종 판정.
    T-GD(45%) + Legacy(35%) + Attribution(20%) 가중치.
    """
    # Legacy modules aggregate
    legacy_scores = legacy_module_results.get("fusion_scores", {})
    legacy_final = legacy_scores.get("final", 0.5)

    weights = {
        "tgd_detection": 0.45,
        "legacy_modules": 0.35,
        "tgd_attribution": 0.20,
    }

    tgd_det_score = detection.get("confidence", 0.5)
    attr_is_synthetic = 1.0 if attribution.get("confidence", 0) > 0.7 else 0.3

    weighted_score = (
        weights["tgd_detection"] * tgd_det_score
        + weights["legacy_modules"] * legacy_final
        + weights["tgd_attribution"] * attr_is_synthetic
    )

    final_decision = weighted_score > 0.5

    les = calculate_legal_evidence_score(
        detection,
        attribution,
        cross_module_results=[
            {"fake_probability": legacy_final},
            {"is_synthetic": detection.get("is_synthetic", False)},
        ],
    )

    verdict = "SYNTHETIC" if final_decision else "AUTHENTIC"

    return TGDFusionResult(
        verdict=verdict,
        tgd_detection_confidence=float(tgd_det_score),
        attributed_model=attribution.get("attributed_model", "Unknown"),
        attributed_model_confidence=float(attribution.get("confidence", 0)),
        legal_evidence_score=les,
        report_ready=les >= 75.0,
        fusion_details={
            "weights": weights,
            "tgd_score": float(tgd_det_score),
            "legacy_score": float(legacy_final),
            "attribution_score": float(attr_is_synthetic),
            "weighted_final": float(weighted_score),
        },
    )


# ─────────────────────────────────────────────
# T-GD Enhanced Fingerprinter (Main Class)
# ─────────────────────────────────────────────
class TGDEnhancedFingerprinter:
    """Module #40: T-GD Enhanced Deepfake Fingerprinter

    Dual-Head Architecture on shared ViT-L/CLIP backbone:
    - Detection Head: 합성 여부 판별 (AUROC 95%+)
    - Attribution Head: 생성 모델 출처 특정 (500개 모델, 98%+)
    - Fusion Engine: 기존 39 모듈 + T-GD 앙상블 통합
    - LES: 법적 증거력 점수 (0~100)
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self._config = config or self._default_config()
        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu") if TORCH_AVAILABLE else "cpu"
        self._backbone = None
        self._detection_head = None
        self._attribution_head = None
        self._model_registry = {}
        self._vector_db = None
        self._telegram = None
        self._optimized_model = None
        self._feature_dim = self._config.get("feature_dim", 1024)

        self._load_components()
        logger.info(
            f"TGDEnhancedFingerprinter initialized: device={self._device}, "
            f"feature_dim={self._feature_dim}"
        )

    @staticmethod
    def _default_config() -> Dict[str, Any]:
        config_path = Path(__file__).resolve().parent.parent / "config" / "tgd_config.yaml"
        if config_path.exists():
            try:
                import yaml
                with open(config_path, "r", encoding="utf-8") as f:
                    return yaml.safe_load(f) or {}
            except Exception:
                pass
        return {
            "feature_dim": 1024,
            "num_models": 500,
            "detection_threshold": 0.5,
            "backbone_type": "vit_large_patch16_224",
            "use_tensorrt": False,
            "qdrant_host": "localhost",
            "qdrant_port": 6333,
            "telegram_bot_token": "",
            "telegram_chat_id": "",
        }

    def _load_components(self):
        """모든 T-GD 컴포넌트 로딩"""
        self._load_backbone()
        self._load_detection_head()
        self._load_attribution_head()
        self._load_model_registry()
        self._init_vector_db()
        self._init_telegram()

        if self._config.get("use_tensorrt", False):
            self._optimize_tensorrt()

    def _load_backbone(self):
        """ViT-L/CLIP Backbone 로딩"""
        if not TORCH_AVAILABLE:
            logger.warning("PyTorch not available — backbone disabled")
            return

        backbone_path = self._config.get("backbone_path", "")

        if TIMM_AVAILABLE:
            try:
                self._backbone = timm.create_model(
                    self._config.get("backbone_type", "vit_large_patch16_224"),
                    pretrained=False,
                    num_classes=0,  # Feature extractor only
                )

                # 사전 학습 가중치 로드 시도
                if backbone_path and Path(backbone_path).exists():
                    ckpt = torch.load(backbone_path, map_location=self._device)
                    state_dict = ckpt.get("backbone", ckpt)
                    self._backbone.load_state_dict(state_dict, strict=False)
                    logger.info(f"Backbone weights loaded from {backbone_path}")
                else:
                    # timm pretrained 사용
                    self._backbone = timm.create_model(
                        self._config.get("backbone_type", "vit_large_patch16_224"),
                        pretrained=True,
                        num_classes=0,
                    )
                    logger.info("Backbone initialized with timm pretrained weights")

                # Feature dimension 확인
                with torch.no_grad():
                    dummy = torch.randn(1, 3, 224, 224)
                    feat = self._backbone(dummy)
                    self._feature_dim = feat.shape[-1]
                    logger.info(f"Backbone feature dimension: {self._feature_dim}")

                self._backbone.eval().to(self._device)
                params = sum(p.numel() for p in self._backbone.parameters())
                logger.info(f"ViT backbone loaded: {params:,} parameters on {self._device}")
                return
            except Exception as e:
                logger.warning(f"timm backbone loading failed: {e}, using fallback CNN")

        # Fallback: Lightweight CNN backbone
        self._backbone = self._create_fallback_backbone()
        self._backbone.eval().to(self._device)
        with torch.no_grad():
            dummy = torch.randn(1, 3, 224, 224).to(self._device)
            feat = self._backbone(dummy)
            self._feature_dim = feat.shape[-1]
        logger.info(f"Fallback CNN backbone loaded: feature_dim={self._feature_dim}")

    def _create_fallback_backbone(self):
        """timm 미사용 시 fallback CNN backbone"""

        class _FallbackBackbone(nn.Module):
            def __init__(self, feature_dim=1024):
                super().__init__()
                self.features = nn.Sequential(
                    nn.Conv2d(3, 64, 7, stride=2, padding=3),
                    nn.BatchNorm2d(64),
                    nn.ReLU(inplace=True),
                    nn.MaxPool2d(3, stride=2, padding=1),
                    nn.Conv2d(64, 128, 3, stride=2, padding=1),
                    nn.BatchNorm2d(128),
                    nn.ReLU(inplace=True),
                    nn.Conv2d(128, 256, 3, stride=2, padding=1),
                    nn.BatchNorm2d(256),
                    nn.ReLU(inplace=True),
                    nn.Conv2d(256, 512, 3, stride=2, padding=1),
                    nn.BatchNorm2d(512),
                    nn.ReLU(inplace=True),
                    nn.AdaptiveAvgPool2d(1),
                )
                self.fc = nn.Linear(512, feature_dim)

            def forward(self, x):
                x = self.features(x)
                x = x.view(x.size(0), -1)
                return self.fc(x)

        return _FallbackBackbone(self._feature_dim)

    def _load_detection_head(self):
        """Detection Head 로딩"""
        if not TORCH_AVAILABLE:
            return

        self._detection_head = DetectionHead(
            feature_dim=self._feature_dim,
            hidden_dim=self._config.get("detection_hidden_dim", 512),
        ).to(self._device)

        # 사전 학습 가중치 로드
        det_path = self._config.get("detection_head_path", "")
        if det_path and Path(det_path).exists():
            try:
                ckpt = torch.load(det_path, map_location=self._device)
                self._detection_head.load_state_dict(ckpt, strict=False)
                logger.info(f"Detection head weights loaded from {det_path}")
            except Exception as e:
                logger.warning(f"Detection head weight loading failed: {e}")

        self._detection_head.eval()
        logger.info("Detection head initialized")

    def _load_attribution_head(self):
        """Attribution Head 로딩"""
        if not TORCH_AVAILABLE:
            return

        num_models = self._config.get("num_models", 500)
        self._attribution_head = AttributionHead(
            feature_dim=self._feature_dim,
            num_models=num_models,
        ).to(self._device)

        # 사전 학습 가중치 로드
        attr_path = self._config.get("attribution_head_path", "")
        if attr_path and Path(attr_path).exists():
            try:
                ckpt = torch.load(attr_path, map_location=self._device)
                self._attribution_head.load_state_dict(ckpt, strict=False)
                logger.info(f"Attribution head weights loaded from {attr_path}")
            except Exception as e:
                logger.warning(f"Attribution head weight loading failed: {e}")

        self._attribution_head.eval()
        logger.info(f"Attribution head initialized ({num_models} models)")

    def _load_model_registry(self):
        """500개 모델 레지스트리 로딩"""
        registry_path = self._config.get("model_registry_path", "")
        if not registry_path:
            registry_path = str(
                Path(__file__).resolve().parent.parent / "config" / "model_registry.json"
            )

        try:
            if Path(registry_path).exists():
                with open(registry_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._model_registry = {
                    m["id"]: m for m in data.get("models", [])
                }
                logger.info(f"Model registry loaded: {len(self._model_registry)} models")
            else:
                logger.warning(f"Model registry not found: {registry_path}")
        except Exception as e:
            logger.warning(f"Model registry loading failed: {e}")

    def _init_vector_db(self):
        """Qdrant 벡터 DB 초기화"""
        self._vector_db = AttributionVectorDB(
            host=self._config.get("qdrant_host", "localhost"),
            port=self._config.get("qdrant_port", 6333),
        )

    def _init_telegram(self):
        """MoltBot Telegram 알림 초기화"""
        self._telegram = MoltBotTelegramAlert(
            bot_token=self._config.get("telegram_bot_token", ""),
            chat_id=self._config.get("telegram_chat_id", ""),
        )

    def _optimize_tensorrt(self):
        """TensorRT FP16 최적화"""
        if not TENSORRT_AVAILABLE or not self._backbone:
            logger.info("TensorRT optimization skipped")
            return

        try:
            example_input = torch.randn(1, 3, 224, 224).to(self._device)
            self._optimized_model = torch_tensorrt.compile(
                self._backbone,
                inputs=[torch_tensorrt.Input((1, 3, 224, 224))],
                enabled_precisions={torch.float16},
                workspace_size=1 << 30,
            )
            logger.info("TensorRT FP16 optimization complete")
        except Exception as e:
            logger.warning(f"TensorRT optimization failed: {e}")
            self._optimized_model = None

    # ─────────────────────────────────────────
    # 추론 메서드
    # ─────────────────────────────────────────
    def _preprocess_frame(self, frame: np.ndarray) -> Optional[Any]:
        """프레임 전처리 → [1, 3, 224, 224] 텐서"""
        try:
            if frame is None or frame.size == 0:
                return None

            if CV2_AVAILABLE:
                resized = cv2.resize(frame, (224, 224))
            else:
                # 간단한 리사이즈
                h, w = frame.shape[:2]
                scale_h, scale_w = 224 / h, 224 / w
                indices_h = (np.arange(224) / scale_h).astype(int)
                indices_w = (np.arange(224) / scale_w).astype(int)
                resized = frame[np.ix_(indices_h, indices_w)]

            # BGR → RGB, Normalize
            if len(resized.shape) == 3 and resized.shape[2] == 3:
                img = resized[:, :, ::-1].copy()  # BGR to RGB
            else:
                img = resized

            tensor = torch.from_numpy(img).float().permute(2, 0, 1) / 255.0

            # ImageNet normalization
            mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
            std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
            tensor = (tensor - mean) / std

            return tensor.unsqueeze(0)
        except Exception as e:
            logger.warning(f"Frame preprocessing failed: {e}")
            return None

    def extract_features(self, frames):
        """Backbone feature 추출 — [B, feature_dim]"""
        backbone = self._optimized_model or self._backbone
        if backbone is None:
            return torch.zeros(frames.size(0), self._feature_dim)

        with torch.no_grad():
            features = backbone(frames.to(self._device))
        return features

    def detect(self, features) -> TGDDetectionResult:
        """Detection Head로 합성 여부 판별"""
        if self._detection_head is None:
            return TGDDetectionResult()

        t0 = time.time()
        with torch.no_grad():
            result = self._detection_head(features.to(self._device))

        dt = (time.time() - t0) * 1000

        is_synthetic = bool(result["is_synthetic"].cpu().item()) if result["is_synthetic"].dim() == 0 else bool(result["is_synthetic"][0].cpu().item())
        confidence = float(result["confidence"].cpu().item()) if result["confidence"].dim() == 0 else float(result["confidence"][0].cpu().item())
        raw_logit = float(result["raw_logit"].cpu().item()) if result["raw_logit"].dim() == 0 else float(result["raw_logit"][0].cpu().item())

        return TGDDetectionResult(
            is_synthetic=is_synthetic,
            confidence=confidence,
            raw_logit=raw_logit,
            detection_time_ms=dt,
        )

    def attribute(self, features) -> TGDAttributionResult:
        """Attribution Head로 생성 모델 출처 특정"""
        if self._attribution_head is None:
            return TGDAttributionResult()

        with torch.no_grad():
            result = self._attribution_head(features.to(self._device))

        model_id = int(result["attributed_model_id"][0].cpu().item())
        confidence = float(result["confidence"][0].cpu().item())

        # Top-5 후보 구성
        top_k_candidates = []
        indices = result["top5_indices"][0].cpu().tolist()
        scores = result["top5_scores"][0].cpu().tolist()

        for idx, score in zip(indices, scores):
            model_info = self._model_registry.get(idx, {})
            top_k_candidates.append({
                "id": idx,
                "name": model_info.get("name", f"Model_{idx}"),
                "family": model_info.get("family", "Unknown"),
                "score": float(score),
            })

        # 벡터 DB 보조 검색
        if self._vector_db and self._vector_db.available:
            feat_list = features[0].cpu().tolist()
            db_results = self._vector_db.search_attribution(feat_list, top_k=5)
            if db_results:
                top_k_candidates = self._merge_attribution_results(
                    top_k_candidates, db_results
                )

        # 주 모델 정보
        primary_model = self._model_registry.get(model_id, {})

        return TGDAttributionResult(
            attributed_model=primary_model.get("name", f"Model_{model_id}"),
            model_family=primary_model.get("family", "Unknown"),
            confidence=confidence,
            top_k_candidates=top_k_candidates,
            generation_artifacts=primary_model.get("known_artifacts", {}),
            legal_evidence_score=0.0,  # LES는 fusion 단계에서 계산
        )

    @staticmethod
    def _merge_attribution_results(
        head_results: List[Dict], db_results: List[Dict]
    ) -> List[Dict]:
        """Attribution Head + Vector DB 결과 병합"""
        merged = {}
        for r in head_results:
            key = r.get("name", r.get("id", ""))
            merged[key] = {
                "name": r.get("name", ""),
                "family": r.get("family", "Unknown"),
                "score": r.get("score", 0) * 0.7,  # Head 70% 가중
                "id": r.get("id", -1),
            }

        for r in db_results:
            key = r.get("model", "")
            if key in merged:
                merged[key]["score"] += r.get("score", 0) * 0.3
            else:
                merged[key] = {
                    "name": key,
                    "family": r.get("family", "Unknown"),
                    "score": r.get("score", 0) * 0.3,
                    "id": -1,
                }

        sorted_results = sorted(merged.values(), key=lambda x: x["score"], reverse=True)
        return sorted_results[:5]

    async def analyze(
        self,
        frames: List[np.ndarray],
        legacy_results: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """전체 T-GD 분석 파이프라인

        Args:
            frames: 입력 프레임 리스트 (BGR numpy arrays)
            legacy_results: 기존 Module #01~#39 분석 결과

        Returns:
            T-GD 분석 결과 딕셔너리
        """
        t0 = time.time()
        legacy_results = legacy_results or {}

        if not TORCH_AVAILABLE or self._backbone is None:
            logger.warning("T-GD backbone not available, returning default result")
            return self._empty_result()

        try:
            # 1. 프레임 전처리 및 배치 구성
            tensors = []
            for frame in frames[:16]:  # 최대 16프레임 배치
                tensor = self._preprocess_frame(frame)
                if tensor is not None:
                    tensors.append(tensor)

            if not tensors:
                return self._empty_result()

            batch = torch.cat(tensors, dim=0)

            # 2. Backbone Feature 추출
            features = self.extract_features(batch)  # [B, feature_dim]

            # 3. 프레임 평균 feature (대표 벡터)
            avg_features = features.mean(dim=0, keepdim=True)  # [1, feature_dim]

            # 4. Detection Head
            detection = self.detect(avg_features)

            # 5. Attribution Head
            attribution = self.attribute(avg_features)

            # 6. Frequency Artifact Analysis
            freq_artifacts = FrequencyArtifactAnalyzer.analyze(frames[0])

            # 7. Fusion Engine
            detection_dict = {
                "is_synthetic": detection.is_synthetic,
                "confidence": detection.confidence,
                "raw_logit": detection.raw_logit,
            }
            attribution_dict = {
                "attributed_model": attribution.attributed_model,
                "model_family": attribution.model_family,
                "confidence": attribution.confidence,
                "top_k_candidates": attribution.top_k_candidates,
            }

            fusion = fusion_engine(detection_dict, attribution_dict, legacy_results)

            # 8. LES 계산 (cross-module results 포함)
            cross_results = []
            for key in ["visual_result", "audio_result", "biological_result"]:
                r = legacy_results.get(key, {})
                if r and not r.get("skipped"):
                    cross_results.append(r)
            cross_results.append({"is_synthetic": detection.is_synthetic})

            les = calculate_legal_evidence_score(
                detection_dict, attribution_dict, cross_results
            )
            fusion.legal_evidence_score = les
            fusion.report_ready = les >= 75.0

            total_time = (time.time() - t0) * 1000

            result = {
                "module": "Module_40_TGD",
                "detection": {
                    "is_synthetic": detection.is_synthetic,
                    "confidence": detection.confidence,
                    "raw_logit": detection.raw_logit,
                    "detection_time_ms": detection.detection_time_ms,
                },
                "attribution": {
                    "attributed_model": attribution.attributed_model,
                    "model_family": attribution.model_family,
                    "confidence": attribution.confidence,
                    "top_k_candidates": attribution.top_k_candidates,
                    "generation_artifacts": attribution.generation_artifacts,
                },
                "frequency_artifacts": freq_artifacts,
                "fusion": {
                    "verdict": fusion.verdict,
                    "tgd_detection_confidence": fusion.tgd_detection_confidence,
                    "attributed_model": fusion.attributed_model,
                    "attributed_model_confidence": fusion.attributed_model_confidence,
                    "legal_evidence_score": fusion.legal_evidence_score,
                    "report_ready": fusion.report_ready,
                    "details": fusion.fusion_details,
                },
                "legal_evidence_score": les,
                "total_time_ms": total_time,
                "adversarial_flags": self._check_adversarial_flags(
                    detection, attribution, freq_artifacts
                ),
            }

            # 9. Telegram 알림 (비동기)
            if fusion.verdict == "SYNTHETIC" and self._telegram:
                asyncio.create_task(
                    self._telegram.send_detection_alert(result.get("fusion", {}))
                )

            logger.info(
                f"T-GD analysis complete: verdict={fusion.verdict}, "
                f"LES={les:.1f}, time={total_time:.0f}ms"
            )

            return result

        except Exception as e:
            logger.error(f"T-GD analysis failed: {e}")
            return self._empty_result(error=str(e))

    def _check_adversarial_flags(
        self,
        detection: TGDDetectionResult,
        attribution: TGDAttributionResult,
        freq_artifacts: Dict[str, Any],
    ) -> List[str]:
        """ADAG Red Team 탐지 마커 확인"""
        flags = []

        # Detection-Attribution 불일치
        if detection.is_synthetic and attribution.confidence < 0.3:
            flags.append("DETECTION_ATTRIBUTION_MISMATCH")

        # 비정상 주파수 아티팩트
        if freq_artifacts.get("anomaly_score", 0) > 0.8:
            flags.append("HIGH_FREQUENCY_ANOMALY")

        # 낮은 Detection 확신도 + 높은 주파수 이상
        if 0.4 < detection.confidence < 0.6 and freq_artifacts.get("anomaly_score", 0) > 0.5:
            flags.append("AMBIGUOUS_DETECTION_WITH_ARTIFACTS")

        return flags

    def _empty_result(self, error: str = "") -> Dict[str, Any]:
        """빈 결과 반환 (fallback)"""
        return {
            "module": "Module_40_TGD",
            "detection": {
                "is_synthetic": False,
                "confidence": 0.5,
                "raw_logit": 0.0,
                "detection_time_ms": 0.0,
            },
            "attribution": {
                "attributed_model": "Unknown",
                "model_family": "Unknown",
                "confidence": 0.0,
                "top_k_candidates": [],
                "generation_artifacts": {},
            },
            "frequency_artifacts": {},
            "fusion": {
                "verdict": "UNCERTAIN",
                "tgd_detection_confidence": 0.5,
                "attributed_model": "Unknown",
                "attributed_model_confidence": 0.0,
                "legal_evidence_score": 0.0,
                "report_ready": False,
                "details": {},
            },
            "legal_evidence_score": 0.0,
            "total_time_ms": 0.0,
            "adversarial_flags": [],
            "error": error,
        }

    def get_status(self) -> Dict[str, Any]:
        """모듈 상태 조회"""
        return {
            "module": "Module_40_TGD",
            "device": str(self._device),
            "backbone_loaded": self._backbone is not None,
            "detection_head_loaded": self._detection_head is not None,
            "attribution_head_loaded": self._attribution_head is not None,
            "model_registry_size": len(self._model_registry),
            "vector_db_available": self._vector_db.available if self._vector_db else False,
            "tensorrt_optimized": self._optimized_model is not None,
            "telegram_enabled": self._telegram._enabled if self._telegram else False,
            "feature_dim": self._feature_dim,
        }


# ─────────────────────────────────────────────
# 싱글톤 접근자
# ─────────────────────────────────────────────
_tgd_instance: Optional[TGDEnhancedFingerprinter] = None


def get_tgd_fingerprinter(config: Optional[Dict[str, Any]] = None) -> TGDEnhancedFingerprinter:
    """TGDEnhancedFingerprinter 싱글톤"""
    global _tgd_instance
    if _tgd_instance is None:
        _tgd_instance = TGDEnhancedFingerprinter(config)
    return _tgd_instance


def reset_tgd_fingerprinter():
    """테스트용 싱글톤 리셋"""
    global _tgd_instance
    _tgd_instance = None
