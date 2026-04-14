"""
model_distillation.py - 모델 증류 및 최적화 파이프라인

Rev 3.0 Phase 7: 실시간 파이프라인 + 엣지 배포

모델 경량화 4단계:
1. Teacher → Student 지식 증류 (대형 앙상블 → 경량 단일 모델)
2. ONNX Runtime 변환 (크로스 플랫폼 경량 추론)
3. TensorRT 최적화 (NVIDIA GPU 추론 가속)
4. 양자화 (INT8/FP16) — 모델 크기 4-8x 축소

엣지 디바이스(Jetson, 모바일) 배포용 최적화 파이프라인.
"""

import asyncio
import os
import time
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
from enum import Enum
import numpy as np
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader, TensorDataset
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available — distillation disabled")
    # Provide stubs so class definitions using nn/torch don't fail at import time
    import types
    nn = types.SimpleNamespace(Module=object, Conv2d=object, BatchNorm2d=object,
                               ReLU6=object, Dropout2d=object, AdaptiveAvgPool2d=object,
                               Linear=object, Sequential=lambda *a, **kw: None)
    torch = types.SimpleNamespace(nn=nn, no_grad=lambda: (lambda f: f),
                                  Tensor=object, float32=None)
    F = types.SimpleNamespace()
    DataLoader = object
    TensorDataset = object

try:
    import onnx
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX/ONNXRuntime not available — ONNX export disabled")

try:
    import tensorrt as trt
    TENSORRT_AVAILABLE = True
except ImportError:
    TENSORRT_AVAILABLE = False
    logger.warning("TensorRT not available — TRT optimization disabled")


# ─────────────────────────────────────────────
# 상수
# ─────────────────────────────────────────────
DEFAULT_TEMPERATURE = 4.0
DEFAULT_ALPHA = 0.7          # KD loss vs task loss 비율
DEFAULT_LEARNING_RATE = 1e-3
DEFAULT_EPOCHS = 50
DEFAULT_BATCH_SIZE = 32
OPSET_VERSION = 17


# ─────────────────────────────────────────────
# Enums & 데이터 클래스
# ─────────────────────────────────────────────
class QuantizationType(Enum):
    """양자화 타입"""
    FP32 = "fp32"
    FP16 = "fp16"
    INT8 = "int8"
    DYNAMIC = "dynamic"      # 동적 양자화 (가중치만)
    STATIC = "static"        # 정적 양자화 (가중치 + 활성화)


class OptimizationTarget(Enum):
    """최적화 대상 플랫폼"""
    CPU = "cpu"
    GPU_CUDA = "gpu_cuda"
    GPU_TENSORRT = "gpu_tensorrt"
    EDGE_JETSON = "edge_jetson"
    MOBILE = "mobile"


@dataclass
class DistillationConfig:
    """지식 증류 설정"""
    temperature: float = DEFAULT_TEMPERATURE
    alpha: float = DEFAULT_ALPHA
    learning_rate: float = DEFAULT_LEARNING_RATE
    epochs: int = DEFAULT_EPOCHS
    batch_size: int = DEFAULT_BATCH_SIZE
    # Student 모델 설정
    student_hidden_dim: int = 256
    student_num_layers: int = 4
    student_dropout: float = 0.1
    # 학습 설정
    weight_decay: float = 1e-4
    lr_scheduler: str = "cosine"      # "cosine" | "step" | "none"
    warmup_epochs: int = 5
    early_stop_patience: int = 10
    # 데이터 설정
    num_workers: int = 4
    validation_split: float = 0.1
    # 출력
    output_dir: str = "./distilled_models"
    model_name: str = "truthlens_student"


@dataclass
class DistillationResult:
    """증류 결과"""
    success: bool = False
    student_model_path: str = ""
    teacher_accuracy: float = 0.0
    student_accuracy: float = 0.0
    accuracy_gap: float = 0.0
    compression_ratio: float = 1.0
    teacher_params: int = 0
    student_params: int = 0
    training_epochs: int = 0
    best_val_loss: float = float("inf")
    training_time_seconds: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExportResult:
    """모델 내보내기 결과"""
    success: bool = False
    output_path: str = ""
    format: str = ""               # "onnx" | "tensorrt" | "quantized"
    original_size_mb: float = 0.0
    exported_size_mb: float = 0.0
    compression_ratio: float = 1.0
    latency_ms: float = 0.0       # 벤치마크 추론 레이턴시
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DistillationPipelineResult:
    """전체 파이프라인 결과"""
    success: bool = False
    distillation: Optional[DistillationResult] = None
    onnx_export: Optional[ExportResult] = None
    tensorrt_export: Optional[ExportResult] = None
    quantization: Optional[ExportResult] = None
    total_time_seconds: float = 0.0
    final_model_path: str = ""
    final_model_size_mb: float = 0.0
    stages_completed: List[str] = field(default_factory=list)


# ─────────────────────────────────────────────
# Student 모델 아키텍처
# ─────────────────────────────────────────────
class _StudentModel(nn.Module):
    """경량 Student 모델 — MobileNet 스타일

    Teacher 앙상블의 지식을 증류받는 경량 모델.
    """

    def __init__(
        self,
        input_channels: int = 3,
        num_classes: int = 2,
        hidden_dim: int = 256,
        num_layers: int = 4,
        dropout: float = 0.1,
    ):
        super().__init__()
        layers = []
        in_ch = input_channels
        ch = hidden_dim // (2 ** (num_layers - 1))
        ch = max(ch, 16)

        for i in range(num_layers):
            out_ch = min(hidden_dim, ch * (2 ** i))
            layers.extend([
                nn.Conv2d(in_ch, in_ch, 3, stride=2, padding=1, groups=in_ch, bias=False),
                nn.BatchNorm2d(in_ch),
                nn.ReLU6(inplace=True),
                nn.Conv2d(in_ch, out_ch, 1, bias=False),
                nn.BatchNorm2d(out_ch),
                nn.ReLU6(inplace=True),
            ])
            if dropout > 0 and i >= num_layers - 2:
                layers.append(nn.Dropout2d(dropout))
            in_ch = out_ch

        self.features = nn.Sequential(*layers)
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.classifier = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(in_ch, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)
        x = self.pool(x)
        x = x.view(x.size(0), -1)
        x = self.classifier(x)
        return x


# ─────────────────────────────────────────────
# KnowledgeDistiller
# ─────────────────────────────────────────────
class KnowledgeDistiller:
    """Teacher → Student 지식 증류기

    대형 앙상블(Teacher)의 소프트 타겟을 사용하여
    경량 모델(Student)을 학습시킵니다.

    Loss = alpha * KD_loss + (1 - alpha) * CE_loss
    KD_loss = KL-divergence(student_soft, teacher_soft) * T^2
    """

    def __init__(self, config: DistillationConfig):
        self._config = config
        self._device = "cpu"
        self._teacher: Optional[nn.Module] = None
        self._student: Optional[nn.Module] = None

        if TORCH_AVAILABLE and torch.cuda.is_available():
            self._device = "cuda"

        logger.info(
            f"KnowledgeDistiller initialized: device={self._device}, "
            f"T={config.temperature}, alpha={config.alpha}, epochs={config.epochs}"
        )

    def set_teacher(self, teacher_model: nn.Module):
        """Teacher 모델 설정"""
        self._teacher = teacher_model.to(self._device)
        self._teacher.eval()
        params = sum(p.numel() for p in self._teacher.parameters())
        logger.info(f"Teacher model set: {params:,} parameters")

    def create_student(
        self,
        input_channels: int = 3,
        num_classes: int = 2,
    ) -> nn.Module:
        """Student 모델 생성"""
        self._student = _StudentModel(
            input_channels=input_channels,
            num_classes=num_classes,
            hidden_dim=self._config.student_hidden_dim,
            num_layers=self._config.student_num_layers,
            dropout=self._config.student_dropout,
        ).to(self._device)

        params = sum(p.numel() for p in self._student.parameters())
        logger.info(f"Student model created: {params:,} parameters")
        return self._student

    def set_student(self, student_model: nn.Module):
        """외부에서 생성된 Student 모델 설정"""
        self._student = student_model.to(self._device)
        params = sum(p.numel() for p in self._student.parameters())
        logger.info(f"Student model set: {params:,} parameters")

    def _distillation_loss(
        self,
        student_logits: torch.Tensor,
        teacher_logits: torch.Tensor,
        labels: torch.Tensor,
    ) -> torch.Tensor:
        """증류 손실 함수 계산"""
        T = self._config.temperature
        alpha = self._config.alpha

        # KD Loss: KL-divergence on softened probabilities
        student_soft = F.log_softmax(student_logits / T, dim=1)
        teacher_soft = F.softmax(teacher_logits / T, dim=1)
        kd_loss = F.kl_div(student_soft, teacher_soft, reduction="batchmean") * (T * T)

        # Task Loss: standard cross-entropy
        ce_loss = F.cross_entropy(student_logits, labels)

        total_loss = alpha * kd_loss + (1.0 - alpha) * ce_loss
        return total_loss

    async def distill(
        self,
        train_loader: DataLoader,
        val_loader: Optional[DataLoader] = None,
    ) -> DistillationResult:
        """지식 증류 학습 실행

        Args:
            train_loader: 학습 데이터 로더
            val_loader: 검증 데이터 로더 (선택)

        Returns:
            DistillationResult
        """
        if not TORCH_AVAILABLE:
            logger.error("PyTorch not available, cannot distill")
            return DistillationResult(success=False, details={"error": "PyTorch not available"})

        if self._teacher is None or self._student is None:
            logger.error("Teacher and Student models must be set before distillation")
            return DistillationResult(
                success=False,
                details={"error": "Models not set"},
            )

        t0 = time.time()
        config = self._config
        self._student.train()
        self._teacher.eval()

        optimizer = torch.optim.AdamW(
            self._student.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )

        # LR 스케줄러
        scheduler = self._create_scheduler(optimizer, config, len(train_loader))

        best_val_loss = float("inf")
        patience_counter = 0
        epoch_losses: List[float] = []
        best_student_state = None

        for epoch in range(config.epochs):
            epoch_loss = 0.0
            batch_count = 0

            for batch_data in train_loader:
                if len(batch_data) == 2:
                    inputs, labels = batch_data
                else:
                    inputs = batch_data[0]
                    labels = batch_data[1] if len(batch_data) > 1 else torch.zeros(inputs.size(0), dtype=torch.long)

                inputs = inputs.to(self._device)
                labels = labels.to(self._device)

                # Teacher 추론 (no grad)
                with torch.no_grad():
                    teacher_logits = self._teacher(inputs)

                # Student 추론
                student_logits = self._student(inputs)

                # 증류 손실
                loss = self._distillation_loss(student_logits, teacher_logits, labels)

                optimizer.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self._student.parameters(), max_norm=1.0)
                optimizer.step()

                epoch_loss += loss.item()
                batch_count += 1

            if scheduler:
                scheduler.step()

            avg_loss = epoch_loss / max(batch_count, 1)
            epoch_losses.append(avg_loss)

            # 검증
            val_loss = float("inf")
            if val_loader:
                val_loss = await self._validate(val_loader)

            if (epoch + 1) % 5 == 0 or epoch == 0:
                logger.info(
                    f"Distillation epoch {epoch + 1}/{config.epochs}: "
                    f"train_loss={avg_loss:.4f}, val_loss={val_loss:.4f}"
                )

            # Early stopping
            check_loss = val_loss if val_loader else avg_loss
            if check_loss < best_val_loss:
                best_val_loss = check_loss
                patience_counter = 0
                best_student_state = {k: v.clone() for k, v in self._student.state_dict().items()}
            else:
                patience_counter += 1
                if patience_counter >= config.early_stop_patience:
                    logger.info(f"Early stopping at epoch {epoch + 1}")
                    break

            # asyncio 양보
            await asyncio.sleep(0)

        # Best state 복원
        if best_student_state:
            self._student.load_state_dict(best_student_state)

        # 모델 저장
        output_dir = Path(config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        model_path = str(output_dir / f"{config.model_name}.pth")
        torch.save(self._student.state_dict(), model_path)

        # 파라미터 수 계산
        teacher_params = sum(p.numel() for p in self._teacher.parameters())
        student_params = sum(p.numel() for p in self._student.parameters())
        compression = teacher_params / max(student_params, 1)

        training_time = time.time() - t0

        result = DistillationResult(
            success=True,
            student_model_path=model_path,
            teacher_params=teacher_params,
            student_params=student_params,
            compression_ratio=round(compression, 2),
            training_epochs=len(epoch_losses),
            best_val_loss=round(best_val_loss, 6),
            training_time_seconds=round(training_time, 2),
            details={
                "epoch_losses": [round(l, 6) for l in epoch_losses[-10:]],
                "device": self._device,
                "temperature": config.temperature,
                "alpha": config.alpha,
            },
        )

        logger.info(
            f"Distillation complete: compression={compression:.1f}x, "
            f"epochs={len(epoch_losses)}, time={training_time:.1f}s, "
            f"model={model_path}"
        )
        return result

    async def _validate(self, val_loader: DataLoader) -> float:
        """검증 손실 계산"""
        self._student.eval()
        total_loss = 0.0
        count = 0

        with torch.no_grad():
            for batch_data in val_loader:
                inputs = batch_data[0].to(self._device)
                labels = batch_data[1].to(self._device) if len(batch_data) > 1 else torch.zeros(
                    inputs.size(0), dtype=torch.long, device=self._device
                )

                teacher_logits = self._teacher(inputs)
                student_logits = self._student(inputs)
                loss = self._distillation_loss(student_logits, teacher_logits, labels)
                total_loss += loss.item()
                count += 1

        self._student.train()
        return total_loss / max(count, 1)

    def _create_scheduler(self, optimizer, config: DistillationConfig, steps_per_epoch: int):
        """학습률 스케줄러 생성"""
        if not TORCH_AVAILABLE:
            return None

        if config.lr_scheduler == "cosine":
            return torch.optim.lr_scheduler.CosineAnnealingLR(
                optimizer, T_max=config.epochs,
            )
        elif config.lr_scheduler == "step":
            return torch.optim.lr_scheduler.StepLR(
                optimizer, step_size=max(config.epochs // 3, 1), gamma=0.1,
            )
        return None

    @property
    def student(self) -> Optional[nn.Module]:
        return self._student

    @property
    def teacher(self) -> Optional[nn.Module]:
        return self._teacher


# ─────────────────────────────────────────────
# ONNXExporter
# ─────────────────────────────────────────────
class ONNXExporter:
    """PyTorch 모델 → ONNX 변환기

    크로스 플랫폼(CPU, GPU, 모바일) 추론을 위해
    모델을 ONNX 형식으로 내보냅니다.
    """

    def __init__(self, opset_version: int = OPSET_VERSION):
        self._opset = opset_version
        logger.info(f"ONNXExporter initialized: opset={opset_version}")

    async def export(
        self,
        model: nn.Module,
        output_path: str,
        input_shape: Tuple[int, ...] = (1, 3, 224, 224),
        dynamic_batch: bool = True,
    ) -> ExportResult:
        """모델을 ONNX 형식으로 내보내기

        Args:
            model: PyTorch 모델
            output_path: 출력 ONNX 파일 경로
            input_shape: 입력 텐서 shape
            dynamic_batch: 동적 배치 크기 지원 여부

        Returns:
            ExportResult
        """
        if not TORCH_AVAILABLE:
            return ExportResult(
                success=False,
                details={"error": "PyTorch not available"},
            )

        if not ONNX_AVAILABLE:
            return ExportResult(
                success=False,
                details={"error": "ONNX not available"},
            )

        t0 = time.time()

        try:
            model.eval()
            model_cpu = model.cpu()
            dummy_input = torch.randn(*input_shape)

            # 동적 축 설정
            dynamic_axes = None
            if dynamic_batch:
                dynamic_axes = {
                    "input": {0: "batch_size"},
                    "output": {0: "batch_size"},
                }

            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)

            torch.onnx.export(
                model_cpu,
                dummy_input,
                output_path,
                opset_version=self._opset,
                input_names=["input"],
                output_names=["output"],
                dynamic_axes=dynamic_axes,
                do_constant_folding=True,
            )

            # 검증
            onnx_model = onnx.load(output_path)
            onnx.checker.check_model(onnx_model)

            # 크기 측정
            exported_size = os.path.getsize(output_path) / (1024 * 1024)

            # 원본 크기 추정 (FP32 파라미터)
            param_count = sum(p.numel() for p in model.parameters())
            original_size = param_count * 4 / (1024 * 1024)  # FP32 = 4 bytes

            # 벤치마크
            latency_ms = await self._benchmark_onnx(output_path, input_shape)

            result = ExportResult(
                success=True,
                output_path=output_path,
                format="onnx",
                original_size_mb=round(original_size, 2),
                exported_size_mb=round(exported_size, 2),
                compression_ratio=round(original_size / max(exported_size, 0.01), 2),
                latency_ms=round(latency_ms, 2),
                details={
                    "opset_version": self._opset,
                    "dynamic_batch": dynamic_batch,
                    "input_shape": list(input_shape),
                    "param_count": param_count,
                },
            )

            logger.info(
                f"ONNX export complete: {output_path}, "
                f"size={exported_size:.2f}MB, latency={latency_ms:.1f}ms"
            )
            return result

        except Exception as e:
            logger.error(f"ONNX export failed: {e}")
            return ExportResult(
                success=False,
                output_path=output_path,
                format="onnx",
                details={"error": str(e)},
            )

    async def _benchmark_onnx(self, onnx_path: str, input_shape: Tuple[int, ...], runs: int = 20) -> float:
        """ONNX 모델 추론 레이턴시 벤치마크"""
        try:
            session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
            input_name = session.get_inputs()[0].name
            dummy = np.random.randn(*input_shape).astype(np.float32)

            # 워밍업
            for _ in range(3):
                session.run(None, {input_name: dummy})

            # 벤치마크
            times = []
            for _ in range(runs):
                t0 = time.perf_counter()
                session.run(None, {input_name: dummy})
                times.append((time.perf_counter() - t0) * 1000)

            return float(np.median(times))
        except Exception as e:
            logger.warning(f"ONNX benchmark failed: {e}")
            return 0.0


# ─────────────────────────────────────────────
# TensorRTOptimizer
# ─────────────────────────────────────────────
class TensorRTOptimizer:
    """ONNX → TensorRT 엔진 변환 최적화기

    NVIDIA TensorRT를 사용하여 GPU 추론을 가속합니다.
    FP16/INT8 정밀도 모드를 지원합니다.
    """

    def __init__(self):
        self._trt_logger = None
        if TENSORRT_AVAILABLE:
            self._trt_logger = trt.Logger(trt.Logger.WARNING)
        logger.info(f"TensorRTOptimizer initialized: available={TENSORRT_AVAILABLE}")

    async def optimize(
        self,
        onnx_path: str,
        output_path: str,
        precision: str = "fp16",
        max_batch_size: int = 1,
        workspace_mb: int = 1024,
        input_shape: Tuple[int, ...] = (1, 3, 224, 224),
    ) -> ExportResult:
        """ONNX 모델을 TensorRT 엔진으로 변환

        Args:
            onnx_path: 입력 ONNX 파일 경로
            output_path: 출력 TensorRT 엔진 경로
            precision: 정밀도 ("fp32", "fp16", "int8")
            max_batch_size: 최대 배치 크기
            workspace_mb: GPU 작업 메모리 (MB)
            input_shape: 입력 텐서 shape

        Returns:
            ExportResult
        """
        if not TENSORRT_AVAILABLE:
            logger.warning("TensorRT not available, skipping optimization")
            return ExportResult(
                success=False,
                format="tensorrt",
                details={"error": "TensorRT not available"},
            )

        t0 = time.time()

        try:
            builder = trt.Builder(self._trt_logger)
            network_flags = 1 << int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH)
            network = builder.create_network(network_flags)
            parser = trt.OnnxParser(network, self._trt_logger)

            # ONNX 파싱
            with open(onnx_path, "rb") as f:
                if not parser.parse(f.read()):
                    errors = [str(parser.get_error(i)) for i in range(parser.num_errors)]
                    logger.error(f"ONNX parsing failed: {errors}")
                    return ExportResult(
                        success=False,
                        format="tensorrt",
                        details={"error": "ONNX parse failed", "parse_errors": errors},
                    )

            # 빌더 설정
            config = builder.create_builder_config()
            config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, workspace_mb * (1024 * 1024))

            if precision == "fp16" and builder.platform_has_fast_fp16:
                config.set_flag(trt.BuilderFlag.FP16)
                logger.info("TensorRT FP16 mode enabled")
            elif precision == "int8" and builder.platform_has_fast_int8:
                config.set_flag(trt.BuilderFlag.INT8)
                logger.info("TensorRT INT8 mode enabled")

            # 프로필 설정 (동적 shape)
            profile = builder.create_optimization_profile()
            input_name = network.get_input(0).name
            min_shape = (1,) + input_shape[1:]
            opt_shape = input_shape
            max_shape = (max_batch_size,) + input_shape[1:]
            profile.set_shape(input_name, min_shape, opt_shape, max_shape)
            config.add_optimization_profile(profile)

            # 엔진 빌드
            logger.info("Building TensorRT engine (this may take a few minutes)...")
            serialized_engine = builder.build_serialized_network(network, config)

            if serialized_engine is None:
                return ExportResult(
                    success=False,
                    format="tensorrt",
                    details={"error": "Engine build failed"},
                )

            # 엔진 저장
            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)

            with open(output_path, "wb") as f:
                f.write(serialized_engine)

            onnx_size = os.path.getsize(onnx_path) / (1024 * 1024)
            trt_size = os.path.getsize(output_path) / (1024 * 1024)
            build_time = time.time() - t0

            result = ExportResult(
                success=True,
                output_path=output_path,
                format="tensorrt",
                original_size_mb=round(onnx_size, 2),
                exported_size_mb=round(trt_size, 2),
                compression_ratio=round(onnx_size / max(trt_size, 0.01), 2),
                details={
                    "precision": precision,
                    "max_batch_size": max_batch_size,
                    "workspace_mb": workspace_mb,
                    "build_time_seconds": round(build_time, 2),
                },
            )

            logger.info(
                f"TensorRT engine built: {output_path}, "
                f"size={trt_size:.2f}MB, precision={precision}, "
                f"build_time={build_time:.1f}s"
            )
            return result

        except Exception as e:
            logger.error(f"TensorRT optimization failed: {e}")
            return ExportResult(
                success=False,
                format="tensorrt",
                details={"error": str(e)},
            )


# ─────────────────────────────────────────────
# ModelQuantizer
# ─────────────────────────────────────────────
class ModelQuantizer:
    """모델 양자화기 — INT8/FP16 양자화

    모델 크기를 4-8x 축소하고 추론 속도를 향상시킵니다.

    지원 방식:
    - 동적 양자화 (Dynamic): 가중치만 양자화, 캘리브레이션 불필요
    - 정적 양자화 (Static): 가중치 + 활성화 양자화, 캘리브레이션 데이터 필요
    - FP16 변환: GPU 전용, 간단한 반정밀도 변환
    """

    def __init__(self):
        logger.info("ModelQuantizer initialized")

    async def quantize_dynamic(
        self,
        model: nn.Module,
        output_path: str,
    ) -> ExportResult:
        """동적 양자화 (가중치 INT8, 활성화 FP32)

        캘리브레이션 데이터 불필요. CPU 추론에 최적.

        Args:
            model: PyTorch 모델
            output_path: 저장 경로

        Returns:
            ExportResult
        """
        if not TORCH_AVAILABLE:
            return ExportResult(success=False, details={"error": "PyTorch not available"})

        try:
            t0 = time.time()
            model.eval()
            model_cpu = model.cpu()

            # 원본 크기
            original_params = sum(p.numel() for p in model_cpu.parameters())
            original_size_mb = original_params * 4 / (1024 * 1024)

            # 동적 양자화
            quantized = torch.quantization.quantize_dynamic(
                model_cpu,
                {nn.Linear, nn.Conv2d},
                dtype=torch.qint8,
            )

            # 저장
            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)
            torch.save(quantized.state_dict(), output_path)

            exported_size_mb = os.path.getsize(output_path) / (1024 * 1024)

            result = ExportResult(
                success=True,
                output_path=output_path,
                format="quantized_dynamic_int8",
                original_size_mb=round(original_size_mb, 2),
                exported_size_mb=round(exported_size_mb, 2),
                compression_ratio=round(original_size_mb / max(exported_size_mb, 0.01), 2),
                details={
                    "quantization_type": "dynamic",
                    "dtype": "qint8",
                    "time_seconds": round(time.time() - t0, 2),
                },
            )

            logger.info(
                f"Dynamic quantization complete: {output_path}, "
                f"compression={result.compression_ratio:.1f}x"
            )
            return result

        except Exception as e:
            logger.error(f"Dynamic quantization failed: {e}")
            return ExportResult(success=False, details={"error": str(e)})

    async def quantize_fp16(
        self,
        model: nn.Module,
        output_path: str,
    ) -> ExportResult:
        """FP16 반정밀도 변환

        GPU 추론 시 메모리 절반, 속도 향상.

        Args:
            model: PyTorch 모델
            output_path: 저장 경로

        Returns:
            ExportResult
        """
        if not TORCH_AVAILABLE:
            return ExportResult(success=False, details={"error": "PyTorch not available"})

        try:
            t0 = time.time()
            model.eval()

            original_params = sum(p.numel() for p in model.parameters())
            original_size_mb = original_params * 4 / (1024 * 1024)

            # FP16 변환
            model_fp16 = model.half()

            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)
            torch.save(model_fp16.state_dict(), output_path)

            exported_size_mb = os.path.getsize(output_path) / (1024 * 1024)

            result = ExportResult(
                success=True,
                output_path=output_path,
                format="fp16",
                original_size_mb=round(original_size_mb, 2),
                exported_size_mb=round(exported_size_mb, 2),
                compression_ratio=round(original_size_mb / max(exported_size_mb, 0.01), 2),
                details={
                    "quantization_type": "fp16",
                    "time_seconds": round(time.time() - t0, 2),
                },
            )

            logger.info(
                f"FP16 conversion complete: {output_path}, "
                f"compression={result.compression_ratio:.1f}x"
            )
            return result

        except Exception as e:
            logger.error(f"FP16 conversion failed: {e}")
            return ExportResult(success=False, details={"error": str(e)})

    async def quantize_onnx_int8(
        self,
        onnx_path: str,
        output_path: str,
        calibration_data: Optional[np.ndarray] = None,
    ) -> ExportResult:
        """ONNX 모델 INT8 양자화

        ONNXRuntime의 양자화 도구를 사용합니다.

        Args:
            onnx_path: 입력 ONNX 모델 경로
            output_path: 출력 경로
            calibration_data: 캘리브레이션용 입력 데이터

        Returns:
            ExportResult
        """
        if not ONNX_AVAILABLE:
            return ExportResult(success=False, details={"error": "ONNX not available"})

        try:
            from onnxruntime.quantization import quantize_dynamic as ort_quantize_dynamic
            from onnxruntime.quantization import QuantType
        except ImportError:
            logger.warning("onnxruntime.quantization not available")
            return ExportResult(success=False, details={"error": "onnxruntime.quantization not available"})

        try:
            t0 = time.time()
            original_size = os.path.getsize(onnx_path) / (1024 * 1024)

            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)

            ort_quantize_dynamic(
                onnx_path,
                output_path,
                weight_type=QuantType.QInt8,
            )

            exported_size = os.path.getsize(output_path) / (1024 * 1024)

            result = ExportResult(
                success=True,
                output_path=output_path,
                format="onnx_int8",
                original_size_mb=round(original_size, 2),
                exported_size_mb=round(exported_size, 2),
                compression_ratio=round(original_size / max(exported_size, 0.01), 2),
                details={
                    "quantization_type": "onnx_dynamic_int8",
                    "time_seconds": round(time.time() - t0, 2),
                },
            )

            logger.info(
                f"ONNX INT8 quantization complete: {output_path}, "
                f"compression={result.compression_ratio:.1f}x"
            )
            return result

        except Exception as e:
            logger.error(f"ONNX INT8 quantization failed: {e}")
            return ExportResult(success=False, details={"error": str(e)})


# ─────────────────────────────────────────────
# DistillationPipeline (오케스트레이터)
# ─────────────────────────────────────────────
class DistillationPipeline:
    """증류 + 최적화 전체 파이프라인 오케스트레이터

    4단계 순차 실행:
    1. Knowledge Distillation (Teacher → Student)
    2. ONNX Export
    3. TensorRT Optimization (선택)
    4. Quantization (INT8/FP16)

    각 단계는 독립적으로도 실행 가능하며,
    실패 시 이전 단계 결과를 유지합니다.
    """

    def __init__(self, config: Optional[DistillationConfig] = None):
        self._config = config or DistillationConfig()
        self._distiller = KnowledgeDistiller(self._config)
        self._onnx_exporter = ONNXExporter()
        self._trt_optimizer = TensorRTOptimizer()
        self._quantizer = ModelQuantizer()

        logger.info(f"DistillationPipeline initialized: output_dir={self._config.output_dir}")

    async def run(
        self,
        teacher_model: nn.Module,
        train_loader: DataLoader,
        val_loader: Optional[DataLoader] = None,
        input_shape: Tuple[int, ...] = (1, 3, 224, 224),
        enable_tensorrt: bool = True,
        quantization_type: str = "dynamic",
        target: OptimizationTarget = OptimizationTarget.GPU_CUDA,
    ) -> DistillationPipelineResult:
        """전체 파이프라인 실행

        Args:
            teacher_model: Teacher 모델
            train_loader: 학습 데이터 로더
            val_loader: 검증 데이터 로더
            input_shape: 입력 shape
            enable_tensorrt: TensorRT 최적화 활성화 여부
            quantization_type: 양자화 타입 ("dynamic", "fp16", "int8", "none")
            target: 최적화 대상 플랫폼

        Returns:
            DistillationPipelineResult
        """
        t0 = time.time()
        output_dir = Path(self._config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        stages: List[str] = []

        pipeline_result = DistillationPipelineResult()

        logger.info(
            f"Starting distillation pipeline: target={target.value}, "
            f"tensorrt={enable_tensorrt}, quantization={quantization_type}"
        )

        # Stage 1: Knowledge Distillation
        logger.info("Stage 1/4: Knowledge Distillation")
        self._distiller.set_teacher(teacher_model)
        student = self._distiller.create_student(
            input_channels=input_shape[1],
            num_classes=2,
        )

        distill_result = await self._distiller.distill(train_loader, val_loader)
        pipeline_result.distillation = distill_result

        if not distill_result.success:
            logger.error("Distillation failed, aborting pipeline")
            pipeline_result.total_time_seconds = time.time() - t0
            return pipeline_result

        stages.append("distillation")

        # Stage 2: ONNX Export
        logger.info("Stage 2/4: ONNX Export")
        onnx_path = str(output_dir / f"{self._config.model_name}.onnx")
        onnx_result = await self._onnx_exporter.export(
            student,
            onnx_path,
            input_shape=input_shape,
        )
        pipeline_result.onnx_export = onnx_result

        if onnx_result.success:
            stages.append("onnx_export")
        else:
            logger.warning("ONNX export failed, continuing with PyTorch model")

        # Stage 3: TensorRT (선택)
        if enable_tensorrt and onnx_result.success and TENSORRT_AVAILABLE:
            logger.info("Stage 3/4: TensorRT Optimization")
            trt_path = str(output_dir / f"{self._config.model_name}.trt")
            precision = "fp16" if target in (OptimizationTarget.GPU_CUDA, OptimizationTarget.GPU_TENSORRT) else "fp32"

            trt_result = await self._trt_optimizer.optimize(
                onnx_path,
                trt_path,
                precision=precision,
                input_shape=input_shape,
            )
            pipeline_result.tensorrt_export = trt_result

            if trt_result.success:
                stages.append("tensorrt")
        else:
            logger.info("Stage 3/4: TensorRT skipped")

        # Stage 4: Quantization
        if quantization_type != "none":
            logger.info(f"Stage 4/4: Quantization ({quantization_type})")
            quant_result = await self._run_quantization(
                student, onnx_path if onnx_result.success else None,
                quantization_type, output_dir,
            )
            pipeline_result.quantization = quant_result

            if quant_result and quant_result.success:
                stages.append("quantization")
        else:
            logger.info("Stage 4/4: Quantization skipped")

        # 최종 모델 경로 결정
        final_path = self._determine_final_model(pipeline_result, distill_result.student_model_path)
        pipeline_result.final_model_path = final_path
        pipeline_result.final_model_size_mb = (
            os.path.getsize(final_path) / (1024 * 1024) if os.path.exists(final_path) else 0.0
        )
        pipeline_result.stages_completed = stages
        pipeline_result.success = "distillation" in stages
        pipeline_result.total_time_seconds = round(time.time() - t0, 2)

        logger.info(
            f"Distillation pipeline complete: stages={stages}, "
            f"time={pipeline_result.total_time_seconds}s, "
            f"final_model={final_path}, size={pipeline_result.final_model_size_mb:.2f}MB"
        )

        return pipeline_result

    async def _run_quantization(
        self,
        student: nn.Module,
        onnx_path: Optional[str],
        quant_type: str,
        output_dir: Path,
    ) -> Optional[ExportResult]:
        """양자화 실행"""
        try:
            if quant_type == "dynamic":
                path = str(output_dir / f"{self._config.model_name}_int8_dynamic.pth")
                return await self._quantizer.quantize_dynamic(student, path)
            elif quant_type == "fp16":
                path = str(output_dir / f"{self._config.model_name}_fp16.pth")
                return await self._quantizer.quantize_fp16(student, path)
            elif quant_type == "int8" and onnx_path:
                path = str(output_dir / f"{self._config.model_name}_int8.onnx")
                return await self._quantizer.quantize_onnx_int8(onnx_path, path)
            else:
                logger.warning(f"Unknown quantization type: {quant_type}")
                return None
        except Exception as e:
            logger.error(f"Quantization failed: {e}")
            return ExportResult(success=False, details={"error": str(e)})

    def _determine_final_model(
        self,
        result: DistillationPipelineResult,
        default_path: str,
    ) -> str:
        """최종 사용 모델 경로 결정 (가장 최적화된 모델 우선)"""
        # TensorRT > 양자화 ONNX > ONNX > PyTorch
        if result.tensorrt_export and result.tensorrt_export.success:
            return result.tensorrt_export.output_path
        if result.quantization and result.quantization.success and result.quantization.format.startswith("onnx"):
            return result.quantization.output_path
        if result.onnx_export and result.onnx_export.success:
            return result.onnx_export.output_path
        return default_path


# ─────────────────────────────────────────────
# 팩토리 함수
# ─────────────────────────────────────────────
def create_distillation_config(
    temperature: float = DEFAULT_TEMPERATURE,
    alpha: float = DEFAULT_ALPHA,
    epochs: int = DEFAULT_EPOCHS,
    output_dir: str = "./distilled_models",
    model_name: str = "truthlens_student",
    **kwargs,
) -> DistillationConfig:
    """증류 설정 팩토리 함수"""
    config = DistillationConfig(
        temperature=temperature,
        alpha=alpha,
        epochs=epochs,
        output_dir=output_dir,
        model_name=model_name,
        **kwargs,
    )
    logger.info(f"DistillationConfig created: T={temperature}, alpha={alpha}, epochs={epochs}")
    return config


def create_distillation_pipeline(
    config: Optional[DistillationConfig] = None,
    output_dir: str = "./distilled_models",
    model_name: str = "truthlens_student",
) -> DistillationPipeline:
    """증류 파이프라인 팩토리 함수"""
    if config is None:
        config = DistillationConfig(output_dir=output_dir, model_name=model_name)
    pipeline = DistillationPipeline(config)
    logger.info(f"DistillationPipeline created: output={config.output_dir}")
    return pipeline


def create_onnx_exporter(opset_version: int = OPSET_VERSION) -> ONNXExporter:
    """ONNX 익스포터 팩토리 함수"""
    return ONNXExporter(opset_version=opset_version)


def create_tensorrt_optimizer() -> TensorRTOptimizer:
    """TensorRT 옵티마이저 팩토리 함수"""
    return TensorRTOptimizer()


def create_model_quantizer() -> ModelQuantizer:
    """모델 양자화기 팩토리 함수"""
    return ModelQuantizer()
