"""
edge_optimizer.py - Edge/Mobile Optimization

Lightweight detector optimized for edge devices and mobile platforms.
Uses ONNX models for efficient inference.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np
import cv2
from loguru import logger

try:
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX Runtime not available - edge optimization disabled")


class EdgeDetector:
    """경량화된 탐지기 (Edge/Mobile용)"""

    def __init__(
        self,
        onnx_models_dir: str = "models/onnx",
        use_quantized: bool = True
    ):
        """
        Initialize Edge Detector

        Args:
            onnx_models_dir: Directory containing ONNX models
            use_quantized: Use INT8 quantized models for faster inference
        """
        if not ONNX_AVAILABLE:
            raise RuntimeError("ONNX Runtime is required for Edge Detector")

        self.models_dir = Path(onnx_models_dir)
        self.use_quantized = use_quantized

        # ONNX Runtime sessions
        self.sessions = {}

        # Load models
        self._load_models()

        logger.info(f"Edge Detector initialized (quantized={use_quantized})")

    def _load_models(self):
        """Load ONNX models"""
        model_suffix = "_quantized.onnx" if self.use_quantized else ".onnx"

        # Biological signal model
        biological_model_path = self.models_dir / f"biological{model_suffix}"
        if biological_model_path.exists():
            self.sessions['biological'] = ort.InferenceSession(
                str(biological_model_path),
                providers=['CPUExecutionProvider']
            )
            logger.info(f"Loaded biological model: {biological_model_path}")
        else:
            logger.warning(f"Biological model not found: {biological_model_path}")

        # Visual analysis model (if available)
        visual_model_path = self.models_dir / f"visual{model_suffix}"
        if visual_model_path.exists():
            self.sessions['visual'] = ort.InferenceSession(
                str(visual_model_path),
                providers=['CPUExecutionProvider']
            )
            logger.info(f"Loaded visual model: {visual_model_path}")
        else:
            logger.warning(f"Visual model not found: {visual_model_path}")

    def preprocess_frames(
        self,
        frames: List[np.ndarray],
        target_fps: int = 10,
        target_size: tuple = (224, 224)
    ) -> np.ndarray:
        """
        Preprocess frames for edge inference

        Args:
            frames: Input frames
            target_fps: Target frame rate (downsample if higher)
            target_size: Target frame size (H, W)

        Returns:
            Preprocessed frames array
        """
        # Downsample frames to target FPS
        if len(frames) > target_fps:
            step = len(frames) // target_fps
            sampled_frames = frames[::step][:target_fps]
        else:
            sampled_frames = frames

        # Resize and normalize
        processed = []
        for frame in sampled_frames:
            # Resize
            resized = cv2.resize(frame, target_size)

            # Convert to RGB
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)

            # Normalize to [0, 1]
            normalized = rgb.astype(np.float32) / 255.0

            processed.append(normalized)

        # Stack into batch (B, H, W, C)
        batch = np.stack(processed, axis=0)

        return batch

    def detect_biological(self, frames: np.ndarray) -> Dict[str, Any]:
        """
        Run biological signal detection using ONNX

        Args:
            frames: Preprocessed frames (B, H, W, C)

        Returns:
            Biological analysis result
        """
        if 'biological' not in self.sessions:
            logger.warning("Biological model not available")
            return {
                'fake_probability': 0.5,
                'status': 'model_unavailable'
            }

        try:
            session = self.sessions['biological']

            # Get input name
            input_name = session.get_inputs()[0].name

            # Transpose to NCHW if needed
            if frames.shape[-1] == 3:  # NHWC
                frames_nchw = np.transpose(frames, (0, 3, 1, 2))
            else:
                frames_nchw = frames

            # Run inference
            outputs = session.run(None, {input_name: frames_nchw})

            # Parse outputs (assuming single output with fake probability)
            fake_probability = float(outputs[0].mean())

            return {
                'fake_probability': fake_probability,
                'status': 'success'
            }

        except Exception as e:
            logger.error(f"ONNX biological inference failed: {e}")
            return {
                'fake_probability': 0.5,
                'status': 'error',
                'error': str(e)
            }

    def detect_visual(self, frames: np.ndarray) -> Dict[str, Any]:
        """
        Run visual analysis using ONNX

        Args:
            frames: Preprocessed frames (B, H, W, C)

        Returns:
            Visual analysis result
        """
        if 'visual' not in self.sessions:
            logger.warning("Visual model not available")
            return {
                'fake_probability': 0.5,
                'status': 'model_unavailable'
            }

        try:
            session = self.sessions['visual']

            # Get input name
            input_name = session.get_inputs()[0].name

            # Transpose to NCHW if needed
            if frames.shape[-1] == 3:  # NHWC
                frames_nchw = np.transpose(frames, (0, 3, 1, 2))
            else:
                frames_nchw = frames

            # Run inference
            outputs = session.run(None, {input_name: frames_nchw})

            # Parse outputs
            fake_probability = float(outputs[0].mean())

            return {
                'fake_probability': fake_probability,
                'status': 'success'
            }

        except Exception as e:
            logger.error(f"ONNX visual inference failed: {e}")
            return {
                'fake_probability': 0.5,
                'status': 'error',
                'error': str(e)
            }

    def detect(
        self,
        frames: List[np.ndarray],
        fps: float = 30.0
    ) -> Dict[str, Any]:
        """
        Run lightweight detection on frames

        Args:
            frames: Input video frames
            fps: Original frame rate

        Returns:
            Detection result
        """
        # Preprocess frames (downsample to 10 FPS, resize to 224x224)
        processed_frames = self.preprocess_frames(
            frames,
            target_fps=10,
            target_size=(224, 224)
        )

        # Run biological detection
        bio_result = self.detect_biological(processed_frames)

        # Run visual detection
        visual_result = self.detect_visual(processed_frames)

        # Combine results (biological weighted higher)
        combined_prob = (
            bio_result['fake_probability'] * 0.6 +
            visual_result['fake_probability'] * 0.4
        )

        # Determine verdict
        if combined_prob >= 0.65:
            verdict = "FAKE"
        elif combined_prob <= 0.35:
            verdict = "REAL"
        else:
            verdict = "UNCERTAIN"

        result = {
            'verdict': verdict,
            'confidence': abs(combined_prob - 0.5) * 2,  # 0.5 = uncertain, 0/1 = confident
            'fusion_scores': {
                'biological': bio_result['fake_probability'],
                'visual': visual_result['fake_probability'],
                'final': combined_prob
            },
            'edge_optimized': True,
            'num_frames_processed': len(processed_frames)
        }

        return result

    def benchmark_inference(
        self,
        num_frames: int = 10,
        frame_size: tuple = (224, 224)
    ) -> Dict[str, float]:
        """
        Benchmark inference speed

        Args:
            num_frames: Number of frames to test
            frame_size: Frame size (H, W)

        Returns:
            Benchmark results (ms per frame, FPS)
        """
        import time

        # Create dummy frames
        dummy_frames = np.random.rand(num_frames, *frame_size, 3).astype(np.float32)

        # Biological inference
        if 'biological' in self.sessions:
            start = time.time()
            self.detect_biological(dummy_frames)
            bio_time = (time.time() - start) * 1000  # ms
            bio_fps = num_frames / ((time.time() - start) if time.time() - start > 0 else 0.001)
        else:
            bio_time = 0
            bio_fps = 0

        # Visual inference
        if 'visual' in self.sessions:
            start = time.time()
            self.detect_visual(dummy_frames)
            visual_time = (time.time() - start) * 1000  # ms
            visual_fps = num_frames / ((time.time() - start) if time.time() - start > 0 else 0.001)
        else:
            visual_time = 0
            visual_fps = 0

        return {
            'biological_ms_per_frame': bio_time / num_frames if bio_time > 0 else 0,
            'biological_fps': bio_fps,
            'visual_ms_per_frame': visual_time / num_frames if visual_time > 0 else 0,
            'visual_fps': visual_fps
        }


class MobileOptimizer:
    """모바일 최적화 유틸리티"""

    @staticmethod
    def adaptive_quality(
        frames: List[np.ndarray],
        target_size_mb: float = 10.0
    ) -> tuple:
        """
        Adaptively adjust frame quality to meet size target

        Args:
            frames: Input frames
            target_size_mb: Target total size in MB

        Returns:
            (num_frames, quality) tuple
        """
        # Estimate current size
        sample_frame = frames[0]
        estimated_frame_size = sample_frame.nbytes / (1024 * 1024)  # MB

        total_size = estimated_frame_size * len(frames)

        if total_size <= target_size_mb:
            return len(frames), 100

        # Calculate reduction needed
        reduction_factor = target_size_mb / total_size

        # Option 1: Reduce number of frames
        num_frames = int(len(frames) * reduction_factor)

        # Option 2: Reduce quality
        quality = int(100 * reduction_factor)

        # Choose best option (prefer fewer frames with good quality)
        if quality < 50:
            return max(num_frames, 10), 85
        else:
            return len(frames), max(quality, 50)

    @staticmethod
    def compress_frames(
        frames: List[np.ndarray],
        quality: int = 85
    ) -> List[bytes]:
        """
        Compress frames to JPEG bytes

        Args:
            frames: Input frames
            quality: JPEG quality (0-100)

        Returns:
            List of compressed frame bytes
        """
        compressed = []

        for frame in frames:
            _, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            compressed.append(encoded.tobytes())

        return compressed
