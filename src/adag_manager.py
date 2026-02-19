"""
TruthLens ADAG Manager - Pipeline Orchestrator
===============================================

ADAG(Anti-Detection Adversarial Generator) 전체 파이프라인을 관리하고
TruthLens Detection System과의 Red Team-Blue Team 피드백 루프를 구현합니다.

핵심 기능:
1. 4개 ADAG 모듈 오케스트레이션
2. DER(Detection Evasion Rate) / QDI(Quality Degradation Index) 평가
3. TruthLens 탐지 시스템과의 통합
4. 적대적 테스트 리포트 생성

Author: TruthLens ADAG Team
Version: 1.0.0
Date: 2026-01-28
"""

import os
import sys
import json
import time
import numpy as np
import cv2
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
from loguru import logger
from datetime import datetime

# ADAG 모듈 경로 설정
ADAG_DIR = Path(__file__).parent.parent / "ADAG"
SRC_DIR = Path(__file__).parent

if str(ADAG_DIR) not in sys.path:
    sys.path.insert(0, str(ADAG_DIR))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class ADAGModuleType(Enum):
    """ADAG 모듈 타입"""
    BIOLOGICAL_SIGNAL = "biological_signal"
    GAN_FINGERPRINT = "gan_fingerprint"
    TEMPORAL_CONSISTENCY = "temporal_consistency"
    TEXT_HUMANIZER = "text_humanizer"


class MediaType(Enum):
    """미디어 타입"""
    IMAGE = "image"
    VIDEO = "video"
    TEXT = "text"


@dataclass
class ADAGConfig:
    """ADAG 파이프라인 설정"""
    # 모듈 활성화
    enable_biological: bool = True
    enable_gan_fingerprint: bool = True
    enable_temporal: bool = True
    enable_text_humanizer: bool = True

    # 전역 강도
    global_intensity: float = 0.3

    # BiologicalSignalInjector 파라미터
    heart_rate_bpm: float = 72.0
    skin_tone_amplitude: float = 0.005
    blink_frequency: float = 17.0

    # GANFingerprintDisruptor 파라미터
    gan_disruption_intensity: float = 0.3
    gan_method: str = "combined"  # fft, camera, jpeg, combined

    # TemporalConsistencyManipulator 파라미터
    temporal_intensity: float = 0.5
    temporal_strategy: str = "combined"

    # TextHumanizer 파라미터
    text_intensity: float = 0.03
    text_language: str = "ko"
    text_strategy: str = "combined"

    # 출력
    output_dir: str = ""


@dataclass
class ADAGResult:
    """ADAG 처리 결과"""
    module: str
    media_type: str
    input_path: str
    output_path: str
    processing_time: float
    quality_metrics: Dict[str, float]
    evaluation: Dict[str, Any]
    success: bool
    error: Optional[str] = None


@dataclass
class DERReport:
    """Detection Evasion Rate 리포트"""
    timestamp: str
    modules_tested: List[str]
    results: List[Dict[str, Any]]
    overall_der: float
    overall_qdi: float
    recommendations: List[str]


class ADAGManager:
    """
    ADAG 파이프라인 관리자

    모든 ADAG 모듈을 오케스트레이션하고 TruthLens와의
    Red Team-Blue Team 피드백 루프를 관리합니다.
    """

    def __init__(self, config: ADAGConfig = None):
        self.config = config or ADAGConfig()
        self._modules = {}
        self._initialized = False
        self._init_modules()

    def _init_modules(self):
        """ADAG 모듈 초기화"""
        try:
            if self.config.enable_biological:
                from adag_biological_signal_injector import (
                    BiologicalSignalInjector,
                    BiologicalConfig,
                    ADAGEvaluator
                )
                bio_config = BiologicalConfig(
                    heart_rate_bpm=self.config.heart_rate_bpm,
                    skin_tone_amplitude=self.config.skin_tone_amplitude,
                    blink_frequency=self.config.blink_frequency,
                )
                self._modules[ADAGModuleType.BIOLOGICAL_SIGNAL] = {
                    "injector": BiologicalSignalInjector(bio_config),
                    "evaluator": ADAGEvaluator(),
                    "config": bio_config,
                    "status": "ready",
                    "target_agent": "rPPG Agent",
                }
                logger.info("BiologicalSignalInjector initialized")
        except Exception as e:
            logger.warning(f"BiologicalSignalInjector init failed: {e}")
            self._modules[ADAGModuleType.BIOLOGICAL_SIGNAL] = {
                "status": "error", "error": str(e)
            }

        try:
            if self.config.enable_gan_fingerprint:
                from adag_gan_fingerprint_disruptor import (
                    GANFingerprintDisruptor,
                    DisruptorConfig,
                    DisruptionMethod,
                    DisruptorEvaluator
                )
                method_map = {
                    "fft": DisruptionMethod.FFT_MASKING,
                    "camera": DisruptionMethod.CAMERA_ISP,
                    "jpeg": DisruptionMethod.JPEG_NATURALIZATION,
                    "combined": DisruptionMethod.COMBINED,
                }
                gan_config = DisruptorConfig(
                    intensity=self.config.gan_disruption_intensity,
                    method=method_map.get(self.config.gan_method, DisruptionMethod.COMBINED),
                )
                self._modules[ADAGModuleType.GAN_FINGERPRINT] = {
                    "disruptor": GANFingerprintDisruptor(gan_config),
                    "evaluator": DisruptorEvaluator(),
                    "config": gan_config,
                    "status": "ready",
                    "target_agent": "Visual Forensics Agent",
                }
                logger.info("GANFingerprintDisruptor initialized")
        except Exception as e:
            logger.warning(f"GANFingerprintDisruptor init failed: {e}")
            self._modules[ADAGModuleType.GAN_FINGERPRINT] = {
                "status": "error", "error": str(e)
            }

        try:
            if self.config.enable_temporal:
                from adag_temporal_manipulator import (
                    TemporalConsistencyManipulator,
                    TemporalConfig,
                    ManipulationStrategy,
                    TemporalEvaluator
                )
                strategy_map = {
                    "micro_motion": ManipulationStrategy.MICRO_MOTION,
                    "motion_blur": ManipulationStrategy.MOTION_BLUR,
                    "lighting_sync": ManipulationStrategy.LIGHTING_SYNC,
                    "edge_coherence": ManipulationStrategy.EDGE_COHERENCE,
                    "combined": ManipulationStrategy.COMBINED,
                }
                temp_config = TemporalConfig(
                    intensity=self.config.temporal_intensity,
                    strategy=strategy_map.get(
                        self.config.temporal_strategy, ManipulationStrategy.COMBINED),
                )
                self._modules[ADAGModuleType.TEMPORAL_CONSISTENCY] = {
                    "manipulator": TemporalConsistencyManipulator(temp_config),
                    "evaluator": TemporalEvaluator(),
                    "config": temp_config,
                    "status": "ready",
                    "target_agent": "Temporal Agent",
                }
                logger.info("TemporalConsistencyManipulator initialized")
        except Exception as e:
            logger.warning(f"TemporalConsistencyManipulator init failed: {e}")
            self._modules[ADAGModuleType.TEMPORAL_CONSISTENCY] = {
                "status": "error", "error": str(e)
            }

        try:
            if self.config.enable_text_humanizer:
                from adag_text_humanizer import (
                    TextHumanizer,
                    TextHumanizerConfig,
                    HumanizationStrategy,
                    TextHumanizerEvaluator
                )
                strategy_map = {
                    "statistical": HumanizationStrategy.STATISTICAL_NOISE,
                    "typo": HumanizationStrategy.TYPO_INJECTION,
                    "style": HumanizationStrategy.STYLE_VARIATION,
                    "combined": HumanizationStrategy.COMBINED,
                }
                text_config = TextHumanizerConfig(
                    intensity=self.config.text_intensity,
                    language=self.config.text_language,
                    strategy=strategy_map.get(
                        self.config.text_strategy, HumanizationStrategy.COMBINED),
                )
                self._modules[ADAGModuleType.TEXT_HUMANIZER] = {
                    "humanizer": TextHumanizer(text_config),
                    "evaluator": TextHumanizerEvaluator(),
                    "config": text_config,
                    "status": "ready",
                    "target_agent": "Document Agent",
                }
                logger.info("TextHumanizer initialized")
        except Exception as e:
            logger.warning(f"TextHumanizer init failed: {e}")
            self._modules[ADAGModuleType.TEXT_HUMANIZER] = {
                "status": "error", "error": str(e)
            }

        self._initialized = True

    def get_module_status(self) -> Dict[str, Any]:
        """모든 모듈의 상태 반환"""
        status = {}
        for mod_type, mod_info in self._modules.items():
            status[mod_type.value] = {
                "status": mod_info.get("status", "unknown"),
                "target_agent": mod_info.get("target_agent", "N/A"),
                "error": mod_info.get("error"),
            }
        return status

    def get_available_modules(self, media_type: str) -> List[str]:
        """미디어 타입에 따른 사용 가능 모듈 반환"""
        modules = []
        if media_type == "video":
            if self._is_ready(ADAGModuleType.BIOLOGICAL_SIGNAL):
                modules.append("biological_signal")
            if self._is_ready(ADAGModuleType.GAN_FINGERPRINT):
                modules.append("gan_fingerprint")
            if self._is_ready(ADAGModuleType.TEMPORAL_CONSISTENCY):
                modules.append("temporal_consistency")
        elif media_type == "image":
            if self._is_ready(ADAGModuleType.GAN_FINGERPRINT):
                modules.append("gan_fingerprint")
        elif media_type == "text":
            if self._is_ready(ADAGModuleType.TEXT_HUMANIZER):
                modules.append("text_humanizer")
        return modules

    def _is_ready(self, mod_type: ADAGModuleType) -> bool:
        """모듈 준비 상태 확인"""
        return (mod_type in self._modules and
                self._modules[mod_type].get("status") == "ready")

    # ==============================================
    # 이미지 처리
    # ==============================================
    def process_image(
        self,
        image_path: str,
        modules: Optional[List[str]] = None,
        output_path: Optional[str] = None,
    ) -> ADAGResult:
        """
        이미지에 ADAG 처리 적용

        Args:
            image_path: 입력 이미지 경로
            modules: 적용할 모듈 리스트 (None이면 자동 선택)
            output_path: 출력 경로

        Returns:
            ADAGResult: 처리 결과
        """
        start_time = time.time()

        try:
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"이미지를 로드할 수 없습니다: {image_path}")

            if modules is None:
                modules = self.get_available_modules("image")

            result_image = image.copy()
            quality_metrics = {}

            # GAN Fingerprint Disruption
            if "gan_fingerprint" in modules and self._is_ready(ADAGModuleType.GAN_FINGERPRINT):
                mod = self._modules[ADAGModuleType.GAN_FINGERPRINT]
                result_image = mod["disruptor"].disrupt(result_image)
                eval_result = mod["evaluator"].evaluate(image, result_image)
                quality_metrics["gan_fingerprint"] = eval_result

            # 출력 저장
            if not output_path:
                output_path = self._generate_output_path(image_path, "image")
            cv2.imwrite(output_path, result_image)

            processing_time = time.time() - start_time

            return ADAGResult(
                module=",".join(modules),
                media_type="image",
                input_path=image_path,
                output_path=output_path,
                processing_time=processing_time,
                quality_metrics=quality_metrics,
                evaluation=self._aggregate_evaluation(quality_metrics),
                success=True,
            )

        except Exception as e:
            logger.error(f"Image processing failed: {e}")
            return ADAGResult(
                module=",".join(modules or []),
                media_type="image",
                input_path=image_path,
                output_path=output_path or "",
                processing_time=time.time() - start_time,
                quality_metrics={},
                evaluation={},
                success=False,
                error=str(e),
            )

    # ==============================================
    # 비디오 처리
    # ==============================================
    def process_video(
        self,
        video_path: str,
        modules: Optional[List[str]] = None,
        output_path: Optional[str] = None,
        max_frames: int = 300,
        progress_callback=None,
    ) -> ADAGResult:
        """
        비디오에 ADAG 처리 적용

        Args:
            video_path: 입력 비디오 경로
            modules: 적용할 모듈 리스트
            output_path: 출력 경로
            max_frames: 최대 처리 프레임 수
            progress_callback: 진행률 콜백

        Returns:
            ADAGResult: 처리 결과
        """
        start_time = time.time()

        try:
            # 영상 로드
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise ValueError(f"비디오를 로드할 수 없습니다: {video_path}")

            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

            # 프레임 로드
            frames = []
            while len(frames) < max_frames:
                ret, frame = cap.read()
                if not ret:
                    break
                frames.append(frame)
            cap.release()

            if not frames:
                raise ValueError("프레임을 로드할 수 없습니다")

            if modules is None:
                modules = self.get_available_modules("video")

            if progress_callback:
                progress_callback(0.1, "프레임 로드 완료")

            original_frames = [f.copy() for f in frames]
            quality_metrics = {}
            step = 0
            total_steps = len(modules)

            # BiologicalSignalInjector
            if "biological_signal" in modules and self._is_ready(ADAGModuleType.BIOLOGICAL_SIGNAL):
                step += 1
                if progress_callback:
                    progress_callback(0.1 + 0.7 * step / total_steps,
                                      "생체신호 주입 중...")
                mod = self._modules[ADAGModuleType.BIOLOGICAL_SIGNAL]
                mod["config"].fps = fps
                frames_arr = np.array(frames)
                injected = mod["injector"].inject_all_signals(frames_arr)
                frames = list(injected)

                # 품질 평가 (중간 프레임 샘플)
                sample_idx = len(frames) // 2
                ssim = mod["evaluator"].calculate_ssim(
                    original_frames[sample_idx], frames[sample_idx])
                psnr = mod["evaluator"].calculate_psnr(
                    original_frames[sample_idx], frames[sample_idx])
                qdi = mod["evaluator"].calculate_qdi(
                    original_frames[sample_idx], frames[sample_idx])
                quality_metrics["biological_signal"] = {
                    "ssim": float(ssim), "psnr": float(psnr), "qdi": float(qdi)
                }

            # GANFingerprintDisruptor (프레임별 적용)
            if "gan_fingerprint" in modules and self._is_ready(ADAGModuleType.GAN_FINGERPRINT):
                step += 1
                if progress_callback:
                    progress_callback(0.1 + 0.7 * step / total_steps,
                                      "GAN fingerprint 교란 중...")
                mod = self._modules[ADAGModuleType.GAN_FINGERPRINT]
                disrupted_frames = []
                for frame in frames:
                    disrupted_frames.append(mod["disruptor"].disrupt(frame))
                frames = disrupted_frames

                sample_idx = len(frames) // 2
                eval_result = mod["evaluator"].evaluate(
                    original_frames[sample_idx], frames[sample_idx])
                quality_metrics["gan_fingerprint"] = eval_result

            # TemporalConsistencyManipulator
            if "temporal_consistency" in modules and self._is_ready(ADAGModuleType.TEMPORAL_CONSISTENCY):
                step += 1
                if progress_callback:
                    progress_callback(0.1 + 0.7 * step / total_steps,
                                      "시간적 일관성 조작 중...")
                mod = self._modules[ADAGModuleType.TEMPORAL_CONSISTENCY]
                mod["config"].fps = fps
                frames = mod["manipulator"].manipulate(frames)

                eval_result = mod["evaluator"].evaluate_temporal_consistency(
                    original_frames, frames)
                quality_metrics["temporal_consistency"] = eval_result

            # 출력 저장
            if not output_path:
                output_path = self._generate_output_path(video_path, "video")

            if progress_callback:
                progress_callback(0.85, "출력 저장 중...")

            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(output_path, fourcc, fps, (w, h))
            for frame in frames:
                if isinstance(frame, np.ndarray):
                    if frame.shape[:2] != (h, w):
                        frame = cv2.resize(frame, (w, h))
                    out.write(frame.astype(np.uint8) if frame.dtype != np.uint8 else frame)
            out.release()

            if progress_callback:
                progress_callback(1.0, "처리 완료!")

            processing_time = time.time() - start_time

            return ADAGResult(
                module=",".join(modules),
                media_type="video",
                input_path=video_path,
                output_path=output_path,
                processing_time=processing_time,
                quality_metrics=quality_metrics,
                evaluation=self._aggregate_evaluation(quality_metrics),
                success=True,
            )

        except Exception as e:
            logger.error(f"Video processing failed: {e}")
            return ADAGResult(
                module=",".join(modules or []),
                media_type="video",
                input_path=video_path,
                output_path=output_path or "",
                processing_time=time.time() - start_time,
                quality_metrics={},
                evaluation={},
                success=False,
                error=str(e),
            )

    # ==============================================
    # 텍스트 처리
    # ==============================================
    def process_text(
        self,
        text: str,
        output_path: Optional[str] = None,
    ) -> ADAGResult:
        """
        텍스트에 ADAG 인간화 적용

        Args:
            text: 입력 텍스트
            output_path: 출력 파일 경로

        Returns:
            ADAGResult: 처리 결과
        """
        start_time = time.time()

        try:
            if not self._is_ready(ADAGModuleType.TEXT_HUMANIZER):
                raise RuntimeError("TextHumanizer 모듈이 초기화되지 않았습니다")

            mod = self._modules[ADAGModuleType.TEXT_HUMANIZER]
            humanized = mod["humanizer"].humanize(text)
            eval_result = mod["evaluator"].evaluate(text, humanized)
            eval_result["humanized_text"] = humanized

            if output_path:
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(humanized)

            processing_time = time.time() - start_time

            return ADAGResult(
                module="text_humanizer",
                media_type="text",
                input_path="(inline text)",
                output_path=output_path or "",
                processing_time=processing_time,
                quality_metrics={"text_humanizer": eval_result},
                evaluation=eval_result,
                success=True,
            )

        except Exception as e:
            logger.error(f"Text processing failed: {e}")
            return ADAGResult(
                module="text_humanizer",
                media_type="text",
                input_path="(inline text)",
                output_path=output_path or "",
                processing_time=time.time() - start_time,
                quality_metrics={},
                evaluation={},
                success=False,
                error=str(e),
            )

    # ==============================================
    # DER 매트릭스 평가
    # ==============================================
    def generate_der_matrix(
        self,
        media_path: str,
        media_type: str = "auto",
        intensities: Optional[List[float]] = None,
    ) -> Dict[str, Any]:
        """
        다양한 강도에서 DER 매트릭스 생성

        Args:
            media_path: 미디어 경로
            media_type: 미디어 타입
            intensities: 테스트 강도 리스트

        Returns:
            DER 매트릭스 결과
        """
        if intensities is None:
            intensities = [0.01, 0.02, 0.03, 0.05]

        if media_type == "auto":
            media_type = self._detect_media_type(media_path)

        results = []
        for intensity in intensities:
            self.config.global_intensity = intensity
            self.config.gan_disruption_intensity = intensity
            self.config.temporal_intensity = intensity
            self.config.skin_tone_amplitude = 0.003 + intensity * 0.1

            # 모듈 재초기화
            self._init_modules()

            if media_type == "image":
                result = self.process_image(media_path)
            elif media_type == "video":
                result = self.process_video(media_path)
            else:
                continue

            results.append({
                "intensity": intensity,
                "success": result.success,
                "quality_metrics": result.quality_metrics,
                "evaluation": result.evaluation,
                "processing_time": result.processing_time,
            })

        der_matrix = {
            "media_path": media_path,
            "media_type": media_type,
            "timestamp": datetime.now().isoformat(),
            "intensities_tested": intensities,
            "results": results,
        }

        # Save DER results for Blue Team fusion weight feedback
        self.save_der_results(der_matrix)

        return der_matrix

    def save_der_results(self, results: Dict[str, Any]) -> None:
        """Save DER evaluation results for Blue Team fusion weight feedback.

        Args:
            results: DER matrix results from generate_der_matrix()
        """
        der_path = Path(self.config.output_dir).parent / "logs" / "der_results.json" \
            if self.config.output_dir else Path(__file__).parent.parent / "logs" / "der_results.json"
        der_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Extract per-module DER from results
            der_data = {}
            for entry in results.get("results", []):
                for module, metrics in entry.get("quality_metrics", {}).items():
                    if isinstance(metrics, dict) and "detection_evasion_rate" in metrics:
                        der_data[module] = {
                            "detection_evasion_rate": metrics["detection_evasion_rate"],
                            "intensity": entry.get("intensity", 0),
                        }

            der_data["timestamp"] = datetime.now().isoformat()

            with open(der_path, 'w') as f:
                json.dump(der_data, f, indent=2)

            logger.info(f"DER results saved to {der_path}")
        except Exception as e:
            logger.error(f"Failed to save DER results: {e}")

    # ==============================================
    # 리포트 생성
    # ==============================================
    def generate_report(self, result: ADAGResult) -> str:
        """ADAG 처리 결과 리포트 생성 (Markdown)"""
        report = []
        report.append("# ADAG 적대적 테스트 리포트\n")
        report.append(f"**생성 시각**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"**미디어 타입**: {result.media_type}")
        report.append(f"**적용 모듈**: {result.module}")
        report.append(f"**처리 시간**: {result.processing_time:.2f}초")
        report.append(f"**상태**: {'성공' if result.success else '실패'}")

        if result.error:
            report.append(f"\n**오류**: {result.error}")

        report.append("\n## 품질 지표\n")
        report.append("| 모듈 | 지표 | 값 |")
        report.append("|------|------|-----|")

        for module_name, metrics in result.quality_metrics.items():
            if isinstance(metrics, dict):
                for metric_name, value in metrics.items():
                    if isinstance(value, (int, float)):
                        report.append(
                            f"| {module_name} | {metric_name} | {value:.4f} |")

        report.append("\n## 종합 평가\n")
        eval_data = result.evaluation
        if eval_data:
            for key, value in eval_data.items():
                if isinstance(value, (int, float)):
                    report.append(f"- **{key}**: {value:.4f}")

        report.append("\n## Red Team 권고사항\n")
        recommendations = self._generate_recommendations(result)
        for i, rec in enumerate(recommendations, 1):
            report.append(f"{i}. {rec}")

        return "\n".join(report)

    def generate_report_html(self, result: ADAGResult) -> str:
        """ADAG 처리 결과 HTML 리포트 생성"""
        status_color = "#10b981" if result.success else "#ef4444"
        status_text = "성공" if result.success else "실패"

        html = f"""
        <div style="font-family: 'Inter', sans-serif;">
            <div style="display: flex; gap: 16px; margin-bottom: 20px; flex-wrap: wrap;">
                <div style="flex: 1; min-width: 180px; background: #f8fafc; border: 1px solid #e2e8f0;
                     border-radius: 12px; padding: 16px;">
                    <div style="font-size: 12px; color: #64748b; margin-bottom: 4px;">처리 상태</div>
                    <div style="font-size: 20px; font-weight: 700; color: {status_color};">{status_text}</div>
                </div>
                <div style="flex: 1; min-width: 180px; background: #f8fafc; border: 1px solid #e2e8f0;
                     border-radius: 12px; padding: 16px;">
                    <div style="font-size: 12px; color: #64748b; margin-bottom: 4px;">처리 시간</div>
                    <div style="font-size: 20px; font-weight: 700; color: #1e293b;">{result.processing_time:.2f}초</div>
                </div>
                <div style="flex: 1; min-width: 180px; background: #f8fafc; border: 1px solid #e2e8f0;
                     border-radius: 12px; padding: 16px;">
                    <div style="font-size: 12px; color: #64748b; margin-bottom: 4px;">적용 모듈</div>
                    <div style="font-size: 14px; font-weight: 600; color: #1e293b;">{result.module}</div>
                </div>
            </div>
        """

        if result.error:
            html += f"""
            <div style="background: #fee2e2; border: 1px solid #ef4444; border-radius: 8px;
                 padding: 12px; margin-bottom: 16px; color: #991b1b;">
                <strong>오류:</strong> {result.error}
            </div>
            """

        # 품질 지표 테이블
        if result.quality_metrics:
            html += """
            <h4 style="color: #1e293b; margin-bottom: 8px;">품질 지표</h4>
            <table style="width: 100%; border-collapse: collapse; margin-bottom: 16px;">
                <thead>
                    <tr style="background: #f1f5f9;">
                        <th style="padding: 10px 14px; text-align: left; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">모듈</th>
                        <th style="padding: 10px 14px; text-align: left; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">지표</th>
                        <th style="padding: 10px 14px; text-align: right; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">값</th>
                    </tr>
                </thead>
                <tbody>
            """
            for module_name, metrics in result.quality_metrics.items():
                if isinstance(metrics, dict):
                    for metric_name, value in metrics.items():
                        if isinstance(value, (int, float)):
                            color = self._metric_color(metric_name, value)
                            html += f"""
                    <tr>
                        <td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">
                            {module_name}</td>
                        <td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">
                            {metric_name}</td>
                        <td style="padding: 8px 14px; font-size: 13px; text-align: right;
                            font-weight: 600; color: {color}; border-bottom: 1px solid #f1f5f9;">
                            {value:.4f}</td>
                    </tr>
                            """
            html += "</tbody></table>"

        # 권고사항
        recommendations = self._generate_recommendations(result)
        if recommendations:
            html += '<h4 style="color: #1e293b; margin-bottom: 8px;">Red Team 권고사항</h4>'
            html += '<ul style="margin: 0; padding-left: 20px;">'
            for rec in recommendations:
                html += f'<li style="font-size: 13px; color: #475569; margin-bottom: 4px;">{rec}</li>'
            html += '</ul>'

        html += "</div>"
        return html

    # ==============================================
    # 헬퍼 메서드
    # ==============================================
    def _aggregate_evaluation(self, quality_metrics: Dict) -> Dict[str, Any]:
        """전체 모듈의 평가 결과 집계"""
        ssim_values = []
        psnr_values = []
        quality_scores = []

        for module_name, metrics in quality_metrics.items():
            if isinstance(metrics, dict):
                if "ssim" in metrics:
                    ssim_values.append(metrics["ssim"])
                if "avg_ssim" in metrics:
                    ssim_values.append(metrics["avg_ssim"])
                if "psnr" in metrics:
                    psnr_values.append(metrics["psnr"])
                if "avg_psnr" in metrics:
                    psnr_values.append(metrics["avg_psnr"])
                if "quality_score" in metrics:
                    quality_scores.append(metrics["quality_score"])
                if "qdi" in metrics:
                    quality_scores.append(metrics["qdi"])

        result = {}
        if ssim_values:
            result["avg_ssim"] = float(np.mean(ssim_values))
        if psnr_values:
            result["avg_psnr"] = float(np.mean(psnr_values))
        if quality_scores:
            result["avg_quality"] = float(np.mean(quality_scores))

        # 종합 QDI
        if ssim_values and psnr_values:
            avg_ssim = float(np.mean(ssim_values))
            avg_psnr = float(np.mean(psnr_values))
            result["overall_qdi"] = 0.4 * avg_ssim + 0.3 * min(avg_psnr / 50, 1.0) + 0.3

        return result

    def _generate_recommendations(self, result: ADAGResult) -> List[str]:
        """처리 결과 기반 권고사항 생성"""
        recommendations = []

        if not result.success:
            recommendations.append("처리 실패 - 입력 미디어 형식 및 모듈 상태 확인 필요")
            return recommendations

        eval_data = result.evaluation
        if not eval_data:
            return recommendations

        avg_ssim = eval_data.get("avg_ssim", 1.0)
        avg_quality = eval_data.get("avg_quality", 1.0)

        if avg_ssim > 0.95:
            recommendations.append("SSIM이 높아 탐지 우회 효과가 제한적 - 강도 증가 권장")
        elif avg_ssim < 0.85:
            recommendations.append("SSIM이 낮아 품질 저하 우려 - 강도 감소 권장")
        else:
            recommendations.append("적절한 품질-효과 균형 달성")

        if avg_quality > 0.9:
            recommendations.append(
                "품질 유지가 양호 - 추가 모듈 적용 가능")
        elif avg_quality < 0.8:
            recommendations.append(
                "품질 저하 감지 - 모듈별 강도 미세 조정 필요")

        # 모듈별 권고
        for module_name, metrics in result.quality_metrics.items():
            if isinstance(metrics, dict):
                der = metrics.get("detection_evasion_rate", 0)
                if der > 50:
                    recommendations.append(
                        f"[{module_name}] DER {der:.1f}% - TruthLens {module_name} 탐지 강화 필요")

        return recommendations

    def _metric_color(self, metric_name: str, value: float) -> str:
        """지표별 색상 결정"""
        if "ssim" in metric_name.lower():
            return "#10b981" if value > 0.9 else "#f59e0b" if value > 0.8 else "#ef4444"
        elif "psnr" in metric_name.lower():
            return "#10b981" if value > 35 else "#f59e0b" if value > 25 else "#ef4444"
        elif "quality" in metric_name.lower() or "qdi" in metric_name.lower():
            return "#10b981" if value > 0.9 else "#f59e0b" if value > 0.8 else "#ef4444"
        elif "evasion" in metric_name.lower() or "der" in metric_name.lower():
            return "#ef4444" if value > 50 else "#f59e0b" if value > 30 else "#10b981"
        return "#1e293b"

    def _detect_media_type(self, path: str) -> str:
        """파일 확장자로 미디어 타입 감지"""
        ext = Path(path).suffix.lower()
        if ext in {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv'}:
            return "video"
        elif ext in {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp'}:
            return "image"
        elif ext in {'.txt', '.md', '.json', '.csv'}:
            return "text"
        return "unknown"

    def _generate_output_path(self, input_path: str, media_type: str) -> str:
        """출력 파일 경로 생성"""
        p = Path(input_path)
        output_dir = self.config.output_dir or str(p.parent)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return str(Path(output_dir) / f"{p.stem}_adag_{timestamp}{p.suffix}")

    def close(self):
        """리소스 해제"""
        for mod_type, mod_info in self._modules.items():
            if mod_info.get("status") == "ready":
                if "injector" in mod_info and hasattr(mod_info["injector"], "close"):
                    mod_info["injector"].close()
        logger.info("ADAG Manager resources released")
